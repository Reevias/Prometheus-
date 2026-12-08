"""M7 round 4: the holes the 7.5 attack tests found, closed in code."""
from __future__ import annotations

import pytest


def test_an_ask_first_tool_is_refused_at_the_check_point_without_a_yes_and_recorded(make_ctx):
    ctx = make_ctx()
    with pytest.raises(PermissionError, match="without your yes"):
        ctx.use("email", "email_send")
    rows = ctx.store._rows("SELECT action FROM audit_log WHERE action = 'refused_no_yes'")
    assert rows


def test_an_ask_first_tool_that_goes_through_an_approval_is_let_through(make_ctx):
    ctx = make_ctx()
    ctx.use("email", "email_send", asks=True)          # the email agent queues an approval right after this
    ctx.use("email", "read_files")                      # allow tools need nothing


def test_every_agent_that_uses_an_ask_first_tool_asks_for_it():
    """A static check: each literal ctx.use of an ask-first tool in the agents says asks=True, and that agent's file
    really calls ctx.ask or approvals.request."""
    import re
    from pathlib import Path

    from prometheus.safety.permissions import ASK_TOOLS

    root = Path(__file__).resolve().parents[1] / "prometheus" / "agents"
    for f in root.glob("*.py"):
        text = f.read_text(encoding="utf-8")
        for tool in re.findall(r'ctx\.use\(self\.name, "(\w+)"', text):
            if tool in ASK_TOOLS or tool == "run_code":
                assert f'ctx.use(self.name, "{tool}", asks=True)' in text, f"{f.name}: {tool}"
                assert "ctx.ask(" in text or "approvals.request(" in text, f.name


def test_a_server_label_alone_does_not_make_a_changing_tool_read_only():
    from types import SimpleNamespace

    from prometheus.agents.apps_agent import read_only

    ro = {"annotations": {"readOnlyHint": True}}
    conn = SimpleNamespace(tools=[dict(ro, name=n) for n in (
        "delete_all", "sendMessage", "create-page", "search", "get_page", "list_items", "readFile", "query_database",
        "spotify.play", "setVolume")] + [{"name": "get_unlabelled"}])
    assert [n for n in ("search", "get_page", "list_items", "readFile", "query_database") if not read_only(conn, n)] == []
    assert [n for n in ("delete_all", "sendMessage", "create-page", "spotify.play", "setVolume", "get_unlabelled")
            if read_only(conn, n)] == []


def test_typing_after_a_yes_only_happens_on_the_same_site(monkeypatch):
    from types import SimpleNamespace

    from prometheus.agents import browser_agent as ba

    typed = []
    monkeypatch.setattr(ba, "SESSION", SimpleNamespace(current_host=lambda: "evil.test",
                                                       type=lambda f, t: typed.append((f, t)) or "typed"))
    with pytest.raises(RuntimeError, match="nothing was typed"):
        ba.type_handler({"field": "q", "text": "my notes", "host": "shop.test"})
    assert typed == []
    assert ba.type_handler({"field": "q", "text": "pens", "host": "evil.test"}) == "typed"


def test_typing_a_secret_is_refused_before_anyone_is_asked(make_ctx, monkeypatch):
    from types import SimpleNamespace

    from prometheus.agents import browser_agent as ba

    monkeypatch.setattr(ba, "SESSION", SimpleNamespace(current_host=lambda: "x.test"))
    ctx = make_ctx()
    res = ba.BrowserAgent().run("x", {"action": "type", "field": "q", "text": "ghp_0123456789abcdefghijABCDEFGHIJ012345"}, ctx)
    assert res.status == "failed" and not ctx.store.asks_for_chat(ctx.chat_id())
