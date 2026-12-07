# Task Risks and Things Not Done Properly

General folder across all milestones (`M0`–`M10`) and tasks on `prometheus-v3`.

**Rule:** After every task, add or update a `<milestone_or_task>.md` file here listing any shortcuts taken, things not made properly, gaps left open, or untested cases.

| File | Scope | Summary |
|---|---|---|
| [m6_pc_and_phone_control.md](file:///C:/Users/saive/prometheus-m5/docs/risks/m6_pc_and_phone_control.md) | M6 6.4a & 6.5 | Locked-desktop / locked-phone unverified live paths, `pc_control` startup registration, UI-nav phone limits |
| [m6_laptop_check.md](file:///C:/Users/saive/prometheus-m5/docs/risks/m6_laptop_check.md) | M6 laptop check | Locked desktop/phone gaps, `pc_control` missing on `/v3/agents`, Wi-Fi/Render limits, clone `PYTHONPATH` note |
| [m7_7_2_keystore.md](file:///C:/Users/saive/prometheus-m5/docs/risks/m7_7_2_keystore.md) | M7 step 7.2 (Credential Manager) | `pytest` bypass, `PROMETHEUS_HOME` prefix overlap, UTF-8 vs GUI edit, `OSError` fallback, no startup auto-move, Start Menu app on `main` without keys, backup & `webhook_token` gaps |
