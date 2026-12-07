# M6 6.4a (PC Control) and 6.5 (Phone Control via mobile-mcp): Risks

From [docs/missing.md](file:///C:/Users/saive/prometheus-m5/docs/missing.md) and [CHANGELOG.md](file:///C:/Users/saive/prometheus-m5/CHANGELOG.md):

## 6.4a PC Control (`prometheus/pc_control/`)
1. **Desktop locked during laptop check:** Live unlocked `ImageGrab` screen capture (`OSError: screen grab failed`), `SetForegroundWindow`, live typing into non-password controls, and live `IsPassword` refusal could not be exercised on an unlocked interactive desktop (only verified with unit fakes).
2. **Not registered on `/v3/agents` at startup:** `prometheus/agents/__init__.py` does not import `prometheus.pc_control.agent` before `prometheus/app.py` copies `dict(REGISTRY)` (only `prometheus/orchestrator/registry.py` imports it later).

## 6.5 Phone Control via `mobile-mcp` (`prometheus/phone.py`, `prometheus/agents/phone_agent.py`)
1. **Phone auto-locked mid-check:** Launching Calculator, screenshot (`30,966` bytes), reading `36` controls, one tap, and Home passed on OnePlus Nord 5 (`CPH2707`), **but** multi-tap entry, `type_text`, unlocked Settings/Clock reading, and live password-field refusal were not verified while unlocked.
2. **Action scope limits:** `setting`, `alarm`, `timer`, `message` (SMS), `call`, and `battery` rely on UI navigation / visible elements through `mobile-mcp` rather than direct ADB OS queries; `setting`/`alarm`/`timer` stop after opening the relevant Settings/Clock tab.
3. **One-time `phone_read` handler wiring:** `prometheus/app.py` was left untouched, so the `phone_read` approval handler initializes on the first `PhoneAgent.run()` call rather than at server boot.
4. **External Node server & environment:** Relies on `@mobilenext/mobile-mcp` (`1.0.20`, Apache-2.0) running via `npx`.
