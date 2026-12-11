# AI study / student tools and what students want and pay for (as of December 2026)

Research date: 11 Dec 2026. Method note: Firecrawl search credits ran out partway through, so later lookups used plain
web search (result summaries, not full pages). Figures from aggregator / affiliate "best AI tools" sites are marked as
such and should be treated as rough. `www.chegg.org` could not be fetched from this session (blocked host), so Chegg
figures come from press coverage.

Prometheus baseline checked in the repo (not from the web): `prometheus/study.py` already makes flashcards from notes,
runs quizzes in chat or by voice, uses SM-2 spaced review and exports Anki decks; `prometheus/lectures.py` turns a
recorded audio/video file into transcript (local faster-whisper "small", English/Hindi/Hinglish), notes PDF, revision
slides and flashcards; `features.py` lists exams, translate, assignments, reader, study. Research/wikipedia agents cite
sources as [1], [2]. `docs/PLAN.md` only goes to M10 (M8 = memory engine with hybrid search); the "M11–M22" roadmap
mentioned in the brief is not in `docs/PLAN.md`, so gap statements below are against the code plus M0–M10.

## Which student features are table stakes now?

### Takeaway
The baseline in late 2026 is "upload your own material, get grounded answers with citations, then flashcards, quizzes,
summaries/study guides and an audio (podcast-style) overview" — and Google gives all of this away free. Lecture
recording + transcription + notes is the next layer (Turbo AI, Quizlet, Knowt, StudyFetch), and Socratic "study /
learning modes" are now built into every big general chatbot. LMS integration (Canvas) exists, but mostly through
institution-bought tiers, not consumer apps.

