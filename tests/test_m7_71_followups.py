"""M7 7.1 follow-ups: F1 (email send and app changes have their own tool names, so a project can turn them off),
F4 (automations record when ask-first is off), F5 (app reads are recorded), watcher goals are recorded."""
from __future__ import annotations

import json
import time

import pytest

from conftest import login
from prometheus import automations as auto
from prometheus import projects as pj
from prometheus.agents import apps_agent
from prometheus.agents.email_agent import EmailAgent
from prometheus.safety.permissions import ASK_TOOLS, PROJECT_TOOLS, ProjectRules
from tests.test_m7_project_permissions import audited, make_project, put_in
from tests.test_v14_goals_watchers import Watchers, alerts, services_for


# -- F1: email send and app changes are tools of their own -----------------------------------------------------------------
def test_email_send_and_app_changes_have_their_own_tool_names():
    assert {"email_send", "mcp_write"} <= ASK_TOOLS and {"email_send", "mcp_write"} <= set(PROJECT_TOOLS)
    assert "email_send" in EmailAgent.tools and "mcp_write" in apps_agent.AppsAgent.tools


def test_a_project_can_turn_email_sending_off(make_ctx):
    ctx = make_ctx()
    a = make_project(ctx.store)
    ProjectRules(ctx.store).set(a, "email_send", "off")
    put_in(ctx, a)
    send = {"action": "send", "to": "mum@example.com", "subject": "hi", "body": "hello"}
    with pytest.raises(PermissionError, match="not allowed in this project"):
        EmailAgent().run("email mum", send, ctx)
    assert ctx.store.approvals() == []                                   # no question was even asked
    pj.set_chat_project(ctx.store, ctx.chat_id(), 0)
    res = EmailAgent().run("email mum", send, ctx)                       # outside the project: asks as before
    assert res.status == "waiting_approval" and ctx.store.approvals()[0].kind == "send_email"


class Conn:
    name = "Notes app"
    tools = [{"name": "list", "description": "x"}, {"name": "delete", "description": "x"}]
    calls: list = []

    def read_only(self, tool):
        return tool == "list"

    def call(self, tool, arguments):
        Conn.calls.append((tool, arguments))
        return "ok"


class Manager:
    def get(self, app):
        return Conn()


def test_a_project_can_turn_app_changes_off_but_reads_still_work_and_are_recorded(make_ctx, monkeypatch):
    monkeypatch.setattr(apps_agent, "MANAGER", Manager())
    Conn.calls = []
    ctx = make_ctx()
    a = make_project(ctx.store)
    ProjectRules(ctx.store).set(a, "mcp_write", "off")
    put_in(ctx, a)
    agent = apps_agent.AppsAgent()
    with pytest.raises(PermissionError, match="not allowed in this project"):
        agent.run("delete it", {"action": "call", "app": "Notes app", "tool": "delete", "arguments": {"id": 7}}, ctx)
    assert Conn.calls == []
    res = agent.run("list", {"action": "call", "app": "Notes app", "tool": "list", "arguments": {"q": "SECRET-WORDS"}}, ctx)
    assert res.status == "done" and Conn.calls == [("list", {"q": "SECRET-WORDS"})]
    rows = audited(ctx, "mcp_read")                                      # F5: a read is recorded
    assert rows and rows[0]["detail"]["app"] == "Notes app" and rows[0]["detail"]["tool"] == "list"
    assert "SECRET-WORDS" not in json.dumps(rows[0]["detail"])           # never the arguments' words


# -- F4: switching ask-first off is recorded -------------------------------------------------------------------------------
def test_making_an_automation_that_runs_by_itself_is_recorded(app_client):
    client, services = app_client()
    h = {"X-CSRF-Token": login(client)}
    r = client.post("/api/v3/automations/build", headers=h,
                    data={"when": "event", "event": "battery", "action": "do", "text": "tidy up", "ask_first": "0"})
    assert r.status_code == 200, r.text
    rows = [e for e in services.store.audit_log(50) if e["action"] == "add_automation"]
    assert rows and rows[0]["detail"]["ask_first"] is False


def test_switching_ask_first_off_is_recorded_for_a_rule_and_a_goal(app_client):
    client, services = app_client()
    h = {"X-CSRF-Token": login(client)}
    auto.ready(services.store)
    rid = auto.add_rule(services.store, "n", "battery", "do", "tidy", "", True)
    assert client.post(f"/api/v3/automations/rules/{rid}/ask", headers=h, data={"on": ""}).status_code == 200
    gid = services.store.add_reminder(auto.chat_id(services.store), "tidy", time.time() + 3600, "", "goal")
    assert client.post(f"/api/v3/automations/{gid}/ask", headers=h, data={"on": ""}).status_code == 200
    rows = [e for e in services.store.audit_log(50) if e["action"] == "automation_ask_first"]
    assert {r["detail"].get("rule") or r["detail"].get("goal") for r in rows} == {rid, gid}
    assert all(r["detail"]["on"] is False for r in rows)


def test_a_watched_folder_goal_is_recorded_when_it_starts(make_ctx, tmp_home):
    downloads = tmp_home.home / "Downloads"
    downloads.mkdir()
    svc, started = services_for(make_ctx, watch_battery=False, watch_disk=False,
                                watch_folders=[{"path": str(downloads), "goal": "file new PDFs"}])
    w = Watchers(svc)
    w.tick()
    (downloads / "tax.pdf").write_text("x")
    w.tick()
    assert started
    rows = [e for e in svc.store.audit_log(50) if e["action"] == "watcher_goal_started"]
    assert rows and rows[0]["detail"]["folder"] == "Downloads" and "tax.pdf" not in json.dumps(rows[0]["detail"])
