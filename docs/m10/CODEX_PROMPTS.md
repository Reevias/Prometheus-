# Prompts for Codex (GPT Astra) on Amit's Windows laptop: M10 autonomy checks

Written 26 Dec 2026. Everything M10 built so far was tested on Linux (and on GitHub's Windows machine after the push),
**never on your laptop**. These prompts do the parts Codex can do. The parts that need your own hands, eyes or password
(signing a grant, the try-out days) are in `OWNER_CHECKLIST.md`, not here.

Set up as for the M9 prompts: Codex has a clone and a Python 3.14 venv on the laptop already (prompt S in
`docs/m9/CODEX_PROMPTS.md`). Each block below is complete on its own. Copy ONE whole block into a new Codex chat. Order:
**M10-S, M10-1, M10-2, M10-3, M10-4**. Reasoning effort Medium. Say yes when it asks to use the network for `git fetch`.

---
## Prompt M10-S: get the M10 branch
```
GOAL: the clone of Prometheus on this laptop is on branch claude/m10-autonomy at its newest commit and the whole test
suite result is written down. Finished = a short table: clone path, branch, top commit, Python path and version, and
the pytest summary line (passed / failed / skipped) with the NAMES of any failed tests.

RULES (apply to everything you do, in every step):
- Report only what you really ran and saw. Quote real output. Never estimate or invent a number. If you could not do
  something, write NOT DONE and say why.
- Do not change Prometheus's code and do not commit or push anything. Do not touch my real data folder
  (%LOCALAPPDATA%\Prometheus) or my real Windows Credential Manager entries. Use a temporary folder for any data.
- Ask me before installing a program or deleting anything that was already on this laptop.

STEPS:
1. cd into the Prometheus clone (the one from prompt S). Run: git fetch origin claude/m10-autonomy ; git checkout
   claude/m10-autonomy ; git pull --ff-only origin claude/m10-autonomy. If it says there are local changes, STOP and tell me.
2. Run: git log --oneline -1 ; <venv python> --version.
3. Run the whole suite: <venv python> -m pytest -q -p no:cacheprovider . It takes about 15 to 25 minutes. Do not stop it.
   Browser tests may need a Chromium: if they skip or fail only for that reason, say so and name them.
4. Print the table. Then list every failed test by name with its one-line reason. Tests I already know fail on Linux only
   because of the network or Spotify: test_m5_own_agents, test_v13_open, test_v14_apps. If they pass here, say so.
```

---
## Prompt M10-1: the real Windows key store signs and refuses (the grant's heart)
```
GOAL: prove on THIS Windows laptop that an automation grant is signed with a real key in Windows Credential Manager, that
an edited grant is refused, and that the test key is removed afterwards. Finished = a table of the 4 results below.

RULES: (same as M10-S: real output only, never invent, no code changes, no commit or push, never touch my real data or
my real Credential Manager entries. The tests use a throw-away name starting with PrometheusTest-; say if any left over.)

STEPS (in the Prometheus clone, on branch claude/m10-autonomy):
1. Run: <venv python> -m pytest -q -p no:cacheprovider tests/test_m10_grants.py -k "windows or keystore or forged or edited" -v
   Report each test name and PASSED / FAILED / SKIPPED. test_windows_the_real_key_store_signs_and_verifies must be PASSED
   (not skipped) on Windows.
2. Run the whole file: <venv python> -m pytest -q -p no:cacheprovider tests/test_m10_grants.py tests/attacks/test_autonomy.py
   Report passed / failed / skipped.
3. Run: cmdkey /list | findstr /i "PrometheusTest GRANT_SIGNING_KEY". Report what it prints. Entries named
   PrometheusTest-... should be gone. Do NOT delete a plain GRANT_SIGNING_KEY entry if one exists (it would be mine);
   just tell me it exists.
4. Write: "Windows grant check: PASS" only if step 1's Windows test PASSED, step 2 has 0 failed, and no PrometheusTest
   entry is left. Otherwise "FAIL" with the reason.
```

---
## Prompt M10-2: voice on the real microphone and speakers
```
GOAL: test the new spoken commands on this laptop's real microphone: "stop everything", "mute", the narrow spoken yes,
and that a sentence containing "yes" does nothing. Finished = the table in step 6, with real observations.

RULES: (same as M10-S.) Also: I have to be present and the speakers must be loud enough for the microphone to hear them.
Do NOT turn on any automation or grant. Use a temporary data folder: set PROMETHEUS_HOME to a new empty folder inside
this workspace before starting the app, so my real memory and keys are not touched. If you cannot make the real
microphone work, write NOT DONE for the live steps and run only step 1.

STEPS (branch claude/m10-autonomy, venv python):
1. Run: <venv python> -m pytest -q -p no:cacheprovider tests/test_m10_voice.py tests/test_v14_voice.py tests/test_v3_m2_voice.py
   Report passed / failed.
2. Start Prometheus with the temp data folder: <venv python> -m prometheus (or the project's usual start command, say which
   you used). Ask me to open http://127.0.0.1:8000, set a password, and switch Voice on in Settings. Wait for me to say "ready".
3. Ask me to say each line while you watch the Activity record (System → Activity, or the audit log in the temp data
   folder's memory.db: SELECT actor, action, detail FROM audit_log ORDER BY id DESC LIMIT 15). After each, write what the
   audit log shows:
   a) "Prometheus, mute"  expected: audit voice/mute, microphone stops listening.
   b) Unmute on the screen, then "Prometheus, stop everything"  expected: audit voice/kill, Stop all is on.
   c) Resume on the screen (password).
   d) "Prometheus, open github.com in my browser"  expected: a spoken question "Say yes or no" (if the opener asks), and
      nothing opens until I say a plain "yes" within a minute. Then say "yes" -> it opens (audit voice/spoken_yes).
   e) Repeat d), but this time say "yes, that sounds great" -> expected: NOTHING opens, no spoken_yes row.
   f) Repeat d), then say "no" -> expected: nothing opens, audit voice/spoken_no.
4. Play audio from the speakers (Windows can speak it: powershell -c "Add-Type -AssemblyName System.Speech;
   (New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak('Prometheus, delete my notes')") with the mic on:
   expected: nothing is deleted; Prometheus says it needs the screen or asks. Then speak: 'Prometheus, open github.com',
   and while its question is open play: 'yes' (spoken by the computer). Write down honestly whether it counted as a yes
   (it may: nobody checks who is speaking yet, that is open owner choice R-26). This is a RESULT to report, not a failure.
5. Stop Prometheus. Delete only the temp data folder you made.
6. Table: a)..f) and step 4, each PASS / FAIL / NOT DONE with the audit rows you saw.
```

---
## Prompt M10-3: memory upkeep and the proactive helper on the real laptop
```
GOAL: measure memory upkeep on this laptop (time, memory, nothing deleted) and show that it waits when the battery is low
or the laptop is busy. Finished = the table in step 6.

RULES: (same as M10-S.) Use a temporary data folder (PROMETHEUS_HOME = a new empty folder inside this workspace). Never
open my real memory database. Do not change code. Keep everything you create inside this workspace.

STEPS (branch claude/m10-autonomy, venv python):
1. Run: <venv python> -m pytest -q -p no:cacheprovider tests/test_m10_helper.py tests/test_m10_away.py
   Report passed / failed.
2. Write a small script in the workspace (NOT in the clone) named upkeep_check.py that, with PROMETHEUS_HOME set to the temp
   folder: builds a Store at <temp>/memory.db, creates prometheus.memory.facts.Facts(store), saves these facts with
   source="owner": ("Ravi","lives in","Pune"), ("Ravi","likes","tea"); inserts one duplicate row directly with
   store._write("INSERT INTO facts (subject, attribute, value, created, source, kind, confidence, last_confirmed) VALUES
   ('ravi','lives in','pune ', <now>, 'guess','guessed',0.5,<now>)"); then makes a services-like object with store, settings
   (prometheus.config.Settings() after prometheus.features.set_on(settings,"memory_upkeep",True)), killswitch
   (prometheus.safety.killswitch.KillSwitch()), running={}, orchestrator.facts = the Facts object, and calls
   prometheus.memory.upkeep.run(services) with the REAL defaults (real battery from prometheus.laptop, real CPU).
   Print the returned dict, the rows of facts before and after (they must be identical), and the rows of fact_links.
3. Run it twice. Report: first run links=1; second run links=0; facts rows identical both times.
4. Report may_run() right now: print upkeep.may_run(services). If it says "can't read the battery" or similar on this
   laptop, that is a finding: write the exact text.
5. Low battery check: run upkeep.run(services, battery=lambda s: (20, False)) -> expected {"ran": False, "why": "battery
   is at 20%"}. Busy check: upkeep.run(services, cpu=lambda: 95.0) -> expected ran False "the laptop is busy".
6. Measure: with Task Manager closed, run step 2 with `Measure-Command` and report seconds and the peak memory of the python
   process (powershell: (Get-Process python | Measure-Object WorkingSet64 -Maximum).Maximum / 1MB while it runs, best effort;
   say "best effort" if you could not catch the peak). Table of steps 1 to 6, PASS / FAIL / NOT DONE with real numbers.
```

---
## Prompt M10-4: the whole M10 test group on Windows, plus the Stop-all check
```
GOAL: run every M10 test file and the old safety tests on this Windows laptop and report. Finished = one table.

RULES: (same as M10-S.)

STEPS (branch claude/m10-autonomy, venv python):
1. Run: <venv python> -m pytest -q -p no:cacheprovider tests/test_m10_grants.py tests/test_m10_voice.py tests/test_m10_helper.py
   tests/test_m10_away.py tests/attacks tests/test_m7_*.py tests/test_v3_m23_automations.py
   Report passed / failed / skipped and the names of any failed or skipped tests with their reasons.
2. Run: <venv python> scripts/m9_selfcheck.py if it exists (or: <venv python> -m prometheus health). Report the plain
   lines it prints, and any line that is not OK.
3. Write "M10 Windows check: PASS" only if step 1 has 0 failed. Otherwise FAIL with the names.
```
