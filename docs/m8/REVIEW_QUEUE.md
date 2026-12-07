# M8 review queue

Same rules as `docs/m7/REVIEW_QUEUE.md`: the reviewer fixes items marked "Reviewer" (a failing test first, the fix,
the full suite, push, then tick with the date and commit). Builders add new items at the bottom with the next number.
Builders never review their own work: every M8 step gets an independent review (items marked "Review needed").

| # | Found in | Bug (plain words) | Where | Fix | Who | Done |
|---|---|---|---|---|---|---|
| M1 | 8.1 | Other apps using Prometheus's tool server (MCP) get memory from **every** project: `recall` there has no project. | `mcp_server.py:79` | `store.recall(..., project_id=0)` (general only); a test that a project memory never reaches an MCP client | Reviewer | Done 7 Dec (Opus, M7 round 4 A40): `recall(..., project_id=0)`; tested in `tests/attacks/test_update_network_remote.py::test_a40…` |
| M2 | 8.1 | Moving a chat to another project leaves its saved chat parts (the archive) in the old project until a new message comes. | `projects.set_chat_project`, `memory/archive.py` | When a chat moves, `UPDATE documents SET project_id = ? WHERE key LIKE 'chat:<id>:%'`; test | Reviewer | |
| M3 | 8.1 | The Memory page and its search show every project's memories with no project name, so the owner can't see where a memory lives or move it. | `web/pages_v3.py:752-808`, Memory template | Show the project name per memory; "Add" on a project's page saves into that project | Reviewer (Sonnet's Memory page in 8.2 may do it) | |
| M4 | 8.1 | **Independent review needed** of Opus's 8.0 test set and 8.1 layers (nobody reviews their own work). | `tests/memory_bench/`, `memory/layers.py`, `memory/store.py` (project_id, backup), `remember.py`, `planner.py` `_context`, `file_index.py` project folders | Review; add findings below and fix them | Reviewer | |
| M5 | 8.4 | **Independent review needed** of Opus's 8.4 (`memory/search.py`, `layers.read` using it, `tests/memory_bench/bench.py` `m8_search`). Also check the meaning path costs: every search loads all vectors into Python (fine for thousands, slow for 100,000+ on the 8 GB laptop). | `memory/search.py` | Review; add findings below | Reviewer | |
| M6 | 8.6 | **Independent review needed** of Opus's automatic memory (`memory/auto.py`, the listener in `app.py`): privacy, memory poisoning, secrets. | `memory/auto.py` | Review; add findings below | Reviewer | |
| M7 | 8.6 | Guesses are kept but not shown anywhere yet: the Memory page needs a "Guesses" list with Yes (`auto.confirm`) / No (`auto.dismiss`) buttons, behind the CSRF check like every POST. | Memory page (Sonnet's, 8.2) | Sonnet adds it with 8.2's Memory page; a browser test | Sonnet | |
| M8 | 8.4 | **Independent review needed** of Opus's built-in embedder (`models/fastembed_embedder.py`, `pick()` in `app.py`) and the vector cache in `memory/search.py` (`_all_vectors`). | those files | Review; add findings below | Reviewer | |
| M9 | 8.5 | **Independent review needed** of Opus's 8.5: `memory/chunking.py` (`chunk_for`, code and note splitting), `store.add_document` (path/hash, vector reuse by hash), `memory/reindex.py`, `prometheus memory reindex` (`cli.py`). | those files | Review; add findings below | Reviewer | |
| M10 | 8.5 | Reindex runs only from the command line: not yet a Tasks-page job with the Stop button (plan item 5 says M5 job). While it runs, the app may also be saving chunks with the new model; that is fine (same model) but nothing locks them apart. | `memory/reindex.py` | Start it as an M5 job from the Memory page (Sonnet's page) with KillSwitch as `should_stop` | Sonnet | |
