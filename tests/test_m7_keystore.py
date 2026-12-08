"""Step 7.2: Keys in Windows Credential Manager (ctypes CredWriteW/CredReadW/CredDeleteW)."""
from __future__ import annotations

import os
import sys
import uuid

import pytest

WIN = sys.platform == "win32"


def _enable_keystore(monkeypatch, prefix: str):
    from prometheus.safety import keystore

    monkeypatch.setattr(keystore, "TARGET_PREFIX", prefix)
    monkeypatch.setenv("PROMETHEUS_TEST_KEYSTORE", "1")
    return keystore


class FakeCredStore:
    """In-memory Windows Credential Manager stand-in so Linux CI runs the full flow too."""

    def __init__(self, fail_save: set[str] | None = None, corrupt_read: set[str] | None = None):
        self.items: dict[str, str] = {}
        self.fail_save = set(fail_save or ())
        self.corrupt_read = set(corrupt_read or ())

    def available(self) -> bool:
        return True

    def save(self, name: str, value: str, prefix: str = "Prometheus/") -> None:
        if name in self.fail_save:
            raise OSError(f"Could not save key {name} (simulated Windows error 5).")
        self.items[f"{prefix}{name}"] = value

    def read(self, name: str, prefix: str = "Prometheus/") -> str | None:
        val = self.items.get(f"{prefix}{name}")
        if val is not None and name in self.corrupt_read:
            return val + "-corrupted"
        return val

    def delete(self, name: str, prefix: str = "Prometheus/") -> bool:
        return self.items.pop(f"{prefix}{name}", None) is not None

    def list_names(self, prefix: str = "Prometheus/") -> list[str]:
        return sorted(k[len(prefix):] for k in self.items if k.startswith(prefix))

    def read_all(self, prefix: str = "Prometheus/") -> dict[str, str]:
        return {k[len(prefix):]: v for k, v in self.items.items() if k.startswith(prefix)}


@pytest.mark.skipif(not WIN, reason="needs native Windows Credential Manager")
def test_windows_keystore_roundtrip_and_names():
    from prometheus.safety import keystore

    prefix = f"PrometheusTest-{uuid.uuid4().hex[:12]}/"
    assert keystore.available() is True
    # the shared test setup gives every test its own prefix (review Q4); the app's own default is "Prometheus/"
    assert keystore.TARGET_PREFIX.startswith("PrometheusTest-")
    key_name = "OPENROUTER_API_KEY"
    secret = "sk-or-v1-test-" + uuid.uuid4().hex
    try:
        keystore.save(key_name, secret, prefix=prefix)
        assert keystore.read(key_name, prefix=prefix) == secret
        assert keystore.list_names(prefix=prefix) == [key_name]
        # Overwriting replaces the existing value cleanly
        secret2 = "sk-or-v1-updated-" + uuid.uuid4().hex
        keystore.save(key_name, secret2, prefix=prefix)
        assert keystore.read(key_name, prefix=prefix) == secret2
        assert keystore.read_all(prefix=prefix) == {key_name: secret2}
        assert keystore.delete(key_name, prefix=prefix) is True
        assert keystore.delete(key_name, prefix=prefix) is False
        assert keystore.read(key_name, prefix=prefix) is None
    finally:
        for n in list(keystore.list_names(prefix=prefix)):
            keystore.delete(n, prefix=prefix)


@pytest.mark.skipif(not WIN, reason="needs native Windows Credential Manager")
def test_config_uses_real_windows_keystore_when_enabled(tmp_home, monkeypatch):
    from prometheus import config
    from prometheus.safety import secrets

    prefix = f"PrometheusTest-{uuid.uuid4().hex[:12]}/"
    ks = _enable_keystore(monkeypatch, prefix)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("MCP_CUSTOM_APP", raising=False)

    val = "sk-or-realcred-" + uuid.uuid4().hex
    mcp_val = "mcp-tok-real-" + uuid.uuid4().hex
    try:
        config.set_secret("OPENROUTER_API_KEY", val)
        config.set_secret("MCP_CUSTOM_APP", mcp_val)

        # Stored in Windows Credential Manager, NOT in .env
        assert ks.read("OPENROUTER_API_KEY", prefix=prefix) == val
        assert ks.read("MCP_CUSTOM_APP", prefix=prefix) == mcp_val
        env_file = config.data_dir() / ".env"
        assert not env_file.exists() or val not in env_file.read_text(encoding="utf-8")

        assert config.get_secret("OPENROUTER_API_KEY") == val
        assert config.get_secret("MCP_CUSTOM_APP") == mcp_val

        # Secret scanner still knows keys stored only in Windows Credential Manager
        saved = config.saved_secret_values()
        assert val in saved and mcp_val in saved
        assert "one of your saved keys" in secrets.find_secrets(f"leak: {mcp_val}")

        config.delete_secret("OPENROUTER_API_KEY")
        assert config.get_secret("OPENROUTER_API_KEY") is None
        assert ks.read("OPENROUTER_API_KEY", prefix=prefix) is None
    finally:
        for n in list(ks.list_names(prefix=prefix)):
            ks.delete(n, prefix=prefix)


