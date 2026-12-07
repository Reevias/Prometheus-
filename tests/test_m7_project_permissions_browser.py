"""M7 7.1 in a real browser: the project's Settings tab lists the tools, a change is saved."""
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

    from prometheus import projects as pj
    from prometheus.app import build_services
    from prometheus.auth import hash_password
    from prometheus.config import Settings
    from prometheus.models.fake import FakeProvider
    from prometheus.server import create_app

    fake = FakeProvider(lambda m, s: '{"steps": [], "answer": "ok"}', name="fake")
    settings = Settings(password_hash=hash_password(PASSWORD),
                        routes={"plan": ["fake"], "combine": ["fake"], "research": ["fake"], "private": ["fake"]})
    services = build_services(settings, providers={"fake": fake}, home=tmp_home.home)
    pj.ready(services.store)
    pid = services.store._write("INSERT INTO projects (name, folder, about, created) VALUES ('Demo', ?, '', ?)",
                                (str(tmp_home.home), time.time()))
    port = free_port()
    server = uvicorn.Server(uvicorn.Config(create_app(services), host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}", services, pid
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


def test_turn_a_tool_off_and_it_is_kept(browser, live):
    from prometheus.safety.permissions import ProjectRules

    base, services, pid = live
    pg = browser.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(base + "/login")
    pg.fill("input[name=password]", PASSWORD)
    pg.keyboard.press("Enter")
    pg.wait_for_url(lambda u: "/login" not in u)
    pg.goto(f"{base}/v3/projects/{pid}?tab=settings")
    assert "Tools in this project" in pg.inner_text("#tool-rules")
    row = pg.locator('[data-tool="web_fetch"] select')
    assert row.input_value() == "allow"
    row.select_option("off")
    for _ in range(40):
        if ProjectRules(services.store).explicit(pid):
            break
        time.sleep(0.1)
    assert ProjectRules(services.store).explicit(pid) == {"web_fetch": "off"}
    pg.reload()
    assert pg.locator('[data-tool="web_fetch"] select').input_value() == "off"
    assert pg.locator('[data-tool="clone_repo"] select option[value="allow"]').count() == 0   # never looser than today
    assert errors == []
