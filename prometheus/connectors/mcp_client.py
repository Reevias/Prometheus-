"""A small client for MCP (Model Context Protocol) servers, the common plug-in format for AI tools.

Two kinds of server: a command run on this laptop (talks over stdin/stdout, e.g. `npx -y @notionhq/notion-mcp-server`)
or a web address (streamable HTTP). Only what Prometheus needs: start, list tools, call a tool.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import threading

import httpx

from prometheus.safety.web import shared_client

PROTOCOL = "2025-06-18"
CLIENT = {"name": "prometheus", "version": "1.4"}
CALL_TIMEOUT = 120


# M7 round 4 (A11, F5): "read-only" is the outside server's own label. A tool whose name says it changes something is
# never taken as read-only, whatever the label says, so it asks first like any other change.
CHANGE_WORDS = re.compile(r"(?:^|[_\-.\s]|(?<=[a-z])(?=[A-Z]))(?:delete|remove|rm|drop|destroy|erase|purge|wipe|clear|"
                          r"kill|stop|create|add|insert|new|make|update|edit|modify|patch|put|set|write|save|upload|"
                          r"send|post|publish|share|invite|move|rename|copy|archive|trash|reset|run|exec|execute|"
                          r"install|uninstall|enable|disable|toggle|play|pause|buy|pay|order|transfer|approve|merge|"
                          r"close|open|lock|unlock|turn)(?=$|[_\-.\s]|[A-Z])", re.I)


def looks_like_change(tool: str) -> bool:
    return bool(CHANGE_WORDS.search(tool or ""))


class MCPError(Exception):
    pass


_SECRET_WORDS = ("KEY", "TOKEN", "SECRET", "PASSWORD", "AUTH", "CREDENTIAL", "PRIVATE")


def _without_secrets(environ) -> dict:
    """The laptop's environment without anything that looks like a key: an outside server (mobile-mcp from npm and
    the like) gets only the secret its own entry names (M7 F12)."""
    return {k: v for k, v in environ.items() if not any(w in k.upper() for w in _SECRET_WORDS)}


class StdioServer:
    """A server started as a local command. Its secrets go in environment variables, never in the command line."""

    def __init__(self, command: str, env: dict | None = None):
        argv = shlex.split(command, posix=os.name != "nt")
        if os.name == "nt":       # Windows splitting keeps the quotes: "C:\Program Files\x.exe" → C:\Program Files\x.exe
            argv = [a[1:-1] if len(a) >= 2 and a[0] == a[-1] and a[0] in "\"'" else a for a in argv]
        if not argv:
            raise MCPError("The server needs a command.")
        exe = shutil.which(argv[0])
        if exe:
            argv[0] = exe
        from prometheus.jobs import limits

        if limits.stop_requested():
            raise MCPError("Everything is stopped. Resume first.")
        kw = {"start_new_session": True} if os.name != "nt" else {}
        self._tag = limits.new_tag() if os.name != "nt" else None
        mark = {limits.TAG_VAR: self._tag} if self._tag else {}     # Linux: setsid() children carry it (review Q18)
        try:
            self.proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                         env={**_without_secrets(os.environ), **(env or {}), **mark}, text=True,
                                         encoding="utf-8", bufsize=1, **kw)
        except OSError as e:
            raise MCPError(f"Couldn't start '{argv[0]}' ({e.strerror or e}). Is it installed?") from e
        # Stop all ends it, with everything it started (npx -> node) (M7 F12)
        self._program = limits.track(self.proc.pid, pgid=None if os.name == "nt" else self.proc.pid, tag=self._tag)
        self._id = 0
        self._lock = threading.Lock()

    def request(self, method: str, params: dict | None = None, timeout: float = CALL_TIMEOUT):
        with self._lock:
            self._id += 1
            mid = self._id
            self._send({"jsonrpc": "2.0", "id": mid, "method": method, "params": params or {}})
            result: dict = {}

            def read():
                while True:
                    line = self.proc.stdout.readline()
                    if not line:
                        return
                    try:
                        msg = json.loads(line)
                    except ValueError:
                        continue
                    if msg.get("id") == mid:
                        result.update(msg)
                        return

            t = threading.Thread(target=read, daemon=True)
            t.start()
            t.join(timeout)
            if not result:
                raise MCPError(f"The server didn't answer '{method}' in time.")
            if "error" in result:
                raise MCPError(str(result["error"].get("message", result["error"]))[:300])
            return result.get("result", {})

    def notify(self, method: str, params: dict | None = None) -> None:
        with self._lock:
            self._send({"jsonrpc": "2.0", "method": method, "params": params or {}})

    def _send(self, msg: dict) -> None:
        if self.proc.poll() is not None:
            raise MCPError("The server has stopped.")
        self.proc.stdin.write(json.dumps(msg) + "\n")
        self.proc.stdin.flush()

    def close(self) -> None:
        from prometheus.actions.terminal import kill_process_tree
        from prometheus.jobs import limits

        try:
            self.proc.terminate()
        except Exception:
            pass
        if os.name == "nt":                # terminate() ends only npx/cmd; node underneath was left running
            kill_process_tree(self.proc.pid)
        elif getattr(self, "_tag", None):    # Linux: its group and anything still carrying its mark (review Q18)
            limits.end_tree_posix(self.proc.pid, self.proc.pid, self._tag)
        limits.untrack(getattr(self, "_program", None))


class HttpServer:
    """A server at a web address (streamable HTTP). A token, if any, is sent as a Bearer header."""

    def __init__(self, url: str, token: str = "", http: httpx.Client | None = None):
        from urllib.parse import urlsplit

        try:
            parts = urlsplit(url)
            local = parts.scheme == "http" and parts.hostname in ("127.0.0.1", "localhost") and "@" not in parts.netloc
        except ValueError:
            parts, local = None, False
        if parts is None or not (local or (parts.scheme == "https" and parts.hostname)):
            raise MCPError("Use an https:// address (or a local http://127.0.0.1 one).")
        self.url, self.token = url, token
        self.http = http or shared_client(timeout=CALL_TIMEOUT)
        self.session = ""
        self._id = 0

    def _post(self, body: dict):
        headers = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json",
                   "MCP-Protocol-Version": PROTOCOL}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        if self.session:
            headers["Mcp-Session-Id"] = self.session
        try:
            resp = self.http.post(self.url, json=body, headers=headers)
        except httpx.HTTPError as e:
            raise MCPError(f"Couldn't reach the server ({type(e).__name__}).") from e
        if resp.status_code in (401, 403):
            raise MCPError("The server refused the token.")
        if resp.status_code >= 400:
            raise MCPError(f"The server answered with error {resp.status_code}.")
        self.session = resp.headers.get("Mcp-Session-Id", self.session)
        return resp

    def request(self, method: str, params: dict | None = None, timeout: float = CALL_TIMEOUT):
        self._id += 1
        resp = self._post({"jsonrpc": "2.0", "id": self._id, "method": method, "params": params or {}})
        text = resp.text
        if "text/event-stream" in resp.headers.get("content-type", ""):
            msgs = [json.loads(l[5:]) for l in text.splitlines() if l.startswith("data:") and l[5:].strip()]
            msg = next((m for m in msgs if m.get("id") == self._id), msgs[-1] if msgs else {})
        else:
            msg = json.loads(text or "{}")
        if "error" in msg:
            raise MCPError(str(msg["error"].get("message", msg["error"]))[:300])
        return msg.get("result", {})

    def notify(self, method: str, params: dict | None = None) -> None:
        try:
            self._post({"jsonrpc": "2.0", "method": method, "params": params or {}})
        except MCPError:
            pass

    def close(self) -> None:
        pass


class Connection:
    """One connected server: started once, its tools listed, then called by name."""

    def __init__(self, name: str, server):
        self.name, self.server = name, server
        self.tools: list[dict] = []

    def start(self) -> list[dict]:
        self.server.request("initialize", {"protocolVersion": PROTOCOL, "capabilities": {}, "clientInfo": CLIENT})
        self.server.notify("notifications/initialized")
        tools, cursor = [], None
        for _ in range(10):
            page = self.server.request("tools/list", {"cursor": cursor} if cursor else {})
            tools += page.get("tools", [])
            cursor = page.get("nextCursor")
            if not cursor:
                break
        self.tools = tools
        return tools

    def read_only(self, tool: str) -> bool:
        t = next((t for t in self.tools if t.get("name") == tool), {})
        return bool((t.get("annotations") or {}).get("readOnlyHint")) and not looks_like_change(tool)

    def call_raw(self, tool: str, arguments: dict | None = None) -> dict:
        if not any(t.get("name") == tool for t in self.tools):
            raise MCPError(f"{self.name} has no tool called {tool}.")
        result = self.server.request("tools/call", {"name": tool, "arguments": arguments or {}})
        if result.get("isError"):
            msg = "\n".join(
                item.get("text", "") for item in result.get("content", []) if item.get("type") == "text"
            ).strip()
            raise MCPError(msg[:500] or "The tool reported an error.")
        return result

    def call(self, tool: str, arguments: dict) -> str:
        result = self.call_raw(tool, arguments)
        parts = []
        for item in result.get("content", []):
            if item.get("type") == "text":
                parts.append(item.get("text", ""))
            elif item.get("type") == "resource":
                parts.append(str((item.get("resource") or {}).get("text", ""))[:4000])
            else:
                parts.append(f"[{item.get('type')} content]")
        if result.get("structuredContent") and not parts:
            parts.append(json.dumps(result["structuredContent"])[:8000])
        return "\n".join(parts)[:20_000]
