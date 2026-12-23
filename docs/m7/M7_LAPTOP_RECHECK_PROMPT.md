# M7 laptop re-check: prompt for Antigravity (22 Dec 2026)

Paste everything inside the box into Antigravity on the owner's Windows laptop. It closes risk R-41 (the 8 Dec laptop
check ran before the reviewer's fixes Q1–Q57 and the 22 Dec audit fixes, bugs 319–323).

```
You are checking Prometheus M7 (security hardening and safe-stop) on the owner's real Windows laptop. You did not build
it. Be honest: anything you could not run for real, write NOT VERIFIED. Never invent a number or a result.

RULES
- Do NOT touch the owner's real data folder (%LOCALAPPDATA%\Prometheus) or their real Credential Manager entries
  named "Prometheus/<KEY>". Never print a key value. Everything below runs in a throwaway data folder.
- Do not push, merge, force-push or change main. The only file you may edit is docs/m7/M7_LAPTOP_CHECK.md in your
  clone (add a new section "Re-check 22 Dec 2026"); leave it uncommitted and unpushed, and paste its new section in
  your final answer so the owner can bring it back. Ask nothing, just report.
- Windows first: use PowerShell and the real Windows tools. Say clearly when something was a stand-in.

SETUP
1. git clone https://github.com/Reevias/Prometheus- %USERPROFILE%\prometheus-m7check ; cd into it ;
   git checkout claude/project-thread-c0m0sp ; note the commit hash (git rev-parse --short HEAD).
2. py -3.14 -m venv .venv ; .venv\Scripts\activate ; pip install -e ".[dev]" (add ".[browser]" and run
   "playwright install chromium" if it is missing).
3. $env:PROMETHEUS_HOME = "$env:TEMP\prom-m7check" (a new empty folder). Because it is not the default folder,
   Prometheus uses its own Credential Manager prefix "Prometheus-<10 hex>/", so the owner's real keys are safe.
4. "echo correct horse battery" | python -m prometheus.cli init --password-stdin   (sets the test password)

CHECKS (for each: PASS / FAIL / NOT VERIFIED, with the real number or output)
A. Tests. Run: python -m pytest -q   and then   python -m pytest -q tests/attacks tests/test_m7_audit.py.
   Report passed / skipped / xfailed / failed counts and how long it took. The expected xfail is A32 (self-update).
B. STOP ALL. Start the server: python -m prometheus.cli serve --port 8071 (leave it running; log in at
   http://127.0.0.1:8071 with the test password). For each of these, start the work, press "Stop all" (or POST /kill
   with the CSRF token), and measure the seconds until it is gone, then run
   Get-Process python,node,git,WindowsSandbox* -ErrorAction SilentlyContinue and report any leftovers:
   1. a long-running Python script through the sandbox (locked Python mode);
   2. a git clone of a large public repository;
   3. an MCP app server: a Python stdio one, AND a real Node one through npx if npx is installed (otherwise NOT VERIFIED);
   4. Windows Sandbox, only if the Windows Sandbox feature is on (otherwise NOT VERIFIED): after Stop all, are
      WindowsSandbox.exe, WindowsSandboxClient.exe and WindowsSandboxRemoteSession.exe gone?
   5. the Cloudroom runner against a local cloudroom server (a real Render service is NOT VERIFIED unless one is set up).
C. Real clicks (Playwright, headed Chromium or Edge): Stop all -> the page says everything is stopped -> Resume asks for
   the password in a masked box -> a wrong password changes nothing (still stopped) -> the right one resumes.
   Also: queue a laptop action (e.g. "press delete in Notepad"); approving it on the Approvals page asks for the password
   and a wrong one leaves it pending. Recycling one file asks first.
D. Record. System -> Activity says "Record check: all N entries are linked". On a COPY of memory.db, change one audit row
   by hand (sqlite3) and confirm the check then reports a change; blank one row's hash and confirm it still reports it.
E. Keys (throwaway home, FAKE keys only, e.g. "sk-or-FAKE" + random letters):
   1. Settings -> Keys: save a fake OPENROUTER_API_KEY with the password; see the entry in Credential Manager under the
      "Prometheus-<hash>/" prefix; restart the server; the key is still there (read it from Python, do not print it).
   2. A fake key 3,000 characters long: save, restart, read back, equal to what was saved (needs several entries, "#2").
   3. Put a fake key line in %PROMETHEUS_HOME%\.env, start the server: the key is moved into Credential Manager, the
      .env no longer has it, and System -> Activity shows a "keys moved" row with names only, never values.
   4. Backup round trip: make a backup, delete the Credential Manager entries of the throwaway prefix, restore the
      backup: the fake keys are back, and the backup zip itself holds no plain key (search it for the fake text).
   5. Delete all fake keys at the end: list names under the throwaway prefix and confirm none are left.
   6. READ ONLY on the real keys: with the default home NOT selected, just run
      python -c "from prometheus.safety import keystore; print(keystore.list_names(prefix='Prometheus/'))"
      and report the names only (no values). Do not write, delete or move anything there.
F. Login. "prometheus init" with a wrong old password refuses and changes nothing; with the right one it changes the
   password and a running server drops open sessions at once; "--reset" says what it does. "Remember this device":
   restart the server, the remembered browser is still in; after a password change it is logged out; the device list
   on the Security page shows it and "Remove" works. A 300-character password: set it with "init", log in, press Stop
   all and Resume with it (this is audit bug 320).
G. Audit fixes of 22 Dec: (319) put a project in "asks" for web search, trigger the step so a yes is waiting on
   Approvals, restart the server, then approve it: it must not say "Failed: No handler". (321) with a test row in the activity record made older than 90 days (edit its "created" with sqlite3 on a COPY first
   to learn the layout, then do it on the throwaway home), run the nightly job once:
   python -c "from prometheus.app import build_services; from prometheus.config import load_settings; from prometheus.daily import DailyJobs; s=build_services(load_settings()); print(DailyJobs(s).run_once())"
   and confirm the old row is gone and an "audit_cleaned" row is there.
   (322, 323) with everything stopped, POST /api/v3/connections/github/test and POST /api/v3/skills/trending/refresh:
   both must answer 423 and send nothing.
H. Leak check: Security page, check "password123": found in a very large number of leaks; and confirm with a network
   capture or the server log that only a 5-character prefix was sent (do not type a real password).

REPORT
Add a section "Re-check 22 Dec 2026" to docs/m7/M7_LAPTOP_CHECK.md with: commit hash, Windows version, Python version,
a table of A to H with PASS / FAIL / NOT VERIFIED and the real numbers, every stand-in you used, and every failure
with its exact output. Delete %PROMETHEUS_HOME% and the throwaway Credential Manager entries when done. Then give me a
short summary: how many passed, failed, NOT VERIFIED.
```
