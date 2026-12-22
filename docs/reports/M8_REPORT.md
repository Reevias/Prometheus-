# Prometheus 3.0 — M8 report (project memory, local meaning search, facts, lessons, import and sync)

11 December 2026, branch `prometheus-v3`; audited 16 December 2026 (8.8). **Done; merged into main 19 December 2026 on the owner's instruction.** Step 8.7 (`search_everywhere` and extended sync) was built by Antigravity and audited in 8.8 by a fresh session that built none of M8 (see "Audit (8.8)" at the end).

## What M8 builds, in plain words

- **Project-separated memory layers (8.1).** General memories and facts apply everywhere; each project's own memories, notes, decisions, files and archived chat parts stay isolated in that project so Project A never leaks into Project B. Switching a chat to another project moves its archived parts and pending guesses too (`M2`). External apps using MCP (`search_memory`, `find_files`) see General items only (`M1`).
- **Stated vs. guessed facts with history & Undo (8.2).** Facts you state directly (`"you said"`) are kept forever at full strength and never overwritten by a guess. Guessed facts show a percentage certainty, grow stronger when you click **That's right**, fade slowly over time (`180`-day half-life), and hide (without deleting) below `20%` under **Hidden guesses**. Editing, forgetting, confirming or promoting a fact is undoable via **System → Activity** (`undo_log`).
- **Lessons from corrections (8.3).** When you correct Prometheus (`"no, I meant..."`, `"actually..."`, `"don't do that again"`, `"I prefer..."`), a local regex parser extracts a fact, preference or task lesson with zero AI calls and lists it under **Memory → How it answers**. A safety boundary in code (`SAFETY` + NFKC/zero-width normalization, re-checked on read) refuses anything touching approvals, asking before acting, project rules or `STOP ALL`, as well as secrets (`SECRETISH` / `find_secrets`).
- **Local meaning search without Ollama (8.0 & 8.4).** `fastembed` runs embeddings inside Prometheus on the laptop CPU with idle unload (`FastEmbedder`), hybrid RRF keyword + vector ranking (`memory/search.py`), MMR diversity filtering, and budget-capped prompt building, falling back cleanly to words-only search when no meaning model is present.
- **Heading- and code-aware splitting & re-index job (8.5).** Code files split at functions/classes and Markdown notes split at headings, carrying hierarchy headers (`Operating systems › Paging › TLB`). Saving an edited file only re-embeds changed chunk hashes (`sha256`). Switching meaning models triggers **Re-index for meaning search** (`prometheus memory reindex` or the Memory UI button), running incrementally in `32`-chunk batches and preserving completed work if paused, cancelled, or stopped with `STOP ALL`.
- **Automatic guesses & Memory import (8.6).** After chat replies, local rules spot candidate personal facts (`auto.py`) and stage them per project under **Memory → Is this right?** (`Yes, remember` / `No`). **Memory → Import from a file** parses `.txt`, `.md` and `.json` exports (`<= 2 MB`), strips secret-looking values and steering lines, shows checkboxes first, saves only ticked items with their file source, and wraps imported memories as data-only (`<untrusted>`).
- **Search everywhere & Sync (8.7).** `search_everywhere()` searches personal memory, M4 repo knowledge and laptop-only Cloudroom storage (`repo-knowledge.pcr`, never opened when `role == "cloud"`) from the Memory search bar with clear source labels. `sync.py` now syncs projects (without laptop folder paths), chat project links, memory items, fact `kind`/`confidence`, safe correction lessons and delete tombstones (`deleted_items`), with the laptop winning clashes while preserving the losing value in fact history and recovering cleanly after offline periods.

## Model chosen and why (8.0)

Each candidate was measured twice in isolated fresh subprocesses on the owner's 8 GB Windows 11 laptop (`12th Gen i3-1215U`, 1,000 chunks at `batch_size=16`) and scored with `python -m tests.memory_bench.bench`:

