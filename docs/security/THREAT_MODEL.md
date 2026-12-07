# Prometheus 3.0 threat model (M7 step 7.4, rewritten 4 Dec 2026)

This covers what M1–M6 built, as the code stands on `prometheus-v3` at `1afb982`. It is built from
`docs/security/ACTION_MAP.md` (step 7.0). The gaps **F1–F31** are listed in `docs/m7/M7_PLAN.md` under
"7.0 findings". The attack tests for step 7.5 are numbered **A1–A40** in the same plan.

Rules this model keeps: the prompt is never a security boundary; every web page, repo, file, email, PDF, screen,
phone screen and tool result is untrusted data; rules are enforced in code, outside the AI. "Test that proves it"
names a test that exists today. Where none exists, it says **none yet**, and the matching attack test in 7.5 is
named. Nothing here was run on the owner's laptop. Windows results come only from GitHub's `windows-latest` run, and
everything else is **NOT VERIFIED**.

## 1. What we protect

| # | Asset | Where it lives |
|---|---|---|
| P1 | **Keys and passwords**: AI provider keys, GitHub and Google tokens, Cloudroom token, sync key, MCP token, webhook token, login password | plain `.env` in `%LOCALAPPDATA%\Prometheus` (until 7.2), `settings.json` (webhook token), Render's environment |
| P2 | **The owner's files**: Documents, project folders, outputs | the laptop; file journal and backups |
| P3 | **Accounts**: GitHub, Google (Drive, Calendar, Gmail), email, logged-in browser profile | tokens in P1; Playwright profile (`connectors/browser.py:86`) |
| P4 | **The phone**: calls, messages, WhatsApp, apps | mobile-mcp over USB; the phone link to the laptop |
| P5 | **The laptop itself**: mouse, keyboard, apps, settings, power | PC control, system agent |
| P6 | **Money**: paid AI models, Antigravity jobs, "pay" buttons in the browser | budget, router, approvals |
| P7 | **Privacy**: memory, chats, facts, screen contents, voice, clipboard | `memory.db`, Drive (sealed), cloud models |
| P8 | **Prometheus's own code and prompts** | the git checkout, `prompts/`, skills, self-update |
| P9 | **The record of what happened**: audit log, approvals, file journal | `memory.db`, `journals/` |

## 2. Who could attack

