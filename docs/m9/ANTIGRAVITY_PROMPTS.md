# Prompts for Antigravity (M9): copy one whole block, paste it into Antigravity on your laptop

Each block below is complete on its own. Run them in order (1 first). Between blocks come back to Claude with what
Antigravity reported. Nothing here changes Prometheus's code: Antigravity only **measures and reports**. Everything it
measures uses a temporary data folder, so your real memory, keys and settings are never touched, except in prompt 7
(your check day), where you are watching.

Every prompt starts with the same rules, so Antigravity never invents a number:

> RULES: Report only what you really ran and saw. If you could not do a step, write "NOT DONE" and why. Never estimate,
> round up or guess a number. Do not change any code. Do not install anything without asking me first. Do not use my
> real Prometheus data folder (`%LOCALAPPDATA%\Prometheus`) unless the prompt says so. Quote real output.

Results are saved as files in a **separate branch** called `m9-laptop-results` (so nothing clashes with the M9 branch).
If pushing fails, paste the file contents to me in the chat instead and I will give them to Claude.

---
## Prompt 1: get the M9 branch and run the whole test suite (Windows)
```
RULES: Report only what you really ran and saw. If you could not do a step, write "NOT DONE" and why. Never estimate,
round up or guess a number. Do not change any code. Do not install anything without asking me first. Do not use my real
Prometheus data folder (%LOCALAPPDATA%\Prometheus). Quote real output.

TASK: Put the Prometheus M9 branch on this laptop, in its own folder, and run all the tests on Windows.

1. In PowerShell:
   git clone https://github.com/Reevias/Prometheus-.git "$env:USERPROFILE\prometheus-m9"
   git -C "$env:USERPROFILE\prometheus-m9" checkout claude/m9-evaluation-release
   git -C "$env:USERPROFILE\prometheus-m9" log --oneline -3      # write down the top commit id
   git -C "$env:USERPROFILE\prometheus-m9" checkout -b m9-laptop-results
2. Use the Python from my existing install, but load the code from the new folder (do NOT pip install -e the new folder):
   $env:PYTHONPATH = "$env:USERPROFILE\prometheus-m9"
   $py = "$env:USERPROFILE\Prometheus-\.venv\Scripts\python.exe"
   & $py -c "import prometheus, sys; print(prometheus.__file__, sys.version)"     # must print a path inside prometheus-m9
3. Make a temporary data folder for the tests and run everything:
   $env:PROMETHEUS_HOME = "$env:TEMP\prom-m9-tests"
   & $py -m pip install --quiet pytest playwright      # ASK ME FIRST if pytest or playwright are not already there
   cd "$env:USERPROFILE\prometheus-m9"
   & $py -m pytest -q -p no:cacheprovider 2>&1 | Tee-Object "$env:TEMP\m9-pytest.txt"
4. If some tests fail, re-run ONLY the failed ones once: & $py -m pytest -q -p no:cacheprovider <the failing test ids>
5. Run: & $py -m prometheus.cli health
6. Create docs\m9\results\01-test-run.md in the clone with: the commit id; Windows version (winver); Python version;
   the last line of pytest ("N passed, M failed, K skipped"); the names of any failed tests with their one-line error;
   the output of `prometheus health`. Commit it to branch m9-laptop-results and try: git push origin m9-laptop-results

REPORT BACK TO ME: the commit id, the pytest summary line, every failed test name, and whether the push worked.
```

## Prompt 2: measure speed (before any tuning)
```
RULES: (same as above: only real numbers, say NOT DONE if you could not, no code changes, ask before installing,
do not touch my real Prometheus data.)

TASK: Measure how fast Prometheus is on this laptop. This is the "before" measurement. Nothing is being tuned yet.

1. Use the clone from prompt 1:
   cd "$env:USERPROFILE\prometheus-m9"
   $env:PYTHONPATH = (Get-Location).Path
   $py = "$env:USERPROFILE\Prometheus-\.venv\Scripts\python.exe"
2. First write down what is open right now: which browser windows and tabs, whether Ollama / Spotify / Teams / Antigravity
   itself are running, whether the laptop is on battery or plugged in, and the power mode (Settings > System > Power).
   Do not close anything: I want the numbers for my normal day. The script also records the 6 biggest programs.
3. Run it (about 3 to 4 minutes, it starts its own Prometheus in a temporary folder):
   mkdir docs\m9\results -Force
   & $py scripts\m9_measure.py --out docs\m9\results\measure-before.json --label before
   If Ollama is running, run it once more adding --with-ollama and --out docs\m9\results\measure-before-ollama.json
4. Open the JSON and copy the "median" block and "memory_search" block.
5. Write docs\m9\results\02-measure-before.md: the open-programs notes from step 2, the median numbers as a table
   (start-up seconds, idle RAM MB, RAM under load MB, typed-command answer ms, each page's ms, memory search ms for
   2000 notes), and the three individual runs so we can see how steady they are. Commit to m9-laptop-results and push.

REPORT BACK TO ME: the median table and the notes from step 2. Do NOT suggest goals; Claude and I will agree those.
```

