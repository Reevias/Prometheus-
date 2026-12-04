"""M7 7.6 in a real browser: tick "Remember this device", lose the session, still get in; remove the device on the
security page and the old cookie stops working."""
from __future__ import annotations

import os
import socket
import threading
import time

import pytest

sync_api = pytest.importorskip("playwright.sync_api")
PASSWORD = "correct horse battery"


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.fixture
def live(tmp_home):
    import uvicorn

    from prometheus.app import build_services
    from prometheus.auth import hash_password
    from prometheus.config import Settings
    from prometheus.models.fake import FakeProvider
    from prometheus.server import create_app

    fake = FakeProvider(lambda m, s: '{"steps": [], "answer": "ok"}', name="fake")
    settings = Settings(password_hash=hash_password(PASSWORD),
                        routes={"plan": ["fake"], "combine": ["fake"], "research": ["fake"], "private": ["fake"]})
    services = build_services(settings, providers={"fake": fake}, home=tmp_home.home)
    app = create_app(services)
    port = free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}", app
    server.should_exit = True
    thread.join(5)


@pytest.fixture
def browser():
    pw = sync_api.sync_playwright().start()
    try:
        exe = os.environ.get("PROMETHEUS_CHROMIUM") or ("/opt/pw-browsers/chromium"
                                                         if os.path.exists("/opt/pw-browsers/chromium") else "")
        b = pw.chromium.launch(executable_path=exe) if exe else pw.chromium.launch()
    except Exception as e:
        pw.stop()
        pytest.skip(f"Chromium isn't available here: {e}")
    yield b
    b.close()
    pw.stop()


def _log_in(pg, base, remember):
    pg.goto(base + "/login")
    pg.fill("input[name=password]", PASSWORD)
    if remember:
        pg.check("input[name=remember]")
    pg.keyboard.press("Enter")
    pg.wait_for_url(lambda u: "/login" not in u)


def test_remember_then_remove(browser, live):
    base, app = live
    ctx = browser.new_context()
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    assert "Remember this device" in (pg.goto(base + "/login") and pg.inner_text("label.remember"))
    _log_in(pg, base, remember=True)
    device = next(c for c in ctx.cookies() if c["name"] == "prom_device")
    assert device["httpOnly"] and device["sameSite"] == "Strict"
    assert 29 * 86400 < device["expires"] - time.time() <= 30 * 86400 + 60

    ctx.clear_cookies(name="prom_session")                  # the 12 hours are over
    app.state.sessions.drop_all()
    pg.goto(base + "/health")
    assert "/login" not in pg.url                           # the device cookie got it back in

    pg.goto(base + "/security")
    assert "Chrome" in pg.inner_text(".device-list") or "Linux" in pg.inner_text(".device-list")
    assert "this device" in pg.inner_text(".device-list")
    pg.click(".device-list button")
    pg.wait_for_selector("text=No remembered devices.")
    assert "No remembered devices." in pg.inner_text(".device-list")

    stolen = browser.new_context()
    stolen.add_cookies([{"name": "prom_device", "value": device["value"], "url": base}])
    sp = stolen.new_page()
    sp.goto(base + "/health")
    assert "/login" in sp.url                               # the removed device's cookie no longer works
    assert errors == []
    ctx.close()
    stolen.close()


def test_log_out_everywhere_button(browser, live):
    base, app = live
    ctx = browser.new_context()
    pg = ctx.new_page()
    _log_in(pg, base, remember=True)
    pg.goto(base + "/security")
    pg.click("text=Log out everywhere")
    pg.wait_for_url(lambda u: "/login" in u)
    pg.goto(base + "/health")
    assert "/login" in pg.url
    ctx.close()