### Cited Findings
**Google NotebookLM / Gemini Notebook**
- NotebookLM was renamed "Gemini Notebook" in July 2026 and remains a standalone web + mobile tool — [Gemini Notebook for students](https://notebook.google/students)
- Student feature set listed on Google's own page: upload notes, lecture recordings and class materials; answers with citations; Audio Overviews (two AI hosts discuss/debate your material), Video Overviews, Mind Maps, Slide Decks, AI-suggested Reports, Flashcards, Quizzes with explanations for wrong answers — [notebook.google/students](https://notebook.google/students)
- Flashcards and quizzes are grounded in the user's sources, customizable by topic and difficulty, shareable by link, and have an "explain" button that cites the source; Audio Overviews gained Brief, Critique and Debate formats; OpenStax academic content added; "Learning Guide" chat style — [Google blog](https://blog.google/innovation-and-ai/models-and-research/google-labs/notebooklm-student-features/)
- Free tier is "surprisingly robust"; Audio/Video Overviews limits: Free 3/day, AI Plus ~6/day, AI Pro 20/day, AI Ultra 200/day; Audio Overview has an "interactive mode" where you can talk to the hosts — [DigitalOcean explainer, Feb 2026](https://www.digitalocean.com/resources/articles/what-is-notebooklm) (secondary)
- User numbers: secondary coverage of a July 2026 Google announcement cites 30M+ users and 600k+ organizations (not stated as monthly); a review site estimates ~17M MAU; AppGoblin estimates ~3.2M MAU for the Android app alone. No official MAU found — [SQ Magazine stats](https://sqmagazine.co.uk/notebooklm-statistics/); [AppGoblin](https://www.appgoblin.info/apps/com.google.android.apps.labs.language.tailwind)

**Gemini for students (free offers)**
- Free Google AI Pro student offer for eligible US college students 18+: higher Gemini limits (page says 4x), 5 TB storage, Gemini Spark agent, Gemini Omni, for 1 year — [gemini.google/students](https://gemini.google/students/)
- Google offers one year of Google AI Plus or AI Pro free to eligible college students "around the world" (plan varies by region); AI Pro + YouTube Premium bundle up to 70% off — [Google blog](https://blog.google/innovation-and-ai/products/gemini-app/student-offer-google-ai/); [Google One article](https://one.google.com/about/articles/google-ai-for-students/)
- Offer reported open until 31 Dec 2026; Google AI Pro normally $19.99/month; free Gemini tier keeps Deep Research and Gemini Notebook — [FelloAI](https://felloai.com/how-to-claim-your-free-google-ai-pro-for-students/) (aggregator)
- Student offer works only with a personal Gmail, cannot be shared with family — [Google One community](https://support.google.com/googleone/thread/403062883/student-one-year-free-gemini-pro-offer?hl=en)

**ChatGPT study mode / ChatGPT Edu**
- Study mode (Socratic tutoring) launched July 2025 for logged-in Free, Plus, Pro, Team users; Edu later — [OpenAI](https://openai.com/index/chatgpt-study-mode/); [MIT Tech Review](https://www.technologyreview.com/2025/07/29/1120801/openai-is-launching-a-version-of-chatgpt-for-college-students/)
- 2026 "Back to School" offer: four free months of ChatGPT Plus for US college/grad students, verified by SheerID, claim by 31 Oct 2026, once only — [OpenAI Help](https://help.openai.com/en/articles/20001493-chatgpt-back-to-school-offer-for-students)
- Earlier: Plus free for US/Canada students through May 2025 — [Engadget](https://www.engadget.com/ai/openais-20-chatgpt-plus-is-now-free-for-college-students-until-the-end-of-may-120037778.html)
- ChatGPT Edu is priced per university contract; CMU says "Edu Plus" is now no-cost for its students with optional Edu Pro at $200/month; Stanford lists a Pro tier at $125/month — [CMU, Nov 2026](https://www.cmu.edu/computing/news/2026/chatgptedu_update.html); [Stanford UIT](https://uit.stanford.edu/rates/openai-chatgpt-edu) (sources conflict; institution-specific)
- Students openly ask for a ~$10/month student tier because $20 is "rough" — [OpenAI community](https://community.openai.com/t/request-for-a-10-month-student-plan-or-discounted-tier/1281548); [Reddit](https://www.reddit.com/r/GPT3/comments/1lzhahb/chatgpt_helps_me_study_but_20_is_rough_student/)

**Claude learning mode / Claude for Education**
- Learning mode (April 2025) guides reasoning with questions instead of giving answers, works inside Projects — [Anthropic](https://www.anthropic.com/news/introducing-claude-for-education); [VentureBeat](https://venturebeat.com/business/anthropic-flips-the-script-on-ai-in-education-claude-learning-mode-makes-students-do-the-thinking)
- Canvas LTI integration (use Claude inside Canvas courses), plus Panopto (lecture video) and Wiley connectors; student conversations not used for training — [Anthropic](https://anthropic.com/news/advancing-claude-for-education); [Engadget](https://engadget.com/ai/claude-can-now-connect-to-learning-apps-like-canvas-panopto-and-wiley-150038075.html)

**Khanmigo**
- Learner/family plan $4/month or $44/year, US-only (US billing address); teacher tools free; districts by quote (one 2026–27 offer: $2–$5 per student) — [Khanmigo pricing](https://khanmigo.ai/pricing); [Khan Academy blog](https://blog.khanacademy.org/oklahoma-districts-invited-to-join-ai-powered-learning-initiative-backed-by-local-philanthropy/)

**Quizlet, Knowt, StudyFetch, Mindgrasp, Notion AI**
- Quizlet homepage leads with Record Lecture, Study Guides, Flashcards, Games — [quizlet.com](https://quizlet.com/)
- Quizlet Plus about $35.99/year or $7.99/month (aggregator); App Store in-app items $9.99 and $44.99 — [StudySim, Dec 2026](https://www.studysim.ai/blog/ai-study-tools); [Synt](https://synt.app/blog/en/knowt-vs-quizlet.html)
- Knowt: "5 million+ students & teachers", positions itself as free Quizlet alternative; free Basic plan; AI summarizers, lecture-recording summarizer, AI podcast generator and AI voice tutor on Ultra ($7.99/month billed $95.99/yr, or $24.99 monthly) — [knowt.com](https://knowt.com/); [StudySim](https://www.studysim.ai/blog/ai-study-tools)
- StudyFetch: Spark.E AI tutor, lecture recording, flashcards, quizzes, study plan; reviewer claims 7M+ users; free tier = 10 chats, 1 study set, 2 uploads; paid prices not clearly published — [tl;dv review](https://tldv.io/blog/studyfetch-review/); [StudySim](https://www.studysim.ai/blog/ai-study-tools) (aggregators)
- Mindgrasp: no free plan, from $5.99–$9.99/month (sources disagree) — [Toolradar](https://toolradar.com/tools/mindgrasp/pricing)
- Notion: free Education Plan gives students the Plus plan, but Notion AI is only a trial there; continuing AI access needs a paid tier — [Coursiv](https://coursiv.io/blog/notion-ai-for-students/) (secondary; sources conflict)
- "Most paid study apps cost about $10 to $25 a month" — [Learnco price comparison](https://www.learnco.ai/blog/study-app-pricing-compared) (vendor blog)

**Turbo AI (lecture notes)**
- Grew from 1M to 5M (BI: 5.7M) users in ~6 months in 2025, ~20k new users/day, eight-figure ARR, profitable, 15 people; core job: take notes while you listen; added PDF/YouTube/reading upload because lecture-hall recordings are noisy; students do long quiz sessions ("75 quiz questions in a row") — [TechCrunch](https://techcrunch.com/2025/10/23/20-year-old-dropouts-built-ai-notetaker-turbo-ai-to-5-million-users/)
- Price $20/month or $120/year, bootstrapped — [Business Insider](https://www.businessinsider.com/turbo-ai-notetaking-app-2025-11)

**Homework snap-and-solve (Gauth / Question.AI / Photomath)**
- Gauth (ByteDance) had 1.5M downloads in one week in Sept 2024, its biggest week; top markets on Google Play: Philippines, Indonesia, Brazil — [Appfigures](https://appfigures.com/resources/insights/20240920/2-the-ai-study-helper-thats-riding-the-back-to-school-wave)
- Sept 2021: Gauthmath 3.4M new downloads vs Photomath 5.5M — [Appfigures](https://appfigures.com/resources/insights/20211001?f=4)
- Q3 2025 Gauth reportedly #1 US education download for six straight days, second only to Duolingo — [FoxData](https://foxdata.com/en/blogs/bytedances-gauth-ai-study-companion-dominates-2025-us-education-charts-as-top-ai-homework-helper/) (third-party, unverified)

### Inferences
- Table stakes (free somewhere): chat-with-your-files with citations; flashcards; quizzes with explanations; summaries/study guides; Socratic tutor mode; audio overview. Near-table-stakes (paid tiers): lecture record → transcript → notes; mind maps; slide/video overviews; voice tutor.
- Versus Prometheus code: flashcards + spaced review + Anki export, quizzes (chat + voice), lecture file → transcript/notes/slides/cards, exam planner, translate are already present — that is a strong base. Local Whisper transcription and Hindi/Hinglish support are real differentiators (NotebookLM/Turbo are cloud-only).
- Likely gaps versus competitors (from repo grep, not exhaustive): (1) no "Audio Overview"/podcast-style summary of notes; (2) no live in-class recording with running notes (current flow is from a finished file); (3) no visible "answer with citations to my notes" for study Q&A (citations exist only in research/wikipedia agents; M8 hybrid search would enable it); (4) no mind maps; (5) no LMS link (Google Classroom / Canvas / Moodle) — none found in code or M0–M10 plan; (6) no explicit Socratic "don't give me the answer" learning mode switch; (7) no photo-of-problem step-by-step solver flow (if not already in vision tools); (8) no shareable decks.
- Under the scope freeze, these belong in `docs/ideas-after-m10.md`, not in M8–M10.

### Gaps
- No official current MAU for NotebookLM/Gemini Notebook; StudyFetch and Mindgrasp prices unverified on vendor sites.
- Could not confirm whether Prometheus already has a "photo of homework" or mind-map feature beyond the grep above.
- The M11–M22 roadmap referred to in the brief is not in the repo, so gaps were judged against M0–M10 and the code.

## What do students and AI-assistant users ask for and complain about?

### Takeaway
Use is near universal, but accuracy/hallucination is the top worry, followed by wanting education-specific tools,
privacy safeguards, and help that teaches rather than does the work. Cost matters: students push back on $20/month,
and big vendors now give premium tiers to students free.

### Cited Findings
- UK (HEPI, Dec 2025 poll, 1,054 undergrads): 95% use AI in at least one way (66% in 2024); 94% use GenAI for assessed work; frequency 18% daily, 53% weekly; only 36% feel encouraged by their institution and 38% say the institution provides AI tools (23% in 2025, 9% in 2024), mostly ChatGPT then Microsoft Copilot; students fear false cheating accusations; 68% say AI skills essential but only 48% feel staff help — [HEPI 2026](https://www.hepi.ac.uk/reports/student-generative-ai-survey-2026/); [Advance HE summary](https://advance-he.org/knowledge-hub/higher-education-policy-institute-hepi-student-generative-ai/); [Roosevelt Univ. guide](https://libguides.roosevelt.edu/c.php?g=1458467&p=11591408)
- HEPI: free-text reasons include "saves me time … can enjoy time with friends"; better-off male students use AI more than less affluent women — [HEPI report PDF](https://www.hepi.ac.uk/wp-content/uploads/2026/03/HEPI-Report-199-Gen-AI-Survey-2026.pdf); [Advance HE](https://advance-he.org/knowledge-hub/higher-education-policy-institute-hepi-student-generative-ai/)
- Global (Chegg 2025, ~12,000 undergrads, 15 countries): 80% used GenAI for study; over half of users worry about inaccurate information; top three wanted improvements: AI built for academic needs, human involvement in answers, data-privacy safeguards; 69% think their university should provide GenAI tools — [GovTech](https://www.govtech.com/education/higher-ed/survey-students-embrace-ai-in-learning-but-demand-better-tools); [Chegg press release](https://investor.chegg.com/Press-Releases/press-release-details/2025/Chegg-Global-Student-Survey-2025-80-of-Undergraduates-Worldwide-Have-Used-GenAI-to-Support-their-Studies--But-Accuracy-a-Top-Concern/default.aspx)
- US (Inside Higher Ed Student Voice, July 2025, 1,047 students): 85% used GenAI for coursework; 39% feel negative, citing quality and over-reliance; only 21% favour AI-detection software — [Inside Higher Ed](https://www.insidehighered.com/news/students/academics/2025/08/29/survey-college-students-views-ai)
- US (Tyton Time for Class 2025, 3,300+ respondents): 42% of students use GenAI daily/weekly; 2024 edition: 59% monthly users and 44% of regular users used paid tools; 2026 edition reports paid out-of-pocket use rose — [Tyton 2025](https://tytonpartners.com/time-for-class-2025/); [Tyton 2024](https://tytonpartners.com/racing-forward-bridging-the-gap-between-generative-ai-proficiency-and-educational-practice/); [D2L / Tyton 2026](https://www.d2l.com/resources/assets/tyton-report-2026/)
- US teens (Pew, Sept–Oct 2025, 1,458 teens): 54% used a chatbot such as ChatGPT or Copilot for schoolwork; ChatGPT-for-school was 13% (2023) → 26% (2024) — [Pew Feb 2026](https://www.pewresearch.org/internet/2026/02/24/how-teens-use-and-view-ai/); [TechCrunch](https://techcrunch.com/2025/01/15/more-teens-report-using-chatgpt-for-schoolwork-despite-the-techs-faults)
- Institutions: cost is the No. 1 barrier for campus tech leaders to give AI access, then ethics, then data privacy — [Inside Higher Ed](https://www.insidehighered.com/news/students/academics/2025/08/29/survey-college-students-views-ai)
- Grounding in own sources is marketed as the fix for hallucinations — [notebook.google/students](https://notebook.google/students)

### Inferences
- Prometheus's "bring your own key, free models first, runs on your laptop" fits two top asks: cost and privacy. Its weak spot is accuracy trust — grounding answers in the student's own notes with clickable citations (M8 retrieval) is the feature that answers the #1 complaint.
- "Teach me, don't do it for me" and fear of cheating accusations suggest a learning-mode switch would be valued.
- No good data found on demand for offline use specifically; local Whisper is an offline plus, but most study features still need an online model unless Ollama is used (8 GB RAM limits this).

### Gaps
- No survey found that measures student demand for LMS integration directly (only vendor moves: Claude–Canvas).
- No solid data on offline demand.

## What do students pay, and how many pay at all?

### Takeaway
Most students use free tools; a large minority pay. Study apps price at ~$4–$25/month, usually ~$36–$120/year on
annual plans; $20/month is the ChatGPT-set ceiling and students call it too much. AI apps convert and earn well but
churn fast.

### Cited Findings
- Price points: Khanmigo $4/mo ($44/yr); Quizlet Plus ~$7.99/mo or ~$35.99/yr; Knowt Ultra $95.99/yr or $24.99/mo; Mindgrasp $5.99–$9.99/mo; Turbo AI $20/mo or $120/yr; ChatGPT Plus and Google AI Pro ~$20/mo — sources as above ([Khanmigo](https://khanmigo.ai/pricing), [StudySim](https://www.studysim.ai/blog/ai-study-tools), [Toolradar](https://toolradar.com/tools/mindgrasp/pricing), [Business Insider](https://www.businessinsider.com/turbo-ai-notetaking-app-2025-11), [FelloAI](https://felloai.com/how-to-claim-your-free-google-ai-pro-for-students/))
- Share paying: Tyton 2024 — 44% of regular student GenAI users used paid tools; 2026 says paid out-of-pocket use rose — [Tyton](https://tytonpartners.com/racing-forward-bridging-the-gap-between-generative-ai-proficiency-and-educational-practice/); [D2L](https://www.d2l.com/resources/assets/tyton-report-2026/)
- Monetization benchmarks (RevenueCat SOSA 2026, 115k+ apps, $16B revenue): hard paywalls convert 10.7% download-to-paid by day 35 vs 2.1% for freemium, with similar year-one retention; most trial cancellations happen on day zero — [RevenueCat](https://www.revenuecat.com/state-of-subscription-apps)
- AI apps earn 41% more per payer (median year-one LTV $30.16 vs $21.37) but churn ~30% faster; monthly AI plans retain 36% worse over 12 months; 2025 AI 12-month payer retention was 9.2% (App Store) / 11.5% (Google Play) — [RevenueCat AI retention study](https://www.revenuecat.com/blog/growth/ai-app-retention-study); [RevenueCat summary](https://www.revenuecat.com/blog/growth/subscription-app-trends-benchmarks-2026)
- Pre-AI consumer subscriptions topped out around $60/year; ChatGPT normalised $20/month; AI apps monetize at 2x pre-AI ARPU — [RevenueCat](https://www.revenuecat.com/state-of-subscription-apps)
- Turbo AI shows a student-only app can reach eight-figure ARR at $20/mo / $120/yr — [TechCrunch](https://techcrunch.com/2025/10/23/20-year-old-dropouts-built-ai-notetaker-turbo-ai-to-5-million-users/)

### Inferences
- Prometheus competes against "free premium for students" from Google and OpenAI; charging is hard. A BYO-key, free-model app is best positioned as "free and private", with any paid layer (sync, cloud copy) in the $3–$5/month range like Khanmigo, if ever.
- Expect a freemium student app to convert ~2% of users.

### Gaps
- No exact 2025/2026 percentage of students paying out of pocket (Tyton 2025/2026 PDFs not read).
- No desktop-app (non-mobile) conversion benchmarks found; RevenueCat covers mobile stores only.

## What platforms do students use?

### Takeaway
University students mostly write on laptops, and Windows is the most common at at least one large US university
(~60% vs ~37% Mac); Macs are over-represented in US college compared to the general PC market. Homework-help apps are
phone-first and strongest in emerging markets on Android. Chromebooks dominate US K-12 school devices (not checked here).

### Cited Findings
- University at Buffalo 2025 student IT survey (~1,356 respondents): Windows laptop primary device ~60%, Mac ~37% — [UB 2025 report](https://www.buffalo.edu/content/dam/www/ubit/docs/student-experience-surveys/2025/2025%20Student%20survey%20report.docx)
- Aggregator claims 45% of US college students use MacBooks (unverified) — [ElectroIQ](https://electroiq.com/stats/student-laptop-usage-statistics/)
- 2019 Jamf survey (2,244 students, 5 countries): 71% would prefer a Mac but only 40% use one (vendor-commissioned) — [MacRumors](https://www.macrumors.com/2019/05/23/college-students-prefer-macs-over-pcs/)
- Gauth's top Google Play markets are the Philippines, Indonesia and Brazil — [Appfigures](https://appfigures.com/resources/insights/20240920/2-the-ai-study-helper-thats-riding-the-back-to-school-wave)
- Gemini Notebook and Turbo AI are web + mobile; Google lists "web and mobile" — [notebook.google/students](https://notebook.google/students)
- Microsoft Copilot is the second most common institution-provided tool in the UK (after ChatGPT) — [Advance HE / HEPI](https://advance-he.org/knowledge-hub/higher-education-policy-institute-hepi-student-generative-ai/)

### Inferences
- "Students on Windows laptops" is a real and large group (majority at a US public university; likely larger in India/emerging markets where Prometheus's Hindi/Hinglish support fits), and no major study tool ships a native Windows desktop app — most are web/mobile. A native, local-first Windows app with an Android companion is a distinct niche.
- Copilot is built into Windows, so it is the closest "on Windows already" competitor.

### Gaps
- No national 2025/2026 survey of student laptop OS share found; no data on phone vs laptop split for studying; no India-specific student device data found; Chromebook K-12 share not researched.