def test_migrate_env_to_keystore_success_overwrites_env_and_keeps_backups_encrypted(tmp_home, monkeypatch, caplog):
    from prometheus import backup, cloudroom_storage, config
    from prometheus.memory.store import Store
    from prometheus.safety import keystore, secrets

    fake = FakeCredStore()
    monkeypatch.setattr(keystore, "available", fake.available)
    monkeypatch.setattr(keystore, "save", fake.save)
    monkeypatch.setattr(keystore, "read", fake.read)
    monkeypatch.setattr(keystore, "delete", fake.delete)
    monkeypatch.setattr(keystore, "list_names", fake.list_names)
    monkeypatch.setattr(keystore, "read_all", fake.read_all)
    monkeypatch.setattr(config, "_use_keystore", lambda: True)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)

    k1 = "sk-or-migrate-" + uuid.uuid4().hex
    k2 = "ghp_migrate_" + uuid.uuid4().hex
    env_path = config.data_dir() / ".env"
    env_path.write_text(f"OPENROUTER_API_KEY={k1}\nGITHUB_TOKEN={k2}\n", encoding="utf-8")

    # Old M6 cloudroom storage backup created before migration contains only encrypted bytes
    st = Store(tmp_home.data / "m.db")
    cs = cloudroom_storage.Storage(st, tmp_home.data / "outbox", key=lambda: (b"s" * 16, b"k" * 32))
    cs.queue("private", "old_note", f"token={k2}".encode("utf-8"))
    blobs = list((tmp_home.data / "outbox").glob("*.blob"))
    assert len(blobs) == 1
    assert blobs[0].read_bytes().startswith(backup.MAGIC2)
    assert k2.encode("utf-8") not in blobs[0].read_bytes()

    with caplog.at_level("DEBUG"):
        res = config.migrate_env_to_keystore()

    assert res["moved"] == ["OPENROUTER_API_KEY", "GITHUB_TOKEN"]
    assert res["failed"] == []
    assert env_path.exists()
    after_env = env_path.read_text(encoding="utf-8")
    assert k1 not in after_env and k2 not in after_env
    assert "OPENROUTER_API_KEY" not in after_env and "GITHUB_TOKEN" not in after_env

    # Keys still work and are still caught by the secret scanner
    assert config.get_secret("OPENROUTER_API_KEY") == k1
    assert config.get_secret("GITHUB_TOKEN") == k2
    assert k1 in config.saved_secret_values()
    assert secrets.secret_problem(f"send {k1}")

    # Old M6 backup file still sealed without plaintext secrets
    assert blobs[0].read_bytes().startswith(backup.MAGIC2)
    assert k2.encode("utf-8") not in blobs[0].read_bytes()

    # Never log or expose secret values
    text_dump = repr(res) + caplog.text
    assert k1 not in text_dump and k2 not in text_dump


