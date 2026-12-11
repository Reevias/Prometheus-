"""M8 8.2 and 8.6 on the Memory page: "you said" / "guessed", confirm, keep for good, hidden guesses, chat guesses
with Yes / No, and every fact change in the M7 undo list."""
from __future__ import annotations

from conftest import login

from prometheus import undo


def test_page_shows_you_said_and_guessed_and_hidden(app_client):
    client, services = app_client()
    login(client)
    facts = services.orchestrator.facts
    facts.save("me", "college", "IIT Delhi", source="chat: Intro")
    facts.save("me", "likes", "chess", source="chat: Games", kind="guessed")
    gid, _ = facts.save("me", "hobby", "painting", kind="guessed")
    facts.store._write("UPDATE facts SET confidence = 0.05 WHERE id = ?", (gid,))     # faded
    page = client.get("/v3/memory").text
    for part in ("you said", "guessed (50% sure)", "That's right", "Keep for good", "Hidden guesses", "painting"):
        assert part in page, part


def test_confirm_promote_forget_and_undo_from_the_page(app_client):
    client, services = app_client()
    h = {"X-CSRF-Token": login(client)}
    facts = services.orchestrator.facts
    gid, _ = facts.save("me", "likes", "tea", kind="guessed")
    assert client.post(f"/api/v3/facts/{gid}/confirm", headers=h).json()["ok"]
    assert facts.get(gid).confidence > 0.5
    assert client.post(f"/api/v3/facts/{gid}/promote", headers=h).json()["ok"]
    assert facts.get(gid).kind == "stated"
    undo.perform(services, undo.last(services))                      # the undo list takes it back
    assert facts.get(gid).kind == "guessed"
    assert client.post(f"/api/v3/facts/{gid}/forget", headers=h).json()["ok"]
    assert facts.get(gid) is None
    undo.perform(services, undo.last(services))
    assert facts.get(gid) is not None
    assert client.post("/api/v3/facts/999/confirm", headers=h).status_code == 404
    assert client.post("/api/v3/facts/999/forget", headers=h).status_code == 404


def test_edit_refuses_a_secret_and_is_undoable(app_client):
    client, services = app_client()
    h = {"X-CSRF-Token": login(client)}
    facts = services.orchestrator.facts
    fid, _ = facts.save("me", "city", "Pune")
    assert client.post(f"/api/v3/facts/{fid}/edit", data={"text": "sk-abcdefghijkl123"}, headers=h).status_code == 400
    assert client.post(f"/api/v3/facts/{fid}/edit", data={"text": "Delhi"}, headers=h).json()["ok"]
    undo.perform(services, undo.last(services))
    assert [f.value for f in facts.about("me", past=False)] == ["Pune"]


def test_chat_guesses_yes_and_no(app_client):
    client, services = app_client()
    h = {"X-CSRF-Token": login(client)}
    from prometheus.memory import auto

    st = services.store
    auto.suggest_from_outside(st, "The library opens at nine.", source="web page")
    cid = st.create_chat("About me")
    st._write("INSERT INTO messages (chat_id, role, text, created) VALUES (?, 'user', ?, 1)",
              (cid, "I live in Pune"))
    auto.collect(st, services.settings, cid)
    waiting = auto.guesses(st)
    assert {g["text"] for g in waiting} >= {"You live in Pune", "The library opens at nine."}
    page = client.get("/v3/memory").text
    assert "Is this right?" in page and "You live in Pune" in page
    yes = next(g["id"] for g in waiting if g["text"] == "You live in Pune")
    no = next(g["id"] for g in waiting if g["text"] != "You live in Pune")
    assert client.post(f"/api/v3/guesses/{yes}/yes", headers=h).json()["ok"]
    assert client.post(f"/api/v3/guesses/{no}/no", headers=h).json()["ok"]
    assert "You live in Pune" in [m.text for m in st.memories()]
    assert auto.guesses(st) == []
    assert client.post(f"/api/v3/guesses/{no}/yes", headers=h).status_code == 404


def test_guess_buttons_need_the_csrf_token(app_client):
    client, services = app_client()
    login(client)
    gid, _ = services.orchestrator.facts.save("me", "likes", "tea", kind="guessed")
    assert client.post(f"/api/v3/facts/{gid}/confirm").status_code in (401, 403)
    assert client.post("/api/v3/guesses/1/yes").status_code in (401, 403)


def test_memory_page_shows_project_names_and_allows_moving(app_client):
    from prometheus import projects

    client, services = app_client()
    h = {"X-CSRF-Token": login(client)}
    st = services.store
    pid = projects.create(st, services.policy, services.home, "Alpha")
    gid = st.add_memory("general bicycle memory", project_id=0)
    pmid = st.add_memory("alpha rocket blueprint", project_id=pid)

    page = client.get("/v3/memory").text
    assert "General" in page and "Alpha" in page
    search_page = client.get("/v3/memory?tab=memories&q=rocket").text
    assert "Alpha" in search_page

    assert client.post(f"/api/v3/memory/{gid}/move", data={"project_id": str(pid)}, headers=h).json()["ok"]
    assert st.project_of("memory", gid) == pid
    resp = client.post("/api/v3/memory/add", data={"text": "added on alpha page", "project_id": str(pid)}, headers=h)
    assert resp.json()["ok"]
    assert st.project_of("memory", resp.json()["id"]) == pid
    assert "Remember in this project" in client.get(f"/v3/projects/{pid}?tab=notes").text
    assert st.project_of("memory", pmid) == pid
