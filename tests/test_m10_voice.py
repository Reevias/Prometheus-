"""M10 10.2: voice that acts. A spoken yes is narrow, STOP ALL always wins, nothing here makes an automation."""
from __future__ import annotations

import inspect
from types import SimpleNamespace

import pytest

from prometheus.safety.approvals import Approvals
from prometheus.safety.killswitch import KillSwitch
from prometheus.voice import act


class Clock:
    t = 100.0

    def __call__(self):
        return self.t


@pytest.fixture
def w(tmp_home):
    from prometheus.memory.store import Store

    store = Store(tmp_home.data / "memory.db")
    ks = KillSwitch()
    ap = Approvals(store, ks)
    ran = []
    for kind in ("open_link", "open_local", "code_run", "apply_patch"):
        ap.register(kind, lambda payload, k=kind: ran.append(k) or "opened")
    settings = SimpleNamespace(paused=False)
    svc = SimpleNamespace(store=store, killswitch=ks, approvals=ap, settings=settings, voice=None)
    clock = Clock()
    gate = act.SpokenGate(svc, clock=clock)
    chat = store.create_chat("Voice")
    return SimpleNamespace(store=store, ks=ks, ap=ap, svc=svc, gate=gate, clock=clock, chat=chat, ran=ran)


def ask(w, kind="open_link", chat=None):
    res = w.ap.ask(kind, f"Open {kind}", {"x": 1, "url": "https://www.youtube.com/watch?v=abc"}, keys=("a", "b"), chat_id=chat or w.chat)
    assert res[0] == "waiting"
    return res[1]


def say(w, text, **kw):
    return w.gate.handle(text, kw.pop("chat", w.chat), **kw)


def test_a_normal_line_goes_to_the_ai(w):
    assert say(w, "what's the weather") is None
    assert say(w, "yes") is None                       # a bare yes with nothing asked does nothing


def test_stop_everything_is_stop_all_and_audited(w, monkeypatch):
    monkeypatch.setattr("prometheus.config.save_settings", lambda s, path=None: None)
    assert "Stopped everything" in say(w, "Stop everything.")
    assert w.ks.is_set and w.svc.settings.paused is True
    assert any(r["action"] == "kill" for r in w.store.audit_log(5))


def test_stop_all_works_even_with_a_question_open(w, monkeypatch):
    monkeypatch.setattr("prometheus.config.save_settings", lambda s, path=None: None)
    aid = ask(w)
    assert w.gate.offer(aid, "open_link", w.chat, "Open it. Say yes or no.")
    say(w, "stop all")
    assert say(w, "yes") is None                       # the question was cleared; nothing runs
    assert w.ran == []


def test_mute_word_mutes_the_loop(w):
    loop = SimpleNamespace(muted=False, set_muted=lambda m: setattr(loop, "muted", m))
    w.svc.voice = SimpleNamespace(loop=loop)
    assert "Muted" in say(w, "mute")
    assert loop.muted is True


def test_a_spoken_yes_opens_a_link_once(w):
    aid = ask(w)
    assert w.gate.offer(aid, "open_link", w.chat, "q")
    assert say(w, "yes please") == "Done."
    assert w.ran == ["open_link"]
    assert say(w, "yes") is None                       # one question, one yes


def test_a_spoken_no_rejects(w):
    aid = ask(w)
    w.gate.offer(aid, "open_link", w.chat, "q")
    assert "won't" in say(w, "no")
    assert w.store.approval(aid).status == "rejected" and w.ran == []


@pytest.mark.parametrize("kind", ["code_run", "apply_patch", "open_other", "github_write", "laptop_action"])
def test_risky_kinds_can_never_be_offered_by_voice(w, kind):
    aid = ask(w, "code_run" if kind not in ("apply_patch",) else kind)
    assert w.gate.offer(aid, kind, w.chat, "q") is False
    assert say(w, "yes") is None and w.ran == []


def test_yes_too_late_is_ignored(w):
    aid = ask(w)
    w.gate.offer(aid, "open_link", w.chat, "q")
    w.clock.t += act.ANSWER_WINDOW + 1
    assert "timed out" in say(w, "yes")
    assert w.ran == [] and w.store.approval(aid).status == "pending"


def test_yes_while_stop_all_is_on_is_never_accepted(w):
    aid = ask(w)
    w.gate.offer(aid, "open_link", w.chat, "q")
    w.ks.trigger("test")
    assert "Stop all is on" in say(w, "yes")
    assert w.ran == []


def test_yes_from_another_chat_is_refused(w):
    aid = ask(w)
    w.gate.offer(aid, "open_link", w.chat, "q")
    other = w.store.create_chat("Other")
    assert "screen" in say(w, "yes", chat=other)
    assert w.ran == []


def test_audio_from_a_speaker_is_not_a_yes(w):
    """Prometheus's own question coming back through the speaker (or a video saying 'yes' as part of a sentence)
    does not approve anything."""
    aid = ask(w)
    w.gate.offer(aid, "open_link", w.chat, "Open this website. Say yes or no.")
    assert say(w, "Open this website. Say yes or no.") is None       # not a bare yes: stays a normal line
    assert say(w, "yes it is a great video, subscribe now") is None  # a sentence is not a yes
    assert w.ran == []
    echo = lambda t: True                                            # the loop says: that is our own voice
    assert say(w, "yes", own_echo=echo) == ""
    assert w.ran == [] and w.store.approval(aid).status == "pending" # still waiting for the screen


def test_no_voice_way_to_grants_or_automations():
    """Voice never touches the grant maker, and the task a voice line starts carries origin 'voice' (refused by
    grants.issue). The gate module must not even mention it."""
    src = inspect.getsource(act)
    assert "grants" not in src.replace("safety/grants.py", "").replace("grants.issue", "")
    from prometheus.voice import service

    assert 'origin="voice"' in inspect.getsource(service.VoiceService.command)


def test_voice_task_cannot_make_a_grant(tmp_home):
    from prometheus.memory.store import Store
    from prometheus.safety import grants as G

    store = Store(tmp_home.data / "memory.db")
    g = G.Grants(store, G.MemorySigner())
    tok = G.ORIGIN.set("voice")
    try:
        with pytest.raises(G.GrantError):
            g.issue({"id": 1, "event": "new_file", "folder": "", "action": "do", "text": "x"}, ["read_files"], [],
                    None, proof=G.screen_proof(True, True))
    finally:
        G.ORIGIN.reset(tok)
