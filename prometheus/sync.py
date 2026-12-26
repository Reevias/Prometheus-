"""Keeping the laptop and the always-on cloud copy the same.

Every 10 minutes while the laptop is on, it sends the cloud copy what changed and gets back what changed there,
over the private Tailscale link, with a shared sync key. Rows are matched by what they are, not by number
(a chat by its title and start time, a message by its chat, time and text, a flashcard by deck and question…), so
nothing is doubled and nothing is lost: chats from the phone appear on the laptop, and the other way round.

Synced: chats and messages, memories, people and facts, flashcards (the most-practised copy wins), spending,
deadlines, reminders and standing goals (a reminder that rang on one side is marked rung on the other).
While the laptop is on, the cloud copy stays quiet (no reminders, alerts or briefings of its own), so nothing
arrives twice; when the laptop has been away for 15 minutes, the cloud takes over.
"""
from __future__ import annotations

import hashlib
import secrets
import threading
import time

from prometheus.safety.web import shared_client

TOKEN_KEY = "SYNC_TOKEN"
PRIVATE_NOTE = "(made from your private files on the laptop: open it there to read it)"
EVERY = 600
AWAY = 900
LIMIT = 5000


def _h(text: str) -> str:
    return hashlib.sha256((text or "").encode()).hexdigest()[:16]


def _tables(store) -> set[str]:
    return {r["name"] for r in store._rows("SELECT name FROM sqlite_master WHERE type = 'table'")}


def _tkey_mem(created: float, text: str) -> str:
    return f"{round(float(created or 0), 3)}:{_h(text)}"


def _tkey_fact(subject: str, attribute: str, value: str, created: float) -> str:
    return f"{str(subject or '').lower()}|{attribute}|{value}|{round(float(created or 0), 3)}"


KEEP = 5000
KINDS = ("memories", "facts", "lessons")


def _marks(raw) -> dict[str, list]:
    """{key: [1 deleted / 0 brought back, when]}; anything else in the data is ignored."""
    if not isinstance(raw, dict):
        return {}
    out = {}
    for k, v in raw.items():
        if isinstance(k, str) and isinstance(v, list) and len(v) == 2 and v[0] in (0, 1) \
                and isinstance(v[1], (int, float)):
            out[k] = [int(v[0]), float(v[1])]
    return out


def _keep_marks(store, kind: str, marks: dict) -> None:
    if len(marks) > KEEP:
        marks = dict(sorted(marks.items(), key=lambda kv: kv[1][1])[-KEEP:])
    store.kv_set(f"marks_{kind}", marks)


def mark(store, kind: str, key: str, deleted: bool = True, now: float | None = None) -> None:
    """Note on this copy that a memory, fact or lesson was deleted (or brought back by Undo), so the other copy does
    the same at the next sync (audit 8.8). kind: "memories", "facts" or "lessons". The newest mark wins; the oldest
    deletes are dropped first once there are more than KEEP."""
    now = time.time() if now is None else now
    gone = [g for g in store.kv_get(f"deleted_{kind}", []) or [] if isinstance(g, str) and g != key]
    if deleted:
        gone.append(key)
    store.kv_set(f"deleted_{kind}", gone[-KEEP:])
    marks = _marks(store.kv_get(f"marks_{kind}", {}))
    marks[key] = [1 if deleted else 0, now]
    _keep_marks(store, kind, marks)


def _settle(store, kind: str, data: dict) -> tuple[set[str], set[str]]:
    """Put the other copy's deletes and Undos together with this copy's. Returns (every deleted key, the keys that
    are newly deleted here and must be removed now). A key brought back here after the other copy deleted it stays."""
    gone = [g for g in store.kv_get(f"deleted_{kind}", []) or [] if isinstance(g, str)]
    marks = _marks(store.kv_get(f"marks_{kind}", {}))
    theirs = _marks(data.get(f"marks_{kind}"))
    for k, (state, when) in theirs.items():           # brought back on the other copy after it was deleted here
        if state == 0 and when > marks.get(k, [1, 0.0])[1]:
            gone = [g for g in gone if g != k]
            marks[k] = [0, when]
    have, newly = set(gone), []
    for k in data.get(f"deleted_{kind}", []) or []:
        if not isinstance(k, str) or k in have:
            continue
        when = theirs.get(k, [1, 0.0])[1]
        mine = marks.get(k)
        if mine and mine[0] == 0 and mine[1] >= when:
            continue                                  # brought back here later than it was deleted there
        gone.append(k)
        have.add(k)
        newly.append(k)
        marks[k] = [1, when]
    store.kv_set(f"deleted_{kind}", gone[-KEEP:])
    _keep_marks(store, kind, marks)
    return set(gone[-KEEP:]), set(newly)


