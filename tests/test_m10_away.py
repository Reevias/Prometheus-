"""M10 10.1: "While you were away" reads only the activity record and shows only when something happened."""
from __future__ import annotations

from conftest import login

from prometheus import away, automations as auto


def test_home_has_no_card_until_something_ran(app_client, tmp_home):
    client, services = app_client()
    login(client)
    assert "While you were away" not in client.get("/").text
    rid = auto.add_rule(services.store, "Tidy", "new_file", "do", "file PDFs", str(tmp_home.home), ask_first=False)
    services.store.audit("automation", "finished", {"rule": rid, "grant": "g1", "task": 7, "status": "done", "answer": "Filed 3 PDFs."})
    page = client.get("/").text
    assert "While you were away" in page and "Filed 3 PDFs." in page and "/v3/tasks/7" in page
    assert client.post("/api/v3/away/seen", headers={"X-CSRF-Token": login(client)}).status_code == 200
    assert "While you were away" not in client.get("/").text


def test_questions_waiting_and_evening_lines(app_client, tmp_home):
    client, services = app_client()
    rid = auto.add_rule(services.store, "Tidy", "new_file", "do", "x", str(tmp_home.home), ask_first=False)
    services.store.audit("grants", "outside_grant", {"rule": rid, "grant": "g", "why": "email_send", "task": 1})
    services.store.audit("automation", "asked_limit", {"rule": rid, "grant": "g"})
    got = away.items(services.store)
    assert {i["kind"] for i in got} == {"asked"} and len(got) == 2
    assert any("didn't allow it to do alone" in i["text"] for i in got)
    from prometheus import briefing

    text = briefing.build(services, "evening")
    assert "While you were away" in str(text)
    away.mark_seen(services.store)
    assert away.items(services.store) == []
