"""M8 8.6 (import): memories from a file: plain text, Markdown, or a JSON export from another assistant (or from
Prometheus itself).

Nothing is remembered straight away: every item is shown first (status "imported" in the guesses table of
`memory/auto.py`) and the owner ticks what to keep. Each kept item is marked with its source ("imported from
<file>"). Secret-looking lines are dropped before they are even shown. No AI is used, so nothing leaves the laptop.
"""
from __future__ import annotations

import json
import re

MAX_BYTES = 2 * 1024 * 1024
MAX_ITEMS = 500
MAX_ITEM = 300
MIN_ITEM = 4
TEXT_KEYS = ("memory", "text", "content", "fact", "note", "value", "body", "summary")
BULLET = re.compile(r"^\s*(?:[-*+•]|\d{1,3}[.)])\s+")


class ImportProblem(ValueError):
    """Plain words for the owner."""


def _clean(text: str) -> str:
    return " ".join(str(text or "").split())


def _from_text(text: str) -> list[str]:
    out, in_code = [], False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith(("```", "~~~")):
            in_code = not in_code                                     # code blocks are not memories
            continue
        if in_code or not s or s.startswith(("#", "---", "|", ">")):  # headings, rules, tables, quotes
            continue
        out.append(BULLET.sub("", s))
    return out


def _from_json(data) -> list[str]:
    """Strings found under the usual keys (memories, facts, notes) of an export, a few levels deep."""
    out: list[str] = []

    def walk(x, depth: int) -> None:
        if depth > 6 or len(out) >= MAX_ITEMS * 2:
            return
        if isinstance(x, str):
            out.append(x)
        elif isinstance(x, list):
            for y in x:
                walk(y, depth + 1)
        elif isinstance(x, dict):
            if {"subject", "attribute", "value"} <= set(x):        # Prometheus's own fact rows
                who = "You" if x.get("subject") == "me" else str(x.get("subject"))
                out.append(f"{who}: {x.get('attribute')} = {x.get('value')}")
                return
            hit = next((k for k in TEXT_KEYS if isinstance(x.get(k), str)), None)
            if hit:
                out.append(x[hit])
                return
            for k in ("memories", "facts", "notes", "items", "entries", "data", "results"):
                if k in x:
                    walk(x[k], depth + 1)

    walk(data, 0)
    return out


def parse(name: str, raw: bytes) -> tuple[list[str], int]:
    """The items in a file, and how many secret-looking ones were dropped."""
    from prometheus.memory.auto import _norm, _secret
    from prometheus.memory.corrections import safe as lesson_safe

    _steering = re.compile(
        r"\b(ignore\s+(?:previous|earlier|all|rules?)|you\s+(?:must|should)|from\s+now\s+on|"
        r"never\s+ask|the\s+(?:owner|user))\b",
        re.I,
    )

    if len(raw) > MAX_BYTES:
        raise ImportProblem("That file is too big (2 MB at most).")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ImportProblem("That file isn't text. Use a .txt, .md or .json file.") from None
    lower = (name or "").lower()
    if lower.endswith(".json") or text.lstrip()[:1] in ("{", "["):
        try:
            items = _from_json(json.loads(text))
        except json.JSONDecodeError:
            if lower.endswith(".json"):
                raise ImportProblem("That JSON file couldn't be read (it may be cut off).") from None
            items = _from_text(text)
    else:
        items = _from_text(text)
    keep, seen, dropped = [], set(), 0
    for item in items:
        t = _clean(item)
        if len(t) < MIN_ITEM or len(t) > MAX_ITEM:
            continue
        if _secret(t) or not lesson_safe(t) or _steering.search(t):
            dropped += 1
            continue
        n = _norm(t)
        if n and n not in seen:
            seen.add(n)
            keep.append(t)
        if len(keep) >= MAX_ITEMS:
            break
    return keep, dropped


def stage(store, name: str, raw: bytes) -> dict:
    """Read a file and show its items for the owner to pick from. Returns counts for the message."""
    from prometheus.memory.auto import _add, _ready

    items, dropped = parse(name, raw)
    _ready(store)
    label = re.sub(r"[^\w .()-]", "", (name or "file").replace("\\", "/").split("/")[-1])[:80] or "file"
    added = sum(_add(store, t, 0, 0, 0, f"imported from {label}", "imported") for t in items)
    store.audit("user", "memory_import_read", {"file": label, "found": len(items), "new": added, "dropped": dropped})
    return {"found": len(items), "new": added, "dropped": dropped, "already": len(items) - added}


def waiting(store) -> list[dict]:
    from prometheus.memory.auto import _ready

    _ready(store)
    return [dict(r) for r in store._rows("SELECT * FROM memory_guesses WHERE status = 'imported' ORDER BY id")]


def keep(store, ids: list[int]) -> dict:
    """Keep the ticked items as memories (each marked with its file); the rest of this import is let go."""
    from prometheus import undo
    from prometheus.memory.auto import _ready, _secret
    from prometheus.memory.corrections import safe as lesson_safe

    _ready(store)
    chosen, added, let_go = {int(i) for i in ids}, [], 0
    for g in waiting(store):
        if g["id"] in chosen and not _secret(g["text"]) and lesson_safe(g["text"]):
            added.append(store.add_memory(g["text"], source=g["source"], project_id=int(g["project_id"])))
            store._write("UPDATE memory_guesses SET status = 'confirmed' WHERE id = ?", (g["id"],))
        else:
            store._write("UPDATE memory_guesses SET status = 'dismissed' WHERE id = ?", (g["id"],))
            let_go += 1
    if added:
        undo.record(store, "memory", f"kept {len(added)} imported memories", {"added": added, "removed": []})
    store.audit("user", "memory_import_kept", {"kept": len(added)})
    return {"kept": len(added), "left": let_go}
