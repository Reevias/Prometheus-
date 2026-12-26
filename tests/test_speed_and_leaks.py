"""Speed and leak fixes (26 Dec 2026). No timings here (computers differ): each test checks the cause is gone."""
import time

from prometheus import auth, projects
from prometheus.memory.store import Store
from prometheus.safety import web


def plan(store, sql, *args):
    return " ".join(r["detail"] for r in store._rows("EXPLAIN QUERY PLAN " + sql, args))


def test_the_hot_lookups_use_an_index(tmp_path):
    store = Store(tmp_path / "m.db")
    for sql in ("SELECT * FROM messages WHERE chat_id = ? ORDER BY id", "SELECT * FROM steps WHERE task_id = ? ORDER BY id",
                "SELECT * FROM tasks WHERE chat_id = ? ORDER BY id", "SELECT * FROM agent_notes WHERE task_id = ?",
                "SELECT * FROM chat_notes WHERE chat_id = ?", "SELECT SUM(usd) FROM costs WHERE created >= ?"):
        assert "USING" in plan(store, sql, 1), sql


def test_project_tables_are_made_once_per_database(tmp_path):
    store = Store(tmp_path / "m.db")
    projects.ready(store)
    seen = []
    store._db.set_trace_callback(seen.append)
    projects.all_projects(store)
    assert len(seen) == 1 and seen[0].startswith("SELECT")
    other = Store(tmp_path / "other.db")                # another database gets its own tables
    assert projects.all_projects(other) == []


def test_latest_activity_of_every_project_matches_one_at_a_time(tmp_path):
    store = Store(tmp_path / "m.db")
    projects.ready(store)
    for pid in (1, 2, 3):
        chat = store.create_chat(f"c{pid}")
        store._write("UPDATE chats SET project_id = ? WHERE id = ?", (pid, chat))
        if pid != 3:
            store.add_message(chat, "user", "hi")
    latest = projects.last_activities(store)
    for pid in (1, 2, 3):
        assert latest.get(pid, 0.0) == projects.last_activity(store, pid)


def test_web_clients_share_one_certificate_store():
    with web.shared_client() as a, web.shared_client() as b:
        assert a._transport._pool._ssl_context is b._transport._pool._ssl_context is web.ssl_context()
    import ssl

    assert web.ssl_context().verify_mode == ssl.CERT_REQUIRED and web.ssl_context().check_hostname


def test_logins_that_ran_out_are_dropped(monkeypatch):
    sessions = auth.Sessions()
    sessions.create()
    now = time.time()
    monkeypatch.setattr(auth.time, "time", lambda: now + auth.SESSION_SECONDS + 5)
    sid, _ = sessions.create()
    assert list(sessions._items) == [sid]


def test_old_failed_login_addresses_are_forgotten(monkeypatch):
    limiter = auth.LoginLimiter()
    for i in range(50):
        limiter.attempt(f"10.0.0.{i}")
    now = time.time()
    monkeypatch.setattr(auth.time, "time", lambda: now + auth.FAILURE_WINDOW + 5)
    limiter.attempt("10.0.1.1")
    assert list(limiter._failures) == ["10.0.1.1"]
