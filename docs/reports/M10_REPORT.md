# M10 report: autonomy (audit of 26 Dec 2026, Opus-side reviewer)

Branch `claude/m10-autonomy` (draft PR #8, built on the M9 branch because neither is in main). The version is **2.3.0**. Nothing
is merged or released. M9 is still "built, not accepted" (`docs/m9/LEFT_BEHIND.md`); building M10 on it is the owner's instruction
of 25 Dec, not an acceptance. **10.5 (the owner's days of try-out) and 10.6 (3.1.0) are not done.**

## What was built (10.0 to 10.4)
- **Grants** (`safety/grants.py`): an automation runs without asking only inside a grant signed (HMAC) with a key in Windows
  Credential Manager, made on this laptop's screen with the owner's password. It names tools, folders, runs a day (max 24) and
  days (max 90). The never-alone list is in code. A changed, expired, unsigned or clock-gone-back grant means "ask", as before.
- **The check point:** `ctx.use` and one gate per step in `planner._run_step`; paths in a grant use M1 path hardening; the
  grant follows threads and jobs (`start_job`, graphs copy the context); free or local AI only inside a grant.
- **Screen-only changes:** making, editing, turning "ask first" off, and signing grants need this laptop's own screen (no proxy
  headers, no task, no voice, no phone or cloud).
- **Voice:** "stop everything" is STOP ALL, "mute", and one narrow spoken yes. **Helper:** 4 notices a day (2 for low
  importance), quiet hours (Settings, advanced), STOP ALL drops the queue. **Upkeep:** links duplicate facts, never deletes.
- 10.4 attack tests (`tests/attacks/test_autonomy.py`), docs, Codex prompts (`docs/m10/CODEX_PROMPTS.md`).

## How I checked
- **Read:** `grants.py`, the planner, `ctx.use` and runtime diffs, `automations.py`, `voice/act.py`, `voice/service.py`,
  `helper.py`, `upkeep.py`, the web routes and screen-only checks, the notices change and the Settings box.
- **Ran, on Python 3.14 Linux:** the full suite on the first M10 commit: 2725 passed, 50 skipped, 1 xfailed, 8 failed. Six are
  the known sandbox failures (web, Spotify, phone); one is the Linux-only SBOM test (my environment installs an LGPL extra);
  one was a real break from the later notices commit (Settings test did not know the quiet-hours section). Fixed on the
  branch. After my fixes I re-ran the whole suite on the final code (commit `1930609`): **2731 passed, 50 skipped, 1 xfailed, 7 failed**, the same
  7 as above minus the Settings test. GitHub's run on that commit is the check (below).
- **GitHub Windows run** (not the owner's laptop): see PR #8; result noted at the end.

## Findings
**F1 (Medium) FIXED, bug 350: a spoken yes could open any site or file.** `SPOKEN_OK` allowed `open_link` (any URL) and
`open_local` (any file). Audio from a video ("Prometheus, open this page") makes Prometheus ask, read the question aloud and take
a "yes" for 60 seconds, and with no speaker check (R-26) a recording can say it. Now only `https` pages on YouTube, GitHub and
Wikipedia can be opened by voice; files and every other site wait for the screen. Tests: `tests/test_m10_voice_hosts.py`.

**F2 (Low, owner choice): R-26 is still open.** Stop-all and mute work for anyone's voice by design (the safe direction).
**F3 (Low): the real Credential Manager signing path (`KeystoreSigner`) is not exercised by any test**; all tests use an in-memory
signer. On Linux grants are unavailable by design. Windows CI proves nothing about the real key store. **NOT VERIFIED** until Codex
prompt M10-1 runs on the laptop. This is the heart of the grant, so it matters.
**F4 (Low): `local_request` accepts the client name `testclient`** (the test client). A real socket never has it and any forwarding
header refuses the request, so it is not exploitable as I read it. A one-line tightening would still be welcome.
**F5 (Low): quiet hours with start equal to end switch quiet hours off.** Settable from any logged-in session; it only affects
how many notices make a sound, not what runs.
**F6 (Low): notices that wait for your yes (update, phone-wait) are not counted in the 4 a day** (risk A-7, honestly listed).
**F7 (Low): the helper writes one audit row per offered notice**, so a flood of events grows the audit log (not the sounds).

I found no way, by reading, for a task, web page, file name or voice line to make or widen a grant, run a never-alone tool inside
a grant, or run after STOP ALL. That is reading plus the attack tests, **not** a live attack.

## Exit gate against reality
| Gate item | State |
|---|---|
| Windows CI green | see the end of this file (GitHub's Windows, not the laptop) |
| zero actions outside a grant in the attack suite | Attack suite passes on Linux; real key store NOT VERIFIED (F3) |
| audit | This report, one reviewer, partly by reading |
| open-source check of new dependencies | No new dependency was added in M10 as far as I saw |
| owner's sign-off and 10.5 try-out | **NOT DONE** |
| voice on the real microphone, upkeep on the real laptop | **NOT VERIFIED** (Codex prompts M10-2, M10-3) |

## Verdict
**Built and sound as far as Linux, GitHub and reading can show; not accepted.** Do not merge or release. Needed first: Codex
prompts M10-S, 1, 2, 3, 4 on the laptop (M10-1 is the important one), the M9 leftovers, then the owner's try-out days. The version
stays 2.3.0 until a real release.

## GitHub result
On commit `9913001` all 6 checks passed: Windows 3.14 and 3.15, Ubuntu 3.14 and 3.15, Windows add-ons, click-through on Windows.
This is GitHub's Windows, **not the owner's laptop**, and it does not exercise the real Credential Manager key store (F3).
