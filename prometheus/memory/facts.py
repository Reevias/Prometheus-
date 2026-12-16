"""Facts about the owner and the people, places and things in their life, linked together.

Each fact is (subject, attribute, value): ("Ravi", "relation", "brother"), ("Ravi", "lives in", "Pune"),
("me", "phone", "98…"). A value that names another subject links the two, so a question about "my brother"
brings up everything known about Ravi. When a fact changes (a new phone number), the old one is kept with the date
it stopped being true. Every night a tidy-up merges duplicates and closes facts whose date has passed; each change
is listed on the Memory page with Undo.

M8 8.2: a fact is *stated* (the owner said it: kept forever, full strength, removed only by the owner) or *guessed*
(Prometheus worked it out: a confidence that rises when the owner confirms it and slowly fades when it isn't; below
HIDE_BELOW it is hidden, never deleted). A guess can never replace or close a stated fact. Every owner change
(change, remove, confirm, promote) goes in the M7 undo list.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass

SCHEMA = """
CREATE TABLE IF NOT EXISTS facts (id INTEGER PRIMARY KEY, subject TEXT NOT NULL, attribute TEXT NOT NULL,
    value TEXT NOT NULL, created REAL NOT NULL, until REAL, source TEXT NOT NULL DEFAULT '', replaced_by INTEGER);
CREATE INDEX IF NOT EXISTS facts_subject ON facts (subject);
CREATE TABLE IF NOT EXISTS fact_changes (id INTEGER PRIMARY KEY, created REAL NOT NULL, text TEXT NOT NULL,
    undo TEXT NOT NULL, undone INTEGER NOT NULL DEFAULT 0);
