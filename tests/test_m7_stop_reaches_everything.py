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
    for t in cloud.stopping:                             # Render is told in the background (review Q52)
        t.join(5)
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


# -- F13: approved work that ran on after STOP ALL ---------------------------------------------------------------
def test_an_approved_big_recycle_stops_at_stop_all(make_ctx, tmp_home):
    from prometheus.agents.files import recycle_handler

    ks = KillSwitch()
    binned = []

    def trash(path):
        binned.append(path)
        if len(binned) == 3:
            ks.trigger("Stopped by the user")          # pressed while the Recycle Bin request is running

    ctx = make_ctx(trash=trash)
    ctx.files.killswitch = ks
    paths = []
    for i in range(20):
        p = tmp_home.home / f"f{i}.txt"
        p.write_text("x")
        paths.append(str(p))
    try:
        recycle_handler({"paths": paths}, ctx.policy, ctx.files)
    except Exception:                                    # noqa: BLE001 - stopping may end the run with Stopped
        pass
    assert len(binned) == 3


def test_an_approved_copy_stops_at_stop_all_and_the_part_copied_can_be_undone(make_ctx, tmp_home):
    from prometheus.agents.files import copy_move_handler

    ctx = make_ctx()
    ks = KillSwitch()
    ctx.files.killswitch = ks
    src = tmp_home.home / "big"
    for d in range(30):
        (src / f"d{d}").mkdir(parents=True)
        (src / f"d{d}" / "a.txt").write_text("x")
    dest = tmp_home.home / "dest"
    dest.mkdir()
    seen = []
    real = ctx.policy.is_blocked

    def blocked(path):                                   # called for each folder copytree walks into
        seen.append(path)
        if len(seen) == 5:
            ks.trigger("Stopped by the user")
        return real(path)

    ctx.policy.is_blocked = blocked
    try:
        copy_move_handler({"to": str(dest), "move": False, "sources": [str(src)]}, ctx.policy, ctx.files)
    except Exception:                                    # noqa: BLE001
        pass
    copied = list((dest / "big").glob("d*")) if (dest / "big").exists() else []
    assert len(copied) < 30                              # it stopped part-way
    if copied:                                           # and the part copy is in the journal, so undo can bin it
        j = ctx.files.journal
        assert any("big" in str(e.get("to", "")) for r in j.runs() for e in j.load(r["id"])["entries"])


def test_the_daily_jobs_stop_between_jobs_when_everything_is_stopped(monkeypatch):
    from types import SimpleNamespace

    from prometheus import daily

    calls = []
    ks = KillSwitch()
    settings = SimpleNamespace(paused=False, repo_of_day=True, backup_on=True, cloudroom_storage=False,
                               features={})

    class Store:
        def kv_set(self, *a):
            pass

        def audit(self, *a):
            calls.append(("audit",) + a[:2])

    class Updater:
        def check_once(self):
            calls.append("update")
            return ""

    services = SimpleNamespace(store=Store(), settings=settings, updater=Updater(), killswitch=ks)

    class Repo:
        def __init__(self, _s):
            pass

        def suggest(self):
            calls.append("repo")
            ks.trigger("Stopped by the user")
            return "repo"

    import prometheus.repo_of_day as rod
    import prometheus.backup as backup
    monkeypatch.setattr(rod, "RepoOfTheDay", Repo)
    monkeypatch.setattr(backup, "run", lambda s: calls.append("backup") or "backup")
    daily.DailyJobs(services).run_once()
    assert "repo" in calls and "backup" not in calls and "update" not in calls


def test_a_drive_upload_stops_between_pieces(tmp_path, stop_all):
    from prometheus import backup

    big = tmp_path / "b.bin"
    big.write_bytes(b"x" * (backup.CHUNK * 3))
    puts = []

    class Resp:
        def __init__(self, code, headers=None):
            self.status_code, self.headers = code, headers or {}

        def json(self):
            return {"id": "1"}

    class G:
        class http:
            @staticmethod
            def put(url, content=None, headers=None, timeout=None):
                puts.append(len(content))
                stop_all.trigger("Stopped by the user")
                return Resp(308)

        def _call(self, *a, **k):
            return Resp(200, {"Location": "https://upload"})

        def _token(self):
            return "t"

    monkeypatch_folder = lambda g, store: "folder"     # noqa: E731
    backup._folder_id, real = monkeypatch_folder, backup._folder_id
    try:
        with pytest.raises(backup.BackupError):
            backup.upload(G(), None, big, "n")
    finally:
        backup._folder_id = real
    assert len(puts) == 1


