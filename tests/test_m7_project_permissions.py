"""M7 7.1: per-project tool rules (allowed / asks / off), enforced at the one check point, never looser than the
global rule. Tests first: they fail until safety/permissions.py, agents/base.py and the project page are changed."""
from __future__ import annotations

import dataclasses
import json
import re
import time
from pathlib import Path

import pytest

from prometheus import projects as pj
from prometheus.agents.base import REGISTRY, Agent, AgentContext, StepResult
from prometheus.safety.permissions import (ALLOW_TOOLS, ASK_TOOLS, MODES, PROJECT_TOOLS, Decision, ProjectRules)


def make_project(store, name="A") -> int:
    """A project row without touching any folder (the folder rules have their own tests)."""
    pj.ready(store)
    return store._write("INSERT INTO projects (name, folder, about, created) VALUES (?, ?, '', ?)",
                        (name, f"/nowhere/{name}", time.time()))


def put_in(ctx: AgentContext, project_id: int) -> None:
    pj.set_chat_project(ctx.store, ctx.chat_id(), project_id)


class Probe(Agent):
    """Does one allowed thing when it gets past the check point."""
    name = "probe"
    description = "test probe"
    tools = {"read_files", "web_fetch", "clone_repo"}
    ran: list = []

    def run(self, goal, inputs, ctx):
        ctx.use(self.name, str(inputs.get("tool") or "read_files"))
        Probe.ran.append(goal)
        return StepResult("done", "did it")


@pytest.fixture
def ctx(make_ctx):
    c = make_ctx()
    c.permissions.agent_tools["probe"] = set(Probe.tools)
    Probe.ran = []
    return c


def audited(ctx, action):
    return [e for e in ctx.store.audit_log(500) if e["action"] == action]


# -- the rules store -----------------------------------------------------------------------------------------------------
def test_a_new_project_starts_with_todays_rules(ctx):
    pid = make_project(ctx.store)
    rules = ProjectRules(ctx.store)
    assert rules.explicit(pid) == {}                                  # nothing set: today's rules apply
    shown = {r["tool"]: r for r in rules.listing(pid)}
    assert set(shown) == set(PROJECT_TOOLS)
    assert shown["read_files"]["mode"] == "allow" and shown["clone_repo"]["mode"] == "ask"
    assert all(set(r["choices"]) <= set(MODES) for r in shown.values())


def test_a_project_rule_can_only_make_a_tool_stricter(ctx):
    pid = make_project(ctx.store)
    rules = ProjectRules(ctx.store)
    rules.set(pid, "clone_repo", "allow")                             # looser than the global "asks": ignored
    assert rules.effective(pid, "clone_repo") == "ask"
    assert ctx.permissions.check("probe", "clone_repo", project_mode=rules.mode(pid, "clone_repo")) is Decision.ASK
    rules.set(pid, "read_files", "ask")
    assert ctx.permissions.check("probe", "read_files", project_mode="ask") is Decision.ASK
    rules.set(pid, "web_fetch", "off")
    assert ctx.permissions.check("probe", "web_fetch", project_mode="off") is Decision.DENY
    assert ctx.permissions.check("probe", "web_fetch", project_mode=None) is Decision.ALLOW   # no rule: unchanged


def test_only_known_tools_and_modes_are_stored(ctx):
    pid = make_project(ctx.store)
    rules = ProjectRules(ctx.store)
    with pytest.raises(ValueError):
        rules.set(pid, "format_the_disk", "off")
    with pytest.raises(ValueError):
        rules.set(pid, "read_files", "sometimes")
    rules.set(pid, "read_files", "off")
    rules.set(pid, "read_files", "default")                           # "default" puts it back to today's rule
    assert rules.explicit(pid) == {}


def test_every_tool_an_agent_uses_has_a_global_rule_or_is_listed(ctx):
    """A tool an owner can't see on the project page can't be turned off, so the list must cover all of them."""
    used = set()
    for cls in REGISTRY.values():
        used |= set(getattr(cls, "tools", ()))
    assert used - ALLOW_TOOLS - ASK_TOOLS <= set(PROJECT_TOOLS), used - set(PROJECT_TOOLS)
    assert (ALLOW_TOOLS | ASK_TOOLS) <= set(PROJECT_TOOLS)


