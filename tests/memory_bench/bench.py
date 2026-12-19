"""M8 8.0: score a memory search on the fixed test set (`data.py`).

Score = share of questions with a right answer among the first 5 results (also given per kind: "words"/"meaning").
`today_search` is the search Prometheus uses before M8 (what `orchestrator/planner.py` gives the model): saved facts and
chat notes from `Store.recall`, pages/files from `Store.search_chunks`, taken in turn (fact, passage, fact, ...).
Run: python -m tests.memory_bench.bench
"""
from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Callable

from tests.memory_bench.data import ITEMS, QUESTIONS

TOP = 5
# Today's search (words only: no embedding model in the test run), 7 Dec 2026, on Linux: 74% (words 100%, meaning 48%).
BASELINE = 0.74


def load(store) -> None:
    chat = store.create_chat("Bench chat")
    for item_id, kind, text in ITEMS:
        if kind == "memory":
            store.add_memory(text, source="bench")
        elif kind == "note":
            store.add_chat_note(chat, text)
        else:
            store.add_document(f"bench:{item_id}", kind[4:], f"bench:{item_id}", text, private=False)


def today_search(store, query: str) -> list[str]:
    facts = [h.text for h in store.recall(query, limit=8, kinds=("memory", "chat_note"))]
    passages = [h.context or h.match for h in store.search_chunks(query, limit=8, include_private=False,
                                                                     chats=False)]
    out: list[str] = []
    for i in range(max(len(facts), len(passages))):
        out += facts[i:i + 1] + passages[i:i + 1]
    return out


def _found(texts: list[str], answer_ids: list[str]) -> bool:
    wanted = [t for i, _, t in ITEMS if i in answer_ids]
    return any(w[:40] in t or t[:40] in w for t in texts for w in wanted)


def score(search: Callable[[object, str], list[str]], store=None) -> dict:
    if store is None:
        from prometheus.memory.store import Store

        tmp = tempfile.mkdtemp(prefix="prom-bench-")
        store = Store(Path(tmp) / "bench.db")
        load(store)
    hits = {"words": [0, 0], "meaning": [0, 0]}
    misses = []
    for q, answers, kind in QUESTIONS:
        ok = _found(search(store, q)[:TOP], answers)
        hits[kind][0] += ok
        hits[kind][1] += 1
        if not ok:
            misses.append(q)
    total = sum(h[0] for h in hits.values())
    return {"top5": total / len(QUESTIONS), "words": hits["words"][0] / hits["words"][1],
            "meaning": hits["meaning"][0] / hits["meaning"][1], "questions": len(QUESTIONS), "misses": misses}


def m8_search(store, query: str) -> list[str]:
    """M8 8.4: one hybrid search over facts, notes and passages."""
    from prometheus.memory.search import search

    return [h.text for h in search(store, query, limit=TOP)]


if __name__ == "__main__":
    r = score(today_search)
    print(f"top-5: {r['top5']:.0%} (words {r['words']:.0%}, meaning {r['meaning']:.0%}) on {r['questions']} questions")
    from pathlib import Path
    import tempfile
    from prometheus.config import Settings
    from prometheus.memory.store import Store
    from prometheus.models.fastembed_embedder import pick

    _s = Settings()
    _store = Store(Path(tempfile.mkdtemp(prefix="prom-bench-")) / "bench.db")
    load(_store)
    _store.embedder = pick(_s.embed_model, _s.ollama_url)
    r = score(m8_search, _store)
    print(f"M8 search top-5 ({_s.embed_model or 'words-only'}): {r['top5']:.0%} (words {r['words']:.0%}, meaning {r['meaning']:.0%})")
