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
