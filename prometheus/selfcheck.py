"""M9 9.1: the health check. `prometheus health` and System → Health ask every part of Prometheus whether it works and
say plainly what is wrong and what to do about it.

Rules: every line is a real reading (a database test, a file test, a clock); a part that can't be read says
"unknown", never "ok". Key VALUES are never read into the report, only whether a key exists. Nothing here changes
anything or starts a paid call; the cloud copy and the phone are judged from their last real contact unless
`online=True` (the command line asks the cloud copy once).
"""
from __future__ import annotations

import shutil
import sys
import time
from dataclasses import asdict, dataclass

OK, WARN, FAIL, UNKNOWN = "ok", "warn", "fail", "unknown"
ORDER = {FAIL: 0, WARN: 1, UNKNOWN: 2, OK: 3}
GB = 1024 ** 3
STUCK_RUNNING_HOURS = 6        # a job "running" longer than this, with nothing finishing it, is stuck
STUCK_WAITING_HOURS = 24       # queued this long and never started
LOW_DISK_GB, VERY_LOW_DISK_GB = 5.0, 1.0
SYNC_STALE_HOURS = 24


@dataclass
class Check:
    id: str
    title: str
    status: str
    detail: str
    fix: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def _safe(check_id: str, title: str, fn) -> Check:
    """A check that itself crashes is reported as unknown, never as ok and never as a crash of the whole page."""
    try:
        return fn()
    except Exception as e:                       # noqa: BLE001
        return Check(check_id, title, UNKNOWN, f"Couldn't be checked ({type(e).__name__}).",
                     "Run `prometheus doctor`; if this stays, note it in docs/bugs.md.")


def _python() -> Check:
    v = sys.version_info
    if v < (3, 14):
        return Check("python", "Python", WARN, f"Python {v.major}.{v.minor}.{v.micro}; Prometheus needs 3.14 or newer.",
                     "Run the installer again to move to Python 3.14.")
    return Check("python", "Python", OK, f"Python {v.major}.{v.minor}.{v.micro}.")


def _database(services) -> Check:
    store = services.store
    with store._lock:
        rows = [r[0] for r in store._db.execute("PRAGMA quick_check").fetchall()]
    if rows == ["ok"]:
        return Check("database", "Memory database", OK, "The database file is healthy.")
    return Check("database", "Memory database", FAIL, "SQLite found problems: " + "; ".join(rows[:3])[:200],
                 "Close Prometheus, then restore the newest backup: `prometheus restore <file.pbak>`.")


def _audit_chain(services) -> Check:
    res = services.store.verify_audit()
    ok = bool(res.get("ok"))
    if ok:
        return Check("audit", "Activity record", OK, "The record of what Prometheus did is intact.")
    return Check("audit", "Activity record", FAIL, f"The activity record doesn't add up ({res.get('why') or 'a link is broken'}, entry {res.get('broken_at')}).",
                 "Open System → Activity to see where; keep the data folder as it is and tell the owner.")


def _password(services) -> Check:
    if getattr(services.settings, "password_hash", ""):
        return Check("password", "Password", OK, "A password is set.")
    return Check("password", "Password", WARN, "No password is set, so anyone who can open the page can use it.",
                 "Run `prometheus init` to set one.")


def _keys(services) -> Check:
    from prometheus.config import KEY_NAMES, secrets_set

    have = secrets_set()
    ai = [n for n in ("OPENROUTER_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY") if have.get(n)]
    stored = sorted(KEY_NAMES[n] for n, v in have.items() if v)
    if ai:
        return Check("keys", "Keys", OK, f"{len(stored)} key(s) saved ({', '.join(stored)[:160]}). Only names are shown.")
    return Check("keys", "Keys", WARN, "No AI key is saved. Free local AI still works if Ollama runs.",
                 "Settings → AI models and keys: add a free OpenRouter key.")


def _models(services) -> Check:
    detail = services.router.status_detail()
    ready = [m["name"] for m in detail if m["available"] and not m["resting"]]
    resting = [m["name"] for m in detail if m["resting"]]
    if ready:
        extra = f" Resting for now: {', '.join(resting)}." if resting else ""
        return Check("models", "AI models", OK, f"{len(ready)} ready: {', '.join(ready)}.{extra}")
    if resting:
        return Check("models", "AI models", WARN, f"Every AI that is set up is resting (limit reached): {', '.join(resting)}.",
                     "Wait for the limit to reset, or add another free key in Settings.")
    return Check("models", "AI models", FAIL, "No AI can answer right now.",
                 "Start Ollama, or add a free OpenRouter key in Settings → AI models and keys.")


