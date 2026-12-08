"""M8 8.6 import: text, Markdown and JSON exports; shown first, the owner picks; each marked with its source;
secrets never even shown."""
from __future__ import annotations

import json

import pytest
from conftest import login

from prometheus import undo
from prometheus.memory import importer


def test_text_and_markdown_one_item_per_line_or_bullet():
    md = "# About me\n\n- I live in Pune\n* My sister is called Priya\n1. I prefer short answers\n\n```\ncode\n```\n"
    items, dropped = importer.parse("notes.md", md.encode())
    assert items == ["I live in Pune", "My sister is called Priya", "I prefer short answers"] and dropped == 0


def test_json_exports_from_other_assistants_and_from_prometheus():
    other = {"memories": [{"content": "Likes chess"}, {"memory": "Studies physics"}, "Vegetarian"]}
    assert importer.parse("export.json", json.dumps(other).encode())[0] == ["Likes chess", "Studies physics",
                                                                            "Vegetarian"]
    ours = {"memories": [{"text": "Wakes up at 7", "source": "x"}],
            "facts": [{"subject": "me", "attribute": "city", "value": "Pune"}]}
    assert importer.parse("prometheus-memory.json", json.dumps(ours).encode())[0] == ["Wakes up at 7",
                                                                                     "You: city = Pune"]
    assert importer.parse("list.json", b'["one thing here", "another thing"]')[0] == ["one thing here",
                                                                                     "another thing"]


def test_secrets_are_dropped_before_they_are_shown():
    items, dropped = importer.parse("n.txt", b"My wifi password is hunter2hunter2\nI like tea\nsk-abcdefghijklmnop123\n")
    assert items == ["I like tea"] and dropped == 2


def test_bad_files_get_plain_words():
    with pytest.raises(importer.ImportProblem, match="too big"):
        importer.parse("a.txt", b"x" * (importer.MAX_BYTES + 1))
    with pytest.raises(importer.ImportProblem, match="isn't text"):
        importer.parse("a.txt", b"\xff\xfe\x00\x81")
    with pytest.raises(importer.ImportProblem, match="couldn't be read"):
        importer.parse("a.json", b'{"memories": [')


def test_upload_shows_first_then_keeps_only_the_ticked_ones_with_their_source(app_client):
    client, services = app_client()
    h = {"X-CSRF-Token": login(client)}
    st = services.store
    r = client.post("/api/v3/memory/import", files={"file": ("notes.md", b"- I live in Pune\n- I like chess\n"
                                                             b"- my api key is sk-abcdefghijklmnop99\n")}, headers=h)
    assert r.status_code == 200 and r.json()["found"] == 2 and r.json()["dropped"] == 1
    assert st.memories() == []                                       # nothing kept yet
    page = client.get("/v3/memory").text
    assert "From your import" in page and "I like chess" in page and "imported from notes.md" in page
    waiting = importer.waiting(st)
    pune = next(g["id"] for g in waiting if g["text"] == "I live in Pune")
    r = client.post("/api/v3/memory/import/keep", data={"ids": [str(pune)]}, headers=h)
    assert r.json()["kept"] == 1 and r.json()["left"] == 1
    mems = st.memories()
    assert [(m.text, m.source) for m in mems] == [("I live in Pune", "imported from notes.md")]
    assert importer.waiting(st) == []
    undo.perform(services, undo.last(services))                      # the undo list takes the import back
    assert st.memories() == []


def test_import_needs_the_csrf_token_and_rejects_empty_files(app_client):
    client, services = app_client()
    h = {"X-CSRF-Token": login(client)}
    assert client.post("/api/v3/memory/import", files={"file": ("a.txt", b"x")}).status_code in (401, 403)
    r = client.post("/api/v3/memory/import", files={"file": ("a.txt", b"\n\n# only a heading\n")}, headers=h)
    assert r.status_code == 400 and "Nothing to import" in r.json()["error"]
