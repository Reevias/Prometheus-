# STOP ALL, the activity record, undo

## R-11 Undo covers little — **Medium** · 7.3 item 5
- **What could happen:** only the last item within an hour, of five kinds, can be undone. Recycle, forget/change in
  memory, deleting chats or tasks, removing a skill, moving a calendar event, cancelling a reminder, overwriting
  exports, restoring over Documents, Settings and allow rules can't be undone (F19).
- **Would close it:** one undo list for everything that can be undone, kept 90 days.

## R-12 The record can be cut off at the end or replaced — **Medium** · 7.3
- **What could happen:** since 4 Dec each entry is linked to the one before, so a changed or removed entry in the
  middle shows on System → Activity. But entries cut off the end don't show, someone with the database file can
  rewrite every link, and restoring a backup replaces the record.
- **Would close it:** a copy of the newest link kept somewhere else (for example in the backup or on the phone).

## R-13 Records that mislead after a stop — **Low** · 7.3
- **What could happen:** work that finished just after STOP ALL is shown as "cancelled"; a paused Cloudroom task may
  in fact have finished on Render (F20).

## R-14 Linux clean-up is weaker than Windows — **Medium** · 7.3
- **What could happen:** on Linux (the cloud copy, Render) a program that starts its own session escapes STOP ALL,
  and there is no memory cap (Windows uses a Job Object for both) (F21).

## R-15 Some loops still act while stopped — **Low** · bug
- **What could happen:** the focus clock keeps running during STOP ALL (F14 leftover).

## R-16 Each PC-control session adds a stop hook that's never removed — **Low** · bug
- **What could happen:** a slow leak: STOP ALL calls more and more old hooks over a long run (F30 leftover).

## Closed
- 4 Dec 2026 (c387dd8, 747f148): STOP ALL now reaches Cloudroom, every program Prometheus starts, approved bulk
  work, nightly jobs, uploads and buttons; standing goals wait instead of being lost (F11–F16).
- 4 Dec 2026 (c38ef4d): the record is linked entry to entry, kept 90 days, and says which browser/device (F17); more
  actions recorded (part of F18).