def _ollama(services) -> Check:
    names = [m for m in services.router.providers.values() if m.name == "ollama" or type(m).__name__ == "OllamaProvider"]
    if not names:
        return Check("ollama", "Local AI (Ollama)", UNKNOWN, "Ollama isn't set up as one of the AIs.")
    p = names[0]
    if p.available():
        return Check("ollama", "Local AI (Ollama)", OK, f"Ollama answers at {p.url} (model {p.model}).")
    return Check("ollama", "Local AI (Ollama)", WARN, f"Ollama doesn't answer at {p.url}.",
                 "Start the Ollama app. Without it, private questions use the cloud AIs or wait.")


def _embedder(services) -> Check:
    from prometheus.models import fastembed_embedder as fe

    emb = getattr(services.store, "embedder", None)
    name = getattr(emb, "model", "") if emb is not None else ""
    try:
        import fastembed  # noqa: F401
        installed = True
    except Exception:                              # noqa: BLE001
        installed = False
    if name and fe.is_fastembed(name) and not installed:
        return Check("embedder", "Memory meaning search", WARN, "Chosen model needs the fastembed package, which isn't installed.",
                     "Run `pip install fastembed` in the Prometheus folder; until then search uses words only.")
    if emb is None:
        return Check("embedder", "Memory meaning search", OK,
                     "Meaning search is off; memory search uses words" + (" (fastembed is installed)." if installed else "."))
    return Check("embedder", "Memory meaning search", OK, f"Memory search uses the meaning model {name or 'in use'}.")


def _disk(services) -> Check:
    from prometheus.config import data_dir

    free = shutil.disk_usage(data_dir()).free / GB
    if free < VERY_LOW_DISK_GB:
        return Check("disk", "Disk space", FAIL, f"Only {free:.1f} GB free where Prometheus keeps its data.",
                     "Free up space (Settings → Windows → Storage) before Prometheus can save anything safely.")
    if free < LOW_DISK_GB:
        return Check("disk", "Disk space", WARN, f"{free:.1f} GB free; getting low.", "Empty the Recycle Bin or remove big old files.")
    return Check("disk", "Disk space", OK, f"{free:.0f} GB free.")


def _jobs(services, now: float) -> Check:
    js = getattr(services, "jobs", None)
    if js is None:
        return Check("jobs", "Background tasks", UNKNOWN, "The task list isn't running.")
    unfinished = js.list_unfinished()
    stuck = [j for j in unfinished if j.state == "running" and j.started and now - j.started > STUCK_RUNNING_HOURS * 3600]
    stale = [j for j in unfinished if j.state == "pending" and now - j.created > STUCK_WAITING_HOURS * 3600]
    if stuck or stale:
        parts = []
        if stuck:
            parts.append(f"{len(stuck)} running for over {STUCK_RUNNING_HOURS} hours (for example “{stuck[0].title[:50]}”)")
        if stale:
            parts.append(f"{len(stale)} waiting over {STUCK_WAITING_HOURS} hours (for example “{stale[0].title[:50]}”)")
        return Check("jobs", "Background tasks", WARN, "Possibly stuck: " + "; ".join(parts) + ".",
                     "Open Tasks and cancel or retry them; Stop all then Resume also clears a frozen one.")
    return Check("jobs", "Background tasks", OK, f"{len(unfinished)} unfinished, none stuck.")


def _stopped(services) -> Check:
    ks = services.killswitch
    if ks.is_set:
        return Check("stop", "Stop all", WARN, f"Everything is stopped{': ' + ks.reason if getattr(ks, 'reason', '') else ''}.",
                     "Press Resume at the top of the page when you want Prometheus to carry on.")
    return Check("stop", "Stop all", OK, "Not stopped; Prometheus is free to work.")


def _threads(services, live: bool) -> Check:
    if not live:
        return Check("workers", "Background workers", UNKNOWN,
                     "Only checked while Prometheus is running (System → Health in the app).")
    import threading
    from prometheus.web.pages_v3 import BACKGROUND

    alive = {t.name for t in threading.enumerate() if t.is_alive()}
    down = [label for label, thread, attr in BACKGROUND
            if getattr(services, attr, None) is not None and thread not in alive and attr != "voice"]
    if down:
        return Check("workers", "Background workers", WARN, "Set up but not running: " + ", ".join(down) + ".",
                     "Restart Prometheus. If a worker stays down, run `prometheus doctor`.")
    return Check("workers", "Background workers", OK, "Every worker that is set up is running.")


