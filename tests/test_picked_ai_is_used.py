"""The AI picked in the ask box is the one that is used, and when it can't answer the chat says so instead of
switching silently (bugs 334-337)."""
import json
import threading

import httpx
import pytest

from conftest import login
from prometheus.app import _apply_cards
from prometheus.config import Settings
from prometheus.memory.store import Store
from prometheus.models.router import build_router
from prometheus.safety.budget import Budget
from prometheus.safety.killswitch import KillSwitch

ASK = [{"role": "user", "content": "x"}]
PICK = "coarena:gemini-3-8-flash"


def ok(text="hi", **extra):
    return httpx.Response(200, json={"choices": [{"message": {"content": text}}], "usage": {}, **extra})


def refused(status, code):
    return httpx.Response(status, json={"error": {"code": code, "message": "no"}})


@pytest.fixture
def picked(tmp_home, monkeypatch):
    """A router with Coarena, OpenRouter and Gemini set up, Coarena picked; `coarena(model)` gives its answer."""
    for key in ("COARENA_API_KEY", "OPENROUTER_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.setenv(key, "test")

    def make(coarena=lambda model: ok(), **settings):
        s = Settings(**settings)
        r = build_router(s, Budget(Store(tmp_home.data / "m.db"), 5.0), KillSwitch())
        _apply_cards(r, s)
        r.paid_needs_yes, r.head, r.asked = True, PICK, []

        def handler(req):
            if req.url.host != "coarena.ai":
                return ok()
            model = json.loads(req.content)["model"]
            r.asked.append(model)
            return coarena(model)
        for p in r.providers.values():
            if hasattr(p, "http"):
                p.http = httpx.Client(transport=httpx.MockTransport(handler))
        return r
    return make


@pytest.mark.parametrize("purpose", ["plan", "combine", "research", "code"])
def test_every_cloud_job_uses_the_picked_ai(picked, purpose):
    assert picked().complete(purpose, ASK, "s").provider == "coarena"


def test_private_jobs_and_the_quick_check_never_use_the_pick(picked):
    r = picked()
    assert r.entries_for("private") == ["ollama"]
    with r.free_only():                       # the front door's classifier
        assert PICK not in r.entries_for("research")


def test_a_separate_research_brain_still_wins_for_research(picked):
    r = picked(openrouter_fast_model="my/model")
    assert r.entries_for("research")[0] == "openrouter:my/model"
    assert r.entries_for("code")[0] == PICK


def test_a_pick_over_the_price_line_does_not_take_over_research(picked):
    r = picked()
    r.head = "anthropic:claude-opus-5-5"
    assert r.head not in r.entries_for("research")[:1]


@pytest.mark.parametrize("status,code", [(402, "payment_required"), (404, "model_not_found"),
                                         (400, "model_region_restricted")])
def test_a_refused_coarena_model_tries_coarenas_free_ones_first(picked, status, code):
    r = picked(lambda model: ok() if model == "gpt-6-1-terra" else refused(status, code))
    with r.task_spending():
        reply = r.complete("combine", ASK, "s")
        assert (reply.provider, reply.model) == ("coarena", "gpt-6-1-terra")
        assert r.asked[0] == "gemini-3-8-flash" and "gpt-6-astra" not in r.asked      # never one that costs credit
        assert r.pick_note() == ""            # still Coarena; the answer's label names the model


def test_when_coarena_is_used_up_another_ai_answers_and_the_owner_is_told(picked):
    r = picked(lambda model: refused(429, "insufficient_quota"))
    with r.task_spending():
        assert r.complete("combine", ASK, "s").provider != "coarena"
        assert "Coarena" in r.pick_note() and "used up" in r.pick_note()
        r.complete("research", ASK, "s")      # resting now: the reason is still given
        assert "used up" in r.pick_note()
    assert r.pick_note() == ""                # one task's note never leaks into the next


def test_the_answer_names_the_model_that_really_wrote_it(picked):
    r = picked(lambda model: ok(model="gpt-6-luna"))       # Coarena may answer with a cheaper model
    assert r.complete("combine", ASK, "s").model == "gpt-6-luna"


def test_no_more_than_two_coarena_calls_at_once(picked):
    now, most, lock, gate = [0], [0], threading.Lock(), threading.Event()

    def answer(model):
        with lock:
            now[0] += 1
            most[0] = max(most[0], now[0])
        gate.wait(0.1)
        with lock:
            now[0] -= 1
        return ok()
    r = picked(answer)
    got = []
    threads = [threading.Thread(target=lambda: got.append(r.complete("research", ASK, "s").provider)) for _ in range(5)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert got == ["coarena"] * 5 and most[0] == 2


def test_the_chat_says_when_the_picked_ai_did_not_answer(app_client):
    client, services = app_client()
    o = services.orchestrator
    chat = services.store.create_chat("c")
    task = services.store.create_task(chat, "q")
    with o.router.task_spending():
        o.router.head = PICK
        o.router._missed_pick("it is out of credit", "Groq")
        out = o._finish(chat, task, "done", "The answer.", "groq · x")
    assert out.answer.startswith("The answer.") and "out of credit" in out.answer and "Groq" in out.answer


def test_picking_an_ai_wakes_it_and_a_stale_pick_is_shown(app_client):
    client, services = app_client()
    h = {"X-CSRF-Token": login(client)}
    services.router._resting["coarena"] = (services.router.clock() + 300, "rate limited")
    assert client.post("/settings/head", data={"head": ""}, headers=h).status_code == 204
    assert not services.router._resting
    services.settings.head_model = "coarena:gone-model"
    page = client.get(f"/c/{services.store.create_chat('c')}").text
    assert '<option value="coarena:gone-model" selected>' in page
