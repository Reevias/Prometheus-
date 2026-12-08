"""'Undo that': reverses the last thing Prometheus did, within an hour, after a yes.

File changes (moves, renames, new files and notes, photo sorting) come from the History journal; everything else
is written here when it happens: reminders and goals, calendar events, saved facts, model changes. Sent email
can't be unsent, so that is said plainly.
"""
from __future__ import annotations

import json
import time

WINDOW = 3600            # "undo that" in the chat: the last thing, within an hour
KEEP_DAYS = 90           # the Activity page's undo list: everything undoable, kept 90 days (M7 7.3, F19)
# what can't be undone, said plainly on the Activity page
CANT = {"email": "Sent email can't be unsent.",
        "recycle": "In the Recycle Bin: restore it from there."}
SCHEMA = ("CREATE TABLE IF NOT EXISTS undo_log (id INTEGER PRIMARY KEY, created REAL NOT NULL, kind TEXT NOT NULL, "
          "summary TEXT NOT NULL, data TEXT NOT NULL, undone INTEGER NOT NULL DEFAULT 0)")
SERVICES = None          # set by the app


def _ready(store) -> None:
    with store._lock:
        store._db.execute(SCHEMA)
        store._db.commit()


def record(store, kind: str, summary: str, data: dict, now: float | None = None) -> None:
    try:
        _ready(store)
        now = time.time() if now is None else now
        store._write("INSERT INTO undo_log (created, kind, summary, data) VALUES (?, ?, ?, ?)",
                     (now, kind, summary[:300], json.dumps(data)))
        store._write("DELETE FROM undo_log WHERE created < ?", (now - KEEP_DAYS * 86400,))
    except Exception:
        pass            # never let the undo record stop the real action


# rows a deleted chat or task is put back from (M7 review Q19). The chat's saved topic summaries (documents and
# chat_segments) are not kept: they are made again from the messages as the chat goes on.
_SEARCHED = {"messages": "message", "chat_notes": "chat_note", "agent_notes": "agent_note"}


def _rows(store, sql: str, params: tuple) -> list[dict]:
    return [dict(r) for r in store._rows(sql, params)]


def snapshot_task(store, task_id: int) -> dict:
    return {"tasks": _rows(store, "SELECT * FROM tasks WHERE id = ?", (task_id,)),
            "steps": _rows(store, "SELECT * FROM steps WHERE task_id = ?", (task_id,)),
            "agent_notes": _rows(store, "SELECT * FROM agent_notes WHERE task_id = ?", (task_id,))}


def snapshot_chat(store, chat_id: int) -> dict:
    """What "undo" needs to bring a deleted chat back. Messages marked private are never kept (review Q56)."""
    rows = {"chats": _rows(store, "SELECT * FROM chats WHERE id = ?", (chat_id,)),
            "messages": _rows(store, "SELECT * FROM messages WHERE chat_id = ? AND NOT private", (chat_id,)),
            "chat_notes": _rows(store, "SELECT * FROM chat_notes WHERE chat_id = ?", (chat_id,)),
            "outputs": _rows(store, "SELECT * FROM outputs WHERE chat_id = ?", (chat_id,)),
            "tasks": [], "steps": [], "agent_notes": []}
    for t in _rows(store, "SELECT id FROM tasks WHERE chat_id = ?", (chat_id,)):
        for table, found in snapshot_task(store, t["id"]).items():
            rows[table] += found
    rows["private_left_out"] = int(store._rows("SELECT COUNT(*) AS n FROM messages WHERE chat_id = ? AND private",
                                               (chat_id,))[0]["n"])
    rows["waiting_reminders"] = [r["id"] for r in store._rows(
        "SELECT id FROM reminders WHERE chat_id = ? AND state = 'waiting'", (chat_id,))]
    return rows


def _put_back(store, rows: dict) -> None:
    """The same rows with the same ids, in one go; a row whose id was taken since is left out."""
    with store._lock:
        db = store._db
        for table in ("chats", "messages", "chat_notes", "outputs", "tasks", "steps", "agent_notes"):
            for row in rows.get(table, []):
                cols = list(row)
                cur = db.execute(f"INSERT OR IGNORE INTO {table} ({', '.join(cols)}) "
                                 f"VALUES ({', '.join('?' * len(cols))})", [row[c] for c in cols])
                if cur.rowcount and table in _SEARCHED:
                    db.execute("INSERT INTO search_index (kind, ref_id, body) VALUES (?, ?, ?)",
                               (_SEARCHED[table], row["id"], row["text"]))
        db.executemany("UPDATE reminders SET state = 'waiting' WHERE id = ? AND state = 'cancelled'",
                       [(int(i),) for i in rows.get("waiting_reminders", [])])
        db.commit()


