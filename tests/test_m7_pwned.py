"""Step 7.7: Has my password leaked? (k-anonymity range check against HIBP Pwned Passwords)."""
from __future__ import annotations

import hashlib
import logging

import httpx
import pytest

from tests.conftest import login


def test_pwned_sends_only_five_hex_chars_and_padding_header_when_leaked():
    from prometheus.safety import pwned

    secret = "hunter2-example-secret-99"
    sha1 = hashlib.sha1(secret.encode("utf-8")).hexdigest().upper()
    prefix, suffix = sha1[:5], sha1[5:]
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((str(request.url), dict(request.headers)))
        body = f"00000000000000000000000000000000000:0\r\n{suffix}:42\r\n"
        return httpx.Response(200, text=body)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    res = pwned.check_password(secret, client=client)

    assert len(seen) == 1
    url, hdrs = seen[0]
    assert url == f"https://api.pwnedpasswords.com/range/{prefix}"
    assert len(url.rsplit("/", 1)[-1]) == 5
    assert secret not in url and sha1 not in url and suffix not in url
    low_hdrs = {k.lower(): v for k, v in hdrs.items()}
    assert low_hdrs.get("add-padding") == "true"
    assert low_hdrs.get("user-agent")
    assert res["ok"] is True and res["leaked"] is True and res["count"] == 42
    assert res["message"] == "Found in 42 leaks: change it"
    assert secret not in repr(res)


def test_pwned_ignores_zero_count_padding_entries():
    from prometheus.safety import pwned

    secret = "uniquely-safe-phrase-987654"
    suffix = hashlib.sha1(secret.encode("utf-8")).hexdigest().upper()[5:]

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=f"{suffix}:0\r\nFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF:10\r\n")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    res = pwned.check_password(secret, client=client)
    assert res["ok"] is True and res["leaked"] is False and res["count"] == 0
    assert res["message"] == "Not found in known leaks"
    assert secret not in repr(res)


def test_pwned_offline_reports_plain_message_without_leaking_password():
    from prometheus.safety import pwned

    secret = "offline-secret-pass-01"

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Network unreachable", request=request)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    res = pwned.check_password(secret, client=client)
    assert res["ok"] is False and res["leaked"] is None
    assert "no internet" in res["message"].lower() or "connection" in res["message"].lower()
    assert secret not in repr(res)


def test_security_page_button_requires_login_csrf_limits_and_never_logs_password(app_client, monkeypatch, caplog):
    from prometheus.safety import pwned

    client, services = app_client()
    secret = "VerySensitivePass!2026"
    calls = []

    def fake_check(password: str, **_kw):
        calls.append(len(password))
        return {"ok": True, "leaked": False, "count": 0, "message": "Not found in known leaks"}

    monkeypatch.setattr(pwned, "check_password", fake_check)

    # Unauthenticated POST refused
    assert client.post("/security/pwned", data={"password": secret}).status_code == 401
    assert calls == []

    csrf = login(client)
    page = client.get("/security")
    assert page.status_code == 200
    assert "type='password'" in page.text or 'type="password"' in page.text
    assert "/security/pwned" in page.text

    # Missing CSRF refused
    assert client.post("/security/pwned", data={"password": secret}).status_code == 403
    assert calls == []

    # Empty password rejected cleanly
    assert client.post("/security/pwned", data={"password": ""}, headers={"X-CSRF-Token": csrf}).status_code == 400
    assert calls == []

    # Valid CSRF triggers check once, clears/hides password in response, logs, and audit rows
    with caplog.at_level(logging.DEBUG):
        r = client.post("/security/pwned", data={"password": secret}, headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200
    assert r.json()["message"] == "Not found in known leaks"
    assert secret not in r.text
    assert secret not in caplog.text
    assert len(calls) == 1

    rows = services.store.audit_log(10)
    assert any(row["action"] == "leak check run" for row in rows)
    audit_blob = repr(rows)
    assert secret not in audit_blob
    assert hashlib.sha1(secret.encode("utf-8")).hexdigest().upper() not in audit_blob

    # Empty check above consumed 1 limiter slot, valid check 1 slot -> 3 remaining of 5
    for _ in range(3):
        assert client.post("/security/pwned", data={"password": secret}, headers={"X-CSRF-Token": csrf}).status_code == 200
    limited = client.post("/security/pwned", data={"password": secret}, headers={"X-CSRF-Token": csrf})
    assert limited.status_code == 429


def test_nothing_runs_without_button_and_chat_directs_to_security_page(app_client, monkeypatch):
    from prometheus.models.fake import FakeProvider
    from prometheus.safety import pwned

    fake_ai = FakeProvider(['{"steps": []}'], name="fake")
    client, services = app_client(providers=[fake_ai])
    called = []
    monkeypatch.setattr(pwned, "check_password", lambda *a, **kw: called.append(1) or {})

    chat_id = services.store.create_chat("leak check test")
    out = services.orchestrator.run(chat_id, "has my password leaked?")
    assert out.answer == "Use the button on the Security page"
    assert fake_ai.calls == []
    assert called == []
