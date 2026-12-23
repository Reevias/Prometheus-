"""M7 closing audit (7.8, 22 Dec 2026): bugs found by a fresh session. Each test failed before its fix."""
from __future__ import annotations

import time

from prometheus.auth import hash_password
from tests.conftest import login


def test_a_project_yes_can_be_given_right_after_a_restart(app_client):
    """A pending "let this agent use that tool" yes (tool_ask) from before a restart failed with "No handler"
    until some step asked again, because only the asking code registered the handler."""
    client, services = app_client()
    approval_id = services.store.add_approval("tool_ask", "let research use web search", {"fp": "x"})
    result = services.approvals.resolve(approval_id, True)
    assert not result.startswith("Failed"), result
    assert services.store.approval(approval_id).status == "approved"


def test_password_again_works_for_a_long_password(app_client):
    """Login accepts any length, but password-again cut the typed password at 200 characters, so someone with a
    longer one could log in and never Resume or approve laptop control."""
    long_pw = "long-passphrase-" * 20                      # 320 characters
    client, services = app_client()
    services.settings.password_hash = hash_password(long_pw)
    h = {"X-CSRF-Token": login(client, long_pw)}
    client.post("/kill", headers=h)
    assert services.killswitch.is_set
    r = client.post("/kill/reset", headers=h, data={"password": long_pw})
    assert r.status_code == 200 and not services.killswitch.is_set


def test_the_nightly_job_clears_the_record_older_than_90_days(app_client):
    """The 90-day clean-up ran only when Prometheus started, so a laptop that stays on for months kept everything."""
    client, services = app_client()
    store = services.store
    store.audit("test", "very_old", {})
    store._write("UPDATE audit_log SET created = ? WHERE action = 'very_old'", (time.time() - 100 * 86400,))
    from prometheus.daily import DailyJobs

    runner = DailyJobs(services, clock=lambda: "2026-12-22")
    runner._run_jobs = lambda done, s, st: None          # only the housekeeping is under test
    runner.run_once()
    assert not [e for e in store.audit_log(500) if e["action"] == "very_old"]


def test_connection_tests_and_trending_refresh_send_nothing_while_stopped(app_client, monkeypatch):
    """Two buttons still went out to the internet (GitHub, with the saved token) after STOP ALL."""
    import httpx

    client, services = app_client()
    h = {"X-CSRF-Token": login(client)}
    client.post("/kill", headers=h)
    sent = []

    def blocked(*a, **k):
        sent.append(1)
        raise OSError("probe")

    monkeypatch.setattr(httpx.Client, "send", blocked)
    for path in ("/api/v3/connections/github/test", "/api/v3/skills/trending/refresh"):
        r = client.post(path, headers=h)
        assert r.status_code == 423, (path, r.status_code)
    assert not sent


def test_a_long_key_is_accepted_and_a_backup_restore_says_what_it_could_not_put_back(tmp_home):
    """Laptop re-check, 23 Dec: Settings refused a 3,000-character key ("doesn't look like a valid key") though the
    key store holds long keys, and a restore dropped it without a word."""
    import pytest

    from prometheus import config

    assert config.checked_secret("ANTHROPIC_API_KEY", "k" * 3000) == "k" * 3000
    with pytest.raises(ValueError):
        config.checked_secret("ANTHROPIC_API_KEY", "k" * (config.MAX_KEY_CHARS + 1))


def test_restore_names_a_key_it_could_not_put_back(tmp_home, tmp_path, monkeypatch):
    import json

    from prometheus import backup, config

    monkeypatch.setattr(config, "_use_keystore", lambda: False)
    code = backup.set_up()
    salt, key = backup._stored_key()
    sealed = backup.encrypt_bytes(json.dumps({"OPENROUTER_API_KEY": "sk-or-test-key-123",
                                              "GITHUB_TOKEN": "bad token with spaces"}).encode(), salt, key)
    data = tmp_path / "restored"
    data.mkdir()
    assert backup._restore_keys(sealed, code, data) == 1
    assert backup.SKIPPED_KEYS == ["GITHUB_TOKEN"]