| Model | Licence (`AGENTS.md` OK) | Load time (run 1 / 2) | Total RSS | Embed 1,000 chunks | Bench score |
|---|---|---|---|---|---|
| `fastembed:BAAI/bge-small-en-v1.5` *(chosen default)* | **MIT** | **`0.441 s / 0.327 s`** | **`247.0 / 247.2 MB`** (`+162 MB`) | **`29.93 s / 27.58 s`** | **96%** (`100%` words, `92%` meaning) |
| `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` | Apache-2.0 | `1.850 s / 1.361 s` | `652.1 / 652.6 MB` (`+567 MB`) | `30.52 s / 30.70 s` | **94%** (`100%` words, `88%` meaning) |
| `intfloat/multilingual-e5-small` *(custom ONNX; not built-in to `fastembed 0.9.1`)* | MIT | `2.501 s / 2.061 s` | `826.5 / 826.8 MB` (`+742 MB`) | `29.23 s / 35.92 s` | **94%** (`100%` words, `88%` meaning) |

**Decision:** Chose **`fastembed:BAAI/bge-small-en-v1.5`** as the default (`embed_model` in `prometheus/config.py`) because it met `AGENTS.md` licensing (MIT, via Apache-2.0 `fastembed 0.9.1` runtime), used **`405–580 MB` less RAM** than the multilingual models on an 8 GB laptop already running ~95–97% committed memory, loaded in `< 0.5 s`, embedded slightly faster, and achieved the highest accuracy (**96%**). Trade-off: `bge-small-en-v1.5` is English-oriented, so Ollama (`nomic-embed-text` or local alternatives) remains selectable under **Settings → Advanced (`embed_model`)**.

## Search score before and after

- **Before (words-only baseline, `74%`):** `74%` top-5 accuracy on `tests.memory_bench.bench` (`words 100%, meaning 48%`).
- **After (`fastembed:BAAI/bge-small-en-v1.5`, `96%`):** **`96%`** top-5 accuracy (`words 100%, meaning 92%`, 4 misses out of 50 meaning queries).

## Tests and Windows CI

| Where | Commit / Run | Scope | Result |
|---|---|---|---|
| **Owner's Windows 11 laptop** | `1296c2c` + M8 docs | Full `python -m pytest -q` | **`2504 passed, 59 skipped, 1 xfailed, 4 warnings`** (`1:01:42` final docs check; `0:49:33` on `1296c2c`) |
| **GitHub CI (`1296c2c`, run `48800479700`)** | Latest completed green run on `prometheus-v3` | `windows-latest` Python 3.14 / 3.15 | **Green** (`25m43s` / `15m17s`) |
| **GitHub CI (`48800479700`)** | Latest completed green run on `prometheus-v3` | Click through UI (Windows) / Win add-ons 3.14 | **Green** (`10m25s` / `1m37s`) |
| **GitHub CI (`48800479700`)** | Latest completed green run on `prometheus-v3` | `ubuntu-latest` Python 3.14 / 3.15 | **Green** (`7m32s` / `6m17s`) |
| **GitHub CI (`5842e8e`, run `48788582011`)** | Phase 6 push | All 6 jobs | **Green** (`windows-latest` `17m1s`/`16m15s`, Click through `11m12s`) |

