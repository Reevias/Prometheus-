"""Searches the web, reads a few pages and writes a sourced summary."""
from __future__ import annotations

from typing import Callable

import httpx

from prometheus.safety.web import shared_client

from prometheus.agents.base import UNTRUSTED_RULE, Agent, AgentContext, StepResult, register, untrusted
from prometheus.safety.web import UnsafeURL, check_url, fetch_text

PAGE_CHARS = 6000


def ddg_search(query: str, n: int) -> list[dict]:
    from ddgs import DDGS

    return [{"title": r.get("title", ""), "url": r.get("href", "")} for r in DDGS().text(query, max_results=n)]


@register
class Research(Agent):
    name = "research"
    description = "Searches the web and summarises what it finds, with sources. Inputs: query, max_sources (default 3)."
    tools = {"web_search", "web_fetch", "call_model"}
    accepts_private = False

    def __init__(self, search: Callable[[str, int], list[dict]] | None = None, http: httpx.Client | None = None):
        self.search = search or ddg_search
        self.http = http or shared_client(headers={"User-Agent": "Prometheus/0.1 (personal assistant)"})

    def _wikipedia_backup(self, query: str, n: int, ctx: AgentContext) -> list[tuple[str, str]]:
        from prometheus.agents.wikipedia import WikipediaError, best_part, wiki_articles

        try:
            articles = wiki_articles(query, min(n, 2), self.http)
        except WikipediaError:
            return []
        return [(url, best_part(ctx, title, url, text, query, PAGE_CHARS)) for title, url, text in articles]

    def run(self, goal: str, inputs: dict, ctx: AgentContext) -> StepResult:
        for tool in ("web_search", "web_fetch", "call_model"):
            ctx.use(self.name, tool)
        query = str(inputs.get("query") or goal)
        max_sources = max(1, min(int(inputs.get("max_sources", 3)), 6))
        try:
            results = self.search(query, max_sources * 2)
        except Exception:
            results = []          # search engine down or rate-limited: Wikipedia below still gives an answer
        # The owner's choices on the Research page: sites never to use, and their own pinned sources
        excluded = {d.lower() for d in (ctx.store.kv_get("research_excluded", []) or []) if isinstance(d, str)}
        results = [r for r in results if site_of(r.get("url", "")) not in excluded]
        pages = pinned_pages(ctx, query)
        pinned = len(pages)
        for r in results:
            if len(pages) >= max_sources + pinned:
                break
            ctx.killswitch.check()
            url = r.get("url", "")
            try:
                check_url(url)
                text = fetch_text(url, self.http)
            except (UnsafeURL, httpx.HTTPError):
                continue
            if text:
                # Keep the whole page in memory as chunks; send only the parts that answer the question.
                doc_id = ctx.store.add_document(f"web:{url}", r.get("title") or url, url, text, private=False)
                if len(text) > PAGE_CHARS:
                    text = ctx.store.best_passages(doc_id, query, PAGE_CHARS)
                pages.append((url, text[:PAGE_CHARS]))
        if not pages:
            pages = self._wikipedia_backup(query, max_sources, ctx)
        if not pages:
            return StepResult("failed", f"No readable web pages found for: {query}")
        blocks = "\n\n".join(f"[{i}] " + untrusted(text, url) for i, (url, text) in enumerate(pages, 1))
        prompt = (f"Question: {query}\n\nSources:\n{blocks}\n\n"
                  "Answer the question using only these sources. Cite them as [1], [2].")
        reply = ctx.router.complete("research", [{"role": "user", "content": prompt}],
                                    "You are a careful researcher. " + UNTRUSTED_RULE + ctx.guidance(),
                                    max_tokens=1500)
        sources = [url for url, _ in pages]
        summary = reply.text.strip() + "\n\nSources:\n" + "\n".join(f"[{i}] {u}" for i, u in enumerate(sources, 1))
        ctx.store.add_agent_note(ctx.task_id, self.name, summary[:2000])
        return StepResult("done", summary, {"sources": sources})


def site_of(url: str) -> str:
    """'https://www.bbc.co.uk/news/x' → 'bbc.co.uk'."""
    from urllib.parse import urlparse

    try:
        host = (urlparse(url).hostname or "").lower()
    except ValueError:
        return ""
    return host[4:] if host.startswith("www.") else host


def pinned_ids(ctx: AgentContext) -> list[int]:
    return [int(i) for i in (ctx.store.kv_get("research_pinned", []) or []) if str(i).isdigit()][:3]


def pinned_pages(ctx: AgentContext, query: str) -> list[tuple[str, str]]:
    """The owner's pinned sources: the parts of each that best answer this question (at most three sources)."""
    out = []
    for doc_id in pinned_ids(ctx):
        rows = ctx.store._rows("SELECT source FROM documents WHERE id = ? AND private = 0", (doc_id,))
        if not rows:
            continue
        text = ctx.store.best_passages(doc_id, query, PAGE_CHARS)
        if text.strip():
            out.append((rows[0]["source"], text[:PAGE_CHARS]))
    return out
