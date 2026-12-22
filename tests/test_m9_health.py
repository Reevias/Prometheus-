"""M9 9.1: the health check says what is wrong, plainly, and never says "ok" for something it couldn't read."""
from __future__ import annotations

import time
from types import SimpleNamespace

from fastapi.testclient import TestClient

from prometheus import selfcheck
from prometheus.app import build_services
from prometheus.auth import hash_password
from prometheus.config import Settings
from prometheus.models.fake import FakeProvider
from prometheus.server import create_app


def make(tmp_home, **kw):
    fake = FakeProvider(lambda m, s: '{"steps": [], "answer": "hi"}', name="fake")
    kw.setdefault("password_hash", hash_password("pw12345678"))
    settings = Settings(routes={"plan": ["fake"], "combine": ["fake"], "research": ["fake"], "private": ["fake"]}, **kw)
    return build_services(settings, providers={"fake": fake}, home=tmp_home.home)


def by_id(checks):
    return {c.id: c for c in checks}


def test_a_fresh_install_has_no_broken_part(tmp_home):
    services = make(tmp_home)
    checks = by_id(selfcheck.run_checks(services))
    assert checks["database"].status == selfcheck.OK
    assert checks["audit"].status == selfcheck.OK
    assert checks["models"].status == selfcheck.OK
    assert checks["password"].status == selfcheck.OK
    assert selfcheck.overall(list(checks.values())) != selfcheck.FAIL


def test_every_check_has_a_title_and_a_plain_fix_when_not_ok(tmp_home):
    services = make(tmp_home, password_hash="")
    for c in selfcheck.run_checks(services):
        assert c.title and c.detail
        if c.status in (selfcheck.WARN, selfcheck.FAIL):
            assert c.fix, f"{c.id} says there is a problem but not what to do"


def test_no_password_is_a_warning(tmp_home):
    services = make(tmp_home, password_hash="")
    assert by_id(selfcheck.run_checks(services))["password"].status == selfcheck.WARN


def test_no_ai_that_can_answer_is_a_failure(tmp_home):
    services = make(tmp_home)
    services.router.providers["fake"].available = lambda: False
    c = by_id(selfcheck.run_checks(services))["models"]
    assert c.status == selfcheck.FAIL and "Ollama" in c.fix


def test_low_disk_space_warns_and_very_low_fails(tmp_home, monkeypatch):
    services = make(tmp_home)
    gb = 1024 ** 3
    for free, want in ((3 * gb, selfcheck.WARN), (gb // 2, selfcheck.FAIL), (50 * gb, selfcheck.OK)):
        monkeypatch.setattr(selfcheck.shutil, "disk_usage", lambda p, f=free: SimpleNamespace(free=f, total=100 * gb, used=0))
        assert by_id(selfcheck.run_checks(services))["disk"].status == want


def test_a_job_running_for_a_day_is_called_stuck(tmp_home):
    services = make(tmp_home)
    now = time.time()
    j = services.jobs.create_job("task", "Sort my downloads")
    services.jobs.set_state(j.id, "running")
    services.jobs.update_job(j.id, started=now - 30 * 3600)
    c = by_id(selfcheck.run_checks(services, now=now))["jobs"]
    assert c.status == selfcheck.WARN and "Sort my downloads" in c.detail


def test_a_stopped_prometheus_says_how_to_resume(tmp_home):
    services = make(tmp_home)
    services.killswitch.trigger("test")
    c = by_id(selfcheck.run_checks(services))["stop"]
    assert c.status == selfcheck.WARN and "Resume" in c.fix


def test_a_check_that_crashes_is_unknown_not_ok(tmp_home, monkeypatch):
    services = make(tmp_home)
    monkeypatch.setattr(selfcheck, "_disk", lambda s: 1 / 0)
    c = by_id(selfcheck.run_checks(services))["disk"]
    assert c.status == selfcheck.UNKNOWN
    assert selfcheck.overall([c]) == selfcheck.UNKNOWN          # unknown never counts as ok


def test_cloud_copy_judged_from_its_last_sync(tmp_home):
    services = make(tmp_home, cloud_url="http://100.1.2.3:8000")
    now = time.time()
    assert by_id(selfcheck.run_checks(services, now=now))["cloud"].status == selfcheck.UNKNOWN
    services.store.kv_set("sync_since", now - 60)
    assert by_id(selfcheck.run_checks(services, now=now))["cloud"].status == selfcheck.OK
    services.store.kv_set("sync_since", now - 3 * 86400)
    assert by_id(selfcheck.run_checks(services, now=now))["cloud"].status == selfcheck.WARN


def test_no_cloud_and_no_phone_is_fine_because_they_are_optional(tmp_home):
    services = make(tmp_home)
    c = by_id(selfcheck.run_checks(services))
    assert c["cloud"].status == c["phone"].status == selfcheck.OK


def test_key_values_never_appear_in_the_report(tmp_home, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-SECRETVALUE1234567890")
    services = make(tmp_home)
    text = selfcheck.render_text(selfcheck.run_checks(services))
    assert "SECRETVALUE" not in text and "OpenRouter" in text


def test_worst_problems_come_first(tmp_home):
    services = make(tmp_home, password_hash="")
    statuses = [selfcheck.ORDER[c.status] for c in selfcheck.run_checks(services)]
    assert statuses == sorted(statuses)


def test_the_command_line_does_not_claim_the_app_workers_are_running(tmp_home):
    services = make(tmp_home)
    c = by_id(selfcheck.run_checks(services, live=False))["workers"]
    assert c.status == selfcheck.UNKNOWN


def test_system_page_has_a_health_tab_and_an_api(tmp_home):
    services = make(tmp_home)
    client = TestClient(create_app(services), base_url="http://127.0.0.1")
    assert client.post("/login", data={"password": "pw12345678"}, follow_redirects=False).status_code in (200, 302, 303)
    page = client.get("/v3/system?tab=health")
    assert page.status_code == 200 and "Memory database" in page.text and "What to do" in page.text or "Memory database" in page.text
    api = client.get("/api/v3/health").json()
    assert {"checks", "overall", "headline"} <= set(api) and api["checks"]


def test_prometheus_health_command_prints_and_exits_zero_when_nothing_is_broken(tmp_home, capsys, monkeypatch):
    from prometheus import cli

    monkeypatch.setattr(cli, "load_settings", lambda: Settings(password_hash=hash_password("pw12345678"),
                                                               routes={"plan": ["x"]}))
    monkeypatch.setattr("prometheus.models.router.ModelRouter.status_detail",
                        lambda self: [{"name": "x", "available": True, "local": False, "resting": False, "reason": "", "minutes_left": 0}])
    code = cli.main(["health"])
    out = capsys.readouterr().out
    assert code == 0 and "Memory database" in out
