"""M8 8.1: memory layers, kept per project. A fact saved in project A is not found from project B; general memory is
found everywhere; old data is moved to "general" safely (with a backup first)."""
import sqlite3

from prometheus import projects
from prometheus.memory import layers
from prometheus.memory.store import Store


def _store(tmp_path):
    s = Store(tmp_path / "memory.db")
    projects.ready(s)
    return s


def _project(s, name):
    with s._lock:
        pid = s._db.execute("INSERT INTO projects (name, folder, created) VALUES (?, '', 0)", (name,)).lastrowid
        s._db.commit()
    return pid


def _chat(s, project_id):
    cid = s.create_chat("c")
    projects.set_chat_project(s, cid, project_id)
    return cid


def test_old_data_moves_to_general_with_a_backup_first(tmp_path):
    db = tmp_path / "memory.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE memories (id INTEGER PRIMARY KEY, text TEXT NOT NULL, created REAL NOT NULL, "
                "source TEXT NOT NULL DEFAULT '')")
    con.execute("INSERT INTO memories (text, created) VALUES ('Sam likes tea', 1)")
    con.commit()
    con.close()
    s = Store(db)
    assert [n.text for n in s.memories()] == ["Sam likes tea"]
    assert s._rows("SELECT project_id FROM memories")[0][0] == 0
    backup = tmp_path / "memory.db.before-m8"
    assert backup.exists()
    old = sqlite3.connect(backup)
    assert old.execute("SELECT text FROM memories").fetchall() == [("Sam likes tea",)]
    old.close()
    Store(db)                                    # a second start moves nothing and keeps the first backup
    assert backup.exists()


def test_a_new_database_needs_no_backup(tmp_path):
    Store(tmp_path / "memory.db")
    assert not (tmp_path / "memory.db.before-m8").exists()


def test_project_memories_stay_in_their_project(tmp_path):
    s = _store(tmp_path)
    a, b = _project(s, "A"), _project(s, "B")
    s.add_memory("the deploy key for alpha lives in vault", project_id=a)
    s.add_memory("the general deploy rule is fridays never", project_id=0)
    in_a = [h.text for h in s.recall("deploy", project_id=a)]
    in_b = [h.text for h in s.recall("deploy", project_id=b)]
    assert any("alpha" in t for t in in_a) and any("general" in t for t in in_a)
    assert not any("alpha" in t for t in in_b) and any("general" in t for t in in_b)
    in_general = [h.text for h in s.recall("deploy", project_id=0)]
    assert not any("alpha" in t for t in in_general)


def test_chat_notes_follow_their_chats_project(tmp_path):
    s = _store(tmp_path)
    a, b = _project(s, "A"), _project(s, "B")
    s.add_chat_note(_chat(s, a), "the alpha server password rotates monthly")
    s.add_chat_note(_chat(s, 0), "the general server rule: patch on mondays")
    assert any("alpha" in h.text for h in s.recall("server", kinds=("chat_note",), project_id=a))
    found_b = [h.text for h in s.recall("server", kinds=("chat_note",), project_id=b)]
    assert found_b and not any("alpha" in t for t in found_b)


def test_documents_stay_in_their_project(tmp_path):
    s = _store(tmp_path)
    a, b = _project(s, "A"), _project(s, "B")
    s.add_document("file:a", "alpha.md", "a", "The alpha launch checklist has twelve steps.", private=False,
                   project_id=a)
    s.add_document("web:g", "general", "g", "A general launch checklist is useful.", private=False)
    assert {h.title for h in s.search_chunks("launch checklist", project_id=a)} == {"alpha.md", "general"}
    assert {h.title for h in s.search_chunks("launch checklist", project_id=b)} == {"general"}
    assert {h.title for h in s.search_chunks("launch checklist")} == {"alpha.md", "general"}   # no scope: as before


def test_layers_for_a_chat(tmp_path):
    s = _store(tmp_path)
    a, b = _project(s, "A"), _project(s, "B")
    chat = _chat(s, a)
    s.add_message(chat, "user", "how is the alpha launch going")
    s.add_memory("alpha launch is on 3 March", project_id=a)
    s.add_memory("beta launch is secret", project_id=b)
    s.add_memory("Sam prefers short launch updates")
    got = layers.read(s, None, "launch", chat)
    assert got.project_id == a
    assert [m.text for m in got.short_term] == ["how is the alpha launch going"]
    assert any("alpha" in t for t in got.project)
    assert any("short" in t for t in got.long_term)
    assert not any("beta" in t for t in got.project + got.long_term + got.conversation)


def test_memory_saved_from_a_project_chat_goes_into_that_project(tmp_path):
    s = _store(tmp_path)
    a = _project(s, "A")
    chat = _chat(s, a)
    assert layers.project_of(s, chat) == a
    assert layers.project_of(s, None) == 0
    assert layers.project_of(s, _chat(s, 0)) == 0


def test_a_trashed_project_counts_as_general_for_reading_only(tmp_path):
    s = _store(tmp_path)
    a = _project(s, "A")
    chat = _chat(s, a)
    projects.trash(s, a)
    assert layers.project_of(s, chat) == 0


def test_remember_in_a_project_chat_saves_into_that_project(tmp_path):
    from prometheus import remember

    s = _store(tmp_path)
    a, b = _project(s, "A"), _project(s, "B")
    remember.handle(s, _chat(s, a), "remember that the alpha demo is on Friday")
    assert [(n.text, n.project_id) for n in s.memories()] == [("The alpha demo is on Friday", a)]
    said, _ = remember.handle(s, _chat(s, b), "what do you remember about alpha")
    assert "alpha demo" not in said
    said, _ = remember.handle(s, _chat(s, b), "forget the alpha demo from memory")
    assert s.memories(), "a chat in project B must not forget project A's memory"


