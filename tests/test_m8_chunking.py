"""M8 8.5: chunking by file type (code at classes and functions, notes at headings, the rest as before), a path per
chunk, a hash per chunk so only changed chunks get new vectors, and `prometheus memory reindex` after a model change."""
from prometheus.memory import chunking
from prometheus.memory.store import Store

PY = '''import os


def open_db(path):
    """Open the database."""
    return connect(path)


class Rooms:
    def free(self, block):
        return [r for r in self.all(block) if r.empty]

    def all(self, block):
        return query(block)
'''

MD = """# Operating systems

## Deadlock
Four conditions: mutual exclusion, hold and wait, no preemption, circular wait.

## Paging
### TLB
A TLB caches recent translations.
"""


class CountingEmbedder:
    model = "count-v1"

    def __init__(self):
        self.texts = []

    def embed(self, texts):
        self.texts += list(texts)
        return [[float(len(t)), 1.0] for t in texts]


def _children(parents):
    return [c for p in parents for c in p.children]


def test_code_is_split_at_functions_and_classes():
    parents = chunking.chunk_for("hostel/db.py", PY)
    paths = [p.path for p in parents]
    assert "db.py › open_db" in paths and "db.py › Rooms" in paths
    rooms = next(p for p in parents if p.path == "db.py › Rooms")
    assert "def free" in rooms.text and "def all" in rooms.text and "open_db" not in rooms.text
    assert all(c.path == p.path for p in parents for c in p.children)


def test_a_long_class_is_split_by_method():
    body = "\n".join(f"    def m{i}(self):\n        return {i}" + "  # pad" * 120 for i in range(12))
    parents = chunking.chunk_for("big.py", "class Big:\n" + body + "\n")
    paths = {p.path for p in parents}
    assert "big.py › Big › m0" in paths and "big.py › Big › m11" in paths
    assert all(len(p.text) <= chunking.PARENT_CHARS for p in parents)


def test_notes_are_split_at_headings_with_their_heading_path():
    parents = chunking.chunk_for("os.md", MD)
    paths = [p.path for p in parents]
    assert "Operating systems › Deadlock" in paths
    assert "Operating systems › Paging › TLB" in paths
    tlb = next(p for p in parents if p.path.endswith("TLB"))
    assert "caches recent translations" in tlb.text and "Deadlock" not in tlb.text


def test_other_files_use_todays_splitter():
    text = "word " * 2000
    assert [p.text for p in chunking.chunk_for("notes.csv", text)] == [p.text for p in chunking.chunk_text(text)]
    assert all(p.path == "" for p in chunking.chunk_for("page", text))


def test_broken_code_falls_back_without_losing_text():
    parents = chunking.chunk_for("broken.py", "def (:\n  nonsense ((( here\n")
    assert "nonsense" in " ".join(p.text for p in parents)


def test_only_changed_chunks_get_new_vectors(tmp_path):
    s = Store(tmp_path / "m.db")
    s.embedder = emb = CountingEmbedder()
    s.add_document("file:db.py", "db.py", "db.py", PY, private=True)
    first = len(emb.texts)
    assert first >= 2
    emb.texts.clear()
    s.add_document("file:db.py", "db.py", "db.py", PY.replace("return query(block)", "return query(block, 2)"),
                   private=True)
    assert len(emb.texts) == 1 and "query(block, 2)" in emb.texts[0]
    n_vec = s._rows("SELECT COUNT(*) FROM chunk_vectors")[0][0]
    n_child = s._rows("SELECT COUNT(*) FROM chunks WHERE parent_id IS NOT NULL")[0][0]
    assert n_vec == n_child                          # every chunk has a vector, no leftovers of the old ones


def test_chunks_keep_their_path_and_hash(tmp_path):
    s = Store(tmp_path / "m.db")
    s.add_document("file:os.md", "os.md", "os.md", MD, private=False)
    rows = s._rows("SELECT path, hash, text FROM chunks WHERE parent_id IS NOT NULL")
    assert any(r["path"] == "Operating systems › Paging › TLB" for r in rows)
    assert all(r["hash"] == chunking.text_hash(r["text"]) for r in rows)


def test_reindex_after_a_model_change_leaves_no_old_vectors(tmp_path):
    from prometheus.memory import reindex

    s = Store(tmp_path / "m.db")
    s.embedder = CountingEmbedder()
    s.add_document("file:db.py", "db.py", "db.py", PY, private=True)
    s.add_memory("Sam's cat is Biscuit")
    from prometheus.memory import search
    search.embed_missing(s)
    new = CountingEmbedder()
    new.model = "count-v2"
    s.embedder = new
    seen = []
    report = reindex.run(s, progress=lambda done, total: seen.append((done, total)))
    assert report["done"] == report["total"] > 0 and not report["stopped"]
    assert s._rows("SELECT COUNT(*) FROM chunk_vectors WHERE model != 'count-v2'")[0][0] == 0
    assert s._rows("SELECT COUNT(*) FROM memory_vectors WHERE model != 'count-v2'")[0][0] == 0
    assert seen[-1] == (report["total"], report["total"])


