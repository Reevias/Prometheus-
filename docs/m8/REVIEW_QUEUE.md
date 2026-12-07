# M8 review queue

Same rules as `docs/m7/REVIEW_QUEUE.md`: the reviewer fixes items marked "Reviewer" (a failing test first, the fix,
the full suite, push, then tick with the date and commit). Builders add new items at the bottom with the next number.
Builders never review their own work: every M8 step gets an independent review (items marked "Review needed").

| # | Found in | Bug (plain words) | Where | Fix | Who | Done |
|---|---|---|---|---|---|---|
| M1 | 8.1 | Other apps using Prometheus's tool server (MCP) get memory from **every** project: `recall` there has no project. | `mcp_server.py:79` | `store.recall(..., project_id=0)` (general only); a test that a project memory never reaches an MCP client | Reviewer | |
| M2 | 8.1 | Moving a chat to another project leaves its saved chat parts (the archive) in the old project until a new message comes. | `projects.set_chat_project`, `memory/archive.py` | When a chat moves, `UPDATE documents SET project_id = ? WHERE key LIKE 'chat:<id>:%'`; test | Reviewer | |
| M3 | 8.1 | The Memory page and its search show every project's memories with no project name, so the owner can't see where a memory lives or move it. | `web/pages_v3.py:752-808`, Memory template | Show the project name per memory; "Add" on a project's page saves into that project | Reviewer (Sonnet's Memory page in 8.2 may do it) | |
| M4 | 8.1 | **Independent review needed** of Opus's 8.0 test set and 8.1 layers (nobody reviews their own work). | `tests/memory_bench/`, `memory/layers.py`, `memory/store.py` (project_id, backup), `remember.py`, `planner.py` `_context`, `file_index.py` project folders | Review; add findings below and fix them | Reviewer | |
