"""M7 fixes (7.0 findings F11-F16): STOP ALL reaches everything, and nothing new starts while stopped."""
from __future__ import annotations

import pytest

from prometheus.jobs.states import CANCELLED, PAUSED
from prometheus.jobs.store import JobStore
from prometheus.runtime import setup_local
from prometheus.runtime import cloudroom as cr
from prometheus.runtime.cloudroom_server import create_app
from prometheus.safety.killswitch import KillSwitch
from tests.test_v3_m6_cloudroom import TOKEN, Faulty, _until, move, yes


@pytest.fixture
def stoppable(tmp_path):
    runs = []

    def runner(task):
        runs.append(task["request_id"])
        code = task["code"]
        if "SLEEP" in code:
            import time
            time.sleep(float(code.split("SLEEP")[1].split()[0]))
        return {"ok": True, "output": "ran", "files": {}}

    app = create_app(TOKEN, tmp_path / "cloud", runner=runner)
    store = JobStore(tmp_path / "jobs.db")
    runtimes = setup_local(store)
    ks = KillSwitch()
    store_ks = ks
    ks.on_stop(lambda reason: store.pause_all(reason))          # what the app does first (jobs/limits.py)
    http = Faulty(app)
    cloud = cr.CloudroomRuntime(store, http, token=lambda: TOKEN, poll=0.01, waits=(0.05, 0.05, 0.05, 0.05),
                                killswitch=store_ks)
    runtimes.register(cloud)
    return runtimes, cloud, http, runs, ks


# -- F11: Cloudroom ----------------------------------------------------------------------------------------------
def test_stop_all_tells_render_to_stop_a_running_task_and_records_its_answer(stoppable):
    runtimes, cloud, http, runs, ks = stoppable
    job = runtimes.start(move(code="SLEEP 5 x", approval=yes(cloud, move(code="SLEEP 5 x"))))
    assert _until(lambda: cloud.status(job.id).payload.get("receipt"))
    ks.trigger("Stopped by the user")
    assert any(r.url.path.endswith("/cancel") for r in http.sent)
    done = cloud.status(job.id)
    assert done.state == CANCELLED
    assert done.payload.get("stop_sent", {}).get("answer") == "cancelled"


def test_stop_all_while_a_move_waits_for_its_receipt_sends_nothing_after_the_stop(stoppable):
    runtimes, cloud, http, runs, ks = stoppable
    http.fail_next = 3                                   # the link is down: the move is still waiting
    job = runtimes.start(move(approval=yes(cloud, move())))
    ks.trigger("Stopped by the user")
    http.fail_next = 0
    _until(lambda: False, seconds=0.5)                   # give the retry loop time to (wrongly) send
    assert runs == []
    assert cloud.status(job.id).state == CANCELLED


def test_a_receipt_that_arrives_after_stop_all_is_followed_by_a_cancel(stoppable):
    runtimes, cloud, http, runs, ks = stoppable
    real = http.request

    def stop_during_send(method, url, headers=None, content=None):
        resp = real(method, url, headers=headers, content=content)
        if method == "POST" and url == "/v1/tasks":
            ks.trigger("Stopped by the user")            # the owner presses STOP ALL while the answer is on its way
        return resp

    http.request = stop_during_send
    job = runtimes.start(move(code="SLEEP 3 x", approval=yes(cloud, move(code="SLEEP 3 x"))))
    assert _until(lambda: any(r.url.path.endswith("/cancel") for r in http.sent), seconds=3)
    assert cloud.status(job.id).state == CANCELLED


def test_a_cloudroom_job_cannot_be_resumed_while_stopped(stoppable):
    runtimes, cloud, http, runs, ks = stoppable
    ks.trigger("Stopped by the user")
    job = cloud.store.create_job(kind="cloudroom", title="t", payload={"where": "cloudroom"})
    cloud.store.set_state(job.id, "running")
    cloud.store.set_state(job.id, PAUSED)
    assert cloud.resume(job.id) is False
    assert cloud.status(job.id).state == PAUSED


