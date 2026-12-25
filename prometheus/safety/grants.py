"""Grants for pre-approved automations (M10 10.1).

An automation can run without asking ONLY inside a grant the owner signed on the screen of this laptop. A grant says
exactly which kinds of action it may take, in which folders, how often, and until when (90 days at most). It is signed
(HMAC-SHA256) with a key held in Windows Credential Manager (M7 7.2 keystore), so a grant edited on disk is refused.
Everything fails closed: no key, a bad signature, an expired or changed grant, a clock gone backwards, or a used-up
daily limit all mean "ask first", exactly as before M10.

What a grant can never cover (NEVER_ALONE, written in code, not in the grant file) is spending money, deleting,
sending anything to other people, installing, phone taps or typing, PC clicks or typing, changing settings or
security, updating Prometheus, and making or changing automations and grants themselves. Those always need the
owner's yes on the screen, whatever a grant file says. STOP ALL and project rules (M7) always win.

This module is the grant engine only. The one check point is still M7's (agents/base.py ``ctx.use`` and
safety/approvals.py); they call in here. Nothing here approves an approval.
"""
from __future__ import annotations

import contextvars
import hashlib
import hmac
import json
import os
import secrets
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from prometheus.safety.permissions import PROJECT_TOOLS

KEY_NAME = "GRANT_SIGNING_KEY"       # in Credential Manager next to the owner's keys; not a key the owner types in
MAX_DAYS = 90
MAX_RUNS_PER_DAY = 24
DEFAULT_RUNS_PER_DAY = 6
CLOCK_SLACK = 300                    # seconds the clock may move back before a grant is refused
APPROVAL_KIND = "run_automation"

# --- what a grant may and may not cover (every tool in PROJECT_TOOLS must be in exactly one list: a test checks it) ----
GRANTABLE_TOOLS = frozenset({"read_files", "move_files", "web_search", "web_fetch", "call_model", "github_search",
                             "github_read", "open_link", "system_read", "settings_read"})
NEVER_ALONE_TOOLS = frozenset({"github_write", "clone_repo", "open_other", "open_local", "system_change", "settings_write",
                               "apply_patch", "generate_media", "cloud_agent", "email_send", "mcp_write", "run_code"})
# plain words for the screen (the owner sees this list when approving a grant)
NEVER_ALONE_WORDS = (
    "spend money", "delete anything (the Recycle Bin included)", "send a message or email to anyone",
    "install anything", "tap or type on your phone", "click or type on your PC", "change settings or security",
    "update Prometheus", "make or change automations and permissions",
)
GRANT_WORDS = {
    "read_files": "Read your files", "move_files": "Make, copy, move and rename files",
    "web_search": "Search the web", "web_fetch": "Open web pages", "call_model": "Ask a free or local AI model",
    "github_search": "Search GitHub", "github_read": "Read GitHub", "open_link": "Open YouTube and GitHub links",
    "system_read": "Look at the laptop's state", "settings_read": "Read Prometheus settings",
}

# --- who started this piece of work -----------------------------------------------------------------------------------
ORIGIN: contextvars.ContextVar[str] = contextvars.ContextVar("prometheus_origin", default="")
GRANT: contextvars.ContextVar["GrantContext | None"] = contextvars.ContextVar("prometheus_grant", default=None)
ORIGINS = ("chat", "voice", "automation", "goal", "phone", "cloud", "watcher", "job")


class GrantError(ValueError):
    """The grant can't be made or used (said in plain words)."""


class OutsideGrant(PermissionError):
    """A step wanted something the automation's grant doesn't cover. Nothing was done."""


@dataclass(frozen=True)
class GrantContext:
    grant_id: str
    rule_id: int
    tools: frozenset
    folders: tuple
    name: str = ""


@dataclass
class GrantCheck:
    ok: bool
    reason: str = ""
    grant: dict = field(default_factory=dict)


def current() -> GrantContext | None:
    return GRANT.get()


def in_grant() -> bool:
    return GRANT.get() is not None


def origin() -> str:
    return ORIGIN.get()


