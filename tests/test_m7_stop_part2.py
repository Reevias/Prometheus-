"""M7 7.3 part 2: the leftovers of STOP ALL (R-15, R-16, F20) and the undo list (F19)."""
from __future__ import annotations

import gc
import json
from types import SimpleNamespace


def test_the_focus_clock_does_nothing_while_stopped(tmp_path):
    from prometheus.focus import Focus
    from prometheus.memory.store import Store
    from prometheus.safety.killswitch import KillSwitch

    ks = KillSwitch()
    said = []
    services = SimpleNamespace(store=Store(tmp_path / "m.db"), killswitch=ks, voice=None, watchers=None,
                               settings=SimpleNamespace(paused=False, focus_apps=["Spotify"], focus_dnd=True))
    now = [1000.0]
    focus = Focus(services, laptop=None, clock=lambda: now[0], say=said.append)
    focus.start(600)
    ks.trigger("test")
    now[0] += 26 * 60                                    # a break is due, and later the time is up
    assert focus.tick() == "" and said == []
    now[0] += 20 * 60
    assert focus.tick() == "" and focus.state() is not None
    ks.reset()
    assert focus.tick() == "ended"


def test_focus_closes_no_apps_while_stopped(tmp_path):
    from prometheus.focus import Focus
    from prometheus.memory.store import Store
    from prometheus.safety.killswitch import KillSwitch

    ks = KillSwitch()
    ks.trigger("test")
    closed = []
    laptop = SimpleNamespace(app_close=lambda a: closed.append(a) or "Closed", do_not_disturb=lambda on: closed.append("dnd"))
    services = SimpleNamespace(store=Store(tmp_path / "m.db"), killswitch=ks, voice=None, watchers=None,
                               settings=SimpleNamespace(paused=False, focus_apps=["Spotify"], focus_dnd=True))
    said = Focus(services, laptop=laptop).start(600)
    assert "Press Resume" in said and closed == []


def test_an_ended_pc_control_session_leaves_no_stop_hook_behind(tmp_path):
    from prometheus.pc_control.controller import PCController
    from prometheus.safety.killswitch import KillSwitch

    ks = KillSwitch()
    before = len(ks._on_stop)
    for _ in range(5):
        PCController(data_dir=tmp_path, killswitch=ks, backend=SimpleNamespace())
    gc.collect()
    assert len(ks._on_stop) == before
    keep = PCController(data_dir=tmp_path, killswitch=ks, backend=SimpleNamespace())
    assert len(ks._on_stop) == before + 1 and keep


def test_memory_changes_are_on_the_undo_list_and_undo_puts_them_back(app_client):
    from prometheus import remember, undo

    client, services = app_client()
    store = services.store
    chat = store.create_chat("t")
    remember.handle(store, chat, "remember that my bike is blue")
    remember.handle(store, chat, "forget my bike")
    assert not [m for m in store.memories() if "bike" in m.text]
    row = store._rows("SELECT id FROM undo_log WHERE kind = 'memory' ORDER BY id DESC LIMIT 1")[0]
    said = undo.perform(services, {"source": "log", "id": row["id"]})
    assert said.startswith("Undone") and [m for m in store.memories() if "bike is blue" in m.text]


def test_a_feature_switch_an_allow_rule_and_a_cancelled_reminder_can_be_undone(app_client):
    import time

    from prometheus import features, undo
    from tests.conftest import login

    client, services = app_client()
    store = services.store
    h = {"X-CSRF-Token": login(client)}
    key = next(iter(features.BY_KEY))
    old = features.on(services.settings, key)
    client.post("/settings/feature", headers=h, data={"key": key, "on": "" if old else "1"})
    store.add_allow_rule("open_link", "example.com", "Opening example.com")
    rule = store.allow_rules()[0]
    client.post(f"/settings/allowed/{rule['id']}/remove", headers=h)
    chat = store.create_chat("t")
    rid = store.add_reminder(chat, "water the plants", time.time() + 3600)
    client.post(f"/api/v3/automations/{rid}/delete", headers=h)
    for kind in ("feature", "allow_rule", "reminder_cancel"):
        row = store._rows("SELECT id FROM undo_log WHERE kind = ? ORDER BY id DESC LIMIT 1", (kind,))[0]
        assert undo.perform(services, {"source": "log", "id": row["id"]}).startswith("Undone"), kind
    assert features.on(services.settings, key) == old
    assert store.allow_rules() and any(r["id"] == rid for r in store.reminders())


def test_undo_list_is_kept_90_days(tmp_path):
    import time as _t

    from prometheus import undo
    from prometheus.memory.store import Store

    store = Store(tmp_path / "m.db")
    undo.record(store, "fact", "old", {})
    store._write("UPDATE undo_log SET created = ?", (_t.time() - 91 * 86400,))
    undo.record(store, "fact", "new", {})
    assert [r["summary"] for r in store._rows("SELECT summary FROM undo_log")] == ["new"]
