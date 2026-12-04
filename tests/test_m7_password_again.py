"""M7 (owner's choice, 4 Dec): a logged-in browser alone can't change security settings, resume after STOP ALL or
approve scripts, patches and laptop/phone control. The password is needed again; a wrong one changes nothing."""
from __future__ import annotations

import pytest

from tests.conftest import login

PW = "correct horse battery"


@pytest.fixture
def owner(app_client):
    client, services = app_client()
    return client, services, {"X-CSRF-Token": login(client)}


def test_resume_needs_the_password(owner):
    client, services, h = owner
    client.post("/kill", headers=h)
    for bad in ({}, {"password": "nope"}):
        r = client.post("/kill/reset", headers=h, data=bad)
        assert r.status_code == 403 and services.killswitch.is_set
    assert client.post("/kill/reset", headers=h, data={"password": PW}).status_code == 200
    assert not services.killswitch.is_set
    assert any(e["action"] == "password_again_wrong" for e in services.store.audit_log())


def test_security_settings_need_the_password(owner):
    client, services, h = owner
    client.post("/settings", headers=h, data={"allow_lan_form": "1", "allow_lan": "1"})
    assert services.settings.allow_lan is False
    client.post("/settings", headers=h, data={"allow_lan_form": "1", "allow_lan": "1", "password": PW})
    assert services.settings.allow_lan is True
    client.post("/settings", headers=h, data={"allow_lan_form": "1"})            # turning it off is free
    assert services.settings.allow_lan is False

    client.post("/settings/webhook/new", headers=h, data={"password": "nope"})
    assert not services.settings.webhook_token
    client.post("/settings/paid-yes", headers=h, data={"on": ""})
    assert services.settings.paid_needs_yes is True
    client.post("/settings/paid-yes", headers=h, data={"on": "1"})               # asking again is free
    assert services.settings.paid_needs_yes is True


def test_a_new_mcp_key_needs_the_password(owner, monkeypatch):
    from prometheus import config

    made = []
    monkeypatch.setattr(config, "set_secret", lambda name, value: made.append(name))
    client, services, h = owner
    client.post("/settings/mcp-token", headers=h)
    assert made == []
    client.post("/settings/mcp-token", headers=h, data={"password": PW})
    assert made


def test_a_new_pairing_code_needs_the_password(owner):
    client, services, h = owner
    services.settings.features = dict(getattr(services.settings, "features", {}) or {})
    r = client.post("/api/v3/remote/pairing-code", headers=h)
    assert r.status_code in (403, 409) and "code" not in r.json()


def test_disconnecting_github_needs_the_password(owner, monkeypatch):
    from prometheus.web import pages_v3

    gone = []
    client, services, h = owner
    monkeypatch.setattr("prometheus.config.delete_secret", lambda name: gone.append(name))
    r = client.post("/api/v3/connections/github/disconnect", headers=h)
    assert r.status_code == 403 and gone == []
    assert pages_v3                                                                # module stays importable


def test_approving_a_script_or_laptop_control_needs_the_password(owner):
    client, services, h = owner
    ran = []
    services.approvals.register("code_run", lambda payload: ran.append(1) or "ran")
    aid = services.approvals.request("code_run", "Run a script", {"code": "print(1)"})
    r = client.post(f"/api/v3/approvals/{aid}", headers=h, data={"decision": "approve"})
    assert r.status_code == 403 and ran == []
    assert "type=\"password\" name=\"password\"" in client.get("/v3/approvals").text
    r = client.post(f"/api/v3/approvals/{aid}", headers=h, data={"decision": "approve", "password": PW})
    assert r.status_code == 200 and ran == [1]
    # an everyday kind still needs only the tap
    services.approvals.register("open_link", lambda payload: "opened")
    aid = services.approvals.request("open_link", "Open a page", {"url": "https://example.com"})
    assert client.post(f"/api/v3/approvals/{aid}", headers=h, data={"decision": "approve"}).status_code == 200


def test_allowing_laptop_control_in_the_chat_needs_the_password(owner):
    client, services, h = owner
    ran = []
    services.approvals.register("laptop_action", lambda payload: ran.append(1) or "pressed")
    chat = services.store.create_chat("t")
    aid = services.store.add_approval("laptop_action", "press keys", {"action": "press_keys", "keys": "delete"},
                                      chat_id=chat, inline=True)
    assert client.post(f"/ask/{aid}", headers=h, data={"decision": "allow"}).status_code == 403 and ran == []
    assert client.post(f"/ask/{aid}", headers=h, data={"decision": "allow", "password": PW}).status_code == 204
    assert ran == [1]