*(Note: GitHub CI runners are GitHub-hosted VMs, separate from the owner's 8 GB laptop; earlier Phases 1–3 saw three isolated full-suite flakes under heavy concurrent laptop load—a `tracemalloc` ceiling flake during concurrent Hugging Face model download, a `test_m5_own_agents` timeout, and a 30 s Playwright navigation timeout—each of which passed immediately when re-run standalone and passed in the final `2504`-test full suite.)*

## Laptop check & Re-index timing (`docs/m8/M8_LAPTOP_CHECK.md` & `docs/m8/M8_PLAN.md`)

- **Live clone server (`python -m prometheus.cli serve` + Playwright Chromium, Ollama closed):** All **8** Phase 7 checks **`passed`** (after fixing bug #308 on Stop button visibility):
  1. Project isolation (`FalconNine` shown in `AlphaProject`, blocked in `BetaProject`; general `IST` shown in both).
  2. Moving a chat between projects updated its pending guesses (`project_id: 1 -> 2`).
  3. `"actually, I prefer short bullet answers"` recorded a correction lesson visible on **How it answers**; chat guesses showed in **Is this right?** and **Yes, remember** / **No** updated guesses (`4 -> 3 -> 2`).
  4. Edited structured fact (`"Walnut"` → `"UpdatedValue999"`) and undid it via **System → Activity** back to `"Walnut"`.
  5. Paraphrase search (`"relative pastry shop train tracks"` found `"bakery near the railway station"`) with Ollama shut down (`port 11434` closed, `0` `/api/embed*` calls).
  6. Started 450-chunk re-index from **Memory → Files and pages**, clicked **Stop** halfway in `#jobs-panel` on `/v3/agents`, ended as `cancelled` (`"Stopped after 128 of 450"`), saving `128` new vectors and keeping `322` `old-v1` vectors.
  7. Uploaded 2-line Markdown notes file, kept only 1 checked item (`"cobalt blue"` saved; unchecked `"filter coffee"` omitted; `0` JS errors).
  8. Live process RSS (`psutil`): **`101.9 MB`** idle → **`243.6 MB`** during meaning search → **`252.1 MB`** peak during 450-chunk re-index → **`221.2 MB`** after stop.
- **8.5 Real-folder CLI re-index timing (`docs/`, `73` Markdown files, `1,442` chunks):**
  - Full completion: **`481.783 s`** (~8 min 2 s), **`531.6 MB`** peak RSS, `1,442 / 1,442` vectors saved.
  - Halfway interrupt (`CTRL_BREAK_EVENT`): stopped cleanly at **`736 of 1,442`** chunks in **`255.738 s`**, **`497.2 MB`** peak RSS, `0` leftover child processes, retaining `736` new vectors and `706` `old-v1` vectors.

## Bugs found and fixed in M8 (bugs `299`–`308`, `10` total; `docs/bugs.md` total now `308`)

Every fix was preceded by a failing test:

- **`299` (`M2`):** Moving a chat between projects now moves `documents` (`chat:<id>:%`) and `memory_guesses` (`projects.py`).
- **`300` (`M3`):** Added project badges per memory/search hit/doc, `/api/v3/memory/{id}/move`, project-aware `/api/v3/memory/add`, and **Remember in this project** on project Notes (`store.py`, `pages_v3.py`, `memory.html`, `project.html`).
- **`301` (`M1`):** MCP `find_files` filtered to `project_id=0`; broke circular `file_index`/`photos` import (`file_index.py`, `mcp_server.py`).
- **`302` (`M4`/`M6`/`M11`):** Blocked `<untrusted>` prompts from planner `_remember`/`_save_facts` and wired `find_secrets()` into `facts.py`/`remember.py` (`planner.py`, `facts.py`, `remember.py`).
- **`303` (`M6`):** Scoped auto-memory deduplication `_known()` to `project_id IN (0, ?)` (`memory/auto.py`).
- **`304` (`M8`):** Removed unsupported `intfloat/multilingual-e5-small` from built-in `FastEmbedder.KNOWN` (`fastembed_embedder.py`).
- **`305` (`M12`):** Normalized NFKC/zero-width text, expanded bypass/Hinglish phrases in `SAFETY`, and re-checked `safe()` when reading DB rows (`memory/corrections.py`).
- **`306` (`M13`):** Dropped steering/safety-override lines during import and wrapped `"imported from ..."` memories in `<untrusted source="... (data only)">` (`importer.py`, `layers.py`).
- **`307` (`M14`):** Added `_START_LOCK` to prevent duplicate `reindex.start` launches and kept `stop()` waiting cleanly through `PAUSED` so Resume continues (`memory/reindex.py`).
- **`308` (Phase 7 live check):** Added `COOPERATIVE_STOP_KINDS = {"memory_reindex"}` to `controls_for` in `web/jobs_view.py` so running re-index jobs show the **Stop** button on `#jobs-panel`.

## Leftover risks & NOT VERIFIED

- **Final audit (`M15`, Step 8.8):** done 16 Dec; see "Audit (8.8)" below.
- **Live Cloudroom server & Google Drive sync NOT VERIFIED live:** Sync, clashes, tombstones, offline→online queueing and laptop-only Cloudroom decryption were verified in automated tests (`tests/test_m8_8_7.py`), not against live Render / Google Drive accounts.
- **Live LLM chat replies in laptop check:** Phase 7 live UI chat turns used a local stub Ollama HTTP server to return answers and structured facts (`"Walnut"`) before shutting down the stub to verify offline search/re-index.
- **Jobs UI vs copy wording:** Clicking **Re-index for meaning search** displays `"Its progress and a Stop button are on the Tasks page"` (`pages_v3.py`, `memory.html`), whereas `#jobs-panel` (with the Stop button) renders on `/v3/agents` (`Abilities → Agents`).
- **Memory vector scaling:** `_all_vectors` (`memory/search.py`) loads all vectors into Python memory; smooth up to a few thousand chunks (`~244–532 MB` RSS measured), but would grow slow/heavy at `100,000+` chunks on 8 GB RAM.
- **English-focused default & parser limits:** Default `BAAI/bge-small-en-v1.5` and regex parsers (`auto.py`, `corrections.py`) are English-only; multilingual translation/non-English corrections need `Settings → Advanced` for embeddings, and `SAFETY` rejects wishes that mention approval/safety settings even when intended to make Prometheus stricter (those stay Settings-only).
- **Two guess lists on `/v3/memory`:** Free-text chat guesses (**Is this right?**, 8.6) and structured fact guesses (8.2) remain displayed in two sections rather than merged.

## Audit (8.8), 16 December 2026

Independent audit by a fresh session that built none of M8. Every finding was fixed with a failing test first
(`tests/test_m8_audit.py`, 10 tests), then the full suite.

### Exit gate

| Gate item | Result | Evidence |
|---|---|---|
| New search beats 74% on the unchanged test set | **Pass** | Re-run here on the code before the audit fixes (`386ab75`), test set unchanged since `b8fb510`: today's search **74%** (words 100%, meaning 48%), new search with `fastembed:BAAI/bge-small-en-v1.5` **96%** (words 100%, meaning 92%), 100 questions. Linux. |
| Stated facts never lost | **Pass after fixes** | Three sync paths could lose or bury a stated fact: a laptop guess beat a stated fact from the phone (311), a delete from the other copy had no undo (314), and an undo was deleted again by the next sync (316). All fixed. Other paths checked: `change` and clashes keep the old value as past; `tidy` keeps the stated one; a guess never replaces a stated fact in `save`. |
| Memory within the 8 GB laptop | **Pass (laptop numbers from the 11 Dec check)** | Owner's laptop, live server: 101.9 MB idle, 243.6 MB during meaning search, 252.1 MB peak re-index; CLI re-index of 1,442 pieces 531.6 MB peak. Here (Linux) the benchmark peaked at 315 MB. |
| Windows CI green | **Pass** | All 6 GitHub checks green on `386ab75` (before the audit) and on the audit fixes (see the table below). GitHub's Windows machines are not the owner's laptop. |
| Laptop check done | **Pass, with a gap** | `docs/m8/M8_LAPTOP_CHECK.md`: 8 of 8 passed on the owner's laptop (11 Dec, run by Antigravity; not repeated by the auditor). Chat replies came from a stand-in model. The audit fixes below came after it. On 22 Dec the owner re-ran the laptop check after the fixes and reported that everything passed (no test counts given). |
| fastembed's and the model's licences allowed | **Pass** | `fastembed 0.9.1`: Apache-2.0 (package metadata). `BAAI/bge-small-en-v1.5`: MIT, and the file fastembed really downloads, `Qdrant/bge-small-en-v1.5-onnx-Q`, is MIT too (Hugging Face model cards, checked 16 Dec). fastembed's own needs are permissive (onnxruntime MIT, tokenizers and huggingface-hub Apache-2.0, py-rust-stemmers and mmh3 MIT, numpy BSD, loguru MIT); certifi and tqdm are MPL-2.0 (file-level, allowed for use as-is). No GPL. |
| Every REVIEW_QUEUE item closed or written down | **Pass** | M1–M14 were closed by the reviewers; M15 (8.7) closed by this audit. Leftovers are listed below. |

### Findings and fixes (bugs 309–318)

| # | What was wrong (plain words) | Fix |
|---|---|---|
| 309 | "Forget everything" on one copy came back at the next sync | Wiping and forgetting facts tell the other copy (`store.wipe_memories`, `Facts.forget`) |
| 310 | An edited memory came back from the other copy as a double | Editing tells the other copy the old words went (`store.update_memory`) |
| 311 | A guess on the laptop beat a fact the owner stated on the phone | Stated beats guessed on both copies (`sync.merge`) |
| 312 | A deleted project's memories and lessons synced as General, reaching every project | Rows of a project the copy doesn't have are never sent or taken as General |
| 313 | A project made on the cloud copy became trusted "instructions from the owner" on the laptop | It arrives as outside text (like an imported project file) until the owner edits it on the laptop |
| 314 | A fact deleted on the other copy was gone from the laptop with no way back | An undo entry is recorded |
| 315 | The deletes list was cut alphabetically past 5,000 | Kept in order, oldest dropped first |
| 316 | Undoing a delete was deleted again by the next sync | Each delete or undo carries its time; the newest wins on both copies (`sync.mark`, `sync._settle`) |
| 317 | On the cloud copy every synced message put its chat back in General; a moved chat's saved parts stayed in the old project there | A message no longer changes its chat's project; a moved chat moves its saved parts and guesses (`projects.set_chat_project`) |
| 318 | Re-index said its Stop button was on the Tasks page | Now says the Agents page, where it is |

Checked and found sound: `search_everywhere` never opens Cloudroom storage on the cloud copy; repo-knowledge and
Cloudroom text is only shown on the Memory page, never given to the planner; synced lessons still pass the safeguards;
synced goals still ask; private messages still sync only as a placeholder; folder paths never sync.

### Tests after the audit

| Where | Commit | Result |
|---|---|---|
| Linux here, full suite | audit fixes | **2498 passed, 74 skipped, 1 xfailed** (the xfail is the self-update attack left open by the owner's choice, R-1) |
| GitHub CI, all 6 checks | `9037a7a` | **All 6 green** (windows-latest 3.14 and 3.15, Click through the interface (Windows), Windows add-ons 3.14, ubuntu-latest 3.14 and 3.15) |

### Leftover risks after the audit

- **Audit fixes on the owner's laptop**: re-checked on 22 Dec; the owner reported that everything passed (their report only, no test counts given).
- **Real sync with the cloud copy and Cloudroom on Google Drive NOT VERIFIED live**: tests only.
- **What the cloud copy sends is trusted as the owner's**: synced memories and facts reach the laptop planner like the owner's own words (true before M8 too). A broken-into cloud copy could plant memories. Lessons are checked, goals ask, projects arrive as outside text.
- **Search everywhere downloads the Cloudroom knowledge file from Google Drive on each Memory search** once it has left the outbox (laptop only). It can be slow; not measured.
- **Deletes are remembered up to 5,000 per kind** (memories, facts, lessons). A project deleted for good is not remembered as deleted, so the other copy can send it back to the Trash; its rows stay out of General.
- **Older versions of a copy** send deletes without a time; the newer copy treats those as older than any undo. Both copies update together through `git pull`, so this only matters mid-update.
- The earlier leftovers above still stand (vector RAM at 100,000+ pieces, English-only default model and parsers, two guess lists). The Tasks-page wording leftover is fixed (318).

