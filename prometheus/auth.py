"""Password hashing, sessions and login rate limiting."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from pathlib import Path

SESSION_SECONDS = 12 * 3600
DEVICE_SECONDS = 30 * 24 * 3600          # "Remember this device" (M7 7.6)
MAX_DEVICES = 20
MAX_FAILURES = 5
FAILURE_WINDOW = 300


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, salt_hex, digest_hex = stored.split("$")
    except ValueError:
        return False
    if scheme != "scrypt":
        return False
    digest = hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt_hex), n=2**14, r=8, p=1)
    return hmac.compare_digest(digest.hex(), digest_hex)


class Sessions:
    def __init__(self):
        self._lock = threading.Lock()
        self._items: dict[str, tuple[str, float]] = {}

    def create(self) -> tuple[str, str]:
        sid, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        with self._lock:
            now = time.time()      # logins that ran out are dropped here; before, they stayed until the app closed
            for old in [k for k, (_, ends) in self._items.items() if ends < now]:
                del self._items[old]
            self._items[sid] = (csrf, now + SESSION_SECONDS)
        return sid, csrf

    def get(self, sid: str | None) -> str | None:
        if not sid:
            return None
        with self._lock:
            item = self._items.get(sid)
            if not item:
                return None
            if item[1] < time.time():
                del self._items[sid]
                return None
            return item[0]

    def drop(self, sid: str | None) -> None:
        with self._lock:
            self._items.pop(sid or "", None)

    def drop_all(self) -> None:
        with self._lock:
            self._items.clear()


class LoginLimiter:
    def __init__(self):
        self._lock = threading.Lock()
        self._failures: dict[str, list[float]] = {}

    def attempt(self, client: str) -> bool:
        """Count a login attempt *before* the slow password check. False = too many tries."""
        now = time.time()
        with self._lock:
            for old in [k for k, ts in self._failures.items() if not ts or now - ts[-1] >= FAILURE_WINDOW]:
                del self._failures[old]     # addresses that stopped trying are forgotten
            recent = [t for t in self._failures.get(client, []) if now - t < FAILURE_WINDOW]
            if len(recent) >= MAX_FAILURES:
                self._failures[client] = recent
                return False
            recent.append(now)
            self._failures[client] = recent
            return True

    def reset(self, client: str) -> None:
        with self._lock:
            self._failures.pop(client, None)


def password_fingerprint(password_hash: str) -> str:
    """A fingerprint of the stored password hash. A remembered device is tied to it, so changing the password
    (here or with `prometheus init` in a terminal) makes every remembered device fail."""
    return hashlib.sha256(("prometheus-device|" + (password_hash or "")).encode("utf-8")).hexdigest()


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class DeviceTokens:
    """Remembered devices (M7 7.6): a random token goes in the device's cookie; only its SHA-256 is kept on disk,
    with a name, the last time it was used, an end date (30 days from login) and the password fingerprint."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.Lock()

    def _load(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            items = data.get("devices", {}) if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}
        return {k: v for k, v in items.items() if isinstance(v, dict)}

    def _save(self, items: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps({"devices": items}), encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, self.path)

    def _live(self, items: dict, fingerprint: str) -> dict:
        now = time.time()
        return {k: v for k, v in items.items()
                if v.get("expires", 0) > now and hmac.compare_digest(str(v.get("pw", "")), fingerprint)}

    def issue(self, name: str, password_hash: str) -> str:
        fp = password_fingerprint(password_hash)
        token = secrets.token_urlsafe(32)
        now = time.time()
        with self._lock:
            items = self._live(self._load(), fp)
            while len(items) >= MAX_DEVICES:                       # keep the list short: the oldest goes
                items.pop(min(items, key=lambda k: items[k].get("last_used", 0)))
            items[_digest(token)] = {"name": (name or "Unknown device")[:60], "created": now, "last_used": now,
                                     "expires": now + DEVICE_SECONDS, "pw": fp}
            self._save(items)
        return token

    def check(self, token: str | None, password_hash: str) -> str | None:
        """The device id when the token is good (and notes the use); None when unknown, expired or from before a
        password change."""
        if not token or len(token) > 200:
            return None
        fp = password_fingerprint(password_hash)
        key = _digest(token)
        with self._lock:
            items = self._load()
            live = self._live(items, fp)
            if live != items:                                       # forget the dead ones
                self._save(live)
            if key not in live:
                return None
            live[key]["last_used"] = time.time()
            self._save(live)
            return key[:16]

    def devices(self, password_hash: str) -> list[dict]:
        """Name and last use for each live device, newest use first. Never the token or its hash."""
        fp = password_fingerprint(password_hash)
        with self._lock:
            items = self._live(self._load(), fp)
        rows = [{"id": k[:16], "name": v.get("name", ""), "last_used": v.get("last_used", 0),
                 "created": v.get("created", 0)} for k, v in items.items()]
        return sorted(rows, key=lambda r: -r["last_used"])

    def remove(self, device_id: str) -> bool:
        with self._lock:
            items = self._load()
            hits = [k for k in items if len(device_id) >= 8 and k[:16] == device_id]
            for k in hits:
                del items[k]
            if hits:
                self._save(items)
            return bool(hits)

    def clear(self) -> None:
        with self._lock:
            self._save({})
