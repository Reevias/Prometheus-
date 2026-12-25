# Speed and leak pass (26 Dec 2026)

**Linux sandbox, not the Windows laptop. NOT VERIFIED on Windows or the laptop.** Speed goals are still not agreed.

`scripts/m9_measure.py`, three runs, medians (idle wait 3 s), same machine before and after:

| Measurement | Before | After |
|---|---:|---:|
| Start-up (s) | 0.95 | 0.82 |
| Idle memory (MB) | 108.3 | 83.3 |
| Memory under load (MB) | 137.4 | 101.6 |
| Skills page (ms) | 21 | 10 |
| Typed command (ms) | 90 | 86 |

Other pages changed by 1 ms or less.

The database with lots of data (2,000 chats, 200,000 messages, 20,000 tasks, 60,000 steps), median:

| Lookup | Before (ms) | After (ms) |
|---|---:|---:|
| Tasks page list | 805 | 0.55 |
| Open one chat | 19 | 0.22 |
| Steps of one task | 1.9 | 0.02 |
| Today's cost | 3.6 | 0.25 |

Sidebar with 20 projects: 36 database questions and 71 ms before, 5 and 9 ms after. Projects page: 218 questions before, 86 after.

Page snapshot sent to the AI by the browser agent: 6% to 18% fewer characters on six of Prometheus's own pages.

## What changed
- Six database indexes (made once, at the next start).
- Web clients share one certificate store; one-off clients are closed; the sync and phone loops keep theirs.
- Project tables are made once per database; the sidebar asks for all projects' activity in one question.
- Logins that ran out and old failed-login addresses are dropped from memory.
- Browser snapshot leaves out empty wrapper lines.

## Left alone on purpose
- Memory page draws every note (2.7 MB with 2,000 notes) and a very long chat draws every message: showing them in
  pages changes how they work, so it is the owner's choice.
- Writing the database less safely (`synchronous=NORMAL`) would save faster but can lose the last changes in a power cut.
- No new library: nothing measured needed one.