def test_deleting_a_project_for_good_removes_its_rules(ctx):
    pid = make_project(ctx.store)
    rules = ProjectRules(ctx.store)
    rules.set(pid, "web_fetch", "off")
    pj.trash(ctx.store, pid)
    assert pj.delete_forever(ctx.store, pid)
    assert rules.explicit(pid) == {}


# -- the one check point -------------------------------------------------------------------------------------------------
def test_off_in_project_a_is_refused_there_and_still_works_in_project_b(ctx, make_ctx):
    a, b = make_project(ctx.store, "A"), make_project(ctx.store, "B")
    ProjectRules(ctx.store).set(a, "web_fetch", "off")
    put_in(ctx, a)
    with pytest.raises(PermissionError, match="not allowed in this project"):
        ctx.use("probe", "web_fetch")
    put_in(ctx, b)
    ctx.use("probe", "web_fetch")                                     # fine in B
    pj.set_chat_project(ctx.store, ctx.chat_id(), 0)
    ctx.use("probe", "web_fetch")                                     # and outside any project


def test_a_refused_tool_is_recorded(ctx):
    a = make_project(ctx.store)
    ProjectRules(ctx.store).set(a, "web_fetch", "off")
    put_in(ctx, a)
    with pytest.raises(PermissionError):
        ctx.use("probe", "web_fetch")
    rows = audited(ctx, "refused_in_project")
    assert rows and rows[0]["detail"]["tool"] == "web_fetch" and rows[0]["detail"]["project"] == a


def test_the_model_gets_not_allowed_in_this_project_and_nothing_runs(ctx):
    a = make_project(ctx.store)
    ProjectRules(ctx.store).set(a, "read_files", "off")
    put_in(ctx, a)
    with pytest.raises(PermissionError) as e:
        Probe().run("read it", {}, ctx)
    assert "not allowed in this project" in str(e.value)
    assert Probe.ran == []


def test_a_project_that_asks_waits_for_a_real_approval_for_exactly_that_call(ctx):
    a = make_project(ctx.store)
    ProjectRules(ctx.store).set(a, "read_files", "ask")
    put_in(ctx, a)
    first = Probe().run("read my notes", {}, ctx)
    assert first.status == "waiting_approval" and Probe.ran == []        # nothing happened yet
    pending = ctx.store.approvals()
    assert len(pending) == 1 and pending[0].kind == "tool_ask"
    # asking again does not pile up a second question
    Probe().run("read my notes", {}, ctx)
    assert len(ctx.store.approvals()) == 1
    ctx.approvals.resolve(pending[0].id, True)                           # the owner says yes
    done = Probe().run("read my notes", {}, ctx)
    assert done.status == "done" and Probe.ran == ["read my notes"]
    again = Probe().run("read my notes", {}, ctx)                        # the yes was for one call only
    assert again.status == "waiting_approval" and Probe.ran == ["read my notes"]


def test_a_yes_for_one_call_does_not_cover_another_call_or_another_project(ctx):
    a, b = make_project(ctx.store, "A"), make_project(ctx.store, "B")
    for p in (a, b):
        ProjectRules(ctx.store).set(p, "read_files", "ask")
    put_in(ctx, a)
    Probe().run("read my notes", {}, ctx)
    ctx.approvals.resolve(ctx.store.approvals()[0].id, True)
    other_step = ctx.store.add_step(ctx.task_id, "probe", "read something else", {})
    other = dataclasses.replace(ctx, step_id=other_step)
    assert Probe().run("read something else", {}, other).status == "waiting_approval"     # a different call
    put_in(ctx, b)
    assert Probe().run("read my notes", {}, ctx).status == "waiting_approval"             # a different project
    assert Probe.ran == []


def test_a_no_never_lets_it_run(ctx):
    a = make_project(ctx.store)
    ProjectRules(ctx.store).set(a, "read_files", "ask")
    put_in(ctx, a)
    Probe().run("read my notes", {}, ctx)
    ctx.approvals.resolve(ctx.store.approvals()[0].id, False)
    assert Probe().run("read my notes", {}, ctx).status == "waiting_approval" and Probe.ran == []