# kinds whose undo copy holds the owner's words (a deleted chat or task, a forgotten memory or fact): "Forget
# everything" clears them too, and each can be forgotten for good on the Activity page (review Q56)
HOLDS_TEXT = ("chat", "task", "memory", "fact_change", "correction_lesson", "file_content")


def forget(store, item_id: int) -> bool:
    """Take one entry off the undo list for good (a removed skill's kept folder goes with it)."""
    _ready(store)
    rows = store._rows("SELECT kind, data FROM undo_log WHERE id = ?", (int(item_id),))
    if not rows:
        return False
    if rows[0]["kind"] == "skill":
        import shutil
        from pathlib import Path

        try:
            kept = Path(json.loads(rows[0]["data"]).get("kept", ""))
            if kept.name and kept.parent.name == "removed-skills" and kept.is_dir() and not kept.is_symlink():
                shutil.rmtree(kept, ignore_errors=True)
        except (ValueError, OSError):
            pass
    store._write("DELETE FROM undo_log WHERE id = ?", (int(item_id),))
    return True


def forget_text(store) -> int:
    """"Forget everything": the undo list's copies of the owner's words go too."""
    _ready(store)
    n = len(store._rows(f"SELECT id FROM undo_log WHERE kind IN ({', '.join('?' * len(HOLDS_TEXT))})", HOLDS_TEXT))
    store._write(f"DELETE FROM undo_log WHERE kind IN ({', '.join('?' * len(HOLDS_TEXT))})", HOLDS_TEXT)
    return n


def prune_removed_skills(aside, now: float | None = None) -> None:
    """Removed skills are kept as long as the undo list keeps them (90 days), then deleted for good."""
    import shutil

    now = time.time() if now is None else now
    try:
        for kept in aside.iterdir():
            stamp = kept.name.split("-", 1)[0]
            if kept.is_dir() and not kept.is_symlink() and stamp.isdigit() and int(stamp) < now - KEEP_DAYS * 86400:
                shutil.rmtree(kept, ignore_errors=True)
    except OSError:
        pass


def _describe_run(run: dict, journal) -> str:
    try:
        entries = journal.load(run["id"])["entries"]
    except Exception:
        entries = []
    if not entries:
        return f"{run['count']} file change(s)"
    first = entries[0]
    verb = {"move": "moved", "rename": "renamed", "copy": "copied", "create": "made", "mkdir": "made the folder",
            "recycle": "sent to the Recycle Bin"}.get(first.get("op", ""), first.get("op", "changed"))
    name = (first.get("to") or first.get("from") or first.get("path") or "").split("/")[-1].split("\\")[-1]
    more = f" and {len(entries) - 1} more" if len(entries) > 1 else ""
    return f"{verb} {name}{more}"


def last(services, now: float | None = None) -> dict | None:
    """The newest thing that can be undone (made in the last hour and not undone yet)."""
    now = time.time() if now is None else now
    store = services.store
    _ready(store)
    found = []
    rows = store._rows("SELECT * FROM undo_log WHERE undone = 0 AND created > ? ORDER BY id DESC LIMIT 1",
                       (now - WINDOW,))
    if rows:
        r = rows[0]
        found.append({"source": "log", "id": r["id"], "kind": r["kind"], "summary": r["summary"],
                      "created": r["created"]})
    journal = getattr(services, "journal", None)
    if journal is not None:
        runs = [r for r in journal.runs() if r.get("finished") and not r.get("undone") and r["count"]
                and r["created"] > now - WINDOW and not r.get("active")]
        if runs:
            run = max(runs, key=lambda r: r["created"])
            found.append({"source": "files", "id": run["id"], "kind": "files",
                          "summary": _describe_run(run, journal), "created": run["created"]})
    return max(found, key=lambda f: f["created"]) if found else None