def export(store, since: float) -> dict:
    """Everything made or changed after `since` (small tables are sent whole; their keys make that harmless)."""
    have = _tables(store)
    proj_uid: dict[int, str] = {0: ""}
    prows = []
    if "projects" in have:
        for r in store._rows("SELECT id, name, about, created, trashed, uid FROM projects"):
            uid = r["uid"] if "uid" in r.keys() else ""
            if uid:
                proj_uid[int(r["id"])] = uid
                prows.append({"uid": uid, "name": r["name"], "about": r["about"],
                              "created": r["created"], "trashed": r["trashed"]})
    chats = {}
    for r in store._rows("SELECT * FROM chats"):
        pid = int(r["project_id"] or 0) if "project_id" in r.keys() else 0
        chats[r["id"]] = (r["title"], r["created"], r["uid"], proj_uid.get(pid, ""))
    out = {"deleted_chats": [g for g in store.kv_get("deleted_chats", []) or [] if isinstance(g, str)],
           "projects": prows,
           "chats": [{"title": t, "created": c, "uid": u, "project_uid": pu} for t, c, u, pu in chats.values()],
           "messages": [{"chat": list(chats.get(r["chat_id"], ("", 0, ""))[:3]), "role": r["role"],
                         "text": PRIVATE_NOTE if r["private"] else r["text"],
                         "created": r["created"], "model": r["model"], "private": r["private"], "topic": r["topic"]}
                        for r in store._rows("SELECT * FROM messages WHERE created > ? ORDER BY id LIMIT ?",
                                             (since, LIMIT)) if r["chat_id"] in chats],
           "memories": [{"text": r["text"], "created": r["created"], "source": r["source"],
                         "project_uid": proj_uid.get(int(r["project_id"] or 0), "")}
                        for r in store._rows("SELECT * FROM memories")
                        if int(r["project_id"] or 0) in proj_uid],       # a deleted project's rows never go as General
           "deleted_memories": [g for g in store.kv_get("deleted_memories", []) or [] if isinstance(g, str)],
           "reminders": [{"chat": list(chats.get(r["chat_id"], ("", 0, ""))[:3]), "text": r["text"], "due": r["due"],
                          "repeat": r["repeat"], "state": r["state"], "created": r["created"], "kind": r["kind"]}
                         for r in store._rows("SELECT * FROM reminders")]}
    if "facts" in have:
        frows = []
        for r in store._rows("SELECT * FROM facts"):
            keys = set(r.keys())
            frows.append({
                "subject": r["subject"], "attribute": r["attribute"], "value": r["value"],
                "created": r["created"], "until": r["until"], "source": r["source"],
                "kind": r["kind"] if "kind" in keys else "stated",
                "confidence": r["confidence"] if "confidence" in keys else None,
                "last_confirmed": r["last_confirmed"] if "last_confirmed" in keys else None,
            })
        out["facts"] = frows
    out["deleted_facts"] = [g for g in store.kv_get("deleted_facts", []) or [] if isinstance(g, str)]
    if "correction_lessons" in have:
        out["correction_lessons"] = [
            {"kind": r["kind"], "text": r["text"], "norm": r["norm"],
             "project_uid": proj_uid.get(int(r["project_id"] or 0), ""),
             "source": r["source"], "created": r["created"]}
            for r in store._rows("SELECT * FROM correction_lessons") if int(r["project_id"] or 0) in proj_uid
        ]
    out["deleted_lessons"] = [g for g in store.kv_get("deleted_lessons", []) or [] if isinstance(g, str)]
    for kind in KINDS:
        out[f"marks_{kind}"] = _marks(store.kv_get(f"marks_{kind}", {}))
    if "cards" in have:
        out["cards"] = [dict(r) for r in store._rows("SELECT deck, question, answer, source, ease, interval, due, "
                                                     "reps, lapses, created FROM cards")]
    if "spending" in have:
        out["spending"] = [dict(r) for r in store._rows("SELECT created, amount, kind, merchant, category, source, "
                                                        "ref FROM spending")]
    if "assignments" in have:
        out["assignments"] = [dict(r) for r in store._rows("SELECT title, due, source, ref, done, created "
                                                           "FROM assignments")]
    return out