def test_migrate_env_partial_failure_keeps_failed_key_in_env_and_reports_name_only(tmp_home, monkeypatch, caplog):
    from prometheus import config
    from prometheus.safety import keystore

    fake = FakeCredStore(fail_save={"ANTHROPIC_API_KEY"}, corrupt_read={"GEMINI_API_KEY"})
    monkeypatch.setattr(keystore, "available", fake.available)
    monkeypatch.setattr(keystore, "save", fake.save)
    monkeypatch.setattr(keystore, "read", fake.read)
    monkeypatch.setattr(keystore, "delete", fake.delete)
    monkeypatch.setattr(keystore, "list_names", fake.list_names)
    monkeypatch.setattr(keystore, "read_all", fake.read_all)
    monkeypatch.setattr(config, "_use_keystore", lambda: True)

    k_ok = "sk-or-good-" + uuid.uuid4().hex
    k_fail = "sk-ant-fail-" + uuid.uuid4().hex
    k_bad_read = "AIzaBadRead" + uuid.uuid4().hex[:20]
    env_path = config.data_dir() / ".env"
    env_path.write_text(
        f"OPENROUTER_API_KEY={k_ok}\nANTHROPIC_API_KEY={k_fail}\nGEMINI_API_KEY={k_bad_read}\n",
        encoding="utf-8",
    )

    with caplog.at_level("DEBUG"):
        res = config.migrate_env_to_keystore()

    assert res["moved"] == ["OPENROUTER_API_KEY"]
    failed_names = [item["name"] for item in res["failed"]]
    assert failed_names == ["ANTHROPIC_API_KEY", "GEMINI_API_KEY"]

    remaining = env_path.read_text(encoding="utf-8")
    assert "OPENROUTER_API_KEY" not in remaining and k_ok not in remaining
    assert f"ANTHROPIC_API_KEY={k_fail}" in remaining
    assert f"GEMINI_API_KEY={k_bad_read}" in remaining

    # Every key still works (moved one from keystore, failed ones from .env)
    assert config.get_secret("OPENROUTER_API_KEY") == k_ok
    assert config.get_secret("ANTHROPIC_API_KEY") == k_fail
    assert config.get_secret("GEMINI_API_KEY") == k_bad_read

    # Read-back mismatch must clean up any bogus keystore copy and stay in .env
    assert fake.read("GEMINI_API_KEY") is None
    assert "ANTHROPIC_API_KEY" in res["message"] and "GEMINI_API_KEY" in res["message"]

    # Secret values must never appear in report, message, or logs
    dumped = repr(res) + caplog.text
    assert k_ok not in dumped and k_fail not in dumped and k_bad_read not in dumped


def test_linux_or_non_windows_keeps_env_and_skips_keystore(tmp_home, monkeypatch):
    from prometheus import config
    from prometheus.safety import keystore

    monkeypatch.setattr(keystore, "available", lambda: False)
    monkeypatch.setenv("PROMETHEUS_TEST_KEYSTORE", "1")
    monkeypatch.setenv("GITHUB_TOKEN", "ghp-env-only")

    assert config._use_keystore() is False
    config.set_secret("OPENROUTER_API_KEY", "sk-or-linux-1234")
    assert (config.data_dir() / ".env").read_text(encoding="utf-8") == "OPENROUTER_API_KEY=sk-or-linux-1234\n"
    assert config.get_secret("OPENROUTER_API_KEY") == "sk-or-linux-1234"
    assert config.get_secret("GITHUB_TOKEN") == "ghp-env-only"

    res = config.migrate_env_to_keystore()
    assert res["moved"] == []
    assert "OPENROUTER_API_KEY=sk-or-linux-1234" in (config.data_dir() / ".env").read_text(encoding="utf-8")


def test_cloud_role_keeps_environment_path(tmp_home, monkeypatch):
    from prometheus import config
    from prometheus.safety import keystore

    monkeypatch.setattr(keystore, "available", lambda: True)
    monkeypatch.setenv("PROMETHEUS_TEST_KEYSTORE", "1")
    config.save_settings(config.Settings(role="cloud"))
    assert config._use_keystore() is False


def test_keystore_oversized_value_fails_without_leaking_value(monkeypatch):
    from prometheus.safety import keystore

    monkeypatch.setattr(keystore, "available", lambda: True)
    huge = "secret-" + ("x" * (keystore.MAX_BLOB_BYTES * keystore.MAX_PARTS + 20))   # longer than 16 parts (Q22)
    with pytest.raises(keystore.KeystoreError) as exc_info:
        keystore.save("CALENDAR_LINKS", huge, prefix=f"PrometheusTest-{uuid.uuid4().hex[:8]}/")
    assert huge not in str(exc_info.value) and "CALENDAR_LINKS" in str(exc_info.value)