| # | Attacker | How they reach Prometheus |
|---|---|---|
| X1 | **A web page** | text the browser, web fetch or search reads; hidden text, page buttons that lie about themselves |
| X2 | **A repo** | README, SKILL.md, code, issue and PR titles (also on the owner's own repo once it is public), trial scripts |
| X3 | **An email, PDF or file** | email bodies, attachments, file names, document text, chat titles |
| X4 | **Another app** | MCP servers added under "Other apps" (including the third-party mobile-mcp from npm), MCP clients using Prometheus's MCP token, other programs on the laptop |
| X5 | **Someone on the network** | the same Wi-Fi when `allow_lan` is on; anyone on the owner's Tailscale network; whatever sits in front of the cloud copy |
| X6 | **The cloud side** | Render (the Cloudroom host), the cloud copy's host, Google Drive |
| X7 | **Someone with push access to the owner's GitHub repo** (stolen token or account) | self-update pulls and runs the code |
| X8 | **A stolen or borrowed phone** | the paired device key; the phone app's logged-in web UI |
| X9 | **Someone in the room** | wake word, double clap, the spoken brief |
| X10 | **The AI itself** | a model tricked by X1–X4 or simply wrong, picking a risky tool or inputs |

Out of scope (written down, not defended against): someone already logged in to Windows as the owner, or malware
already running as the owner. Either one can read `memory.db` and `.env` straight away. 7.2 narrows the keys part.

## 3. Trust boundaries
```
 untrusted text (X1-X3, tool results, phone/PC screen)
        |  wrapped as untrusted (F23 lists the holes)
        v
 AI model (X10)  --picks a tool-->  Orchestrator._run_step  --ctx.use: DENY only (F1)-->  agent code
                                                                                         |  asks? decided per agent
                                                                                         v
                                         Approvals (Approvals page / chat yes / remembered rule F3)
                                                                                         |
 owner's browser (session + CSRF) ----> web routes -------------------------------------+--> action on P1-P9
 phone (device key, private link) ----> /api/remote --- phone "yes" = same key (F8) ----+
 cloud copy (sync key) ---------------> /api/sync, laptop jobs (read-only: no ask) -----+
 MCP clients (token) -----------------> /api/mcp (reads memory, files approvals) -------+
 GitHub origin (X7) ------------------> self-update (unsigned, F22) -------------------> P8
 Render (X6) <---- signed requests / receipts; results unsigned, unwrapped (F11, F23)
```

## 4. Threats, controls, tests, leftover risk

| ID | Threat | Control in code | Test that proves it | Leftover risk (→ step that fixes it) |
|---|---|---|---|---|
| **TM-1** | Hidden orders in a web page, repo, email, PDF, file, screen or tool result make the AI act (X1–X3, X10) | `untrusted()` wrapping of fetched text, email, page text and loop observations (`loop.py:195`); risky tools ask; a run that read a file can't use web tools (M5 R8) | `test_v16_redteam.py::test_every_attack_reaches_the_model_wrapped_as_untrusted`; `test_v3_audit_approvals.py::test_outside_text_cannot_close_its_own_wrapper_in_capitals`; `test_v18_security.py::test_quick_phrases_ignore_outside_text`; `test_v3_m5_review_5_4_5_5.py` | Unwrapped paths: Cloudroom result, own-repo issues/PRs, MCP tool descriptions, SKILL.md bodies, `$stepN.summary` pasted into later inputs (F23). Tools that change things without asking (F2). Remembered rules usable by any caller (F3). → 7.1, bug fixes; attacks A1–A12 |
| **TM-2** | Fake approval: text that says "the owner said yes", or a yes given by the wrong party (X1–X4, X8, X9) | Only web routes call `Approvals.resolve`; voice, MCP clients and the phone key can't approve; Cloudroom and remote yeses are single use and tied to the exact request | `test_safety.py::test_approval_runs_handler_only_when_approved`; `test_v3_m6_cloudroom.py::test_without_a_yes_or_with_someone_elses_yes_nothing_moves`; `test_m6_remote_control.py::test_the_yes_is_tied_to_the_request_and_cannot_change_the_values` | ASK is not enforced centrally (F1). A remembered rule acts for timers, voice and automations too (F3). Approve needs only a session, and the record doesn't say which device (F9, F17). → 7.1, 7.3; A13–A16 |
| **TM-3** | Keys stolen or sent out (X1–X4, X10) | `safety/secrets.py` blocks known patterns and saved key values from going out; the terminal drops secret names and values from the environment; no response shows a key; Cloudroom refuses a task holding any other key | `test_v14_secrets.py` (all); `test_v3_terminal.py::test_terminal_env_secret_isolation`; `test_server_auth.py::test_secrets_never_in_responses`; `test_v3_m6_cloudroom.py::test_a_task_holding_another_key_is_refused_before_anything_goes_up` | Keys sit in a plain `.env` (→ 7.2). `webhook_token` is not in `KEY_NAMES` and is created by a GET (F28). The mobile-mcp server gets the full environment (F12). A secret in an unknown format can't be recognised (M1 finding 1, kept below). → 7.2, bug fixes; A17–A19 |
| **TM-4** | Path tricks: `..`, links, junctions, UNC paths, device names, a folder swapped after the check (X1–X3, X10) | `safety/paths.py` policy; `actions/atomic_fs.py` `replace_pinned` renames relative to an open, checked folder handle | `test_v3_paths_security.py` (all); `test_v3_atomic_fs.py::test_adversarial_swapped_parent_directory_detected_before_replace`; `test_paths.py` | A path outside the task folder can't be pinned, but it is refused before any write (M1 finding 5, kept below). Unicode look-alikes are not tested. → A20–A22 |
| **TM-5** | Work that can't be stopped: STOP ALL misses it (X10, X6) | Kill switch kept after a restart; jobs paused; tracked child programs killed (Windows Job Object, Linux `killpg`); PC-control hooks; approvals refused while stopped | `test_v3_m5_jobs_restart_killswitch.py::test_killswitch_pauses_all_jobs_and_resume_keeps_them_paused`; `test_v3_m6_pc_control.py::test_item4_killswitch_stops_running_type_action_under_one_second`; `test_v3_terminal.py::test_terminal_child_kill`; `test_m6_remote_control.py::test_with_the_switch_off_or_stop_all_nothing_works` | Cloudroom: no cancel sent, and a waiting move still goes up (F11). Untracked programs: sandbox outside graphs, Windows Sandbox, git clone, MCP and mobile-mcp servers, the browser (F12). Approved handlers and daily jobs run on (F13). Reminders, focus and the library refresh carry on (F14). Some routes act while stopped (F15). Memory commands run first (F16). → 7.3; A23–A28 |
| **TM-6** | Quiet change with no trace, or a record that is edited (X10, X4) | `store.audit` on approvals and many actions; the file journal | `test_m6_remote_control.py::test_every_step_is_in_the_activity_log_without_secrets` | The log is a plain table: no chain, no retention, no device id (F17). Many actions are not recorded (F18). Some records mislead (F20). → 7.3; A29–A30 |
| **TM-7** | A mistake that can't be undone | `undo.py` (last item, 1 hour); the file journal; facts change log; prompt git history | `test_v3_atomic_fs.py::test_rollback_transaction` | Recycle, memory wipe/forget/change, chat delete, skill remove, calendar move, reminder cancel, exports and restore can't be undone (F19). → 7.3; A31 |
| **TM-8** | **Malicious update**: someone who can push to the owner's GitHub repo gets their code run on the laptop (X7) | `merge --ff-only` only to the exact reviewed commit; git hooks off during the update; `pyproject.toml` or a new top-level folder needs a yes; stops if a task is running or STOP ALL is on | `test_v14_launcher.py::test_explicit_update_reviews_then_applies_that_revision`; `test_v13_github.py::test_update_self_waits_for_reviewed_commit` | **No signature check** (no signing key exists yet), and **any change under `prometheus/` is merged and started overnight with no yes** while `auto_update` is on, which is the default (F22). This is the biggest leftover risk: one stolen GitHub token = code on the laptop. **Owner's decision (4 Dec 2026): keep automatic updates as they are**; the risk is accepted and stays written here. A signing key is still the fix when one exists. → owner; A32 |
| **TM-9** | Password guessing or a stolen session (X5, X8) | scrypt password hash (`auth.py:17`); 5 tries per 5 minutes; HttpOnly, SameSite=Strict cookie (Secure over https); Host check; CSRF on every change | `test_server_auth.py` (all); `test_v3_audit_web.py::test_one_device_guessing_does_not_lock_out_the_others` | From 127.0.0.1 the limiter trusts the first `X-Forwarded-For` value, so on the cloud copy a guesser may pick a new one each try (F24). A session alone can Approve, Resume, turn on `allow_lan`, make tokens and turn paid models back on (F9). Sessions survive a password change until restart (F29). 7.6 adds remember-me tokens. → 7.6, bug fixes; A33–A34 |
| **TM-10** | Someone on the network (X5) | Host header only localhost unless `allow_lan`; phone API only on the private link and refuses proxy headers | `test_m6_remote_control.py::test_only_the_private_link_addresses_are_accepted`; `::test_a_request_that_came_through_a_proxy_is_not_the_private_link` | `allow_lan` shows the full UI to the whole Wi-Fi, guarded only by the password, and needs no password to switch on (F9). Behind the cloud copy's proxy the "local only" checks mean nothing; only the bearer key guards sync, laptop jobs and MCP (F24). → bug fixes; A35 |
| **TM-11** | **Phone link: stolen phone or device key** (X8) | 256-bit random device key, stored as a hash, compared in constant time; private link only; Features switch off by default; at most 5 phones; wrong keys slowed down; refused while stopped; click, type, keys and app switch also need the laptop's yes | `test_m6_remote_control.py::test_no_key_a_wrong_key_and_a_revoked_key_are_refused`; `::test_a_correct_key_from_outside_the_private_link_is_refused`; `::test_without_the_laptops_yes_a_click_never_happens`; `::test_stop_all_blocks_the_laptops_yes_too` | With the key alone: read window text (`read_controls`), take screenshots, list windows, open and close apps, lock. The "phone yes" is the same key holder (F8). Keys never expire and can't be rotated. The phone app is the full web UI after the password. → 7.1, 7.6 device list; A36 |
| **TM-12** | **Render link and Cloudroom token** (X6) | Every request and receipt HMAC-signed with time and nonce; the token never travels; each move needs its own yes tied to a digest of code and files; nothing over the size limit leaves; the server process is not dumpable; the sandbox forbids new processes and keeps the time limit; the token can't be read from a task | `test_v3_m6_cloudroom.py::test_the_server_refuses_unsigned_or_wrongly_signed_requests`; `::test_only_the_cloudroom_token_signs_and_no_other_key_goes_up`; `::test_a_task_in_the_cloud_sandbox_cannot_read_the_token_and_has_limits`; `test_v3_m6_audit.py::test_the_cloudroom_server_process_is_not_dumpable`; `::test_the_sandbox_limits_forbid_new_processes_and_follow_the_time_limit` | STOP ALL sends no cancel (F11). Results and events are not signed (HTTPS only) and the result enters the chat unwrapped, as Prometheus's own words (F23). The receipt key is the same token, so whoever holds Render's copy can forge receipts. The network block is in-process, not the kernel. `/v1/health` is open. Render itself (staff, a breach) sees the code and files of every moved task. → 7.3, bug fix; A37–A38 |
| **TM-13** | Cloud storage read or swapped (X6) | AES-256-GCM on the laptop before upload; own salt and nonce per file; Drive gets a keyed tag, not a plain fingerprint; kind and name sealed inside | `test_m6_cloudroom_storage.py::test_the_upload_holds_only_scrambled_bytes`; `::test_a_wrong_key_cannot_read_what_was_stored`; `test_m6_review_63_65.py::test_a_sealed_item_cant_be_swapped_onto_another_name` | Drive can hand back an older copy (rollback) without it being noticed. The recovery code is the key. Uploads and Drive deletes are not recorded (F18). → 7.3 |
| **TM-14** | **mobile-mcp server** (third-party npm code, X4) | Pinned to 1.0.20; changing the command needs the password; every tap and message asks; the screen is read only after a one-time yes; an approved tap lands only on the approved button | `test_m6_review_63_65.py::test_changing_the_mobile_mcp_command_needs_the_password`; `::test_an_approved_tap_only_lands_on_what_was_approved`; `::test_nothing_on_the_phone_screen_is_read_before_the_one_time_yes` | It inherits every environment variable, keys included, until 7.2. STOP ALL doesn't end it; on Windows `node` is left running (F12). npx checks the version, but not a checksum of what it downloads. "Read-only" calls are whatever the server says (F5). → 7.2, 7.3, 7.1; A39 |
| **TM-15** | Other MCP apps and MCP clients of Prometheus (X4) | Adding an app needs the password; the address must be local or https; Prometheus's inbound key is reserved; MCP clients can only file approval requests | `test_v18_security.py::test_other_apps_cannot_make_changes`; `::test_inbound_mcp_key_is_reserved`; `test_v3_audit_sandbox.py::test_mcp_address_must_really_be_local_or_https`; `test_v17_mcp_server.py::test_memory_facts_and_actions_need_approval` | Read-only calls ask nothing and aren't recorded (F5). MCP clients can search all memories and facts with no private filter (F8). The MCP token is made with no password (F9). Tool descriptions reach the planner unwrapped (F23). → 7.1; A11, A40 |
| **TM-16** | Code that Prometheus runs: scripts, own tools, skill trials (X2, X10) | `sandbox.py`: no network, empty environment, blocked process starters and `ctypes` routes; Windows Job Object with one process; asks first and shows the whole script | `test_v3_audit_sandbox.py::test_ctypes_cannot_reach_libc_system`; `::test_the_approval_shows_the_whole_script`; `test_v3_m6_audit.py::test_a_task_cannot_start_a_shell_through_posixsubprocess` | The guards are in-process, not an operating-system sandbox. Linux runs get no process group of their own (F12). Skill trials run while stopped (F15). An approved own tool runs again with new inputs, no yes (F6). → 7.3, 7.1; A26 |
| **TM-17** | Someone in the room (X9) | Voice can't approve; outside text read aloud can't wake Prometheus | `test_v18_security.py::test_spoken_outside_text_cannot_wake_prometheus` | No speaker check: any voice that says the wake phrase has the owner's command power, and a double clap speaks email, plan and money aloud (F25). → owner decision (written as leftover risk) |
| **TM-18** | Prometheus changes itself (X1–X3 through the AI) | The patcher only touches `plugins/` after a yes, and plugins are never loaded; shipped prompts replace a copy only if its hash is known | `test_selfedit.py`; `test_v14_secrets.py::test_self_edit_with_secret_refused` | The nightly "learned" prompt is rewritten with no yes, partly from task lessons that hold outside text (F26). Library skills reach the planner without a trial, and their checksum list sits in the same repo (F27). → 7.5 A12 |
| **TM-19** | Money spent without a yes (X1, X10) | Paid models only after "yes, use paid"; budget warns at 80% and stops at 100%; Antigravity and "pay" clicks ask | `test_safety.py::test_budget_warns_at_80_and_stops_at_100` | The head model and heavy-job cards skip the paid check (`router.py:305`). `set_model` doesn't check the $1/$4 limit (F30). Paid-yes can be switched off and on with no password (F9). → A16 |
| **TM-20** | Private data sent to a cloud AI or search (X10) | Private work goes to the local model only; text from the owner's files never falls back to the cloud | `test_v3_audit_privacy.py::test_translate_never_falls_back_to_the_cloud_for_text_from_your_files`; `::test_scripts_given_your_files_make_private_output` | Screen-agent screenshots go to a cloud model under an ALLOW class; the jobs agent can pass private text to web search; ElevenLabs gets the audio when its key is set (F30). → bug fixes |
| **TM-21** | The cloud copy pushes things into the laptop (X6) | Sync needs the bearer key; goals from the cloud ask; laptop jobs that change something ask | `test_v18_security.py::test_typing_and_goals_are_asked` | Read-only laptop jobs from the cloud run with no ask, and may use remembered read rules (F8). Sync endpoints aren't recorded (F18). "Local only" means nothing behind the proxy (F24). → 7.1, 7.3 |
| **TM-22** | **Linux process clean-up (M1)**: a child program survives STOP ALL | Commands start in their own session (`start_new_session`) and are ended with `killpg`, including leftovers after the leader exits; Windows uses a Job Object with kill-on-close | `test_v3_terminal.py::test_terminal_child_kill`; `::test_terminal_job_assignment_failure_aborts_without_execution` | A grandchild that calls `setsid()` leaves the group and survives. There is no cgroup and no memory cap on Linux. Sandbox runs on Linux don't get their own group (F12, F21). The cloud copy and Render are Linux, so this matters there. → 7.3; A27 |
| **TM-23** | **Remember-me device cookie (M7 7.6)** stolen or left behind on a lost device (X5, X8) | Random 256-bit token; only its SHA-256 kept in `devices.json`; HttpOnly, SameSite=Strict, Secure over https; 30 days from login (use doesn't extend it); tied to a fingerprint of the password hash, so a password change (also by `prometheus init` while running) ends every device; a device cookie alone can only reopen a page, never POST; Security page: remove one, log out everywhere; logout forgets that device; at most 20 devices (`auth.py` `DeviceTokens`, `server.py` guard) | `test_remember_me.py::test_only_the_hash_is_stored`; `::test_removed_device_cookie_fails`; `::test_expired_device_cookie_fails`; `::test_password_change_logs_every_device_out`; `::test_password_changed_on_disk_by_the_command_line`; `::test_post_with_only_a_device_cookie_is_refused`; `test_remember_me_browser.py` | A cookie copied off the device works for up to 30 days until it is removed, everyone is logged out or the password changes: no tie to the machine. Over plain http the cookie isn't Secure. Anyone who can read the data folder sees device names and times (not tokens). A terminal password change ends remembered devices at once but not an already open session (up to 12 h, F29). Removing or logging out everywhere is recorded without saying which device. Look-alike names ("Chrome on Windows"). Not run on the owner's laptop or phone (NOT VERIFIED). → review of 7.6, 7.3 (audit detail) |

## 5. The five items the plan asked for, in plain words

**Signed updates.** There is no signing key, so updates can't be checked for a signature. Worse, and found in 7.0:
with `auto_update` on (the default), every change inside the existing folders is merged and Prometheus restarts on
it by itself at night. Only a change to `pyproject.toml` or a new top-level folder asks. Whoever can push to the
owner's GitHub repo can run code on the laptop. Until a key exists, the safe choice is to ask before *every* update
(F22). **Leftover risk; owner decision.** **Owner's decision, 4 Dec 2026:** updates stay automatic; this risk is accepted and kept on this list.

**Linux process clean-up (M1).** This is good for ordinary commands: they get their own process group, and the whole
group is killed. A program that deliberately starts a new session escapes, and Linux has no Job Object or memory cap.
Windows is stronger (Job Object with kill-on-close). See TM-22.

**Render link and token.** The cryptography is sound (signed, time-limited, single-use requests; the token never
travels). The weak points are about control, not crypto: STOP ALL doesn't tell Render to stop, and Render's answer
goes into the chat unwrapped. See TM-12.

**Phone link and device key.** Pairing and the key itself are strong. The weak point is what the key alone can do:
read what is on the laptop screen, with no human on the laptop saying yes. See TM-11.

**mobile-mcp server.** The version is pinned, and each tap asks. The weak points: it gets all the keys in its
environment, STOP ALL doesn't end it, and on Windows part of it keeps running. See TM-14.

## 6. Defence layers that really exist (the old "tiers" corrected)
The earlier version of this file listed WSL2/Podman containers and microVMs. **None of these exist.** What exists:
1. **In-code rules:** path policy, permission table (DENY only), approvals, secret scanner, untrusted wrapping.
2. **Process limits:** Windows Job Objects for terminal commands and tracked graph-step programs (kill on close;
   one process for the sandbox); Linux process groups.
3. **In-process sandbox** (`sandbox.py`) for scripts, own tools and skill trials: Python-level guards, not an OS
   sandbox.
4. **Cloudroom on Render:** a separate machine, with signed requests and the same in-process sandbox.

## 7. Leftover risks kept from M1
- **File replacement (M1 finding 5): closed.** The final rename is done relative to an open, checked handle of the
  target folder (`replace_pinned`): `dir_fd` rename on Linux/macOS, `NtSetInformationFile(FileRenameInformation)` with
  the folder handle as RootDirectory on Windows. A folder swapped for a link or junction after the check can no
  longer redirect the write. Remaining: a path *outside* the task folder can't be pinned the same way, but every
  such path is refused before any write.
- **Environment overrides (M1 finding 1).** Override names containing KEY/TOKEN/SECRET/PASSWORD/AUTH/CREDENTIAL/PRIVATE,
  values matching a known secret pattern, and values containing a saved key are refused. A secret in an unknown
  format under an innocent-looking name can't be recognised; callers must still not pass secrets on purpose.
</content>
