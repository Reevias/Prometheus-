"""M8 8.4: hybrid search (words + meaning, merged), no near-copies, a context builder that never goes over its limit,
and words-only when no embedding model is ready."""
import random

from prometheus import projects
from prometheus.memory import search as msearch
from prometheus.memory.store import Store


class FakeEmbedder:
    """Maps a few words to shared "meaning" directions so the merge can be tested without a real model.
    (Only tests the mechanism; the real score comes from the laptop run with a real model.)"""
    model = "fake-meaning"
    GROUPS = [{"dentist", "teeth"}, {"pet", "cat", "biscuit"}, {"gym", "work", "out", "workout"},
              {"bicycle", "bike"}, {"coffee", "drink"}]

    def __init__(self):
        self.calls = 0

    def embed(self, texts):
        self.calls += 1
        out = []
        for t in texts:
            words = set(t.lower().replace("?", " ").replace(".", " ").split())
            out.append([1.0 if words & g else 0.0 for g in self.GROUPS] + [0.05])
        return out


class BrokenEmbedder:
    model = "broken"

    def embed(self, texts):
        raise RuntimeError("model resting")


def _store(tmp_path):
    s = Store(tmp_path / "memory.db")
    projects.ready(s)
    return s


def test_words_and_meaning_are_merged(tmp_path):
    s = _store(tmp_path)
    s.add_memory("Sam sees the dentist every six months")
    s.add_memory("Sam's cat is called Biscuit")
    assert not msearch.meaning_ready(s)
    assert not [h for h in msearch.search(s, "when are my teeth checked") if "dentist" in h.text]   # words alone miss
    s.embedder = FakeEmbedder()
    assert msearch.meaning_ready(s)
    hits = msearch.search(s, "when are my teeth checked")
    assert hits and "dentist" in hits[0].text                                                       # meaning finds it


def test_no_model_or_a_broken_one_means_words_only(tmp_path):
    s = _store(tmp_path)
    s.add_memory("Sam's bike is a blue Hero Sprint")
    assert msearch.search(s, "what bike do I have")[0].text.startswith("Sam's bike")
    s.embedder = BrokenEmbedder()
    assert msearch.search(s, "what bike do I have")[0].text.startswith("Sam's bike")


def test_near_copies_are_dropped(tmp_path):
    s = _store(tmp_path)
    s.add_memory("Sam's gym days are Monday, Wednesday and Friday")
    s.add_memory("Sam's gym days are Monday, Wednesday and Friday.")
    s.add_memory("Sam goes to the gym Monday Wednesday Friday")
    s.add_memory("The gym is closed on public holidays")
    texts = [h.text for h in msearch.search(s, "gym days")]
    assert sum("Monday" in t for t in texts) == 1
    assert any("holidays" in t for t in texts)


def test_projects_left_out_chats_and_private_files_are_respected(tmp_path):
    s = _store(tmp_path)
    with s._lock:
        a = s._db.execute("INSERT INTO projects (name, folder, created) VALUES ('A', '', 0)").lastrowid
        b = s._db.execute("INSERT INTO projects (name, folder, created) VALUES ('B', '', 0)").lastrowid
        s._db.commit()
    s.add_memory("alpha launch code word is heron", project_id=a)
    s.add_memory("general launch rule: never on Friday")
    s.add_document("file:x", "secret.txt", "x", "the private launch budget is huge", private=True)
    hidden_chat = s.create_chat("left out")
    s.add_chat_note(hidden_chat, "the hidden launch note")
    s.hidden_chats = lambda: {hidden_chat}
    in_b = " ".join(h.text for h in msearch.search(s, "launch", project_id=b))
    assert "heron" not in in_b and "Friday" in in_b
    assert "private launch budget" not in in_b and "hidden launch note" not in in_b
    assert "heron" in " ".join(h.text for h in msearch.search(s, "launch", project_id=a))
    assert "private launch budget" in " ".join(h.text for h in msearch.search(s, "launch", include_private=True))


def test_the_context_never_goes_over_its_limit():
    rnd = random.Random(7)
    for _ in range(200):
        hits = [msearch.Hit("memory", i, "x" * rnd.randint(1, 900), "", 0, 1.0) for i in range(rnd.randint(0, 12))]
        budget = rnd.randint(0, 3000)
        out = msearch.build_context(hits, budget)
        assert sum(len(h.text) for h in out) <= budget
        assert [h.ref_id for h in out] == [h.ref_id for h in hits[:len(out)]]   # best first, order kept


def test_new_facts_get_vectors_a_few_at_a_time(tmp_path):
    s = _store(tmp_path)
    for i in range(70):
        s.add_memory(f"note number {i} about coffee")
    s.embedder = FakeEmbedder()
    assert msearch.embed_missing(s, limit=64) == 64
    assert msearch.embed_missing(s, limit=64) == 6
    assert msearch.embed_missing(s, limit=64) == 0


def test_search_never_scores_below_todays_baseline():
    from tests.memory_bench import bench

    r = bench.score(bench.m8_search)
    assert r["top5"] >= bench.BASELINE, r["misses"]


def test_vectors_are_read_once_and_again_only_after_a_change(tmp_path, monkeypatch):
    s = _store(tmp_path)
    s.add_memory("Sam's cat is called Biscuit")
    s.embedder = FakeEmbedder()
    msearch.search(s, "my pet")
    first = s._m8_vectors
    msearch.search(s, "my pet")
    assert s._m8_vectors is first                      # nothing changed: the cached vectors are used
    s.add_memory("Sam sees the dentist every six months")
    hits = msearch.search(s, "teeth")
    assert s._m8_vectors is not first and "dentist" in hits[0].text