def test_the_app_connects_cloudroom_to_stop_all(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from prometheus import app
    from prometheus import config
    from prometheus.memory.store import Store
    from prometheus.safety.approvals import Approvals

    monkeypatch.setattr(config, "get_secret", lambda name: TOKEN if name == "CLOUDROOM_TOKEN" else "")
    jobs = JobStore(tmp_path / "jobs.db")
    store = Store(tmp_path / "memory.db")
    ks = KillSwitch()
    services = SimpleNamespace(settings=SimpleNamespace(cloudroom_url="https://cloudroom.example"), jobs=jobs,
                               store=store, runtime=setup_local(jobs), approvals=Approvals(store, ks), killswitch=ks)
    assert app.connect_cloudroom(services) is True
    cloud = services.runtime.get("cloudroom")
    assert cloud.killswitch is ks and cloud.stop_all in ks._on_stop


# -- F12: programs that STOP ALL couldn't see ------------------------------------------------------------------
import os
import subprocess
import sys
import threading
import time

from prometheus.jobs import limits


@pytest.fixture
def stop_all(monkeypatch):
    ks = KillSwitch()
    monkeypatch.setattr(limits, "_KILLSWITCH", ks)
    ks.on_stop(limits.end_all)
    yield ks
    limits.end_all()


def _in_thread(fn, *args, **kw):
    out = {}

    def run():
        try:
            out["value"] = fn(*args, **kw)
        except BaseException as e:                     # noqa: BLE001
            out["error"] = e

    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t, out


def test_a_script_run_outside_a_task_graph_is_ended_by_stop_all(tmp_path, stop_all):
    from prometheus import sandbox

    t, out = _in_thread(sandbox.run_locked, "import time\ntime.sleep(30)\n", tmp_path, timeout=30)
    assert _until(lambda: limits.running_programs(), seconds=5)
    started = time.monotonic()
    stop_all.trigger("Stopped by the user")
    t.join(5)
    assert not t.is_alive() and time.monotonic() - started < 3
    assert limits.running_programs() == {}


@pytest.mark.skipif(sys.platform == "win32", reason="Linux process groups")
def test_a_script_gets_its_own_process_group_on_linux(tmp_path):
    from prometheus import sandbox

    res = sandbox.run_locked("import os\nprint(os.getpgrp() == os.getpid())\n", tmp_path, timeout=20)
    assert "True" in res.output


def test_an_mcp_server_is_ended_by_stop_all_and_gets_no_keys(tmp_path, stop_all, monkeypatch):
    from prometheus.connectors.mcp_client import StdioServer

    monkeypatch.setenv("SOME_API_KEY", "sk-should-not-leak-0123456789")
    monkeypatch.setenv("PLAIN_SETTING", "fine")
    seen = tmp_path / "env.txt"
    script = tmp_path / "server.py"
    script.write_text("import os, sys, time\n"
                      f"open({str(seen)!r}, 'w').write(','.join(os.environ))\n"
                      "time.sleep(30)\n")
    server = StdioServer(f'"{sys.executable}" "{script}"')
    assert _until(lambda: seen.exists() and seen.read_text(), seconds=10)
    names = seen.read_text().split(",")
    assert "SOME_API_KEY" not in names and "PLAIN_SETTING" in names
    stop_all.trigger("Stopped by the user")
    assert _until(lambda: server.proc.poll() is not None, seconds=5)


def test_a_git_clone_is_ended_by_stop_all(tmp_path, stop_all, monkeypatch):
    from prometheus.agents import repo_scout

    bindir = tmp_path / "bin"
    bindir.mkdir()
    fake = bindir / ("git.bat" if os.name == "nt" else "git")
    fake.write_text("@echo off\r\nping -n 30 127.0.0.1 >nul\r\n" if os.name == "nt"
                    else f"#!/bin/sh\nexec {sys.executable} -c 'import time; time.sleep(30)'\n")
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", str(bindir) + os.pathsep + os.environ.get("PATH", ""))
    t, out = _in_thread(repo_scout.clone_handler, {"url": "https://github.com/owner/repo"}, tmp_path / "q")
    assert _until(lambda: limits.running_programs(), seconds=5)
    stop_all.trigger("Stopped by the user")
    t.join(5)
    assert not t.is_alive() and "error" in out


def test_windows_sandbox_stops_waiting_when_everything_is_stopped(tmp_path, stop_all, monkeypatch):
    from prometheus import sandbox

    killed = []

    class FakeProc:
        pid = 999999

        def kill(self):
            killed.append(True)

        def poll(self):
            return None

    monkeypatch.setattr(sandbox.subprocess, "Popen", lambda *a, **k: FakeProc())
    monkeypatch.setattr(limits, "_end", lambda entry: killed.append(entry["pid"]))
    t, out = _in_thread(sandbox.run_windows_sandbox, "print(1)", tmp_path, timeout=60)
    time.sleep(0.3)
    stop_all.trigger("Stopped by the user")
    t.join(5)
    assert not t.is_alive() and isinstance(out.get("error"), OSError) and killed
