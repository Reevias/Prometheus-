# M7 long-key re-run: prompt for Codex (23 Dec 2026)

Paste everything inside the box into Codex on the owner's Windows laptop. It re-runs only the one failed check (E2:
a 3,000-character key) on commit 79512b1 of branch claude/project-thread-c0m0sp.

```
You are re-running one failed check of Prometheus M7 on the owner's real Windows laptop. You did not build it. Be
honest: write NOT VERIFIED for anything you could not really run. Never invent a number or a result.

RULES
- Use FAKE keys only (letters and digits, e.g. "FAKE" followed by random characters). Never touch the owner's real data
  folder (%LOCALAPPDATA%\Prometheus) or their real Credential Manager entries named "Prometheus/<KEY>". Never print
  a key value; print lengths and True/False only.
- Everything runs in a throwaway data folder. Do not push, merge or change main. Edit nothing in the repository.

SETUP
1. Use the existing clone %USERPROFILE%\prometheus-m7check (or clone https://github.com/Reevias/Prometheus- there),
   then: git fetch ; git checkout claude/project-thread-c0m0sp ; git pull. The commit must start with 79512b1
   (or a later one on that branch); report git rev-parse --short HEAD.
2. Activate the venv (py -3.14 -m venv .venv ; .venv\Scripts\activate ; pip install -e ".[dev]" if it is missing).
3. $env:PROMETHEUS_HOME = "$env:TEMP\prom-longkey" (new, empty). Not the default folder, so Prometheus uses its own
   Credential Manager prefix "Prometheus-<10 hex>/" and the owner's real keys are safe.
4. "echo correct horse battery" | python -m prometheus.cli init --password-stdin
5. Start the server: python -m prometheus.cli serve --port 8072 ; log in with that password (curl or Edge).

CHECKS (PASS / FAIL / NOT VERIFIED, with the real numbers)
1. Tests: python -m pytest -q tests/test_m7_audit.py tests/test_m7_reviewer.py tests/test_m7_keystore.py
   tests/test_config.py  - report passed / skipped / failed.
2. Settings, normal key (control): save a fake OPENROUTER_API_KEY of 42 characters through Settings -> Keys with the
   password. Expect success.
3. Settings, long key: save a fake ANTHROPIC_API_KEY of exactly 3,000 characters the same way. Expect success now
   (before the fix: HTTP 400 "That doesn't look like a valid key"). Then 30,000 characters: expect success;
   30,001 characters: expect HTTP 400. If 30,000 fails, report the exact message and the Windows error.
4. Restart the server. Read both keys back from Python (from prometheus import config; config.get_secret(name)),
   compare with what you saved, print only length and equal True/False. Also list the entries under the throwaway
   prefix and say how many parts the long key uses ("#2", "#3" ...).
5. Backup round trip: make a backup (Settings -> Backup, or prometheus backup) with the 3,000-character key present.
   Delete the throwaway-prefix entries from Credential Manager. Restore the backup. The message must say how many keys
   were restored and must NOT list any key as "could not be put back". Read the keys back: equal True/False for
   OPENROUTER_API_KEY, ANTHROPIC_API_KEY (3,000 characters). Search the backup zip bytes for the fake text: it must
   not be found (keys are sealed).
6. Skipped-key message: with a hand-made backup is hard, so instead run
   python -c "from prometheus import backup; print(backup.SKIPPED_KEYS)" after step 5 and report it (expected []).
7. Clean up: delete every fake key under the throwaway prefix, list the prefix (expect empty), stop the server,
   delete %PROMETHEUS_HOME%.

REPORT
Give me: commit hash, Windows and Python versions, a table of checks 1 to 7 with PASS / FAIL / NOT VERIFIED and the real
numbers, every stand-in, and every failure with its exact output. Keep it short.
```
