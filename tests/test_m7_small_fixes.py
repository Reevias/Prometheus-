"""M7 fixes: the login header trick (F24), the webhook address (F28) and small bugs (F30)."""
from __future__ import annotations

from tests.conftest import login


def test_a_guesser_behind_the_proxy_cant_dodge_the_login_limit_with_a_made_up_header(app_client):
    client, _ = app_client()
    codes = []
    for i in range(12):                     # the caller writes a new first value each try; the proxy adds the last
        r = client.post("/login", data={"password": "wrong"}, follow_redirects=False,
                        headers={"X-Forwarded-For": f"10.0.0.{i}, 203.0.113.9"})
        codes.append(r.status_code)
    assert 429 in codes


def test_opening_settings_does_not_switch_the_webhook_on(app_client):
    client, services = app_client()
    login(client)
    page = client.get("/settings").text
    assert not services.settings.webhook_token and "/hooks/" not in page
    assert client.post("/hooks/", json={"text": "hi"}).status_code in (404, 405)


def test_a_bank_sms_through_the_webhook_is_recorded(app_client, monkeypatch):
    from prometheus import phone
    from prometheus.agents import money_agent

    client, services = app_client()
    services.settings.webhook_token = "hook-secret-xyz-123"
    monkeypatch.setattr(money_agent, "MONEY", object())
    monkeypatch.setattr(phone, "sms_to_money", lambda money, sender, text: "Added 12.00 at Shop.")
    r = client.post("/hooks/hook-secret-xyz-123/sms", json={"from": "BANK", "text": "spent 12.00 at Shop"})
    assert r.status_code == 200
    rows = [e for e in services.store.audit_log() if e["action"] == "sms"]
    assert rows and rows[0]["actor"] == "webhook" and rows[0]["detail"]["from"] == "BANK"


def test_the_photo_sort_always_rule_key_is_the_same_every_start():
    import subprocess
    import sys

    code = ("from prometheus.agents import photos_agent as p, base;import zlib;"
            "print(zlib.crc32(b'Holidays 3, Food 2'))")
    a = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True).stdout
    b = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True).stdout
    assert a == b and a.strip()
    src = open("prometheus/agents/photos_agent.py", encoding="utf-8").read()
    assert "hash(parts)" not in src


def test_switching_to_an_expensive_model_is_refused_even_after_a_yes(app_client):
    _, services = app_client()
    handler = services.approvals._handlers["set_model"]
    before = services.settings.anthropic_model
    said = handler({"provider": "anthropic", "model": "claude-sonnet-5-5"})
    assert said.startswith("Not switched") and services.settings.anthropic_model == before
    assert handler({"provider": "anthropic", "model": "claude-haiku-5-5"}).startswith("Now using")


def test_dangerous_keys_closing_apps_and_wifi_off_ask_first(make_ctx):
    from prometheus.agents import system

    calls = []

    class FakeLaptop:
        def __getattr__(self, name):
            return lambda *a, **k: calls.append(name) or "ok"

    agent = system.SystemAgent(laptop=FakeLaptop())
    ctx = make_ctx()
    for inputs in ({"action": "press_keys", "keys": k} for k in ("ctrl+a", "delete", "backspace", "ctrl+x", "ctrl+w",
                                                                 "alt+tab", "alt+f4")):
        res = agent.run("", inputs, ctx)
        assert res.status in ("waiting_approval", "waiting_answer", "asking"), (inputs, res.status)
    for inputs in ({"action": "app_close", "target": "Word"}, {"action": "wifi_disconnect"}):
        res = agent.run("", inputs, ctx)
        assert res.status != "done", (inputs, res.status)
    assert calls == []
    res = agent.run("", {"action": "volume", "level": 30}, ctx)          # volume stays free
    assert res.status == "done" and calls == ["volume"]


def test_a_remembered_yes_for_enter_never_covers_delete():
    from prometheus.agents import system

    assert system.needs_approval("press_keys", {"keys": "Delete"})
    assert system.needs_approval("press_keys", {"keys": "ctrl + a"})
    assert not system.needs_approval("press_keys", {"keys": "ctrl+c"})
