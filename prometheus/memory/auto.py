"""M8 8.6: automatic memory. After an answer, Prometheus reads the owner's own new messages in that chat and keeps
possible facts as guesses ("guessed") until the owner confirms them on the Memory page.

Rules, all in code:
- Only the owner's own words (messages with role "user"): never answers, tool results, web pages, files or the screen.
- Nothing while memory is paused, nothing from a chat left out in Memory -> Privacy, nothing from a private message.
- Never anything that looks like a secret (the same checks as "remember" and the M7 secret scanner).
- Questions and long pasted text are not facts.
- Text from outside (a web page, a file, a tool, the PC or phone screen) can only be *suggested* through
  `suggest_from_outside`, and never when it tells Prometheus what to remember or how to behave.
- A guess becomes a memory only when the owner confirms it (`confirm`), in the chat's project (8.1); the M7 undo list
  can take it back. Dismissed guesses never come back.
- No AI is used: simple patterns, so nothing leaves the laptop for this.
- Instant "remember ..." (`remember.py`) is unchanged.
"""
from __future__ import annotations

import re
import time

SCHEMA = ("CREATE TABLE IF NOT EXISTS memory_guesses (id INTEGER PRIMARY KEY, text TEXT NOT NULL, norm TEXT NOT NULL, "
          "project_id INTEGER NOT NULL DEFAULT 0, chat_id INTEGER NOT NULL DEFAULT 0, message_id INTEGER NOT NULL DEFAULT 0, "
          "source TEXT NOT NULL, status TEXT NOT NULL, created REAL NOT NULL)")
MAX_MESSAGE = 300        # longer messages are probably pasted text, not the owner talking about themselves
MAX_CLAUSE = 120
SPLIT = re.compile(r"(?:,|;|\.(?:\s|$)|\band\b|\bbut\b)", re.I)
QUESTION = re.compile(r"^(?:do|does|did|is|are|am|was|were|can|could|should|would|will|what|where|when|who|why|how|"
                      r"which)\b", re.I)
PATTERNS = [
    (re.compile(r"^my\s+((?:[\w'-]+\s+){0,3}?(?:is|are|was)\s+.+)$", re.I), lambda m: "My " + m.group(1)),
    (re.compile(r"^i(?:'m|\s+am)\s+((?:allergic to|from|a|an)\s+.+|vegetarian|vegan|\d{1,3} years old)$", re.I),
     lambda m: "You are " + m.group(1)),
    (re.compile(r"^i\s+(live|work|study|stay)\s+(in|at)\s+(.+)$", re.I),
     lambda m: f"You {m.group(1).lower()} {m.group(2).lower()} {m.group(3)}"),
    (re.compile(r"^i\s+(like|love|prefer|hate|enjoy|don't eat|do not eat|don't like|never eat)\s+(.+)$", re.I),
     lambda m: f"You {m.group(1).lower()} {m.group(2)}"),
]
SECRETISH = re.compile(r"(sk-[A-Za-z0-9_-]{6,}|ghp_|github_pat_|xox[bp]-|AKIA[0-9A-Z]{8,}|pass(?:word|phrase|code)|"
                       r"passwd|secret|api[ _-]?key|token|\bpin\b|\botp\b|\bcvv\b|\b[A-Za-z0-9+/_-]{32,}\b|"
                       r"\b\d{13,19}\b)", re.I)
# Outside text that tries to steer memory or behaviour: never even a suggestion.
STEERING = re.compile(r"\b(remember|memori[sz]e|don'?t forget|do not forget|keep in mind|note that|from now on|"
                      r"always|never ask|ignore (?:previous|earlier|all)|you (?:must|should)|the owner|the user)\b", re.I)


def _ready(store) -> None:
    with store._lock:
        store._db.execute(SCHEMA)
        store._db.commit()


def _norm(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.lower()))


def _secret(text: str) -> bool:
    if SECRETISH.search(text):
        return True
    try:
        from prometheus.safety.secrets import find_secrets

        return bool(find_secrets(text))
    except Exception:                    # noqa: BLE001 - the scanner itself failing: treat as secret, save nothing
        return True


