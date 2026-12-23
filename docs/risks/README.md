# Risks

Every known risk in Prometheus that is **still open**, in plain words, one file per area. Started 7 Dec 2026 (Opus)
from the M7 7.0 findings (`docs/m7/M7_PLAN.md`), the threat model (`docs/security/THREAT_MODEL.md`) and
`docs/missing.md`.

Each risk says:
- **How bad:** High (someone could run code, take keys or act as you), Medium (private data could leak, or an
  action could happen without a clear yes), Low (annoying or misleading, nothing taken).
- **What could happen**, in one or two sentences.
- **What protects you today.**
- **What would close it**, and **who decides**: a planned M7 step, a bug fix, or the owner's choice.

When a risk is closed, move it to the "Closed" list at the end of its file with the date and the commit, rather
than deleting it. A new risk gets the next free number (R-1, R-2, …).

**Per-task rule:** After every task, add or update its risk file here listing shortcuts, gaps, or untested paths.

| File | Area | Open |
|---|---|---|
| [updates.md](updates.md) | Self-update | 1 |
| [asking-and-permissions.md](asking-and-permissions.md) | When Prometheus asks before acting | 9 |
| [stop-record-undo.md](stop-record-undo.md) | STOP ALL, the activity record, undo | 6 |
| [login-and-remote.md](login-and-remote.md) | Login, phone, cloud copy, webhook | 7 |
| [ai-and-outside-text.md](ai-and-outside-text.md) | Tricks hidden in text, voice, learning | 6 |
| [money-and-models.md](money-and-models.md) | Paid AI and the $1 / $4 line | 3 |
| [not-verified.md](not-verified.md) | Things never run on Windows or the laptop | 4 |
| [m7_docs_round3.md](m7_docs_round3.md) | M7 docs round (changelog, missing list, plan ticks) | 3 |
| [m7_7_1_permissions.md](m7_7_1_permissions.md) | M7 step 7.1 (per-project permissions) | 11 |
| [M7_7.6_remember_me.md](M7_7.6_remember_me.md) | M7 step 7.6 (remember-me login) | 4 |
| [m6_pc_and_phone_control.md](m6_pc_and_phone_control.md) | M6 6.4a & 6.5 (PC & mobile-mcp control) | 6 |
| [m6_laptop_check.md](m6_laptop_check.md) | M6 laptop check gaps | 6 |
| [m7_7_2_keystore.md](m7_7_2_keystore.md) | M7 step 7.2 (Windows Credential Manager) | 9 |
| [m7_7_7_leak_check.md](m7_7_7_leak_check.md) | M7 step 7.7 (Has my password leaked?) | 5 |
| [m7_7_5_attacks.md](m7_7_5_attacks.md) | M7 step 7.5 (Attack suite A1–A40) | 4 |
| [m7_laptop_check.md](m7_laptop_check.md) | M7 live laptop check | 4 |
| [m8_8_1_layers.md](m8_8_1_layers.md) | M8 8.0 test set and 8.1 memory layers | 6 |

**The three biggest today (22 Dec, M7 closing audit):** R-1 (updates run unsigned code with no yes, your choice), R-41
(the laptop check ran before most M7 fixes, so they are not verified on the laptop), R-26 (anyone who says the wake
phrase gives orders, your choice). R-2 (asking checked in one place) is now Low; R-25 is Medium (GitHub's Windows runs
pass, the laptop doesn't yet).
