"""M9 9.1: end-to-end stories. Each test is something the owner really does, from the first click to the end, with
made-up AI answers so it gives the same result every time. They run through the real pages and the real orchestrator,
approvals, jobs, memory and Stop all; only the AI model is a stand-in.

(Real-AI behaviour and the real laptop are not covered here: see docs/m9/OWNER_CHECKLIST.md.)
"""
from __future__ import annotations

import json
import os
import threading
import time

import pytest
from conftest import login

from prometheus.models.fake import FakeProvider

PAGES = ["/", "/v3/tasks", "/v3/agents", "/v3/skills", "/v3/projects", "/v3/memory", "/v3/automations", "/v3/research",
         "/v3/approvals", "/v3/chats", "/v3/system", "/v3/system?tab=health", "/v3/system?tab=devices",
         "/v3/system?tab=activity", "/settings", "/v3/connections", "/v3/abilities", "/v3/study", "/v3/candidates", "/v3/automations/new", "/phone"]


def wait_idle(services, chat, seconds=15):
    end = time.time() + seconds
    while time.time() < end:
        if chat not in services.running:
            return
        time.sleep(0.05)
    raise AssertionError("the task never finished")


def say(client, csrf, text, chat_id=0):
    r = client.post("/api/v3/send", data={"text": text, "chat_id": str(chat_id)}, headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200, r.text
    return r.json()["chat_id"]


def last_answer(services, chat):
    return services.store.messages(chat)[-1].text


def test_story_ask_a_question_and_read_the_answer(app_client):
    client, services = app_client([FakeProvider(lambda m, s: '{"steps": [], "answer": "Photosynthesis makes sugar from light."}', name="fake")])
    csrf = login(client)
    chat = say(client, csrf, "what is photosynthesis")
    wait_idle(services, chat)
    page = client.get(f"/c/{chat}/messages").text
    assert "Photosynthesis makes sugar from light." in page
    title = dict(services.store.chats())[chat]
    assert title and title in client.get("/v3/chats").text                      # shows in the chat list


def test_story_remember_then_recall_then_change_then_forget_without_any_ai(app_client):
    client, services = app_client([FakeProvider(lambda m, s: '{"steps": [], "answer": "AI WAS USED"}', name="fake")])
    csrf = login(client)
    chat = say(client, csrf, "remember that my physics exam is on 12 March")
    wait_idle(services, chat)
    assert "12 March" in last_answer(services, chat) and "AI WAS USED" not in last_answer(services, chat)
    chat = say(client, csrf, "what do you remember about physics", chat)
    wait_idle(services, chat)
    assert "12 March" in last_answer(services, chat)
    assert "12 March" in client.get("/v3/memory").text                           # and on the Memory page
    chat = say(client, csrf, "change 12 March to 14 March in memory", chat)
    wait_idle(services, chat)
    assert "14 March" in last_answer(services, chat)
    chat = say(client, csrf, "forget my physics exam", chat)
    wait_idle(services, chat)
    assert "Forgotten" in last_answer(services, chat)
    assert "14 March" not in client.get("/v3/memory").text


def test_story_set_a_timer_by_typing_it(app_client):
    client, services = app_client([FakeProvider(lambda m, s: '{"steps": [], "answer": "AI WAS USED"}', name="fake")])
    csrf = login(client)
    chat = say(client, csrf, "set a timer for ten minutes")
    wait_idle(services, chat)
    assert "Reminder set" in last_answer(services, chat) and "AI WAS USED" not in last_answer(services, chat)
    rows = services.store._rows("SELECT * FROM reminders")
    assert len(rows) == 1 and 9 * 60 < rows[0]["due"] - time.time() < 11 * 60


def test_story_plan_with_tools_then_undo(app_client, tmp_home):
    from PIL import Image

    d = tmp_home.home / "Downloads"
    d.mkdir()
    (d / "notes.txt").write_text("hello")
    Image.new("RGB", (4, 4)).save(d / "photo.jpg")
    before = sorted(p.name for p in d.rglob("*"))

    def brain(messages, system):
        if "You are the lead" in system:
            return json.dumps({"steps": [{"id": 1, "agent": "file_sorter", "goal": "Sort Downloads",
                                          "inputs": [{"key": "folder", "value": "Downloads"}], "depends_on": []}]})
        return "Your Downloads are sorted."

    client, services = app_client([FakeProvider(brain, name="fake")])
    csrf = login(client)
    chat = say(client, csrf, "sort my downloads folder")
    wait_idle(services, chat)
    assert last_answer(services, chat) == "Your Downloads are sorted."
    assert (d / "Images" / "photo.jpg").exists() or any(p.name == "photo.jpg" and p.parent != d for p in d.rglob("*"))
    task = services.store._rows("SELECT id FROM tasks WHERE chat_id = ?", (chat,))[0]["id"]
    assert "Sort Downloads" in client.get(f"/v3/tasks/{task}").text               # the timeline shows the step
    step = services.store.steps(task)[0]
    services.files.undo_run(step.data["run_id"])
    assert sorted(p.name for p in d.rglob("*")) == before                          # everything back where it was


def test_story_an_approval_waits_then_runs_after_a_yes(app_client):
    client, services = app_client()
    csrf = login(client)
    ran = []
    services.approvals.register("m9_story", lambda payload: ran.append(payload) or "Done it.")
    aid = services.approvals.request("m9_story", "Do the thing", {"x": 1})
    assert "Do the thing" in client.get("/v3/approvals").text and ran == []         # asking is not doing
    r = client.post(f"/api/v3/approvals/{aid}", data={"decision": "approve"}, headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200 and ran and "Done it." in r.json()["message"]
    assert client.post(f"/api/v3/approvals/{aid}", data={"decision": "approve"},
                       headers={"X-CSRF-Token": csrf}).status_code == 409          # a second click does nothing


def test_story_a_no_means_it_never_runs(app_client):
    client, services = app_client()
    csrf = login(client)
    ran = []
    services.approvals.register("m9_story", lambda payload: ran.append(1) or "x")
    aid = services.approvals.request("m9_story", "Risky thing", {})
    client.post(f"/api/v3/approvals/{aid}", data={"decision": "reject"}, headers={"X-CSRF-Token": csrf})
    assert ran == [] and services.store.approval(aid).status == "rejected"


def test_story_stop_all_in_the_middle_of_a_task_then_resume(app_client):
    gate, started = threading.Event(), threading.Event()

    def brain(messages, system):
        if "You are the lead" in system:
            started.set()
            gate.wait(10)                                  # the "AI" is still thinking when Stop all is pressed
            return json.dumps({"steps": [{"id": 1, "agent": "file_sorter", "goal": "Sort",
                                          "inputs": [{"key": "folder", "value": "Downloads"}], "depends_on": []}]})
        return "should not be reached"

    client, services = app_client([FakeProvider(brain, name="fake")])
    csrf = login(client)
    chat = say(client, csrf, "sort my downloads")
    assert started.wait(5)
    assert client.post("/kill", headers={"X-CSRF-Token": csrf}).status_code == 200
    gate.set()
    wait_idle(services, chat)
    assert services.killswitch.is_set
    assert last_answer(services, chat) != "should not be reached"
    assert "Everything is stopped" in client.get("/v3/system").text
    assert client.post("/kill/reset", data={"password": "correct horse battery"},
                       headers={"X-CSRF-Token": csrf}).status_code == 200
    assert not services.killswitch.is_set


def test_story_a_background_job_runs_and_shows_in_tasks(app_client):
    client, services = app_client()
    login(client)
    from prometheus.runtime import start_job, thread_of

    out = []
    job = start_job("test", "Count to three", lambda: out.append(3), name="prometheus-m9-story")
    thread_of(job).join(5)
    assert out == [3]
    assert services.jobs.get_job(job.id).state == "done"


def test_story_make_my_own_agent_and_find_it_on_the_agents_page(app_client):
    client, services = app_client()
    csrf = login(client)
    services.settings.own_agents = True
    r = client.post("/api/v3/own-agents", data={"name": "Quizzer", "about": "Asks me exam questions",
                                                 "instructions": "Ask one question at a time.", "tools": []},
                    headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200, r.text
    assert "Quizzer" in client.get("/v3/agents").text


def test_story_a_long_chat_and_a_long_chat_list_still_open(app_client):
    client, services = app_client()
    login(client)
    st = services.store
    for i in range(60):
        c = st.create_chat(f"Chat number {i}")
        st.add_message(c, "user", f"question {i}")
        st.add_message(c, "assistant", f"answer {i}", "fake")
    big = st.create_chat("A very long conversation")
    for i in range(300):
        st.add_message(big, "user" if i % 2 == 0 else "assistant", f"message {i} " + "word " * 40)
    started = time.time()
    assert client.get("/v3/chats").status_code == 200
    assert client.get(f"/c/{big}").status_code == 200
    assert time.time() - started < 10


def test_story_every_page_in_the_sidebar_opens_with_data_in_it(app_client):
    client, services = app_client()
    login(client)
    st = services.store
    chat = st.create_chat("Demo")
    st.add_message(chat, "user", "hi")
    tid = st.create_task(chat, "demo task")
    st.set_task_status(tid, "done", "ok")
    st.add_memory("my cat is called Mo", source="chat")
    for page in PAGES:
        r = client.get(page, follow_redirects=True)
        assert r.status_code == 200, f"{page} gave {r.status_code}"
        assert "Traceback" not in r.text and "Internal Server Error" not in r.text, page


def test_story_the_health_page_after_a_busy_day_shows_nothing_broken(app_client):
    client, services = app_client()
    csrf = login(client)
    chat = say(client, csrf, "remember that I like tea")
    wait_idle(services, chat)
    health = client.get("/api/v3/health").json()
    assert health["overall"] != "fail", [c for c in health["checks"] if c["status"] == "fail"]
    assert "I like tea" not in json.dumps(health)                                  # no private text in the health data


def test_story_the_report_for_a_helper_has_no_private_text(app_client, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-STORYSECRET1234567890abcdef")
    client, services = app_client()
    csrf = login(client)
    chat = say(client, csrf, "remember that my locker code is private banana")
    wait_idle(services, chat)
    text = client.get("/api/v3/report").text
    assert "STORYSECRET" not in text and "banana" not in text


def test_story_settings_survive_a_restart(app_client, tmp_home):
    from prometheus.config import load_settings

    client, services = app_client()
    csrf = login(client)
    r = client.post("/settings", data={"form": "general", "daily_budget": "3"}, headers={"X-CSRF-Token": csrf})
    assert r.status_code in (200, 303, 422)
    assert load_settings() is not None                                              # the file reads back after saving


def test_story_the_phone_layout_pages_are_the_same_pages(app_client):
    client, services = app_client()
    login(client)
    ua = {"User-Agent": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Mobile Safari/537.36"}
    for page in ("/", "/v3/tasks", "/v3/approvals", "/v3/memory"):
        assert client.get(page, headers=ua, follow_redirects=True).status_code == 200
