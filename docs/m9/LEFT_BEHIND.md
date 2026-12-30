# What M9 leaves behind (25 Dec 2026)

On 25 Dec the owner said: build M10 now, and mark whatever M9 leaves behind. **This is not an acceptance of M9.** M9 is
still "built, not accepted" (`docs/reports/M9_REPORT.md`). It is **not merged** (draft PR #4), the version is still 2.3.0,
and nothing was published. M10 is built on top of the M9 branch because M9 is not in main yet.

Nothing in the list below blocks building M10. Each item stays open until it is closed here with real evidence.

| # | Left behind | What closes it | Needs |
|---|---|---|---|
| L1 | Speed on a clean laptop: the "before" numbers were taken on battery with 0.26 GB RAM free (F6: 5,000 files took 185 s on the laptop, 2.3 s on Linux) | Rerun prompt 2 and prompt 3 plugged in, few things open; then find where the time goes | Owner at the laptop (Codex) |
| L2 | Speed goals (start-up under 6 s, `/settings` under 300 ms, 2,000-message chat under 1 s, memory under 150 MB, typed answer under 300 ms) | The owner says yes or changes them; only then any tuning | Owner decision |
| L3 | GPU accuracy: reader runs and gives `Intel(R) UHD Graphics`, 8 %, but was not compared with Task Manager (prompt 4) | Prompt 4 | Owner at the laptop |
| L4 | NVDA keyboard and screen-reader pass (prompt 5): NVDA is installed, no step done | Prompt 5 | Owner at the laptop |
| L5 | Check day (prompt 7): 1 of 61 lines passed, 0 failed, 60 not done | Prompt 7 | Owner |
| L6 | Bug 333 (slow git crashed first start) is fixed and tested on Linux only | The next Windows suite run on the laptop and the GitHub Windows run | Laptop |
| L7 | Licence sign-offs: pywebpush, py-vapid, pystray, certifi, tqdm; and the GPL voice packages (phonemizer-fork, espeakng-loader). Nothing was changed for them | The owner signs or decides (`docs/m9/OWNER_CHECKLIST.md`) | Owner decision |
| L8 | Gallery on the laptop's fonts (prompt 6): made, not looked at | Owner looks at it | Owner |
| L9 | M9 owner choices R-1 (self-update), R-26 (voice speaker check), R-31 (default model), Q34 (own tools approve once) | Owner decides | Owner decision |
| L10 | The first real Release (Setup.exe, APK, SBOM with the Android part) was only a practice build | A real Release after acceptance | Owner OK |
| L11 | Version 3.0.0 and the M9 merge into main | Everything above done and the owner's OK | Owner OK |

M7 leftovers that are still NOT VERIFIED (see `docs/risks/not-verified.md`): the 3,000-character key re-run on the laptop,
Windows Sandbox stop, real Render stop.

M10 note: M10 adds more laptop-only checks (voice on the real microphone, the try-out days). They are listed in
`docs/m10/OWNER_CHECKLIST.md` and `docs/m10/CODEX_PROMPTS.md`.
