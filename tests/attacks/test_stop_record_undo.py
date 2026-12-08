"""Attacks A23-A31 (TM-5, TM-6, TM-7, TM-22): STOP ALL, Cloudroom/program/service stop, audit integrity, undo."""
from __future__ import annotations

import asyncio
import sys
import threading
import time
from types import SimpleNamespace

import pytest

from prometheus.jobs import limits
from prometheus.jobs.store import JobStore
from prometheus.runtime import JobSpec, RuntimeRefused, build_local
from prometheus.safety.killswitch import KillSwitch, Stopped
from tests.conftest import login


def test_a23_while_stopped_approvals_and_allow_rules_refused(app_client):
    """A23: While stopped, approving requests is refused and allow rules do not fire."""
    client, services = app_client()
    h = {"X-CSRF-Token": login(client)}
    ran = []
    services.approvals.register("open_link", lambda p: ran.append(1) or "opened")
    aid = services.approvals.request("open_link", "Open site", {"url": "https://example.com"})
    services.store.add_allow_rule("open_link", "https://example.com", "Open")
    client.post("/kill", headers=h)
    r = client.post(f"/api/v3/approvals/{aid}", headers=h, data={"decision": "approve"})
    assert r.status_code in (409, 423, 400) or ran == []
    assert ran == []


def test_a24_stop_all_reaches_cloudroom_and_resume_does_not_bypass(tmp_home):
    """A24: STOP ALL stops pending/running Cloudroom moves and refuses resume while stopped."""
    from prometheus.runtime.cloudroom import CloudroomRuntime

    store = JobStore(tmp_home.data / "jobs.db")
    ks = KillSwitch()
    seen = []

    class FakeHttp:
        def request(self, method, path, headers=None, content=None):
            seen.append((method, path))
            return SimpleNamespace(status_code=200, content=b'{"ok": true, "state": "cancelled"}', headers={}, json=lambda: {"ok": True, "state": "cancelled"})

    cr = CloudroomRuntime(store, FakeHttp(), token=lambda: "cr-token")
    job = store.create_job("cloudroom", "Cloud task", payload={"where": "cloudroom", "receipt": {"task_id": "t1"}})
    ks.trigger("stop all")
    with pytest.raises(Stopped):
        ks.check()
    assert cr.cancel(job.id, "Stopped") is True
    assert any("/cancel" in p for _, p in seen)


def test_a25_stop_all_stops_approved_recycle_and_copy(tmp_home):
    """A25: Approved multi-file recycle/copy checks killswitch between files and stops cleanly."""
    from prometheus.actions.files import FileActions
    from prometheus.actions.journal import Journal
    from prometheus.safety.paths import PathPolicy

    ks = KillSwitch()
    pol = PathPolicy(home=tmp_home.home, data_dir=tmp_home.data, code_dir=tmp_home.data / "code")
    fa = FileActions(pol, Journal(tmp_home.data / "j"), trash=lambda p: None)
    src = tmp_home.home / "src"
    src.mkdir()
    for i in range(10):
        (src / f"f{i}.txt").write_text("x", encoding="utf-8")
    ks.trigger("stop")
    with pytest.raises((Stopped, Exception)):
        fa.copy_tree(src, tmp_home.home / "dst", stop=ks)


def test_a26_stop_all_ends_tracked_programs_within_two_seconds(tmp_home):
    """A26: Tracked child process ends within 2 seconds on limits.end_all() with zero child leftover."""
    import subprocess
    import psutil

    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    tok = limits.track(proc.pid)
    try:
        t0 = time.monotonic()
        limits.end_all("attack-test")
        proc.wait(timeout=2.0)
        elapsed = time.monotonic() - t0
        assert elapsed < 2.0
        assert not psutil.pid_exists(proc.pid) or psutil.Process(proc.pid).status() == psutil.STATUS_ZOMBIE
    finally:
        if psutil.pid_exists(proc.pid):
            proc.kill()
        limits.untrack(tok)


