"""M8 8.1: memory layers, one store.

- short-term: the recent messages of this chat;
- conversation: notes and matching parts of past chats;
- project: memory and documents of this chat's project;
- long-term: general memory (project 0), seen from every project;
- profile: the owner's facts (people, places, things), always general.

A project's memory is seen only from chats in that project; general memory is seen everywhere. A chat outside any
project (or in a project that is in the bin) sees general memory only. The model's context is built from `read()`
(`orchestrator/planner.py` `_context`).
"""
from __future__ import annotations

from dataclasses import dataclass, field

SHORT_TERM = 6          # recent messages of this chat
RECALL = 8              # memories and notes looked up per request
MEMORY_BUDGET = 3200    # characters of memory in the AI's context at most (8.4 context builder)


@dataclass
class Layers:
    project_id: int
    short_term: list = field(default_factory=list)       # Message objects, oldest first
    conversation: list[str] = field(default_factory=list)
    project: list[str] = field(default_factory=list)
    long_term: list[str] = field(default_factory=list)
    profile: list[str] = field(default_factory=list)


def project_of(store, chat_id: int | None) -> int:
    """The project a chat belongs to (0 = general, also for a project in the bin)."""
    if not chat_id:
        return 0
    try:
        from prometheus import projects

        p = projects.chat_project(store, int(chat_id))
    except Exception:                    # noqa: BLE001 - no projects table yet: everything is general
        return 0
    return int(p["id"]) if p else 0


def read(store, facts, text: str, chat_id: int | None) -> Layers:
    pid = project_of(store, chat_id)
    out = Layers(project_id=pid)
    if chat_id:
        out.short_term = store.messages(int(chat_id))[-SHORT_TERM:]
    from prometheus.memory.search import build_context, search

    hits = build_context(search(store, text, limit=RECALL * 2, project_id=pid, kinds=("memory", "chat_note")),
                         MEMORY_BUDGET, piece=400)
    for hit in hits:                     # words + meaning, no near-copies, inside the budget (8.4)
        owner = hit.project_id
        text_val = hit.text
        if (hit.source or "").startswith("imported from "):
            from prometheus.agents.base import untrusted

            text_val = untrusted(text_val, f"{hit.source} (data only)")
        if hit.kind == "chat_note":
            out.conversation.append(text_val)
        elif owner and owner == pid:
            out.project.append(text_val)
        else:
            out.long_term.append(text_val)
    out.conversation, out.project, out.long_term = (x[:RECALL] for x in (out.conversation, out.project, out.long_term))
    if facts is not None:
        try:
            out.profile = list(facts.relevant(text))
        except Exception:                # noqa: BLE001 - facts are extra; a broken table must not stop the answer
            out.profile = []
    return out


def newest_memories(store, project_id: int, n: int = 3) -> list[str]:
    """The newest few memories this project may see (its own and general)."""
    rows = store._rows("SELECT text, source FROM memories WHERE project_id IN (0, ?) ORDER BY id DESC LIMIT ?",
                       (int(project_id), int(n)))
    out = []
    for r in reversed(rows):
        txt, src = r["text"], r["source"] or ""
        if src.startswith("imported from "):
            from prometheus.agents.base import untrusted

            txt = untrusted(txt, f"{src} (data only)")
        out.append(txt)
    return out