"""
OWNER = "me"
OWNER_WORDS = {"me", "i", "myself", "owner", "user", "the user", "the owner"}
# attributes that can hold several values at once (everything else has one current value)
MANY = {"likes", "dislikes", "hobby", "hobbies", "friend", "friends", "allergy", "allergies", "studies", "subject",
        "subjects", "language", "languages", "pet", "pets", "child", "children", "sibling", "siblings", "skill",
        "skills", "goal", "goals", "favourite", "favorite", "interest", "interests", "knows", "works with"}
DATED = re.compile(r"\b(exam|test|trip|appointment|deadline|interview|meeting|flight|travel|plan|event|due)\b", re.I)
MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov",
                                      "dec"], 1)}
SECRET = re.compile(r"pass(word|phrase)|passwd|secret|api[ _-]?key|token|\bpin\b|\botp\b|cvv|card number|"
                    r"sk-[A-Za-z0-9_-]{6,}|ghp_|\b\d{12,19}\b", re.I)
PROMPT_FACTS = 25
DAY = 86400.0
GUESS_START = 0.5        # a new guess
CONFIRM_STEP = 0.2       # each "yes, that's right"
HALF_LIFE_DAYS = 180     # an unused guess loses half its confidence in about six months
HIDE_BELOW = 0.2         # weaker guesses are hidden (kept, shown under "hidden guesses")
MIGRATE = (("kind", "TEXT NOT NULL DEFAULT 'stated'"), ("confidence", "REAL"), ("last_confirmed", "REAL"))


@dataclass
class Fact:
    id: int
    subject: str
    attribute: str
    value: str
    created: float
    until: float | None
    source: str
    kind: str = "stated"
    confidence: float | None = None
    last_confirmed: float | None = None

    def sentence(self) -> str:
        who = "You" if self.subject == OWNER else self.subject
        if self.attribute == "relation":
            return f"{who} is your {self.value}" if self.subject != OWNER else f"You are {self.value}"
        return f"{who}: {self.attribute} = {self.value}"


def clean_subject(s: str) -> str:
    s = " ".join(str(s or "").split()).strip(" .")
    if s.lower() in OWNER_WORDS:
        return OWNER
    return s[:80]


def _has_secret(text: str) -> bool:
    if SECRET.search(text):
        return True
    try:
        from prometheus.safety.secrets import find_secrets

        return bool(find_secrets(text))
    except Exception:                    # noqa: BLE001 - fail closed if scanner errors
        return True


def _norm(s: str) -> str:
    return " ".join(str(s or "").lower().split()).strip(" .")


class Facts:
    def __init__(self, store, clock=time.time):
        self.store, self.clock = store, clock
        with store._lock:
            store._db.executescript(SCHEMA)
            have = {r[1] for r in store._db.execute("PRAGMA table_info(facts)")}
            for name, decl in MIGRATE:                      # 8.2: old rows count as stated
                if name not in have:
                    store._db.execute(f"ALTER TABLE facts ADD COLUMN {name} {decl}")
            store._db.commit()

    # -- reading ---------------------------------------------------------------------------
    def _facts(self, where: str = "", args: tuple = ()) -> list[Fact]:
        rows = self.store._rows(f"SELECT * FROM facts {where} ORDER BY created, id", args)
        return [Fact(r["id"], r["subject"], r["attribute"], r["value"], r["created"], r["until"], r["source"],
                     r["kind"] or "stated", r["confidence"], r["last_confirmed"]) for r in rows]

    def strength(self, f: Fact) -> float:
        """Stated: always 1. Guessed: its confidence, halved every HALF_LIFE_DAYS since it was last confirmed."""
        if f.kind != "guessed":
            return 1.0
        since = max(0.0, self.clock() - (f.last_confirmed or f.created)) / DAY
        return max(0.0, min(1.0, float(f.confidence or 0.0))) * 0.5 ** (since / HALF_LIFE_DAYS)

    def _open(self) -> list[Fact]:
        """Every fact that is true now, hidden guesses included."""
        return self._facts("WHERE until IS NULL")

    def current(self) -> list[Fact]:
        """What Prometheus uses and shows: stated facts and guesses that haven't faded below HIDE_BELOW."""
        return [f for f in self._open() if f.kind != "guessed" or self.strength(f) >= HIDE_BELOW]

    def hidden(self) -> list[Fact]:
        """Guesses that faded: kept, not used, shown on the Memory page so the owner can confirm or remove them."""
        return [f for f in self._open() if f.kind == "guessed" and self.strength(f) < HIDE_BELOW]

    def all(self) -> list[Fact]:
        return self._facts()

    def get(self, fact_id: int) -> Fact | None:
        got = self._facts("WHERE id = ?", (fact_id,))
        return got[0] if got else None

    def subjects(self) -> list[str]:
        return sorted({f.subject for f in self.current()}, key=lambda s: (s != OWNER, s.lower()))

    def about(self, subject: str, past: bool = True) -> list[Fact]:
        shown = {f.id for f in self.current()}
        return [f for f in self._facts("WHERE lower(subject) = lower(?)" + ("" if past else " AND until IS NULL"),
                                       (subject,)) if f.until is not None or f.id in shown]

    def history(self, fact_id: int) -> list[Fact]:
        """The values this fact replaced, newest first."""
        out, seen, todo = [], {fact_id}, [fact_id]
        while todo:
            for f in self._facts("WHERE replaced_by = ?", (todo.pop(),)):
                if f.id not in seen:
                    seen.add(f.id)
                    out.append(f)
                    todo.append(f.id)
        return sorted(out, key=lambda f: (f.until or 0, f.id), reverse=True)

    def relevant(self, text: str, limit: int = PROMPT_FACTS) -> list[str]:
        """Lines for the planner: facts about whoever the request mentions, one link further, and the owner."""
        words = set(re.findall(r"[a-z0-9']+", (text or "").lower()))
        current = self.current()
        hit = set()
        for f in current:
            names = set(re.findall(r"[a-z0-9']+", f.subject.lower()))
            vals = set(re.findall(r"[a-z0-9']+", f.value.lower()))
            if names & words or (f.attribute == "relation" and vals & words):
                hit.add(f.subject)
        subjects = {s.lower() for s in hit}
        for f in current:                       # one link further: a value that names another subject
            if f.subject.lower() in subjects and f.value.lower() in {c.subject.lower() for c in current}:
                hit.add(next(c.subject for c in current if c.subject.lower() == f.value.lower()))
        chosen = [f for f in current if f.subject in hit] + [f for f in current if f.subject == OWNER
                                                             and f.subject not in hit]
        lines = []
        for f in chosen[:limit]:
            line = f.sentence() + (" (a guess, not confirmed)" if f.kind == "guessed" else "")
            old = [o for o in self._facts("WHERE replaced_by = ?", (f.id,))]
            if old:
                line += f" (before {time.strftime('%d %b %Y', time.localtime(old[-1].until or 0))}: {old[-1].value})"
            lines.append(line)
        return lines

    # -- saving ---------------------------------------------------------------------------
    def save(self, subject: str, attribute: str, value: str, source: str = "",
             kind: str = "stated") -> tuple[int | None, str]:
        """Save one fact. Returns (id, what to tell the owner). A changed single fact keeps the old value, dated.

        kind="guessed": Prometheus worked it out. It starts at GUESS_START, never replaces or closes a stated fact,
        and is never saved when it looks secret. The owner saying a guessed fact makes it stated."""
        kind = "guessed" if kind == "guessed" else "stated"
        subject, attribute = clean_subject(subject), _norm(attribute)[:60]
        value = " ".join(str(value or "").split())[:200]
        if not (subject and attribute and value) or _has_secret(f"{subject} {attribute} {value}"):
            return None, ""
        same = [f for f in self._open() if f.subject.lower() == subject.lower() and f.attribute == attribute]
        match = next((f for f in same if _norm(f.value) == _norm(value)), None)
        now = self.clock()
        if match is not None:
            if kind == "stated" and match.kind == "guessed":     # the owner said it: no longer a guess
                self.store._write("UPDATE facts SET kind = 'stated', confidence = NULL, last_confirmed = ?, "
                                  "source = ? WHERE id = ?", (now, source or match.source, match.id))
                return match.id, self.get(match.id).sentence()
            return None, ""                                    # already known
        if kind == "guessed" and attribute not in MANY and any(f.kind == "stated" for f in same):
            return None, ""                                    # a guess never replaces what the owner said
        known = next((f.subject for f in self._open() if f.subject.lower() == subject.lower()), subject)
        new_id = self.store._write(
            "INSERT INTO facts (subject, attribute, value, created, source, kind, confidence, last_confirmed) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (known, attribute, value, now, source, kind, GUESS_START if kind == "guessed" else None, now))
        fact = self.get(new_id)
        if same and attribute not in MANY:
            for old in same:
                self.store._write("UPDATE facts SET until = ?, replaced_by = ? WHERE id = ?", (now, new_id, old.id))
            return new_id, f"{fact.sentence()} (was {same[-1].value})"
        return new_id, fact.sentence()

    # -- the owner's changes (each one in the M7 undo list) ------------------------------------------------------
    def _undo(self, summary: str, restore: list[int], delete: list[int] | None = None) -> None:
        from prometheus import undo

        rows = [self._row(i) for i in restore if self.store._rows("SELECT 1 FROM facts WHERE id = ?", (i,))]
        undo.record(self.store, "fact_change", summary, {"restore": rows, "delete": list(delete or [])},
                    now=self.clock())

    def apply_undo(self, data: dict) -> None:
        """Put the rows back as they were before an owner change (used by the M7 undo list)."""
        for fid in data.get("delete", []):
            self.forget(int(fid))
        for f in data.get("restore", []):
            self._mark(f, deleted=False)              # brought back: the other copy brings it back too (audit 8.8)
            self.store._write("INSERT OR REPLACE INTO facts (id, subject, attribute, value, created, until, source, "
                              "replaced_by, kind, confidence, last_confirmed) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                              (f["id"], f["subject"], f["attribute"], f["value"], f["created"], f["until"],
                               f["source"], f.get("replaced_by"), f.get("kind") or "stated", f.get("confidence"),
                               f.get("last_confirmed")))

    def change(self, fact_id: int, value: str, source: str = "changed by you") -> int | None:
        """The owner gives a new value: the old one is kept as past; the new one is stated. Undoable."""
        f = self.get(fact_id)
        value = " ".join(str(value or "").split())[:200]
        if f is None or f.until is not None or not value or _has_secret(f"{f.attribute} {value}"):
            return None
        if _norm(value) == _norm(f.value):
            return fact_id
        before = [x.id for x in self._open() if x.subject.lower() == f.subject.lower() and x.attribute == f.attribute]
        now = self.clock()
        new_id = self.store._write(
            "INSERT INTO facts (subject, attribute, value, created, source, kind, last_confirmed) "
            "VALUES (?, ?, ?, ?, ?, 'stated', ?)", (f.subject, f.attribute, value, now, source, now))
        self._undo(f"Changed {f.subject} {f.attribute}: {f.value} → {value}", before, [new_id])
        self.store._write("UPDATE facts SET until = ?, replaced_by = ? WHERE id = ?", (now, new_id, fact_id))
        return new_id

    def remove(self, fact_id: int) -> bool:
        """The owner forgets a fact (the only way a stated fact goes); the value it replaced becomes current again,
        as before. Undoable from the undo list."""
        f = self.get(fact_id)
        if f is None:
            return False
        older = [x.id for x in self._facts("WHERE replaced_by = ?", (fact_id,))]
        self._undo(f"Forgot: {f.sentence()}", [fact_id] + older)
        self.forget(fact_id)
        return True

    def confirm(self, fact_id: int) -> bool:
        """'Yes, that's right' for a guess: confidence up, the fade starts again (a hidden guess comes back)."""
        f = self.get(fact_id)
        if f is None or f.until is not None:
            return False
        if f.kind != "guessed":
            return True
        self._undo(f"Confirmed the guess: {f.sentence()}", [fact_id])
        self.store._write("UPDATE facts SET confidence = ?, last_confirmed = ? WHERE id = ?",
                          (min(1.0, float(f.confidence or 0.0) + CONFIRM_STEP), self.clock(), fact_id))
        return True

    def promote(self, fact_id: int) -> bool:
        """The owner marks a guess as true: it becomes a stated fact, kept forever. Undoable."""
        f = self.get(fact_id)
        if f is None or f.until is not None:
            return False
        if f.kind != "guessed":
            return True
        self._undo(f"Marked as true: {f.sentence()}", [fact_id])
        self.store._write("UPDATE facts SET kind = 'stated', confidence = NULL, last_confirmed = ? WHERE id = ?",
                          (self.clock(), fact_id))
        return True

    def _mark(self, f, deleted: bool = True) -> None:
        """Tell the other copy (sync) that this fact went or came back (audit 8.8)."""
        from prometheus import sync

        get = f.get if isinstance(f, dict) else lambda k: getattr(f, k)
        sync.mark(self.store, "facts", sync._tkey_fact(get("subject"), get("attribute"), get("value"), get("created")),
                  deleted=deleted)

    def forget(self, fact_id: int) -> None:
        """Undo a saved fact: delete it and make the value it replaced current again. The other copy forgets it too."""
        rows = self.store._rows("SELECT * FROM facts WHERE id = ?", (fact_id,))
        if rows:
            self._mark(dict(rows[0]))
        self.store._write("UPDATE facts SET until = NULL, replaced_by = NULL WHERE replaced_by = ?", (fact_id,))
        self.store._write("DELETE FROM facts WHERE id = ?", (fact_id,))

    # -- the nightly tidy-up ------------------------------------------------------------------
    def _log(self, text: str, undo: list) -> None:
        self.store._write("INSERT INTO fact_changes (created, text, undo) VALUES (?, ?, ?)",
                          (self.clock(), text, json.dumps(undo)))

    def changes(self, since_days: float = 3) -> list[dict]:
        rows = self.store._rows("SELECT * FROM fact_changes WHERE created > ? AND undone = 0 ORDER BY id DESC",
                                (self.clock() - since_days * 86400,))
        return [dict(r) for r in rows]

    def undo_change(self, change_id: int) -> bool:
        rows = self.store._rows("SELECT undo FROM fact_changes WHERE id = ? AND undone = 0", (change_id,))
        if not rows:
            return False
        for op in json.loads(rows[0]["undo"]):
            if op[0] == "restore":                 # a fact row as it was
                f = op[1]
                self.apply_undo({"restore": [f]})
            elif op[0] == "memory":
                self.store.add_memory(op[1], source=op[2])
        self.store._write("UPDATE fact_changes SET undone = 1 WHERE id = ?", (change_id,))
        return True

    def _row(self, fact_id: int) -> dict:
        return dict(self.store._rows("SELECT * FROM facts WHERE id = ?", (fact_id,))[0])

    def _date_passed(self, value: str, set_on: float) -> bool:
        """'12 March', '2026-11-03', '3/11' → True when that day is over (the year guessed from when it was said)."""
        now, v = self.clock(), value.lower()
        m = re.search(r"\b(20\d\d)-(\d{1,2})-(\d{1,2})\b", v)
        if m:
            day = time.mktime((int(m[1]), int(m[2]), int(m[3]), 23, 59, 0, 0, 0, -1))
            return day < now
        m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b", v) \
            or re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+(\d{1,2})\b", v)
        if not m:
            return False
        a, b = m.group(1), m.group(2)
        day_n, mon = (int(a), MONTHS[b[:3]]) if a.isdigit() else (int(b), MONTHS[a[:3]])
        year = time.localtime(set_on).tm_year
        when = time.mktime((year, mon, day_n, 23, 59, 0, 0, 0, -1))
        if when < set_on - 86400:                  # said in December about "5 Jan": next year
            when = time.mktime((year + 1, mon, day_n, 23, 59, 0, 0, 0, -1))
        return when < now

    def tidy(self) -> list[str]:
        """Merge duplicates, settle double values and close events whose date has passed. Returns what changed."""
        done = []
        current = self._open()
        # 1. the same subject spelled differently ("ravi" and "Ravi"): use the first spelling
        first: dict[str, str] = {}
        for f in current:
            first.setdefault(f.subject.lower(), f.subject)
        for f in current:
            if f.subject != first[f.subject.lower()]:
                undo = [("restore", self._row(f.id))]
                self.store._write("UPDATE facts SET subject = ? WHERE id = ?", (first[f.subject.lower()], f.id))
                self._log(f"Merged '{f.subject}' into '{first[f.subject.lower()]}'", undo)
                done.append(f"merged {f.subject}")
        # 2. the same fact twice: keep the stated one, else the oldest (never a guess over what the owner said)
        seen: dict[tuple, int] = {}
        for f in sorted(self._open(), key=lambda f: (f.kind == "guessed", f.created, f.id)):
            key = (f.subject.lower(), f.attribute, _norm(f.value))
            if key in seen:
                undo = [("restore", self._row(f.id))]
                self._mark(f)                         # else the other copy sends the double back (audit 8.8)
                self.store._write("DELETE FROM facts WHERE id = ?", (f.id,))
                self._log(f"Removed a duplicate: {f.sentence()}", undo)
                done.append("duplicate")
            else:
                seen[key] = f.id
        # 3. two current values where there should be one: the newer wins, the older is kept as past
        #    a stated value always wins over a guess, however new the guess is
        groups: dict[tuple, list[Fact]] = {}
        for f in self._open():
            if f.attribute not in MANY:
                groups.setdefault((f.subject.lower(), f.attribute), []).append(f)
        for facts in groups.values():
            stated = [f for f in facts if f.kind != "guessed"]
            keep = (stated or facts)[-1]
            for old in facts:
                if old.id == keep.id:
                    continue
                undo = [("restore", self._row(old.id))]
                self.store._write("UPDATE facts SET until = ?, replaced_by = ? WHERE id = ?",
                                  (max(keep.created, old.created), keep.id, old.id))
                self._log(f"Kept the {'stated' if keep.kind != 'guessed' else 'newer'} {old.attribute} for "
                          f"{old.subject}: {keep.value} (the other one, {old.value}, is kept as past)", undo)
                done.append("settled")
        # 4. events whose date is over
        for f in self._open():
            if DATED.search(f.attribute + " " + f.value) and self._date_passed(f.value, f.created):
                undo = [("restore", self._row(f.id))]
                self.store._write("UPDATE facts SET until = ? WHERE id = ?", (self.clock(), f.id))
                self._log(f"Marked as past (its date is over): {f.sentence()}", undo)
                done.append("past")
        # 5. plain memories saved twice
        texts: dict[str, int] = {}
        for m in self.store.memories():
            key = _norm(m.text)
            if key in texts:
                self.store.delete_memory(m.id)
                self._log(f"Removed a repeated memory: {m.text[:120]}", [("memory", m.text, m.source)])
                done.append("memory")
            else:
                texts[key] = m.id
        return done
