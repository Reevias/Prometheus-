"""Other apps connected through MCP (Notion, Slack, Spotify, home devices…): call one of their tools."""
from __future__ import annotations

import json

from prometheus.agents.base import Agent, AgentContext, StepResult, register, untrusted
from prometheus.connectors.mcp_client import MCPError, looks_like_change

MANAGER = None          # set by the app (one ConnectionManager for everything)
def read_only(conn, tool: str) -> bool:
    """Read-only only when the server says so AND the tool's name doesn't say it changes something."""
    check = getattr(conn, "read_only", None)
    if callable(check):
        labelled = check(tool)
    else:
        t = next((t for t in (getattr(conn, "tools", None) or []) if t.get("name") == tool), {})
        labelled = (t.get("annotations") or {}).get("readOnlyHint")
    return bool(labelled) and not looks_like_change(tool)


@register
class AppsAgent(Agent):
    name = "apps"
    description = ("Other apps the owner connected (listed under 'Connected apps' when there are any). Actions: "
                   "tools (app = which app: lists what it can do), call (app, tool, arguments = JSON object). Tools "
                   "that change something are asked in the chat first.")
    tools = {"read_files", "mcp_write"}
    required_inputs = ("action",)

    def run(self, goal: str, inputs: dict, ctx: AgentContext) -> StepResult:
        ctx.use(self.name, "read_files")
        if MANAGER is None:
            return StepResult("failed", "Connections aren't set up.")
        action = str(inputs.get("action") or "").strip().lower()
        app = str(inputs.get("app") or inputs.get("server") or "").strip()
        try:
            conn = MANAGER.get(app)
            if action == "tools":
                listed = "\n".join(f"- {t.get('name')}: {' '.join(str(t.get('description') or '').split())[:160]}"
                                   for t in conn.tools)
                return StepResult("done", f"{conn.name} can:\n" + untrusted(listed, f"{conn.name}'s own tool list"))
            if action != "call":
                return StepResult("failed", "I can: tools (what an app can do) or call (use one of its tools).")
            tool = str(inputs.get("tool") or "").strip()
            raw = inputs.get("arguments") or {}
            try:
                arguments = raw if isinstance(raw, dict) else json.loads(str(raw) or "{}")
            except ValueError:
                return StepResult("failed", "The tool's arguments must be a JSON object.")
            payload = {"app": conn.name, "tool": tool, "arguments": arguments}
            if read_only(conn, tool):
                try:                                       # M7 F5: a read is recorded too (never the arguments' words)
                    ctx.store.audit("apps", "mcp_read", {"app": conn.name, "tool": tool, "task": ctx.task_id})
                except Exception:
                    pass
                return StepResult("done", untrusted(conn.call(tool, arguments), f"{conn.name}/{tool}"))
            ctx.use(self.name, "mcp_write", asks=True)               # M7 F1: a change in another app is its own tool
            try:                                           # the request is recorded too (never the arguments' words)
                ctx.store.audit("apps", "mcp_write_asked", {"app": conn.name, "tool": tool, "task": ctx.task_id})
            except Exception:
                pass
            shown = json.dumps(arguments)[:200]
            return ctx.ask("mcp_call", f"Let {conn.name} do '{tool}' with {shown}", payload,
                           exact=f"{conn.name}:{tool}", broad=f"{conn.name}:*",
                           broad_label=f"Any change through {conn.name}",
                           waiting=f"{conn.name} wants to '{tool}'. Allow it below in the chat?")
        except MCPError as e:
            return StepResult("failed", str(e))


def mcp_call_handler(payload: dict) -> str:
    try:
        conn = MANAGER.get(str(payload.get("app", "")))
        return untrusted(conn.call(str(payload.get("tool", "")), payload.get("arguments") or {}),
                         f"{payload.get('app')}/{payload.get('tool')}")
    except MCPError as e:
        raise RuntimeError(str(e)) from e
