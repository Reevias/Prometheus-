
---
# Addendum, 30 Dec 2026: Windows laptop run of the M10 branch (Codex, commit `704cc01`)
Source: `Prometheus-Windows-1eebef9833.pdf`; read, not re-run by me.

| Item | Evidence | Verdict |
|---|---|---|
| Full suite on the laptop (clean checkout, Python 3.14.10) | 2727 passed, 60 skipped, 1 xfailed, **1 failed** (the tld licence sign-off, see the M9 addendum; not a code bug) | **Verified on the laptop** for that commit |
| Real Credential Manager signing (F3) | `test_windows_the_real_key_store_signs_and_verifies` passed; forged grant refused; never-alone tool in a forged context refused; grants and attack tests 67 passed | **F3 closed on the laptop** |
| Spoken-yes host checks (bug 350) | 3 passed on Windows | Verified (automated) |
| Voice, 42 automated tests | passed | The six live checks (mute, stop, resume, yes, longer sentence, no) and speaker playback: **NOT DONE**, need you |
| Upkeep on synthetic memory | linked the duplicate guess to the stated fact, changed nothing, second run linked nothing, skipped at 20 % battery and when busy | Verified on synthetic data. Real memory not touched. |
| Helper and away tests | 25 passed (7.5 min on the laptop) | Automated only |
| Try-out days, check day | not in the report | **NOT DONE** |

**Open: 7 test-labelled Credential Manager entries were left on the laptop** (6 name prefixes, none from grant signing; origin and
time unknown). They are probably from other key-store tests, not from M10. Nothing was deleted. Worth a look: in PowerShell
`cmdkey /list`, then remove only entries clearly named as tests.
**Open: one battery-automation test failed once in the original checkout** because a temporary Credential Manager check failed during
test setup; it passes in the clean run. Treat it as a flaky environment problem until it repeats.
Both branches were tested before main gained PRs 5, 6, 7, 10 and 11, so these results cover the named commits only.
