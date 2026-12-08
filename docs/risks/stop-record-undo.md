# STOP ALL, the activity record, undo

## R-11 Undo still misses some things — **Low** · 7.3 item 5 (partly closed 7 and 8 Dec)
- **Since 7 Dec:** one list on System → Activity, kept 90 days: memory saves/changes/forgets, cancelled reminders and
  automations, Features switches, removed allow rules and removed own agents can be undone, plus the old kinds.
  Things that can't (sent email, recycled files) say why next to the entry.
- **Since 8 Dec (review Q19):** deleting a chat or a task, removing a skill (kept aside 90 days in
  `data/removed-skills`), moving a calendar event and writing over an Anki export can be undone too; a backup restore
  keeps each document it writes over in `data/before-restore/<time>/`.
- **Still can't be undone:** Settings changes outside Features. A deleted chat comes back without its saved topic
  summaries (its messages, search and chat file do come back) or its private messages, which are never kept
  (Q56: "Forget everything" and "Forget for good" on the Activity page delete the kept copies). A recycled file has to be restored from the Recycle Bin by hand.
- **Not tested:** undo on Windows (NOT VERIFIED; only Linux tests in `tests/test_m7_stop_part2.py`). Undo of a
  memory "change" re-adds the old text as a new memory with a new id, so links from elsewhere to the old id are lost.
- **Would close it:** an `undo.record` call (with what is needed to put it back) in each of those routes, and an
  `undo.perform` branch for each.

## R-12 The record can be cut off at the end or replaced — **Medium** · 7.3
- **What could happen:** since 4 Dec each entry is linked to the one before, so a changed or removed entry in the
  middle shows on System → Activity. But entries cut off the end don't show, someone with the database file can
  rewrite every link, and restoring a backup replaces the record.
- **Would close it:** a copy of the newest link kept somewhere else (for example in the backup or on the phone).

## R-13 A paused Cloudroom task may have finished on Render — **Low** · 7.3
- **Since 7 Dec:** work that ended just after STOP ALL says so in its record ("its work ended anyway just after the
  stop, so some of it may have happened"), `jobs/runner.py` `_record_end`.
- **Still open:** Cloudroom only learns what Render did when it next asks; a task paused here may have finished
  there. Not tested against real Render (NOT VERIFIED).

## R-14 Linux clean-up: closer to Windows, not equal — **Low** · 7.3 (mostly closed 7 Dec, F21)
- **Since 7 Dec:** `jobs/limits.py` `end_tree_posix`: the group, everything below the program, and every process
  still carrying its mark (`PROMETHEUS_PROGRAM_TAG` in its environment) are ended, so a `setsid()` child is ended
  even after its parent is gone (`tests/test_m7_linux_cleanup.py`). Terminal commands get a memory cap with
  `prlimit` (Linux only).
- **Still open:**
  - Only the M1 terminal (`actions/terminal.py`) puts the mark on its programs. The sandbox, git, MCP app servers
    and Cloudroom's runner still rely on the group kill plus the walk of children while the parent lives, so a
    `setsid()` child whose parent already ended escapes there. Fix: pass `limits.new_tag()` in each one's env and
    `tag=` to `limits.track`.
  - A program that clears its environment before `setsid()` drops the mark. Only a cgroup would close that.
  - The memory cap is per process (`RLIMIT_AS`), not for the whole tree like the Windows Job Object; it is set just
    after the program starts, so anything it starts in the first instant isn't capped; on macOS `prlimit` doesn't
    exist and there is no cap.
  - The scan of marked processes reads every same-user process's environment at stop time: slow with thousands of
    processes; a process of another user is never read or ended.

## Closed
- 7 Dec 2026: the focus clock does nothing while stopped and refuses to start (R-15); a PC-control session's stop
  hook is removed when the session goes (`killswitch.off_stop`, R-16).
- 4 Dec 2026 (c387dd8, 747f148): STOP ALL now reaches Cloudroom, every program Prometheus starts, approved bulk
  work, nightly jobs, uploads and buttons; standing goals wait instead of being lost (F11–F16).
- 4 Dec 2026 (c38ef4d): the record is linked entry to entry, kept 90 days, and says which browser/device (F17); more
  actions recorded (part of F18).
