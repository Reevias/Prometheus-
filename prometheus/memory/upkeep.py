"""Memory upkeep (M10 10.3): small tidy jobs that run by themselves while the laptop is idle.

Off until you switch on "Memory upkeep" (Settings → Features). Each run is an ordinary M5 job (shown on the Tasks page
with a Stop button) and does three things, none of which changes what you said:
  1. Fade: counts the guesses that have faded below the hiding line. Fading is worked out from the date a guess was
     last confirmed, so nothing is written or deleted; this only tells you how many are hidden now.
  2. Link: facts that say the same thing twice (same person, same attribute, same value) are LINKED to each other in
     the fact_links table. No fact is deleted, no text is changed, and a stated fact is never touched or made to
     look like a guess. (The old nightly tidy-up that removes exact duplicates is a separate switch and unchanged.)
  3. Re-index: gives any saved piece without a meaning vector one (memory/reindex.py), a batch at a time.
It starts only when: the feature is on, STOP ALL is off, no task is running, the laptop isn't busy, and the battery is
at least 30% or charging. It checks again between steps and stops at once if any of that changes.
"""
from __future__ import annotations

import json
import re
import time

MIN_BATTERY = 30
BUSY_CPU = 60.0
SCHEMA = """
CREATE TABLE IF NOT EXISTS fact_links (a INTEGER NOT NULL, b INTEGER NOT NULL, why TEXT NOT NULL, created REAL NOT NULL,
    PRIMARY KEY (a, b));
"""


def _norm(v: str) -> str:
    return re.sub(r"\W+", " ", (v or "").lower()).strip()


def cpu_percent() -> float | None:
    try:
        import psutil

        return float(psutil.cpu_percent(interval=0.3))
    except Exception:
        return None


def battery_of(services) -> tuple[int | None, bool]:
    """(percent, charging). (None, True) = this machine has no battery. Raises when it can't be read."""
    from prometheus.laptop import LaptopError

    lp = getattr(getattr(services, "watchers", None), "laptop", None)
    if lp is None:
        raise RuntimeError("no way to read the battery")
    try:
        b = lp.battery()
    except LaptopError as e:
        if "No battery" in str(e):
            return None, True
        raise
    return int(b["percent"]), bool(b["charging"])


def may_run(services, battery=None, cpu=cpu_percent) -> tuple[bool, str]:
    """(ok, why not). Fails closed: anything it can't check counts as a no."""
    from prometheus import features

    s = services.settings
    if not features.on(s, "memory_upkeep"):
        return False, "switched off"
    ks = getattr(services, "killswitch", None)
    if (ks is not None and ks.is_set) or features.paused(s):
        return False, "stop all is on"
    if getattr(services, "running", None):
        return False, "a task is running"
    try:
        percent, charging = (battery or battery_of)(services)
    except Exception:
        return False, "can't read the battery"
    if percent is not None and not charging and percent < MIN_BATTERY:
        return False, f"battery is at {percent}%"
    c = cpu()
    if c is None or c > BUSY_CPU:
        return False, "the laptop is busy" if c is not None else "can't read how busy it is"
    return True, ""


# -- the three steps ---------------------------------------------------------------------------------------
def fade_count(facts) -> int:
    return len(facts.hidden()) if hasattr(facts, "hidden") else 0


def link_duplicates(store, facts) -> int:
    """Link, never delete: returns how many new links were made."""
    with store._lock:
        store._db.executescript(SCHEMA)
        store._db.commit()
    seen: dict[tuple, int] = {}
    made = 0
    now = time.time()
    for f in sorted(facts._open(), key=lambda f: (f.kind == "guessed", f.created, f.id)):
        key = (f.subject.lower(), f.attribute, _norm(f.value))
        first = seen.setdefault(key, f.id)
        if first != f.id:
            have = store._rows("SELECT 1 FROM fact_links WHERE a = ? AND b = ?", (first, f.id))
            if not have:
                store._write("INSERT INTO fact_links (a, b, why, created) VALUES (?, ?, ?, ?)",
                             (first, f.id, "same subject, attribute and value", now))
                made += 1
    return made


def run(services, battery=None, cpu=cpu_percent, should_stop=lambda: False) -> dict:
    """One upkeep pass. Never raises; returns what it did (or why it didn't start)."""
    ok, why = may_run(services, battery, cpu)
    if not ok:
        services.store.audit("memory", "upkeep_skipped", {"why": why})
        return {"ran": False, "why": why}
    out = {"ran": True, "hidden_guesses": 0, "links": 0, "reindexed": None}
    facts = getattr(getattr(services, "orchestrator", None), "facts", None)

    def still_ok() -> bool:
        return not should_stop() and may_run(services, battery, cpu)[0]

    if facts is not None:
        out["hidden_guesses"] = fade_count(facts)
        if still_ok():
            out["links"] = link_duplicates(services.store, facts)
    if still_ok():
        from prometheus.memory import reindex

        res = reindex.run(services.store, should_stop=lambda: not still_ok())
        out["reindexed"] = res.get("done")
    services.store.audit("memory", "upkeep", {k: v for k, v in out.items() if k != "ran"})
    return out


def start(services):
    """Start one upkeep pass as a job. Returns the job, or None when it may not run now."""
    ok, why = may_run(services)
    if not ok:
        services.store.audit("memory", "upkeep_skipped", {"why": why})
        return None
    from prometheus.runtime import start_job

    def work():
        run(services, should_stop=lambda: bool(getattr(services.killswitch, "is_set", False)))

    return start_job("memory_upkeep", "Memory upkeep", work, name="prometheus-memory-upkeep")
