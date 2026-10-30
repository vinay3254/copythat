"""Tunnel and remote connectivity manager for mobile access.

Provides LAN IP detection, Cloudflare Quick Tunnel orchestration,
and QR code generation without external network dependencies.
"""

from __future__ import annotations

import atexit
import os
import re
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Optional


def get_local_ip() -> str:
    """Detect LAN IPv4 address reachable on the local network."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


def generate_qr_svg(url: str) -> str:
    """Generate SVG markup for a given URL using qrcode."""
    try:
        import qrcode
        import qrcode.image.svg

        qr = qrcode.QRCode(box_size=10, border=2)
        qr.add_data(url)
        qr.make(fit=True)
        img = qr.make_image(image_factory=qrcode.image.svg.SvgPathImage)
        return img.to_string().decode("utf-8")
    except Exception as exc:
        from html import escape
        return f'<svg xmlns="http://www.w3.org/2000/svg" width="200" height="40"><text y="20">{escape(url)}</text></svg>'


def print_terminal_qr(url: str) -> None:
    """Render compact ASCII QR code to stdout for mobile camera scan."""
    try:
        import io
        import qrcode

        qr = qrcode.QRCode(border=1)
        qr.add_data(url)
        qr.make(fit=True)
        buf = io.StringIO()
        qr.print_ascii(out=buf, invert=True)
        print(buf.getvalue())
    except Exception:
        pass


class CloudflareTunnel:
    """Manages an ephemeral Cloudflare Quick Tunnel subprocess."""

    def __init__(self, port: int, binary_path: Optional[str] = None) -> None:
        self.port = port
        self.binary_path = binary_path or self._find_binary()
        self.process: Optional[subprocess.Popen] = None
        self.public_url: Optional[str] = None
        self._stop_event = threading.Event()
        self._url_found = threading.Event()

    def _find_binary(self) -> str:
        candidates = [
            Path.cwd() / "cloudflared.exe",
            Path.cwd() / "cloudflared",
            Path(__file__).resolve().parents[1] / "cloudflared.exe",
            Path(__file__).resolve().parents[1] / "cloudflared",
        ]
        for candidate in candidates:
            if candidate.is_file():
                return str(candidate)
        return "cloudflared"

    def start(self, timeout: float = 25.0) -> Optional[str]:
        """Start tunnel process and wait for public trycloudflare URL."""
        cmd = [
            self.binary_path,
            "tunnel",
            "--url",
            f"http://127.0.0.1:{self.port}",
            "--no-autoupdate",
        ]

        try:
            self.process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )
        except FileNotFoundError:
            return None

        atexit.register(self.stop)

        def _monitor_output(stream):
            pattern = re.compile(r"https://[a-zA-Z0-9-]+\.trycloudflare\.com")
            for line in stream:
                if self._stop_event.is_set():
                    break
                match = pattern.search(line)
                if match and not self.public_url:
                    self.public_url = match.group(0)
                    self._url_found.set()

        t1 = threading.Thread(target=_monitor_output, args=(self.process.stderr,), daemon=True)
        t2 = threading.Thread(target=_monitor_output, args=(self.process.stdout,), daemon=True)
        t1.start()
        t2.start()

        self._url_found.wait(timeout=timeout)
        return self.public_url

    def stop(self) -> None:
        """Terminate the tunnel process cleanly."""
        self._stop_event.set()
        if self.process and self.process.poll() is None:
            try:
                self.process.terminate()
                self.process.wait(timeout=2.0)
            except Exception:
                try:
                    self.process.kill()
                except Exception:
                    pass
            self.process = None