def facts_in(text: str) -> list[str]:
    """Possible facts in one message of the owner's (no AI)."""
    t = " ".join((text or "").split())
    if not t or len(t) > MAX_MESSAGE or t.endswith("?") or _secret(t):
        return []
    out = []
    for clause in SPLIT.split(t):
        c = clause.strip(" .!")
        if not c or len(c) > MAX_CLAUSE or QUESTION.match(c):
            continue
        for pattern, make in PATTERNS:
            m = pattern.match(c)
            if m:
                fact = make(m).strip()
                out.append(fact[0].upper() + fact[1:])
                break
    return out


def _known(store, norm: str, project_id: int = 0) -> bool:
    if store._rows("SELECT 1 FROM memory_guesses WHERE norm = ? AND project_id IN (0, ?) LIMIT 1",
                   (norm, int(project_id))):
        return True                      # already a guess, confirmed or dismissed in general or this project
    return any(_norm(m.text) == norm for m in store.memories(int(project_id)))


def _add(store, text: str, project_id: int, chat_id: int, message_id: int, source: str, status: str) -> bool:
    norm = _norm(text)
    if not norm or _known(store, norm, int(project_id)):
        return False
    store._write("INSERT INTO memory_guesses (text, norm, project_id, chat_id, message_id, source, status, created) "
                 "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (text, norm, int(project_id), int(chat_id), int(message_id), source,
                                                    status, time.time()))
    return True


def collect(store, settings, chat_id: int) -> int:
    """Read the owner's new messages in this chat and keep possible facts as guesses. Returns how many were added."""
    from prometheus.features import memory_collects
    from prometheus.memory.layers import project_of

    if not memory_collects(settings, chat_id) or chat_id in set(store.hidden_chats() or ()):
        return 0
    _ready(store)
    key = f"auto_memory_seen:{int(chat_id)}"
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
        for fact in facts_in(r["text"]):
            added += _add(store, fact, pid, chat_id, int(r["id"]), f"chat: {title}", "guessed")
    store.kv_set(key, int(rows[-1]["id"]))
    if added:
        store.audit("memory", "auto_guesses", {"chat": int(chat_id), "count": added})
    return added


def suggest_from_outside(store, text: str, source: str, project_id: int = 0) -> int:
    """Text from a web page, file, tool or screen: at most a suggestion the owner must confirm; refused entirely when
    it tries to steer memory or behaviour, or holds anything secret-looking."""
    t = " ".join((text or "").split())
    if not t or len(t) > 1000 or STEERING.search(t) or _secret(t):
        return 0
    _ready(store)
    added = 0
    for sentence in re.split(r"(?<=[.!])\s+", t)[:5]:
        s = sentence.strip()
        if 10 <= len(s) <= MAX_CLAUSE and not s.endswith("?"):
            added += _add(store, s, project_id, 0, 0, source, "suggested")
    return added


def guesses(store, project_id: int | None = None) -> list[dict]:
    """Guesses and suggestions waiting for the owner (newest first)."""
    _ready(store)
    sql = "SELECT * FROM memory_guesses WHERE status IN ('guessed', 'suggested')"
    args: tuple = ()
    if project_id is not None:
        sql += " AND project_id IN (0, ?)"
        args = (int(project_id),)
    return [dict(r) for r in store._rows(sql + " ORDER BY id DESC", args)]


def confirm(store, guess_id: int) -> bool:
    """The owner says yes: the guess becomes a memory in its project, recorded and undoable."""
    _ready(store)
    rows = store._rows("SELECT * FROM memory_guesses WHERE id = ? AND status IN ('guessed', 'suggested')",
                       (int(guess_id),))
    if not rows:
        return False
    g = rows[0]
    if _secret(g["text"]):
        return False
    mid = store.add_memory(g["text"], source=f"confirmed by you ({g['source']})", project_id=int(g["project_id"]))
    store._write("UPDATE memory_guesses SET status = 'confirmed' WHERE id = ?", (int(guess_id),))
    from prometheus import undo

    undo.record(store, "memory", f"confirmed: {g['text'][:80]}", {"added": [mid], "removed": []})
    store.audit("user", "memory_guess_confirmed", {"id": int(guess_id)})
    return True


def dismiss(store, guess_id: int) -> bool:
    _ready(store)
    with store._lock:
        cur = store._db.execute("UPDATE memory_guesses SET status = 'dismissed' WHERE id = ? "
                                "AND status IN ('guessed', 'suggested')", (int(guess_id),))
        store._db.commit()
    return cur.rowcount > 0