def _cloud(services, now: float, online: bool) -> Check:
    s = services.settings
    if getattr(s, "role", "laptop") == "cloud":
        return Check("cloud", "Cloud copy link", OK, "This is the cloud copy itself.")
    if not (s.cloud_url or "").strip():
        return Check("cloud", "Cloud copy link", OK, "No cloud copy is set up (optional).")
    status = services.store.kv_get("sync_status", "") or ""
    since = float(services.store.kv_get("sync_since", 0) or 0)
    if online:
        import httpx
        try:
            r = httpx.get(s.cloud_url.rstrip("/") + "/healthz", timeout=5.0)
            if r.status_code < 500 and r.json().get("app") == "prometheus":
                return Check("cloud", "Cloud copy link", OK, f"The cloud copy answered ({r.status_code}).")
            return Check("cloud", "Cloud copy link", FAIL, f"The cloud copy answered with an error ({r.status_code}).",
                         "Open the Render dashboard and look at the service log.")
        except httpx.HTTPError as e:
            return Check("cloud", "Cloud copy link", FAIL, f"The cloud copy didn't answer ({type(e).__name__}).",
                         "Check Render is running and that the address in Settings is right.")
    if not since:
        return Check("cloud", "Cloud copy link", UNKNOWN, "Set up, but this laptop hasn't synced yet." + (f" {status}" if status else ""),
                     "Run `prometheus health --online` to ask the cloud copy now.")
    age_h = (now - since) / 3600
    if age_h > SYNC_STALE_HOURS:
        return Check("cloud", "Cloud copy link", WARN, f"The last sync was {age_h:.0f} hours ago. {status}".strip(),
                     "Check the cloud copy is awake (the free Render plan sleeps) and the sync key matches.")
    return Check("cloud", "Cloud copy link", OK, f"Last synced {age_h * 60:.0f} minutes ago.")


def _phone(services, now: float) -> Check:
    s = services.settings
    remote = getattr(services, "remote", None)
    devices = remote.devices() if remote is not None else []
    if not getattr(s, "remote_control", False) and not devices and not getattr(s, "phone_target", ""):
        return Check("phone", "Phone link", OK, "No phone is linked (optional).")
    if devices:
        latest = max((d.get("last_seen") or 0.0) for d in devices)
        if latest and now - latest < 7 * 86400:
            return Check("phone", "Phone link", OK, f"{len(devices)} phone(s) paired; last seen {int((now - latest) // 3600)} hours ago.")
        return Check("phone", "Phone link", WARN, f"{len(devices)} phone(s) paired but none seen in a week.",
                     "Open the Prometheus app on the phone once, or pair it again in Settings.")
    return Check("phone", "Phone link", UNKNOWN, "Phone control is on but no phone has paired.",
                 "Settings → Phone: show the pairing code and enter it on the phone.")


def run_checks(services, online: bool = False, now: float | None = None, live: bool = True) -> list[Check]:
    """Every check, worst problems first. Never raises. `live` is False on the command line, where the workers of
    the running app are not part of this process."""
    now = time.time() if now is None else now
    table = [("python", "Python", lambda: _python()),
             ("database", "Memory database", lambda: _database(services)),
             ("audit", "Activity record", lambda: _audit_chain(services)),
             ("password", "Password", lambda: _password(services)),
             ("keys", "Keys", lambda: _keys(services)),
             ("models", "AI models", lambda: _models(services)),
             ("ollama", "Local AI (Ollama)", lambda: _ollama(services)),
             ("embedder", "Memory meaning search", lambda: _embedder(services)),
             ("disk", "Disk space", lambda: _disk(services)),
             ("jobs", "Background tasks", lambda: _jobs(services, now)),
             ("stop", "Stop all", lambda: _stopped(services)),
             ("workers", "Background workers", lambda: _threads(services, live)),
             ("cloud", "Cloud copy link", lambda: _cloud(services, now, online)),
             ("phone", "Phone link", lambda: _phone(services, now))]
    checks = [_safe(i, t, fn) for i, t, fn in table]
    return sorted(checks, key=lambda c: ORDER[c.status])           # stable: same order inside a group


def overall(checks: list[Check]) -> str:
    """The worst status; unknown never counts as ok."""
    if any(c.status == FAIL for c in checks):
        return FAIL
    if any(c.status == WARN for c in checks):
        return WARN
    if any(c.status == UNKNOWN for c in checks):
        return UNKNOWN
    return OK


HEADLINE = {OK: "Everything checked is working.", WARN: "Works, but some things need a look.",
            FAIL: "Something is broken and needs fixing.", UNKNOWN: "Some parts couldn't be checked."}
MARK = {OK: "OK  ", WARN: "WARN", FAIL: "FAIL", UNKNOWN: "??  "}


def render_text(checks: list[Check]) -> str:
    lines = [HEADLINE[overall(checks)], ""]
    for c in checks:
        lines.append(f"[{MARK[c.status]}] {c.title}: {c.detail}")
        if c.fix and c.status != OK:
            lines.append(f"        Fix: {c.fix}")
    return "\n".join(lines)
