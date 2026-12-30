# M9 stress results (Linux sandbox, 22 Dec 2026)

**These numbers were made in a Linux sandbox, not on the owner's Windows laptop. They show the scripts work and that
nothing breaks at size. They say nothing about laptop speed. NOT VERIFIED on Windows until prompts 2, 3 and 3b are run.**

| Test | Result (Linux sandbox) |
|---|---|
| 50 background jobs at once | all 50 finished |
| Chat page with 2,000 messages | opened in 0.2 s |
| Folder of 5,000 files indexed | 2.3 s |
| 8-minute soak (7,900 operations) | **flagged**: memory 96 MB at the start, 116 MB at the end, slope 59 MB/hour (rule: 40). Threads and handles stayed flat (1 and 9). |

## What the soak does and does not show
- Most of the growth is in the first minute (96 → 109 MB, normal start-up). From minute 3 to 8 it grows about 0.9 MB per minute.
- The test also writes about 8,000 rows to the database, so some growth is real data, not a leak. Eight minutes is too short to tell the two apart.
- So this is **not a proven leak and not a pass**. The one-hour soak on the laptop (prompt 3b) decides. If it flags again, Opus
  looks at which objects grow before anything is changed.
- Nothing was tuned in M9. Speed goals need the owner's yes first.
