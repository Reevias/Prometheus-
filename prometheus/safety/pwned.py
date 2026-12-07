"""Password leak check via Have I Been Pwned Pwned Passwords range API (M7 step 7.7).

Only the first 5 uppercase hex characters of the SHA-1 hash leave this laptop, with ``Add-Padding: true``.
The password itself is never saved, logged, included in exceptions, or sent over the network.
"""
from __future__ import annotations

import hashlib
import hmac

import httpx

RANGE_URL = "https://api.pwnedpasswords.com/range/"
USER_AGENT = "Prometheus-Assistant/3.0"


def _parse_suffix_count(body: str, suffix: str) -> int:
    for line in body.splitlines():
        if ":" not in line:
            continue
        cand, _, raw_count = line.partition(":")
        if hmac.compare_digest(cand.strip().upper(), suffix):
            try:
                count = int(raw_count.strip())
            except ValueError:
                return 0
            return count if count > 0 else 0
    return 0


def check_password(password: str, *, client: httpx.Client | None = None, timeout: float = 10.0) -> dict:
    """Check `password` against HIBP Pwned Passwords range API without leaving the laptop with the password."""
    if not isinstance(password, str) or not password:
        raise ValueError("Enter a password to check.")
    digest = hashlib.sha1(password.encode("utf-8")).hexdigest().upper()
    del password
    prefix, suffix = digest[:5], digest[5:]
    del digest

    headers = {"Add-Padding": "true", "User-Agent": USER_AGENT}
    close_client = client is None
    http = client or httpx.Client(timeout=timeout, follow_redirects=False)
    try:
        resp = http.get(f"{RANGE_URL}{prefix}", headers=headers, timeout=timeout)
    except (httpx.TransportError, httpx.TimeoutException, OSError):
        return {
            "ok": False,
            "leaked": None,
            "count": 0,
            "message": "No internet connection (could not reach the leak check service). Nothing left this laptop.",
        }
    finally:
        if close_client:
            http.close()

    if resp.status_code != 200:
        return {
            "ok": False,
            "leaked": None,
            "count": 0,
            "message": f"The leak check service returned HTTP {resp.status_code}. Try again later.",
        }

    count = _parse_suffix_count(resp.text, suffix)
    if count > 0:
        return {"ok": True, "leaked": True, "count": count, "message": f"Found in {count} leaks: change it"}
    return {"ok": True, "leaked": False, "count": 0, "message": "Not found in known leaks"}
