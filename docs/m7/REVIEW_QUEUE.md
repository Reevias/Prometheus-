# M7 review queue

Bugs found by anyone, waiting to be fixed. **The reviewer fixes items marked "Reviewer"**: write a failing test first,
fix, run the full suite, push, then tick the item with the date and commit. Builders and Opus add new items at the
bottom with the next number. Also read `docs/risks/` (every builder adds its risks there after each task): fix what
is a plain bug, and leave owner decisions alone.

Never tick an item that wasn't tested. Anything that needs Windows and couldn't be run on Windows: say
**NOT VERIFIED** next to the tick.

| # | Found in | Bug (plain words) | Where | Fix | Who | Done |
|---|---|---|---|---|---|---|
| Q1 | 7.2 | The one-time move of keys out of `.env` never runs by itself: `migrate_env_to_keystore()` is only called by tests. A new install, an updated laptop or a restored backup keeps plain-text keys in `.env` for ever. | `config.py:350`; nothing in `app.py`/`launcher.py` calls it | Run it once at start on a Windows laptop (not the cloud copy, not under pytest), record the result in the audit log (names only), show "moved N keys" once | Reviewer | |
| Q2 | 7.2 | Backups made after the move hold no keys at all (they live in Credential Manager, outside the data folder). Restoring on a new PC loses every key, and nothing warns the owner. | `backup.py:92-118` | Put the keys into the backup **inside the existing encryption** (never plain), and write them back to Credential Manager on restore; a test that a restored backup has its keys and that the zip has no key in plain text | Reviewer | |
| Q3 | 7.2 | Saving, deleting or moving a key isn't recorded. | `config.set_secret`, `delete_secret`, `migrate_env_to_keystore` | One audit row each, key **name** only, never the value (config.py has no store: record from the callers or pass a recorder) | Reviewer | |
| Q4 | 7.2 | Under pytest the keystore is skipped unless `PROMETHEUS_TEST_KEYSTORE=1`, so GitHub's Windows run never tests the Credential Manager path. | `config.py:228` | An autouse fixture in `tests/conftest.py` giving each test its own prefix (`PrometheusTest-<random>/`) and deleting it afterwards; fix the 3 old tests that expect `.env` | Reviewer (Windows part NOT VERIFIED unless run on Windows) | |
| Q5 | 7.2 | A second Prometheus run with another `PROMETHEUS_HOME` (outside pytest) reads, overwrites and deletes the owner's real keys: the prefix is the same for the whole Windows account. | `keystore.TARGET_PREFIX` | Use `Prometheus/` only for the default data folder; any other data folder gets a prefix with a short hash of its path | Reviewer | |
| Q6 | 7.2 | If Credential Manager can't be listed for a moment, the secret scanner silently forgets every saved key and could let one out. | `config.saved_secret_values()` swallows `OSError` | Keep the last good list in memory and use it when listing fails; if there never was one, refuse outgoing text that the scanner can't check, and say why | Reviewer | |
| Q7 | 7.6 | Removing a device or "log out everywhere" is recorded without saying which device. | `server.py` security routes | Put the device name in the audit row | Reviewer | |
| Q8 | 7.0 F24 | Behind the cloud copy's proxy, `/api/sync`, `/api/notify`, `/api/laptop-jobs` and `/api/mcp` think every request is local, so their "this laptop only" check means nothing (the key is still needed). | `server.py` (`local = ... in ("127.0.0.1", ...)`) | Treat a request carrying `X-Forwarded-For`/`Forwarded` as not local | Reviewer | |
| Q9 | 7.0 F29 | `prometheus init` replaces the password without the old one and records nothing. | `cli.py:16-32` | Ask for the old password when one is set (or `--reset` that says clearly what it does), and record it | Reviewer | |
| Q10 | 7.0 F28 | `GET /push/key` and `GET /voice/preview` change things on a plain page load; a link could trigger them. | `routes.py` | Make the changing part a POST with the CSRF check | Reviewer | |
| Q11 | 7.0 F30 | The jobs agent can send private text to web search. | `agents/jobs_agent.py:49-55` | Refuse private inputs for the web search part (same rule as other agents) | Reviewer | |
| Q12 | 7.0 F30 | Screen-agent screenshots go to a cloud AI under an "allowed" class, with no ask. | `agents/screen_agent.py:80-86` | Screenshots are private: local model only, or ask first | Reviewer | |
| Q13 | 7.0 F30 | A lead AI picked by hand and "heavy" model cards skip the ask-before-paid check. | `models/router.py:238, 305` | Same paid check as every other call | Reviewer | |
| Q14 | 7.0 F23 | Text a step passes on (`$stepN.summary`) goes into the next step unmarked, even when it came from a web page. | `orchestrator/planner.py:296-321` | Keep the outside mark when a summary that held outside text is pasted on | Reviewer | |
| Q15 | 7.3 part 1 | **Independent review needed** of Opus's own 4 Dec work (nobody audits their own): commits `747f148`, `c387dd8`, `008e2de`, `c38ef4d`. STOP ALL reaching everything, password again, ask-first keys and recycle, the linked audit record, the small fixes. | see `docs/m7/M7_PLAN.md` Progress | Review; add findings below and fix them | Reviewer | |
| Q16 | 7.2 | **Independent review needed** of Antigravity's 7.2 beyond Q1–Q6 (`ff571a1`, `924392b`). | `safety/keystore.py`, `config.py` | Review; add findings below | Reviewer | |
| Q17 | 7.6 | **Independent review needed** of Sonnet's 7.6 (`860b6ee`, `e1e5d6e`, `c750b91`). | `auth.py`, `server.py` | Review; add findings below | Reviewer | |
