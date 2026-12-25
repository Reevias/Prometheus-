"""M10 audit: a spoken yes may only open a page on a known site, never a file or an unknown site (audio can name them)."""
from __future__ import annotations

from prometheus.voice.act import SpokenGate


class _Item:
    def __init__(self, payload):
        self.payload = payload


class _Store:
    def __init__(self, payload):
        self.payload = payload

    def approval(self, _id):
        return _Item(self.payload)


class _S:
    killswitch = None

    class settings:
        paused = False

    def __init__(self, payload):
        self.store = _Store(payload)


def _offer(kind, payload):
    return SpokenGate(_S(payload)).offer(1, kind, 1, "q")


def test_known_sites_can_be_opened_by_a_spoken_yes():
    assert _offer("open_link", {"url": "https://www.youtube.com/watch?v=x"}) is True
    assert _offer("open_link", {"url": "https://github.com/a/b"}) is True


def test_unknown_sites_lookalikes_and_plain_http_wait_for_the_screen():
    for url in ("https://evil.example/", "https://youtube.com.evil.example/", "http://youtube.com/", "https://notyoutube.com/", "", "javascript:1"):
        assert _offer("open_link", {"url": url}) is False, url


def test_a_file_can_never_be_opened_by_a_spoken_yes():
    assert _offer("open_local", {"path": "C:/x.pdf"}) is False
