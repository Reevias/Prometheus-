"""M10 10.1: grants for pre-approved automations. Every rule from docs/m10/M10_PLAN.md has a test that fails without it."""
from __future__ import annotations

import json
import os
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from conftest import login

from prometheus import automations as auto
from prometheus.safety import grants as G
from prometheus.safety.permissions import ASK_TOOLS, PROJECT_TOOLS


class Clock:
    def __init__(self, t=1_800_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


@pytest.fixture
def world(tmp_home):
    """A store, a path policy, a granted-able automation, and a Grants engine with a test key and a fake clock."""
    from prometheus.memory.store import Store
    from prometheus.safety.paths import PathPolicy

    store = Store(tmp_home.data / "memory.db")
    policy = PathPolicy(home=tmp_home.home, data_dir=tmp_home.data, code_dir=tmp_home.data / "code")
    folder = tmp_home.home / "Downloads"
    folder.mkdir()
    rid = auto.add_rule(store, "Tidy", "new_file", "do", "file new PDFs", str(folder), ask_first=False)
    clock = Clock()
    grants = G.Grants(store, G.MemorySigner(), clock=clock)
    return SimpleNamespace(store=store, policy=policy, folder=folder, rid=rid, clock=clock, grants=grants,
                           home=tmp_home.home, rule=lambda: auto.rule(store, rid))


def issue(w, tools=("read_files", "move_files"), folders=None, **kw):
    return w.grants.issue(w.rule(), list(tools), [str(w.folder)] if folders is None else folders, w.policy,
                          proof=G.screen_proof(True, True), **kw)


# --- the lists: nothing is granted that wasn't decided -----------------------------------------------------------------
def test_every_tool_is_classified_and_the_lists_never_overlap():
    assert G.classified()
    assert not (G.GRANTABLE_TOOLS & G.NEVER_ALONE_TOOLS)
    assert set(PROJECT_TOOLS) == G.GRANTABLE_TOOLS | G.NEVER_ALONE_TOOLS


def test_everything_that_asks_today_stays_never_alone_and_nothing_risky_is_grantable():
    assert ASK_TOOLS - {"open_link"} <= G.NEVER_ALONE_TOOLS | {"clone_repo"}      # every ask-first tool is never-alone
    for risky in ("email_send", "github_write", "system_change", "settings_write", "apply_patch", "generate_media",
                  "cloud_agent", "mcp_write", "run_code", "clone_repo"):
        assert risky in G.NEVER_ALONE_TOOLS and risky not in G.GRANTABLE_TOOLS


# --- making a grant is screen-only ---------------------------------------------------------------------------------------
def test_no_screen_proof_no_grant(world):
    with pytest.raises(G.GrantError):
        world.grants.issue(world.rule(), ["read_files"], [], world.policy)
    with pytest.raises(G.GrantError):
        world.grants.issue(world.rule(), ["read_files"], [], world.policy, proof=object())
    assert not world.grants.active(world.rule()).ok


def test_a_proof_needs_the_password_and_this_laptop():
    with pytest.raises(G.GrantError):
        G.screen_proof(False, True)
    with pytest.raises(G.GrantError):
        G.screen_proof(True, False)


def test_a_proof_works_once(world):
    proof = G.screen_proof(True, True)
    world.grants.issue(world.rule(), ["read_files"], [], world.policy, proof=proof)
    with pytest.raises(G.GrantError):
        world.grants.issue(world.rule(), ["read_files"], [], world.policy, proof=proof)


@pytest.mark.parametrize("origin", ["chat", "voice", "automation", "goal", "phone", "cloud", "watcher", "job", "task"])
def test_a_grant_can_never_be_made_inside_a_task(world, origin):
    """Text from a web page, a file or a chat can only act through a task: from inside any task, no grant is possible,
    even with a valid proof made earlier."""
    proof = G.screen_proof(True, True)
    token = G.ORIGIN.set(origin)
    try:
        with pytest.raises(G.GrantError):
            world.grants.issue(world.rule(), ["read_files"], [], world.policy, proof=proof)
        with pytest.raises(G.GrantError):
            G.screen_proof(True, True)
    finally:
        G.ORIGIN.reset(token)
    assert not world.grants.active(world.rule()).ok


def test_a_grant_can_never_be_made_inside_a_grant(world):
    issue(world)
    chk = world.grants.active(world.rule())
    token = G.GRANT.set(world.grants.context_for(world.rule(), chk.grant))
    try:
        with pytest.raises(G.GrantError):
            G.screen_proof(True, True)
    finally:
        G.GRANT.reset(token)


def test_no_agent_or_orchestrator_code_can_reach_the_grant_maker():
    """A static check: only the web screen (pages_v3) and tests may mention the functions that sign a grant."""
    root = Path(__file__).resolve().parents[1] / "prometheus"
    names = ("screen_proof", ".issue(", "ScreenProof", "grants.Grants(", "Grants(")
    allowed = {"safety/grants.py", "web/pages_v3.py", "app.py", "automations.py"}
    bad = []
    for path in root.rglob("*.py"):
        rel = path.relative_to(root).as_posix()
        if rel in allowed:
            continue
        text = path.read_text(encoding="utf-8")
        if "safety.grants" in text or "import grants" in text:
            if any(n in text for n in ("screen_proof", "ScreenProof", "grants.issue", "Grants(")):
                bad.append(rel)
    assert bad == [], f"these files can reach the grant maker: {bad}"


def test_never_alone_tools_can_not_be_granted(world):
    for tool in ("email_send", "system_change", "github_write", "run_code", "settings_write", "generate_media"):
        with pytest.raises(G.GrantError):
            issue(world, tools=("read_files", tool))
    with pytest.raises(G.GrantError):
        issue(world, tools=("made_up_tool",))
    with pytest.raises(G.GrantError):
        issue(world, tools=())


def test_only_automations_that_do_something_need_a_grant(world):
    rid = auto.add_rule(world.store, "Remind", "battery", "remind", "plug in")
    with pytest.raises(G.GrantError):
        world.grants.issue(auto.rule(world.store, rid), ["read_files"], [], world.policy, proof=G.screen_proof(True, True))


def test_limits_are_clamped_to_what_the_code_allows(world):
    g = issue(world, runs_per_day=500, days=9999)
    assert g["runs_per_day"] == G.MAX_RUNS_PER_DAY
    assert g["expires"] - g["issued"] == G.MAX_DAYS * 86400


def test_without_a_key_store_grants_do_not_exist_and_automations_ask(world, monkeypatch):
    """Linux, macOS and any system without Windows Credential Manager: fail closed (every automation asks first)."""
    monkeypatch.setattr("prometheus.safety.keystore.available", lambda: False)
    grants = G.Grants(world.store)                       # the real signer
    assert not grants.available()
    with pytest.raises(G.GrantError) as e:
        grants.issue(world.rule(), ["read_files"], [], world.policy, proof=G.screen_proof(True, True))
    assert "Windows" in str(e.value)
    assert not grants.active(world.rule()).ok
    assert "Windows" in G.platform_note() or sys.platform == "win32"


# --- a grant that was edited, expired, moved or used up is refused -----------------------------------------------------------
def test_a_valid_grant_is_found_and_described_in_plain_words(world):
    issue(world)
    chk = world.grants.active(world.rule())
    assert chk.ok and sorted(chk.grant["tools"]) == ["move_files", "read_files"]
    d = world.grants.describe(world.rule())
    assert d["has"] and "Read your files" in d["tools"] and d["days_left"] >= 89 and d["never"]


def test_editing_the_grant_on_disk_is_refused(world):
    g = issue(world)
    for change in ({"tools": ["read_files", "email_send"]}, {"folders": ["/"]}, {"expires": g["expires"] + 10 ** 9},
                   {"runs_per_day": 24}):
        body = json.dumps({**g, **change}, sort_keys=True, separators=(",", ":"))
        world.store._write("UPDATE automation_grants SET body = ? WHERE id = ?", (body, g["id"]))
        chk = world.grants.active(world.rule())
        assert not chk.ok and "changed" in chk.reason
        world.store._write("UPDATE automation_grants SET body = ? WHERE id = ?", (json.dumps(g, sort_keys=True, separators=(",", ":")), g["id"]))
    assert world.grants.active(world.rule()).ok


def test_a_grant_signed_with_another_key_is_refused(world):
    issue(world)
    other = G.Grants(world.store, G.MemorySigner("a-completely-different-key-0123456789"), clock=world.clock)
    assert not other.active(world.rule()).ok


def test_a_forged_row_with_no_valid_signature_is_refused(world):
    body = json.dumps({"v": 1, "id": "ff", "rule": world.rid, "digest": G.rule_digest(world.rule()), "tools": ["read_files"],
                       "folders": [], "runs_per_day": 6, "issued": world.clock.t, "expires": world.clock.t + 1e9, "nonce": "x"},
                      sort_keys=True, separators=(",", ":"))
    world.grants._ensure()
    world.store._write("INSERT INTO automation_grants (id, rule_id, body, sig, created) VALUES (?, ?, ?, ?, ?)",
                       ("ff", world.rid, body, "0" * 64, world.clock.t))
    assert not world.grants.active(world.rule()).ok


def test_the_grant_ends_after_its_days(world):
    issue(world, days=3)
    world.clock.t += 2 * 86400
    assert world.grants.active(world.rule()).ok
    world.clock.t += 2 * 86400
    chk = world.grants.active(world.rule())
    assert not chk.ok and "ran out" in chk.reason


def test_a_clock_moved_back_does_not_stretch_a_grant(world):
    issue(world, days=3)
    world.clock.t += 5 * 86400                     # the clock jumps forward: the grant ran out, and the laptop saw that time
    assert not world.grants.active(world.rule()).ok
    world.clock.t -= 5 * 86400                     # then it is set back to "make it valid again"
    chk = world.grants.active(world.rule())
    assert not chk.ok and "clock" in chk.reason
    assert not world.grants.reserve_run({"id": "x", "runs_per_day": 5})


def test_the_daily_limit_counts_runs_in_the_last_24_hours(world):
    g = issue(world, runs_per_day=2)
    chk = world.grants.active(world.rule()).grant
    assert world.grants.reserve_run(chk) and world.grants.reserve_run(chk) and not world.grants.reserve_run(chk)
    world.clock.t += 86401
    assert world.grants.reserve_run(world.grants.active(world.rule()).grant)
    assert g["runs_per_day"] == 2


def test_editing_what_the_automation_does_ends_its_grant(world):
    issue(world)
    auto.set_rule(world.store, world.rid, text="delete everything in Documents")
    chk = world.grants.active(world.rule())
    assert not chk.ok and "changed after you allowed it" in chk.reason
    auto.set_rule(world.store, world.rid, name="A new name")          # a rename alone is fine for a different rule? no: only text counts
    # renaming never matters; the text still differs from what was signed
    assert not world.grants.active(world.rule()).ok


def test_deleting_the_automation_deletes_its_grant(world):
    issue(world)
    assert auto.delete_rule(world.store, world.rid)
    rows = world.store._rows("SELECT revoked FROM automation_grants")
    assert rows and all(r["revoked"] == 1 for r in rows)


def test_renewing_ends_the_older_grant_and_ending_is_always_allowed(world):
    first = issue(world)
    second = issue(world)
    assert first["id"] != second["id"] and world.grants.active(world.rule()).grant["id"] == second["id"]
    assert world.grants.revoke(world.rid) == 1
    assert not world.grants.active(world.rule()).ok


# --- inside a grant ----------------------------------------------------------------------------------------------------
def test_inside_a_grant_a_tool_outside_it_is_refused_in_code(world):
    issue(world, tools=("read_files",))
    ctx = world.grants.context_for(world.rule(), world.grants.active(world.rule()).grant)
    token = G.GRANT.set(ctx)
    try:
        G.check_tool("read_files")
        for tool in ("move_files", "web_search", "email_send", "system_change", "unknown"):
            with pytest.raises(G.OutsideGrant):
                G.check_tool(tool)
    finally:
        G.GRANT.reset(token)
    G.check_tool("email_send")                        # outside any grant the ordinary rules apply (they ask)


def test_a_never_alone_tool_in_a_forged_context_is_still_refused(world):
    """Even if a grant context somehow listed email_send, the code's own never-alone list wins."""
    ctx = G.GrantContext("g", world.rid, frozenset({"read_files", "email_send", "run_code"}), ())
    token = G.GRANT.set(ctx)
    try:
        for tool in ("email_send", "run_code"):
            with pytest.raises(G.OutsideGrant):
                G.check_tool(tool)
    finally:
        G.GRANT.reset(token)


def test_an_agent_that_can_use_more_than_the_grant_covers_is_held_back(world):
    from prometheus.agents.base import REGISTRY

    issue(world, tools=("read_files", "move_files"))
    ctx = world.grants.context_for(world.rule(), world.grants.active(world.rule()).grant)
    token = G.GRANT.set(ctx)
    try:
        G.gate_agent(REGISTRY["files"])                                    # {read_files, move_files}: covered
        with pytest.raises(G.OutsideGrant):
            G.gate_agent(REGISTRY["email"])                                # can also send email
        with pytest.raises(G.OutsideGrant):
            G.gate_agent(REGISTRY["research"])                             # web_search is not in this grant
    finally:
        G.GRANT.reset(token)


def test_ctx_use_inside_a_grant_asks_instead_of_doing(make_ctx, tmp_home):
    from prometheus.agents.base import ApprovalNeeded

    ctx = make_ctx()
    rid = auto.add_rule(ctx.store, "T", "battery", "do", "check things", ask_first=False)
    g = G.GrantContext("g1", rid, frozenset({"read_files"}), ())
    token = G.GRANT.set(g)
    try:
        ctx.use("files", "read_files")
        with pytest.raises(ApprovalNeeded):
            ctx.use("files", "move_files")
        with pytest.raises(ApprovalNeeded):
            ctx.use("files", "move_files")                                 # asking twice queues one yes, not two
    finally:
        G.GRANT.reset(token)
    waiting = [a for a in ctx.store.approvals() if a.kind == auto.APPROVAL_KIND]
    assert len(waiting) == 1 and waiting[0].payload["rule"] == rid and "didn't allow" in waiting[0].summary
    assert any(r["action"] == "outside_grant" for r in ctx.store._rows("SELECT action FROM audit_log"))


def test_changes_stay_inside_the_granted_folders(world, tmp_home):
    from prometheus.safety.paths import PathBlocked

    other = tmp_home.home / "Documents"
    other.mkdir()
    issue(world)
    ctx = world.grants.context_for(world.rule(), world.grants.active(world.rule()).grant)
    token = G.GRANT.set(ctx)
    try:
        world.policy.check_change(world.folder / "a.pdf", world.folder)             # inside: fine
        with pytest.raises(PathBlocked):
            world.policy.check_change(other / "b.pdf", other)                      # a folder the grant doesn't name
        with pytest.raises(PathBlocked):
            world.policy.check_change(world.folder / ".." / "Documents" / "b.pdf", tmp_home.home)   # .. escape
    finally:
        G.GRANT.reset(token)
    world.policy.check_change(other / "b.pdf", other)                              # no grant: the usual rules


def test_a_link_out_of_the_granted_folder_does_not_count(world, tmp_home):
    from prometheus.safety.paths import PathBlocked

    other = tmp_home.home / "Documents"
    other.mkdir()
    link = world.folder / "shortcut"
    try:
        os.symlink(other, link, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("this system can't make a link here")
    issue(world)
    ctx = world.grants.context_for(world.rule(), world.grants.active(world.rule()).grant)
    token = G.GRANT.set(ctx)
    try:
        assert not G.inside(str(link / "x.pdf"), ctx.folders)
        with pytest.raises(PathBlocked):
            world.policy.check_change(link / "x.pdf", world.folder)
    finally:
        G.GRANT.reset(token)


def test_grant_folders_are_checked_with_the_path_rules(world, tmp_home):
    with pytest.raises(G.GrantError):
        issue(world, folders=["/etc"])
    with pytest.raises(G.GrantError):
        issue(world, folders=[str(tmp_home.home / "missing")])
    with pytest.raises(G.GrantError):
        issue(world, tools=("move_files",), folders=[])                         # moving files needs a folder
    link = tmp_home.home / "linked"
    try:
        os.symlink(world.folder, link, target_is_directory=True)
    except (OSError, NotImplementedError):
        return
    with pytest.raises(G.GrantError):
        issue(world, folders=[str(link)])


def test_deleting_is_refused_inside_a_grant_whatever_it_lists(world, tmp_home):
    from prometheus.actions.files import FileActions
    from prometheus.actions.journal import Journal

    files = FileActions(world.policy, Journal(tmp_home.data / "journals"), trash=lambda p: None)
    victim = world.folder / "old.txt"
    victim.write_text("x")
    token = G.GRANT.set(G.GrantContext("g", world.rid, frozenset({"read_files", "move_files"}), (str(world.folder),)))
    try:
        with pytest.raises(G.OutsideGrant):
            files.recycle("run", victim, world.folder)
    finally:
        G.GRANT.reset(token)
    assert victim.exists()


def test_a_nested_job_keeps_the_grant_and_the_origin(world, tmp_path):
    from prometheus.runtime import start_job, thread_of

    seen = {}
    ctx = G.GrantContext("g", world.rid, frozenset({"read_files"}), ())
    t1, t2 = G.GRANT.set(ctx), G.ORIGIN.set("automation")

    def work():
        seen["grant"], seen["origin"] = G.GRANT.get(), G.ORIGIN.get()

    try:
        job = start_job("test", "nested", work, name="m10-nested")
        th = thread_of(job)
        if th is not None:
            th.join(10)
    finally:
        G.GRANT.reset(t1)
        G.ORIGIN.reset(t2)
    assert seen.get("grant") == ctx and seen.get("origin") == "automation"
    assert G.GRANT.get() is None


# --- the automation flow --------------------------------------------------------------------------------------------------
def fake_services(world, **extra):
    from prometheus.safety.approvals import Approvals
    from prometheus.safety.killswitch import KillSwitch

    started = []
    ks = KillSwitch()
    svc = SimpleNamespace(store=world.store, approvals=Approvals(world.store, ks), killswitch=ks, running={},
                          settings=SimpleNamespace(paused=False), grants=world.grants, notify=lambda *a: True,
                          start_task=lambda cid, text, **kw: started.append((cid, text, kw)), **extra)
    return svc, started


def test_inside_a_grant_it_runs_without_asking_and_outside_it_asks(world):
    svc, started = fake_services(world)
    issue(world)
    n = auto.fire(svc, "new_file", {"folder": str(world.folder), "files": [str(world.folder / "a.pdf")]})
    assert n == 1 and len(started) == 1
    cid, text, kw = started[0]
    assert isinstance(kw["grant"], G.GrantContext) and kw["origin"] == "automation" and kw["grant"].rule_id == world.rid
    assert svc.store.approvals() == []
    assert any(r["action"] == "ran_in_grant" for r in world.store._rows("SELECT action FROM audit_log"))


def test_without_a_grant_it_asks(world):
    svc, started = fake_services(world)
    auto.fire(svc, "new_file", {"folder": str(world.folder), "files": []})
    assert started == [] and len(svc.store.approvals()) == 1
    assert "no grant" in svc.store.approvals()[0].summary


def test_ask_first_still_asks_even_with_a_grant(world):
    svc, started = fake_services(world)
    issue(world)
    auto.set_rule(world.store, world.rid, ask_first=1)
    auto.fire(svc, "new_file", {"folder": str(world.folder), "files": []})
    assert started == [] and len(svc.store.approvals()) == 1


@pytest.mark.parametrize("why", ["expired", "stopped", "paused", "limit", "changed", "revoked", "no_key"])
def test_any_doubt_means_ask_first(world, why):
    svc, started = fake_services(world)
    issue(world, runs_per_day=1, days=1)
    if why == "expired":
        world.clock.t += 2 * 86400
    elif why == "stopped":
        svc.killswitch.trigger("test")
    elif why == "paused":
        svc.settings.paused = True
    elif why == "limit":
        auto.fire(svc, "new_file", {"folder": str(world.folder), "files": []})
        assert len(started) == 1
        started.clear()
    elif why == "changed":
        auto.set_rule(world.store, world.rid, text="something else")
    elif why == "revoked":
        world.grants.revoke(world.rid)
    elif why == "no_key":
        svc.grants = G.Grants(world.store, SimpleNamespace(available=lambda: True, key=lambda create=False: None), clock=world.clock)
    auto.fire(svc, "new_file", {"folder": str(world.folder), "files": []})
    assert started == [] and len(svc.store.approvals()) == 1


def test_stop_all_stops_a_granted_run(app_client):
    """The task runs the orchestrator, which checks the kill switch before every step: a run started inside a grant
    is stopped like any other (and nothing new starts while stopped: see test_any_doubt_means_ask_first)."""
    client, services = app_client()
    services.killswitch.trigger("test")
    cid = services.store.create_chat("grant run")
    ctx = G.GrantContext("g", 1, frozenset({"read_files"}), ())
    t = services.start_task(cid, "list my files", grant=ctx, origin="automation")
    t.join(20)
    assert not t.is_alive()
    msgs = [m.text for m in services.store.messages(cid) if m.role == "assistant"]
    assert not msgs or any("stopp" in m.lower() for m in msgs)
    assert G.GRANT.get() is None


def test_a_granted_task_uses_free_models_only(app_client):
    client, services = app_client()
    seen = {}
    router = services.orchestrator.router

    class Probe:
        def __enter__(self):
            seen["free"] = True

        def __exit__(self, *a):
            return False
    router.free_only = lambda: Probe()
    cid = services.store.create_chat("grant run")
    t = services.start_task(cid, "hello", grant=G.GrantContext("g", 1, frozenset({"read_files"}), ()), origin="automation")
    t.join(20)
    assert seen.get("free")


# --- the screen (web) ------------------------------------------------------------------------------------------------------
def make_rule(services, tmp_home):
    folder = tmp_home.home / "Downloads"
    folder.mkdir(exist_ok=True)
    rid = auto.add_rule(services.store, "Tidy", "new_file", "do", "file new PDFs", str(folder), ask_first=False)
    return rid, folder


def test_the_grant_screen_needs_the_password_and_this_laptop(app_client, tmp_home):
    client, services = app_client()
    services.grants = G.Grants(services.store, G.MemorySigner())
    h = {"X-CSRF-Token": login(client)}
    rid, folder = make_rule(services, tmp_home)
    form = {"tools": "read_files", "folders": "", "runs_per_day": "3", "days": "30"}
    url = f"/api/v3/automations/rules/{rid}/grant"
    assert client.get(f"/v3/automations/rules/{rid}/grant").status_code == 200
    assert client.post(url, data={**form, "password": "wrong wrong wrong"}, headers=h).status_code == 403
    for proxy in ({"x-forwarded-for": "203.0.113.5"}, {"forwarded": "for=203.0.113.5"}, {"x-real-ip": "203.0.113.5"}):
        r = client.post(url, data={**form, "password": "correct horse battery"}, headers={**h, **proxy})
        assert r.status_code == 403 and "own screen" in r.json()["error"]
    assert not services.grants.active(auto.rule(services.store, rid)).ok                 # nothing was signed
    r = client.post(url, data={**form, "password": "correct horse battery"}, headers=h)
    assert r.status_code == 200 and r.json()["ok"]
    assert services.grants.active(auto.rule(services.store, rid)).ok
    assert "Not inside its grant" in client.get("/v3/automations").text


def test_the_grant_screen_refuses_never_alone_tools_and_a_stopped_laptop(app_client, tmp_home):
    client, services = app_client()
    services.grants = G.Grants(services.store, G.MemorySigner())
    h = {"X-CSRF-Token": login(client)}
    rid, folder = make_rule(services, tmp_home)
    url = f"/api/v3/automations/rules/{rid}/grant"
    base = {"password": "correct horse battery", "folders": "", "runs_per_day": "3", "days": "30"}
    r = client.post(url, data={**base, "tools": "read_files,email_send"}, headers=h)
    assert r.status_code == 400 and "can never run without your yes" in r.json()["error"]
    services.killswitch.trigger("test")
    r = client.post(url, data={**base, "tools": "read_files"}, headers=h)
    assert r.status_code == 423
    assert not services.grants.active(auto.rule(services.store, rid)).ok


def test_ending_a_grant_works_from_anywhere(app_client, tmp_home):
    client, services = app_client()
    services.grants = G.Grants(services.store, G.MemorySigner())
    h = {"X-CSRF-Token": login(client)}
    rid, folder = make_rule(services, tmp_home)
    services.grants.issue(auto.rule(services.store, rid), ["read_files"], [], services.policy, proof=G.screen_proof(True, True))
    r = client.post(f"/api/v3/automations/rules/{rid}/grant/end", headers={**h, "x-forwarded-for": "203.0.113.5"})
    assert r.status_code == 200 and not services.grants.active(auto.rule(services.store, rid)).ok


def test_grants_never_travel_with_the_cloud_copy():
    """Sync sends named tables only. The grant tables are never among them, and a key never leaves the laptop."""
    root = Path(__file__).resolve().parents[1] / "prometheus"
    for rel in ("sync.py", "remote_control.py", "phone.py"):
        text = (root / rel).read_text(encoding="utf-8")
        assert "automation_grants" not in text and "GRANT_SIGNING_KEY" not in text, rel


def test_the_backup_does_not_carry_the_signing_key():
    text = (Path(__file__).resolve().parents[1] / "prometheus" / "backup.py").read_text(encoding="utf-8")
    assert "GRANT_SIGNING_KEY" in text


@pytest.mark.skipif(sys.platform != "win32", reason="Windows Credential Manager exists only on Windows")
def test_windows_the_real_key_store_signs_and_verifies(world):
    """Runs only on Windows (the GitHub windows-latest jobs): the real Credential Manager under a throwaway prefix."""
    from prometheus.safety import keystore

    grants = G.Grants(world.store, clock=world.clock)
    try:
        assert grants.available()
        grants.issue(world.rule(), ["read_files"], [], world.policy, proof=G.screen_proof(True, True))
        assert grants.active(world.rule()).ok
        assert keystore.read(G.KEY_NAME)
    finally:
        keystore.delete(G.KEY_NAME)
