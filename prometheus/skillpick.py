"""Which skills from the library to show the planner for one request.

Every description the planner sees costs room in its prompt, and a local model has little of it. So a big library is
not listed whole: only the skills that fit the request. Words are always compared; the laptop's meaning model (the one
memory search uses) helps when it is there. Nothing leaves the laptop for this.
"""
from __future__ import annotations

import math
import re

SHOWN = 12            # library skills listed for one request
_WORD = re.compile(r"[a-z0-9+#]+")
_STOP = frozenset("a about all also am an and any are as at be by can could did do does for from get give go have how i "
                  "if in into is it its make me my need of on one or our please should so some that the their them then "
                  "there these this to up use using want was we what when where which who why will with would you your"
                  .split())


def words(text: str) -> list[str]:
    out = []
    for w in _WORD.findall(text.lower()):
        if w in _STOP or len(w) < 2:
            continue
        for end in ("ing", "es", "ed", "s"):          # "files" and "file", "sorting" and "sort"
            if len(w) > len(end) + 2 and w.endswith(end):
                w = w[: -len(end)]
                break
        out.append(w[:-1] if len(w) > 3 and w.endswith("e") else w)
    return out


def by_words(query: str, skills: list) -> list[str]:
    """Names of the skills sharing words with the request, best first. A rare word counts for more than a common one,
    and a word in the skill's name counts double."""
    docs = {s.name: (set(words(s.name.replace("-", " "))), set(words(s.description))) for s in skills}
    seen: dict[str, int] = {}
    for name_words, text_words in docs.values():
        for w in name_words | text_words:
            seen[w] = seen.get(w, 0) + 1
    asked = set(words(query))
    scores = {}
    for name, (name_words, text_words) in docs.items():
        score = sum(math.log(1 + len(docs) / seen[w]) * (2 if w in name_words else 1)
                    for w in asked & (name_words | text_words))
        if score:
            scores[name] = score
    return sorted(scores, key=lambda n: (-scores[n], n))


def _cosine(a: list[float], b: list[float]) -> float:
    size = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(x * x for x in b))
    return sum(x * y for x, y in zip(a, b)) / size if size else 0.0


def by_meaning(query: str, skills: list, embedder, saved: dict) -> list[str]:
    """All skills, closest in meaning first; [] when there is no meaning model or it fails. ``saved`` keeps the
    vectors of the descriptions so each is worked out once."""
    if embedder is None:
        return []
    try:
        texts = {s.name: f"{s.name.replace('-', ' ')}: {s.description}" for s in skills}
        model = getattr(embedder, "model", "")
        new = [t for t in texts.values() if (model, t) not in saved]
        if new:
            saved.update(zip([(model, t) for t in new], embedder.embed(new), strict=True))
        asked = embedder.embed([query])[0]
        scores = {n: _cosine(asked, saved[(model, t)]) for n, t in texts.items()}
    except Exception:                  # noqa: BLE001 - not installed, not running, no first download: words only
        return []
    return sorted(scores, key=lambda n: (-scores[n], n))


def named(query: str, skills: list) -> list[str]:
    """Skills the request names outright ("use the files-find guide", "/files-find")."""
    low = f" {query.lower()} "
    return [s.name for s in skills
            if "-" in s.name and re.search(rf"(?<![a-z0-9-]){re.escape(s.name)}(?![a-z0-9-])", low)]


def shortlist(query: str, skills: list, embedder=None, saved: dict | None = None, shown: int = SHOWN) -> list:
    if len(skills) <= shown:
        return skills
    ranks: dict[str, float] = {}
    for order in (by_words(query, skills), by_meaning(query, skills, embedder, {} if saved is None else saved)):
        for place, name in enumerate(order):
            ranks[name] = ranks.get(name, 0.0) + 1 / (10 + place)       # reciprocal rank fusion
    asked = named(query, skills)
    best = asked + [n for n in sorted(ranks, key=lambda n: (-ranks[n], n)) if n not in asked]
    keep = set(best[:max(shown, len(asked))])
    return [s for s in skills if s.name in keep]
