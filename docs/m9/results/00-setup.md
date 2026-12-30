# M9 laptop setup

| Item | Observed |
|---|---|
| Clone | `C:\Users\<user>\Documents\Codex\2026-12-23\okay-u-will-be-doing-check\prometheus-m9` |
| Branch | m9-laptop-results |
| Top commit before results | 0cb22be M9: audit report updated (full local run, licence gate fix) |
| Python launcher target | `C:\Users\<user>\AppData\Local\Programs\Python\Python314\python.exe` |
| Virtual environment | `C:\Users\<user>\Documents\Codex\2026-12-23\okay-u-will-be-doing-check\.venv-m9\Scripts\python.exe` |
| Version | Python 3.14.10 |
| pytest | pytest 9.2.0 |

## Import and recent commits

    C:\Users\<user>\Documents\Codex\2026-12-23\okay-u-will-be-doing-check\prometheus-m9\prometheus\__init__.py 3.14.10 (tags/v3.14.10:b703b2c, Oct 25 2026, 17:36:52) [MSC v.1944 64 bit (AMD64)]
    0cb22be M9: audit report updated (full local run, licence gate fix)
    bba33eb M9 9.6: the licence check refuses to publish while a copyleft exception is unsigned (AGENTS.md rule)
    a856e83 M9: audit report (docs/reports/M9_REPORT.md)

The existing profile clone was on m9-laptop-results at 0cb22be with untracked Microsoft/. A separate workspace clone was made from its committed history, pointed at the GitHub origin and updated with a fast-forward-only pull. Git reported "Already up to date." The dev extra supplied pytest.
