# M7 Laptop Check (`prometheus-v3`)

Run live on the owner's Windows laptop (`C:\Users\saive\prometheus-m5`, branch `prometheus-v3` at `59865c7`) with `PYTHONPATH=C:\Users\saive\prometheus-m5` against an isolated server started from this clone (`http://127.0.0.1:8067`). **Do not touch `main`.**

> **Note for the owner:** Your Windows Start Menu shortcut runs `C:\Users\saive\Prometheus-` on `main`, which does not have step 7.2's Windows Credential Manager reader yet, so keys appear missing there until M7 is merged into `main` and pulled into `C:\Users\saive\Prometheus-`.

## Checklist

- [x] **STOP ALL during a running script (`sandbox.run` locked Python mode):** stopped in **`0.429 s`** (`< 2 s`), `0` leftover `python` processes. *(Note: `use_windows_sandbox=False` tested `run_locked`; Windows Sandbox VM was **NOT VERIFIED** live.)*
- [x] **STOP ALL during a `git clone` (`git clone --depth 1`):** stopped in **`0.321 s`** (`< 2 s`), `0` leftover `git` processes.
- [x] **STOP ALL during an MCP app server (`StdioServer`):** stopped in **`0.312 s`** (`< 2 s`), `0` leftover child processes. *(Note: used a Python stdio test process; an `npx` Node MCP child was **NOT VERIFIED** in this run.)*
- [~] **STOP ALL during a Cloudroom task:** Real Render Cloudroom is not set up on this laptop (`cloudroom_url` empty — **NOT VERIFIED** on Render). Tested against a local `cloudroom_server` started from this clone (`127.0.0.1:8068`): cancelled in **`0.011 s`**, job final state `"cancelled"`.
- [x] **Task Manager / process table clean after STOP ALL:** `Get-Process python, node, git` returned zero leftover processes after the checks ended.
- [x] **Resume asks for password in a masked box; wrong one changes nothing:** After `POST /kill`, live HTML included `data-api="/kill/reset" data-password="..."` and `/static/v3/app.js` uses `<input type="password">` (`askPassword`). `POST /kill/reset` with a wrong password returned `403` and left `KillSwitch` active; the right password returned `200`.
- [x] **Approving a laptop action asks for password in a masked box; wrong one changes nothing:** Queued a `laptop_action` (`Press delete in Notepad`); `GET /v3/approvals` rendered `<input type="password" name="password">`; `POST /api/v3/approvals/{id}` with a wrong password returned `403` and kept the approval `pending`.
- [x] **Recycling one file asks first:** Calling `Files().run("recycle", {"action": "recycle", "path": ...})` returned `waiting_approval` (`Sending 1 items to the Recycle Bin is waiting for your approval on the Approvals page.`), `pending_approvals: 1`, and left the file untouched on disk.
- [x] **`System > Activity` shows `"Record check: all N entries are linked"`:** `GET /v3/system?tab=activity` displayed `"Record check: all 6 entries are linked and unchanged. Kept for 90 days."`, and after running live actions displayed `"Record check: all 7 entries are linked and unchanged. Kept for 90 days."`.
- [x] **Every Credential Manager key still works after a restart:** Stopped and started a fresh clone server process; verified all **11** moved keys in Windows Credential Manager (`ANTHROPIC_API_KEY`, `COARENA_API_KEY`, `ELEVENLABS_API_KEY`, `GEMINI_API_KEY`, `GITHUB_TOKEN`, `GROQ_API_KEY`, `MCP_SERVER_TOKEN`, `NVIDIA_NIM_API_KEY`, `OLLAMA_CLOUD_API_KEY`, `OPENROUTER_API_KEY`, `SKILLS_LIBRARY_TOKEN`) with `secrets_set()` returning `True` (no key values printed).
- [x] **One real AI answer (reading key from Credential Manager after restart):** `router.complete("plan", ...)` answered cleanly via `openrouter` (`"Hello there, friend!"`).
- [x] **One real GitHub read (reading `GITHUB_TOKEN` from Credential Manager after restart):** `GitHubAgent(repo="Reevias/Prometheus-").run("list issues", ...)` returned `status: "done"`.
- [x] **Live HIBP password leak check (bonus verification for 7.7):** `POST /security/pwned` on the live clone server for throwaway `"password123"` returned HTTP `200` (`"Found in 2266677 leaks: change it"`).