## Prompt 3: stress tests (jobs, long chat, big folder)
```
RULES: (same as above.)

TASK: Stress-test Prometheus on this laptop with real sizes: 50 jobs at once, a 2,000-message chat, and a folder of 5,000 files.

1. cd "$env:USERPROFILE\prometheus-m9"; $env:PYTHONPATH = (Get-Location).Path
   $py = "$env:USERPROFILE\Prometheus-\.venv\Scripts\python.exe"
2. & $py scripts\m9_stress.py all --out docs\m9\results\stress-all.json
   It takes a few minutes and uses a temporary folder. The last line says "RESULT: all passed" or "SOMETHING FAILED".
3. Watch Task Manager while it runs: write down the highest memory use of the python.exe you see.
4. Copy the numbers into docs\m9\results\03-stress.md as a table: jobs (started / done / seconds / threads before and
   after), chat (messages / page open seconds / search seconds / found), folder (files / seconds / files per second /
   found), memory before and after each. If anything failed, paste the failing part of the JSON.
5. Commit to m9-laptop-results and push.

REPORT BACK TO ME: the RESULT line and the table. A failure is a bug: paste the exact output.
```

## Prompt 3b: one-hour soak (leak check)
```
RULES: (same as above.)

TASK: Run Prometheus for one hour under steady use and say whether memory, threads or handles keep climbing (a leak).

1. cd "$env:USERPROFILE\prometheus-m9"; $env:PYTHONPATH = (Get-Location).Path
   $py = "$env:USERPROFILE\Prometheus-\.venv\Scripts\python.exe"
2. Keep the laptop awake and plugged in for the hour (Settings > System > Power: screen and sleep to "Never" for now;
   tell me to put them back afterwards). Do not heavy-use the laptop meanwhile.
3. & $py scripts\m9_stress.py soak --minutes 60 --sample-seconds 60 --out docs\m9\results\soak-60.json
4. When it ends it prints a verdict from a fixed rule: leak true/false, "why", MB per hour, thread growth, handle growth.
5. Write docs\m9\results\03b-soak.md: the verdict line, the first, middle and last memory samples (MB), thread and handle
   counts at start and end. Commit to m9-laptop-results and push.

REPORT BACK TO ME: the verdict line and those samples. If the verdict says leak, say nothing more: it is a bug for Claude.
```

## Prompt 4: GPU reading on built-in graphics (DXGI / Windows counters)
```
RULES: (same as above.) This step checks a Windows-only part of the code that has NEVER run on a real laptop.

TASK: Check that Prometheus reads the built-in graphics load correctly.

1. cd "$env:USERPROFILE\prometheus-m9"; $env:PYTHONPATH = (Get-Location).Path
   $py = "$env:USERPROFILE\Prometheus-\.venv\Scripts\python.exe"
2. Run the GPU tests on Windows: & $py -m pytest -q -p no:cacheprovider tests\test_m9_diagnostics.py
   (the test "test_on_windows_the_reader_never_crashes..." must run, not be skipped). Quote the result line.
3. Open Task Manager > Performance > GPU 0 (the built-in one) and keep it visible.
4. Idle reading: wait 5 seconds, then run this and note GPU % shown in Task Manager at the same moment:
   & $py -c "import time; from prometheus.services.gpu_windows import WindowsGPU; g=WindowsGPU(); print([g.read() or time.sleep(1.2)] ) ; time.sleep(1.2); [print(g.read()) or time.sleep(1.5) for _ in range(5)]"
   (the first read is always None: Windows counters need two samples)
5. Under load: open a 4K video in Edge (or any video full screen) and repeat step 4 while it plays. Write the
   Task Manager "3D" and "Video decode" percentages next to each Prometheus reading.
6. Run `& $py -c "from prometheus.services.telemetry import SystemTelemetryService as S; import time; s=S(); s.get_gpu_info(); time.sleep(3); print(s.get_gpu_info())"`
   Expected: a model name (check it equals the name in Task Manager) and a percent, or None.
7. Then start Prometheus normally (the shortcut), open System > Overview: does the GPU gauge show a number? Take a
   screenshot. Open System > Health > "Copy a report" and paste it into the results file.
8. Write docs\m9\results\04-gpu.md: pytest line, a table of (Prometheus %, Task Manager %) for idle and under load, the
   adapter name Prometheus showed vs Task Manager's name, the memory MB if shown, the screenshot, the pasted report.
   Say plainly if the numbers are not close (more than about 10 points apart) or if a reading is None while Task Manager
   shows activity. Commit to m9-laptop-results and push.

REPORT BACK TO ME: the table, the names, and "matches" / "does not match" in your own words with the evidence.
```

