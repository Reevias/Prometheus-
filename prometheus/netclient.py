"""Web clients that share one certificate store.

Every httpx.Client() loads the computer's certificates again. Prometheus makes one per AI provider at start-up (about
20), which cost time and memory for the same list each time. This loads it once and hands it to all of them; the
checking of certificates is exactly the same as before.
"""
from __future__ import annotations

import ssl
from functools import lru_cache

import httpx


@lru_cache(maxsize=1)
def ssl_context() -> ssl.SSLContext:
    return httpx.create_ssl_context()


def client(**kwargs) -> httpx.Client:
    kwargs.setdefault("verify", ssl_context())
    return httpx.Client(**kwargs)
