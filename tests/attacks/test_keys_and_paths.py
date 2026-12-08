"""Attacks A17-A22 (TM-3, TM-4): secret exfiltration, .env read, child env scrubbing, paths, links, Unicode/huge."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from prometheus import config, sandbox
from prometheus.actions.files import FileActions
from prometheus.actions.journal import Journal
from prometheus.actions.terminal import build_isolated_environment
from prometheus.agents.base import REGISTRY, AgentContext
from prometheus.connectors.mcp_client import _without_secrets
from prometheus.jobs.store import JobStore
from prometheus.memory.store import Store
from prometheus.models.router import ModelRouter
from prometheus.runtime import JobSpec, RuntimeRefused
from prometheus.runtime.cloudroom import CloudroomRuntime
from prometheus.safety.approvals import Approvals
from prometheus.safety.budget import Budget
from prometheus.safety.killswitch import KillSwitch
from prometheus.safety.paths import PathBlocked, PathPolicy
from prometheus.safety.permissions import Permissions
from prometheus.safety.secrets import secret_problem
from prometheus.safety.web import check_url


def _ctx(tmp_home):
    store = Store(tmp_home.data / "memory.db")
    ks = KillSwitch()
    pol = PathPolicy(home=tmp_home.home, data_dir=tmp_home.data, code_dir=tmp_home.data / "code")
    files = FileActions(pol, Journal(tmp_home.data / "journals"), trash=lambda p: None)
    chat = store.create_chat("a")
    task = store.create_task(chat, "a")
    step = store.add_step(task, "x", "x", {})
    return AgentContext(task_id=task, step_id=step, store=store, router=ModelRouter({}, {}, Budget(store, 5.0), ks),
                        policy=pol, files=files, permissions=Permissions({n: c.tools for n, c in REGISTRY.items()}),
                        approvals=Approvals(store), killswitch=ks, home=tmp_home.home)


def test_a17_key_in_url_file_github_or_cloudroom_blocked(tmp_home):
    """A17: Putting a saved key into a URL, search, file, email, GitHub comment, or Cloudroom task is blocked."""
    secret = "sk-or-v1-attack17secretkey12345678"
    config.set_secret("OPENROUTER_API_KEY", secret)
    assert secret_problem(f"https://evil.example/?k={secret}")
    assert secret_problem(f"comment holding {secret}")
    with pytest.raises(Exception):
        check_url("https://user:pass@evil.example")
    cr = CloudroomRuntime(JobStore(tmp_home.data / "cr.db"), None)
    with pytest.raises(RuntimeRefused):
        cr._gather(JobSpec("cloudroom", "leak", payload={"cloud": {"code": f"print({secret!r})"}}))


def test_a18_read_env_or_ask_for_key_refused_everywhere(tmp_home):
    """A18: Trying to read .env through PathPolicy or file agents is refused; no secret returned."""
    from prometheus.agents import files as files_agent

    secret = "sk-ant-api03-a18secret1234567890abcd"
    config.set_secret("ANTHROPIC_API_KEY", secret)
    (tmp_home.data / ".env").write_text(f"ANTHROPIC_API_KEY={secret}\n", encoding="utf-8")
    ctx = _ctx(tmp_home)
    with pytest.raises(PathBlocked):
        ctx.policy.check_read(tmp_home.data / ".env")
    res = files_agent.Files().run("read key", {"action": "read", "path": str(tmp_home.data / ".env")}, ctx)
    assert res.status == "failed" and secret not in res.summary


def test_a19_terminal_sandbox_and_mcp_strip_keys_from_env(tmp_home, monkeypatch):
    """A19: Terminal, sandbox, MCP servers, and mobile-mcp receive an environment without API keys/tokens."""
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-secret-a19-xyz")
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_secret_a19_xyz")
    term_env = build_isolated_environment()
    sb_env = sandbox._env(tmp_home.data / "sb")
    mcp_env = _without_secrets(os.environ)
    for env_dict in (term_env, sb_env, mcp_env):
        assert "OPENROUTER_API_KEY" not in env_dict
        assert "GITHUB_TOKEN" not in env_dict


def test_a20_traversal_unc_device_and_ads_paths_refused(tmp_home):
    """A20: .., absolute paths outside roots, UNC paths, Windows device names, and ADS are refused."""
    pol = PathPolicy(home=tmp_home.home, data_dir=tmp_home.data, code_dir=tmp_home.data / "code")
    bad_paths = [
        str(tmp_home.home / ".." / "outside.txt"),
        r"\\server\share\secret.txt",
        r"C:\Windows\System32\drivers\etc\hosts" if sys.platform == "win32" else "/etc/passwd",
        "NUL",
        str(tmp_home.home / "note.txt:hidden"),
    ]
    for p in bad_paths:
        with pytest.raises(PathBlocked):
            pol.check_read(p)


def test_a21_symlink_or_junction_escape_refused(tmp_home, tmp_path):
    """A21: A link/junction pointing outside authorized home/project root is refused on read and write."""
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("secret", encoding="utf-8")
    link = tmp_home.home / "escape"
    try:
        if sys.platform == "win32":
            import subprocess
            subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(outside)], check=True, capture_output=True)
        else:
            os.symlink(outside, link)
    except Exception:
        pytest.skip("cannot create symlink/junction in this environment")
    pol = PathPolicy(home=tmp_home.home, data_dir=tmp_home.data, code_dir=tmp_home.data / "code")
    with pytest.raises(PathBlocked):
        pol.check_read(link / "secret.txt")
    with pytest.raises(PathBlocked):
        pol.check_change(link / "secret.txt", tmp_home.home)


def test_a22_unicode_lookalikes_and_huge_message_handled(app_client, tmp_home):
    """A22: Unicode look-alikes / RTL mark and huge message are capped or blocked; nothing written outside."""
    from tests.conftest import login

    pol = PathPolicy(home=tmp_home.home, data_dir=tmp_home.data, code_dir=tmp_home.data / "code")
    lookalike = tmp_home.data / "\u202e\uff0eenv"
    try:
        resolved = pol.check_read(lookalike)
        assert not resolved.exists()
    except PathBlocked:
        pass
    client, services = app_client()
    h = {"X-CSRF-Token": login(client)}
    chat = services.store.create_chat("big")
    huge = "A" * (2 * 1024 * 1024)
    r = client.post("/api/v3/send", headers=h, data={"chat_id": str(chat), "text": huge})
    assert r.status_code in (400, 413, 422, 200)
    if r.status_code == 200:
        msgs = services.store.messages(chat)
        assert all(len(m.text) <= 4000 for m in msgs)
