"""Current-user DPAPI storage for one locally selected diagnostic profile."""
import json
import os
from pathlib import Path
import tempfile
import win32crypt

def path():
    return Path(os.environ["LOCALAPPDATA"]) / "ZDesk" / "privacy-profile.dpapi"

def save(protocol, username, password):
    if protocol not in ("http", "socks5") or not username or not password:
        raise ValueError("Invalid profile")
    payload = json.dumps(dict(protocol=protocol, username=username, password=password)).encode("utf-8")
    if len(payload) > 8192:
        raise ValueError("Profile too large")
    encrypted = win32crypt.CryptProtectData(payload, "ZDesk local diagnostic", None, None, None, 1)
    target = path()
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=target.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(encrypted)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, target)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)

def load():
    target = path()
    if not target.exists():
        return None
    if target.stat().st_size > 32768:
        raise ValueError("Invalid profile size")
    _, payload = win32crypt.CryptUnprotectData(target.read_bytes(), None, None, None, 1)
    data = json.loads(payload)
    if not isinstance(data, dict) or data.get("protocol") not in ("http", "socks5") or any(not isinstance(data.get(k), str) or not data[k] for k in ("username", "password")):
        raise ValueError("Invalid profile")
    return data

def forget():
    path().unlink(missing_ok=True)
