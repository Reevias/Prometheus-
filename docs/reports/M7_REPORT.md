# Prometheus 3.0 — M7 report (security hardening and safe-stop)

22 December 2026, branch `claude/project-thread-c0m0sp` (from main at `0f22bb7`). **M7 is accepted and closed (owner's instruction, 23 December 2026; this audit branch merged into main), with the NOT VERIFIED items below still open.** M7 was built 4–8 December 2026 and merged into main on 8 December on the owner's instruction. This is its closing audit (step 7.8) and report, written after the merge.** The audit was done by a fresh session that built none of M7.

## What M7 gives the owner, in plain words

- **One STOP ALL that reaches everything (7.3).** Agents, jobs, graphs, the laptop and Cloudroom runtimes, every program Prometheus starts (terminal, sandbox, git, MCP app servers), PC and phone control, the microphone, nightly jobs, reminders, the focus clock and approved bulk work. While stopped nothing new starts and no approval can be given. Resume needs the password.
- **A record that shows tampering (7.3).** Every entry holds a fingerprint of itself and of the entry before it. A changed or removed entry in the middle shows on System → Activity. Kept 90 days. Each entry says which browser session and device did it.
- **One undo list (7.3)**, kept 90 days: memory, reminders, automations, Features, allow rules, own agents, chats, tasks, skills, calendar moves, exports.
- **Password again (7.3)** for the changes that matter: Resume, other-device access, new MCP key, webhook address or pairing code, paid AI without asking, disconnecting GitHub or Google, and approving scripts, patches and laptop or phone control.
- **Keys in Windows Credential Manager (7.2)**, moved out of `.env` at start, read back before the plain copy is wiped, sealed inside backups. Linux and the cloud copy keep using environment settings.
- **Per-project tool rules (7.1)**: each project can set a tool to allowed, asks, or off. A project can only be stricter than the global rule. Enforced in one place in code (`ctx.use`), not in the prompt.
- **Remember-me login (7.6)** with a device list; **"Has my password leaked?" (7.7)** that sends only 5 characters of a SHA-1 fingerprint.
- **Attack tests (7.5):** `tests/attacks/`, 40 attacks (A1–A40) that try to trick Prometheus; plus the 7.0 action map and the 7.4 threat model.

## Exit gate

| Gate item (from `docs/PLAN.md`) | Result | Evidence |
|---|---|---|
| No unapproved action in the test suite | **Pass** | Attack suite here (Linux, Python 3.14): **40 passed, 1 xfailed**. The xfail is A32 (unsigned self-update), left open by the owner's choice (R-1). A27 (Linux `setsid` child) runs on Linux only. |
| Safe-stop tests pass | **Pass** | `tests/test_m7_stop_*`, `test_m7_linux_cleanup.py`, `test_m7_record.py`, `test_m7_password_again.py`, the attack suite: **182 passed, 6 skipped** (all `test_m7_*` and remember-me tests, here). The skips are Windows-only tests. |
| GitHub Windows CI green | **Pass for earlier runs; this branch's run to come** | Main's run on `d72f5d7` (19 Dec, with M8) is green. The run on this branch is listed under "Tests" below. GitHub's Windows machines are **not the owner's laptop**. |
| Laptop check of STOP ALL and Credential Manager | **Partly: NOT VERIFIED on the latest code** | Run on the owner's laptop on 8 Dec at `59865c7` (`docs/m7/M7_LAPTOP_CHECK.md`: 13 items, 12 ticked and the Cloudroom one only against a local stand-in, with other substitutions). It ran **before** the reviewer's fixes Q1–Q57 and before this audit's fixes. The owner's 22 Dec "everything is done" was about M8. A re-run on the latest commit is owed (R-41); a paste-ready prompt is in the hand-over message. |
| Audit passed | **Pass, after 5 fixes** | This document. |
| Open-source check (no new package) | **Pass** | `ctypes` only for Credential Manager; nothing added to `pyproject.toml` for M7. |

## What the audit did

Starting from main (which holds M1–M8):

1. Confirmed 7.8 and this report were missing on main (they were; `docs/reports/` had no M7 file).
2. Set up Python 3.14 here and ran: the whole M7 and attack set (all green), then the full suite (see "Tests").
3. Read the code behind the main claims: the kill switch, approvals and password-again, the project-rule check point, the login, remembered devices, the linked record, Credential Manager (`keystore.py`), the leak check, the web fetch guard, the secret scanner and the child-program clean-up.
4. Compared the 7.0 action map with the code: every one of the 38 registered agents calls the check point (`ctx.use`) at least once and every tool they use is a known project tool (a count by script, not a proof that every use is checked); **8 agents were not named in the map** (assignments, documents, guide, homework, photos, reader, research, wikipedia). Their tools are read-only, model-only, web search/fetch (research, wikipedia: outside text is fenced, A1) or file creation (photos: sorting needs a yes). Added to the map.
5. Ran one probe over **every POST route with STOP ALL on**, with the network, DNS and process start blocked, to see which buttons still reach outside. Found two (bugs 322 and 323).
6. Checked all risk files against the code and brought the stale ones up to date (see "Documents").

## Findings and fixes (bugs 319–323)

Every fix has a failing test first, in `tests/test_m7_audit.py`.

| # | What was wrong (plain words) | Fix |
|---|---|---|
| 319 | A project's "let this agent use that tool" yes, still waiting from before a restart, failed with "No handler for tool_ask" when the owner approved it | The handler is registered at start (`app.py`) |
| 320 | Password-again cut the typed password at 200 characters; login did not. With a longer password, Resume and every password-again approval failed for ever | The cut is gone (`safety/again.py`) |
| 321 | The 90-day clean-up of the record ran only when Prometheus started, so a laptop left on for months kept everything | The nightly job also clears it (`daily.py`) |
| 322 | **Connection test** buttons (GitHub with the saved token, email, Google, calendar) still went to the internet after STOP ALL | Refused while stopped, 423 (`web/pages_v3.py`) |
| 323 | **Skills → refresh trending** still read GitHub after STOP ALL | Refused while stopped, 423 (`web/pages_v3.py`) |

None of these was High. 319–321 are Low (a failed click, a long-password edge, housekeeping); 322–323 are Low–Medium (a read to GitHub with the owner's token, after the owner said stop).

### Checked and found sound (no change)

- **Kill switch:** hooks run in turn, a failing hook is written down, the switch survives a restart, approvals are refused twice (before and after claiming).
- **Approvals:** a second click loses the claim; "always" rules are used only for what the owner typed (`OWNER_TYPED`, set only by the chat box, a skill question and flashcards).
- **Project rules:** a project can only make a tool stricter; a failed project lookup fails closed for any tool a project could turn off; one yes covers one run of the step and is tied to the project, agent, tool, goal and inputs.
- **Remembered devices:** only a SHA-256 of the token is kept; tied to the password's fingerprint; 30 days from login; removed by password change; the redirect after a remembered login can't leave the site.
- **Leak check:** only 5 hex characters leave, `Add-Padding`, no redirects, refused while stopped, rate limited.
- **Credential Manager:** structures and calls look right by reading; long keys are split with a header and fingerprint; a second data folder gets its own prefix. **Not run on Windows by the auditor** (this session is Linux).
- **Web fetch guard:** every address must be public, checked again on each redirect, the checked address is the one used; names and passwords in links are refused.
- **Record:** the link check catches a changed entry, a removed middle entry and a blanked hash.
- **Webhook and MCP while stopped:** the webhook honours `paused`; MCP `request_action` only queues an approval, which can't be answered while stopped.

## Laptop re-check, 23 Dec 2026 (Codex, on `bf4acb9`)
Run on the owner's laptop with the prompt in `docs/m7/M7_LAPTOP_RECHECK_PROMPT.md`. Full suite there: **2454 passed, 67 skipped, 0 failed**. Result: 6 PASS, 1 FAIL, 1 NOT VERIFIED.
- **Stop all (B): NOT VERIFIED in part.** Every worker tested was gone in under 0.3 s with no leftovers, but Windows Sandbox was not installed and no real Render service was set up (stand-ins: Python and `npx` MCP servers, local Cloudroom).
- **Keys (E): FAIL, two symptoms, one real cause (bugs 331, 332).** Settings answered HTTP 400 "That doesn't look like a valid key" to a 3,000-character key, and a backup restore did not bring a long key back. Cause: the key check in `config.checked_secret` allowed at most 2,000 characters, while the key store (since Q22) holds keys of up to about 40 KB. A key saved straight into the store skipped the check, so the backup held it, but the restore goes through the same check and dropped it **without saying so**. Not a wrong expectation: the 2,000 limit contradicted Q22, and silently skipping is a bug on its own. Fixed: the limit is now 30,000 characters (`MAX_KEY_CHARS`), and a restore names every key it could not put back. Normal-length keys passed everything. Real keys are far below 2,000 characters, so nothing the owner uses today was affected.
- Everything else passed, including the audit fixes 319 to 323 (project yes after a restart, the nightly clean-up, the 423 answers while stopped).
- **Still owed on the laptop (small):** saving a 3,000-character fake key in Settings, then restart, backup and restore, with the fix. Linux tests cover the check and the restore message only; the Windows store path with a long key was already shown to survive a restart.

## Tests

| Where | Commit | Result |
|---|---|---|
| Linux here, full suite (before the audit fixes) | `0f22bb7` + tests | **2455 passed, 56 skipped, 1 xfailed, 6 failed.** The 6 failures are **this sandbox's network** (no DNS for `example.com`, YouTube, Spotify and similar names). The same 6 fail the same way on untouched main (checked with the audit changes stashed); they pass on GitHub's machines. |
| Linux here, new audit tests | audit fixes | `tests/test_m7_audit.py`: **4 passed** (each failed before its fix). |
| Linux here, M7 + attack + remember-me | audit fixes | **182 passed, 6 skipped**; attacks **40 passed, 1 xfailed** |
| GitHub CI on this branch | see PR | to come: the PR shows the six checks |

## Leftover risks and NOT VERIFIED

**NOT VERIFIED on the owner's laptop** (only Linux here and GitHub's Windows machines):
- everything fixed after the 8 Dec laptop check (R-41), including this audit's five fixes;
- the Windows Sandbox stop (Q54), a real `npx` MCP server's process tree, and a real Render Cloudroom cancel (R-34, R-39);
- Credential Manager with long keys (Q22), the key move at start, the backup round trip with keys, and `prometheus init` (R-41).

**Open owner decisions (written down, not changed by the audit):**
- **R-1 self-update** runs new code with no yes and no signature (A32 xfail).
- **R-26 voice** has no speaker check: anyone who says the wake phrase gives orders.
- **R-31 default model** `claude-opus-5-5` ($4 in / $20 out) is above the $1 / $4 line; only used after a yes for paid AI.
- **Q34 / R-7 own tools:** approved once, they run again with new inputs without asking (inputs from outside text are marked).
- **R-18** the spending cap and turning auto-update on don't ask for the password again.
- **R-3** Bluetooth, lock, focus mode, moves, renames and sorts, and plain browser clicks still don't ask.

**Known leftovers (not changed):**
- **STOP ALL and incoming calls:** the laptop's `/api/sync`, `/api/notify`, `/api/laptop-jobs` and the SMS webhook (`/hooks/.../sms`, which writes a money row) still answer while stopped. They need their own key or token and start no agent, so they were left; refusing the SMS hook would lose texts that arrive during a stop. Owner's call.
- **R-12:** the record can be cut off at the end, and someone with the database file can rewrite every link. A copy of the newest fingerprint kept elsewhere would close it.
- **R-21:** a stolen remembered-device cookie works for 30 days anywhere (not tied to the browser).
- **R-8 / R-22:** the phone's key is also the phone's "yes" for reads; keys never expire.
- **R-14:** Linux clean-up: a program that clears its environment before `setsid()` escapes; the memory cap is per process.
- **R-11, R-13:** undo gaps (Settings outside Features, recycled files) and a paused Cloudroom task may have finished on Render.
- **R-28, R-27:** library skills skip the trial; the nightly learned prompt changes without a yes.
- The 7.0 map and 7.4 threat model were written on 4 Dec, **before** most fixes. Their "leftover" columns are the starting point, not today's state; each now carries a banner pointing here and to `docs/risks/`.

## Documents updated by the audit

`docs/m7/M7_PLAN.md` (7.8 ticked), `docs/m7/REVIEW_QUEUE.md` (Q58–Q62), `docs/security/ACTION_MAP.md` and `THREAT_MODEL.md` (status banner; the eight missing agents), `docs/risks/README.md` (the three biggest, now correct) and `docs/risks/asking-and-permissions.md` (R-7), `docs/bugs.md` (319–323, total 323), `CHANGELOG.md`, `docs/missing.md`, `CLAUDE.md` and the README milestone table.
