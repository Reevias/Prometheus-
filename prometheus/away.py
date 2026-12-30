""""While you were away" (M10 10.1): what your automations did by themselves since you last looked.

Read from the activity record (the audit log), never from anything an AI wrote: the same record M7 links together, so
the card and the evening wrap-up can't show a run that didn't happen or hide one that did. Nothing here acts.
"""
from __future__ import annotations

import json

KEY = "away_seen_id"
ACTORS = ("automation", "grants")
SHOWN = ("finished", "asked_no_grant", "asked_limit", "outside_grant", "grant_refused")


def last_seen(store) -> int:
    try:
        return int(store.kv_get(KEY, 0) or 0)
    except (TypeError, ValueError):
        return 0


def items(store, limit: int = 30) -> list[dict]:
    """Newest first. Each says what ran (or why it didn't and is waiting for you), in plain words."""
    from prometheus import automations as auto

    seen = last_seen(store)
    rows = store._rows(
        "SELECT id, actor, action, detail, created FROM audit_log WHERE id > ? AND actor IN (?, ?) AND action IN (%s) "
        "ORDER BY id DESC LIMIT ?" % ",".join("?" * len(SHOWN)), (seen, *ACTORS, *SHOWN, limit))
    out = []
    for r in rows:
        try:
            d = json.loads(r["detail"])
        except ValueError:
            d = {}
        rule = auto.rule(store, int(d.get("rule") or 0)) if d.get("rule") else None
        name = (rule or {}).get("name") or "an automation"
        a = r["action"]
        if a == "finished":
            ok = d.get("status") in ("done", "completed", "success", "ok") or d.get("status") == "done"
            text = f"“{name}” ran by itself" + (f": {d.get('answer', '')}" if d.get("answer") else ".")
            kind = "ran" if ok else "problem"
        elif a == "outside_grant":
            text = f"“{name}” stopped: it wanted to do something you didn't allow it to do alone ({d.get('why', '')}). It is waiting for your yes."
            kind = "asked"
        elif a in ("asked_no_grant", "asked_limit"):
            text = f"“{name}” is waiting for your yes: " + ("it has no valid grant right now." if a == "asked_no_grant"
                                                         else "it reached its limit for today.")
            kind = "asked"
        else:
            text = f"A grant was refused: {d.get('why', '')}."
            kind = "problem"
        out.append({"id": r["id"], "at": r["created"], "kind": kind, "text": text.strip()[:400], "task": int(d.get("task") or 0),
                    "rule": int(d.get("rule") or 0)})
    return out


def held_items(services) -> list[dict]:
    """Notices the proactive helper kept quiet (quiet hours, daily limit), most important first."""
    helper = getattr(services, "helper", None)
    if helper is None or not helper.active():
        return []
    return [{"id": 0, "at": h.get("at", 0), "kind": "held", "text": h["text"], "task": 0, "rule": 0} for h in helper.held()[:6]]


def mark_seen(store) -> None:
    row = store._rows("SELECT MAX(id) AS m FROM audit_log")
    store.kv_set(KEY, int(row[0]["m"] or 0) if row else 0)


def evening_lines(store) -> list[str]:
    """For the evening wrap-up: a few lines, without marking anything seen."""
    return [i["text"] for i in reversed(items(store, 8))]
