# Prometheus action map (M7 step 7.0, 4 Dec 2026)

> **Status note (22 Dec 2026, M7 closing audit):** this file is the 4 Dec 2026 baseline. Most gaps it lists (F1–F31) were fixed in M7 steps 7.1–7.7, the round-4 attack fixes and the reviewer's Q1–Q57. What is still open is in `docs/reports/M7_REPORT.md` and `docs/risks/`; read those for today's state.

Every way Prometheus can act today: who can start it, whether it asks, how STOP ALL reaches it, whether it can be
undone, and whether it is recorded. **Checked against the code** on branch `prometheus-v3` at `1afb982`. The docs
were not taken on trust. Nothing was run: this is a code reading on Linux. Windows behaviour is **NOT VERIFIED**.

Gaps are marked **F1–F31**. The full list, and the step that fixes each one, is in `docs/m7/M7_PLAN.md` under
"7.0 findings".

## How the controls work today (the ground truth for everything below)

| Control | Where | What it really does |
|---|---|---|
| **Tool permissions** | `safety/permissions.py`; built at `app.py:346` from each agent's `tools` set | `check(agent, tool)` gives DENY (tool not in the agent's set), ASK or ALLOW. **The only central enforcement is `ctx.use()` (`agents/base.py:62-65`), and it blocks DENY only.** ASK is never enforced centrally: each agent must remember to call `approvals.request` or `ctx.ask` itself (F1). The only other caller is `own_agents.py:254`, which is also DENY-only. |
| **Approvals page** (`R` below) | `safety/approvals.py:32` `request()` | Queued on the Approvals page and written to the audit. Never remembered. `resolve()` refuses while STOP ALL is on (`:60`, `:66`). |
| **Ask in chat** (`C` below) | `approvals.py:39` `ask()` | A yes in the chat. "Always" stores an allow rule (exact thing, or broad: its site or folder). After that, **any caller in any chat** runs it at once, without asking (`:45-50`): timers, voice and automations included. Rules are skipped while STOP ALL is on. |
| **STOP ALL** | `POST /kill`, `web/routes.py:2071-2081`; `safety/killswitch.py` | (1) trips the kill switch, which runs its hooks: pause every job in state `running` that is not a service loop (`jobs/store.py:358-371`), end the programs tracked by `jobs/limits.py` (`:223-250`), and stop PC control (`pc_control/controller.py:83`, `agent.py:96`); (2) sets `settings.paused` and saves it; (3) `voice.stop()`; (4) writes the audit row `user/kill`. Kept after a restart (`app.py:439`). **Python threads are never killed.** Work stops only where the code calls `killswitch.check()` or reads `is_set` / `paused()`. Graph steps also have `STEP_STOP` (`jobs/graph.py:383`). |
| **Resume** | `POST /kill/reset`, `routes.py:2083` | Clears the switch. Paused jobs stay paused until their own Resume (M5 rule). Needs only a logged-in session (F9). |
| **Audit log** | `memory/store.py:786` `audit()` | A plain `audit_log` table in `memory.db`: no link between entries, no retention, actor is a free text like `"user"` (F17). |
| **Undo** | `undo.py:46-107`, `agents/undo_agent.py`, file journal `actions/journal.py` | Only the **last** undoable item, within 1 hour: reminder or goal, saved fact, Google event added, model switch, a file-journal run. "Email" says it can't be undone (F19). |
| **Project rules** | `projects.py:25-49, 362-382`; `app.py:534` | **None apply to any action today.** A project is a name, a folder, "about" text and notes. It only adds a line to the planner's prompt ("use that folder"); nothing enforces it (F10). Every row below is therefore "global rules only". |
| **Outside text** | `untrusted()` wrappers | Web, email, files, page text and loop observations reach the model wrapped (`loop.py:195`; tests in `test_v16_redteam.py`). The holes are listed in F23. |

How a model action is run: every path ends in `Orchestrator._run_step` (`orchestrator/planner.py:728`). The normal plan
gets there through `_execute` / `_step_with_repairs` (`:983`, `:1038`), task graphs through `:1109`, and the
think-act-look loop calls `_run_step` straight away (`loop.py:186`). STOP ALL is checked before each step or round
(`planner.py:983`, `:1109`; `loop.py:141`) and at the start of every model call (`models/router.py:267`), **not during
a step**.