def merge(store, data: dict, trust_goals: bool = True, prefer_incoming: bool = False) -> dict:
    """Add what this side doesn't have yet. Returns counts of what was new.
    trust_goals=False (the laptop taking the cloud's changes): standing goals arrive as 'needs_ok' and only run
    after the owner says yes here, so a compromised cloud machine can't make the laptop run commands.
    prefer_incoming: True when the cloud copy merges updates from the laptop (the laptop wins on clashes)."""
    from prometheus import projects as pj
    from prometheus.memory import corrections
    from prometheus.memory.facts import MANY, Facts
    from prometheus.study import Study

    pj.ready(store)
    Facts(store)                       # make sure the tables exist on this side
    corrections._ready(store)
    Study(store)
    from prometheus.assignments import Assignments
    from prometheus.money import Money

    Money(store)
    Assignments(store)
    n = {k: 0 for k in ("chats", "messages", "memories", "facts", "lessons", "projects", "cards", "spending",
                        "assignments", "reminders")}
    from prometheus.memory.store import chat_uid_for

    def uid_of(key) -> str:
        """[title, created, uid]; an older copy sends no uid: the same id is worked out from title and start time."""
        return str(key[2]) if len(key) > 2 and key[2] else chat_uid_for(key[0], key[1])

    # M8 8.7: projects (folder paths stay local, never synced)
    existing_projs = {r["uid"]: dict(r) for r in store._rows("SELECT * FROM projects") if r["uid"]}
    for p in data.get("projects", []):
        puid = str(p.get("uid") or "")
        if not puid:
            continue
        if puid not in existing_projs:
            # on the laptop (trust_goals=False) a project made on the cloud copy is outside text, like an imported
            # project file, until the owner edits it here: its instructions never steer the laptop (audit 8.8)
            store._write("INSERT INTO projects (name, folder, about, created, trashed, uid, imported) "
                         "VALUES (?, '', ?, ?, ?, ?, ?)",
                         (p["name"], p.get("about", ""), float(p.get("created") or time.time()),
                          float(p.get("trashed") or 0), puid, 0 if trust_goals else 1))
            n["projects"] += 1
        elif prefer_incoming:
            cur = existing_projs[puid]
            if (cur["name"], cur["about"], cur["trashed"]) != (p["name"], p.get("about", ""), float(p.get("trashed") or 0)):
                store._write("UPDATE projects SET name = ?, about = ?, trashed = ? WHERE id = ?",
                             (p["name"], p.get("about", ""), float(p.get("trashed") or 0), cur["id"]))
    proj_id_by_uid = {"": 0, **{r["uid"]: int(r["id"]) for r in store._rows("SELECT id, uid FROM projects") if r["uid"]}}
    proj_uid_by_id = {0: "", **{v: k for k, v in proj_id_by_uid.items() if k}}

    # chats deleted on either side stay deleted: deleted here too, and never added back (laptop check, 20 Nov)
    gone = {g for g in store.kv_get("deleted_chats", []) or [] if isinstance(g, str)}
    incoming = {g for g in data.get("deleted_chats", []) or [] if isinstance(g, str)}
    for r in store._rows("SELECT id, uid FROM chats"):
        if r["uid"] in incoming:
            store.delete_chat(r["id"])
    if incoming - gone:
        store.kv_set("deleted_chats", sorted(gone | incoming)[-5000:])
    gone |= incoming
    # a chat is known by its permanent id, not its title: a renamed chat isn't added again under its old name
    chat_ids = {r["uid"]: r["id"] for r in store._rows("SELECT id, uid FROM chats")}

    def chat_id(key, project_uid: str | None = None) -> int | None:
        """project_uid None (a message or reminder naming its chat): the chat's project is left as it is."""
        if not key or not key[0]:
            return None
        uid = uid_of(key)
        if uid in gone:
            return None
        pid = proj_id_by_uid.get(str(project_uid or ""), 0)
        if uid not in chat_ids:
            chat_ids[uid] = store._write("INSERT INTO chats (title, created, uid, project_id) VALUES (?, ?, ?, ?)",
                                         (key[0], round(float(key[1] or 0), 3), uid, pid))
            n["chats"] += 1
        elif prefer_incoming and project_uid is not None and str(project_uid) in proj_id_by_uid:
            if store._rows("SELECT 1 FROM chats WHERE id = ? AND project_id != ?", (chat_ids[uid], pid)):
                pj.set_chat_project(store, chat_ids[uid], pid)   # its saved chat parts and guesses move too (M2)
        return chat_ids[uid]

    for c in data.get("chats", []):
        chat_id([c["title"], c["created"], c.get("uid", "")], str(c.get("project_uid") or ""))
    seen = {(r["chat_id"], round(r["created"], 3), _h(r["text"]))
            for r in store._rows("SELECT chat_id, created, text FROM messages WHERE created > ?",
                                 (min([m["created"] for m in data.get("messages", [])] or [time.time()]) - 1,))}
    for m in data.get("messages", []):
        cid = chat_id(m["chat"])
        if cid is None or (cid, round(m["created"], 3), _h(m["text"])) in seen:
            continue
        mid = store._write("INSERT INTO messages (chat_id, role, text, created, model, private, topic) VALUES "
                           "(?, ?, ?, ?, ?, ?, ?)", (cid, m["role"], m["text"], m["created"], m.get("model", ""),
                                                     int(m.get("private", 0)), m.get("topic", "")))
        store._index("message", mid, m["text"])
        n["messages"] += 1

    # memories: layers (project_id), deletes, no doubles
    gone_mems, inc_mems = _settle(store, "memories", data)
    if inc_mems:
        for r in store._rows("SELECT id, text, created FROM memories"):
            if _tkey_mem(r["created"], r["text"]) in inc_mems:
                store._write("DELETE FROM memories WHERE id = ?", (r["id"],))
                store._unindex("memory", r["id"])

    known_mems = {(r["text"], int(r["project_id"] or 0)) for r in store._rows("SELECT text, project_id FROM memories")}
    mem_by_sig = {_tkey_mem(r["created"], r["text"]): int(r["id"]) for r in store._rows("SELECT id, text, created FROM memories")}
    for m in data.get("memories", []):
        tkey = _tkey_mem(m.get("created", 0), m["text"])
        if tkey in gone_mems:
            continue
        pid = proj_id_by_uid.get(str(m.get("project_uid") or ""))
        if pid is None:
            continue                                  # a project this copy doesn't have: never into General
        if tkey in mem_by_sig:
            if prefer_incoming:
                store._write("UPDATE memories SET project_id = ? WHERE id = ? AND project_id != ?",
                             (pid, mem_by_sig[tkey], pid))
            continue
        if (m["text"], pid) not in known_mems:
            mid = store._write("INSERT INTO memories (text, created, source, project_id) VALUES (?, ?, ?, ?)",
                               (m["text"], m["created"], m.get("source", ""), pid))
            store._index("memory", mid, m["text"])
            known_mems.add((m["text"], pid))
            mem_by_sig[tkey] = mid
            n["memories"] += 1

    # facts: deletions + M8 kind/confidence + clashes (laptop wins, other value kept in history)
    gone_facts, inc_facts = _settle(store, "facts", data)
    if inc_facts:
        undo_rows = []
        for r in store._rows("SELECT * FROM facts"):
            if _tkey_fact(r["subject"], r["attribute"], r["value"], r["created"]) in inc_facts:
                undo_rows.append(dict(r))
                store._write("UPDATE facts SET until = NULL, replaced_by = NULL WHERE replaced_by = ?", (r["id"],))
                store._write("DELETE FROM facts WHERE id = ?", (r["id"],))
        if undo_rows:                                 # deleted on the other copy: one click on Undo brings them back
            from prometheus import undo

            undo.record(store, "fact_change", f"Forgot on your other copy: {len(undo_rows)} fact(s)",
                        {"restore": undo_rows, "delete": []})

    facts = {_tkey_fact(r["subject"], r["attribute"], r["value"], r["created"]): dict(r)
             for r in store._rows("SELECT * FROM facts")}
    for f in data.get("facts", []):
        fk = _tkey_fact(f["subject"], f["attribute"], f["value"], f["created"])
        if fk in gone_facts:
            continue
        inc_kind = "guessed" if f.get("kind") == "guessed" else "stated"
        if fk in facts:
            mine = facts[fk]
            if f.get("until") and not mine["until"]:
                if not (mine.get("kind") == "stated" and inc_kind == "guessed"):
                    store._write("UPDATE facts SET until = ? WHERE id = ?", (f["until"], mine["id"]))
            if inc_kind == "stated" and mine.get("kind") == "guessed":
                store._write("UPDATE facts SET kind = 'stated', confidence = NULL, last_confirmed = ? WHERE id = ?",
                             (f.get("last_confirmed") or f["created"], mine["id"]))
            continue

        inc_until = f.get("until")
        replaced_by = None
        incoming_wins = prefer_incoming
        if inc_until is None and f["attribute"] not in MANY:
            open_same = store._rows(
                "SELECT id, value, created, kind FROM facts WHERE until IS NULL AND lower(subject) = lower(?) AND attribute = ?",
                (f["subject"], f["attribute"]),
            )
            clashes = [r for r in open_same if r["value"].strip().lower() != str(f["value"]).strip().lower()]
            if clashes:
                local_stated = any((r["kind"] or "stated") != "guessed" for r in clashes)
                if local_stated and inc_kind == "guessed":
                    inc_until = max(float(f["created"]), max(float(r["created"]) for r in clashes))
                    replaced_by = int(clashes[-1]["id"])
                elif inc_kind == "stated" and not local_stated:
                    incoming_wins = True              # what the owner said beats a guess on either copy (audit 8.8)
                elif not prefer_incoming:
                    # laptop (local) wins; cloud's value goes into history pointing to local winner
                    inc_until = max(float(f["created"]), max(float(r["created"]) for r in clashes))
                    replaced_by = int(clashes[-1]["id"])
                else:
                    # incoming (laptop) wins on cloud; cloud's conflicting value moves to history
                    pass
        fid = store._write(
            "INSERT INTO facts (subject, attribute, value, created, until, source, replaced_by, kind, confidence, last_confirmed) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (f["subject"], f["attribute"], f["value"], f["created"], inc_until, f.get("source", ""), replaced_by,
             inc_kind, f.get("confidence"), f.get("last_confirmed")),
        )
        if incoming_wins and inc_until is None and f["attribute"] not in MANY:
            for r in store._rows(
                "SELECT id, created, value FROM facts WHERE until IS NULL AND id != ? AND lower(subject) = lower(?) AND attribute = ?",
                (fid, f["subject"], f["attribute"]),
            ):
                if r["value"].strip().lower() != str(f["value"]).strip().lower():
                    store._write("UPDATE facts SET until = ?, replaced_by = ? WHERE id = ?",
                                 (max(float(f["created"]), float(r["created"])), fid, r["id"]))
        facts[fk] = {"id": fid, "subject": f["subject"], "attribute": f["attribute"], "value": f["value"],
                     "created": f["created"], "until": inc_until, "kind": inc_kind}
        n["facts"] += 1

    # correction lessons: safeguards checked on sync too, plus deletions
    gone_lessons, inc_lessons = _settle(store, "lessons", data)
    if inc_lessons:
        for r in store._rows("SELECT id, norm, project_id FROM correction_lessons"):
            lk = f"{r['norm']}|{proj_uid_by_id.get(int(r['project_id'] or 0), '')}"
            if lk in inc_lessons:
                store._write("DELETE FROM correction_lessons WHERE id = ?", (r["id"],))
    have_lessons = {(r["norm"], int(r["project_id"] or 0))
                    for r in store._rows("SELECT norm, project_id FROM correction_lessons")}
    for l in data.get("correction_lessons", []):
        puid = str(l.get("project_uid") or "")
        if f"{l['norm']}|{puid}" in gone_lessons:
            continue
        if not corrections.safe(l.get("text", "")):
            continue
        pid = proj_id_by_uid.get(puid)
        if pid is None or (l["norm"], pid) in have_lessons:
            continue
        store._write("INSERT INTO correction_lessons (kind, text, norm, project_id, chat_id, message_id, source, created) "
                     "VALUES (?, ?, ?, ?, 0, 0, ?, ?)",
                     (l.get("kind", "task"), l["text"], l["norm"], pid, l.get("source", ""), l["created"]))
        have_lessons.add((l["norm"], pid))
        n["lessons"] += 1
    cards = {(r["deck"], r["question"].lower()): r for r in store._rows("SELECT * FROM cards")}
    for c in data.get("cards", []):
        key = (c["deck"], c["question"].lower())
        mine = cards.get(key)
        if mine is None:
            store._write("INSERT INTO cards (deck, question, answer, source, ease, interval, due, reps, lapses, "
                         "created) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         tuple(c[k] for k in ("deck", "question", "answer", "source", "ease", "interval", "due",
                                              "reps", "lapses", "created")))
            n["cards"] += 1
        elif (c["reps"] + c["lapses"], c["due"]) > (mine["reps"] + mine["lapses"], mine["due"]):
            store._write("UPDATE cards SET ease = ?, interval = ?, due = ?, reps = ?, lapses = ? WHERE id = ?",
                         (c["ease"], c["interval"], c["due"], c["reps"], c["lapses"], mine["id"]))
    for s in data.get("spending", []):
        try:
            store._write("INSERT INTO spending (created, amount, kind, merchant, category, source, ref) VALUES "
                         "(?, ?, ?, ?, ?, ?, ?)", tuple(s[k] for k in ("created", "amount", "kind", "merchant",
                                                                        "category", "source", "ref")))
            n["spending"] += 1
        except Exception:
            pass                      # the same ref is already here
    for a in data.get("assignments", []):
        rows = store._rows("SELECT id, done FROM assignments WHERE ref = ?", (a["ref"],))
        if not rows:
            store._write("INSERT INTO assignments (title, due, source, ref, done, created) VALUES (?, ?, ?, ?, ?, ?)",
                         tuple(a[k] for k in ("title", "due", "source", "ref", "done", "created")))
            n["assignments"] += 1
        elif a["done"] and not rows[0]["done"]:
            store._write("UPDATE assignments SET done = 1 WHERE id = ?", (rows[0]["id"],))
    mine = {(r["text"], round(r["created"], 3)): r for r in store._rows("SELECT * FROM reminders")}
    for r in data.get("reminders", []):
        key = (r["text"], round(r["created"], 3))
        if r["chat"] and r["chat"][0] and uid_of(r["chat"]) in gone:
            continue                          # it belonged to a deleted chat
        if key not in mine:
            cid = chat_id(r["chat"]) or 0
            state = r["state"]
            if r.get("kind") == "goal" and not trust_goals and state == "waiting":
                state = "needs_ok"
            store._write("INSERT INTO reminders (chat_id, text, due, repeat, state, created, kind) VALUES "
                         "(?, ?, ?, ?, ?, ?, ?)", (cid, r["text"], r["due"], r["repeat"], state, r["created"],
                                                   r.get("kind", "reminder")))
            n["reminders"] += 1
        else:
            m = mine[key]
            # it rang (or was cancelled) on the other side: the same here, so it doesn't ring twice
            if r["state"] != "waiting" and m["state"] in ("waiting", "needs_ok"):
                store._write("UPDATE reminders SET state = ? WHERE id = ?", (r["state"], m["id"]))
            elif r["state"] == "waiting" and m["state"] == "waiting" and r["due"] > m["due"]:
                store._write("UPDATE reminders SET due = ? WHERE id = ?", (r["due"], m["id"]))
    return n


