"""Owner-only atomic storage for remote state."""
import json
import os
import tempfile
from pathlib import Path


def secure_dir(path):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.chmod(0o700)
    return path


def write_json(path, value):
    fd, tmp = tempfile.mkstemp(dir=secure_dir(path.parent))
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(value, stream, default=str)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
        path.chmod(0o600)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def read_json(path, default):
    if not path.exists():
        return default
    path.chmod(0o600)
    return json.loads(path.read_text())


def text(value, maximum=160):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise ValueError('Invalid text')
    if any(ord(c) < 32 for c in value):
        raise ValueError('Invalid text')
    return value.strip()
