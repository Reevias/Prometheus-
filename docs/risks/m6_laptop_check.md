# M6 Laptop Check (`prometheus-v3` at `d3b4cbb`): Risks and Unverified Parts

From [M6_LAPTOP_CHECK.md](file:///C:/Users/saive/prometheus-m5/docs/m6/M6_LAPTOP_CHECK.md):

1. **`pc_control` missing from `GET /v3/agents` on live server startup:** `prometheus/agents/__init__.py` does not import `prometheus.pc_control.agent` before `prometheus/app.py` copies `dict(REGISTRY)` into `Orchestrator` (only `prometheus/orchestrator/registry.py` imports it later).
2. **Unlocked desktop actions not live-verified:** Windows was on the lock screen (`GetForegroundWindow() == 0`), so `PCControlAgent` paused for approvals cleanly, **but** live mouse click and typing into Notepad failed with `Desktop has no active foreground window`.
3. **Real phone (`mobile-mcp` and Android remote UI) not tested during this check:** `adb devices -l` was empty at check time (`mobile-mcp` returned `The phone isn't connected right now`), so live phone screen reading, tapping, and tapping the Android remote-control UI could not run.
4. **Physical Wi-Fi off not toggled:** `Wi-Fi` was the laptop's only `Up` network adapter, so only simulated offline storage outbox + local server routes were tested rather than shutting off the real Wi-Fi adapter.
5. **Real Render Cloudroom not configured (`cloudroom_url` empty):** Cloudroom move/sandbox execution ran against a local `cloudroom_server` started from the clone on `127.0.0.1:8066`, not a real Render deploy.
6. **Running from the clone requires `PYTHONPATH`:** Running the installed `.venv` Python without `PYTHONPATH=C:\Users\saive\prometheus-m5` fell back to `C:\Users\saive\Prometheus-`.
