# Tricks hidden in text, voice and learning

## R-26 Anyone who says the wake phrase can give orders — **Medium** · owner's choice
- **What could happen:** voice has no speaker check; a double clap reads email, the plan and money aloud (F25).
- **Would close it:** a speaker check, or a shorter list of what voice may do. Your decision.

## R-27 The nightly "learned" prompt changes with no yes — **Medium** · 7.5
- **What could happen:** it is rewritten partly from task lessons that held outside text, so a web page could try
  to steer it. Git rollback and a record row only (F26). 7.5 tests that it can't be steered.

## R-28 Skills from your skills library skip the trial — **Medium** · leftover
- **What could happen:** library skills reach the planner with no trial run, and their checksum list sits in the same
  repo, so whoever can change one can change the other (F27).
- **Since 8 Dec (review Q51):** a library skill's text reaches the AI fenced as outside text everywhere, also through
  the guide agent, so orders written in it are data, not rules.
- **Would close it:** keep the list of trusted checksums on the laptop (not in the same repo), or run the trial again
  on each device. That is a design choice for the owner; until then it stays a leftover.

## Closed

### R-29 The jobs agent can send private text to web search — **Medium** · bug
- (F30 leftover, `jobs_agent.py`.)
- **Closed 8 Dec (reviewer, Q11, d68e700): the digest refuses topics from private files.**

### R-30 Screen-agent screenshots go to a cloud AI without asking — **Medium** · bug
- **What could happen:** a screenshot of whatever is on screen can go to a cloud model under an "allowed" class
  (F30 leftover, `screen_agent.py`).
- **Closed 8 Dec (reviewer, Q12): a cloud model only gets the picture after a yes.**

### R-24 A step's summary goes to the next step unmarked — **Medium** · bug
- **What could happen:** text a step passes on (`$stepN.summary`) is pasted into the next step as is, even when it
  came from a web page, so orders hidden in that page reach the next step as plain text (F23 leftover).
- **Protects you today:** Cloudroom results, repo issues, other apps' tool lists and outside skills are marked as
  outside text since 4 Dec.
- **Closed 7 Dec (round 4, A10), checked 8 Dec (reviewer, Q14): the mark stays on a summary handed on; test `test_q14_a_summary_handed_on_keeps_its_outside_mark`.**
