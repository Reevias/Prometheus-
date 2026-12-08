"""M7 F21 / A27: on Linux a program that leaves its process group with setsid() is still ended."""
import asyncio
import os
import sys
import time

import pytest

from prometheus.actions.terminal import AsyncTerminal
from prometheus.jobs import limits

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Linux clean-up; Windows uses the Job Object")

ESCAPER = r"""
import os, sys, time
pid = os.fork()
if pid == 0:
    os.setsid()                       # leaves the command's process group
    open(sys.argv[1], "w").write(str(os.getpid()))
    time.sleep(60)
    os._exit(0)
time.sleep(float(sys.argv[2]))
"""


def _alive(pid: int) -> bool:
    import psutil

    try:
        return psutil.Process(pid).status() != psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return False


def _wait_pid(path, timeout=5.0) -> int:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if path.exists() and path.read_text().strip():
            return int(path.read_text())
        time.sleep(0.05)
    raise AssertionError("the escaper never started")


def _policy(tmp_path):
    class P:
        def check_read(self, p):
            from pathlib import Path
            return Path(p).resolve()
    return P()


def test_setsid_child_of_a_finished_command_is_ended(tmp_path):
    script = tmp_path / "esc.py"
    script.write_text(ESCAPER)
    out = tmp_path / "pid.txt"
    asyncio.run(AsyncTerminal(_policy(tmp_path)).execute(
        [sys.executable, str(script), str(out), "0.5"], cwd=tmp_path, timeout=20))
    pid = _wait_pid(out)
    time.sleep(0.3)
    assert not _alive(pid), "a setsid() child outlived its finished command"


def test_stop_all_ends_a_setsid_child(tmp_path):
    script = tmp_path / "esc.py"
    script.write_text(ESCAPER)
    out = tmp_path / "pid.txt"

    async def run():
        task = asyncio.create_task(AsyncTerminal(_policy(tmp_path)).execute(
            [sys.executable, str(script), str(out), "30"], cwd=tmp_path, timeout=40))
        for _ in range(100):
            if out.exists() and out.read_text().strip():
                break
            await asyncio.sleep(0.05)
        pid = int(out.read_text())
        assert _alive(pid)
        assert limits.end_all("test") >= 1
        await asyncio.sleep(0.5)
        alive = _alive(pid)
        await asyncio.wait_for(task, 10)
        return alive

    assert asyncio.run(run()) is False


def test_tag_reaches_an_orphan_whose_parent_is_gone(tmp_path):
    """The leader already exited and nothing links the orphan to it any more: only its mark finds it."""
    import subprocess

    tag = limits.new_tag()
    script = tmp_path / "esc.py"
    script.write_text(ESCAPER)
    out = tmp_path / "pid.txt"
    env = dict(os.environ, **{limits.TAG_VAR: tag})
    leader = subprocess.Popen([sys.executable, str(script), str(out), "0"], env=env, start_new_session=True)
    leader.wait(10)
    pid = _wait_pid(out)
    assert _alive(pid)
    limits.end_tree_posix(leader.pid, leader.pid, tag, created=None)
    time.sleep(0.3)
    assert not _alive(pid)


def test_reused_pid_children_are_never_walked():
    assert limits._descendants(os.getpid(), created=0.0) == []
    assert limits._descendants(os.getpid(), created=None) == []


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="prlimit is Linux only")
def test_memory_cap_on_linux(tmp_path):
    import resource
    import subprocess

    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(5)"])
    try:
        assert limits.cap_memory_posix(p.pid, 1536 * 1024 * 1024) is True
        assert resource.prlimit(p.pid, resource.RLIMIT_AS)[1] == 1536 * 1024 * 1024
    finally:
        p.kill()
        p.wait()
    assert limits.cap_memory_posix(os.getpid(), None) is False
