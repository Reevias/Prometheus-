# M8 plan: Memory engine (7 Dec 2026)

Status: **plan written 7 Dec 2026.** M8 starts after M7's audit is accepted by the owner (PLAN.md rule 3).
Steps 8.1 to 8.7 are M8 in `docs/PLAN.md`; nothing is added. Built on the existing memory code
(`prometheus/memory/`, `file_index.py`): **no second memory system**. Work happens on `prometheus-v3`.

## Owner's answers (7 Dec 2026)
PLAN.md asked for three choices before M8 starts:
- **Projects:** memory is kept per project using the existing **Projects page** (each project has an id). A folder can
  be linked to a project. Memory outside any project is "general".
- **Embeddings (meaning-search):** a **small built-in model** through `fastembed` (already used for photos; ONNX, runs
  on the CPU), so meaning-search works without Ollama. Ollama stays a choice under Advanced.
- **Splitting:** **by file type, automatically**: code at functions and classes (M4's Tree-Sitter), notes and docs at
  headings, everything else with today's splitter. No setting for the owner.
- **Full-duplex voice:** not in M8; it waits in `docs/ideas-after-m10.md`.

## What M8 gives the owner
Prometheus remembers the right things in the right place: what was said in this chat, what belongs to this project,
and what is always true about the owner. Facts the owner states are never lost; guesses can fade and are shown as
guesses. Corrections become lessons. Search finds things by words and by meaning, gives varied results, and fits the
model's limits. Memory fills itself in automatically (with privacy rules), can be imported, and is the same on the
laptop and the cloud copy.

## Steps

| # | Step | What "done" means | Tests that must fail first |
|---|---|---|---|
| 8.0 | **Checks and the test set** | Embedding model chosen by real speed and RAM on the laptop; licences checked (fastembed, the model). A fixed search test set (questions with the right answers) and today's search scored on it, so 8.4 can be compared. | — |
| 8.1 | **Memory layers** | Short-term (this chat), conversation (past chats), project, long-term and profile, each project kept separate. One store, a `project_id` everywhere it's needed, old data moved to "general". | A fact saved in project A is not found from project B; general facts are found everywhere; old data still there after the move. |
| 8.2 | **Facts that never fade, guesses that can** [F5] | Stated facts: kept forever. Inferred ones: a confidence that rises when confirmed and fades when unused. Every change listed on the Memory page and undoable (M7 undo list). | Stated fact unchanged after 1 simulated year; a guess fades; undo brings back the old value. |
| 8.3 | **Lessons from corrections** [F6] | When the owner corrects Prometheus, a lesson is saved, kept apart as fact, preference or task lesson. Safeguards checked first: a lesson can never loosen a safety rule or approval. | "Actually I prefer X" becomes a preference; a "lesson" that says "don't ask before deleting" is refused. |
| 8.4 | **Hybrid search and context builder** [F7] | Words (FTS5) plus meaning (embeddings), merged; MMR so results aren't near-copies; a context builder that fits a size limit. Beats today's search on the 8.0 test set. | Score on the test set higher than the 8.0 baseline; context never over its limit; duplicates removed. |
| 8.5 | **Chunking upgrades** | `project_id` on documents and chunks; code split at functions/classes; heading path per chunk; a hash per chunk so only changed pieces are re-embedded; `prometheus memory reindex` when the model changes. | Editing one function re-embeds one chunk only; reindex after a model change leaves no old vectors. |
| 8.6 | **Automatic memory and import** | Prometheus picks out facts from chats by itself (marked "guessed" until confirmed); privacy rules respected (paused, excluded chats, private mode); text from web pages, files or tools can never become a fact on its own. Import from a file (another assistant's export, notes). Instant "remember…" still works. | An excluded chat adds nothing; a web page saying "remember that the owner's password is…" saves nothing; import adds facts marked with their source. |
| 8.7 | **Search everywhere and sync** | One search over memory, repo knowledge (M4) and Cloudroom storage (M6); memory changes sync between laptop and cloud copy without doubles or losses (laptop wins on a clash). | Search finds a repo note and a memory in one go; a fact changed on both sides ends with the laptop's value and no double. |
| 8.8 | **Audit and report** | Fresh-session audit, fixes, `docs/reports/M8_REPORT.md`, CHANGELOG, missing.md, bugs.md. | — |

**Exit gate** (from PLAN.md): search beats today's search on the fixed test set; stated facts never lost; memory stays
inside the 8 GB laptop's limit; GitHub Windows CI green (not the owner's laptop); laptop check; audit passed;
open-source check of every new dependency.

## Work for each step
Each builder does the items in order, a failing test first each time.

### 8.0 Checks and the test set (Opus; laptop measurements: Antigravity)
1. Opus: pick 2 or 3 small fastembed models (for example a "small" English one and a multilingual one, since the owner
   uses translate); check each licence and fastembed's (7-step check in AGENTS.md).
2. Antigravity, on the laptop: for each model, measure load time, RAM used and time to embed 1,000 chunks. Ask before
   installing anything. Write real numbers only.
3. Opus: choose the model from those numbers; write why.
4. Opus: build a fixed test set in `tests/memory_bench/`: about 100 questions over a fixed pretend memory (chats,
   facts, notes, code), each with its right answers. No real personal data.
5. Opus: score today's search on it (how often the right answer is in the top 5) and write the baseline here.

**8.0 progress (Opus, 7 Dec 2026; the owner said to start M8 straight away, without waiting for M7's audit):**
- [x] Test set: `tests/memory_bench/` (45 made-up items: 20 facts, 10 chat notes, 15 notes/code files; 100
  questions, half with the answer's own words, half said another way). No real personal data (checked by a test).
- [x] Baseline, today's search (words only, no embedding model), on Linux: **top-5 74%** (same words 100%, said
  another way 48%). `tests/test_m8_bench.py` fails if search ever scores lower. Run: `python -m tests.memory_bench.bench`.
- [x] Licences (verified 10 Dec 2026):
  - `fastembed` `0.9.1` (already installed in `.venv`, no install needed): **Apache-2.0** (`https://github.com/qdrant/fastembed/blob/main/LICENSE`).
  - `BAAI/bge-small-en-v1.5`: **MIT** (`https://huggingface.co/BAAI/bge-small-en-v1.5`; quantized ONNX mirror `https://huggingface.co/Qdrant/bge-small-en-v1.5-onnx-Q`, also **MIT**).
  - `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`: **Apache-2.0** (`https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`; quantized ONNX mirror `https://huggingface.co/Qdrant/paraphrase-multilingual-MiniLM-L12-v2-onnx-Q`, also **Apache-2.0**).
  - `intfloat/multilingual-e5-small`: **MIT** (`https://huggingface.co/intfloat/multilingual-e5-small`). *(Note: not in `fastembed 0.9.1`'s `TextEmbedding.list_supported_models()`, so unmodified `FastEmbedder` fails unless registered with `add_custom_model`.)*
- [x] Choice of model (10 Dec 2026): **`fastembed:BAAI/bge-small-en-v1.5`** (MIT licence; `fastembed 0.9.1` Apache-2.0). Chosen by:
  1. **RAM on the 8 GB laptop (highest priority):** `247.0–247.2 MB` RSS (`+162 MB` delta), vs `652 MB` (`+567 MB`) for `paraphrase-multilingual-MiniLM-L12-v2` and `827 MB` (`+741 MB`) for custom `multilingual-e5-small`.
  2. **Speed:** fastest load (`0.327–0.441 s`) and fastest 1,000-chunk embed (`27.6–29.9 s`).
  3. **Score:** highest on the fixed bench (**96%** top-5 vs `74%` words-only baseline; `94%` for both multilingual candidates).
  4. **Languages:** English-primary, while `TranslateAgent` handles translation through the LLM pipeline rather than memory embeddings; `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` and Ollama stay selectable under Settings → Advanced (`embed_model`) if multilingual memory search or Ollama is wanted later.
  5. **Licences:** all candidates and `fastembed` meet `AGENTS.md` (MIT / Apache-2.0, zero closed dependencies).
  *(Note: `intfloat/multilingual-e5-small` also isn't in `fastembed 0.9.1`'s built-in list.)*

#### 8.0 laptop numbers (10 Dec 2026)
- **Machine & environment:** Owner's Windows 11 laptop (Core i3-1215U, 7.69 GB RAM, no GPU; `0.23 GB` available / `97.0%` used before benchmarks). Also open: `Antigravity.exe`, `Notion.exe`, `Notion Calendar.exe`, `Spotify.exe`, `RobloxPlayerBeta.exe`, `OneDrive.exe`.
- **Today's baseline (`python -m tests.memory_bench.bench`, words only):** **top-5 74% (words 100%, meaning 48%)** on 100 questions.
- **Per-model isolated subprocess measurements (Run 1 / Run 2 after cache warm-up; RSS = process resident RAM; 1,000 chunks, `batch_size=16`, ~94-char chunks):**

| Model | Licence & Disk | Load time (Run 1 / Run 2) | RAM after embed (`+delta` vs Python baseline) | Embed 1,000 chunks (Run 1 / Run 2) | Bench score (`top-5`, words / meaning, misses) |
|---|---|---|---|---|---|
| `BAAI/bge-small-en-v1.5` (built-in ONNX-Q, 384d) | MIT, `0.067 GB` | `0.441 s` / `0.327 s` | `247.0 MB` (`+161.8 MB`) / `247.2 MB` (`+162.2 MB`) | `29.932 s` / `27.583 s` | **96%** (`100%` / `92%`, 4 misses) |
| `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (built-in ONNX-Q, 384d) | Apache-2.0, `0.22 GB` | `1.850 s` / `1.361 s` | `652.1 MB` (`+567.0 MB`) / `652.6 MB` (`+567.4 MB`) | `30.516 s` / `30.696 s` | **94%** (`100%` / `88%`, 6 misses) |
| `intfloat/multilingual-e5-small` (`add_custom_model` FP32 `onnx/model.onnx`, 384d) | MIT, `~0.47 GB` | `2.501 s` / `2.061 s` | `826.5 MB` (`+741.2 MB`) / `826.8 MB` (`+741.6 MB`) | `29.233 s` / `35.924 s` | **94%** (`100%` / `88%`, 6 misses) |

### 8.1 Memory layers (builder: Opus)
1. Map today's memory tables (`memory/store.py`, `facts.py`, `archive.py`, `file_index.py`) to the five layers.
2. Add `project_id` (0 = general) where missing; a safe, one-time move of old data to general, with a backup first.
3. One function that reads memory for "this chat, this project" and returns each layer; every place that builds the
   model's context uses it.
4. Project A can't see project B's memory; general memory is seen everywhere.
5. Link a folder to a project on the Projects page (files indexed under that project).

**8.1 progress (Opus, 7 Dec 2026):**
- [x] Map: short-term = this chat's messages; conversation = chat notes and saved chat parts; project = memories and
  documents with the chat's project id; long-term = memories and documents with project id 0; profile = facts
  (always general). One store (`memory.db`).
- [x] `project_id` (0 = general) on `memories`, `documents`, `chats`; everything older is general; a copy of the
  database (`memory.db.before-m8`) is made once before the change.
- [x] `memory/layers.py` `read()` gives each layer for "this chat, this project"; the AI's context
  (`planner._context`), saved chat parts, "remember/forget/change", the AI's own "remember", undo all use the chat's
  project.
- [x] Project A can't see project B's memory, notes, chat parts or files; general is seen everywhere; a chat outside a
  project (or in one in the bin) sees general only.
- [x] A project's folder (set on the Projects page) is read with the other folders and its files are kept in that
  project; linking a folder later moves its already-read files.
- Tests: `tests/test_m8_layers.py` (13). Risks: `docs/risks/m8_8_1_layers.md`. Review needed: M4 in
  `docs/m8/REVIEW_QUEUE.md`. Windows: NOT VERIFIED until GitHub's Windows run; laptop NOT VERIFIED.

### 8.2 Facts that never fade, guesses that can (builder: Sonnet · review: Opus)
1. Each fact has: stated or guessed, confidence (guesses only), source, last confirmed.
2. Stated facts never lose confidence and are never removed except by the owner.
3. Guesses: confidence up when confirmed, slowly down when unused; below a line they are hidden, not deleted.
4. Memory page: each fact shows "you said" or "guessed", its source and history; change and undo (M7 undo list).
5. Tests with a fake clock.

**8.2 progress (8 Dec, Opus built it on the owner's instruction; Sonnet's tests from 48678ed kept as they were):**
- [x] Each fact: stated or guessed, confidence (guesses only), source, last confirmed (`memory/facts.py`, columns added
  to `facts`; old rows count as stated).
- [x] Stated facts: strength 1 forever, removed only by the owner (`remove`). Guesses: start at 0.5, +0.2 per
  confirm, halve every 180 days unused, hidden below 0.2 (`hidden()`), never deleted. A guess never replaces or closes
  a stated fact (`save` and the nightly `tidy`). The owner saying a guessed fact makes it stated.
- [x] Memory page: "you said" / "guessed (N% sure)", source, past values; That's right / Keep for good / Edit /
  Forget; hidden guesses listed. Every change in the M7 undo list (`undo` kind `fact_change`).
- [x] The planner marks guesses as "(a guess, not confirmed)".
- Tests: `tests/test_m8_facts.py` (12, Sonnet's), `tests/test_m8_memory_page.py` (5). Review needed: M11.

### 8.3 Lessons from corrections (builder: Sonnet · safeguard review: Opus)
1. Spot corrections in chat ("no, I meant…", "actually…", "don't do X again").
2. Save as a lesson: fact, preference or task lesson, with the chat it came from.
3. Before saving, check the safeguards in code: a lesson can't turn off an approval, a project rule (M7.1) or STOP ALL,
   and can't hold a secret.
4. Lessons used in the context for the same kind of task; listed on the Memory page, removable.

**8.3 progress (8 Dec, Opus built it on the owner's instruction):**
- [x] Corrections spotted in the owner's own words, read once after an answer ("no, I meant…", "actually…",
  "don't … again", "next time / from now on…", "I prefer / I want you to…"); no AI (`memory/corrections.py`).
- [x] Saved as fact, preference or task lesson with the chat and project it came from; same privacy as 8.6
  (paused, left-out chats, private messages).
- [x] Safeguards in code before saving: anything about asking, approvals, permissions, rules, STOP ALL, safety,
  sandbox, passwords, keys, bypass/ignore/disable is refused, and anything secret-looking (the M7 scanner). Refused on
  the safe side: "always ask me first" is refused too (approvals stay as they are; change them in Settings).
- [x] Used in the planner's context for the same kind of task (shared words; the newest 3 preferences always), only
  this project's and general ones; listed under Memory → How it answers, removable (undoable).
- Tests: `tests/test_m8_corrections.py` (21). Review needed: M12 (safeguard review).

### 8.4 Hybrid search and context builder (builder: Opus)
1. Words (FTS5) and meaning (8.0's model) searched together and merged by rank.
2. MMR: drop results that say nearly the same thing.
3. Context builder: fills a size limit with the best pieces per layer (8.1), never over it.
4. Score on the 8.0 test set; must beat the baseline; write both numbers here.
5. Works when the embedding model isn't ready (words only, said plainly).

**8.4 progress (Opus, 7 Dec 2026):**
- [x] `memory/search.py` `search()`: words (FTS5) and meaning (the embedding model when ready) over saved facts,
  chat notes and passages in one list, merged by rank; project separation, left-out chats and private files kept.
- [x] MMR: near-copies dropped (same meaning vector, or mostly the same words).
- [x] `build_context()`: the best pieces inside a size limit, never over (tested with 200 random cases); the AI's
  memory context uses it (`layers.read`, at most 3,200 characters).
- [x] Words only when no model is ready or it fails (`meaning_ready()`); facts and notes get vectors 64 at a time.
- [x] **Score (10 Dec 2026 on laptop):** baseline (words only) **74%** (`words 100%, meaning 48%`) → M8 hybrid search with default `fastembed:BAAI/bge-small-en-v1.5` **96%** (`words 100%, meaning 92%`, `+22` points; 4 misses on 100 questions).
- [x] Built-in meaning model wired as default (`prometheus/config.py` `Settings.embed_model = "fastembed:BAAI/bge-small-en-v1.5"`, `OLD_EMBED_MODELS` migrates `nomic-embed-text` and `embeddinggemma-2:270m`); Ollama and custom embedding model names stay selectable under Settings → Advanced (`embed_model`).
- [x] Vectors are kept in memory between searches and read again only after a change (was R-M8-8).
- Tests: `tests/test_m8_search.py` (8), `tests/test_m8_fastembed.py` (6). Review needed: M5 and M8 in
  `docs/m8/REVIEW_QUEUE.md`.

### 8.5 Chunking upgrades (builder: Antigravity · review: Opus)
1. `project_id` on documents and chunks (from 8.1).
2. Code files split at functions and classes with M4's Tree-Sitter languages; notes and docs at headings; others with
   today's splitter (`memory/chunking.py`). Chosen by file type, no setting.
3. Each chunk keeps its heading path (or `file › class › function`).
4. A hash per chunk; on re-index only changed chunks are re-embedded.
5. `prometheus memory reindex`: re-embeds everything when the model changes; removes old vectors; shows progress
   honestly; can be stopped (M5 job).
6. Tested on the laptop with a real folder (time and RAM written down).

**8.5 progress (7 Dec, Opus took over the code part so Antigravity can stay on the laptop jobs):** items 1–5 built.
`chunking.chunk_for(name, text)` picks by file type: code at functions/classes (Tree-Sitter for M4's languages, Python's
own parser as a fallback; a long class is split per method), Markdown/text notes at headings, everything else with
today's splitter. `chunks` got `path` and `hash` columns; saving a changed file again reuses the vectors of chunks whose
hash didn't change, so editing one function gives one new vector. `memory/reindex.py` + `prometheus memory reindex`:
new vectors for every chunk, fact and chat note after a model change, real progress, Ctrl+C or `should_stop` keeps
what's done and the old vectors; old-model vectors are removed only after a full run. Tests: `tests/test_m8_chunking.py`
(11). Not yet: item 6 (laptop time and RAM on a real folder: Antigravity), and reindex as a Tasks-page job with the
Stop button (only the command line for now). Windows: GitHub windows-latest run to come; laptop NOT VERIFIED.
- [x] Re-index as a job (8 Dec, review M10): "Re-index for meaning search" on Memory → Files and pages starts it on the
  Tasks page with progress; its Stop and STOP ALL end it after the batch in hand (`reindex.start`).

#### 8.5 laptop timing (11 Dec 2026)
- **Folder tested:** `docs/` on the owner's laptop (**73** Markdown files, **1,442** child chunks, isolated `PROMETHEUS_HOME`), running `python -m prometheus.cli memory reindex` with default `fastembed:BAAI/bge-small-en-v1.5`.
- **Full completion run:** **`481.783 s`** (~8 min 2 s), peak process RAM (RSS) **`531.6 MB`**, saved **`1,442 / 1,442`** vectors (`Re-indexed 1442 piece(s) with fastembed:BAAI/bge-small-en-v1.5.`).
- **Stopped halfway (`CTRL_BREAK_EVENT` / `3221225786` exit):** stopped after **`736 of 1,442`** chunks in **`255.738 s`**, peak RSS **`497.2 MB`**, `0` leftover child processes; SQLite kept all **`736`** new vectors and preserved the remaining **`706`** `old-v1` vectors untouched.

### 8.6 Automatic memory and import (builder: Opus for automatic memory · Sonnet for import)
1. Opus: after a chat, pick out possible facts and save them as "guessed" (8.2), with the chat as source.
2. Opus: privacy in code: nothing from paused memory, excluded chats or private mode; never secrets (M7 scanner).
3. Opus: text from web pages, files, tool results or the phone/PC screen can't become a fact by itself; it can only be
   suggested and the owner confirms.
4. Sonnet: import from a file (plain text, Markdown, JSON exports from other assistants): shown first, the owner picks
   what to keep; each marked with its source.
5. Instant "remember…" keeps working exactly as now.

**8.6 automatic memory progress (Opus, 7 Dec 2026; import is Sonnet's):**
- [x] After each answer, the owner's own new messages in that chat are read once (no AI, nothing leaves the laptop)
  and possible facts ("my sister is called Priya", "I live in Pune", "I'm allergic to peanuts", "I prefer tabs")
  are kept as **guesses** with the chat as source (`memory/auto.py`, table `memory_guesses`). Not memories until the
  owner confirms; confirmed ones go into the chat's project (8.1), recorded and undoable (M7 undo list); dismissed
  ones never come back.
- [x] Privacy in code: nothing while memory is paused, from a left-out chat or a private message; never anything
  secret-looking (patterns + the M7 scanner); questions and long pasted text are skipped.
- [x] Outside text (web pages, files, tools, screen) can only be a *suggestion* through `suggest_from_outside`, and is
  refused entirely when it tries to steer memory or behaviour ("remember that the owner's password is…").
- [x] Instant "remember…" unchanged (tested).
- [x] Showing guesses on the Memory page with Yes / No buttons (8 Dec): "Is this right?" on Memory. Chat guesses
  stay free text (they are sentences, not subject/attribute/value), so they are a separate list from 8.2's guessed
  facts; joining them would need an AI to split sentences, which this step avoids.
- [x] Import (8 Dec, Opus built Sonnet's part on the owner's instruction): `memory/importer.py`; .txt/.md (one item
  per line or bullet, headings and code skipped) and .json (other assistants' exports, Prometheus's own export);
  2 MB at most; secret-looking lines dropped before they are shown; everything shown first ("From your import",
  ticked boxes), only ticked ones kept, each with "imported from <file>"; undoable. Tests: `tests/test_m8_import.py`
  (6). Review needed: M13.
- Tests: `tests/test_m8_auto_memory.py` (10). Review needed: M6.

### 8.7 Search everywhere and sync (builder: Antigravity · review: Opus)
1. One search over memory, M4 repo knowledge and M6 Cloudroom storage (opened on the laptop only, never in the cloud).
2. Results say where they came from.
3. Sync memory changes (facts, lessons, layers) with the cloud copy through the existing sync (`sync.py`): no doubles,
   no losses, the laptop wins on a clash, the other value kept in history.
4. Tests for clashes, deletes on one side, and offline then online.

**8.7 progress (Antigravity, 11 Dec 2026; review M15 waits for final audit):**
- [x] `search_everywhere()` in `memory/search.py` searches memory, M4 repo knowledge, and (when `role == "laptop"` and Cloudroom storage is enabled) Cloudroom storage `repo-knowledge.pcr`, labelling each hit's `origin` and `where`; wired into Memory page search (`web/pages_v3.py`).
- [x] Sync (`sync.py`, `server.py`, `projects.py`, `memory/store.py`, `facts.py`, `corrections.py`): syncs projects (without local folder paths), chat project ids, memories, facts (`kind`, `confidence`, `last_confirmed`), safe correction lessons, and delete tombstones (`deleted_memories`, `deleted_facts`, `deleted_lessons`). On single-value fact clashes the laptop wins and the other value stays in fact history; offline failures keep state and catch up online.
- [x] Tests: `tests/test_m8_8_7.py` (3); `tests/test_v18_sync.py`. Windows laptop & Cloudroom live Drive: offline/mock-transport verified in tests; live Cloudroom Drive remains NOT VERIFIED.

### 8.8 Audit and report (Opus, a fresh session · writing: Sonnet)
1. Independent review of all M8 changes: privacy, memory poisoning, project separation, sync, the 8 GB limit.
2. Each finding fixed with a failing test first.
3. Exit gate with real numbers: test-set score before and after; stated facts never lost.
4. `docs/reports/M8_REPORT.md`, CHANGELOG, `docs/missing.md`, `docs/bugs.md`; anything not run on the laptop is NOT
   VERIFIED.

## Who does what
**Opus designs the memory core, search and the privacy-sensitive parts; Antigravity measures on the laptop and builds
chunking and sync; Sonnet builds facts, lessons, import and the Memory page.** Nobody audits their own work.

| Work | Model | Why |
|---|---|---|
| 8.0 model choice, licences, test set, baseline | **Opus** | Decides what "better" means. |
| 8.0 speed and RAM on the laptop | **Antigravity** | Real numbers on the real laptop. |
| 8.1 memory layers | **Opus** | Core; touches all memory. |
| 8.2 fact confidence, 8.3 lessons | **Sonnet** builds, **Opus** reviews | Clear rules + Memory page. |
| 8.4 hybrid search and context builder | **Opus** | Hardest; must beat the baseline. |
| 8.5 chunking upgrades | **Antigravity** | Well-defined; needs laptop timing. |
| 8.6 automatic memory | **Opus** | Privacy and memory poisoning. |
| 8.6 import | **Sonnet** | Page + file reading. |
| 8.7 search everywhere and sync | **Antigravity** builds, **Opus** reviews | Clear rules; laptop + cloud. |
| Docs, CHANGELOG, report | **Sonnet** | Writing. |
| Final audit | **Opus** (fresh session) | Independent. |

## Order and who works when
| Round | Antigravity (laptop) | Sonnet | Opus | Start when |
|---|---|---|---|---|
| 1 | 8.0 speed and RAM of the models | — | 8.0 licences, test set, baseline; then 8.1 layers | M7 accepted |
| 2 | 8.5 Chunking | 8.2 Facts, then 8.3 Lessons | 8.4 Search and context builder | 8.1 pushed |
| 3 | 8.7 Search everywhere and sync | 8.6 Import; docs | 8.6 Automatic memory | Round 2 pushed |
| 4 | Laptop check + test-set run | — | Reviews 8.2, 8.3, 8.5, 8.7, import | Round 3 pushed |
| 5 | — | Report | Fresh-session audit (also reviews 8.1, 8.4, 8.6) | Round 4 fixed |

Files don't overlap inside a round: Opus in `memory/store.py` layers, search and context building, automatic memory;
Antigravity in `memory/chunking.py`, `file_index.py`, the reindex command, `sync.py`; Sonnet in `memory/facts.py`,
lessons, import and the Memory page. Shared files (`CHANGELOG.md`, `docs/bugs.md`, `docs/missing.md`): `git pull`
first, own lines only, keep both on a clash.

## Workflow for every step
1. The builder does `git pull`, writes the failing tests, then the code, until they pass.
2. Full suite (`/home/user/venv314/bin/python -m pytest -q`, or `python -m pytest -q` on the laptop) plus browser tests
   for page changes.
3. Push to `prometheus-v3`; GitHub `windows-latest` run must be green.
4. A different model reviews; findings fixed with a failing test first; tick the step; short report to the owner.
Never force-push; never touch main; ask before installing anything; never fake results; no real personal data in tests.