def test_undo_of_forget_puts_the_memory_back_in_its_project(tmp_path):
    from prometheus import remember, undo

    s = _store(tmp_path)
    a = _project(s, "A")
    chat = _chat(s, a)
    remember.handle(s, chat, "remember that the alpha demo is on Friday")
    remember.handle(s, chat, "forget the alpha demo from memory")
    assert s.memories() == []
    entry = s._rows("SELECT id FROM undo_log WHERE kind = 'memory' ORDER BY id DESC LIMIT 1")[0][0]
    from types import SimpleNamespace

    undo.perform(SimpleNamespace(store=s), {"source": "log", "id": entry})
    assert [(n.text, n.project_id) for n in s.memories()] == [("The alpha demo is on Friday", a)]


def test_the_ai_context_of_project_b_never_holds_project_a(make_ctx):
    from prometheus.orchestrator.planner import Orchestrator

    ctx0 = make_ctx()
    s = ctx0.store
    projects.ready(s)
    a, b = _project(s, "A"), _project(s, "B")
    s.add_memory("the alpha launch password hint is blue", project_id=a)
    s.add_memory("Sam likes launch days")
    s.add_document("file:a", "alpha.md", "a", "Alpha launch plan: twelve steps.", private=False, project_id=a)
    orch = Orchestrator(s, ctx0.router, {}, lambda t, st: ctx0, ctx0.killswitch)
    text_b = orch._context("launch", _chat(s, b))
    assert "alpha" not in text_b.lower() and "likes launch days" in text_b
    text_a = orch._context("launch", _chat(s, a))
    assert "alpha launch password hint" in text_a and "Alpha launch plan" in text_a


def test_files_in_a_projects_folder_are_kept_in_that_project(tmp_path):
    from prometheus.file_index import FileIndex
    from prometheus.safety.paths import PathPolicy

    home = tmp_path / "home"
    (home / "Documents").mkdir(parents=True)
    (home / "Documents" / "general.txt").write_text("the shared launch checklist")
    proj = home / "work" / "alpha"
    proj.mkdir(parents=True)
    (proj / "plan.txt").write_text("the alpha launch checklist")
    s = Store(tmp_path / "data" / "memory.db")
    projects.ready(s)
    with s._lock:
        a = s._db.execute("INSERT INTO projects (name, folder, created) VALUES ('A', ?, 0)", (str(proj),)).lastrowid
        s._db.commit()
    b = _project(s, "B")
    fi = FileIndex(s, PathPolicy(home=home, data_dir=tmp_path / "data", code_dir=tmp_path / "code"), pause=0)
    fi.run()
    assert {h.title for h in s.search_chunks("launch checklist", include_private=True, project_id=a)} == {
        "plan.txt", "general.txt"}
    assert {h.title for h in s.search_chunks("launch checklist", include_private=True, project_id=b)} == {
        "general.txt"}
    projects.trash(s, a)          # in the bin: its folder (outside the main folders) is no longer read; forgotten
    fi.run()
    assert "plan.txt" not in {h.title for h in s.search_chunks("launch checklist", include_private=True)}


def test_a_project_folder_inside_documents_moves_its_files_into_the_project(tmp_path):
    from prometheus.file_index import FileIndex
    from prometheus.safety.paths import PathPolicy

    home = tmp_path / "home"
    proj = home / "Documents" / "alpha"
    proj.mkdir(parents=True)
    (proj / "plan.txt").write_text("the alpha launch checklist")
    s = Store(tmp_path / "data" / "memory.db")
    projects.ready(s)
    fi = FileIndex(s, PathPolicy(home=home, data_dir=tmp_path / "data", code_dir=tmp_path / "code"), pause=0)
    fi.run()                                   # read while it belonged to no project: general
    b = _project(s, "B")
    assert s.search_chunks("launch checklist", include_private=True, project_id=b)
    with s._lock:
        a = s._db.execute("INSERT INTO projects (name, folder, created) VALUES ('A', ?, 0)", (str(proj),)).lastrowid
        s._db.commit()
    fi.run()                                   # linked now: the unchanged file moves into project A
    assert not s.search_chunks("launch checklist", include_private=True, project_id=b)
    assert s.search_chunks("launch checklist", include_private=True, project_id=a)


def test_moving_a_chat_between_projects_moves_its_archived_parts(tmp_path):
    from prometheus.memory.archive import ChatArchive

    s = _store(tmp_path)
    a, b = _project(s, "A"), _project(s, "B")
    cid = _chat(s, a)
    s.add_message(cid, "user", "zebra submarine blueprint stays in this chat")
    s.add_message(cid, "assistant", "Noted about zebra submarine.")
    arc = ChatArchive(s, tmp_path / "archive")
    arc.sync(cid)
    assert s.search_chunks("zebra submarine", include_private=True, project_id=a)
    assert not s.search_chunks("zebra submarine", include_private=True, project_id=b)
    projects.set_chat_project(s, cid, b)
    assert not s.search_chunks("zebra submarine", include_private=True, project_id=a)
    assert s.search_chunks("zebra submarine", include_private=True, project_id=b)
    assert [r["project_id"] for r in s._rows("SELECT project_id FROM documents WHERE key LIKE ?", (f"chat:{cid}:%",))] == [b]
