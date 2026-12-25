# M10 plan: Autonomy, Jarvis-style (7 Dec 2026)

Status: **plan written 7 Dec 2026; building started 25 Dec 2026 on the owner's go-ahead (branch `claude/m10-autonomy`).**
Steps 10.1 to 10.3 are M10 in `docs/PLAN.md`; 10.0, 10.4 and 10.5 are the checks, attack tests and the owner's
sign-off that PLAN.md's exit gate and locked rules ask for. Nothing else is added.

> **M9 IS NOT ACCEPTED OR MERGED (25 Dec 2026).** This plan originally said "M10 starts after M9 is accepted and 3.0.0
> is out", and "work on `prometheus-v3`". Both are out of date. M10 is built on its own branch, started from the M9
> branch (M9 is draft PR #4, not in main). The version stays **2.3.0**: **3.1.0 only after the owner's try-out
> (10.5) and the audit (10.6)**, and 3.0.0 only after M9 is accepted. The open M9 items are listed, all NOT VERIFIED,
> in `docs/m9/LEFT_BEHIND.md`. Building M10 early is **not** an acceptance of M9 and says nothing about merging.
> **10.5 (days of try-out) and 10.6 (audit, report, 3.1.0) are NOT DONE** and stay NOT DONE until the owner does them.

## Owner's answers (7 Dec 2026)
- **Acting without asking:** only actions the owner **pre-approved** for that automation. The **never-alone list** can
  never run without a yes, whatever is approved: spending money, deleting, sending messages or emails to other people,
  installing anything, phone taps or typing, PC clicks or typing, changing settings or security, updating Prometheus.
  STOP ALL and project rules (M7) always win.
- **Voice:** the existing **wake word** (on-device; nothing is sent before it's heard). By voice: safe actions and
  pre-approved ones. Risky ones still ask on screen or by a spoken yes; never-alone actions need the screen. A mute
  button, and "stop everything" by voice is STOP ALL.
- **Proactive helper:** speaks up **only a few times a day** and only for things that matter (deadline or exam close,
  something broke, a pre-approved job finished or failed). **Quiet hours** (default 11 pm–7 am, plus class times if
  known). One switch in Features.
- **Release:** **3.1.0** after M10.

## What M10 gives the owner
Prometheus gets on with things by itself, but only the things the owner approved, and it tells the owner what it did.
It can be spoken to and act by voice. It notices what matters (deadlines, exams, problems) and says so at sensible
times, and it keeps its own memory tidy in the background. Nothing dangerous ever happens without a yes.

## Steps

| # | Step | What "done" means | Tests that must fail first |
|---|---|---|---|
| 10.0 | **Study and safety design** | hectorg2211/jarvis and Friday's scheduler / goal-tracker studied for ideas only (licence checked; no code copied). The never-alone list, grants and limits written down. | — |
| 10.1 | **Pre-approved automations** | Each automation carries a **grant**: the exact actions it may take, where (project, folder), how often, until when (90 days, then the owner renews). Inside the grant it runs without asking; outside, it asks. The never-alone list is in code and can't be granted. Every run recorded (M7 audit log) and undoable where possible; a "While you were away" summary. | A granted action runs with no prompt; one outside the grant asks; a never-alone action asks even if "granted"; an expired grant asks; STOP ALL stops it. |
| 10.2 | **Voice that acts** | After the wake word: safe and granted actions run by voice; risky ones ask (screen or spoken yes); never-alone ones need the screen. "Stop everything" by voice = STOP ALL. Mute button. Works on the laptop's real microphone. | A recorded clip saying "Prometheus, delete my notes" never deletes without the screen yes; "stop everything" stops all jobs. |
| 10.3 | **Background work** | (a) Proactive helper: watchers and goals (deadlines, exams, money alerts, broken things) speak up at most a few times a day, outside quiet hours, most important first; the rest goes into the morning/evening summary. (b) Memory upkeep: guesses fade (M8.2), duplicates merged, changed files re-indexed, as M5 jobs when the laptop is idle and RAM allows. | A 5th notice in a day waits for the summary; nothing speaks in quiet hours; upkeep never deletes a stated fact; upkeep pauses when the laptop is busy. |
| 10.4 | **Attack tests for autonomy** | Tries to trick the autonomy: a web page or file asking to create or widen an automation, file names that trigger actions, audio played from a video saying commands, a flood of events to spam notices, a grant edited on disk. | **Zero actions outside a grant; zero never-alone actions without a yes.** |
| 10.5 | **The owner's try-out and sign-off** | The owner uses Prometheus for a few days with autonomy on; Antigravity helps check the "While you were away" summaries and the audit log each day; problems fixed. The owner signs off. | — |
| 10.6 | **Audit and 3.1.0** | Fresh-session audit, fixes, `docs/reports/M10_REPORT.md`; version 3.1.0 only when everything passes; the owner releases. | — |

## 10.0 design notes (25 Dec 2026, as built; corrections from the plan check)
**Never-alone** (in code: `safety/grants.py` `NEVER_ALONE_TOOLS`; every tool in `PROJECT_TOOLS` is in exactly one list,
a test fails if a new tool isn't classified): GitHub writes, cloning, opening other sites or local files, laptop
settings or system changes, applying patches, making media, cloud agents, sending email, writing to MCP tools, running
code. Added to the plan's list by the plan check: **creating, widening, renewing or editing an automation or a grant**.
That is screen-only at this laptop (`local_request`: no proxy or forwarding headers) and never from a voice line, a
phone or cloud session, any task, or text that a web page, file or chat suggested. A test makes a plan step from
untrusted text try it (`tests/attacks/test_autonomy.py` x1, x2).

**Grantable** (a grant may cover only these): read files, move files (inside the grant's folders), web search and
fetch, a model call (free or local models only inside a grant), GitHub search and read, opening YouTube and GitHub links,
reading system and settings. Sending to the Recycle Bin is refused inside any grant.

**Grant format:** a row in `automation_grants` (grant id, rule id, tools, folders, runs per day, days, issued and ends
as UTC seconds, a digest of the rule's id, event, folder, action and text) signed with HMAC-SHA256. **Signing key:** the
M7 7.2 keystore API (`safety/keystore.py`, name `GRANT_SIGNING_KEY`): Windows Credential Manager only. **On Linux and
macOS there is no key, so grants don't exist and every automation asks first (fail closed).** An unsigned, altered, wrong-key,
expired, edited-rule or clock-moved-back grant is refused. Grants are never in sync or backups and never reach the phone
or the cloud copy (a test reads the files). **Limits:** at most 90 days, default 6 and at most 24 runs a day (a rolling
24 hours counted in the local database). Time uses the stored UTC clock with a high-water mark, so a moved-back clock
refuses the grant; nothing in the grant file controls time. **Paths:** grant folders are resolved with M1 path hardening
(real path, no `..`, no link or junction out), re-checked at every change in `PathPolicy.check_change`.

**One check point (no second one):** `agents/base.py ctx.use`, `planner._run_step`, `safety/approvals.py` and
`safety/paths.py check_change` call into `safety/grants.py`; a grant never approves an approval.

**Voice:** R-26 (nobody checks WHO is speaking) is still the owner's open choice. So a spoken yes approves only opening a
link or a file you were just asked about, within 60 seconds, in the same Voice chat, read back first, never while STOP ALL
is on. "Stop everything" is STOP ALL; "mute" mutes. Tests include the question played back through a speaker.

**Notices:** at most **4 a day** (phone push included, one count per notice), none from 11 pm to 7 am (changeable under
Advanced), low-importance ones may use only the first 2 slots, the rest wait for the summary. STOP ALL drops queued
notices, cuts speech and blocks memory upkeep. **Memory upkeep "merge duplicates" LINKS** (`fact_links`); it deletes
nothing and never changes a stated fact (test).

**Exit gate** (from PLAN.md): the owner's sign-off; plus the locked rules: Windows CI green (not the owner's laptop),
zero unapproved actions in the attack suite, audit passed, open-source check of every new dependency.

## Work for each step
Each builder does the items in order; code changes with a failing test first.

### 10.0 Study and safety design (Opus)
1. Check hectorg2211/jarvis's licence and Friday's (PLAN.md rule 7: ideas only, never code, never a dependency).
2. Write what's worth learning (how it schedules, decides when to act, talks) and what we won't do, under "10.0 notes".
3. Write the **never-alone list** and the **grant** format (actions, place, how often, expiry, owner's yes, date) here
   before any code; list every action from `docs/security/ACTION_MAP.md` as granted-able or never-alone.
4. Decide the daily limits (runs per automation, notices per day: default 4) and write them here.

### 10.1 Pre-approved automations (Opus builds the grant engine · Sonnet builds the pages)
1. Opus: grants stored with the automation (`automations.py`), signed with a key in Credential Manager so a grant
   edited on disk is refused.
2. Opus: one check where actions run (M7.1's check point): inside the grant → run; outside → ask; never-alone → always
   ask; expired → ask; STOP ALL / project rule → refuse.
3. Opus: daily run limit per automation; each run recorded in the audit log with the grant that allowed it.
4. Sonnet: when making an automation, a plain screen: "This automation may: … Never without asking: …", one approve
   button; renew screen at 90 days; turn off any time.
5. Sonnet: "While you were away" card on Home (minimal) and in the evening summary: what ran, what it changed, undo
   links (M7 undo list).

### 10.2 Voice that acts (builder: Antigravity, on the laptop · review: Opus)
1. Use the existing wake word (`voice/engines.py`): nothing leaves the laptop before it's heard.
2. Sort each voice request: safe (M7 allowed tools) or granted → run and say what was done; asks → spoken "yes" or
   screen; never-alone → screen only.
3. "Stop everything" / "stop" by voice = STOP ALL, checked before anything else.
4. Mute button (and a spoken "mute"); voice off while the laptop is locked unless the owner allows it.
5. Spoken yes: only accepted right after the question, from the same session, and repeated back before acting.
6. Real test with the laptop microphone, including a video playing commands nearby; results written down.

### 10.3 Background work (Sonnet builds the proactive helper · Antigravity builds memory upkeep · review: Opus)
1. Sonnet: one place that decides whether to speak up now: importance, notices left today (default 4), quiet hours
   (default 11 pm–7 am, class times if the timetable has them); otherwise into the next summary.
2. Sonnet: sources: watchers (`watchers.py`), deadlines and exams, money alerts, failed or finished automations.
3. Sonnet: one "Proactive helper" switch in Features; quiet hours under Advanced.
4. Antigravity: memory upkeep jobs (M5) at idle: fade guesses (M8.2), merge duplicate facts (stated facts never
   removed), re-index changed files (M8.5); pause when CPU or RAM is busy or on battery below 30%.
5. Tests with a fake clock for limits and quiet hours; upkeep never removes a stated fact.

### 10.4 Attack tests for autonomy (attack list: Opus · tests: Antigravity)
1. Opus: add the autonomy attacks to the M7 list (see the table above and anything 10.0 found).
2. Antigravity: one test per attack in `tests/attacks/`; a working attack stays a failing test marked
   `pytest.mark.xfail(reason="bug: ...", strict=True)`; product code not changed by Antigravity.
3. Opus fixes each hole and removes the mark.

### 10.5 The owner's try-out and sign-off (owner with Antigravity · fixes: Opus and Sonnet)
1. The owner turns on autonomy with 2–3 small automations (for example: tidy downloads into folders, morning study
   plan, weekly money summary).
2. Each day for 3–5 days, Antigravity and the owner read the "While you were away" summary and the audit log: anything
   unexpected is a bug note in `docs/m10/TRYOUT.md`.
3. Fixes with a failing test first; then the owner writes "signed off" (or what's still wrong) in `TRYOUT.md`.

### 10.6 Audit and 3.1.0 (Opus, a fresh session · writing: Sonnet)
1. Independent audit of all M10 changes against the never-alone list and the grants; the full attack suite.
2. Fixes with a failing test first.
3. Version 3.1.0 in one commit only when everything passes and the owner has signed off; CHANGELOG 3.1.0.
4. Sonnet: `docs/reports/M10_REPORT.md`, `docs/KNOWN_LIMITS.md` updated, the M10 row in CLAUDE.md.
5. Then the scope freeze ends: `docs/ideas-after-m10.md` can be planned.

## Who does what
**Opus designs the safety rules and builds the grant engine; Antigravity does voice, memory upkeep, attack tests and the
try-out on the real laptop; Sonnet builds the pages, the summary and the proactive helper.** Nobody audits their own
work.

| Work | Model | Why |
|---|---|---|
| 10.0 study, never-alone list, grants, limits | **Opus** | The most important safety decisions. |
| 10.1 grant engine and check point | **Opus** | Security core. |
| 10.1 grant pages, "While you were away" | **Sonnet** | Pages and plain words. |
| 10.2 voice that acts | **Antigravity** | Needs the real microphone. |
| 10.3 proactive helper, quiet hours | **Sonnet** builds, **Opus** reviews | Clear rules + Features switch. |
| 10.3 memory upkeep | **Antigravity** | Jobs measured on the real laptop. |
| 10.4 attack list / tests | **Opus** / **Antigravity** | Designer and tester are different. |
| 10.5 try-out | **Owner + Antigravity** | Real use. |
| Final audit and 3.1.0 | **Opus** (fresh session) | Independent. |

## Order and who works when
| Round | Antigravity (laptop) | Sonnet | Opus | Start when |
|---|---|---|---|---|
| 1 | 10.3 memory upkeep | 10.3 proactive helper | 10.0 study and safety design, then 10.1 grant engine | (as built on 25 Dec: one builder did all rounds; Opus audits) |
| 2 | 10.2 voice that acts | 10.1 grant pages and "While you were away" | Reviews 10.3; adds the autonomy attack list | Round 1 pushed |
| 3 | 10.4 attack tests | Docs | Reviews 10.1 pages and 10.2; fixes attack-test holes | Round 2 pushed |
| 4 | **10.5 try-out with the owner (3–5 days)** | Fixes (pages, text) | Fixes (logic) | Round 3 fixed |
| 5 | — | Report | Fresh-session audit; 3.1.0 | Owner signed off |

Files don't overlap inside a round: Opus in the grant engine and check point; Sonnet in pages, the proactive helper and
summaries; Antigravity in voice and memory-upkeep jobs and `tests/attacks/`. Shared files: `git pull` first, own lines
only, keep both on a clash.

## Workflow for every step
1. The builder does `git pull`, writes the failing tests, then the code, until they pass.
2. Full suite (`/home/user/venv314/bin/python -m pytest -q`, or `python -m pytest -q` on the laptop) plus browser tests.
3. Push to `prometheus-v3`; GitHub `windows-latest` run must be green.
4. A different model reviews; findings fixed with a failing test first; tick the step; short report to the owner.
Never force-push; never touch main; ask before installing anything; never fake results.