def test_an_old_yes_expires(ctx, monkeypatch):
    a = make_project(ctx.store)
    ProjectRules(ctx.store).set(a, "read_files", "ask")
    put_in(ctx, a)
    Probe().run("read my notes", {}, ctx)
    ctx.approvals.resolve(ctx.store.approvals()[0].id, True)
    real = time.time
    monkeypatch.setattr(time, "time", lambda: real() + 3600)
    assert Probe().run("read my notes", {}, ctx).status == "waiting_approval"


def test_stopped_means_no_new_approval_can_be_used(ctx):
    a = make_project(ctx.store)
    ProjectRules(ctx.store).set(a, "read_files", "ask")
    put_in(ctx, a)
    Probe().run("read my notes", {}, ctx)
    pid = ctx.store.approvals()[0].id
    ctx.killswitch.trigger("test")
    ctx.approvals.killswitch = ctx.killswitch
    assert "stopped" in ctx.approvals.resolve(pid, True).lower()


# -- own agents, side doors, own tools -----------------------------------------------------------------------------------
def test_an_own_agent_cannot_get_around_the_project_rule(make_ctx, monkeypatch):
    from prometheus import own_agents as oa
    from prometheus.config import Settings

    ctx = make_ctx()
    a = make_project(ctx.store)
    ProjectRules(ctx.store).set(a, "web_fetch", "off")
    s = Settings()
    oa.add(s, {"name": "mybot", "about": "x", "instructions": "do things", "tools": ["web_fetch"]},
           set(REGISTRY), set())
    oa.install(dict(REGISTRY), ctx.permissions, s, set(REGISTRY))
    monkeypatch.setattr(oa, "FETCH", lambda url: pytest.fail("the page must not be fetched"))
    agent = oa.agent_class(oa.specs(s)[0])()
    put_in(ctx, a)
    text, _ = agent._call("web_fetch", {"url": "https://example.com"}, ctx)
    assert "not allowed in this project" in text


def test_an_own_agent_in_a_project_that_asks_waits(make_ctx, monkeypatch):
    from prometheus import own_agents as oa
    from prometheus.config import Settings

    ctx = make_ctx()
    a = make_project(ctx.store)
    ProjectRules(ctx.store).set(a, "web_fetch", "ask")
    s = Settings()
    oa.add(s, {"name": "mybot", "about": "x", "instructions": "do things", "tools": ["web_fetch"]},
           set(REGISTRY), set())
    oa.install(dict(REGISTRY), ctx.permissions, s, set(REGISTRY))
    monkeypatch.setattr(oa, "FETCH", lambda url: pytest.fail("the page must not be fetched"))
    agent = oa.agent_class(oa.specs(s)[0])()
    put_in(ctx, a)
    out = agent._call("web_fetch", {"url": "https://example.com"}, ctx)
    assert isinstance(out, StepResult) and out.status == "waiting_approval"


def test_translate_saving_a_file_goes_through_the_check_point(ctx, tmp_home):
    from prometheus.agents.translate_agent import TranslateAgent

    a = make_project(ctx.store)
    ProjectRules(ctx.store).set(a, "move_files", "off")
    put_in(ctx, a)
    with pytest.raises(PermissionError, match="not allowed in this project"):
        TranslateAgent()._save(ctx, "x", "text", False, "src")
    assert not list(tmp_home.home.rglob("Translations"))


def test_no_agent_makes_a_file_without_asking_the_check_point():
    """F7: calling Files()._create from another agent skipped that agent's own check. Every such file must also call
    ctx.use(..., "move_files") (the guard that stops a new side door)."""
    root = Path(__file__).resolve().parents[1] / "prometheus" / "agents"
    for path in root.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        if re.search(r"Files\(\)\._create\(", text) and path.name != "files.py":
            assert re.search(r'ctx\.use\([^)]*"move_files"\)', text), path.name


