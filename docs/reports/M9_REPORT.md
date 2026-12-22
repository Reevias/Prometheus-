# M9 report: evaluation and release (audit of 22 Dec 2026)

Auditor: Opus-side session, independent of the builder (Sonnet). Branch `claude/m9-evaluation-release`, draft PR #4,
audited at commit `fc5cf7c`. Version is still **2.3.0**. Nothing is merged. Merging needs the owner's OK.

## What I checked, and how
- **GitHub checks on `fc5cf7c`:** all 6 passed (Windows 3.14 and 3.15, Ubuntu 3.14 and 3.15, Windows add-ons, click-through
  on Windows). This is GitHub's Windows, **not the owner's laptop**.
- **Local full suite, run by me on Python 3.14.6 (Linux sandbox, after the builder handed over):** 2611 passed, 49 skipped,
  1 xfailed, **7 failed** in 19 minutes. 6 are the failures the builder named, which need the web, Spotify or a phone
  and pass on GitHub's runners: `test_m5_own_agents` (web fetch), `test_v13_open` x3, `test_v14_apps::test_opener_plays_on_spotify_search`,
  `test_v3_m6_mobile_mcp::test_item4_...`. The 7th, `test_m9_sbom::test_the_real_list_...`, fails only because my environment
  installed the `desktop` extra on Linux, which pulls in `python-xlib` (LGPL); it is not a code bug (Windows and Ubuntu CI
  pass). I did not check on clean main that those 6 also fail there; the builder says they do.
- **Read in full:** `gpu_windows.py`, `diagnostics.py`, `make_sbom.py`, the `release.yml` diff, the telemetry, CLI and
  System-page diffs, `licence_review.json`, `STRESS_RESULTS.md`, the plan status table, the owner checklist headings.
  I did not read every test, template or script line by line.

## Results by step
| Step | Verdict |
|---|---|
| 9.0 owner checklist | Built. Covers R-34, R-35, R-36, R-41, M6 Render and phone, voice, and the owner choices R-1, R-26, R-31, Q34 and the voice licences. Nothing important missing except see F4. |
| 9.1 health check, e2e stories | Built, CI green. Keys are shown by name only. The stress numbers are Linux only. |
| 9.2 speed | Script only. **Nothing measured on the laptop, nothing tuned.** Correct: the owner must approve goals first. |
| 9.3 accessibility | Own checker, run on laptop and phone sizes; axe-core not used (MPL-2.0). **NVDA pass not done.** |
| 9.4 GPU and report | I checked the DXGI and PDH code by reading. COM method slots (EnumAdapters1 = 12, GetDesc1 = 10, Release = 2), the factory IID and the PDH array struct layout are correct. LUID formatting matches the counter names. Unreadable values give None. **Windows calls NOT VERIFIED on a real laptop.** |
| 9.5 gallery | 38 pictures made on Linux. Owner's "OK" owed. |
| 9.6 packaging | SBOM, manifest, SHA-256 and workflow built. A practice Release passed in GitHub. **No real Setup.exe or APK Release has been made**, and the Android part of the SBOM is unproven in a real Release. |

## Findings
**F1 (Medium) FIXED on 22 Dec in the commit after this report: the licence gate let unsigned copyleft through.** `make_sbom.py` marks a
component with a listed exception as `exception` and does not fail, whatever `owner_signed` says (the code never reads
it, and `tests/test_m9_sbom.py` asserts this on purpose). All 7 exceptions are `owner_signed: false`:
phonemizer-fork (GPL-3.0+), espeakng-loader (carries GPL-3.0 espeak-ng), pywebpush, py-vapid, certifi, tqdm (MPL-2.0) and
pystray (LGPL-3.0). So a tagged Release would build and ship these with only a note in `sbom.md`. That contradicts
`AGENTS.md` ("copyleft needs explicit owner sign-off") and the plan's "fails the build". Fix made: `make_sbom.py --require-signed`
fails while any exception has `owner_signed: false`; the Release workflow passes it on a tag push or `publish=true`, and a
practice build (`publish=false`) is not blocked. New tests in `tests/test_m9_sbom.py`. **Effect: a real Release is blocked
until the owner signs each exception in `docs/m9/licence_review.json`** (or removes the package). The voice licence choice
(keep Kokoro or move to a non-GPL voice) stays the owner's. The fix has run only in the local tests so far, not in GitHub's
Release workflow.

**F2 (Medium, unproven): possible memory growth.** The 8-minute Linux soak flagged 59 MB/hour (limit 40). The builder reads it
as warm-up plus database rows. That is plausible: 96 to 109 MB in the first minute, about 0.9 MB/min afterwards. But
8 minutes cannot separate warm-up from a leak. Treated as **open** until the 1-hour laptop soak (prompt 3b).

**F3 (Low): Android licences are assigned by group prefix**, not read per artifact (`android_licences_by_group`). For the
Google and Jetbrains groups listed this is very likely right, but a new Android dependency from an unlisted group
reads as UNKNOWN and fails, which is the safe direction. Check it against the first real SBOM.

**F4 (Low): `KNOWN_LIMITS.md` does not mention R-25, R-37, R-38 and R-40.** R-25 is superseded by R-41, R-34 and R-36, which are
covered. R-38 (the installed Start Menu copy may not find keys that moved to Credential Manager) and R-37/R-40 (small gaps
in the M7 laptop check) are worth one line each.

**F5 (Low, cosmetic): the report scrubber** replaces the Windows user name anywhere in the text, case-insensitive, so a short
name can also change words that contain it. It errs on the safe side. No secret reaches the report: the report is scanned and refused
if the scanner finds anything.

I found no new bugs in the code I read. I did not run it on Windows.

## Exit gate (PLAN.md) against reality
| Gate item | State |
|---|---|
| all tests, Windows CI | Met on GitHub (6 green). Local re-run by me: not done. |
| end-to-end and stress | E2E met. Stress: Linux only. Laptop: owed. |
| speed goals | **Not met.** Nothing measured on the laptop, no goals agreed. |
| accessibility AA | Own automatic checks pass. NVDA pass owed. |
| SBOM and licences | Built, but F1 open and 2 voice packages need the owner. |
| limits written down | Done (F4 small gaps). |
| owner tried it on the laptop (9.7) | **Not done.** |

**Verdict unchanged by the extra checks:** the full local run matched the builder's report and F1 is fixed in code, but the
gate was already "not accepted" for the laptop and owner items below.

**Overall: M9 is built and sound as far as Linux and GitHub can show, but it is not accepted.** The release gate stays open
until the laptop runs (prompts 2, 3, 3b, 4, 5, 6 in `docs/m9/ANTIGRAVITY_PROMPTS.md`), the owner's check day, and the
owner's decisions: voice licences and exception signing (F1), speed goals, and the other choices in checklist §8. Do not raise the version to
3.0.0 or merge until then.

## What the owner has to do
1. Run the Antigravity prompts in order and report the results back (they are complete and ready to paste).
2. Decide the voice licence question and sign or reject each exception in `docs/m9/licence_review.json`.
3. Make the repository public or give Actions minutes if the real Release must run, then run "Release" (practice first).
4. Do the check day with `docs/m9/OWNER_CHECKLIST.md`. Failures become bugs.
5. Only then: raise to 3.0.0 and merge.
