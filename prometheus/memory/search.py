"""M8 8.4: one memory search and the context builder.

- Words (FTS5) and meaning (the embedding model, when one is ready) are searched together over saved facts, chat
  notes and saved passages, and merged by rank (reciprocal rank fusion).
- MMR: a result that says nearly the same as one already picked is dropped.
- The context builder fills a size limit with the best pieces, never going over it.
- With no embedding model, words only (said plainly by `meaning_ready`).
Project separation (8.1), left-out chats and private files follow the same rules as `Store.recall`/`search_chunks`.
"""
from __future__ import annotations

import math
import re
import sqlite3
from array import array
from dataclasses import dataclass

from prometheus.memory.store import KIND_WEIGHT, RRF_K, STOPWORDS

WORD_POOL = 60          # candidates taken from word search
MEANING_POOL = 60       # candidates taken from meaning search
MIN_SIMILARITY = 0.3    # meaning matches below this are noise
SAME = 0.7              # MMR: this similar to a picked result counts as a near-copy
EMBED_AT_ONCE = 64      # facts and notes given vectors per search, so a search stays quick
VECTORS_SQL = ("CREATE TABLE IF NOT EXISTS memory_vectors (kind TEXT NOT NULL, ref_id INTEGER NOT NULL, "
               "model TEXT NOT NULL, vec BLOB NOT NULL, PRIMARY KEY (kind, ref_id))")
KINDS = ("memory", "chat_note", "chunk")


@dataclass
class Hit:
    kind: str           # memory / chat_note / chunk
    ref_id: int
    text: str           # what the model reads (for a passage: the larger part around the match)
    source: str
    project_id: int
    score: float


def _terms(text: str) -> list[str]:
    words = [w for w in re.findall(r"\w+", (text or "").lower()) if len(w) > 1 and w not in STOPWORDS]
    return list(dict.fromkeys(words))[:12]


def _allowed(store, kind: str, ref_id: int, project_id: int | None, hidden: set, include_private: bool) -> bool:
    if hidden and kind != "chunk" and store._chat_of(kind, ref_id) in hidden:
        return False
    if project_id is not None and store.project_of(kind, ref_id) not in (0, int(project_id)):
        return False
    if kind == "chunk":
        rows = store._rows("SELECT d.private, d.key FROM chunks c JOIN documents d ON d.id = c.doc_id WHERE c.id = ?",
                           (ref_id,))
        if not rows or (rows[0]["private"] and not include_private):
            return False
        key = rows[0]["key"] or ""
        if key.startswith("chat:") and hidden:
            try:
                if int(key.split(":")[1]) in hidden:
                    return False
            except (IndexError, ValueError):
                pass
    return True


def _word_ranks(store, query: str) -> list[tuple[str, int]]:
    terms = _terms(query)
    if not terms:
        return []
    match = " OR ".join(f'"{t}"*' for t in terms)
    try:
        rows = store._rows("SELECT kind, ref_id, bm25(search_index) AS rank FROM search_index "
                           f"WHERE search_index MATCH ? AND kind IN ({','.join('?' for _ in KINDS)}) "
                           "ORDER BY rank LIMIT ?", (match, *KINDS, WORD_POOL * 2))
    except sqlite3.OperationalError:
        return []
    scored = [(-float(r["rank"]) * KIND_WEIGHT.get(r["kind"], 1.0), r["kind"], int(r["ref_id"])) for r in rows]
    scored.sort(reverse=True)
    return [(k, i) for _, k, i in scored[:WORD_POOL]]


def _vec(blob: bytes) -> array:
    v = array("f")
    v.frombytes(blob)
    return v


def _cos(a, b) -> float:
    if len(a) != len(b):
        return 0.0
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(x * x for x in b)) or 1.0
    return sum(x * y for x, y in zip(a, b)) / (na * nb)


def meaning_ready(store) -> bool:
    return getattr(store, "embedder", None) is not None


def embed_missing(store, limit: int = EMBED_AT_ONCE) -> int:
    """Give saved facts and chat notes a vector (chunks get theirs when saved). Returns how many were added."""
    embedder = getattr(store, "embedder", None)
    if embedder is None:
        return 0
    with store._lock:
        store._db.execute(VECTORS_SQL)
        store._db.commit()
    todo = []
    for kind, table in (("memory", "memories"), ("chat_note", "chat_notes")):
        todo += [(kind, int(r["id"]), r["text"]) for r in store._rows(
            f"SELECT t.id, t.text FROM {table} t LEFT JOIN memory_vectors v ON v.kind = ? AND v.ref_id = t.id "
            "AND v.model = ? WHERE v.ref_id IS NULL LIMIT ?", (kind, embedder.model, limit))]
    todo = todo[:limit]
    if not todo:
        return 0
    try:
        vectors = embedder.embed([t for _, _, t in todo])
    except Exception:                    # noqa: BLE001 - the model is resting or missing: words only this time
        return 0
    with store._lock:
        for (kind, rid, _), vec in zip(todo, vectors):
            store._db.execute("INSERT OR REPLACE INTO memory_vectors (kind, ref_id, model, vec) VALUES (?, ?, ?, ?)",
                              (kind, rid, embedder.model, array("f", vec).tobytes()))
        store._db.commit()
    return len(todo)


