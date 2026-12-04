"""M7 7.3: the record of actions is linked entry to entry, kept 90 days, and says which browser/device did it."""
from __future__ import annotations

import time

from tests.conftest import login


def test_each_entry_is_linked_and_a_changed_or_missing_one_shows(tmp_path):
    from prometheus.memory.store import Store

    store = Store(tmp_path / "m.db")
    for i in range(5):
        store.audit("user", "thing", {"n": i})
    assert store.verify_audit() == {"ok": True, "checked": 5, "broken_at": 0, "why": ""}
    store._write("UPDATE audit_log SET detail = ? WHERE id = 3", ('{"n": 99}',))
    bad = store.verify_audit()
    assert not bad["ok"] and bad["broken_at"] == 3 and "changed" in bad["why"]
    store._write("UPDATE audit_log SET detail = ? WHERE id = 3", ('{"n": 2}',))
    assert store.verify_audit()["ok"]
    store._write("DELETE FROM audit_log WHERE id = 2")
    bad = store.verify_audit()
    assert not bad["ok"] and bad["broken_at"] == 3 and "missing" in bad["why"]


def test_entries_older_than_90_days_are_cleaned_and_the_clean_up_is_recorded(tmp_path):
    from prometheus.memory.store import Store

    store = Store(tmp_path / "m.db")
    store.audit("user", "old", {})
    store._write("UPDATE audit_log SET created = ?", (time.time() - 91 * 86400,))
    store.audit("user", "new", {})
    assert store.prune_audit() == 1
    actions = [e["action"] for e in store.audit_log()]
    assert "old" not in actions and actions[0] == "audit_cleaned" and "new" in actions
    assert store.verify_audit()["ok"]                      # the oldest kept entry may point at a removed one


def test_old_databases_get_the_new_columns(tmp_path):
    import sqlite3

    db = tmp_path / "old.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE audit_log (id INTEGER PRIMARY KEY, actor TEXT NOT NULL, action TEXT NOT NULL, "
                "detail TEXT NOT NULL, created REAL NOT NULL)")
    con.execute("INSERT INTO audit_log (actor, action, detail, created) VALUES ('user', 'before', '{}', 1)")
    con.commit()
    con.close()
    from prometheus.memory.store import Store

    store = Store(db)
    store.audit("user", "after", {})
    assert store.verify_audit()["ok"] and store.verify_audit()["checked"] == 1


def test_an_entry_made_from_the_browser_says_which_session_and_device(app_client):
    client, services = app_client()
    h = {"X-CSRF-Token": login(client)}
    client.post("/kill", headers={**h, "User-Agent": "Mozilla/5.0 (Windows NT 10.0) Chrome/130"})
    row = services.store._rows("SELECT who FROM audit_log WHERE action = 'kill' ORDER BY id DESC LIMIT 1")[0]
    assert row["who"].startswith("browser ") and "Windows" in row["who"]


def test_stop_all_records_what_each_part_did_and_more_actions_are_recorded(app_client):
    client, services = app_client()
    h = {"X-CSRF-Token": login(client)}
    client.post("/kill", headers=h)
    kill = next(e for e in services.store.audit_log() if e["action"] == "kill")
    assert kill["detail"]["stopped"] and all(": " in x for x in kill["detail"]["stopped"])
    chat = services.store.create_chat("t")
    rid = services.store.add_reminder(chat, "check the oven", time.time() + 60)
    services.store.cancel_reminder(rid)
    client.post(f"/api/v3/chats/{chat}/stop", headers=h)
    actions = {e["action"] for e in services.store.audit_log()}
    assert {"reminder_set", "reminder_cancelled", "chat_stop"} <= actions


def test_the_activity_page_shows_the_record_check(app_client):
    client, services = app_client()
    login(client)
    services.store.audit("user", "thing", {})
    assert "Record check: all" in client.get("/v3/system?tab=activity").text
    services.store._write("UPDATE audit_log SET detail = '{\"x\": 1}' WHERE id = (SELECT MAX(id) FROM audit_log)")
    assert "doesn&#39;t match" in client.get("/v3/system?tab=activity").text or \
        "doesn't match" in client.get("/v3/system?tab=activity").text