Key for the tables: **R** = Approvals page, **C** = ask in chat (can be remembered), **—** = nothing.
"Before step" = only the check before the step starts; a step that is already running carries on.

## 1. Tools the AI model can call (agents)
7.1 hook: `ctx.use` / `Permissions.check` (add the chat's project), plus each agent's `ask`/`request`.

| Action | Code | Started by | Asks | STOP ALL | Undo | Recorded | Gap |
|---|---|---|---|---|---|---|---|
| Files: create, copy, move, rename, new folder | `agents/files.py:350-414` | model, automations, standing goals | — (`move_files` is ALLOW); copying or moving a runnable file: R (`:359`) | between items (`:311`); one big `copytree` runs on (`actions/files.py:148`) | file journal | journal only, no audit | F2, F18 |
| Files: recycle up to 10 per task | `files.py:37, 428-439` | same | — | between items (`:521`) | **no** (Recycle Bin by hand) | journal only | F2, F19 |
| Files: recycle > 10, copy/move runnable, after the yes | `files.py:449-478, 536-538` | owner's yes | R | **no** (no kill switch passed in; up to 5000 items) | partly | approval audit | F13 |
| Sort a whole folder | `agents/file_sorter.py:112-160` | model | — | per file | journal | audit per move | F2 |
| Save a file from translate / jobs | `translate_agent.py:75`, `jobs_agent.py:194` | model | — (calls `Files()._create`, skipping the files agent's own check) | before step | journal | — | F7 |
| Study / money export | `study.py:160-167`, `money_agent.py:43` | model | — | before step | **no** (overwrites a same-named file) | — | F19 |
| Obsidian note create / open | `agents/obsidian.py:144, 172-190` | model | — | before step | journal (create) | — | F18 |
| Run Python (laptop sandbox) | `agents/code_agent.py:91, 129`; `sandbox.py:288-335` | model | C, broad rule `code:any` | only inside a graph step (`limits.track`, `sandbox.py:316`); else runs up to 60 s | no | approval audit | F3, F12 |
| Run in Windows Sandbox | `sandbox.py:386-390` | model | C | **no**: untracked, waits up to 240 s | no | approval audit | F12 |
| Move a task to Cloudroom | `code_agent.py:98-123` → `runtime/cloudroom.py:135-186` | model | R, single use, tied to a digest of code + files | see section 3 | no | approval audit | F11 |
| Make a tool | `agents/tools_agent.py:44-53` | model | R (whole code shown) | — | delete in Skills | approval audit | — |
| Run an approved own tool | `tools_agent.py:55-80` | model | **— after the first yes** (new inputs each time) | as Python sandbox | no | **—** | F6, F18 |
| Own agents: web search / fetch / read files | `own_agents.py:250-298` | model, owner-made agent | — (ALLOW) | `killswitch.check` each round (`:219`) | — | — | — |
| Own agents: open a local file | `own_agents.py:250-298` | same | R every time | same | — | approval audit | — |
| Open a YouTube / GitHub link | `agents/opener.py:280-305` | model | — (`open_link` ALLOW) | before step | — | audit | — |
| Open another link / local file | `opener.py:306-320` | model | C, remembered for the whole site or the whole parent folder | before step | — | approval audit | F3 |
| System: open/close app, window, volume, mute, brightness, dark mode, screenshot, lock, Wi-Fi off, Bluetooth on/off, Store, **keys other than Enter** (ctrl+a, delete, ctrl+x, ctrl+w, alt+tab…) | `agents/system.py:16-41, 223-285`; `laptop.py:261-266, 521` | model, automations | **—** (`system_change` is ALLOW) | before step; `laptop.py` has no check | no | audit | F2 |
| System: Enter, click, type | `system.py:250-262` | model | C (Enter has a broad rule "Pressing Enter in any window") | before step | no | audit | F3 |
| System: power, install app, join Wi-Fi | `system.py:127, 214` | model | R | before step | no | audit | — |
| Focus: close apps, Do Not Disturb | `agents/focus_agent.py:24-27`; `focus.py:129-178` | model | **—** | **no** (focus clock keeps going) | stop focus | **—** | F2, F14 |
| Screen agent: look | `agents/screen_agent.py:80-86` | model | — (`system_read` ALLOW); screenshot goes to a cloud model | before step | — | — | F30 |
| Screen agent: click | `screen_agent.py:139-189` | model | C (never remembered) / R; same window within 10 min | no check | no | approval audit | — |
| Email: read / search | `agents/email_agent.py:38-56` | model | — | before step | — | — | wrapped ✓ |
| Email: send | `email_agent.py:70-84` | model | R (whole body shown), but filed under `read_files` (ALLOW) | before step | **no** (can't unsend) | approval audit | F1 |
| Browser: open, type, select, "plain" click | `agents/browser_agent.py:30-77, 103-125`; `connectors/browser.py:22-25, 86` | model | **—** (`web_fetch` ALLOW), in a profile that stays logged in | **no** hook for the browser | no | **—** | F2, F12, F18 |
| Browser: "send" click / "pay" click / password | `browser_agent.py:61-75, 96-103` | model | C, remembered as `click:<label>` **with no site** / R / R with the secret | no | no | approval audit | F3 |
| GitHub: read | `agents/github.py:249-266` | model | — | before step | — | — | F23 (own repo unwrapped) |
| GitHub: issue, comment, PR | `github.py:225-247` | model | R | before step | no | approval audit | — |
| Clone a repo | `agents/repo_scout.py:17-32, 75` | model | R | **no** (`subprocess.run`, 300 s, untracked) | delete the folder | approval audit | F12 |
| Other apps (MCP): read-only call | `agents/apps_agent.py:41-42`; `connectors/mcp_client.py:171-173` | model | **—** (trusts the server's own read-only hint) | **no** (server not tracked) | — | **—** | F5, F12 |
| Other apps (MCP): any other call | `apps_agent.py:44-47` | model | C, broad rule `"{app}:*"`; filed under `read_files` | no | no | approval audit | F1, F3 |
| Google calendar: add / move event | `agents/google_agent.py:61, 81` | model | C (exact) | before step | add: yes; **move: no** | approval audit | F19 |
| Reminders: set / cancel | `agents/reminders_agent.py:45-79` | model | — | — | set: yes; **cancel: no** | **—** | F18, F19 |
| Standing goal | `reminders_agent.py:42` → `reminders.py:171-193` | model, then a timer | C (exact) once; **later runs have full rights** | at its steps | yes | approval audit | F4 |
| Change the AI model | `agents/settings_agent.py:44`; `app.py:368-381` | model | C (exact) | — | yes | approval audit | F30 (no $1/$4 check) |
| PC control: read the screen | `pc_control/agent.py:166-184` | model | C, broad `pc_read` remembered for ever | yes: before + stop hook mid-read | — | audit | F3 |
| PC control: click / type / keys / switch app | `pc_control/agent.py:186-194`; `controller.py:142-176` | model | R every time, full text shown | yes: before + `stop_check` mid-action | no | approval audit | — |
| Phone: tap, type, message, call, setting, open app | `agents/phone_agent.py:157-345` → `phone.py:441-737` | model | R every time | before each mobile-mcp call (`phone.py:433-459`) | **no** (a sent message or call can't be undone) | approval audit | — |
| Phone: look, notifications, battery | `phone_agent.py:161-211, 321` | model | C, broad `phone:read` | before each call | — | audit | F3 |
| Antigravity job (spends money) | `agents/antigravity.py:93, 120-150` | model | R | yes: `should_stop` polling | no | audit | — |
| Lecture job | `agents/lecture_agent.py:35` | model | — | job pause + each model call; local transcription: not sure | — | — | F18 |
| Any model call (spends money) | `models/router.py:265-380` | every agent | paid only after "yes, use paid", **except** the head model or a heavy-job card (`:305`) | before each call; a reply already streaming runs on | — | budget record | — |
| Not reachable by the model today: AsyncTerminal, AtomicFiles, Patcher | `app.py:358, 460-461`; `selfedit/patcher.py:89-148` | — | Patcher: R | AsyncTerminal: no kill-switch hook | backups | — | F31 |

## 2. Things that act by themselves (timers, watchers, voice, boot)
7.1 hook: the `start_task` calls in `automations.py:149`, `reminders.py:187`, `watchers.py:177`, which pick a chat and
so a project.

| Action | Code | Started by | Asks | STOP ALL | Undo | Recorded | Gap |
|---|---|---|---|---|---|---|---|
| Daily jobs: learn, memory tidy, repo of the day, backup, Cloudroom storage, self-update | `daily.py:46-110` | timer 23:30 | — | **one** `paused()` check (`:106`), then all of them run | partly | audit "daily" | F13 |
| Nightly rewrite of the "learned" prompt | `learning.py:24-68` | daily | **—** | through daily | git rollback (`pages_v3.py:868-875`) | audit | F26 |
| Self-update: fetch, fast-forward, restart | `autoupdate.py:56-90, 118-143`; `launcher.py:217-270` | daily (on by default, `config.py:85`) | only if `pyproject.toml` or a new top-level folder changes (`launcher.py:231`) | kill switch checked before (`:63`) | only if pip fails | audit "auto_update" | **F22** |
| Reminder rings (chat, notification, voice) | `reminders.py:152-170, 195` | timer | — | **no** (by design) | — | **—** | F14 |
| Standing goal runs | `reminders.py:172-193`; `automations.py:197` | timer | only with ask-first | partly: the task stops, but an approval is still filed and the run time moves on, so that run is lost | — | **—** | F4, F14 |
| Automation "remind" | `automations.py:128-136` | watcher | — | yes (`watchers.py:233`) | — | audit | — |
| Automation "do" → full task | `automations.py:137-151` | battery / disk / CPU / new-file watcher | ask-first on by default; **can be switched off** (`pages_v3.py:1939`, not audited) | yes | — | audit | F4 |
| Watched folder with a goal → full task | `watchers.py:170-177` | watcher | **— (no ask-first option)** | yes | — | **—** | F4, F18 |
| Email / webhook alerts | `watchers.py:180-213` | watcher, outside HTTP | — (text is shown, never obeyed) | yes | — | — | — |
| Briefings, study nudge, money scan + Excel, health, exams, weekly report | `briefing.py:227-257, 381-400` | timer | — | yes (`:235`) | **no** (Excel is outside the journal) | — | F19 |
| Resume tasks paused by an AI limit | `resume.py:195-318` | timer | — | yes (`:200`) | — | **—** | F18 |
| Sync with the cloud copy (every 10 min) | `sync.py:225-283` | timer | goals from the cloud: R (`:252-263`) | loop yes (`:272`); mid-request no | — | **—** | F18 |
| File and photo index | `file_index.py:172-186` | timer | — | yes | — | — | — |
| Clipboard / screenshot memory | `clipboard.py:158-178` | poll every 2 s | — (secret filter `:21`) | yes | auto-deleted after 7 days | — | — |
| Skills library refresh | `repos/library.py:450-465` | boot + daily | — | **no** (own stop event only) | — | — | F14 |
| Library skill offered to the planner | `skillbook.py:98-139`; `library.py:9-14` | planner | — | — | switch off | — | F27 |
| Repo of the day → candidates | `repo_of_day.py:268-350` | daily | adding = R "add_skill" | through daily | — | audit | — |
| Shipped prompts replace unedited copies | `selfedit/prompts.py:69-78` | boot | — (only when the hash is in `KNOWN_OLD`) | — | git | — | — |
| Wake word → voice command → task | `voice/service.py:237-251`; `voice/loop.py:90-137` | anyone who speaks | as typed; voice **can't** approve (`resolve` is called only from web routes) | yes: mic off on /kill; `start()` refuses while stopped (`:89-92`) | — | audit (length only) | F25 |
| Double clap → spoken brief (email, plan, money) | `voice/loop.py:261-272`; `voice/brief.py:137-152` | anyone who claps | — | yes (mic off) | — | audit | F25 |
| "remember / forget / change X to Y" | `remember.py:50-122`; `planner.py:866-889` | owner, voice, automation text | — | **no** (runs before any check) | **no** for forget / change | **—** | F16 |
| Phone waiter re-runs waiting requests | `phone_wait.py:88-143` | timer | the task's own asks | yes (paused) | — | chat only | — |

## 3. Runtimes, jobs and child programs
7.1 hook: `runtime/local.py` and `runtime/cloudroom.py` `submit()`, and `jobs/graph.py` step start.

| Action | Code | Started by | Asks | STOP ALL | Undo | Recorded | Gap |
|---|---|---|---|---|---|---|---|
| Chat task (`kind="task"`) | `app.py:131-166` | owner, phone, cloud copy | the tools' own asks | jobs paused; `_task_slot` gives up; checks between steps | Carry on | job events | — |
| Graph steps / child agents | `jobs/graph.py:302-438` | model, automations | each step's agent | between steps: nothing new starts, graph paused (`:333-335`); mid-step only at model calls / tracked programs | Resume | job events | — |
| Tracked child programs | `jobs/limits.py:33, 121-250` | graph steps only (`CHILD_KINDS`) | — | killed (Windows Job Object; Linux `killpg`) | — | — | F12, F21 |
| Cloudroom move waiting for its receipt (`pending`) | `runtime/cloudroom.py:304-337` | approval thread | (yes already given) | **no**: `pause_all` skips `pending`; retries for ~52 s and still sends | — | job events | **F11** |
| Cloudroom task running on Render | `cloudroom.py:339-396`; `cloudroom_server.py:145-164` | Render | — | **no cancel is sent**: the laptop row is paused and stops following; the task runs to the end (≤ 300 s) and is delivered on Resume | Stop button sends `/cancel` (errors swallowed, `:204-207`) | job events | **F11**, F20 |
| Render runs the code | `cloudroom_server.py:73-91`; `sandbox.py:288-331` | Render | — | only through a cancel; `should_stop` every 0.5 s | — | Render memory only | network block is in-process, not the kernel |
| Cloudroom result put into the chat | `cloudroom.py:432-445` | Render's answer | — | — | — | chat message | **F23** (saved as an assistant message, not wrapped) |
| Resume a Cloudroom job | `cloudroom.py:219-226`; `routes.py:437` | owner | — | **not checked** | — | audit | F11 |
| AsyncTerminal (M1) | `actions/terminal.py:350-605` | nothing calls it today | — | own `stop_all`; Windows Job Object kill-on-close; Linux `killpg` | — | — | F21, F31 |

## 4. PC and phone control, the phone link, the cloud copy
7.1 hook: `remote_control.py` `propose()` and `phone.py` laptop jobs.

| Action | Code | Started by | Asks | STOP ALL | Undo | Recorded | Gap |
|---|---|---|---|---|---|---|---|
| mobile-mcp server process | `connectors/mcp_client.py:29-41, 85-89` | first phone call | — | **no hook; keeps running**; gets the full environment; on Windows `terminate()` leaves `node` running | — | **—** | F12 |
| Phone → laptop: volume, apps, lock, screenshot, read window controls, list windows | `remote_control.py:351-407` | phone with the device key | the "phone yes" is the **same key holder** confirming the token it was just given (`:372-393`) | refused while stopped (`web/remote_routes.py:24`) | — | audit (typed text not logged) | **F8** |
| Phone → laptop: click, type, keys, switch app | `remote_control.py:395-463` | phone with the device key | phone confirm + laptop R (single use, 10 min) | refused while stopped (`:456`) | — | audit | — |
| Pairing a phone | `remote_control.py:266-297`; `remote_routes.py:52, 97` | owner makes the code; phone pairs | 8 characters, 5 min, 5 tries; making the code needs no password | pairing refused while stopped; the code can still be made | revoke | audit | F9 |
| Laptop jobs from the phone / cloud copy | `phone.py:176-243` | cloud copy (sync key) | changing jobs: R; **read-only jobs: —** (`:198-202`) | loop gated by paused | — | **—** for read-only | F8 |
| Backup now / nightly backup upload | `routes.py:1861-1877`; `backup.py:244-318` | owner button; daily | — | **no** (Backup now starts while stopped; 8 MB chunks, no check) | deletes old Drive copies | daily audit only | F13, F15 |
| Cloudroom storage flush | `cloudroom_storage.py:271-358, 444` | daily | — (Features switch) | **no** mid-flush | clashes kept; `_forget` deletes on Drive | **—** per upload | F13, F18 |
| Restore | `backup.py:320-355`; `cli.py:87` | owner (CLI) | — | not checked | `memory.db` only (`.before-restore`); same-named files in Documents are overwritten | **—** | F19 |
| Voice microphone | `voice/service.py:87-92` | owner | — | stopped by `/kill` itself, not by a kill-switch hook | — | — | F15 |

## 5. Web routes and other doors in
All routes go through one guard (`server.py:162-179`): login session cookie (HttpOnly, SameSite=Strict, 12 h) and a
CSRF header on every non-GET request. Open without a session: `/login`, `/healthz`, `/google/callback`, static files,
and routes that check their own secret: `/hooks*`, `/api/remote/*`, `/api/mcp`, `/api/sync`, `/api/notify`,
`/api/laptop-jobs`. The Host header allows only localhost unless `allow_lan` is on (`server.py:373`). The Android app
is a browser window on the cloud copy: the phone gets the **full owner web UI** after the password, including
Approve and Resume.
7.1 hook: none needed for most routes (they act as the owner); the routes that start tasks or tools go through §1–§3.

| Route / door | Code | Who can call it | Extra check | During STOP ALL | Undo | Recorded | Gap |
|---|---|---|---|---|---|---|---|
| Login | `server.py:186-193` | anyone | 5 tries / 5 min; from 127.0.0.1 the first `X-Forwarded-For` value is the client | works | — | audit | **F24** |
| STOP ALL `/kill` | `routes.py:2071` | session | — | — | Resume | audit | — |
| Resume `/kill/reset` | `routes.py:2083` | session | **nothing more** (also turns the mic back on) | — | Stop again | audit | F9 |
| Approve / Reject | `pages_v3.py:1147`; `routes.py:853` ("always" stores a rule) | session | a password only for kinds that need a secret | refused ✓ | remove the rule | audit, actor `"user"` with no device | F9, F17 |
| Settings: budget, models, task cap, `allow_lan`, paid-yes, autoupdate | `routes.py:1187, 1218, 2093, 1487` | session | **no password** | works | — | partly | F9 |
| New MCP token / webhook token | `routes.py:1159, 1955` | session | **no password** | works | — | audit | F9 |
| `GET /settings` creates a webhook token | `routes.py:1087-1090` | session | — | works | — | **—** | F28 |
| Keys add / delete | `routes.py:1247, 2055` | session | password | works | — | audit | — |
| Other apps: add **and start** an MCP command | `routes.py:1618-1645` | session | password | **works (starts a program)** | remove | audit | F15 |
| Other apps: switch on, enable | `routes.py:1649`; `pages_v3.py:1830` | session | **no password** | works | switch off | toggle: **—** | F15, F18 |
| Disconnect (deletes GitHub / Google tokens) | `pages_v3.py:1798-1810` | session | **no password** (key delete needs one) | works | no | audit | F9 |
| Change the mobile-mcp command | `routes.py:1775` | session | password unless default | works | — | audit | — |
| Cloudroom / cloud copy set-up | `routes.py:1792, 1817` | session | password | works | — | audit | — |
| Sync now / cloud save | `routes.py:1837, 1817` | session | — | **works** | — | sync: **—** | F15 |
| Backup set-up / switch / now | `routes.py:1842-1877` | session | — | **works** | — | set-up only | F15, F18 |
| Voice on / set-up / speech | `routes.py:1360-1382` | session | — | **works (mic back on)** | — | audit | F15 |
| Voice profile forget | `routes.py:1352` | session | — | works | **no** | **—** | F18, F19 |
| Send a message, try a skill, retry / resume a task, run an automation | `routes.py:556`; `pages_v3.py:207, 228, 430, 1286` | session | the tools ask | created, but the task gives up while stopped | — | audit | — |
| Job actions (stop / pause / resume / rerun) | `routes.py:399-437` | session | rerun checks STOP ALL (`:415`) | graph resume checked later; **Cloudroom resume not checked** | — | audit | F11 |
| Skill switch on / accept candidate (runs trial scripts) | `pages_v3.py:403-419, 620-665`; `repos/trial.py:120-171` | session | the click is the yes | **works (runs scripts in the sandbox)** | switch off | switch only | F15 |
| Skill add / remove (`rmtree`) | `pages_v3.py:448-485` | session | — | works | **remove: no** | audit | F19 |
| Memory wipe | `pages_v3.py:932` | session | must type a phrase | works | **no** | audit | F19 |
| Memory / document / lesson edit or delete | `pages_v3.py:801-884` | session | — | works | facts only (`:841`) | mostly | F19 |
| Chat / message / task delete | `routes.py:593, 792`; `pages_v3.py:247` | session | — | works | **no** | audit | F19 |
| Project delete (from the trash) / import a zip | `pages_v3.py:2068, 2157` | session | two-step trash; path policy | works | trash | audit | — |
| Recycle an output | `routes.py:206` | session | path policy; kill switch passed in | checked | Recycle Bin | audit | — |
| Activity undo | `pages_v3.py:1103` | session | — | works | — | audit | F15 |
| Automation rule: ask-first off / edit / switch | `pages_v3.py:1932-1945` | session | — | works | — | ask-first and edit: **—** | F4, F18 |
| Open a file, folder or link (outputs, project files, sources) | `routes.py:820, 880`; `pages_v3.py:1506, 2134` | session | allowed file types / safe URL | works | — | partly | — |
| Phone pairing code / revoke | `remote_routes.py:97, 101` | session | Features switch | code: works | revoke | audit | F9 |
| Phone remote API `/api/remote/*` | `remote_routes.py:14-80`; `remote_control.py:32-65` | phone with the device key on the private link (Tailscale or loopback, no proxy headers) | device key (hashed, constant-time); per-host limiter | refused (423) ✓ | — | audit | F8 |
| `/api/sync`, `/api/notify`, `/api/laptop-jobs` | `server.py:231-314` | holder of the sync key, "local only" | bearer + client must be 127.0.0.1 | sync works | — | **—** | F24, F18 |
| `/api/mcp` and `prometheus mcp` (Prometheus as an MCP server) | `server.py:317-324`; `mcp_server.py` | MCP client with the token, local only | bearer | `ask` (read-only task) stops; `request_action` files an approval | — | audit (tool name, caller's own name) | F8 |
| Webhooks `/hooks`, `/hooks/{token}[/sms]` | `server.py:272-361` | anyone with the webhook token (header or URL) | token | works (watcher message, money row) | — | sms: **—** | F28 |
| `GET /google/callback` | `routes.py:2028` | anyone with a valid OAuth state | 10-min state | works | — | audit | — |
| GETs with side effects: `/push/key`, `/voice/preview`, `/settings/model-cards/check` | `routes.py:754, 1416, 992` | session | — | works | — | — | F28 |
| CLI `init`, `cloud-setup`, `restore`, `update` | `cli.py:16-32, 74, 87, 191` | local shell | **init replaces the password without the old one** | `update` not checked | — | **—** | F29 |
| Tray Quit, Ctrl+Alt+P | `desktop.py:172-184`; `hotkey.py` | local desktop | Quit sends CSRF | — | — | quit: audit | — |

## What is sound (checked, not just claimed)
- Every state-changing route needs a session + CSRF, except the self-checked doors above (`tests/test_server_auth.py`).
- Approvals can't be decided while STOP ALL is on; the phone key, MCP clients and voice can't approve anything.
- The phone remote API is refused while stopped, accepts only the private link, and keeps only a hash of each device key.
- Cloudroom requests and receipts are signed (HMAC, time and nonce); the token never travels; each move needs its own
  yes tied to the exact code and files (`tests/test_v3_m6_cloudroom.py`).
- PC-control input and phone actions ask every time, and STOP ALL reaches PC control mid-action.
- File paths are checked against links, junctions, UNC, device names and `..` (`tests/test_v3_paths_security.py`).
</content>

## Addendum (22 Dec 2026, M7 closing audit): agents the map did not name
Found by comparing the map with the agent list. Read from each agent's `tools` set (not run).

| Agent | Tools | Who starts it | Asks? | STOP ALL | Recorded / undo |
|---|---|---|---|---|---|
| `assignments` | system_read | owner or planner | putting a deadline on Google Calendar asks first (`assignment_calendar`); the list itself is Prometheus's own | approvals refused while stopped | step record |
| `documents` | call_model, read_files | owner or planner | no (reads files the owner points at) | model calls refuse while stopped | step record; outside text fenced |
| `guide` | call_model | planner (a skill's how-to) | no | model calls refuse while stopped | outside skills fenced (Q51) |
| `homework` | call_model, read_files | owner or planner | no | model calls refuse while stopped | step record |
| `photos` | move_files, read_files | owner or planner | sorting asks first (`photo_sort` approval, `photos_agent.py:48`) | approvals refused while stopped | journal; undo through the file journal |
| `reader` | call_model, read_files | owner or planner | no | model calls refuse while stopped | step record |
| `research` | call_model, web_fetch, web_search | owner or planner | no (read-only web); private inputs refused | model calls refuse while stopped | page text fenced as outside text (A1) |
| `wikipedia` | call_model, web_fetch, web_search | owner or planner | no (read-only web) | model calls refuse while stopped | outside text fenced |

## Addendum (26 Dec 2026, M10): the autonomous paths added
Every new way Prometheus acts or speaks without being asked in the moment. All go through the M7 check point
(`agents/base.py ctx.use`, `planner._run_step`, `safety/approvals.py`, `safety/paths.py`), now with `safety/grants.py` inside it.
NOT VERIFIED on the owner's laptop.

| Action | Code | Started by | Asks | STOP ALL | Undo | Recorded |
|---|---|---|---|---|---|---|
| Automation runs by itself | `automations.py _fire_do` → `start_task(origin="automation", grant=…)` | a watcher event | only outside its signed grant (tools, folders, runs a day, expiry), never for never-alone tools | `_fire_do` asks instead; the run checks the switch at every step and tool | the file journal (moves) | audit `automation/ran_in_grant`, `finished`, `asked_*`, `outside_grant` |
| Make, edit, loosen an automation | `web/pages_v3.py screen_only` | the owner, at this laptop's screen | the password for grants | refused (423) for grants | delete the rule | audit `add_automation`, `automation_change_refused` |
| Sign or end a grant | `safety/grants.py Grants.issue`, `/api/v3/automations/rules/{id}/grant` | the owner, local screen, password, one-use proof | — | 423 while stopped | end it any time (also from the phone) | audit `user/grant_signed`, `grants/grant_issued`, `grants/grant_ended` |
| Spoken "stop everything", "mute" | `voice/act.py SpokenGate.handle` | a voice line | no | it IS Stop all | resume with the password | audit `voice/kill`, `voice/mute` |
| Spoken yes/no | `voice/act.py` | a voice line after a read-out question | opening a link or a file only; 60 s; same chat | refused while stopped | — | audit `voice/spoken_yes` |
| Proactive notice (sound, toast, phone push) | `helper.py Helper.offer` ← `watchers.py alert` | a watcher | no (it only tells) | nothing sent, queue dropped, speech cut | — | audit `helper/sent|quiet|limit|stopped` |
| Memory upkeep job | `memory/upkeep.py` ← `daily.py` | the nightly timer | no (links and vectors only) | `may_run` refuses; checked between steps | links can be dropped; nothing deleted | audit `memory/upkeep`, `upkeep_skipped` |
| "While you were away" | `away.py` | opening Home / the evening wrap-up | no | read only | — | reads the audit log |
