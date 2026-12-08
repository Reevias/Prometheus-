# M7 Live Laptop Check: Risks, Shortcuts, and Unverified Paths

From [M7_LAPTOP_CHECK.md](file:///C:/Users/saive/prometheus-m5/docs/m7/M7_LAPTOP_CHECK.md) run on `2026-12-08` against `prometheus-v3` (`59865c7`):

1. **Isolated `PROMETHEUS_HOME` temp data folder used instead of owner's live `memory.db`**
   - **Where:** Live test server started with a temporary `PROMETHEUS_HOME` so test logins, approvals, and `test` audit rows would not pollute `%LOCALAPPDATA%\Prometheus`.
   - **What wasn't checked:** Your own real `%LOCALAPPDATA%\Prometheus\memory.db` audit-chain check on `/v3/system?tab=activity` wasn't queried directly by this harness.

2. **Installed Start Menu copy (`C:\Users\saive\Prometheus-`) still on `main`**
   - **What could go wrong:** Because all 11 real keys were moved out of `.env` into Windows Credential Manager and the Start Menu app runs `main` (pre-7.2), launching Prometheus from the Start Menu won't find any API keys until M7 merges to `main` and `C:\Users\saive\Prometheus-` is pulled.

3. **Windows Sandbox, real `npx` Node MCP child, and real Render Cloudroom remain NOT VERIFIED live**
   - **What was substituted:** Sandbox stop test used `use_windows_sandbox=False` (`run_locked` Python); MCP server stop test used a Python stdio process rather than `npx` Node; Cloudroom cancel ran against a local `cloudroom_server` on `127.0.0.1:8068` because `cloudroom_url` is unset.

4. **HTML/API check vs real Chromium click on Resume password modal**
   - **What was checked:** Verified `/v3/system` renders `data-api="/kill/reset" data-password="..."`, `/static/v3/app.js` uses `<input type="password">`, `/v3/approvals` renders `<input type="password" name="password">`, and HTTP POSTs reject bad passwords (`403`); did not open Edge interactively in `M7_LAPTOP_CHECK` (interactive browser flows were verified in `tests/test_remember_me_browser.py` and `tests/test_v3_clickthrough.py`).
