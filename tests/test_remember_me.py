"""M7 7.6: remember-me login. A random device token (only its hash is stored), 30 days, a device list on the
security page, removal one by one or everywhere, and a password change that logs every device out."""
import hashlib
import json
from dataclasses import replace

from conftest import login
from fastapi.testclient import TestClient

from prometheus.auth import DEVICE_SECONDS, DeviceTokens, hash_password

PASSWORD = "correct horse battery"
BASE = "http://127.0.0.1:8000"


def _remember(client):
    resp = client.post("/login", data={"password": PASSWORD, "remember": "on"}, follow_redirects=False,
                       headers={"user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0 Safari/537.36"})
    assert resp.status_code == 303, resp.text
    return resp


def _stolen(client):
    """A different browser that only has the device cookie (no session)."""
    thief = TestClient(client.app, base_url=BASE)
    thief.cookies.set("prom_device", client.cookies.get("prom_device"))
    return thief


def _csrf(client):
    return {"X-CSRF-Token": client.cookies.get("csrf_token")}


def _my_device_id(client):
    row = next(r for r in client.get("/security").text.split("<li ")[1:] if "(this device)" in r)
    return row.split("data-device='")[1].split("'")[0]


def _forget_sessions(client):
    client.app.state.sessions._items.clear()
    client.cookies.delete("prom_session")


# ---- the token store ----------------------------------------------------------------------------------------

def test_only_the_hash_is_stored(tmp_path):
    store = DeviceTokens(tmp_path / "devices.json")
    token = store.issue("Chrome on Windows", "pw1")
    text = (tmp_path / "devices.json").read_text(encoding="utf-8")
    assert token not in text
    assert hashlib.sha256(token.encode()).hexdigest() in text
    assert len(token) >= 40
    assert store.issue("x", "pw1") != token                       # random each time


def test_token_lasts_30_days_then_fails(tmp_path, monkeypatch):
    import time as _t
    now = [1_000_000.0]
    monkeypatch.setattr(_t, "time", lambda: now[0])
    store = DeviceTokens(tmp_path / "devices.json")
    token = store.issue("d", "pw1")
    assert DEVICE_SECONDS == 30 * 24 * 3600
    now[0] += DEVICE_SECONDS - 5
    assert store.check(token, "pw1") is not None
    now[0] += 3 * 24 * 3600                                       # a check slides nothing: 30 days from login
    assert store.check(token, "pw1") is None


def test_changed_password_fails_every_token(tmp_path):
    store = DeviceTokens(tmp_path / "devices.json")
    a, b = store.issue("a", "old"), store.issue("b", "old")
    assert store.check(a, "new") is None and store.check(b, "new") is None
    assert store.devices("new") == []


def test_junk_token_and_broken_file(tmp_path):
    path = tmp_path / "devices.json"
    path.write_text("{not json", encoding="utf-8")
    store = DeviceTokens(path)
    assert store.check("", "pw") is None and store.check("nope", "pw") is None
    assert store.issue("d", "pw")                                 # a broken file is replaced, not a crash


# ---- the login page and the cookie --------------------------------------------------------------------------

def test_login_page_has_the_box(app_client):
    client, _ = app_client()
    page = client.get("/login").text
    assert "name='remember'" in page and "Remember this device" in page


def test_cookie_is_secure_http_only_30_days(app_client):
    client, _ = app_client()
    resp = client.post("/login", data={"password": PASSWORD, "remember": "on"}, follow_redirects=False,
                       headers={"x-forwarded-proto": "https"})
    cookie = next(c for c in resp.headers.get_list("set-cookie") if c.startswith("prom_device="))
    low = cookie.lower()
    assert "httponly" in low and "secure" in low and "samesite=strict" in low
    assert f"max-age={DEVICE_SECONDS}" in low


def test_no_box_no_cookie(app_client):
    client, _ = app_client()
    login(client)
    assert client.cookies.get("prom_device") is None


def test_wrong_password_never_remembers(app_client):
    client, _ = app_client()
    resp = client.post("/login", data={"password": "nope", "remember": "on"}, follow_redirects=False)
    assert resp.status_code == 401 and "prom_device" not in resp.headers.get("set-cookie", "")


# ---- using it ------------------------------------------------------------------------------------------------

def test_remembered_device_gets_in_without_password(app_client):
    client, _ = app_client()
    _remember(client)
    _forget_sessions(client)                                      # the 12 hours are over / the app restarted
    assert client.get("/health", follow_redirects=True).json()["ok"] is True


