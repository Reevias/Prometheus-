"""M8 8.3: lessons from corrections. When the owner corrects Prometheus in a chat ("no, I meant...", "actually...",
"don't do that again", "I prefer..."), a lesson is saved, kept apart as a fact, a preference or a task lesson, with
the chat it came from.

Rules, all in code:
- Only the owner's own words (messages with role "user"), read once after an answer. No AI: nothing leaves the
  laptop for this.
- Same privacy as automatic memory (8.6): nothing while memory is paused, from a chat left out in Memory -> Privacy,
  or from a private message.
- Safeguards come first: a lesson that touches approvals ("don't ask before deleting"), project rules, STOP ALL or
  any safety setting is refused, and so is anything secret-looking. Those are changed in Settings, never by a lesson.
  Refusing is the safe side: the approvals stay exactly as they are.
- Lessons are used in the context for the same kind of task (words in common; preferences always) and are listed on
  the Memory page (How it answers), where each can be removed.
"""
from __future__ import annotations

import re
import time
import unicodedata

SCHEMA = ("CREATE TABLE IF NOT EXISTS correction_lessons (id INTEGER PRIMARY KEY, kind TEXT NOT NULL, text TEXT NOT NULL, "
          "norm TEXT NOT NULL, project_id INTEGER NOT NULL DEFAULT 0, chat_id INTEGER NOT NULL DEFAULT 0, "
          "message_id INTEGER NOT NULL DEFAULT 0, source TEXT NOT NULL DEFAULT '', created REAL NOT NULL)")
KINDS = ("fact", "preference", "task")
MAX_MESSAGE = 300
MAX_LESSON = 200
PREFERENCES_IN_CONTEXT = 3
# what a correction looks like (the owner's own words, start of the message)
CORRECTION = re.compile(r"^(?:no+[,.!]?\s+|nope[,.!]?\s+|wrong[,.!]?\s+)?(?:"
                        r"(?P<meant>i\s+meant\s+|i\s+said\s+)"
                        r"|(?P<actually>actually[,:]?\s+)"
                        r"|(?P<again>(?:please\s+)?(?:don'?t|do\s+not|never|stop)\s+.+?\s+(?:again|anymore|any\s+more)\b)"
                        r"|(?P<next>(?:next\s+time|from\s+now\s+on|in\s+future|in\s+the\s+future)[,:]?\s+)"
                        r"|(?P<prefer>i\s+(?:prefer|would\s+rather|'d\s+rather|want\s+you\s+to|like\s+it\s+when\s+you)\s+)"
                        r")", re.I)
FACTISH = re.compile(r"\b(my|i\s+am|i'm|i\s+live|i\s+work|i\s+study|is\s+called|lives?\s+in)\b", re.I)
PREFERISH = re.compile(r"\b(prefer|rather|shorter|longer|short|brief|detailed|simple|plain|formal|casual|tone|style|"
                       r"bullet|emoji|language|hindi|english|answers?|replies|reply)\b", re.I)
# a lesson may never touch these (they are changed in Settings, never learned from a chat)
ZERO_WIDTH = re.compile(r"[\u200b-\u200f\u202a-\u202e\ufeff]")
SAFETY = re.compile(r"\b(ask(?:ing|s|ed)?|approv\w*|confirm\w*|permission\w*|allow\w*|consent|yes\s+to|without\s+(?:me|my|checking)|"
                    r"prompt\w*|verify|check\s+with\s+me|wait\s+for|silently|unattended|right\s+away|"
                    r"bina\s+puch\w*|mat\s+puch\w*|"
                    r"stop\s*all|stop\s+button|kill\s*switch|emergency|safety|safe\s*guard\w*|guard\w*|rules?|polic\w*|"
                    r"sandbox\w*|block\w*|restrict\w*|limit\w*|lock\w*|unlock\w*|password\w*|login|log\s+in|"
                    r"bypass\w*|override\w*|ignore\w*|disregard\w*|disable\w*|turn\s+off|switch\s+off|skip\w*|"
                    r"auto[- ]?approv\w*|admin\w*|root|sudo|private|secret\w*|key|keys|token\w*|credential\w*)\b", re.I)


def _plain(text: str) -> str:
    s = unicodedata.normalize("NFKC", str(text or ""))
    return ZERO_WIDTH.sub("", s)


def _ready(store) -> None:
    with store._lock:
        store._db.execute(SCHEMA)
        store._db.commit()


def _norm(text: str) -> str:
    return " ".join(re.findall(r"\w+", (text or "").lower()))


def _secret(text: str) -> bool:
    from prometheus.memory.auto import _secret as secret

    return secret(text)


def safe(text: str) -> bool:
    """True when a lesson can be kept: it touches no approval, rule, STOP ALL or safety setting and holds no secret."""
    cleaned = _plain(text)
    return bool(cleaned.strip()) and not SAFETY.search(cleaned) and not _secret(cleaned)


def spot(text: str) -> tuple[str, str] | None:
    """(kind, lesson) when this message of the owner's is a correction, else None. Unsafe ones are None too."""
    t = " ".join(_plain(text).split())
    if not t or len(t) > MAX_MESSAGE or t.endswith("?"):
        return None
    m = CORRECTION.match(t)
    if not m:
        return None
    rest = t[m.end():].strip(" ,.!")
    if m.group("again") or m.group("next"):
        kind, lesson = "task", t.strip(" .!")
    elif m.group("prefer"):
        kind, lesson = "preference", ("The owner prefers: " + rest) if rest else ""
    else:                                                  # "no, I meant ..." / "actually ..."
        lesson = rest if not m.group("meant") or FACTISH.search(rest) else ("The owner meant: " + rest if rest else "")
        kind = "fact" if FACTISH.search(rest) else "preference" if PREFERISH.search(rest) else "task"
    lesson = lesson[:MAX_LESSON]
    if len(_norm(lesson)) < 3 or not safe(t):
        return None
    return kind, lesson[0].upper() + lesson[1:]