def test_reindex_can_be_stopped_and_says_so(tmp_path):
    from prometheus.memory import reindex

    s = Store(tmp_path / "m.db")
    s.embedder = CountingEmbedder()
    for i in range(5):
        s.add_document(f"web:{i}", f"p{i}", "x", f"page {i} " + "text " * 400, private=False)
    s.embedder = CountingEmbedder()
    s.embedder.model = "count-v2"                   # a new model: every chunk needs a new vector
    report = reindex.run(s, should_stop=lambda: True)
    assert s._rows("SELECT COUNT(*) FROM chunk_vectors WHERE model = 'count-v1'")[0][0] > 0   # old ones kept
    assert report["stopped"] and report["done"] < report["total"]


def test_reindex_without_a_model_says_so(tmp_path):
    from prometheus.memory import reindex

    s = Store(tmp_path / "m.db")
    assert reindex.run(s)["message"].startswith("No meaning model")


def test_the_reindex_command_runs_and_reports(tmp_home, capsys):
    from prometheus import cli

    assert cli.main(["memory", "reindex"]) in (0, 1)
    out = capsys.readouterr().out
    assert "No meaning model" in out or "Re-indexed" in out or "Everything already uses" in out


def test_reindex_runs_as_a_job_from_the_memory_page(app_client):
    """M8 review M10: started from Memory, shown on the Tasks page with progress, one at a time."""
    import time

    from conftest import login

    client, services = app_client()
    h = {"X-CSRF-Token": login(client)}
    st = services.store
    st.embedder = None
    r = client.post("/api/v3/memory/reindex", headers=h)
    assert r.status_code == 400 and "No meaning model" in r.json()["error"]
    st.embedder = CountingEmbedder()
    st.add_memory("Sam's cat is Biscuit")
    st.embedder = CountingEmbedder()
    st.embedder.model = "count-v2"
    assert client.post("/api/v3/memory/reindex", headers=h).json()["ok"]
    for _ in range(100):
        jobs = services.jobs.list_jobs(kind="memory_reindex")
        if jobs and jobs[-1].state == "done":
            break
        time.sleep(0.05)
    job = services.jobs.list_jobs(kind="memory_reindex")[-1]
    assert job.state == "done" and "Re-index" in job.title
    assert st._rows("SELECT COUNT(*) FROM memory_vectors WHERE model != 'count-v2'")[0][0] == 0


def test_reindex_job_stops_on_stop_all(app_client):
    from prometheus.memory import reindex

    client, services = app_client()
    st = services.store
    st.embedder = CountingEmbedder()
    for i in range(5):
        st.add_document(f"web:{i}", f"p{i}", "x", f"page {i} " + "text " * 400, private=False)
    st.embedder = CountingEmbedder()
    st.embedder.model = "count-v2"
    services.killswitch.trigger("test")
    try:
        job = reindex.start(services)
        from prometheus.runtime import thread_of

        t = thread_of(job)
        if t is not None:
            t.join(5)
        assert st._rows("SELECT COUNT(*) FROM chunk_vectors WHERE model = 'count-v2'")[0][0] == 0   # nothing redone
        assert st._rows("SELECT COUNT(*) FROM chunk_vectors WHERE model = 'count-v1'")[0][0] > 0    # old ones kept
    finally:
        services.killswitch.reset()


def test_reindex_job_shows_stop_button_and_stops_halfway(app_client):
    import threading
    from conftest import login
    from prometheus.memory import reindex
    from prometheus.runtime import thread_of

    client, services = app_client()
    h = {"X-CSRF-Token": login(client)}
    st = services.store
    st.embedder = CountingEmbedder()
    for i in range(25):
        st.add_document(f"web:{i}", f"p{i}", "x", f"page {i} " + "text " * 500, private=False)
    total_chunks = st._rows("SELECT COUNT(*) FROM chunk_vectors WHERE model = 'count-v1'")[0][0]
    assert total_chunks > 2 * reindex.BATCH

    batch_two_entered = threading.Event()
    release_batch_two = threading.Event()
    calls = 0

    class PausedSecondBatchEmbedder(CountingEmbedder):
        def embed(self, texts: list[str]) -> list[list[float]]:
            nonlocal calls
            calls += 1
            if calls == 2:
                batch_two_entered.set()
                release_batch_two.wait(timeout=5.0)
            return super().embed(texts)

    st.embedder = PausedSecondBatchEmbedder()
    st.embedder.model = "count-v2"
    r = client.post("/api/v3/memory/reindex", headers=h)
    assert r.status_code == 200 and r.json()["ok"]
    assert batch_two_entered.wait(timeout=5.0)

    job = services.jobs.list_jobs(kind="memory_reindex")[-1]
    t = thread_of(job)
    try:
        panel = client.get("/v3/jobs/panel")
        assert panel.status_code == 200
        stop_url = f"/api/v3/jobs/{job.id}/stop"
        assert stop_url in panel.text
        stopped = client.post(stop_url, headers=h)
        assert stopped.status_code == 200
    finally:
        release_batch_two.set()
        if t is not None:
            t.join(timeout=5.0)

    final_job = services.jobs.get_job(job.id)
    assert final_job is not None and final_job.state == "cancelled"
    done_v2 = st._rows("SELECT COUNT(*) FROM chunk_vectors WHERE model = 'count-v2'")[0][0]
    kept_v1 = st._rows("SELECT COUNT(*) FROM chunk_vectors WHERE model = 'count-v1'")[0][0]
    assert 0 < done_v2 < total_chunks
    assert kept_v1 == total_chunks - done_v2

