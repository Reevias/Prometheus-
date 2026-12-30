# Known limits of Prometheus 3.0 (in plain words)

What Prometheus can't do yet, what could go wrong, and what is still unproven. Written 22 Dec 2026 for M9 from every
open item in `docs/risks/` (the R-numbers below are the ones in that folder: look there for the full story) and the M1 to
M8 reports. Nothing here is hidden to make the release look better. If a limit is fixed later, move it to the bottom.

**Tested where:** GitHub's Windows and Linux machines, a Linux box, and parts on the owner's laptop. A line saying
**NOT VERIFIED** has never run on real hardware.

## 0. M10 (autonomy), 26 Dec 2026, NOT VERIFIED on the laptop
- **Grants only exist on Windows** (they are signed with a key in Credential Manager). On Linux or macOS every automation asks first.
- **Nobody checks who is speaking (R-26).** A spoken yes can only open a link or a file you were just asked about. Audio from a video near the mic could answer such a question.
- **The proactive helper and memory upkeep are off** until you switch them on in Settings → Features.
- A grant covers one automation, 90 days at most. A rule edit ends it. Renewing is done at the screen with your password.

## 1. Things you should know before you trust it
- **Updates install by themselves, with no signature and no yes (R-1).** Anyone who can push to your GitHub repository
  could get their code run on your laptop the next night. Protected only by: a stolen-token is the main way in, git hooks
  are off, big changes ask. You chose to keep this (4 Dec 2026); it stays on the list.
- **Setup.exe is not signed.** Windows says "Windows protected your PC". Click *More info → Run anyway*. You can check
  the file against the SHA-256 in `SHA256SUMS.txt` on the Release page. Setup downloads Prometheus, Python, Git and
  other tools from the internet while it installs; it does not work offline.
- **Voice has no speaker check (R-26).** Anyone who says the wake phrase, or claps twice, can give orders; a double clap
  can read your email, plan and money aloud.
- **Things Prometheus does without asking again.** An approved own tool runs again with new inputs without a new yes (R-7,
  your choice, Q34). "Always allow" rules are shared by every project and can be wide (R-4). Automations act with your
  full rights (R-5). Some changes still don't ask (R-3). Other apps' "read-only" tools are trusted on their word (R-6).
  The phone key alone can read the screen (R-8). The phone's confirm comes from the same key holder (R-22).
- **Asking isn't checked in one place (R-2).** A new action that forgets to ask would simply not ask. The attack tests
  catch the known ones; a future one needs the same care.
- **Paid AI.** The default Anthropic model costs more than your $1 / $4 line (R-31); it is only used after your yes. A
  model with no price card has no known price (R-32). The lead AI and heavy jobs skip part of the paid check (R-33).
- **Some settings don't ask for the password again (R-18).** A remembered device's cookie works for up to 30 days if it
  is stolen together with the device (R-21).
- **Skills from your own skills library skip the trial run (R-28).** The nightly "learned" prompt changes with no yes (R-27).

## 2. Things that are not proven on real hardware (NOT VERIFIED)
- **Your laptop:** the first full run (R-36): Wi-Fi on non-English Windows, voice on the real microphone, the reminder
  pop-up, Edge window, Windows Sandbox, Google sign-in. The M7 laptop check ran before the reviewer's fixes (R-41).
- **Windows-only stop paths (R-34, R-39):** ending Windows Sandbox, a real `npx` MCP server's process tree.
- **Phone and Render (R-35, M6 check):** a real phone with mobile-mcp, phone control from the phone, the real Render
  Cloudroom (only a local fake was tested), turning real Wi-Fi off, desktop control on an unlocked screen.
- **The shortcut's app id, the APK, the clap and the ElevenLabs voice** (CLAUDE.md "not yet checked").
- **M9 parts:** the GPU reading on built-in graphics (only logic is tested; the Windows calls wait for prompt 4), NVDA
  (no screen-reader pass yet), the one-hour soak and speed numbers **on your laptop**, the Android part of the component
  list and the Release workflow (not yet run on GitHub).
- **Accessibility is checked by Prometheus's own script, not by axe-core** (MPL-2.0 needs your sign-off), so what a script
  can't judge (reading order, meaning) is only covered by the NVDA pass when it is done.

## 3. Missing or partial features (frozen until after M10)
- Undo doesn't cover everything (R-11); the record of what Prometheus did can be cut off at its end or replaced by someone
  with full access to the data folder (R-12); a paused Cloudroom task may have finished on Render (R-13); the Linux
  clean-up is closer to Windows but not equal (R-14); some parts would need checks if switched on later (R-10).
- Per-project rules: not every tool has them (see `docs/risks/m7_7_1_permissions.md`, 11 open points).
- A password typed into a chat (instead of the Security page button) can still be saved or sent on (`m7_7_7_leak_check.md`).
- Memory: automatic memory only understands a few ways of saying things (R-M8-10); a pasted message under 300 characters
  counts as your own words (R-M8-11); guesses aren't shown everywhere yet (R-M8-12); the first use of the built-in meaning
  model downloads it (R-M8-13); reused vectors are matched by text hash only (R-M8-14); a stopped re-index leaves two
  models' vectors until it is run again (R-M8-15); "remember…" in a project chat stays in that project (R-M8-3, your
  decision); some things aren't per project yet (R-M8-4); project folder files (R-M8-6).
- Search score: measured on a fixed test set and beat words-only (74% to 96%), but the set is small, so real-world gain is
  not proven (R-M8-7). Words-only ranking is used when there are no vectors (R-M8-9).
- Licences and the memory model: the model's licence was read in M8, but `granite4.2:3b`'s own licence was not re-read in M9
  (R-M8-1, open item on the check day). Three copyleft helper libraries are used unmodified and wait for your signature
  (`THIRD_PARTY_LICENSES.md`).

## 4. Limits of the machine
- **8 GB RAM, no GPU:** big local models are slow; the built-in meaning model was chosen for its small memory (about 250 MB
  with the app). Several heavy jobs at once wait for free memory (the job limits read real free RAM).
- **Windows first:** Linux and Mac are second-class. Mac was never tested.
- **The free Render plan sleeps** when unused, so the first request from the phone can be slow.
- **The phone app is a thin window onto your cloud copy**, not a separate Prometheus: it needs the cloud copy running.
- **Voice** needs Python 3.14 packages that install on Windows; where they don't, Prometheus works without voice.

## 5. Found in M9 and still open
- **The Windows installer still pulls an old memory-search model (`embeddinggemma-2:270m`)** although memory search now
  uses the built-in model by default (M8). It is an extra 0.3 GB download that Prometheus doesn't use unless you switch
  to it, and its licence (Gemma terms) has no review. Worth removing from `scripts/install-windows.ps1` after the check day.
- **Six tests fail on the Linux sandbox this was built in, on main too** (they need a real network or desktop: planner
  "open" actions, one phone-action test, one web-fetch test). They are not caused by M9 and pass on GitHub's runners; check
  GitHub's run, not the Linux box.
