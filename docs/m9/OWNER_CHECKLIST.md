# Your check day: one list of everything still owed (M2 to M9)

Written 22 Dec 2026 from every laptop-check file, report and risk list in the repo. Do it in one sitting with Antigravity
beside you. For each line tick **Passed**, **Failed** or write a note. A failed line becomes a bug and is fixed; then that
line is checked again. Anything you accept as it is goes into `docs/KNOWN_LIMITS.md`.

Where a line says *(source)* the repo file that asked for it is named, so nothing here is made up.
Items marked **NOT VERIFIED** have never run on real hardware, only on GitHub's Windows machine or on Linux.

---
## 0. Slow set-up first (start these, then carry on while they finish)
| ☐ | What to do | What should happen |
|---|---|---|
| ☐ | **Render:** make the free Render service for the cloud copy (`docs/cloud-setup.md`, `docs/m6/M6_OWNER_GUIDE.md`). | You get an address like `https://your-room.onrender.com`. |
| ☐ | **Phone:** turn on Developer options → USB debugging, plug the phone in, allow the computer. | `adb devices` lists the phone. |
| ☐ | **Screen reader:** say yes (or no) to installing NVDA (free) for the accessibility pass. Antigravity will ask. | NVDA installed, or this block skipped and listed as not done. |
| ☐ | **Update the laptop** to the M9 branch: run the installer, then follow Antigravity's prompt 1 in `docs/m9/ANTIGRAVITY_PROMPTS.md`. | `prometheus doctor` shows the version and no red lines. |

## 1. Laptop: the basics (R-36, `docs/missing.md` §9)
| ☐ | What to do | What should happen |
|---|---|---|
| ☐ | Run **Prometheus-Setup.exe** from the GitHub Release (or the one-line install). On "Windows protected your PC" click *More info → Run anyway*. | Setup finishes; Start menu and Desktop shortcuts appear with the Prometheus icon. |
| ☐ | Right-click the shortcut → Pin to taskbar. | The taskbar shows the Prometheus icon, not Python's. *(shortcut app id: NOT VERIFIED on your laptop)* |
| ☐ | Open Prometheus from the shortcut. | The window opens; Home shows the orbital core, the command bar and the right panel with real CPU / RAM numbers. |
| ☐ | Ask a plain question ("what is photosynthesis"). | An answer appears word by word; the model name shows under it. |
| ☐ | Type "remember that my exam is on 12 March", then "what do you remember about exam". | Saved instantly without waiting for AI; recalled with the same words. |
| ☐ | Type "set a timer for 1 minute". | A reminder is set; a Windows notification pops up after a minute. *(reminder pop-up: NOT VERIFIED)* |
| ☐ | Open **System → Health**. | Every line is OK or says plainly what to do; nothing says OK for something it couldn't read. |
| ☐ | Open **System → Overview**: look at the GPU gauge. | A real percentage for your built-in graphics, or "n/a" if Windows can't give it. Open Task Manager → Performance → GPU and compare: they should be close. *(NOT VERIFIED)* |
| ☐ | **System → Health → Copy a report**, paste it into Notepad. | Readable text; no keys, no passwords, no chat text, no your-name in paths. |
| ☐ | Wi-Fi on non-English Windows: ask "join the Wi-Fi called …" for a network you know. | It asks first, then joins, or says plainly why not. *(R-36)* |
| ☐ | Ask Prometheus to open a website, and to open the Edge browser window. | It asks first; the page opens. *(R-36)* |
| ☐ | Google sign-in (Settings → Connections). | The Google page opens, you approve, Prometheus says connected. *(R-36)* |

