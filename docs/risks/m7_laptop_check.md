# M7 Live Laptop Check: Risks, Shortcuts, and Unverified Paths

From [M7_LAPTOP_CHECK.md](../m7/M7_LAPTOP_CHECK.md) run on `2026-12-08` against `prometheus-v3` (`59865c7`):

## R-37 Isolated `PROMETHEUS_HOME` temp data folder used instead of owner's live `memory.db`
- **Where:** Live test server started with a temporary `PROMETHEUS_HOME` so test logins, approvals, and `test` audit rows would not pollute `%LOCALAPPDATA%\Prometheus`.
- **What wasn't checked:** Your own real `%LOCALAPPDATA%\Prometheus\memory.db` audit-chain check on `/v3/system?tab=activity` wasn't queried directly by this harness.

## R-38 Installed Start Menu copy (`%USERPROFILE%\Prometheus-`) still on `main`
- **What could go wrong:** Because all 11 real keys were moved out of `.env` into Windows Credential Manager and the Start Menu app runs `main` (pre-7.2), launching Prometheus from the Start Menu won't find any API keys until M7 merges to `main` and `%USERPROFILE%\Prometheus-` is pulled.

## R-39 Windows Sandbox, real `npx` Node MCP child, and real Render Cloudroom remain NOT VERIFIED live
- **What was substituted:** Sandbox stop test used `use_windows_sandbox=False` (`run_locked` Python); MCP server stop test used a Python stdio process rather than `npx` Node; Cloudroom cancel ran against a local `cloudroom_server` on `127.0.0.1:8068` because `cloudroom_url` is unset.

## R-40 HTML/API check vs real Chromium click on Resume password modal
- **What was checked:** Verified `/v3/system` renders `data-api="/kill/reset" data-password="..."`, `/static/v3/app.js` uses `<input type="password">`, `/v3/approvals` renders `<input type="password" name="password">`, and HTTP POSTs reject bad passwords (`403`); did not open Edge interactively in `M7_LAPTOP_CHECK` (interactive browser flows were verified in `tests/test_remember_me_browser.py` and `tests/test_v3_clickthrough.py`).

## R-41 The laptop check ran before the reviewer's fixes — **Medium** · 7.2/7.6 (added 8 Dec, review Q44)
- **What:** the check ran at `59865c7`, before Q1–Q10 (keys moved at start, backups carrying keys, Prometheus's own
  Credential Manager prefix, the `init` password, POST for push/voice) and the later Q11–Q46 fixes.
- **Not checked on the laptop:** keys still there after a restart, a backup and restore round trip with keys,
  `prometheus init` changing the password. NOT VERIFIED on Windows hardware; GitHub's `windows-latest` runs cover
  the code, not the owner's laptop.
- **Would close it:** the owner (or Antigravity) re-runs those three items on the latest commit after M7 is merged.