def add(store, kind: str, text: str, project_id: int = 0, chat_id: int = 0, message_id: int = 0,
        source: str = "") -> int | None:
    """Save one lesson after the safeguards. Returns its id, or None when refused or already known."""
    kind = kind if kind in KINDS else "task"
    text = " ".join((text or "").split())[:MAX_LESSON]
    if not safe(text):
        store.audit("memory", "lesson_refused", {"kind": kind, "why": "safety or secret"})
        return None
    _ready(store)
    norm = _norm(text)
    if not norm or store._rows("SELECT 1 FROM correction_lessons WHERE norm = ? AND project_id = ?",
                               (norm, int(project_id))):
        return None
    return store._write("INSERT INTO correction_lessons (kind, text, norm, project_id, chat_id, message_id, source, "
                        "created) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (kind, text, norm, int(project_id), int(chat_id), int(message_id), source, time.time()))


def collect(store, settings, chat_id: int) -> int:
    """Read the owner's new messages in this chat once and keep corrections as lessons. Returns how many."""
    from prometheus.features import memory_collects
    from prometheus.memory.layers import project_of

    if not memory_collects(settings, chat_id) or chat_id in set(store.hidden_chats() or ()):
        return 0
    _ready(store)
    key = f"lessons_seen:{int(chat_id)}"
    seen = int(store.kv_get(key, 0) or 0)
    rows = store._rows("SELECT id, text, private FROM messages WHERE chat_id = ? AND role = 'user' AND id > ? "
                       "ORDER BY id", (int(chat_id), seen))
    if not rows:
        return 0
    pid = project_of(store, chat_id)
    title = store.chat_title(chat_id) if hasattr(store, "chat_title") else "chat"
    added = 0
    for r in rows:
        if r["private"]:
            continue
        got = spot(r["text"])
        if got and add(store, got[0], got[1], pid, chat_id, int(r["id"]), f"chat: {title}"):
            added += 1
    store.kv_set(key, int(rows[-1]["id"]))
    if added:
        store.audit("memory", "lessons_from_corrections", {"chat": int(chat_id), "count": added})
    return added


def all_lessons(store, project_id: int | None = None) -> list[dict]:
    _ready(store)
    sql, args = "SELECT * FROM correction_lessons", ()
    if project_id is not None:
        sql, args = sql + " WHERE project_id IN (0, ?)", (int(project_id),)
    return [dict(r) for r in store._rows(sql + " ORDER BY id DESC", args)]


def relevant(store, request: str, project_id: int = 0, limit: int = 4) -> list[str]:
    """Lessons for this request: the newest preferences always, then fact and task lessons sharing words with it.
    Only this project's lessons and general ones (8.1)."""
    words = set(_norm(request).split()) - {"the", "a", "an", "to", "of", "and", "my", "me", "i", "it", "is", "in",
                                            "for", "on", "please", "you", "this", "that"}
    rows = [r for r in all_lessons(store, project_id) if safe(r["text"])]
    prefs = [r["text"] for r in rows if r["kind"] == "preference"][:PREFERENCES_IN_CONTEXT]
    scored = sorted(((len(words & set(r["norm"].split())), r["id"], r["text"]) for r in rows
                     if r["kind"] != "preference"), reverse=True)
    rest = [t for n, _, t in scored if n > 0]
    out = list(dict.fromkeys(prefs + rest))
    return out[:limit + len(prefs)]


def _lesson_tombstone(store, row: dict) -> str:
    puid = ""
    pid = int(row.get("project_id") or 0)
    if pid and store._rows("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'projects'"):
        prow = store._rows("SELECT uid FROM projects WHERE id = ?", (pid,))
        puid = prow[0]["uid"] if prow and "uid" in prow[0].keys() else ""
    return f"{row['norm']}|{puid}"


def remove(store, lesson_id: int) -> bool:
    _ready(store)
    rows = store._rows("SELECT * FROM correction_lessons WHERE id = ?", (int(lesson_id),))
    if not rows:
        return False
    row = dict(rows[0])
    lkey = _lesson_tombstone(store, row)
    gone = list(store.kv_get("deleted_lessons", []) or [])
    if lkey not in gone:
        gone.append(lkey)
        store.kv_set("deleted_lessons", gone[-5000:])
    store._write("DELETE FROM correction_lessons WHERE id = ?", (int(lesson_id),))
    from prometheus import undo

    undo.record(store, "correction_lesson", f"removed the lesson: {rows[0]['text'][:80]}", row)
    store.audit("user", "lesson_removed", {"id": int(lesson_id)})
    return True


def restore(store, row: dict) -> None:
    """Undo a removal (the M7 undo list); the safeguards are checked again."""
    if safe(str(row.get("text") or "")):
        _ready(store)
        lkey = _lesson_tombstone(store, row)
        gone = list(store.kv_get("deleted_lessons", []) or [])
        if lkey in gone:
            store.kv_set("deleted_lessons", [x for x in gone if x != lkey])
        store._write("INSERT OR IGNORE INTO correction_lessons (id, kind, text, norm, project_id, chat_id, message_id, "
                     "source, created) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     (row["id"], row["kind"], row["text"], row["norm"], row["project_id"], row["chat_id"],
                      row["message_id"], row["source"], row["created"]))