def test_remembered_device_page_visit_restores_session(app_client):
    client, _ = app_client()
    _remember(client)
    _forget_sessions(client)
    resp = client.get("/health", follow_redirects=False)
    assert resp.status_code == 303 and resp.headers["location"] == "/health"
    assert client.cookies.get("prom_session") and client.cookies.get("csrf_token")


def test_post_with_only_a_device_cookie_is_refused(app_client):
    client, _ = app_client()
    _remember(client)
    thief = _stolen(client)
    assert thief.post("/logout").status_code == 401               # a device cookie alone never does a POST


def test_removed_device_cookie_fails(app_client):
    client, _ = app_client()
    _remember(client)
    thief = _stolen(client)
    dev_id = _my_device_id(client)
    assert client.post(f"/security/devices/{dev_id}/remove", headers=_csrf(client)).status_code == 200
    assert thief.get("/health", follow_redirects=False).status_code == 303
    assert thief.get("/health", follow_redirects=False).headers["location"] == "/login"


def test_expired_device_cookie_fails(app_client, monkeypatch):
    import time as _t
    client, _ = app_client()
    _remember(client)
    thief = _stolen(client)
    real = _t.time
    monkeypatch.setattr(_t, "time", lambda: real() + DEVICE_SECONDS + 60)
    resp = thief.get("/health", follow_redirects=False)
    assert resp.status_code == 303 and resp.headers["location"] == "/login"


def test_password_change_logs_every_device_out(app_client):
    client, services = app_client()
    _remember(client)
    other = TestClient(client.app, base_url=BASE)
    _remember(other)
    _forget_sessions(client)
    _forget_sessions(other)
    services.settings = replace(services.settings, password_hash=hash_password("a brand new password"))
    for c in (client, other):
        resp = c.get("/health", follow_redirects=False)
        assert resp.status_code == 303 and resp.headers["location"] == "/login"


def test_password_changed_on_disk_by_the_command_line(app_client, tmp_home):
    """`prometheus init` changes the password in another program; the running copy must notice."""
    from prometheus.config import save_settings
    client, services = app_client()
    _remember(client)
    _forget_sessions(client)
    save_settings(replace(services.settings, password_hash=hash_password("changed in a terminal")))
    resp = client.get("/health", follow_redirects=False)
    assert resp.status_code == 303 and resp.headers["location"] == "/login"


def test_logout_forgets_this_device(app_client):
    client, _ = app_client()
    _remember(client)
    thief = _stolen(client)
    client.post("/logout", headers=_csrf(client))
    assert thief.get("/health", follow_redirects=False).headers["location"] == "/login"


# ---- the security page ---------------------------------------------------------------------------------------

def test_security_page_lists_devices_without_secrets(app_client, tmp_home):
    client, _ = app_client()
    _remember(client)
    page = client.get("/security").text
    assert "Chrome on Windows" in page and "this device" in page.lower() and "Log out everywhere" in page
    token = client.cookies.get("prom_device")
    assert token not in page and hashlib.sha256(token.encode()).hexdigest() not in page


def test_security_page_needs_login(app_client):
    client, _ = app_client()
    assert client.get("/security", follow_redirects=False).status_code == 303
    assert client.post("/security/logout-all", follow_redirects=False).status_code == 401


def test_remove_one_keeps_the_other(app_client):
    client, _ = app_client()
    _remember(client)
    other = TestClient(client.app, base_url=BASE)
    _remember(other)
    mine = _my_device_id(client)
    client.post(f"/security/devices/{mine}/remove", headers=_csrf(client))
    _forget_sessions(client)
    _forget_sessions(other)
    assert client.get("/health", follow_redirects=False).headers["location"] == "/login"
    assert other.get("/health", follow_redirects=True).json()["ok"] is True


def test_log_out_everywhere(app_client):
    client, _ = app_client()
    _remember(client)
    other = TestClient(client.app, base_url=BASE)
    _remember(other)
    assert client.post("/security/logout-all", headers=_csrf(client)).status_code == 200
    for c in (client, other):
        assert c.get("/health", follow_redirects=False).headers["location"] == "/login"
    data = json.loads((client.app.state.devices.path).read_text(encoding="utf-8"))
    assert data == {} or data.get("devices") in ({}, [])


def test_removing_an_unknown_device_is_harmless(app_client):
    client, _ = app_client()
    login(client)
    assert client.post("/security/devices/nothere/remove", headers=_csrf(client)).status_code == 404