def _signature(store, model: str) -> tuple:
    try:
        m = tuple(store._rows("SELECT COUNT(*), COALESCE(MAX(rowid), 0) FROM memory_vectors WHERE model = ?",
                              (model,))[0])
    except sqlite3.OperationalError:
        m = (0, 0)
    c = tuple(store._rows("SELECT COUNT(*), COALESCE(MAX(rowid), 0) FROM chunk_vectors WHERE model = ?", (model,))[0])
    return (model, m, c)


def _all_vectors(store, model: str) -> dict:
    """Every vector for this model, kept in memory between searches and read again only when vectors were added or
    removed (reading them all for each search was slow with a big file index on the 8 GB laptop)."""
    sig = _signature(store, model)
    cached = getattr(store, "_m8_vectors", None)
    if cached is not None and cached[0] == sig:
        return cached[1]
    vecs: dict[tuple[str, int], array] = {}
    try:
        for r in store._rows("SELECT kind, ref_id, vec FROM memory_vectors WHERE model = ?", (model,)):
            vecs[(r["kind"], int(r["ref_id"]))] = _vec(r["vec"])
    except sqlite3.OperationalError:
        pass
    for r in store._rows("SELECT v.chunk_id, v.vec FROM chunk_vectors v JOIN chunks c ON c.id = v.chunk_id "
                         "WHERE v.model = ? AND c.parent_id IS NOT NULL", (model,)):
        vecs[("chunk", int(r["chunk_id"]))] = _vec(r["vec"])
    store._m8_vectors = (sig, vecs)
    return vecs


def _meaning_ranks(store, query: str) -> tuple[list[tuple[str, int]], dict]:
    embedder = getattr(store, "embedder", None)
    if embedder is None:
        return [], {}
    embed_missing(store)
    try:
        q = embedder.embed([query])[0]
    except Exception:                    # noqa: BLE001
        return [], {}
    vecs = _all_vectors(store, embedder.model)
    scored = sorted(((_cos(q, v), key) for key, v in vecs.items()), reverse=True)
    return [key for sim, key in scored[:MEANING_POOL] if sim > MIN_SIMILARITY], vecs


def _text(store, kind: str, ref_id: int) -> tuple[str, str, str] | None:
    """(text for the model, text that matched, source)"""
    if kind == "chunk":
        rows = store._rows("SELECT c.text, p.text AS ptext, d.title FROM chunks c LEFT JOIN chunks p ON p.id = c.parent_id "
                           "JOIN documents d ON d.id = c.doc_id WHERE c.id = ?", (ref_id,))
        if not rows:
            return None
        return rows[0]["ptext"] or rows[0]["text"], rows[0]["text"], rows[0]["title"] or ""
    found = store._lookup(kind, ref_id)
    return (found[0], found[0], found[1]) if found else None


def _similar(a: str, b: str) -> float:
    wa, wb = set(_terms(a)), set(_terms(b))
    if not wa or not wb:
        return 1.0 if a.strip() == b.strip() else 0.0
    return len(wa & wb) / len(wa | wb)


def search(store, query: str, limit: int = 8, project_id: int | None = None, include_private: bool = False,
           kinds: tuple[str, ...] = KINDS) -> list[Hit]:
    """Best memory for a request: facts, chat notes and passages in one list, best first, no near-copies."""
    hidden = set(store.hidden_chats() or ())
    lists = [_word_ranks(store, query)]
    meaning, vecs = _meaning_ranks(store, query)
    lists.append(meaning)
    fused: dict[tuple[str, int], float] = {}
    for ranks in lists:
        for rank, key in enumerate(ranks):
            if key[0] in kinds:
                fused[key] = fused.get(key, 0.0) + 1.0 / (RRF_K + rank + 1)
    picked: list[Hit] = []
    picked_match: list[str] = []
    picked_keys: list[tuple[str, int]] = []
    for key, score in sorted(fused.items(), key=lambda kv: kv[1], reverse=True):
        kind, ref_id = key
        if not _allowed(store, kind, ref_id, project_id, hidden, include_private):
            continue
        found = _text(store, kind, ref_id)
        if found is None:
            continue
        text, match, source = found
        near_copy = False
        for other_key, other in zip(picked_keys, picked_match):
            if key in vecs and other_key in vecs:
                near_copy = _cos(vecs[key], vecs[other_key]) > 0.95
            else:
                near_copy = _similar(match, other) >= SAME
            if near_copy or (kind == "chunk" and any(h.text == text for h in picked)):
                near_copy = True
                break
        if near_copy:
            continue
        picked.append(Hit(kind, ref_id, text, source, store.project_of(kind, ref_id), score))
        picked_match.append(match)
        picked_keys.append(key)
        if len(picked) >= limit:
            break
    return picked


