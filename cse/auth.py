"""Authentication and OAuth 2.0 (Google and GitHub) for CopyThat.

Endpoints:
  GET  /api/auth/config          - whether google/github are enabled
  GET  /api/auth/user            - current authenticated user or 401
  GET  /api/auth/login/google    - redirect to Google OAuth
  GET  /api/auth/login/github    - redirect to GitHub OAuth
  GET  /api/auth/callback/google - Google OAuth callback
  GET  /api/auth/callback/github - GitHub OAuth callback
  POST /api/auth/logout          - clear session
  POST /api/auth/dev-login       - developer bypass login for local development
"""

from __future__ import annotations

import json
import os
import secrets
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from http.cookies import SimpleCookie
from pathlib import Path
from typing import Optional


@dataclass
class AuthUser:
    id: str
    name: str
    email: str
    avatar_url: Optional[str] = None
    provider: str = "dev"

    def to_dict(self) -> dict:
        return asdict(self)


class AuthStore:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL,
                    avatar_url TEXT,
                    provider TEXT NOT NULL,
                    created_at INTEGER NOT NULL,
                    expires_at INTEGER NOT NULL
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_expires ON sessions(expires_at)")
            conn.commit()

    def create_session(self, user: AuthUser, ttl_seconds: int = 30 * 86400) -> str:
        session_id = secrets.token_urlsafe(32)
        now = int(time.time())
        expires = now + ttl_seconds
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO sessions (session_id, user_id, name, email, avatar_url, provider, created_at, expires_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (session_id, user.id, user.name, user.email, user.avatar_url, user.provider, now, expires),
            )
            conn.commit()
        return session_id

    def get_user_by_session(self, session_id: str) -> Optional[AuthUser]:
        if not session_id:
            return None
        now = int(time.time())
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT user_id, name, email, avatar_url, provider, expires_at FROM sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            if not row:
                return None
            user_id, name, email, avatar_url, provider, expires_at = row
            if expires_at < now:
                conn.execute("DELETE FROM sessions WHERE session_id = ?", (session_id,))
                conn.commit()
                return None
            return AuthUser(id=user_id, name=name, email=email, avatar_url=avatar_url, provider=provider)

    def delete_session(self, session_id: str) -> None:
        if not session_id:
            return
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("DELETE FROM sessions WHERE session_id = ?", (session_id,))
            conn.commit()

    def cleanup(self) -> None:
        now = int(time.time())
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
            conn.commit()


def get_session_id_from_headers(headers) -> Optional[str]:
    # 1. Bearer token in Authorization header
    auth = headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        token = auth[7:].strip()
        if token:
            return token

    # 2. X-CopyThat-Session header
    custom_hdr = headers.get("X-CopyThat-Session", "").strip()
    if custom_hdr:
        return custom_hdr

    # 3. Cookie header
    cookie_hdr = headers.get("Cookie", "")
    if cookie_hdr:
        cookie = SimpleCookie()
        try:
            cookie.load(cookie_hdr)
            if "cse_session" in cookie:
                return cookie["cse_session"].value
        except Exception:
            pass
    return None


def get_oauth_state_from_headers(headers) -> tuple[Optional[str], Optional[str]]:
    cookie_hdr = headers.get("Cookie", "")
    if not cookie_hdr:
        return None, None
    cookie = SimpleCookie()
    try:
        cookie.load(cookie_hdr)
        if "cse_oauth_state" in cookie:
            raw = cookie["cse_oauth_state"].value
            if ":" in raw:
                st, prov = raw.split(":", 1)
                return st, prov
            return raw, None
    except Exception:
        pass
    return None, None


def get_google_auth_url(client_id: str, redirect_uri: str, state: str) -> str:
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "access_type": "online",
        "prompt": "select_account",
    }
    return f"https://accounts.google.com/o/oauth2/v2/auth?{urllib.parse.urlencode(params)}"


def exchange_google_code(code: str, client_id: str, client_secret: str, redirect_uri: str) -> AuthUser:
    token_data = urllib.parse.urlencode({
        "code": code,
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
    }).encode("utf-8")
    req = urllib.request.Request("https://oauth2.googleapis.com/token", data=token_data, method="POST")
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    with urllib.request.urlopen(req, timeout=15) as res:
        token_json = json.loads(res.read().decode("utf-8"))

    access_token = token_json.get("access_token")
    if not access_token:
        raise ValueError("Google OAuth error: access token missing from response")

    user_req = urllib.request.Request("https://www.googleapis.com/oauth2/v3/userinfo")
    user_req.add_header("Authorization", f"Bearer {access_token}")
    with urllib.request.urlopen(user_req, timeout=15) as res:
        user_data = json.loads(res.read().decode("utf-8"))

    sub = user_data.get("sub", "")
    email = user_data.get("email", "")
    name = user_data.get("name") or (email.split("@")[0] if email else "Google User")
    picture = user_data.get("picture")
    return AuthUser(id=f"google:{sub}", name=name, email=email, avatar_url=picture, provider="google")


def get_github_auth_url(client_id: str, redirect_uri: str, state: str) -> str:
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "scope": "read:user user:email",
        "state": state,
    }
    return f"https://github.com/login/oauth/authorize?{urllib.parse.urlencode(params)}"


def exchange_github_code(code: str, client_id: str, client_secret: str, redirect_uri: str) -> AuthUser:
    token_data = urllib.parse.urlencode({
        "code": code,
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": redirect_uri,
    }).encode("utf-8")
    req = urllib.request.Request("https://github.com/login/oauth/access_token", data=token_data, method="POST")
    req.add_header("Accept", "application/json")
    with urllib.request.urlopen(req, timeout=15) as res:
        token_json = json.loads(res.read().decode("utf-8"))

    access_token = token_json.get("access_token")
    if not access_token:
        err = token_json.get("error_description") or token_json.get("error") or "GitHub authorization failed"
        raise ValueError(f"GitHub OAuth error: {err}")

    user_req = urllib.request.Request("https://api.github.com/user")
    user_req.add_header("Authorization", f"Bearer {access_token}")
    user_req.add_header("User-Agent", "CopyThat-App")
    with urllib.request.urlopen(user_req, timeout=15) as res:
        user_data = json.loads(res.read().decode("utf-8"))

    github_id = user_data.get("id", "")
    login = user_data.get("login", "")
    name = user_data.get("name") or login or "GitHub User"
    email = user_data.get("email")
    avatar_url = user_data.get("avatar_url")

    if not email:
        try:
            emails_req = urllib.request.Request("https://api.github.com/user/emails")
            emails_req.add_header("Authorization", f"Bearer {access_token}")
            emails_req.add_header("User-Agent", "CopyThat-App")
            with urllib.request.urlopen(emails_req, timeout=15) as res:
                emails_list = json.loads(res.read().decode("utf-8"))
                for em in emails_list:
                    if em.get("primary") and em.get("verified"):
                        email = em.get("email")
                        break
                if not email and emails_list:
                    email = emails_list[0].get("email")
        except Exception:
            pass

    if not email:
        email = f"{login or github_id}@users.noreply.github.com"

    return AuthUser(id=f"github:{github_id}", name=name, email=email, avatar_url=avatar_url, provider="github")