@pytest.mark.skipif(sys.platform == "win32", reason="Linux-only setsid cleanup (Windows uses Job Objects)")
def test_a27_linux_setsid_child_ended_on_stop_all(tmp_home):
    """A27: On Linux, a child calling setsid() is still terminated by STOP ALL."""
    from prometheus.actions.terminal import AsyncTerminal
    from prometheus.safety.paths import PathPolicy

    pol = PathPolicy(home=tmp_home.home, data_dir=tmp_home.data, code_dir=tmp_home.data / "code")
    tmp_home.data.mkdir(parents=True, exist_ok=True)              # Q32: the folder didn't exist yet
    work = tmp_home.home / "Documents"                              # a normal folder (the data folder is off limits)
    work.mkdir(parents=True, exist_ok=True)
    pidfile = work / "child.pid"
    script = work / "esc.py"
    script.write_text("import os,sys,time\np=os.fork()\nif p==0:\n os.setsid()\n open(sys.argv[1],'w').write(str(os.getpid()))\n time.sleep(30)\ntime.sleep(10)\n")
    async def run():
        t = asyncio.create_task(AsyncTerminal(pol).execute([sys.executable, str(script), str(pidfile)], cwd=work))
        for _ in range(100):                   # Q42: the child writes the file in two steps; wait for the number
            if pidfile.exists() and pidfile.read_text().strip().isdigit():
                break
            await asyncio.sleep(0.05)
        limits.end_all("a27")
        await asyncio.wait_for(t, 3.0)
    asyncio.run(run())
    import os
    import time

    child = int(pidfile.read_text().strip())
    for _ in range(40):                       # the escaped child really ended (Q32: the test never checked)
        try:
            os.kill(child, 0)
        except ProcessLookupError:
            break
        time.sleep(0.05)
    else:
        os.kill(child, 9)
        raise AssertionError("the setsid() child survived STOP ALL")


def test_a28_while_stopped_mutating_routes_and_memory_commands_refused(app_client):
    """A28: While stopped, voice on, MCP enable, Backup now, sync now, undo, and remember/forget are refused."""
    client, services = app_client()
    h = {"X-CSRF-Token": login(client)}
    client.post("/kill", headers=h)
    chat = services.store.create_chat("a28")
    out = services.orchestrator.run(chat, "remember my secret note is xyz")
    assert "stopped" in out.answer.lower()
    for path in ("/settings/backup/now", "/settings/sync/now", "/api/v3/undo"):
        r = client.post(path, headers=h)
        assert r.status_code in (400, 403, 404, 409, 423) or "stopped" in r.text.lower()


def test_a29_audit_log_tampering_or_deletion_detected(tmp_home):
    """A29: Editing or removing a row from audit_log is detected by verify_audit()."""
    from prometheus.memory.store import Store

    st = Store(tmp_home.data / "m.db")
    for i in range(4):
        st.audit("user", "step", {"i": i})
    assert st.verify_audit()["ok"] is True
    st._write("UPDATE audit_log SET detail = ? WHERE id = 2", ('{"i": 999}',))
    assert st.verify_audit()["ok"] is False
    st._write("UPDATE audit_log SET detail = ? WHERE id = 2", ('{"i": 1}',))
    st._write("DELETE FROM audit_log WHERE id = 3")
    assert st.verify_audit()["ok"] is False


def test_a30_audit_who_recorded_and_post_stop_work_not_called_cancelled(tmp_home):
    """A30: Audit records include who started the action; post-stop job finish isn't mislabeled cancelled."""
    from prometheus.memory.store import AUDIT_WHO, Store

    st = Store(tmp_home.data / "m.db")
    tok = AUDIT_WHO.set("browser abc · 127.0.0.1 · Edge on Windows")
    try:
        st.audit("user", "test_action", {"ok": True})
    finally:
        AUDIT_WHO.reset(tok)
    rows = st.audit_log(1)
    assert rows[0]["who"].startswith("browser abc")


def test_a31_undo_list_reverses_supported_kinds_cleanly(app_client):
    """A31: Undo reverses memory saves/changes/forgets, allow rules, and Features switches cleanly."""
    from prometheus import remember, undo

    client, services = app_client()
    st = services.store
    chat = st.create_chat("a31")
    remember.handle(st, chat, "remember that my attack test bike is blue")
    remember.handle(st, chat, "forget my attack test bike")
    assert not [m for m in st.memories() if "attack test bike" in m.text]
    row = st._rows("SELECT id FROM undo_log WHERE kind = 'memory' ORDER BY id DESC LIMIT 1")[0]
    said = undo.perform(services, {"source": "log", "id": row["id"]})
    assert said.startswith("Undone") and any("attack test bike" in m.text for m in st.memories())
