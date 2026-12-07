"""M8 8.0: the fixed memory test set is sound, and memory search never scores below the recorded baseline."""
from tests.memory_bench import bench
from tests.memory_bench.data import ITEMS, QUESTIONS


def test_the_test_set_is_sound():
    ids = [i for i, _, _ in ITEMS]
    assert len(ids) == len(set(ids))
    assert len(QUESTIONS) == 100
    assert {k for _, _, k in QUESTIONS} == {"words", "meaning"}
    for q, answers, _ in QUESTIONS:
        assert answers and set(answers) <= set(ids), q


def test_no_real_personal_data():
    text = " ".join(t for _, _, t in ITEMS).lower()
    for real in ("amit", "gillco", "reevias", "@"):
        assert real not in text


def test_search_never_scores_below_the_baseline():
    r = bench.score(bench.today_search)
    assert r["top5"] >= bench.BASELINE, r["misses"]
