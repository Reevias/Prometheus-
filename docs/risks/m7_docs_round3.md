# Risks: M7 Docs round (round 3, 7 Dec 2026, Sonnet)

What was done: `CHANGELOG.md`, `docs/missing.md` and the ticks in `docs/m7/M7_PLAN.md` brought up to date for
rounds 1 to 3 (7.0 to 7.4, 7.6, 7.7, 7.1). Nothing was ticked that isn't built; 7.5 and 7.8 stay open.

| # | Gap or shortcut | Where | What would fix it | Status |
|---|---|---|---|---|
| 1 | The lines about 7.2, 7.3 and 7.7 were copied from the builders' own notes and commit messages, not re-checked against the code. | `CHANGELOG.md`, `docs/missing.md` | The 7.8 audit reads each claim against the code. | Open |
| 2 | "36 risks (R-1 to R-36)" and each file's open count come from Opus's risk list; I added `m7_7_1_permissions.md` (11 open) but did not recount the others. | `docs/risks/README.md`, `CHANGELOG.md` | A recount when the risk list is next updated. | Open |
| 3 | 7.5 (attack tests) is not pushed, so nothing about it is written yet; the exit gate numbers are not here. | `docs/m7/M7_PLAN.md` | Round 5 report, after round 4. | Open |
| 4 | `docs/bugs.md` was not touched: no bug was fixed by 7.1, and the bug lines are the fixers' own. | `docs/bugs.md` | The fixer adds its own lines. | Accepted |
