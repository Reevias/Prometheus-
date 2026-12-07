"""Which agent may use which tool, and which tools need the user's yes."""
from __future__ import annotations

from enum import Enum

ALLOW_TOOLS = {"read_files", "move_files", "web_search", "web_fetch", "call_model", "github_search", "open_link",
               "system_read", "system_change", "github_read", "settings_read"}   # laptop actions: owner chose "do it, then tell me"
ASK_TOOLS = {"clone_repo", "apply_patch", "generate_media", "open_other", "open_local", "cloud_agent", "github_write", "settings_write",
             "email_send", "mcp_write"}


# M7 7.1: the tools an owner can set per project, in plain words. A project rule can only make a tool stricter.
PROJECT_TOOLS = {
    "read_files": "Read your files", "move_files": "Make, move and rename files", "web_search": "Search the web",
    "web_fetch": "Open web pages", "call_model": "Ask an AI model", "github_search": "Search GitHub",
    "github_read": "Read GitHub", "github_write": "Change things on GitHub", "clone_repo": "Download a repository",
    "open_link": "Open links", "open_other": "Open other links", "open_local": "Open files and folders",
    "system_read": "Read the laptop's state", "system_change": "Change laptop settings and apps",
    "settings_read": "Read Prometheus settings", "settings_write": "Change Prometheus settings",
    "apply_patch": "Change Prometheus's own code", "generate_media": "Make pictures or sound",
    "cloud_agent": "Use the cloud coding agent", "email_send": "Send email",
    "mcp_write": "Change things in your connected apps", "run_code": "Run code and your own tools",
}
MODES = ("allow", "ask", "off")
_STRICT = {"allow": 0, "ask": 1, "off": 2}
RULES_SCHEMA = """CREATE TABLE IF NOT EXISTS project_tool_rules (project_id INTEGER NOT NULL, tool TEXT NOT NULL,
    mode TEXT NOT NULL, PRIMARY KEY (project_id, tool))"""


class Decision(Enum):
    ALLOW = "allow"
    ASK = "ask"
    DENY = "deny"


class Permissions:
    def __init__(self, agent_tools: dict[str, set[str]]):
        self.agent_tools = {k: set(v) for k, v in agent_tools.items()}

    def check(self, agent: str, tool: str, project_mode: str | None = None) -> Decision:
        """The global rule, made stricter (never looser) by the project's rule when there is one."""
        if tool not in self.agent_tools.get(agent, set()):
            return Decision.DENY
        base = Decision.ASK if tool in ASK_TOOLS else Decision.ALLOW if tool in ALLOW_TOOLS else Decision.ASK
        if project_mode == "off":
            return Decision.DENY
        if project_mode == "ask":
            return Decision.ASK
        return base                                   # "allow" or no rule: the global rule stands


def base_mode(tool: str) -> str:
    """Today's rule for a tool: "allow" or "ask"."""
    return "allow" if tool in ALLOW_TOOLS else "ask"


class ProjectRules:
    """Each project's tool rules, kept in Prometheus's database. A project with no rows uses today's rules."""

    def __init__(self, store):
        self.store = store
        self._ready = False

    def _ensure(self) -> None:
        if not self._ready:
            with self.store._lock:
                self.store._db.execute(RULES_SCHEMA)
                self.store._db.commit()
            self._ready = True

    def explicit(self, project_id: int) -> dict[str, str]:
        self._ensure()
        return {r["tool"]: r["mode"] for r in self.store._rows(
            "SELECT tool, mode FROM project_tool_rules WHERE project_id = ?", (int(project_id),))}

    def mode(self, project_id: int, tool: str) -> str | None:
        """The project's own rule for a tool, or None."""
        if not project_id:
            return None
        return self.explicit(project_id).get(tool)

    def effective(self, project_id: int, tool: str) -> str:
        """allow / ask / off after stacking the project's rule on today's: the stricter of the two."""
        base, own = base_mode(tool), self.mode(project_id, tool) or "allow"
        return base if _STRICT[base] >= _STRICT[own] else own

    def set(self, project_id: int, tool: str, mode: str) -> None:
        """mode "default" puts the tool back to today's rule. Only known tools and modes are accepted."""
        if tool not in PROJECT_TOOLS:
            raise ValueError("That isn't a tool Prometheus knows.")
        if mode != "default" and mode not in MODES:
            raise ValueError("Pick allowed, asks or off.")
        self._ensure()
        if mode == "default" or _STRICT[mode] <= _STRICT[base_mode(tool)]:    # not stricter than today's: no row
            self.store._write("DELETE FROM project_tool_rules WHERE project_id = ? AND tool = ?", (int(project_id), tool))
            return
        self.store._write("INSERT OR REPLACE INTO project_tool_rules (project_id, tool, mode) VALUES (?, ?, ?)",
                          (int(project_id), tool, mode))

    def clear(self, project_id: int) -> None:
        self._ensure()
        self.store._write("DELETE FROM project_tool_rules WHERE project_id = ?", (int(project_id),))

    def listing(self, project_id: int) -> list[dict]:
        """Every tool, in plain words, with what applies now and the choices the owner has (never looser than today)."""
        own = self.explicit(project_id)
        rows = []
        for tool, label in PROJECT_TOOLS.items():
            base = base_mode(tool)
            choices = [m for m in MODES if _STRICT[m] >= _STRICT[base]]
            rows.append({"tool": tool, "label": label, "mode": self.effective(project_id, tool), "base": base,
                         "choices": choices, "set": tool in own})
        return rows