# --- the signing key ------------------------------------------------------------------------------------------------
class KeystoreSigner:
    """The key lives in Windows Credential Manager. On any other system there is no safe place for it, so grants are
    unavailable there and every automation asks first (the same fail-closed rule; nothing is weakened)."""

    def available(self) -> bool:
        from prometheus.safety import keystore

        return keystore.available()

    def key(self, create: bool = False) -> bytes | None:
        from prometheus.safety import keystore

        if not keystore.available():
            return None
        try:
            value = keystore.read(KEY_NAME)
            if not value and create:
                value = secrets.token_hex(32)
                keystore.save(KEY_NAME, value)
                if keystore.read(KEY_NAME) != value:
                    return None
        except OSError:
            return None
        return value.encode("ascii") if value else None


class MemorySigner:
    """A key kept in memory: for tests only. It is never used unless a test hands it to Grants."""

    def __init__(self, key: str = "test-key-0123456789abcdef0123456789abcdef"):
        self._key = key.encode()

    def available(self) -> bool:
        return True

    def key(self, create: bool = False) -> bytes | None:
        return self._key


SCHEMA = (
    "CREATE TABLE IF NOT EXISTS automation_grants (id TEXT PRIMARY KEY, rule_id INTEGER NOT NULL, body TEXT NOT NULL, "
    "sig TEXT NOT NULL, created REAL NOT NULL, revoked INTEGER NOT NULL DEFAULT 0)",
    "CREATE TABLE IF NOT EXISTS automation_grant_runs (id INTEGER PRIMARY KEY, grant_id TEXT NOT NULL, at REAL NOT NULL)",
)


