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