def test_an_own_tool_run_is_recorded_and_a_project_can_turn_it_off(ctx, monkeypatch):
    from prometheus.agents import tools_agent as ta

    class Tools:
        def get(self, name):
            return {"approved": True, "code": "print(1)", "description": "d"}

        def count_run(self, name):
            pass

    monkeypatch.setattr(ta, "TOOLS", Tools())

    class Result:
        ok, files = True, []

        def describe(self):
            return "ok"
    monkeypatch.setattr(ta.sandbox, "run", lambda *a, **k: (Result(), None))
    cls = ta.ToolsAgent
    ctx.permissions.agent_tools["tools"] = set(cls.tools)
    res = cls().run("run it", {"action": "run", "name": "convert", "inputs": {"x": "SECRET-VALUE"}}, ctx)
    assert res.status == "done"
    rows = audited(ctx, "own_tool_run")
    assert rows and rows[0]["detail"]["name"] == "convert"
    assert "SECRET-VALUE" not in json.dumps(rows[0]["detail"])           # the record never holds the inputs' words
    a = make_project(ctx.store)
    ProjectRules(ctx.store).set(a, "run_code", "off")
    put_in(ctx, a)
    with pytest.raises(PermissionError, match="not allowed in this project"):
        cls().run("run it", {"action": "run", "name": "convert"}, ctx)


# -- every way in reaches the same check -------------------------------------------------------------------------------
def test_a_task_started_in_a_project_chat_is_held_to_that_projects_rules(app_client):
    """Automations, reminders, watchers, the phone, MCP clients and runtime.submit all end in
    Orchestrator._run_step -> agent.run -> ctx.use, and a task's chat decides its project."""
    client, services = app_client()
    pid = make_project(services.store)
    ProjectRules(services.store).set(pid, "read_files", "off")
    chat = services.store.create_chat("in a project")
    pj.set_chat_project(services.store, chat, pid)
    task = services.store.create_task(chat, "read my notes")
    ctx = services.orchestrator.make_context(task, 0)
    agent = next(n for n, t in services.permissions.agent_tools.items() if "read_files" in t)
    with pytest.raises(PermissionError, match="not allowed in this project"):
        ctx.use(agent, "read_files")


# -- the project page ------------------------------------------------------------------------------------------------------
def login(client):
    from conftest import login as do_login
    return do_login(client)


def test_the_project_page_lists_tools_with_their_choices_and_saves_them(app_client):
    client, services = app_client()
    pid = make_project(services.store)
    token = login(client)
    page = client.get(f"/v3/projects/{pid}?tab=settings").text
    assert "Tools in this project" in page and "data-tool=\"web_fetch\"" in page
    # a global "asks" tool never offers "allowed"
    row = page.split('data-tool="clone_repo"')[1].split("</select>")[0]
    assert 'value="allow"' not in row and 'value="ask"' in row and 'value="off"' in row
    resp = client.post(f"/api/v3/projects/{pid}/tools", data={"tool": "web_fetch", "mode": "off"},
                       headers={"X-CSRF-Token": token})
    assert resp.status_code == 200 and ProjectRules(services.store).explicit(pid) == {"web_fetch": "off"}
    assert 'value="off" selected' in client.get(f"/v3/projects/{pid}?tab=settings").text.split('data-tool="web_fetch"')[1][:600]
    assert client.post(f"/api/v3/projects/{pid}/tools", data={"tool": "web_fetch", "mode": "default"},
                       headers={"X-CSRF-Token": token}).status_code == 200
    assert ProjectRules(services.store).explicit(pid) == {}
    assert [e for e in services.store.audit_log(50) if e["action"] == "project_tool_rule"]


def test_the_project_page_refuses_bad_input(app_client):
    client, services = app_client()
    pid = make_project(services.store)
    token = login(client)
    h = {"X-CSRF-Token": token}
    assert client.post(f"/api/v3/projects/{pid}/tools", data={"tool": "nope", "mode": "off"}, headers=h).status_code == 400
    assert client.post(f"/api/v3/projects/{pid}/tools", data={"tool": "web_fetch", "mode": "x"}, headers=h).status_code == 400
    assert client.post("/api/v3/projects/9999/tools", data={"tool": "web_fetch", "mode": "off"}, headers=h).status_code == 404
    assert client.post(f"/api/v3/projects/{pid}/tools", data={"tool": "web_fetch", "mode": "off"}).status_code == 403