## Prompt 5: screen reader pass with NVDA
```
RULES: (same as above.) ASK ME BEFORE INSTALLING NVDA (free, nvaccess.org). If I say no, write NOT DONE and stop.

TASK: Use Prometheus with the keyboard and the NVDA screen reader only (do not use the mouse) and list every problem.

1. Start NVDA (Ctrl+Alt+N). Open Prometheus from its shortcut. Turn off any speech viewer tricks: use normal speech.
2. Go through these, ONLY with Tab, Shift+Tab, Enter, Space, arrow keys, Esc, and NVDA keys. For each one write
   PASS or FAIL and what NVDA said:
   a. First Tab on any page: NVDA says "Skip to the page content". Enter moves you into the page.
   b. Home: command bar. Type "/" : NVDA says the list opened; Down arrow reads each command; Esc closes; focus stays in the box.
   c. Send "what is photosynthesis" with Enter. Is the answer read out when it appears? (If not, FAIL: tell me.)
   d. Ctrl+K "search everything": opens, you can type, arrows read results, Esc closes.
   e. Approvals: make one (ask it to move a file to the Recycle Bin). Can you reach Approve and Reject by keyboard, and does NVDA say what is being approved?
   f. Agents page, Memory page, System > Health: headings and lists are read in a sensible order; status (OK / Needs a look / Broken) is spoken, not only coloured.
   g. Settings: every box says what it is for (no "edit, blank"). Write down any that say nothing or "edit".
   h. The Stop all button and Resume: reachable and named.
   i. On every page: is the keyboard focus always visible on screen?
3. Also test with Windows "reduce animations" on (Settings > Accessibility > Visual effects > Animation effects OFF):
   the orbit core on Home and the wave at the bottom must stop moving.
4. Write docs\m9\results\05-nvda.md as a table of the steps with PASS / FAIL and the exact words NVDA spoke. List every
   problem separately, numbered, with the page, what you pressed and what happened. Commit to m9-laptop-results and push.

REPORT BACK TO ME: the numbered problem list (it goes to Claude to fix) and the PASS/FAIL table.
```

## Prompt 6: screenshots of every page on this laptop
```
RULES: (same as above.)

TASK: Make the gallery of every Prometheus page, laptop size and phone size, with made-up data, on this laptop's fonts.

1. cd "$env:USERPROFILE\prometheus-m9"; $env:PYTHONPATH = (Get-Location).Path
   $py = "$env:USERPROFILE\Prometheus-\.venv\Scripts\python.exe"
2. The script needs Playwright's browser or Edge. Try with Edge first (nothing to install):
   & $py scripts\m9_gallery.py --out docs\m9\results\gallery --browser "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
   If it says Playwright is missing, ASK ME before installing it.
3. It prints how many pictures it made and whether any page failed. Open docs\m9\results\gallery\index.html in a browser.
4. Commit the gallery folder to m9-laptop-results and push. Also tell me the full path of index.html so I can open it.

REPORT BACK TO ME: the printed lines, and any page that did not load.
```

## Prompt 7: your check day (you and Antigravity, together)
```
RULES: (same as above.) This one uses my REAL Prometheus, because I am checking it. I will be sitting here.

TASK: Walk me through docs\m9\OWNER_CHECKLIST.md in the clone, in order, one line at a time.

1. cd "$env:USERPROFILE\prometheus-m9"; open docs\m9\OWNER_CHECKLIST.md.
2. For each line: read me the "What to do", wait while I do it, ask me what happened, compare with "What should happen",
   and write PASSED, FAILED or a note into docs\m9\results\CHECK_DAY.md (copy the line, add the result and the time).
   Do not tick a line I did not do. If a line needs something I have not set up (Render, phone), mark NOT DONE and why.
3. For each FAILED line also write a bug note in the same file: what I did, what happened (quote any message on the screen),
   what should have happened, and whether I can repeat it. Do not try to fix anything.
4. At the end print a summary: counts of PASSED / FAILED / NOT DONE, grouped by the sections 0 to 8 of the checklist.
5. Commit CHECK_DAY.md to m9-laptop-results and push.

REPORT BACK TO ME: the summary and every bug note.
```
