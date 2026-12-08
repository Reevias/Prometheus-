# Never run on Windows or on your laptop

## R-25 Nothing in M7 has run on Windows yet — **High** · owner (make the repo public)
- **What could happen:** a fix that works on Linux could fail on Windows. All M7 work (STOP ALL reaching everything,
  the password box, ask-first keys, the linked record) was tested on Linux only. Windows behaviour is mocked in the
  tests: NOT VERIFIED.
- **Would close it:** GitHub's Windows run (blocked while the repo is private: no runner starts), then your laptop
  check of STOP ALL and the new password box.
- **Update 8 Dec (reviewer): now Medium.** GitHub's `windows-latest` runs (Python 3.14 and 3.15, the click-through and
  the add-ons) pass on the M7 branch, so the code runs on Windows. That is not your laptop: the laptop check of the
  latest commit is still owed (R-41), and the parts below never ran anywhere real.

## R-34 Windows-only stop paths never ran — **Medium**
- Ending the Windows Sandbox, closing the sandbox's Job Object, and ending MCP servers' whole process tree on Windows.
- Since 8 Dec (review Q54) a stop or a timeout also ends the sandbox window and session (`WindowsSandboxClient.exe`,
  `WindowsSandboxRemoteSession.exe`); tested with Windows faked only. GitHub's Windows runners have no Windows
  Sandbox, so this needs the laptop.

## R-35 M5 and M6 laptop, phone and Render checks are still owed — **Medium**
- See `docs/reports/M5_REPORT.md` and `docs/reports/M6_REPORT.md` (NOT VERIFIED parts).

## R-36 The first full run on the real laptop is still owed — **Medium**
- Wi-Fi on non-English Windows, voice on the real microphone, Windows Sandbox, Google sign-in and more:
  `docs/missing.md` → "Testing still owed".
