"""M10 10.3: the proactive helper (4 notices a day, quiet hours, STOP ALL) and memory upkeep (link, never delete)."""
from __future__ import annotations

import time
from types import SimpleNamespace

import pytest

from prometheus import features, helper as H
from prometheus.config import Settings
from prometheus.memory import upkeep
from prometheus.memory.facts import Facts
from prometheus.safety.killswitch import KillSwitch


class Clock:
    def __init__(self, hour=12):
        t = time.localtime()
        self.t = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, hour, 0, 0, 0, 0, -1))

    def __call__(self):
        return self.t


@pytest.fixture
def w(tmp_home):
    from prometheus.memory.store import Store

    store = Store(tmp_home.data / "memory.db")
    s = Settings()
    features.set_on(s, "proactive_helper", True)
    svc = SimpleNamespace(store=store, settings=s, killswitch=KillSwitch(), voice=None, running={})
    clock = Clock()
    return SimpleNamespace(store=store, s=s, svc=svc, clock=clock, h=H.Helper(svc, clock=clock))


def test_both_new_switches_start_off(tmp_home):
    s = Settings()
    assert features.on(s, "proactive_helper") is False and features.on(s, "memory_upkeep") is False
    features.set_on(s, "proactive_helper", True)
    assert features.on(s, "proactive_helper") is True
    features.set_on(s, "proactive_helper", False)
    assert features.on(s, "proactive_helper") is False


def test_four_a_day_then_they_wait(w):
    out = [w.h.offer("battery", f"n{i}", importance=8) for i in range(6)]
    assert out == ["send"] * 4 + ["limit"] * 2
    assert [h["text"] for h in w.h.held()] == ["n4", "n5"]


def test_low_importance_cannot_use_the_last_slots(w):
    assert [w.h.offer("folder", f"f{i}", importance=2) for i in range(4)] == ["send", "send", "limit", "limit"]
    assert w.h.offer("battery", "important", importance=8) == "send"      # still room for what matters
    assert w.h.offer("battery", "important2", importance=8) == "send"
    assert w.h.offer("battery", "important3", importance=8) == "limit"


def test_the_day_rolls_over(w):
    for i in range(4):
        w.h.offer("battery", f"n{i}", 8)
    w.clock.t += 25 * 3600
    assert w.h.offer("battery", "new day", 8) == "send"


def test_quiet_hours_send_nothing_and_keep_it(w):
    quiet = H.Helper(w.svc, clock=Clock(hour=2))
    assert quiet.offer("battery", "3am", 10) == "quiet"
    assert quiet.sent_today() == [] and [h["text"] for h in quiet.held()] == ["3am"]


def test_held_notices_come_most_important_first_and_clear(w):
    q = H.Helper(w.svc, clock=Clock(hour=23))
    q.offer("folder", "low", 2)
    q.offer("battery", "high", 9)
    assert q.summary_lines() == ["high", "low"]
    assert [h["text"] for h in q.take_held()] == ["high", "low"] and q.held() == []


def test_stop_all_sends_nothing_and_drops_the_queue(w):
    q = H.Helper(w.svc, clock=Clock(hour=23))
    q.offer("battery", "waiting", 9)
    w.svc.killswitch.trigger("test")
    w.svc.killswitch.on_stop(q.on_stop)
    q.on_stop()
    assert q.held() == []
    assert q.offer("battery", "now", 10) == "stopped"
    assert q.sent_today() == [] and q.held() == []            # not even queued: it will never be sent later


def test_paused_setting_also_stops_it(w):
    w.s.paused = True
    assert w.h.offer("battery", "x", 10) == "stopped"


