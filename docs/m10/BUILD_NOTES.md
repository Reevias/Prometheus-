# M10 build notes (25–26 Dec 2026, Sonnet; Opus audits)

Branch `claude/m10-autonomy`, from the M9 branch (`claude/m9-evaluation-release`, draft PR #4). Version stays 2.3.0.
Order built: M9 leftovers note → 10.1 grants (engine, check points, automations, screen, away card) → 10.2 voice gate →
10.3 helper and upkeep → 10.4 attack tests → docs. Plan corrections from the plan check are in `M10_PLAN.md` "10.0 design notes".

Where to look: `safety/grants.py` (engine), `automations.py` (`_fire_do`, `ask_outside_grant`), `away.py`, `voice/act.py`,
`helper.py`, `memory/upkeep.py`, `features.py` (default-off), tests `tests/test_m10_*.py` and `tests/attacks/test_autonomy.py`.

Known edges for the audit: `orchestrator/planner.py _run_step` has a gate just above the skill load (the skills thread
touches the same few lines: expect a small merge clash); bug numbers 340–344 here, 334–339 speed thread, 390–394 skills thread.
Behaviour change to be aware of: a "do" automation with "ask first" off but no grant now asks (before it ran by itself).
