"""M8: the built-in meaning model for memory search (fastembed: ONNX, on the CPU, no Ollama needed).

- Only small models from KNOWN (8.0's candidates) are used; the choice between them comes from the laptop's speed and
  RAM numbers (docs/m8/M8_PLAN.md, 8.0).
- Loaded the first time it is needed and released after a while unused, so the 8 GB laptop gets its RAM back.
- The text never leaves the laptop; only the model files are downloaded once (kept in the data folder).
- Without the fastembed package it raises EmbedderUnavailable and search uses words only.
"""
from __future__ import annotations

import threading

PREFIX = "fastembed:"
KNOWN = ("BAAI/bge-small-en-v1.5", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
         "intfloat/multilingual-e5-small")
IDLE_SECONDS = 600
BATCH = 16


class EmbedderUnavailable(RuntimeError):
    """The meaning model can't run here (package missing or the model couldn't load)."""


def _bare(name: str) -> str:
    return (name or "").strip()[len(PREFIX):] if (name or "").strip().startswith(PREFIX) else (name or "").strip()


def is_fastembed(name: str) -> bool:
    return bool(name) and _bare(name) in KNOWN


def _cache_dir() -> str:
    from prometheus.config import data_dir

    return str(data_dir() / "models" / "memory")


class FastEmbedder:
    def __init__(self, name: str, idle_seconds: float = IDLE_SECONDS):
        bare = _bare(name)
        if bare not in KNOWN:
            raise ValueError(f"Not one of the small built-in models: {bare!r}")
        self.model = name.strip()
        self._bare = bare
        self._idle = idle_seconds
        self._lock = threading.Lock()
        self._impl = None
        self._timer = None

    @property
    def loaded(self) -> bool:
        return self._impl is not None

    def _load(self):
        if self._impl is None:
            try:
                from fastembed import TextEmbedding
            except Exception as e:       # noqa: BLE001 - not installed (or broken): words only
                raise EmbedderUnavailable("The built-in meaning model needs the fastembed package.") from e
            try:
                self._impl = TextEmbedding(self._bare, cache_dir=_cache_dir())
            except Exception as e:       # noqa: BLE001 - no internet for the first download, disk full...
                raise EmbedderUnavailable(f"The meaning model couldn't load ({type(e).__name__}).") from e
        return self._impl

    def _used(self) -> None:
        if not self._idle:
            return
        if self._timer is not None:
            self._timer.cancel()
        self._timer = threading.Timer(self._idle, self.release)
        self._timer.daemon = True
        self._timer.start()

    def release(self) -> None:
        import gc

        with self._lock:
            self._impl = None
        gc.collect()

    def embed(self, texts: list[str]) -> list[list[float]]:
        with self._lock:
            impl = self._load()
            out = [list(map(float, v.tolist())) for v in impl.embed(list(texts), batch_size=BATCH)]
        self._used()
        return out


def pick(name: str, ollama_url: str):
    """The memory embedder for a model name: a built-in fastembed model, a local Ollama model, or None (words only).
    Never one that would send text off the laptop."""
    if not name:
        return None
    if is_fastembed(name):
        return FastEmbedder(name)
    try:
        from prometheus.models.ollama import OllamaEmbedder

        return OllamaEmbedder(name, ollama_url)
    except ValueError:                   # not a local Ollama: never send file text elsewhere to embed it
        return None