def test_two_at_the_same_moment_cannot_both_take_the_last_slot(w):
    import threading

    for i in range(3):
        w.h.offer("battery", f"n{i}", 8)
    got = []
    ts = [threading.Thread(target=lambda: got.append(w.h.offer("battery", "race", 8))) for _ in range(6)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert got.count("send") == 1 and len(w.h.sent_today()) == 4


def test_watcher_alert_goes_through_the_helper(w, tmp_home):
    from prometheus.watchers import Watchers

    w.svc.settings = w.s
    told = []
    wa = Watchers.__new__(Watchers)
    wa.services, wa.said, wa.notify, wa.fired = w.svc, set(), told.append, set()
    wa.alerts_chat = lambda: w.store.create_chat("Alerts")
    w.svc.helper = H.Helper(w.svc, clock=Clock(hour=2))      # night
    assert wa.alert("battery", "Battery is low.") is True
    assert told == []                                       # kept for the summary, no sound
    assert w.svc.helper.held()[0]["text"] == "Battery is low."
    features.set_on(w.s, "proactive_helper", False)          # helper off: exactly the old behaviour
    assert wa.alert("disk", "Disk is full.") is True
    assert told == ["Disk is full."]


# ---- memory upkeep -----------------------------------------------------------------------------------------
@pytest.fixture
def up(w):
    facts = Facts(w.store)
    features.set_on(w.s, "memory_upkeep", True)
    w.svc.orchestrator = SimpleNamespace(facts=facts)
    return SimpleNamespace(**vars(w), facts=facts)


def ok_battery(_s):
    return 80, False


def calm():
    return 5.0


def test_upkeep_off_by_default(w):
    assert upkeep.may_run(w.svc, ok_battery, calm) == (False, "switched off")


@pytest.mark.parametrize("why,kw", [
    ("stop all", dict(stop=True)), ("task running", dict(running={1: True})),
    ("low battery", dict(battery=lambda s: (20, False))), ("busy", dict(cpu=lambda: 95.0)),
    ("battery unreadable", dict(battery=lambda s: (_ for _ in ()).throw(RuntimeError("x")))),
    ("cpu unreadable", dict(cpu=lambda: None)),
])
def test_upkeep_waits_when_anything_is_wrong(up, why, kw):
    if kw.pop("stop", False):
        up.svc.killswitch.trigger("t")
    up.svc.running = kw.pop("running", {})
    ok, said = upkeep.may_run(up.svc, kw.get("battery", ok_battery), kw.get("cpu", calm))
    assert ok is False and said


def test_low_battery_is_fine_when_charging_and_desktop_has_none(up):
    assert upkeep.may_run(up.svc, lambda s: (20, True), calm)[0] is True
    assert upkeep.may_run(up.svc, lambda s: (None, True), calm)[0] is True


def test_duplicates_are_linked_not_deleted_and_stated_never_change(up):
    a, _ = up.facts.save("Ravi", "lives in", "Pune", source="owner")
    b, _ = up.store._write("INSERT INTO facts (subject, attribute, value, created, source, kind, confidence, last_confirmed) "
                           "VALUES ('ravi','lives in','pune ',?, 'guess','guessed',0.5,?)", (time.time(), time.time())), 0
    before = {r["id"]: dict(r) for r in up.store._rows("SELECT * FROM facts")}
    out = upkeep.run(up.svc, ok_battery, calm)
    assert out["ran"] and out["links"] == 1
    after = {r["id"]: dict(r) for r in up.store._rows("SELECT * FROM facts")}
    assert after == before                                   # nothing deleted, no text or kind changed
    link = up.store._rows("SELECT a, b FROM fact_links")
    assert len(link) == 1 and link[0]["a"] == a              # the stated one is the anchor
    assert upkeep.run(up.svc, ok_battery, calm)["links"] == 0     # the second pass adds nothing


def test_upkeep_stops_between_steps_when_stop_all_comes(up):
    up.facts.save("Ravi", "lives in", "Pune", source="owner")
    calls = {"n": 0}

    def cpu():
        calls["n"] += 1
        if calls["n"] >= 1:
            up.svc.killswitch.trigger("now")
        return 5.0
    out = upkeep.run(up.svc, ok_battery, cpu)
    assert out["ran"] and out["links"] == 0 and out["reindexed"] is None


def test_upkeep_is_audited_when_it_skips(up):
    features.set_on(up.s, "memory_upkeep", False)
    assert upkeep.run(up.svc, ok_battery, calm)["ran"] is False
    assert any(r["action"] == "upkeep_skipped" for r in up.store.audit_log(5))


def test_deadline_money_and_exam_notices_go_through_the_helper(w):
    from prometheus.briefing import BriefingClock

    told = []
    w.svc.helper = H.Helper(w.svc, clock=Clock(hour=2))             # night
    bc = BriefingClock(w.svc, notify=told.append)
    bc._tell("2 new deadline(s): essay", "deadline", 7)
    assert told == [] and w.svc.helper.held()[0]["text"].startswith("2 new deadline")
    w.svc.helper = H.Helper(w.svc, clock=Clock(hour=12))            # daytime: sent, and counted
    bc._tell("Budget warning", "money", 7)
    assert told == ["Budget warning"] and len(w.svc.helper.sent_today()) == 1
    features.set_on(w.s, "proactive_helper", False)                 # helper off: as before
    bc._tell("Today's revision: maths", "exam", 6)
    assert told[-1] == "Today's revision: maths"


def test_quiet_hours_box_saves_and_checks(app_client):
    from conftest import login

    client, services = app_client()
    h = {"X-CSRF-Token": login(client)}
    assert "Quiet hours for the proactive helper" in client.get("/settings").text
    client.post("/settings/quiet-hours", data={"start": "22", "end": "6"}, headers=h)
    assert (services.settings.helper_quiet_from, services.settings.helper_quiet_to) == (22, 6)
    client.post("/settings/quiet-hours", data={"start": "99", "end": "x"}, headers=h)
    assert (services.settings.helper_quiet_from, services.settings.helper_quiet_to) == (22, 6)
