# Ideas for after M10

The M0-M10 plan is frozen (13 Nov 2026). New ideas wait here until M10 is done. Owner's list of 16 Nov 2026, kept close
to their own words. "Where it goes" says which milestone it would join.

| Idea (owner's words) | Where it goes | Status |
|---|---|---|
| A proper login page, with room for many users (not only mine); or drop the password once I've logged in on a device | Remember-me: small, M7 (security). Many users: big (separate memory and files per person), after M10 | waits |
| Smart model routing with exact model references the main brain can use, so strong models don't get weak tasks, weak models don't get strong tasks, and an image AI never gets research | **M3.4** | **in M3 (owner chose it)** |
| freellmapi (github.com/tashfeenahmed/freellmapi, MIT, Node server, 87 free providers) | Idea only: borrow the "free models and their limits" table; can already be used as an optional provider by pasting its address | "will see later, doesn't fit the plan" |
| github-trending (github.com/bonfy/github-trending, MIT) | A source for Repo of the Day (M4) | waits |
| Smarter skill division; handling of mobile and laptop | **M3.2** (a "runs on laptop / phone / both" label on every tool) | **in M3 (owner chose it)** |
| Chunking of memory, the OpenClaw way | M8 memory engine | waits |
| Fix the voice | Bug fix, any time; needs details (wake word, voice quality, Hinglish, mic errors) | "not now" |
| Trading: advice and analysis; with my permission it also backtests on a demo account, reads charts and trends, tells me the best trade, then runs it through a predictor | New project after M10. Demo and paper trading only; any real order needs my yes each time; no promise of profit (a backtest shows the past, not the future). Needs: market (forex, crypto, Indian stocks), demo account, price data source | waits |
| Add skills from `.md` files, and create them | Adding works on the Skills page today; making a skill from a chat is **M4.4** | waits |
| Fix autoprompt issues | Bug fix; needs details (planner prompt, self-edited lessons, or ask-box suggestions) | "not now" |
| https://liambuilds.ai/asset | Free prompts and Claude Code skills (email needed, no licence found): ideas only, nothing copied | waits |
| https://anoma.ly/hex/ | A local voice-dictation app (licence not checked): inspiration for the voice fix | waits |
| Friday_mark2 | Already compared on 13 Nov: F1-F8 are in M3-M8 | done |
| Ambient intelligence | M3 shows current assistant activity. Permission-based exposure checks with an authorized service belong in M7, full-duplex voice in M8 and proactive watching in M10. | M3 portion implemented |

## From the competitor research (11 Dec 2026)

Source: `reports/Prometheus competitors and gaps.md`. Only gaps not already in the code or in the M0–M22 roadmap.

| Idea | Where it goes | Status |
|---|---|---|
| **Must-have.** Learning mode: one switch that makes any chat teach with questions and hints instead of giving the answer (like ChatGPT study mode, Claude learning mode) | Small: reuse how the homework checker already works; a Features on/off switch | waits (first to take up after M10) |
| **Must-have.** Live lecture capture: record a class and watch notes build up as it goes, then flashcards (like Turbo AI). Today `lectures.py` only takes a finished file | Medium: reuse M12 live transcription; Whisper on CPU is slow on 8 GB | waits |
| Audio overview: a spoken, podcast-style summary of your notes (like Google's Audio Overview) | Small–medium: text-to-speech already exists | waits |
| Talk to Prometheus from Telegram or Discord (like OpenClaw) | Medium, plus security work (who may send commands) | waits |
| Standard formats: export skills as SKILL.md folders, install MCP servers from the official MCP Registry, read AGENTS.md | Small; fits M15 marketplace | waits |
| Mind map from notes | Small: charts already drawn in chat (Mermaid) | waits |
| Link to school systems (Google Classroom, Canvas, Moodle) | Medium; mostly needs a school's approval | waits |
| Share a deck or quiz by link | Small, but needs hosting | waits |