## 2. Laptop: stop, safety and approvals (M7: R-25, R-34, R-41)
| ☐ | What to do | What should happen |
|---|---|---|
| ☐ | Start a long task, press **Stop all** at the top. | Everything stops in a couple of seconds; "Everything is stopped" shows; nothing keeps running in Task Manager. |
| ☐ | Press **Resume**, type your password. | It asks for the password again; things can run again. |
| ☐ | Run a script from a task, press Stop all during it. | The script ends; no leftover python.exe. *(Windows Sandbox: R-34, NOT VERIFIED)* |
| ☐ | Connect an "Other app" (MCP), press Stop all. | Its whole process tree ends. *(R-34)* |
| ☐ | Do the M7 checks once more on this **latest** commit: password box, "remember this device", the linked activity record (System → Activity, "record is intact"). | All pass. *(R-41: the earlier check ran before the reviewer's fixes)* |
| ☐ | Ask for something that needs a yes (move files to the Recycle Bin). | It waits on Approvals; "No" does nothing; "Yes" does it; Undo works. |

## 3. Laptop: tasks, agents, repos and memory (M2 to M5, M8)
| ☐ | What to do | What should happen |
|---|---|---|
| ☐ | **M2/M3:** click through Home, Agents, Skills, Tasks, Projects, Memory, Automations, Research, Integrations, System. | Every page opens; sidebar and top bar work; nothing looks cut off. *(M2/M3 laptop check "to come")* |
| ☐ | **M4:** "add repo" for a small repo, say yes on Approvals; open Abilities → Candidates. | Licence, "Looks clean" or "Check this first", a suggested skill. Defender runs for real. *(M4 report, steps 1 to 7)* |
| ☐ | **M4:** add Reevias/Prometheus- as your own repo; accept TheAlgorithms/Python. | Kept as "Check this first"; the accepted one passes its trial and switches on. |
| ☐ | **M4:** paste the GitHub skills-library key in Settings and try publishing (your real library). | Works, or says plainly why not. Only you do this. |
| ☐ | **M4:** a folder path longer than 260 characters. | Refused with a plain message, not a crash. |
| ☐ | **M5:** run the M5 list again (parallel agents, Pause / Carry on, restart keeps jobs paused). | As in `docs/m5/M5_LAPTOP_CHECK.md`; this time on the final code. *(R-35)* |
| ☐ | **M8:** the M8 list once more on the final code (correct Prometheus "actually I prefer…", guesses, Memory page). | As in `docs/m8/M8_LAPTOP_CHECK.md`. |
| ☐ | **Folder reading:** point "file search" at a real folder (Settings → Features). | New files are found by a question the next day or after "read now". |

## 4. Render (the cloud copy and Cloudroom) (M6: R-35)
| ☐ | What to do | What should happen |
|---|---|---|
| ☐ | Put the Render address and key into Settings → Phone and cloud. | "Check now" on System → Devices says the cloud copy answered, with how fast. |
| ☐ | **Health → check online:** `prometheus health --online` in a terminal. | The "Cloud copy link" line says OK. |
| ☐ | Move a small task to Cloudroom. | It asks first; it runs on Render; the result comes back. *(only tested on a local fake Cloudroom so far)* |
| ☐ | Press Stop all while a Cloudroom task runs. | It stops on Render too. *(M7, NOT VERIFIED on Render)* |
| ☐ | Turn the laptop's Wi-Fi off for a minute, do something, turn it on. | Work is kept and sent when it is back. *(the real adapter was never toggled)* |

## 5. Phone (M6, the APK)
| ☐ | What to do | What should happen |
|---|---|---|
| ☐ | Install **Prometheus.apk** from the Release on the phone ("install unknown apps" for Chrome once). | The app opens; type the cloud address or use "Open in the app" from the laptop's Get it on your phone page. |
| ☐ | Log in and read the Home page on the phone. | Same pages as the laptop, laid out for a phone; nothing sideways. |
| ☐ | **Pair the phone for control** (Settings → Phone). Ask from the phone: "what's on my laptop screen". | Asks on the phone first; works. *(NOT VERIFIED)* |
| ☐ | **mobile-mcp** with the phone plugged in: "read my phone screen", "open the Clock app". | It asks first; does it. Needs Node.js 20+ and adb. *(no phone was connected at the M6 check)* |
| ☐ | Phone notifications (push). | A test push arrives on the phone. |
| ☐ | Desktop control on an **unlocked** screen: "type hello in Notepad" with Notepad open. | Asks, then types. *(Windows was locked at the M6 check)* |

## 6. Voice (the "clap and ElevenLabs" items in CLAUDE.md)
| ☐ | What to do | What should happen |
|---|---|---|
| ☐ | Settings → Voice: pick the microphone. Say "Prometheus" and a command. | It hears the right words; "PortAudio MME error" does not appear. |
| ☐ | Clap twice from across the room. | It wakes; it doesn't wake on one clap or on loud music. |
| ☐ | Talk over an answer on speakers. | It stops to listen. |
| ☐ | ElevenLabs: add the key, press Preview. | Speaks in that voice. (Free plan is only a few minutes a month.) |
| ☐ | Kokoro voice (no key): turn it on. | Speaks offline. |

## 7. Speed, stress, accessibility (Antigravity runs these; you watch)
| ☐ | What to do | What should happen |
|---|---|---|
| ☐ | Antigravity prompt 2: **measure speed** (3 runs). | A file `measure-before.json`; Opus then proposes goals and **shows you**; you say yes or change them. Nothing is tuned before your yes. |
| ☐ | Antigravity prompt 3: **stress** (50 jobs, 2,000-message chat, 5,000-file folder). | All pass; the numbers go in `docs/m9/STRESS_RESULTS.md`. |
| ☐ | Antigravity prompt 3b: **one-hour soak**. | "no steady growth found". A leak is a bug. |
| ☐ | Antigravity prompt 4: **GPU reading** against Task Manager. | Within a few percent, or "n/a" with a reason. |
| ☐ | Antigravity prompt 5: **NVDA pass** (Home, chat, approvals, Agents, Memory, Settings by keyboard and screen reader). | Every control is spoken with a sensible name; focus is always visible; a list of problems goes to Sonnet. |
| ☐ | Antigravity prompt 6: **screenshots on the laptop** (`scripts/m9_gallery.py`). | You look through the gallery and say "OK" or list changes (9.5). |

## 8. Decisions only you can make (no testing, just a choice)
| ☐ | Question | Where it is written |
|---|---|---|
| ☐ | **R-1 updates:** keep automatic updates with no signature, or add a signing key / ask before each update? You chose "keep" on 4 Dec; confirm it for 3.0. | `docs/risks/updates.md` |
| ☐ | **R-26 voice:** add a speaker check, or shorten what voice may do? | `docs/risks/ai-and-outside-text.md` |
| ☐ | **R-31 default model:** the default Anthropic model costs more than your $1 / $4 line. Choose a cheaper default? | `docs/risks/money-and-models.md` |
| ☐ | **Q34 own tools:** approve once for good, or ask again for each new input? | `docs/m7/REVIEW_QUEUE.md` |
| ☐ | **Licences:** sign `THIRD_PARTY_LICENSES.md` for pywebpush (with py-vapid), pystray and certifi (all used unmodified). Without your signature the SBOM check lists them as "owner signed: no". | `docs/m9/licence_review.json` |
| ☐ | **Voice licences (new, found by the first Windows SBOM run on 22 Dec):** the optional voice extra (Kokoro) pulls in `phonemizer-fork` (GPL-3.0-or-later) and `espeakng-loader` (MIT code, but it carries the GPL-3.0 espeak-ng program). They are installed separately on your own computer, not bundled. Decide: keep the voice extra as it is, or move to a voice that is not GPL. Also tqdm (MPL-2.0 AND MIT) needs your signature. Nothing is changed until you decide. | Owner |
| ☐ | **Accessibility checker:** the well-known axe-core is MPL-2.0. M9 did not use it. Say if you want it added as a test-only tool. | `docs/m9/M9_REPORT.md` (when written) |
| ☐ | **Granite licence:** the private model's own licence page has not been re-read in M9. Antigravity opens it and quotes the licence line. | `docs/m9/licence_review.json` |
| ☐ | **Version:** after the day, say "release it" and 3.0.0 is raised in one commit, then you run Release. | `docs/m9/M9_PLAN.md`, 9.8 |

---
**Completeness check (Opus, 9.0):** _not yet done_. Opus reads this list against all M2–M8 reports and writes here what, if anything, was missing.
