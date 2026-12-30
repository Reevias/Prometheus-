"""M9 (laptop, 23 Dec 2026): a slow git must never stop Prometheus from starting."""
from __future__ import annotations

import subprocess

from prometheus.selfedit import prompts


def test_a_git_timeout_on_first_start_does_not_crash_the_prompt_store(tmp_path, monkeypatch):
    def slow(*a, **k):
        raise subprocess.TimeoutExpired(a[0], 30)

    monkeypatch.setattr(prompts.subprocess, "run", slow)
    store = prompts.PromptStore(tmp_path / "prompts")
    assert store._git_ok is False
    assert store.get("planner")           # the prompts themselves still work
