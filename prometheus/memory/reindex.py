"""M8 8.5: `prometheus memory reindex`: after the meaning model changes, give every saved chunk, fact and chat note a
vector from the new model, then remove the old model's vectors.

It works in small batches, says how far it got, and can be stopped (the Stop button or Ctrl+C): a stopped run keeps
everything done so far and the old vectors, so search still works and the next run carries on where it left off.
"""
from __future__ import annotations

from array import array
import threading
import time
from typing import Callable

BATCH = 32
_START_LOCK = threading.Lock()


def _todo(store, model: str) -> list[tuple[str, int, str]]:
    from prometheus.memory.search import VECTORS_SQL

    with store._lock:
        store._db.execute(VECTORS_SQL)
        store._db.commit()
    items = [("chunk", int(r["id"]), r["text"]) for r in store._rows(
        "SELECT c.id, c.text FROM chunks c LEFT JOIN chunk_vectors v ON v.chunk_id = c.id "
        "WHERE c.parent_id IS NOT NULL AND (v.chunk_id IS NULL OR v.model != ?) ORDER BY c.id", (model,))]
    for kind, table in (("memory", "memories"), ("chat_note", "chat_notes")):
        items += [(kind, int(r["id"]), r["text"]) for r in store._rows(
            f"SELECT t.id, t.text FROM {table} t LEFT JOIN memory_vectors v ON v.kind = ? AND v.ref_id = t.id "
            "WHERE v.ref_id IS NULL OR v.model != ? ORDER BY t.id", (kind, model))]
    return items


def run(store, progress: Callable[[int, int], None] | None = None,
        should_stop: Callable[[], bool] | None = None) -> dict:
    """{"done", "total", "stopped", "message"}. Never fakes progress: `done` counts vectors really saved."""
    embedder = getattr(store, "embedder", None)
    if embedder is None:
        return {"done": 0, "total": 0, "stopped": False,
                "message": "No meaning model is set up, so there is nothing to re-index. Word search still works."}
    model = embedder.model
    todo = _todo(store, model)
    total, done = len(todo), 0
    if progress:
        progress(0, total)
    for i in range(0, total, BATCH):
        if should_stop and should_stop():
            return {"done": done, "total": total, "stopped": True,
                    "message": f"Stopped after {done} of {total}. Run it again to carry on."}
        batch = todo[i:i + BATCH]
        try:
            vectors = embedder.embed([t for _, _, t in batch])
        except Exception as exc:          # noqa: BLE001 - the model failed to load or run: say so, keep what's done
            return {"done": done, "total": total, "stopped": True,
                    "message": f"The meaning model stopped working after {done} of {total} ({type(exc).__name__})."}
        with store._lock:
            for (kind, rid, _), vec in zip(batch, vectors):
                blob = array("f", vec).tobytes()
                if kind == "chunk":
                    store._db.execute("INSERT OR REPLACE INTO chunk_vectors (chunk_id, model, vec) VALUES (?, ?, ?)",
                                      (rid, model, blob))
                else:
                    store._db.execute("INSERT OR REPLACE INTO memory_vectors (kind, ref_id, model, vec) "
                                      "VALUES (?, ?, ?, ?)", (kind, rid, model, blob))
            store._db.commit()
        done += len(batch)
        if progress:
            progress(done, total)
    with store._lock:                     # everything has a new vector: the old model's ones are no longer needed
        store._db.execute("DELETE FROM chunk_vectors WHERE model != ?", (model,))
        store._db.execute("DELETE FROM memory_vectors WHERE model != ?", (model,))
        store._db.commit()
    store.__dict__.pop("_m8_vectors", None)
    return {"done": done, "total": total, "stopped": False,
            "message": f"Re-indexed {done} piece(s) with {model}." if done else f"Everything already uses {model}."}


def start(services):
    """Start a re-index as a job (M5): shown on the Tasks page with its progress; its Stop button and STOP ALL end it
    after the batch in hand (what is done is kept). Only one at a time. Returns the job, or None when one runs."""
    from prometheus.jobs.runner import current_job_id
    from prometheus.jobs.states import CANCELLED, PAUSED, PENDING, RUNNING
    from prometheus.runtime import start_job

    jobs = services.jobs

    def work() -> None:
        jid = current_job_id()

        def stop() -> bool:
            while True:
                if getattr(services.killswitch, "is_set", False):
                    return True
                job = jobs.get_job(jid) if jid else None
                if job is None or job.state == CANCELLED:
                    return True
                if job.state != PAUSED:
                    return False
                time.sleep(0.1)

        def progress(done: int, total: int) -> None:
            if jid:
                jobs.update_job(jid, progress=f"{done} of {total} pieces")

        res = run(services.store, progress, stop)
        if jid:
            jobs.update_job(jid, progress=res["message"])
        services.store.audit("memory", "reindex", {"done": res["done"], "total": res["total"],
                                                   "stopped": res["stopped"]})

    with _START_LOCK:
        if any(j.state in (PENDING, RUNNING, PAUSED) for j in jobs.list_jobs(kind="memory_reindex")):
            return None
        return start_job("memory_reindex", "Re-index memory for meaning search", work, name="prometheus-memory-reindex")