def perform(services, item: dict) -> str:
    store = services.store
    if item["source"] == "files":
        report = services.files.undo_run(item["id"])
        return f"Undone: {item['summary']} ({report.restored} restored)." + (
            f" {len(report.problems)} couldn't be put back." if getattr(report, "problems", None) else "")
    rows = store._rows("SELECT * FROM undo_log WHERE id = ? AND undone = 0", (item["id"],))
    if not rows:
        return "That was already undone."
    kind, data = rows[0]["kind"], json.loads(rows[0]["data"])
    if kind == "email":
        return "Sent email can't be unsent. You could send a follow-up email instead."
    if kind == "reminder":
        store.cancel_reminder(int(data["id"]))
    elif kind == "fact":
        for fid in data.get("ids", []):
            services.orchestrator.facts.forget(int(fid))
    elif kind == "fact_change":                  # M8 8.2: change, forget, confirm or promote a fact
        services.orchestrator.facts.apply_undo(data)
    elif kind == "correction_lesson":            # M8 8.3: a removed lesson comes back (safeguards checked again)
        from prometheus.memory import corrections

        corrections.restore(store, data)
    elif kind == "google_event":
        from prometheus.agents.google_agent import google

        google().delete_event(str(data["id"]))
    elif kind == "setting":
        from prometheus.config import save_settings

        setattr(services.settings, data["field"], data["old"])
        save_settings(services.settings)
        live = services.router.providers.get(data.get("provider", ""))
        if live is not None and data.get("provider"):
            live.model = data["old"]
    elif kind == "memory":                       # forget / change / remember by command (M7 F19)
        for mid in data.get("added", []):
            store.delete_memory(int(mid))
        for m in data.get("removed", []):
            store.add_memory(str(m["text"]), source=str(m.get("source") or ""), project_id=int(m.get("project_id") or 0))
    elif kind == "reminder_cancel":
        store._write("UPDATE reminders SET state = 'waiting' WHERE id = ? AND state = 'cancelled'", (int(data["id"]),))
    elif kind == "feature":
        from prometheus.config import save_settings
        from prometheus.features import BY_KEY, set_on

        if data["key"] not in BY_KEY:
            return "That switch doesn't exist any more."
        set_on(services.settings, data["key"], bool(data["old"]))
        save_settings(services.settings)
    elif kind == "allow_rule":
        store.add_allow_rule(str(data["kind"]), str(data["key"]), str(data.get("label") or ""))
    elif kind == "chat":                         # a deleted chat with its messages, tasks and notes (Q19)
        if store._rows("SELECT 1 FROM chats WHERE id = ?", (int(data["chat_id"]),)):
            return "That chat is there already, so nothing was changed."
        _put_back(store, data["rows"])
        uid = (data["rows"].get("chats") or [{}])[0].get("uid")
        if uid:                                  # so syncing with the cloud copy doesn't delete it again
            store.kv_set("deleted_chats", [g for g in store.kv_get("deleted_chats", []) or [] if g != uid])
        if getattr(services, "archive", None):
            services.archive.sync(int(data["chat_id"]))
        if data["rows"].get("private_left_out"):
            store._write("UPDATE undo_log SET undone = 1 WHERE id = ?", (item["id"],))
            store.audit("user", "undo", {"kind": kind, "what": rows[0]["summary"][:120]})
            return (f"Undone: {rows[0]['summary']}. Its {data['rows']['private_left_out']} private message(s) "
                    "were not kept, so they didn't come back.")
    elif kind == "task":
        if store.task(int(data["task_id"])):
            return "That task is there already, so nothing was changed."
        if not store._rows("SELECT 1 FROM chats WHERE id = ?", (int(data["chat_id"]),)):
            return "Its chat was deleted, so the task can't come back on its own. Undo the chat first."
        _put_back(store, data["rows"])
    elif kind == "skill":                        # a removed skill's folder was kept aside, not deleted
        from pathlib import Path

        from prometheus.config import save_settings
        from prometheus.features import set_skill_on

        kept, folder = Path(data["kept"]), Path(data["folder"])
        if folder.exists():
            return "A skill with that name is there again, so nothing was changed."
        if not kept.is_dir():
            return "The removed skill's copy is gone (it is kept 90 days)."
        kept.replace(folder)
        set_skill_on(services.settings, data["name"], bool(data["on"]))
        save_settings(services.settings)
    elif kind == "google_event_move":
        from prometheus.agents.google_agent import google

        google().move_event(str(data["id"]), float(data["start"]), int(data["minutes"]))
    elif kind == "file_content":                 # a file Prometheus wrote over (an export): the old text comes back
        from pathlib import Path

        home = Path(services.home).resolve()
        path = Path(data["path"]).resolve()
        if home not in path.parents:
            return "That file isn't in your home folder, so it was left alone."
        path.write_text(data["old"], encoding="utf-8")
    elif kind == "own_agent":
        from prometheus import own_agents
        from prometheus.config import save_settings

        if any(s.get("name") == data["spec"].get("name") for s in own_agents.specs(services.settings)):
            return "An own agent with that name exists again, so nothing was changed."
        services.settings.own_agent_specs = own_agents.specs(services.settings) + [data["spec"]]
        save_settings(services.settings)
        own_agents.unmark_removed(data["spec"].get("name"))
    else:
        return "I don't know how to undo that."
    store._write("UPDATE undo_log SET undone = 1 WHERE id = ?", (item["id"],))
    store.audit("user", "undo", {"kind": kind, "what": rows[0]["summary"][:120]})
    return f"Undone: {rows[0]['summary']}."


def handler(payload: dict) -> str:
    return perform(SERVICES, payload)