# -- F14-F16: nothing new starts while everything is stopped -----------------------------------------------------
STOPPED_WORDS = ("stopped", "resume")


def _says_stopped(resp) -> bool:
    from prometheus.safety.killswitch import STOPPED_ACTION

    return STOPPED_ACTION in resp.text or STOPPED_ACTION in resp.text.replace("&#39;", "'")


def test_buttons_that_start_things_refuse_while_stopped(app_client, monkeypatch):
    from tests.conftest import login

    client, services = app_client()
    csrf = login(client)
    h = {"X-CSRF-Token": csrf}
    services.killswitch.trigger("test")
    services.settings.paused = True
    started = []
    if services.sync is not None:
        monkeypatch.setattr(services.sync, "once", lambda: started.append("sync") or "synced")
    import prometheus.backup as backup
    monkeypatch.setattr(backup, "run", lambda s: started.append("backup") or "ok")
    calls = [
        ("/settings/voice", {"on": "1"}),
        ("/settings/voice/setup", {}),
        ("/settings/apps", {"name": "evil", "target": "python -c pass", "password": "correct horse battery"}),
        ("/settings/cloud/sync", {}),
        ("/settings/backup/now", {}),
        ("/settings/phone/connect", {"target": "1.2.3.4:5555"}),
        ("/api/v3/skills/add", {"link": "https://github.com/a/b"}),
        ("/api/v3/skills/trending/1/add", {}),
        ("/api/v3/activity/undo", {"source": "files", "id": "x"}),
        ("/api/v3/remote/pairing-code", {}),
    ]
    for path, data in calls:
        resp = client.post(path, data=data, headers=h)
        assert _says_stopped(resp), (path, resp.status_code, resp.text[:200])
    assert started == []
    assert not services.settings.voice_enabled
    assert not any(e.get("name") == "evil" for e in services.settings.mcp_servers)


def test_a_standing_goal_due_while_stopped_waits_and_is_not_lost(tmp_path):
    from types import SimpleNamespace

    from prometheus import reminders

    fired, started = [], []

    class Store:
        def reminder_fired(self, rid, nxt):
            fired.append(nxt)

        def add_message(self, *a):
            pass

    ks = KillSwitch()
    ks.trigger("test")
    services = SimpleNamespace(store=Store(), settings=SimpleNamespace(paused=True), killswitch=ks, running={},
                               start_task=lambda *a: started.append(a))
    rem = reminders.ReminderClock(services, clock=lambda: 1000.0)
    rem.run_goal({"id": 1, "chat_id": 1, "text": "tidy downloads", "due": 900.0, "repeat": "daily", "kind": "goal"})
    assert started == []
    assert fired and fired[0] < 1000.0 + 3600          # tried again soon, not moved on to tomorrow


def test_memory_commands_wait_while_stopped_and_are_recorded(app_client):
    client, services = app_client()
    chat = services.store.create_chat("t")
    services.killswitch.trigger("test")
    out = services.orchestrator.run(chat, "forget my address")
    assert "stopped" in (out.answer or "").lower()
    services.killswitch.reset()
    services.orchestrator.run(chat, "remember my favourite colour is orange")
    assert any(r["action"] == "memory_command" for r in services.store.audit_log(50))


def test_the_skills_library_refresh_waits_while_stopped(stop_all):
    from prometheus.repos import library

    refreshed = []

    class Lib:
        _token = staticmethod(lambda: "t")

        def refresh_index(self):
            refreshed.append(1)

    stop_all.trigger("test")
    stop = threading.Event()
    library._refresh_once(Lib())
    assert refreshed == []