def build_context(hits: list[Hit], budget: int, piece: int = 600) -> list[Hit]:
    """The best pieces that fit `budget` characters in all (each cut to `piece`). Never over the budget."""
    out, used = [], 0
    for h in hits:
        text = h.text[:piece]
        if used + len(text) > budget:
            room = budget - used
            if room < 80:                # too small a piece to be useful: stop here
                break
            text = text[:room]
        out.append(Hit(h.kind, h.ref_id, text, h.source, h.project_id, h.score))
        used += len(text)
        if used >= budget:
            break
    return out


def _project_names(store) -> dict[int, str]:
    try:
        rows = store._rows("SELECT id, name FROM projects")
        return {0: "General", **{int(r["id"]): r["name"] for r in rows}}
    except sqlite3.OperationalError:
        return {0: "General"}


def search_everywhere(store, query: str, limit: int = 8, project_id: int | None = None,
                      include_private: bool = False, settings=None, storage=None) -> list[dict]:
    """M8 8.7: one search over memory, M4 repo knowledge and (on the laptop only) M6 Cloudroom storage.
    Every hit carries `origin` and plain `where` saying where it came from."""
    from prometheus.repos import knowledge

    q = (query or "").strip()
    if not q:
        return []
    pnames = _project_names(store)
    results: list[dict] = []

    # 1. Memory layers (facts, notes, saved pages/files; excludes repo:* to avoid duplicating section 2)
    for h in search(store, q, limit=limit * 2, project_id=project_id, include_private=include_private):
        if h.kind == "chunk" and store._rows("SELECT 1 FROM documents d JOIN chunks c ON c.doc_id = d.id "
                                           "WHERE c.id = ? AND d.key LIKE 'repo:%'", (h.ref_id,)):
            continue
        pname = pnames.get(h.project_id, "General")
        results.append({
            "origin": "memory",
            "kind": h.kind,
            "where": f"Memory · {pname}",
            "text": h.text,
            "source": h.source,
            "title": h.source or h.kind,
            "project_id": h.project_id,
            "score": h.score,
        })

    # 2. M4 repo knowledge
    for rk in knowledge.search(store, q, limit=limit):
        results.append({
            "origin": "repo",
            "kind": "repo_note",
            "where": f"Repo knowledge · {rk['repo']} ({rk['source']})",
            "text": rk["passage"],
            "source": rk["source"],
            "title": rk["title"],
            "project_id": 0,
            "score": 0.015,
        })

    # 3. M6 Cloudroom storage — laptop ONLY, never opened on the cloud copy
    if getattr(settings, "role", "laptop") == "laptop":
        from prometheus import cloudroom_storage

        if storage is not None or cloudroom_storage.enabled(settings):
            try:
                cr = storage or cloudroom_storage.Storage(store, cloudroom_storage.outbox_dir())
                import json

                raw = cr.open_item("knowledge", cloudroom_storage.KNOWLEDGE)
                notes = (json.loads(raw.decode("utf-8")) or {}).get("notes") or []
                terms = _terms(q)
                for note in notes:
                    hay = f"{note.get('title', '')} {note.get('source', '')} {note.get('text', '')}".lower()
                    if terms and any(t in hay for t in terms):
                        results.append({
                            "origin": "cloudroom",
                            "kind": "cloudroom_knowledge",
                            "where": f"Cloudroom storage · {note.get('title', cloudroom_storage.KNOWLEDGE)}",
                            "text": " ".join(str(note.get("text") or "").split())[:400],
                            "source": str(note.get("source") or ""),
                            "title": str(note.get("title") or cloudroom_storage.KNOWLEDGE),
                            "project_id": 0,
                            "score": 0.014,
                        })
            except Exception:          # noqa: BLE001 - offline, unconfigured, or backup code not set up: skip gracefully
                pass

    results.sort(key=lambda r: r["score"], reverse=True)
    deduped, seen_norm = [], set()
    for r in results:
        sig = " ".join(_terms(r["text"])[:8]) or r["text"][:60].lower()
        if sig in seen_norm:
            continue
        seen_norm.add(sig)
        deduped.append(r)
        if len(deduped) >= limit:
            break
    return deduped
