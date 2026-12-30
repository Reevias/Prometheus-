"""M9 9.4: GPU reading logic and "Copy a report". The Windows calls themselves are NOT VERIFIED here (see
docs/m9/ANTIGRAVITY_PROMPTS.md, prompt 4); these tests cover the parts that are plain Python."""
from __future__ import annotations

import sys

import pytest
from fastapi.testclient import TestClient

from prometheus import diagnostics
from prometheus.app import build_services
from prometheus.auth import hash_password
from prometheus.config import Settings
from prometheus.models.fake import FakeProvider
from prometheus.server import create_app
from prometheus.services import gpu_windows as g
from prometheus.services.telemetry import SystemTelemetryService

L = "luid_0x00000000_0x0000D3A5_phys_0"


def test_busiest_engine_type_is_the_adapter_load():
    engines = {f"pid_1_{L}_eng_0_engtype_3D": 30.0, f"pid_2_{L}_eng_0_engtype_3D": 25.0,
               f"pid_2_{L}_eng_1_engtype_VideoDecode": 10.0}
    assert g.adapter_loads(engines) == {"000000000000d3a5": 55.0}


def test_load_is_capped_at_100_and_junk_names_are_ignored():
    engines = {f"pid_1_{L}_eng_0_engtype_3D": 80.0, f"pid_2_{L}_eng_0_engtype_3D": 70.0, "total": 5.0,
               f"pid_3_{L}_eng_0_engtype_Copy": -1.0}
    assert g.adapter_loads(engines) == {"000000000000d3a5": 100.0}


def test_two_adapters_are_kept_apart():
    other = "luid_0x00000000_0x0000FFFF_phys_0"
    got = g.adapter_loads({f"pid_1_{L}_eng_0_engtype_3D": 5.0, f"pid_1_{other}_eng_0_engtype_3D": 60.0})
    assert got == {"000000000000d3a5": 5.0, "000000000000ffff": 60.0}


def test_memory_in_megabytes_per_adapter():
    assert g.adapter_memory({L: 3 * 1048576, "junk": 5}) == {"000000000000d3a5": 3.0}


@pytest.mark.skipif(sys.platform == "win32", reason="the Windows reader is only absent off Windows")
def test_off_windows_there_is_no_reading_and_no_made_up_number():
    assert g.WindowsGPU().read() is None
    t = SystemTelemetryService()
    t._nvidia = None
    assert t.get_gpu_info() is None


@pytest.mark.skipif(sys.platform != "win32", reason="needs real Windows")
def test_on_windows_the_reader_never_crashes_and_gives_none_or_a_real_percentage():
    r = g.WindowsGPU()
    import time
    results = []
    for _ in range(3):
        results.append(r.read())
        time.sleep(1.1)
    assert results[0] is None                                    # first sample can't be a rate
    for got in results[1:]:
        assert got is None or 0 <= got["percent"] <= 100


def make(tmp_home):
    fake = FakeProvider(lambda m, s: '{"steps": [], "answer": "hi"}', name="fake")
    settings = Settings(password_hash=hash_password("pw12345678"),
                        routes={"plan": ["fake"], "combine": ["fake"], "research": ["fake"], "private": ["fake"]})
    return build_services(settings, providers={"fake": fake}, home=tmp_home.home)


def test_the_report_has_no_key_values_no_chat_text_and_no_home_path(tmp_home, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-SECRETVALUE1234567890abcdef")
    services = make(tmp_home)
    chat = services.store.create_chat("My secret diary chat")
    services.store.add_message(chat, "user", "my private sentence about Alice")
    services.jobs.create_job("task", "Private job title")
    text = diagnostics.build_report(services, SystemTelemetryService())
    assert "SECRETVALUE" not in text and "private sentence" not in text and "Private job title" not in text
    assert str(tmp_home.home) not in text and "Health check" in text and "GPU:" in text


def test_a_report_that_would_contain_a_secret_is_refused(tmp_home, monkeypatch):
    services = make(tmp_home)
    monkeypatch.setattr(diagnostics, "version", lambda: "x", raising=False)
    import prometheus.launcher as launcher
    monkeypatch.setattr(launcher, "version", lambda: "sk-ant-api03-AAAAAAAAAAAAAAAAAAAAAAAAAAAA")
    with pytest.raises(diagnostics.ReportBlocked):
        diagnostics.build_report(services)


def test_report_endpoint_needs_login_and_returns_plain_text(tmp_home):
    services = make(tmp_home)
    client = TestClient(create_app(services), base_url="http://127.0.0.1")
    assert client.get("/api/v3/report", follow_redirects=False).status_code in (303, 307, 401)
    client.post("/login", data={"password": "pw12345678"})
    r = client.get("/api/v3/report")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/plain") and "Prometheus diagnostics" in r.text