def token(create: bool = True) -> str:
    from prometheus.config import get_secret, set_secret

    t = get_secret(TOKEN_KEY) or ""
    if not t and create:
        t = secrets.token_urlsafe(32)
        set_secret(TOKEN_KEY, t)
    return t


def laptop_away(store, clock=time.time) -> bool:
    """On the cloud copy: True when the laptop hasn't synced for 15 minutes (so the cloud should speak up)."""
    return clock() - float(store.kv_get("laptop_seen", 0) or 0) > AWAY


def quiet(services) -> bool:
    """True when this copy should keep its reminders, alerts and briefings to itself."""
    s = getattr(services, "settings", None)
    return getattr(s, "role", "laptop") == "cloud" and not laptop_away(services.store)


class SyncClock:
    """On the laptop: every 10 minutes, swap changes with the cloud copy."""

    def __init__(self, services, http=None, clock=time.time):
        self.services, self.clock = services, clock
        self.http = http
        self._stop = threading.Event()
        self.status = ""

    def once(self) -> str:
        import httpx

        s, store = self.services.settings, self.services.store
        url = (getattr(s, "cloud_url", "") or "").rstrip("/")
        if not url or not token(create=False):
            return ""
        since = float(store.kv_get("sync_since", 0) or 0)
        started = self.clock()
        if self.http is None:
            self.http = shared_client(timeout=60)     # kept: a new one each round reconnected every time
        http = self.http
        try:
            resp = http.post(f"{url}/api/sync", json={"since": since, "data": export(store, since)},
                             headers={"Authorization": f"Bearer {token(create=False)}"})
        except Exception as e:
            self.status = f"Couldn't reach the cloud copy ({type(e).__name__})."
            store.kv_set("sync_status", self.status)
            return self.status
        if resp.status_code != 200:
            self.status = f"The cloud copy refused the sync ({resp.status_code}): check the sync key."
            store.kv_set("sync_status", self.status)
            return self.status
        got = merge(store, resp.json().get("data", {}), trust_goals=False)
        self.ask_about_new_goals()
        store.kv_set("sync_since", started - 5)
        new = sum(got.values())
        self.status = time.strftime("Synced %H:%M", time.localtime(self.clock())) + (f" ({new} new here)" if new else "")
        store.kv_set("sync_status", self.status)
        return self.status

    def ask_about_new_goals(self) -> None:
        """Goals that came from the cloud copy: ask in their chat before the laptop runs them."""
        approvals = getattr(self.services, "approvals", None)
        if approvals is None:
            return
        for r in self.services.store._rows("SELECT * FROM reminders WHERE state = 'needs_ok' AND kind = 'goal'"):
            if self.services.store.kv_get(f"goal_asked:{r['id']}"):
                continue
            self.services.store.kv_set(f"goal_asked:{r['id']}", "1")
            approvals.ask("synced_goal", f"Let this laptop run the standing goal made on your cloud copy: "
                                         f"“{r['text'][:200]}”", {"id": r["id"]}, (f"synced_goal:{r['id']}", ""),
                          chat_id=r["chat_id"])

    def loop(self) -> None:
        from prometheus.features import running

        while not self._stop.wait(EVERY):
            if not running(self.services.settings, "sync"):
                continue
            try:
                self.once()
            except Exception:
                pass

    def start(self) -> None:
        from prometheus.runtime import start_job

        start_job("sync", "SyncEngine loop", self.loop, name="prometheus-sync", service=True)

    def stop(self) -> None:
        self._stop.set()
