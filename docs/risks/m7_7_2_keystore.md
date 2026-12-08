# Step 7.2 (Windows Credential Manager): Risks and Shortcuts

Everything below was observed directly in [keystore.py](../../prometheus/safety/keystore.py), [config.py](../../prometheus/config.py), [test_m7_keystore.py](../../tests/test_m7_keystore.py), and the laptop move on `2026-12-06`.

---

## Things Not Made Cleanly / Shortcuts Taken

### 3. UTF-8 stored in `CredentialBlob` breaks viewing/editing in Windows Control Panel GUI
- **Where:** [keystore.py](../../prometheus/safety/keystore.py#L88-L90) and `_decode_blob` ([keystore.py](../../prometheus/safety/keystore.py#L76-L80)).
- **Why:** Windows caps `CredentialBlobSize` at `2560` bytes (`CRED_MAX_CREDENTIAL_BLOB_SIZE`), while Prometheus allows keys up to `2000` ASCII characters (`_KEY_VALUE` in [config.py](../../prometheus/config.py#L216)). Encoding in UTF-16LE would fail on keys longer than `1280` characters, so UTF-8 was chosen to fit all `2000`-char keys.
- **Why it isn't clean / risk:** Windows' Control Panel Credential Manager UI expects UTF-16LE for generic credential passwords. Opening and saving/editing a `Prometheus/*` entry by hand in Windows Control Panel will corrupt how Prometheus decodes it. Keys must only be changed inside Prometheus or via `config.set_secret`.

## Operational Risks on This Laptop Right Now

### 6. Your Start Menu app (`%USERPROFILE%\Prometheus-`) cannot see your 11 API keys right now
- **What happened:** Your real `%LOCALAPPDATA%\Prometheus\.env` was cleared (`# Keys were moved to Windows Credential Manager.`), and all 11 keys (`OPENROUTER_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `GITHUB_TOKEN`, `NVIDIA_NIM_API_KEY`, `MCP_SERVER_TOKEN`, `GROQ_API_KEY`, `ELEVENLABS_API_KEY`, `OLLAMA_CLOUD_API_KEY`, `COARENA_API_KEY`, `SKILLS_LIBRARY_TOKEN`) were moved into Windows Credential Manager.
- **Risk:** `%USERPROFILE%\Prometheus-` (where your Start Menu shortcuts point) is still on branch `main` (`1e489dc`), which has **no Credential Manager support** and only reads `.env`. Launching Prometheus from the Start Menu right now will behave as if no API keys are configured until step 7.2 is merged to `main` and pulled into `%USERPROFILE%\Prometheus-` (or you launch from `%USERPROFILE%\prometheus-m5`).

### 9. Things not live-checked end-to-end after the real key move
- **AI/MCP/GitHub runtime from the laptop:** We verified all 11 moved keys via SHA-256 digest read-back (`config.get_secret`, `keystore.read`, `config.saved_secret_values`) and ran the full `pytest` suite (`2249 passed`), **but** did not launch the desktop UI from `prometheus-m5` afterward to send a live AI chat, GitHub request, or voice request using the Credential Manager keys.
- **Keys longer than `2560` bytes / non-ASCII keys:** Rejected cleanly by [keystore.py](../../prometheus/safety/keystore.py#L89-L90) in mocked unit tests; not hit by any of the 11 laptop keys.
- **No direct key-change audit row:** `config.set_secret` / `delete_secret` / `migrate_env_to_keystore` do not write entries into SQLite `audit_log`.

### 10. A long key saved on 8 Dec between two fixes is read short — **Low** (review Q57)
- A key over 2560 bytes saved by the code between `603b8cb` (Q22) and `4406eab` (Q47) has no header, so it is now read
  as its first 2560 bytes only. The laptop never ran that code (its last check was at `59865c7`), and no key of the
  owner's is that long today, so nothing is expected to be affected. If a long key (calendar links, Google client)
  ever looks cut off, save it again in Settings → Keys.

## Closed

### 5. `migrate_env_to_keystore()` is never triggered automatically on app start
- **Where:** `app.py` / `cli.py` (untouched per build boundaries).
- **Risk:** On a fresh update or after restoring an older encrypted M6 backup (which writes `.env` back into `data_dir()`), Prometheus does not automatically run `migrate_env_to_keystore()`. Plaintext `.env` keys will remain on disk until someone calls `migrate_env_to_keystore()` explicitly (`get_secret()` will keep reading `.env` silently as fallback).

---
- **Closed 8 Dec 2026 (Q1, reviewer): runs once at start, recorded by name, said once.**

### 7. Future encrypted backups (`backup.py`) will NOT contain your keys
- **Where:** [backup.py](../../prometheus/backup.py#L92-L118).
- **Risk:** `build_zip()` only backs up files under `data_dir()`. Now that `.env` holds only a comment line and the real keys live in Windows Credential Manager (outside `data_dir()`), any backup created after `2026-12-06` will **not** include your API keys, tokens, or `BACKUP_KEY` if restored onto another Windows PC. (Older M6 encrypted backups still contain the sealed old `.env`.)
- **Closed 8 Dec 2026 (Q2, reviewer): the keys go into the backup sealed with the backup key and come back on restore.**

### 2. Custom `PROMETHEUS_HOME` outside `pytest` shares the real `Prometheus/` keys
- **Where:** [keystore.py](../../prometheus/safety/keystore.py#L11) (`TARGET_PREFIX = "Prometheus/"`) and [config.py](../../prometheus/config.py#L220-L238).
- **Risk:** If you run a second isolated test/staging server on Windows with `PROMETHEUS_HOME=<temp_folder>` (outside `pytest`) and call `set_secret` or `delete_secret`, it reads/overwrites/deletes your real `Prometheus/<KEY_NAME>` keys in Windows Credential Manager because `TARGET_PREFIX` is global per Windows account, not scoped by `data_dir()`.
- **Closed 8 Dec 2026 (Q5, reviewer): another data folder gets `Prometheus-<hash>/`; the usual one keeps `Prometheus/`.**

### 4. `saved_secret_values()` and `get_secret()` silently swallow `OSError`
- **Where:** [config.py](../../prometheus/config.py#L286-L289) and [config.py](../../prometheus/config.py#L389-L392).
- **Risk:** If Windows Credential Manager ever raises an OS error (for example `ERROR_ACCESS_DENIED` or locked session store) during `CredEnumerateW` or `CredReadW`:
  - `get_secret()` silently falls back to `.env`/`os.environ` (returns `None` if `.env` was cleared) without telling the owner why.
  - Worse, `saved_secret_values()` catches `OSError` with `pass` — meaning if `CredEnumerateW` fails, [secrets.py](../../prometheus/safety/secrets.py#L40-L47)'s `find_secrets()` secretly loses awareness of stored keys until the next call succeeds (only built-in regex patterns like `sk-ant-...` would still match).
- **Closed 8 Dec 2026 (Q6, reviewer, the scanner part): the last good list is used, and with none outgoing text and Cloudroom uploads are refused; `get_secret`'s fallback is Q23.**

### 1. `pytest` bypasses Credential Manager by default (`PYTEST_CURRENT_TEST`)
- **Where:** [config.py](../../prometheus/config.py#L228) (`if os.environ.get("PYTEST_CURRENT_TEST") and os.environ.get("PROMETHEUS_TEST_KEYSTORE") != "1": return False`).
- **Why this shortcut was taken:** Three existing tests (`test_v11_models.py`, `test_v11_review.py`, `test_v18_backup.py`) expect `.env` files on disk and overwrite/delete `OPENROUTER_API_KEY`, `ANTHROPIC_API_KEY`, and `GITHUB_TOKEN`. Editing old tests or `conftest.py` was outside step 7.2's allowed files, and letting `pytest` write to `Prometheus/*` on your laptop would wipe your real keys.
- **Why it isn't clean:** Any test run inside `pytest` silently tests `.env` instead of Windows Credential Manager unless `PROMETHEUS_TEST_KEYSTORE=1` is set.
- **Proper fix:** Add an `autouse` fixture in `tests/conftest.py` that points `keystore.TARGET_PREFIX` to a unique temporary prefix (`PrometheusTest-<id>/`) for every test and updates the 3 legacy `.env` assertions.
- **Closed 8 Dec 2026 (Q4, reviewer): on Windows every test uses Credential Manager under its own prefix; GitHub windows-latest green on 61d047d.**

### 8. `webhook_token` (finding F28) is still in plaintext `settings.json`
- **Where:** `data_dir() / "settings.json"` (read/written by `routes.py` and `server.py`).
- **Risk:** Anyone who can read `settings.json` can still read the webhook secret token; moving it required editing `routes.py` and `server.py`, which were outside step 7.2's scope.
- **Closed 8 Dec (reviewer, R-19): the webhook token moved to the keys as WEBHOOK_TOKEN.**
