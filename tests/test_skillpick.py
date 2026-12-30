"""A big skills library is not listed whole: the planner sees the skills that fit the request."""
from prometheus.skillbook import SkillBook
from prometheus.skillpick import SHOWN, shortlist

TOPICS = ["bread baking", "bicycle repair", "tax filing", "guitar chords", "garden soil", "chess openings",
          "sql joins", "photo editing", "swimming strokes", "knitting patterns", "coffee brewing", "star gazing",
          "map reading", "candle making", "first aid"]


class Library:
    def __init__(self, entries):
        self._entries, self.cache = entries, __import__("pathlib").Path("nowhere")

    def entries(self):
        return self._entries


def book(tmp_path, topics=TOPICS):
    b = SkillBook(tmp_path / "builtin", tmp_path / "skills")
    b.library = Library([{"name": t.replace(" ", "-"), "description": f"Learn {t} step by step.", "version": "1.0.0"}
                         for t in topics])
    return b


class Meaning:
    """A stand-in meaning model: "cycle" means the same as "bicycle"."""
    model = "fake"

    def __init__(self):
        self.calls = []

    def embed(self, texts):
        self.calls.append(list(texts))
        return [[1.0, 0.0] if "cycle" in t else [0.0, 1.0] for t in texts]


def test_only_the_fitting_skills_are_listed(tmp_path):
    text = book(tmp_path).catalog_text("help me with sql joins")
    assert "- sql-joins:" in text
    assert "knitting-patterns" not in text and "coffee-brewing" not in text


def test_plural_and_ing_forms_match(tmp_path):
    assert "- chess-openings:" in book(tmp_path).catalog_text("what is a good chess opening")


def test_without_a_request_everything_is_listed(tmp_path):
    assert book(tmp_path).catalog_text().count("\n- ") >= len(TOPICS) - 1


def test_a_small_library_is_listed_whole(tmp_path):
    text = book(tmp_path, TOPICS[:SHOWN]).catalog_text("zzz")
    assert all(f"- {t.replace(' ', '-')}:" in text for t in TOPICS[:SHOWN])


def test_a_skill_named_outright_is_always_listed(tmp_path):
    assert "- candle-making:" in book(tmp_path).catalog_text("use /candle-making please")


def test_builtin_and_own_skills_are_never_left_out(tmp_path):
    for root, name in ((tmp_path / "builtin", "shipped-one"), (tmp_path / "skills", "my-own")):
        (root / name).mkdir(parents=True)
        (root / name / "SKILL.md").write_text(f"---\nname: {name}\ndescription: Unrelated words entirely\n---\n\nx\n")
    text = book(tmp_path).catalog_text("sql joins")
    assert "- shipped-one:" in text and "- my-own:" in text


def test_the_meaning_model_finds_other_words_and_works_each_description_out_once(tmp_path):
    b, model = book(tmp_path), Meaning()
    assert "- bicycle-repair:" in b.catalog_text("my cycle chain fell off", model)
    b.catalog_text("my cycle chain fell off", model)
    assert [len(c) for c in model.calls] == [len(TOPICS), 1, 1]


def test_a_broken_meaning_model_falls_back_to_words(tmp_path):
    class Broken:
        def embed(self, texts):
            raise RuntimeError("no model")

    assert "- sql-joins:" in book(tmp_path).catalog_text("sql joins", Broken())


def test_nothing_matching_lists_no_library_skill(tmp_path):
    assert shortlist("qqq", [type("S", (), {"name": f"a-{i}", "description": "b"}) for i in range(20)]) == []