def rule_digest(rule: dict) -> str:
    """What the grant is for. An edit to what the automation waits for, where, or what it does ends the grant."""
    raw = json.dumps([int(rule["id"]), rule["event"], rule.get("folder", ""), rule["action"], rule["text"]], ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def real_folder(raw: str, policy) -> str:
    """A folder the grant may cover, as its real, resolved path. Uses M1 path hardening: no links or junctions, nothing
    blocked, nothing outside the places Prometheus may work in."""
    from prometheus.safety.paths import PathBlocked, _is_link_or_junction

    try:
        path = policy.check_read(Path(raw).expanduser())
        if _is_link_or_junction(path) or _is_link_or_junction(Path(os.path.abspath(Path(raw).expanduser()))):
            raise PathBlocked("a link")
    except PathBlocked as e:
        raise GrantError(f"That folder can't be part of a grant ({e}).") from None
    if not path.is_dir():
        raise GrantError("A grant folder must be an existing folder.")
    if policy.root_for(path) is None:
        raise GrantError("That folder is outside the places Prometheus may work in.")
    return str(path)


def inside(path: str, folders) -> bool:
    """True when this real path is inside one of the granted folders (resolved again now; links never count)."""
    from prometheus.safety.paths import PathBlocked, _check_raw_path, _inside, _is_link_or_junction

    try:
        _check_raw_path(path)
        raw = Path(os.path.abspath(Path(path).expanduser()))
        real = raw.resolve()
    except (PathBlocked, OSError, ValueError):
        return False
    for f in folders:
        root = Path(f)
        cur = raw
        linked = False
        while True:                           # a link or junction anywhere between the file and the folder
            try:
                if cur.exists() and _is_link_or_junction(cur):
                    linked = True
                    break
            except OSError:
                linked = True
                break
            if cur == cur.parent or cur == root or str(cur).lower() == str(root).lower():
                break
            cur = cur.parent
        if not linked and _inside(real, root):
            return True
    return False


class Grants:
    def __init__(self, store, signer=None, clock=time.time):
        self.store = store
        self.signer = signer if signer is not None else KeystoreSigner()
        self.clock = clock
        self._ready = False

    # -- storage ---------------------------------------------------------------------------------------------------
    def _ensure(self) -> None:
        if not self._ready:
            with self.store._lock:
                for sql in SCHEMA:
                    self.store._db.execute(sql)
                self.store._db.commit()
            self._ready = True

    def available(self) -> bool:
        return bool(self.signer.available())

    @staticmethod
    def _mac(key: bytes, body: str) -> str:
        return hmac.new(key, body.encode("utf-8"), hashlib.sha256).hexdigest()

    # -- the clock ---------------------------------------------------------------------------------------------------
    def _now(self) -> tuple[float, bool]:
        """(now, sane). A clock moved back more than a few minutes since the last time a grant was looked at is not
        trusted: the grant file can't set the time, and neither can a moved clock stretch a grant."""
        now = float(self.clock())
        high = self.store.kv_get("grant_clock_high", 0.0) or 0.0
        try:
            high = float(high)
        except (TypeError, ValueError):
            high = 0.0
        if now + CLOCK_SLACK < high:
            return now, False
        if now > high:
            self.store.kv_set("grant_clock_high", now)
        return now, True

    # -- making, renewing, ending a grant (screen only: see issue()) -----------------------------------------------------
    def issue(self, rule: dict, tools, folders, policy, runs_per_day: int = DEFAULT_RUNS_PER_DAY, days: int = MAX_DAYS,
              proof: "ScreenProof | None" = None) -> dict:
        """Sign a new grant for one automation (this also renews: any older grant of the rule is ended).

        Only the web screen on this laptop calls this, with a ScreenProof it makes after the owner typed their
        password. It refuses inside any task (an agent, a voice request, an automation, a phone or cloud job), so text
        that a web page, a file or a chat suggested can never make or widen a grant."""
        if ORIGIN.get() or GRANT.get() is not None:
            self._audit("grant_refused", {"why": "asked from inside a task", "origin": ORIGIN.get()})
            raise GrantError("A grant can only be made on this laptop's screen by you, never from a task.")
        if not isinstance(proof, ScreenProof) or not proof.valid():
            self._audit("grant_refused", {"why": "no screen proof"})
            raise GrantError("A grant needs your password on this laptop's screen.")
        if not self.available():
            raise GrantError("Pre-approved automations need Windows Credential Manager (to sign the grant), so on this "
                             "computer your automations keep asking first.")
        if rule.get("action") != "do":
            raise GrantError("Only automations that do something need a grant. A reminder never asks.")
        tools = sorted({str(t) for t in tools})
        bad = [t for t in tools if t in NEVER_ALONE_TOOLS or t not in GRANTABLE_TOOLS]
        if bad:
            raise GrantError("These can never run without your yes, so they can't be part of a grant: "
                             + ", ".join(PROJECT_TOOLS.get(t, t) for t in bad) + ".")
        if not tools:
            raise GrantError("Choose at least one thing the automation may do.")
        real = sorted({real_folder(f, policy) for f in folders if str(f).strip()})
        if "move_files" in tools and not real:
            raise GrantError("Choose the folder where it may make, move or rename files.")
        runs = max(1, min(int(runs_per_day), MAX_RUNS_PER_DAY))
        days = max(1, min(int(days), MAX_DAYS))
        key = self.signer.key(create=True)
        if key is None:
            raise GrantError("Couldn't reach the key store to sign the grant. Nothing was changed.")
        self._ensure()
        now, sane = self._now()
        if not sane:
            raise GrantError("The laptop's clock looks wrong (it moved back). Fix the time, then try again.")
        gid = secrets.token_hex(8)
        body = json.dumps({"v": 1, "id": gid, "rule": int(rule["id"]), "digest": rule_digest(rule), "tools": tools,
                           "folders": real, "runs_per_day": runs, "issued": now, "expires": now + days * 86400,
                           "nonce": secrets.token_hex(8)}, sort_keys=True, separators=(",", ":"))
        with self.store._lock:
            self.store._db.execute("UPDATE automation_grants SET revoked = 1 WHERE rule_id = ? AND revoked = 0", (int(rule["id"]),))
            self.store._db.execute("INSERT INTO automation_grants (id, rule_id, body, sig, created) VALUES (?, ?, ?, ?, ?)",
                                   (gid, int(rule["id"]), body, self._mac(key, body), now))
            self.store._db.commit()
        self._audit("grant_issued", {"grant": gid, "rule": int(rule["id"]), "tools": tools, "folders": real,
                                     "runs_per_day": runs, "days": days})
        return json.loads(body)

    def revoke(self, rule_id: int, why: str = "turned off") -> int:
        """Ending a grant is always allowed (it only makes Prometheus ask more)."""
        self._ensure()
        with self.store._lock:
            cur = self.store._db.execute("UPDATE automation_grants SET revoked = 1 WHERE rule_id = ? AND revoked = 0", (int(rule_id),))
            self.store._db.commit()
        if cur.rowcount:
            self._audit("grant_ended", {"rule": int(rule_id), "why": why})
        return cur.rowcount

    # -- looking at a grant -----------------------------------------------------------------------------------------
    def active(self, rule: dict) -> GrantCheck:
        """The valid grant for this automation right now, or why there isn't one. Never raises."""
        try:
            return self._active(rule)
        except Exception as e:                      # noqa: BLE001 - any doubt means "no grant": the automation asks
            return GrantCheck(False, f"couldn't check the grant ({type(e).__name__})")

    def _active(self, rule: dict) -> GrantCheck:
        if rule.get("action") != "do":
            return GrantCheck(False, "not an automation that does something")
        self._ensure()
        rows = self.store._rows("SELECT * FROM automation_grants WHERE rule_id = ? AND revoked = 0 ORDER BY created DESC",
                                (int(rule["id"]),))
        if not rows:
            return GrantCheck(False, "no grant")
        key = self.signer.key(create=False)
        if key is None:
            return GrantCheck(False, "the signing key isn't available")
        row = rows[0]
        if not hmac.compare_digest(self._mac(key, row["body"]), row["sig"]):
            self._audit("grant_refused", {"grant": row["id"], "why": "signature does not match (edited or foreign)"}, once=True)
            return GrantCheck(False, "the grant was changed or isn't signed by this laptop")
        try:
            g = json.loads(row["body"])
        except ValueError:
            return GrantCheck(False, "the grant can't be read")
        if g.get("id") != row["id"] or int(g.get("rule", -1)) != int(rule["id"]) or g.get("v") != 1:
            return GrantCheck(False, "the grant doesn't match this automation")
        if g.get("digest") != rule_digest(rule):
            return GrantCheck(False, "the automation was changed after you allowed it")
        now, sane = self._now()
        if not sane:
            self._audit("grant_refused", {"grant": row["id"], "why": "clock moved back"}, once=True)
            return GrantCheck(False, "the laptop's clock moved back, so grants are not trusted until it catches up")
        if now >= float(g["expires"]) or now < float(g["issued"]) - CLOCK_SLACK:
            return GrantCheck(False, "the grant ran out (renew it on the Automations page)")
        # the stored limits are never trusted beyond what the code allows
        g["tools"] = sorted(t for t in g.get("tools", []) if t in GRANTABLE_TOOLS and t not in NEVER_ALONE_TOOLS)
        g["runs_per_day"] = max(1, min(int(g.get("runs_per_day", 1)), MAX_RUNS_PER_DAY))
        if not g["tools"]:
            return GrantCheck(False, "the grant covers nothing")
        return GrantCheck(True, "", g)

    def runs_in_last_day(self, grant_id: str) -> int:
        self._ensure()
        now, _ = self._now()
        rows = self.store._rows("SELECT COUNT(*) AS n FROM automation_grant_runs WHERE grant_id = ? AND at > ?",
                                (grant_id, now - 86400))
        return int(rows[0]["n"]) if rows else 0

    def reserve_run(self, grant: dict) -> bool:
        """Count one run against the daily limit. False when today's limit is used up (then the automation asks)."""
        self._ensure()
        now, sane = self._now()
        if not sane:
            return False
        with self.store._lock:
            n = self.store._db.execute("SELECT COUNT(*) FROM automation_grant_runs WHERE grant_id = ? AND at > ?",
                                       (grant["id"], now - 86400)).fetchone()[0]
            if n >= int(grant["runs_per_day"]):
                return False
            self.store._db.execute("INSERT INTO automation_grant_runs (grant_id, at) VALUES (?, ?)", (grant["id"], now))
            self.store._db.commit()
        return True

    def context_for(self, rule: dict, grant: dict) -> GrantContext:
        return GrantContext(grant["id"], int(rule["id"]), frozenset(grant["tools"]), tuple(grant["folders"]), rule.get("name", ""))

    def describe(self, rule: dict) -> dict:
        """For the Automations page: what the grant covers now, in plain words."""
        chk = self.active(rule)
        out = {"has": chk.ok, "reason": chk.reason, "available": self.available(), "never": list(NEVER_ALONE_WORDS)}
        if chk.ok:
            g = chk.grant
            out.update(tools=[GRANT_WORDS.get(t, t) for t in g["tools"]], folders=g["folders"], runs_per_day=g["runs_per_day"],
                       runs_today=self.runs_in_last_day(g["id"]), expires=g["expires"],
                       days_left=max(0, int((float(g["expires"]) - self._now()[0]) // 86400)))
        return out

    def _audit(self, action: str, detail: dict, once: bool = False) -> None:
        try:
            if once:
                key = f"grant_told:{action}:{detail.get('grant', '')}:{detail.get('why', '')}"
                if self.store.kv_get(key, 0):
                    return
                self.store.kv_set(key, 1)
            self.store.audit("grants", action, detail)
        except Exception:
            pass


# --- the proof that the owner typed their password on this laptop's screen ----------------------------------------------
class ScreenProof:
    """Made by the web route right after the owner's password was checked on a request that came from this laptop
    itself. It can't be made inside a task, and it is good for one grant only."""

    def __init__(self, token: object):
        self._ok = token is _ISSUE_TOKEN
        self._used = False

    def valid(self) -> bool:
        if not self._ok or self._used:
            return False
        self._used = True
        return True


_ISSUE_TOKEN = object()


def screen_proof(password_ok: bool, local_request: bool) -> ScreenProof:
    if not (password_ok and local_request) or ORIGIN.get() or GRANT.get() is not None:
        raise GrantError("A grant can only be made by you on this laptop's own screen, with your password.")
    return ScreenProof(_ISSUE_TOKEN)


def local_request(request) -> bool:
    """A request that came from this laptop itself: no proxy and no forwarding headers at all (the cloud copy, the phone
    and any tunnel add them), and the address is this machine."""
    from prometheus.remote_control import PROXY_HEADERS

    host = request.client.host if request.client else ""
    if host not in ("127.0.0.1", "::1", "testclient"):
        return False
    names = {k.lower() for k in request.headers.keys()}
    return not any(h in names for h in PROXY_HEADERS) and "x-forwarded-for" not in names and "forwarded" not in names


# --- the check points call these --------------------------------------------------------------------------------------
def check_tool(tool: str) -> None:
    """Called from agents/base.py ctx.use. Inside an automation's grant a tool must be one the grant covers, and never
    one on the never-alone list (checked here in code, whatever the grant file says)."""
    g = GRANT.get()
    if g is None:
        return
    if tool in NEVER_ALONE_TOOLS or tool not in GRANTABLE_TOOLS or tool not in g.tools:
        raise OutsideGrant(f"“{PROJECT_TOOLS.get(tool, tool)}” isn't covered by the automation's grant.")


def gate_agent(agent_cls) -> None:
    """Called once for every step (orchestrator/planner.py _run_step), so an agent that forgot ctx.use is still held to
    the grant: all the tools the agent can use must be inside it."""
    g = GRANT.get()
    if g is None:
        return
    declared = set(getattr(agent_cls, "tools", set()) or set())
    outside = sorted(t for t in declared if t in NEVER_ALONE_TOOLS or t not in GRANTABLE_TOOLS or t not in g.tools)
    if outside:
        raise OutsideGrant(f"The “{getattr(agent_cls, 'name', 'agent')}” agent can also use "
                           + ", ".join(PROJECT_TOOLS.get(t, t) for t in outside) + ", which the grant doesn't cover.")


def require_in_scope(paths) -> None:
    """Files: inside an automation's grant every path must be in a granted folder."""
    g = GRANT.get()
    if g is None:
        return
    for p in paths:
        if not inside(str(p), g.folders):
            raise OutsideGrant(f"{p} is outside the folders the automation may use.")


def refuse_in_grant(what: str) -> None:
    """Things a grant never covers even through a granted tool (for example sending a file to the Recycle Bin)."""
    if GRANT.get() is not None:
        raise OutsideGrant(f"{what} always needs your yes, so an automation can't do it alone.")


def classified() -> bool:
    """Every tool Prometheus knows is in exactly one list (a new tool must be classified before it can be granted)."""
    both = GRANTABLE_TOOLS & NEVER_ALONE_TOOLS
    return not both and set(PROJECT_TOOLS) == set(GRANTABLE_TOOLS) | set(NEVER_ALONE_TOOLS)


def platform_note() -> str:
    return ("" if sys.platform == "win32" else
            "Pre-approved automations are Windows only (the signing key lives in Windows Credential Manager). "
            "Here every automation asks first.")
