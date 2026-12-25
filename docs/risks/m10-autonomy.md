# M10 autonomy: residual risks (26 Dec 2026, NOT VERIFIED on the owner's laptop)
Plain list of what can still go wrong. Each has a number so the audit can tick it off.

- **A-1 Grants need Windows.** The signing key lives in Windows Credential Manager. Anyone who can run code as the owner on the laptop can read it (same as every key Prometheus keeps, M7 R-12). Then they could sign their own grant. The screen-only rule (password, this laptop, one-use proof) stops anything *inside* Prometheus, not malware outside it.
- **A-2 A signed grant is a standing permission.** Inside it, a task runs with no question: tools, folders, runs a day, up to 90 days. Mitigation: free or local AI only, never-alone list, per-day limit, "While you were away", end any time.
- **A-3 Folder scope covers changes, not reads.** Reads follow the normal read rules.
- **A-4 Standing goals** (reminders of kind goal) are outside grants and behave as before.
- **A-5 A new thread that is not started through `start_job` or a context copy would not carry the grant.** It would then run as an ordinary task (which asks), not wider. `find_direct_starts` lint watches direct thread starts.
- **A-6 Voice has no speaker check (R-26, still the owner's choice).** Since the 26 Dec audit (bug 350) a spoken yes is limited to opening a YouTube, GitHub or Wikipedia page just asked about; files and other sites need the screen. Echo of Prometheus's own question is ignored by the loop's echo check, which skips lines shorter than 8 characters, so a bare "yes" relies on the question's wording ("Say yes or no") and the 60-second window.
- **A-7 The 4-a-day limit counts delivered notices only for sources routed through the helper** (watchers, deadlines, revision, money, granted automations). Other notices (update, phone-wait, "waiting for your yes") are not counted and still pop up as before.
- **A-8 Clock.** Time-based limits use the laptop clock with a stored high-water mark: moving the clock back refuses the grant; moving it forward can end a grant early (safe) or make a rolling 24 hours pass sooner. Needs the owner's Windows account to change.
- **A-9 Memory upkeep links by (subject, attribute, value) text only.** Near-duplicates are not linked. Nothing is deleted, so the worst case is a missing link.
