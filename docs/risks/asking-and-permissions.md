# When Prometheus asks before acting

Most of these are what M7 step 7.1 (per-project permissions) is for.

## R-2 Asking isn't checked in one place — **High** · 7.1
- **What could happen:** each agent has to remember to ask by itself. The shared check only blocks tools that are
  switched off; it never refuses a risky tool that skipped asking. Sending email and writes through other apps (MCP)
  are filed under "read files", which never asks.
- **Protects you today:** each of those agents does call ask/approve itself today, and the tests check that.
- **Would close it:** one check point that refuses any "asks" tool without a real approval (F1, F7).
- **Update 7 Dec (round 4, A15): mostly closed, now Low.** The one check point refuses an ask-first tool unless the agent says it goes through an approval (`asks=True`); a test checks every such agent really asks. Left: `asks=True` is the agent's own promise, checked by that test, not at run time.

## R-3 Some changes still don't ask — **Medium** · 7.1, owner to choose
- **What could happen:** Bluetooth on/off and locking the screen; focus mode closing apps and turning on Do Not
  Disturb; moving, renaming and whole-folder sorts; browser typing and "plain" clicks in your logged-in browser.
- **Protects you today:** dangerous keys, closing apps, Wi-Fi off and every recycle now ask (fixed 4 Dec).
- **Would close it:** you choose which of these move to "asks" in 7.1 (F2).

## R-4 "Always allow" rules are too wide — **Medium** · 7.1
- **What could happen:** a remembered yes works for every caller (timers, voice, automations, the cloud copy) and
  some cover a lot: any code, a browser click by label on any site, all of one app's tools, a whole parent folder.
- **Protects you today:** the rules are listed in Settings → Always allowed and can be removed.
- **Would close it:** rules per project, browser rules per site, and used only for requests you typed (F3).
- **Update 7 Dec (round 4, A14): partly closed, now Low.** Rules are used only for requests the owner typed (the chat box, a skill question, flashcards); timers, automations, watchers, voice, the phone, other apps and retries always ask (recorded as "rule_not_used"). Browser typing is asked per site (A2). Left: rules are still not per project.

## R-5 Automations act with your full rights — **Medium** · 7.1
- **What could happen:** standing goals, "do" rules with ask-first switched off, and a watched folder with a goal
  run tasks on their own; the watched folder has no ask-first at all. Switching ask-first off isn't recorded.
- **Would close it:** automations get their own (stricter) rules (F4).

## R-6 Other apps' "read-only" tools are trusted on their word — **Medium** · 7.1
- **What could happen:** an MCP app labels a tool read-only itself; such calls never ask and aren't recorded.
- **Would close it:** read calls recorded and covered by project rules (F5).
- **Update 7 Dec (round 4, A11): partly closed, now Low.** A tool whose name says it changes something (delete, send, create, set, play…) is never taken as read-only; reads and change requests are recorded. Left: a tool with a harmless name that really changes things is still trusted.

## R-7 An approved own tool can run again with new inputs — **Medium** · owner's choice (Q34)
- **Update 22 Dec (audit):** the owner chose "approve once; it asks again only if its code changes". Outside text in the inputs is marked as outside text (A10). Whether to ask again when the inputs came from outside text is still the owner's decision.
- **What could happen:** after one yes, the AI can call the same own tool later with different inputs, with no new
  yes and no record (F6).

## R-8 The phone key alone can read the screen — **Medium** · 7.1
- **What could happen:** whoever holds the phone's key can read window text, take screenshots, list windows, open
  and close apps and lock the laptop; the "phone yes" is the same key holder. Keys never expire. MCP clients can
  search private memories too (F8).
- **Protects you today:** only over your private link; a new pairing code now needs your password (4 Dec); Stop
  all and the Features switch stop everything.
- **Would close it:** reads from the phone also ask on the laptop; keys expire; MCP filters private memories.

## R-10 Parts that would need checks if they are ever switched on — **Low** · later
- AsyncTerminal, AtomicFiles and `Patcher.propose_*` can't be reached by the AI today; if they are wired up they need
  a permission check, an approval and a stop hook first (F31).

## Closed

### R-9 Projects don't enforce anything yet — **Low** · 7.1
- **What could happen:** a project's rules are only words in the planner's prompt, so nothing is stopped in code
  (F10). This is exactly step 7.1.
- **Closed 8 Dec (reviewer): 7.1 put project rules in the one check point; Q30 tests that a tool turned off in a project is refused from the chat, the phone, other apps and automations.**
