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
