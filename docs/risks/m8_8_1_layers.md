# M8 8.0 and 8.1: test set and memory layers (Opus, 7 Dec 2026)

## R-M8-1 Licences and model not checked — **Medium** · 8.0
- The three candidate models and `fastembed` were not checked against their licences: Hugging Face is blocked from
  the cloud machine. NOT VERIFIED until Antigravity reads the model cards on the laptop (8.0 item 2).

## R-M8-2 The baseline is words-only — **Low** · 8.0
- 74% was measured without any embedding model (none in the test machine). On the laptop, with Ollama's embedder
  turned on, today's search may score higher; 8.4 must beat the higher of the two. The test set is made up by Opus,
  who also builds 8.4: the reviewer should add questions Opus didn't write before 8.4 is scored.

## R-M8-3 "Remember…" in a project chat stays in that project — **owner decision** · 8.1
- `remember.py`: a fact said in a project chat ("remember my sister is Priya") is saved in that project and isn't
  seen from other projects or general chats. Facts (people, places: the profile) are always general. If the owner
  wants "remember" always general, change `pid` to 0 in the SAVE branch.

## R-M8-4 What isn't per project yet — **Low** · 8.1
- Lessons (`store.lessons`) and facts are general for everyone (8.2/8.3 decide); web pages read in a project chat are
  general (`agents/research.py`, `wikipedia.py` don't pass a project). Other apps' tool server sees every project
  (M1 in `docs/m8/REVIEW_QUEUE.md`). Moving a chat leaves its archive behind for a while (M2).

## R-M8-5 The one-time backup stays — **Low** · 8.1
- `memory.db.before-m8` is written once, next to `memory.db`, and never deleted: same size as the database. Not in
  the encrypted backup's skip list either (`backup.py` copies the data folder), so backups grow by one copy.
  Fix: skip `*.before-m8` in `backup.build_zip`, delete it after a month.

## R-M8-6 Project folder files — **Low** · 8.1
- A project folder outside Documents/Desktop/Downloads/OneDrive is read only while the project exists; moving the
  project to the bin forgets its files (they can be read again after restoring it). Files are read at night or on
  "Read my files now", so a newly linked folder isn't searchable until then. Not run on Windows (NOT VERIFIED).

## R-M8-7 Search score not proven better yet — **Medium** · 8.4
- On the cloud machine there's no embedding model, so the new search only matches today's 74%; the exit gate's
  "beats today's search" isn't met until the laptop run with a real model. Not faked: `docs/m8/M8_PLAN.md` says so.

## R-M8-8 Meaning search reads every vector each time — **closed 7 Dec** (cache in `search._all_vectors`); left: the
cache can miss a vector replaced in place under the same chunk id (count and newest row unchanged). Chunks get new ids
when a document is saved again, so this shouldn't happen today; 8.5's "re-embed only changed chunks" must keep it so
or clear `store._m8_vectors`. The cached vectors stay in RAM (about 1.5 KB each: 10,000 chunks ≈ 15 MB). · 8.4
(old text below)
- `search._meaning_ranks` loads all memory and chunk vectors per search (`memory/search.py`). With a big file index
  (tens of thousands of chunks) this is slow and uses memory on the 8 GB laptop. Fix: keep vectors in a NumPy array
  cached in memory, or an approximate index, refreshed when vectors change. Measure on the laptop first.

## R-M8-9 MMR by words when there are no vectors — **Low** · 8.4
- Without vectors, "near-copy" means 70% of the same words: two different facts with mostly the same words
  ("gym on Monday" / "gym not on Monday") could lose one. Seen as rare; the reviewer may lower `SAME` if it shows up.

## R-M8-10 Automatic memory only understands a few ways of saying things — **Low** · 8.6
- `memory/auto.py` uses simple English patterns, no AI: "my X is Y", "I live/work/study in/at", "I'm allergic to /
  from / a…", "I like/prefer/hate…". Other wordings and other languages are missed (not wrong, just not picked up).
  Using a local AI would find more but costs time on the 8 GB laptop; owner decision later.

## R-M8-11 A pasted message under 300 characters counts as the owner's words — **Low** · 8.6
- A short piece of a web page pasted into the chat that says "I live in …" becomes a guess. It is only a guess (needs a
  yes), never a memory on its own. Fix if it matters: skip messages containing quote marks or links.

## R-M8-12 Guesses aren't shown yet — **Low** · 8.6
- Until the Memory page shows them (M7 in the M8 queue), guesses pile up in `memory_guesses` unseen. Nothing uses them
  in the AI's context, so they have no effect yet.

## R-M8-13 The first use of the built-in model downloads it — **Low** · 8.4
- `FastEmbedder` downloads the model files (about 30–120 MB) from Hugging Face the first time, into
  `<data>/models/memory`. Only the model is fetched; no text leaves. Without internet that first time, search stays
  words-only until it works. Not switched on by default yet (waits for 8.0).

## R-M8-14 Reused vectors are matched by text hash only — **Low** · 8.5
- When a file is saved again, a chunk whose text hash matches an old chunk of the same document keeps the old vector
  (same model only). Two identical chunks share one vector, which is correct. A hash collision (SHA-256) is not a
  real concern.

## R-M8-15 A stopped reindex leaves two models' vectors — **Low** · 8.5
- Old vectors are deleted only after a full run, so a stopped run leaves a mix. Search only uses the current model's
  vectors, so pieces not yet done are found by words only until the run is finished.
