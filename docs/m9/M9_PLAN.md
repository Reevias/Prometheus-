# M9 plan: Evaluation and release (7 Dec 2026)

Status: **plan written 7 Dec 2026.** M9 starts after M8's audit is accepted by the owner (PLAN.md rule 3).
Steps 9.1 to 9.6 are M9 in `docs/PLAN.md`. 9.0 (one checklist of the owner's checks) and 9.7 (the owner's check day)
carry out PLAN.md's exit gate "the owner tries it on the laptop"; nothing new is built. Work on `prometheus-v3`.

## Where each step stands (22 Dec 2026, branch `claude/m9-evaluation-release`, draft PR #4)
Roles changed on 22 Dec: one builder (Sonnet) built every step the plan gave to Opus and Antigravity except what needs the
real laptop; Opus audits and writes the report. "Built" never means "verified on the laptop".

| Step | Built | Not done / NOT VERIFIED |
|---|---|---|
| 9.0 checklist | `OWNER_CHECKLIST.md` | Opus completeness check |
| 9.1 e2e, health, stress | 15 stories, `prometheus health` + System → Health, `m9_stress.py` (Linux run passed) | stress and one-hour soak **on the laptop** (prompts 3, 3b) |
| 9.2 speed | `m9_measure.py` | measuring on the laptop (prompt 2), goals shown to the owner and a yes, tuning, "after" numbers: **nothing tuned** |
| 9.3 accessibility | own audit in the browser tests (laptop + phone sizes), fixes, keyboard and motion tests | NVDA pass (prompt 5); axe-core not used (MPL-2.0, needs the owner's yes) |
| 9.4 diagnostics | GPU through Windows counters + DXGI name (ctypes), "n/a" when unreadable, Copy a report | Windows calls on a real laptop (prompt 4); GitHub's Windows run only proves they don't crash |
| 9.5 look sign-off | `m9_gallery.py`, gallery of 38 pictures made on Linux | pictures on the laptop's fonts (prompt 6); the owner's "OK" |
| 9.6 packaging | SBOM + licence check, install manifest, SHA-256 list, Release workflow wired, `install.md`, `KNOWN_LIMITS.md` | first real Release run (Setup.exe, APK, Android part of the SBOM) |
| 9.7 check day | prompts and checklist | the day itself |
| 9.8 audit and 3.0.0 | not started (Opus) | version stays 2.3.0 until then |

## Owner's answers (7 Dec 2026)
- **Version:** the release is **3.0.0**, raised only once every release check passes (step 9.8).
- **Owner's checks:** one combined checklist of every check still owed from M2 to M8 (laptop, phone, Render), done in
  one sitting with Antigravity's help. Bugs found are fixed before the release.
- **Speed goals:** measure first on the laptop, then Opus proposes goals and shows the owner before tuning.
- **Signing:** Setup.exe stays unsigned (free). The install guide shows Windows' "More info → Run anyway" step, and the
  release lists each file's SHA-256 so it can be checked.

## Still waiting on the owner (from CLAUDE.md)
- The repository must be **public** (or have Actions minutes) for the Release workflow to build Setup.exe and the APK.
- Optional: `ANDROID_KEYSTORE` and `ANDROID_KEYSTORE_PASSWORD` secrets, so new APKs install over old ones.

## What M9 gives the owner
A tested, measured, accessible Prometheus 3.0 with an installer for the laptop and an APK for the phone, a list of
every part and its licence, honest known limits, and one day where the owner checks everything for real.

## Steps

| # | Step | What "done" means |
|---|---|---|
| 9.0 | **One checklist for the owner** | `docs/m9/OWNER_CHECKLIST.md`: every check still owed from M2–M8, grouped (laptop, phone, Render, voice), each with what to do and what should happen, in plain words. |
| 9.1 | **End-to-end, stress tests, health checks** | Tests that use Prometheus like the owner does, from start to finish (chat → plan → tools → approvals → jobs → memory → stop). Stress: many jobs, long chats, big folders, a 1-hour run without leaks. A health page/command that checks every part and says plainly what's wrong. |
| 9.2 | **Speed on the 8 GB laptop** | Measured on the laptop: start-up time, idle RAM, RAM under load, first-answer time, search time. Goals agreed with the owner; tuned; measured again with real numbers before and after. |
| 9.3 | **Accessibility** | WCAG 2.2 level AA on every page (desktop and phone): keyboard-only use, visible focus, screen-reader labels, colour contrast with the 7 colours, text size. Automatic checks in the browser tests, plus a real screen-reader pass (NVDA, free) on the laptop. |
| 9.4 | **Diagnostics polish** | System page and health readings polished; GPU load on built-in graphics read through Windows DXGI (shows "not available" honestly where it can't be read). Real readings only. |
| 9.5 | **Final look sign-off** | Screenshots of every page, desktop and phone, light of real data, in one gallery; the owner signs off or lists changes. |
| 9.6 | **Packaging** | Setup.exe and APK built by the Release workflow; SBOM (every component and its licence); install manifest; SHA-256 of each file; known limits; install guide with the unsigned-file step. |
| 9.7 | **The owner's check day** | The owner goes through `OWNER_CHECKLIST.md` with Antigravity; results written in it; every failure becomes a bug and is fixed; failed checks run again. |
| 9.8 | **Release audit and 3.0.0** | Fresh-session audit of the whole release; version raised to 3.0.0; CHANGELOG; `docs/reports/M9_REPORT.md`; the owner runs Release. |

**Exit gate** (from PLAN.md): release checks met (all tests, Windows CI, end-to-end and stress, speed goals,
accessibility AA, SBOM and licences); limits written down; the owner has tried it on the laptop (9.7). Merging into
main and publishing the Release stay the owner's decision.

## Work for each step
Each builder does the items in order; code changes with a failing test first.

### 9.0 One checklist for the owner (builder: Sonnet · completeness check: Opus)
1. Read every `docs/m*/M*_LAPTOP_CHECK.md`, report and plan for checks marked NOT VERIFIED, failed, partial or "laptop
   check to come", plus CLAUDE.md's "Not yet checked on real hardware" (shortcut, APK, clap, ElevenLabs voice).
2. Write `docs/m9/OWNER_CHECKLIST.md`: grouped by laptop, phone, Render, voice; each line: what to do, what should
   happen, a box for passed / failed / note. Plain words, short.
3. Put the slow set-up items first (Render set-up, phone USB debugging) so the day goes smoothly.
4. Opus checks nothing was missed and says so in the file.

### 9.1 End-to-end, stress tests, health checks (Opus designs and builds e2e · Antigravity builds stress on the laptop)
1. Opus: 10–15 end-to-end stories in the browser tests, each a real use (for example "plan my exam week", "find that
   repo and add it as a skill", "stop everything mid-task"), with fake AI answers so they're repeatable.
2. Opus: a health check (`prometheus health` and the System page): database, keys present (not their values), models
   reachable, Ollama/fastembed, disk space, jobs stuck, Render link, phone link; each with a plain fix.
3. Antigravity: stress tests: 50 queued jobs, a 2,000-message chat, indexing a 5,000-file folder, a 1-hour soak with
   RAM sampled every minute; real numbers written down; a leak is a bug.

### 9.2 Speed on the 8 GB laptop (Antigravity measures · Opus sets goals and tunes)
1. Antigravity: measure start-up, idle RAM, RAM under load, first-answer time, search time, page load; three runs each;
   say what else was open.
2. Opus: propose goals from the numbers; **show the owner and wait for a yes**.
3. Opus: tune the slowest parts (lazy loading, caching, fewer start-up imports); no feature removed to win.
4. Antigravity: measure again the same way; before/after table in this plan.

### 9.3 Accessibility (builder: Sonnet · screen-reader pass: Antigravity)
1. Sonnet: add automatic accessibility checks (axe-core, MPL-2.0, licence check first; test-only) to the browser
   tests for every page, desktop and phone size.
2. Sonnet: fix what they find: labels, roles, focus order and outline, keyboard use of the orbital core, command bar,
   slash palette and every dialog, contrast (adjust only how the 7 colours are paired, not the colours).
3. Sonnet: respect "reduce motion" for the wave and orbit animations.
4. Antigravity: on the laptop, with NVDA (ask before installing), go through Home, chat, approvals, Agents, Memory and
   Settings by keyboard and screen reader; list problems; Sonnet fixes them.

### 9.4 Diagnostics polish (builder: Antigravity · review: Opus)
1. GPU load on built-in graphics through DXGI/Windows performance counters (`ctypes`, no new package); "not available"
   when it can't be read; never a made-up number.
2. System page: plain labels, units, what each reading means; health check results (9.1) shown here.
3. "Copy a report" button: a diagnostics text with no keys, no personal data (secret scanner run on it).

### 9.5 Final look sign-off (builder: Sonnet · owner signs)
1. A script that opens every page at desktop and phone size with pretend data and saves screenshots.
2. A gallery page (or folder) of them, in order.
3. The owner looks and replies "OK" or a list of changes; small changes fixed; big ones go to `docs/ideas-after-m10.md`.

### 9.6 Packaging (Opus: SBOM, manifest, release workflow · Sonnet: guide and known limits)
1. Opus: SBOM in CycloneDX format listing every Python, npm (mobile-mcp) and Android component with its licence
   (generator test-only; licence check first); fails the build if a licence isn't allowed by AGENTS.md.
2. Opus: install manifest (what is installed where); Release workflow builds Setup.exe and APK, writes SHA-256 files,
   attaches SBOM and manifest. Checked on GitHub's Windows run once Actions can run.
3. Sonnet: `docs/install.md`: install from Setup.exe (with the "More info → Run anyway" step and how to check the
   SHA-256), the APK, first start, the cloud copy (Render).
4. Sonnet: `docs/KNOWN_LIMITS.md`: every leftover risk and limit from the M1–M8 reports, in plain words.

### 9.7 The owner's check day (owner with Antigravity · fixes: Opus and Sonnet)
1. The owner and Antigravity go through `OWNER_CHECKLIST.md` in order, writing passed / failed / note.
2. Each failure: Antigravity writes a short bug note (what happened, steps); Opus fixes logic bugs, Sonnet fixes
   page/text bugs, each with a failing test first.
3. Failed checks run again after the fixes, until they pass or the owner accepts them as a known limit.

### 9.8 Release audit and 3.0.0 (Opus, a fresh session · writing: Sonnet)
1. Independent audit of the release: all tests, Windows CI, e2e and stress results, speed goals met, accessibility,
   SBOM and licences, security (M7 attack suite still green), known limits honest.
2. Fixes with a failing test first.
3. Version raised to 3.0.0 in one commit only after every check passes; CHANGELOG 3.0.0 section.
4. Sonnet: `docs/reports/M9_REPORT.md` and the M9 row in CLAUDE.md.
5. The owner merges into main and runs Release (or pushes tag `v3.0.0`).

## Who does what
**Opus designs the tests, tunes speed and builds the release machinery; Antigravity measures, stresses and checks on
the real laptop and phone; Sonnet builds the checklist, accessibility fixes, screenshots and the guides.** Nobody audits
their own work.

| Work | Model | Why |
|---|---|---|
| 9.0 owner checklist | **Sonnet** writes, **Opus** checks it's complete | Plain-words writing. |
| 9.1 end-to-end tests, health check | **Opus** | Designs what "works" means. |
| 9.1 stress tests | **Antigravity** | Real laptop numbers. |
| 9.2 measuring | **Antigravity** | Real laptop. |
| 9.2 goals and tuning | **Opus** | Knows where time goes. |
| 9.3 accessibility checks and fixes | **Sonnet** | Pages. |
| 9.3 screen-reader pass | **Antigravity** | NVDA on the laptop. |
| 9.4 diagnostics, GPU | **Antigravity** | Windows API on the real laptop. |
| 9.5 screenshots gallery | **Sonnet** | Pages. |
| 9.6 SBOM, manifest, release workflow | **Opus** | Licence and build risk. |
| 9.6 install guide, known limits | **Sonnet** | Writing. |
| 9.7 check day | **Owner + Antigravity**; fixes Opus/Sonnet | Real hardware. |
| 9.8 release audit | **Opus** (fresh session) | Independent. |

## Order and who works when
| Round | Antigravity (laptop) | Sonnet | Opus | Start when |
|---|---|---|---|---|
| 1 | 9.2 measure (before) | 9.0 owner checklist | 9.1 end-to-end tests and health check; checks 9.0 | M8 accepted |
| 2 | 9.1 stress tests; 9.4 diagnostics | 9.3 accessibility checks and fixes | 9.2 goals (owner's yes), then tuning | Round 1 pushed |
| 3 | 9.3 screen-reader pass; 9.2 measure (after) | 9.5 gallery; 9.6 guide and known limits | 9.6 SBOM, manifest, release workflow | Round 2 pushed |
| 4 | **9.7 check day with the owner** | Fixes from check day (pages, text) | Fixes from check day (logic); reviews 9.3, 9.4 | Round 3 pushed; owner ready |
| 5 | — | Report | Fresh-session release audit; 3.0.0 | All checks pass |

Files don't overlap inside a round: Opus in tests/e2e, health check, performance code and the release workflow;
Antigravity in stress tests, diagnostics and measurements; Sonnet in pages, CSS, docs. Shared files (`CHANGELOG.md`,
`docs/bugs.md`, `docs/missing.md`): `git pull` first, own lines only, keep both on a clash.

## Workflow for every step
1. The builder does `git pull`, writes failing tests first (for code), then the change, until they pass.
2. Full suite (`/home/user/venv314/bin/python -m pytest -q`, or `python -m pytest -q` on the laptop) plus browser tests.
3. Push to `prometheus-v3`; GitHub `windows-latest` run must be green.
4. A different model reviews; findings fixed with a failing test first; tick the step; short report to the owner.
Never force-push; never touch main; ask before installing anything; never fake results or measurements.
