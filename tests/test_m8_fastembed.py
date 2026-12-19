"""M8 8.4/8.0: the built-in meaning model (fastembed, ONNX on the CPU) as the memory embedder, without Ollama.
Uses a stand-in fastembed module: the real model is measured on the laptop (8.0 item 2)."""
import sys
import types

import pytest

from prometheus.models import fastembed_embedder as fe


class FakeTextEmbedding:
    loads = 0

    def __init__(self, model_name, cache_dir=None, **kw):
        FakeTextEmbedding.loads += 1
        self.model_name, self.cache_dir = model_name, cache_dir

    def embed(self, texts, batch_size=None):
        for t in texts:
            yield types.SimpleNamespace(tolist=lambda t=t: [float(len(t)), 1.0])


@pytest.fixture
def fake_fastembed(monkeypatch, tmp_path):
    mod = types.ModuleType("fastembed")
    mod.TextEmbedding = FakeTextEmbedding
    monkeypatch.setitem(sys.modules, "fastembed", mod)
    monkeypatch.setattr(fe, "_cache_dir", lambda: str(tmp_path / "models"))
    FakeTextEmbedding.loads = 0
    return mod


def test_is_a_fastembed_model():
    assert fe.is_fastembed("fastembed:BAAI/bge-small-en-v1.5")
    assert fe.is_fastembed("BAAI/bge-small-en-v1.5")
    assert not fe.is_fastembed("embeddinggemma-2:270m")
    assert not fe.is_fastembed("")


def test_loads_once_on_first_use_and_embeds(fake_fastembed):
    emb = fe.FastEmbedder("fastembed:BAAI/bge-small-en-v1.5", idle_seconds=0)
    assert FakeTextEmbedding.loads == 0                 # nothing loaded at start: RAM matters on the 8 GB laptop
    assert emb.embed(["ab", "abcd"]) == [[2.0, 1.0], [4.0, 1.0]]
    emb.embed(["x"])
    assert FakeTextEmbedding.loads == 1
    assert emb.model == "fastembed:BAAI/bge-small-en-v1.5"


def test_releases_the_model_when_idle(fake_fastembed):
    emb = fe.FastEmbedder("BAAI/bge-small-en-v1.5", idle_seconds=0)
    emb.embed(["x"])
    emb.release()
    assert emb.loaded is False
    emb.embed(["y"])
    assert FakeTextEmbedding.loads == 2


def test_without_fastembed_installed_it_says_so_and_search_falls_back_to_words(monkeypatch, tmp_path):
    from prometheus.memory import search
    from prometheus.memory.store import Store

    monkeypatch.setitem(sys.modules, "fastembed", None)        # import fails
    emb = fe.FastEmbedder("BAAI/bge-small-en-v1.5")
    with pytest.raises(fe.EmbedderUnavailable):
        emb.embed(["x"])
    s = Store(tmp_path / "m.db")
    s.add_memory("Sam's bike is blue")
    s.embedder = emb
    assert search.search(s, "bike")[0].text == "Sam's bike is blue"


def test_the_app_picks_the_embedder_from_the_model_name(fake_fastembed):
    from prometheus.models.ollama import OllamaEmbedder

    assert isinstance(fe.pick("fastembed:BAAI/bge-small-en-v1.5", "http://127.0.0.1:11434"), fe.FastEmbedder)
    assert isinstance(fe.pick("embeddinggemma-2:270m", "http://127.0.0.1:11434"), OllamaEmbedder)
    assert fe.pick("", "http://127.0.0.1:11434") is None
    assert fe.pick("embeddinggemma-2:270m", "https://example.com") is None     # never send text off the laptop


def test_only_known_small_models_are_used():
    with pytest.raises(ValueError):
        fe.FastEmbedder("fastembed:some/unknown-huge-model")


def test_default_embed_model_and_ollama_in_advanced(app_client, fake_fastembed):
    from prometheus.config import Settings
    from prometheus.models.ollama import OllamaEmbedder
    from tests.conftest import login

    assert Settings().embed_model == "fastembed:BAAI/bge-small-en-v1.5"
    client, services = app_client()
    token = login(client)
    html = client.get("/settings").text
    assert 'name="embed_model"' in html and "Ollama" in html
    resp = client.post("/settings", data={"embed_model": "mxbai-embed-large"},
                       headers={"X-CSRF-Token": token})
    assert resp.status_code == 200
    assert services.settings.embed_model == "mxbai-embed-large"
    assert isinstance(services.store.embedder, OllamaEmbedder)
