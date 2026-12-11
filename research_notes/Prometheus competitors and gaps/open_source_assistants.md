# Open-source and indie desktop AI assistants as competitors to Prometheus (state as of Dec 2026)

Method note: research done 11 Dec 2026 with web search. Firecrawl credits ran out after the first round and the
GitHub API was blocked in this session, so **star counts come from secondary sources (articles, star-history
sites), not live GitHub reads**. Each figure carries its date. Where no source was found, the item is in Gaps.

## Q1. Profiles: what each project does, features, platforms, licence, business model, traction, 2025–2026 changes

### Takeaway
The field has split into (a) local model runners (Ollama, LM Studio, Jan), (b) chat front-ends / workspaces
(Open WebUI, LibreChat, AnythingLLM, Cherry Studio, Msty), (c) general agent frameworks (Goose, OpenHands,
Agent Zero, Open Interpreter), and (d) the 2026 breakout category of always-on "personal agents" (OpenClaw,
Hermes Agent). The biggest 2026 story is OpenClaw (250K–300K+ stars, founder hired by OpenAI, foundation) and its
skill-marketplace malware problem — directly relevant to Prometheus's repo-to-skill and marketplace plans.

### Cited Findings

**OpenClaw (formerly Clawdbot / Moltbot) — the 2026 "Jarvis-like" breakout**
- Open-source AI assistant that runs on your own computer and talks to you through channels you already use (Discord, iMessage, Slack, Teams, …); "Any OS. Any Platform." — [GitHub openclaw/openclaw](https://github.com/openclaw/openclaw)
- Crossed 100,000 GitHub stars within its first week in late January 2026 — [freeCodeCamp](https://www.freecodecamp.org/news/how-to-build-and-secure-a-personal-ai-agent-with-openclaw/); ~250K stars referenced in an r/LocalLLaMA thread title — [Reddit](https://www.reddit.com/r/LocalLLaMA/comments/1skce14/openclaw_has_250k_github_stars_the_only_reliable/); "300K+ GitHub stars", self-hosted local gateway, 50+ integrations — [aibuilderclub 2026 guide](https://www.aibuilderclub.com/blog/openclaw-guide-2026)
- Agent "personalities" are SOUL.md files; a community list has 197 templates — [awesome-openclaw-agents](https://github.com/mergisi/awesome-openclaw-agents)
- Creator Peter Steinberger joined OpenAI (Feb 2026); Altman said OpenClaw would live in a foundation as open source with OpenAI support — [Fortune](https://fortune.com/2026/02/15/openai-openclaw-ai-agent-developer-peter-steinberg-moltbot-clawdbot-moltbook/), [The Register](https://www.theregister.com/2026/02/16/open_ai_grabs_openclaw)
- OpenClaw Foundation announced 8 Jul 2026 as a US 501(c)(3), MIT licence, donors incl. OpenAI and University of Michigan — [The New Stack](https://thenewstack.io/openclaw-foundation-nonprofit-status/) (as summarised by search; not opened directly)
- Business model: none directly (foundation + donors). 
- Skill marketplace (ClawHub) security: Koi Security found 341 malicious skills out of 2,857 ("ClawHavoc"); Antiy CERT later counted 1,184; payloads included infostealers (AMOS macOS stealer) and reverse shells; OpenClaw added VirusTotal scanning on 7 Feb 2026 — [The Hacker News](https://thehackernews.com/2026/02/openclaw-integrates-virustotal-scanning.html), [Snyk](https://snyk.io/articles/clawdhub-malicious-campaign-ai-agent-skills), [Tom's Hardware](https://www.tomshardware.com/tech-industry/cyber-security/malicious-moltbot-skill-targets-crypto-users-on-clawhub), [eSecurity Planet](https://esecurityplanet.com/threats/hundreds-of-malicious-skills-found-in-openclaws-clawhub)
- The Register called its security a "dumpster fire" (Feb 2026) — [The Register](https://www.theregister.com/2026/02/03/openclaw_security_problems/); 40,214 exposed instances / 15,200 RCE-vulnerable figure reported (via a competitor-affiliated blog, treat with caution) — [Standard Compute blog](https://standardcompute.com/blog/i-read-the-49-comment-openclaw-meltdown-and-the-real-problem-isnt-just-openclaw)

**Hermes Agent (Nous Research) — self-improving personal agent, 2026**
- Launched 25 Feb 2026; positions itself as successor to OpenClaw; creates reusable skills from completed tasks and refines them; persistent user model across sessions; FTS5 session search with LLM summarisation; any model (Nous Portal, OpenRouter, OpenAI, own endpoint) — [DEV/hashnode v0.11.0 deep dive](https://dev.to/_46ea277e677b888e0cd13/hermes-agent-v0110-how-a-self-improving-open-source-ai-agent-hit-105k-github-stars-in-7-weeks-112a), [agentic-ai docs](https://agentic-ai.readthedocs.io/en/latest/AgentPlatforms/hermes-agent/)
- ~105K stars 7 weeks after launch (late April 2026; secondary source) — [hashnode](https://hashnode.com/posts/hermes-agent-v0110-deep-dive-the-open-source-ai-agent-that-hit-105k-stars-in-7-weeks/69eeafeca924ccdc3652c5d6)
- Has a plugin catalogue (memory providers, web search, voice, desktop themes) — seen in Firecrawl tool listing for nousresearch-com developer docs (no URL opened; low weight).

**Ollama (+ desktop app)**
- Raised $65M Series B led by Theory Ventures (9 Jul 2026); total $88M; earlier $15M Series A led by Benchmark; ~176K GitHub stars, ~17K forks; nearly 9M (8.9M) monthly users/developers; 14 employees — [TechCrunch](https://techcrunch.com/2026/07/09/popular-open-source-ai-developer-tool-ollama-raises-65m-grows-to-nearly-9m-users/), [DutchStartup summary with source list](https://www.dutchstartup.ai/en/news/ollama-raises-65-million-for-platform-that-lets-developers-run-ai-models-locally); "85% of Fortune 500" claim — [Reddit r/ollama](https://www.reddit.com/r/ollama/comments/1usoqhp/ollama_just_raised_65m_series_b_9m_devs_85_of/), [Luby](https://luby.co/blog/ollamas-65m-raise-signals-local-llms-are-enterprise-ready/)
- Desktop app for macOS and Windows launched late July 2025; "Turbo" cloud preview at $20/month — [Ollama Turbo blog](https://ollama.com/blog/turbo), [Infralovers](https://www.infralovers.com/blog/2025-08-13-ollama-2025-updates/)
- Business model 2026: free tier (desktop apps, 1 cloud model at a time); Pro $20/mo or $200/yr incl. $60 cloud usage credits; Max ($100 for $300 usage) — per-token cloud billing from 31 Aug 2026 — [ollama.com/pricing](https://ollama.com/pricing), [Tapbit](https://www.tapbit.com/en/learn/article/ollama-cloud-pricing-privacy-open-model-business-20260903), [usagepricing.com](https://www.usagepricing.com/blueprint/ollama) (secondary sources conflict; verify on pricing page)
- Runs on CPU only; 8 GB RAM usable; Phi-4 Mini Q4 at ~4–14 tok/s on 8 GB CPU-only (single source) — [webscraft](https://webscraft.org/blog/ollama-na-8-gb-ram-yaki-modeli-pratsyuyut-u-2026?lang=en), [popularai](https://www.popularai.org/p/best-cpu-only-local-llm-2026)

**LM Studio (Element Labs) — closed-source app, free**
- Free for work and personal use since 8 Jul 2025 (previously needed a commercial licence); plans to monetise via team/enterprise Hub organisations — [LM Studio blog](https://lmstudio.ai/blog/free-for-work), [Simon Willison](https://simonwillison.net/2025/Jul/8/lm-studio-is-free-for-use-at-work/)
- 0.4.0 (28 Jan 2026): `llmster` headless daemon, `lms` CLI, parallel requests, stateful `/v1/chat` REST API, permission keys controlling which clients may use which MCP tools — [LM Studio 0.4.0 blog](https://lmstudio.ai/blog/0.4.0), [docs: headless](https://lmstudio.ai/docs/advanced/headless), [AlternativeTo](https://alternativeto.net/news/2026/1/lm-studio-0-4-adds-parallel-model-requests-server-native-daemon-and-new-stateful-rest-api)
- MCP since 0.3.17; OAuth for MCP in 0.4.12; MTP speculative decoding 0.4.14; "LM Link" encrypted remote use of another machine's LM Studio — [insiderllm guide](https://insiderllm.com/guides/lm-studio-tips-tricks/) (secondary)

**Jan (Menlo Research / janhq) — open-source ChatGPT-style local app**
- Own small models: Jan-v1 4B (Qwen3-4B-thinking base, 91.1% SimpleQA, 2025); Jan-v2-VL 8B for long-horizon agentic automation (19 Jan 2026); Jan-v3-4B (2 Mar 2026); Jan-v3.5-4B maths (20 Mar 2026) — [jan.ai/research](https://www.jan.ai/research), [HF Jan-v1-4B](https://huggingface.co/janhq/Jan-v1-4B-GGUF)
- Jan v0.7.6 changelog (27 Jan 2026): unified UI and Anthropic API support — [Jan changelog](https://www.jan.ai/changelog/2026-01-27-jan-unified-ui-anthropic-api)
- Minimum 8 GB RAM listed — [popularai](https://www.popularai.org/p/best-cpu-only-local-llm-2026) (secondary)

**Open WebUI**
- Licence changed in v0.6.6 (19 Apr 2025): BSD-3 plus branding clause — deployments >50 users in a rolling 30 days may not remove "Open WebUI" branding without an enterprise licence; CLA for contributors — [Open WebUI licence](https://docs.openwebui.com/license/), [enterprise](https://docs.openwebui.com/enterprise), [wz-it](https://wz-it.com/en/blog/open-webui-license-branding-business/)
- Business model: enterprise licences (white-label, support) — [docs.openwebui.com/enterprise](https://docs.openwebui.com/enterprise)
- Traction: 124K+ stars and 282M+ downloads (2026, market map) — [respan.ai](https://respan.ai/market-map/open-webui); 149K stars (Aug 2026) — [ideaproof](https://ideaproof.io/open-source/project/open-webui)
- v0.12.0 (Oct 2026): realtime voice calls plus animated 3D avatars; v0.13.0 (4 Nov 2026): "computer workspace" for coding/collaboration; latest found v0.13.4 (19 Nov 2026); MCP via `mcpo` MCP-to-OpenAPI proxy — [Open WebUI blog v0.12.0](https://openwebui.com/blog/v0-12-0-a-voice-that-talks-back-and-a-face-to-go-with-it), [blog](https://openwebui.com/blog), [docs](https://docs.openwebui.com/llms-full.txt)

**LibreChat**
- Acquired by ClickHouse, 4 Nov 2025 (terms undisclosed); founder Danny Avila joined; folded into ClickHouse's open-source "Agentic Data Stack"; existing deployments unchanged — [Business Wire](https://www.businesswire.com/news/home/20251104505230/en/ClickHouse-Acquires-LibreChat-to-Democratize-AI-Driven-Analytics-Through-the-Open-Source-Agentic-Data-Stack), [ClickHouse blog](https://clickhouse.com/pt-BR/blog/clickhouse-acquires-librechat), [OpenSourceForU](https://www.opensourceforu.com/2025/11/clickhouse-acquires-librechat-to-democratise-ai-driven-data-access/)

**AnythingLLM (Mintplex Labs)**
- Desktop and Docker free; MIT; v1.20.0 (checked 23 Nov 2026); hosted cloud Basic $50/mo, Pro $99/mo, Enterprise custom; cloud needs your own LLM key — [markaicode pricing Nov 2026](https://markaicode.com/pricing/anythingllm-pricing/), [GitHub](https://github.com/mintplex-labs/anything-llm)
- One source says the desktop's stated minimum is 16 GB RAM / 8-core CPU (unverified on official site) — [markaicode](https://markaicode.com/pricing/anythingllm-pricing/)
- AMD lists it as a consumer ISV partner (Ryzen AI) — [AMD](https://www.amd.com/en/ecosystem/isv/consumer-partners/anythingllm.html)

**Cherry Studio (CherryHQ, China)**
- ~53.2K stars (1 Nov 2026) — [Star History](https://www.star-history.com/cherryhq/cherry-studio); 52.9K (22 Oct 2026) — [OpenSourceAlternatives](https://www.opensourcealternatives.to/item/cherry-studio)
- AGPL-3.0 community edition plus paid commercial licence for AGPL exemption; separate vendor "licence agreement" creates ambiguity — [GitHub](https://github.com/cherryhq/cherry-studio), [Cherry licence doc](https://docs.cherry-ai.com/en-us/contact-us/business-cooperation/cherry-studio-license-agreement)

**Msty / Msty Studio (indie, closed-source)**
- Personal use free ("Msty Studio Desktop Free"); paid Aurum $149/yr; Aurum Lifetime raised from $249 to $349 (Nov 2025); lifetime limited to 2 desktop devices — [Msty Black Friday notice](https://msty.ai/blog/2025-black-friday-price-increase), [Msty terms](https://msty.ai/terms), [Msty Studio free](https://msty.ai/blog/msty-studio-free), [pricing](https://msty.ai/pricing/)

**Goose (Block) — now Linux Foundation**
- Donated by Block to the Agentic AI Foundation (AAIF) under the Linux Foundation, announced 9 Dec 2025, alongside Anthropic's MCP and OpenAI's AGENTS.md; described as an open-source, local-first agent framework with MCP-based integrations; Platinum members (AWS, Anthropic, Block, Bloomberg, Cloudflare, Google, Microsoft, OpenAI) pay $350K each — [Linux Foundation press](https://linuxfoundation.org/press/linux-foundation-announces-the-formation-of-the-agentic-ai-foundation), [It's FOSS](https://itsfoss.com/news/agentic-ai-foundation-launch/), [diginomica](https://diginomica.com/anthropic-openai-and-block-donate-ai-agent-projects-new-linux-foundation-body)

**OpenHands (All Hands AI) — coding agent**
- $5M seed led by Menlo Ventures (Sep 2024) — [TheAIInsider](https://theaiinsider.tech/2024/09/08/all-hands-ai-announces-5m-to-advance-open-source-ai-agents-for-developers/) (older info); $18.8M Series A led by Madrona with Menlo, Obvious, Fujitsu Ventures (Nov 2025) — [Inshorts](https://inshorts.com/en/news/openhands-ai-raises--18-8-mn-to-advance-cloud-coding-agents-1763548232014); one tracker says total $23.8M — [Coverager](https://coverager.com/all-hands-ai-raises-5-million/)
- Business model: cloud coding agents on top of open core (per funding coverage).

**Open Interpreter**
- Cancelled 01 Light hardware, refunded pre-orders, pivoted to free iOS/Android 01 app (Sep 2024, older info) — [01-app repo](https://github.com/openinterpreter/01-app), [App Store](https://apps.apple.com/cd/app/01-light/id6601937732)
- Desktop app still "early access" — no 2025–2026 release found; ~63K stars (June 2026, aggregator) — [everydev](https://www.everydev.ai/developers/open-interpreter)

**Agent Zero (agent0ai)**
- Describes itself as an open agent framework with a Dockerised Linux desktop, browser with DOM annotation, live document cowork, projects, skills (SKILL.md standard replaced "Instruments" in v0.9.8), plugins, Telegram integration, and a bridge back to the host machine — [GitHub agent0ai/agent-zero](https://github.com/agent0ai/agent-zero), [v0.9.8 changelog](https://www.agent-zero.ai/p/docs/changelog/0.9.8/)
- Version numbering moved to v2.9 with an "Agent Editor" (community post) — [Skool](https://www.skool.com/agent-zero/agent-zero-v29-is-out-meet-the-agent-editor)

**Khoj**
- Hosted Khoj Cloud shut down 15 Apr 2026; self-hosted AGPL-3.0 continues, repo not archived — [Gappsy](https://gappsy.com/tools/khoj/), [promptquorum review](https://www.promptquorum.com/power-local-llm/khoj-ai-second-brain-review) (third-party; not confirmed on khoj.dev)

**Leon AI**
- MIT, self-hosted, no cloud product; 2.0 Developer Preview on `develop` branch (notice ~Mar 2026) rebuilds core around tools, context, layered memory and agentic execution; still mainly a spare-time project of Louis Grenard — [Leon README (develop)](https://raw.githubusercontent.com/leon-ai/leon/develop/README.md), [Road to 2.0](https://blog.getleon.ai/road-to-2-0/), [promptquorum](https://www.promptquorum.com/power-local-llm/leon-ai-review)

**hectorg2211/jarvis (Prometheus M10 reference)**
- Only the Actions page was indexed: ~279 stars, 105 forks; no README captured — [GitHub Actions page](https://github.com/hectorg2211/jarvis/actions). Many similar "Jarvis" repos exist (e.g. BenzoXdev/MyJarvis: local-first Windows voice assistant; AFIN7/jarvis: offline HUD assistant on Ollama llama3.2) — [MyJarvis](https://github.com/BenzoXdev/MyJarvis), [AFIN7/jarvis](https://github.com/AFIN7/jarvis)

**Raycast (indie paid, Mac → Windows)**
- Raised $30M (Sep 2024) to go to Windows and iOS; earlier $17.7M (Accel, Coatue) — [TechCrunch](https://techcrunch.com/2024/09/25/raycast-raises-30m-to-bring-its-mac-productivity-app-to-windows-and-ios) (older info; no 2026 round found)
- Windows public beta 20 Nov 2025; Raycast 2.0 out of beta 25 Aug 2026 — [Raycast changelog](https://www.raycast.com/changelog/windows%2F2-0)
- AI is Pro-only ($10/mo, $8 annual): AI Chat, agents, AI Commands, BYOK, local models; Pro+ and Max plans; usage-based AI Credits from Sep 2026 (Pro 750, Pro+ 4,500 credits/month) — [Raycast Pro](https://raycast.com/pro), [billing manual](https://manual.raycast.com/billing), [magica](https://magica.com/news/raycast-v2-byok-local-models-pro-only), [oflight](https://www.oflight.co.jp/en/columns/raycast-2-3-ai-agent-credits-windows-guide-2026)

### Inferences
- Prometheus's closest functional peers are OpenClaw, Hermes Agent and Agent Zero (always-on agent, skills, PC control, chat channels), not the chat front-ends.
- Prometheus's "repo → skill" (M4) sits in the exact category where OpenClaw's ClawHub got hit by hundreds of malicious skills; this is both a risk and a differentiator if Prometheus vets skills in code.

### Gaps
- Live GitHub star counts for Jan, AnythingLLM, LibreChat, Goose, OpenHands, Agent Zero, Leon, Khoj (GitHub API blocked; not found in searched sources).
- Goose's 2026 desktop-app features and OpenHands' 2026 product changes were not researched in depth.
- Msty's latest 2026 feature set; Cherry Studio's agent/MCP feature set (not fetched).
- Funding for Jan/Menlo Research, Mintplex Labs, Cherry Studio, Agent Zero: no sources found.

## Q2. How do the successful ones make money?

### Takeaway
Four models: (1) VC-funded open core + paid cloud inference (Ollama $88M, OpenHands ~$24M); (2) free app now,
enterprise later (LM Studio); (3) enterprise/white-label licences on an open repo (Open WebUI branding clause,
Cherry Studio AGPL dual-licence); (4) indie paid tiers/lifetime licences (Msty, Raycast). Foundations/acquisition
are the exit for others (OpenClaw Foundation, Goose → AAIF, LibreChat → ClickHouse). Hosted cloud for a small team
can fail (Khoj Cloud shut down).

### Cited Findings
- Ollama: cloud per-token plans (Pro $20/mo incl. $60 credits) on top of a free local runner — [ollama.com/pricing](https://ollama.com/pricing), [Tapbit](https://www.tapbit.com/en/learn/article/ollama-cloud-pricing-privacy-open-model-business-20260903)
- LM Studio: free for work "to get people in the door", enterprise Hub orgs later — [LM Studio blog](https://lmstudio.ai/blog/free-for-work), [r/LocalLLaMA](https://www.reddit.com/r/LocalLLaMA/comments/1lux0q2/lm_studio_is_now_free_for_use_at_work/)
- Open WebUI: enterprise licence for white-label/>50 users — [docs](https://docs.openwebui.com/enterprise)
- AnythingLLM: hosted cloud $50–$99/mo — [markaicode](https://markaicode.com/pricing/anythingllm-pricing/)
- Msty: Aurum $149/yr, Lifetime $349 — [Msty](https://msty.ai/blog/2025-black-friday-price-increase)
- Raycast: Pro $8–10/mo with AI credits — [Raycast billing](https://manual.raycast.com/billing)
- Khoj Cloud closed Apr 2026 — [Gappsy](https://gappsy.com/tools/khoj/)

### Inferences
- For a solo MIT project, donations/sponsorships and an optional paid convenience (hosted runner, signed installer, support) are realistic; paid AI credits require infrastructure a solo student can't run cheaply.

### Gaps
- Revenue figures for any of these companies were not found.

## Q3. What users praise and complain about

### Takeaway
Praise: easy local model setup (LM Studio/Ollama), privacy, "it really does things" (OpenClaw). Complaints
cluster on personal agents: token cost, unreliable memory/context compaction, breaking updates, hard setup, and
security of third-party skills.

### Cited Findings
- OpenClaw: r/LocalLLaMA thread "250K stars, the only reliable use case I've found is…" says memory is unreliable — [Reddit](https://www.reddit.com/r/LocalLLaMA/comments/1skce14/openclaw_has_250k_github_stars_the_only_reliable/) (snippet only; page not fetchable)
- OpenClaw token burn: context filled by workspace files, memory files, AGENTS.md, skills before the first message; heavy Opus spend — [DEV summary of r/openclaw](https://dev.to/lars_winstand/31-upvotes-later-this-ropenclaw-thread-exposed-the-real-problem-with-agent-tools-hlk)
- Breaking updates: 2026.4.26 update crashed the gateway; 2026.7.1 broke installs — [PiunikaWeb](https://piunikaweb.com/2026/04/29/openclaw-update-triggering-gateway-crashes-issues), [DEV](https://dev.to/lars_winstand/openclaw-202671-broke-installs-and-the-reddit-thread-was-way-more-useful-than-the-release-notes-2kmd)
- Setup cost: "spent more time setting it up than getting any real benefit" — [DEV](https://dev.to/lars_winstand/i-read-the-ropenclaw-thread-asking-if-anyone-has-a-fully-working-setup-and-the-answer-is-weirdly-25aa), [vibecoding.app](https://vibecoding.app/blog/why-i-stopped-using-openclaw)
- Hermes Agent self-improvement figures come from Nous itself and lack third-party reproduction — [DEV](https://dev.to/max_quimby/hermes-agent-is-self-improving-ai-a-real-category-56mj)
- Open WebUI licence change criticised for branding restrictions — [wz-it](https://wz-it.com/en/blog/open-webui-license-branding-business/)

### Inferences
- Several Reddit summaries come from blogs selling alternatives (Standard Compute); tone may be exaggerated.

### Gaps
- No direct Reddit/GitHub-issue reads (Reddit blocked for fetch). No sourced complaint data for Jan, AnythingLLM, Cherry Studio, Msty.

## Q4. Local/offline support on an 8 GB RAM, no-GPU laptop

### Takeaway
Ollama, LM Studio, Jan, AnythingLLM, Msty, Cherry Studio, Open WebUI (via Ollama), Leon and Agent Zero can use
local models; on 8 GB CPU-only only 3–4B models at small context are practical (Qwen3.5 4B, Phi-4-mini, Gemma 3 4B,
SmolLM3 3B, Llama 3.2 3B), at single-digit-to-low-teens tokens/s. OpenClaw/Hermes are cloud-model-first in practice.

### Cited Findings
- Qwen3.5 4B best first pick for CPU-only 8 GB (~3.4 GB footprint); stay at 3–4B; 4K–8K context — [popularai](https://www.popularai.org/p/best-cpu-only-local-llm-2026), [pinggy](https://pinggy.io/amp/blog/small_llms_that_fit_in_8gb_memory/), [Micro Center](https://www.microcenter.com/site/mc-news/article/best-local-llms-8gb-16gb-32gb-memory-guide.aspx)
- Ollama + Phi-4 Mini Q4: 4–14 tok/s on 8 GB CPU-only (single source) — [webscraft](https://webscraft.org/blog/ollama-na-8-gb-ram-yaki-modeli-pratsyuyut-u-2026?lang=en)
- Jan's own 4B models (Jan-v1/v3) are built for this size class — [jan.ai/research](https://www.jan.ai/research)
- AnythingLLM desktop minimum reportedly 16 GB RAM — [markaicode](https://markaicode.com/pricing/anythingllm-pricing/)

### Inferences
- Prometheus's "free/cheap cloud models first, user's own keys" approach is the right default for 8 GB; an optional small local model (via Ollama/LM Studio API) for offline/private tasks is the realistic add.

### Gaps
- No measured benchmarks for OpenClaw/Hermes with local 4B models.

## Q5. Acquisitions and funding (amounts)

### Takeaway
Ollama $88M total ($65M Series B, Jul 2026); OpenHands ~$24M ($18.8M Series A, Nov 2025); Raycast ~$48M total
(2024, older); LibreChat acquired by ClickHouse (Nov 2025, undisclosed); OpenClaw creator hired by OpenAI and
project moved to a 501(c)(3) foundation (Jul 2026); Goose donated to Linux Foundation AAIF (Dec 2025); Khoj Cloud closed.

### Cited Findings
- Ollama — [TechCrunch](https://techcrunch.com/2026/07/09/popular-open-source-ai-developer-tool-ollama-raises-65m-grows-to-nearly-9m-users/)
- OpenHands — [Inshorts](https://inshorts.com/en/news/openhands-ai-raises--18-8-mn-to-advance-cloud-coding-agents-1763548232014), [Coverager](https://coverager.com/all-hands-ai-raises-5-million/)
- Raycast — [TechCrunch 2024](https://techcrunch.com/2024/09/25/raycast-raises-30m-to-bring-its-mac-productivity-app-to-windows-and-ios)
- LibreChat — [Business Wire](https://www.businesswire.com/news/home/20251104505230/en/ClickHouse-Acquires-LibreChat-to-Democratize-AI-Driven-Analytics-Through-the-Open-Source-Agentic-Data-Stack)
- OpenClaw — [Tom's Hardware](https://www.tomshardware.com/tech-industry/openai-hires-genius-openclaw-creator-but-popular-ai-assistant-will-remain-open-source-sam-altman-says-creator-will-work-on-smart-agents-in-new-role), [The New Stack](https://thenewstack.io/openclaw-foundation-nonprofit-status/)
- Goose — [Linux Foundation](https://linuxfoundation.org/press/linux-foundation-announces-the-formation-of-the-agentic-ai-foundation)

### Gaps
- LM Studio (Element Labs), Jan/Menlo, Mintplex, Cherry, Nous Research funding not researched/found.

## Q6. Features they have that are NOT in Prometheus M0–M22, and where Prometheus could stand out

### Takeaway
Most competitor features map onto Prometheus's roadmap (memory, RAG, marketplace, voice, observability, sync).
The clearest gaps are: messaging-channel front-ends, MCP as a first-class standard, a local-model runner
integration, self-improving skill creation, sandboxed (Docker/VM) execution desktop, and avatar/realtime voice.

### Cited Findings (feature evidence)
- Chat through existing messaging apps (Discord, iMessage, Slack, Teams, Telegram) — OpenClaw [GitHub](https://github.com/openclaw/openclaw); Agent Zero Telegram [GitHub](https://github.com/agent0ai/agent-zero)
- MCP client support with per-client tool permissions and OAuth — LM Studio [0.4.0](https://lmstudio.ai/blog/0.4.0); Open WebUI `mcpo` [docs](https://docs.openwebui.com/llms-full.txt); Goose MCP-native [LF](https://linuxfoundation.org/press/linux-foundation-announces-the-formation-of-the-agentic-ai-foundation)
- Standard skill format (SKILL.md) and AGENTS.md — Agent Zero [changelog](https://www.agent-zero.ai/p/docs/changelog/0.9.8/); AGENTS.md in AAIF [LF](https://linuxfoundation.org/press/linux-foundation-announces-the-formation-of-the-agentic-ai-foundation)
- Auto-learn skills from completed tasks + persistent user model — Hermes [DEV](https://dev.to/_46ea277e677b888e0cd13/hermes-agent-v0110-how-a-self-improving-open-source-ai-agent-hit-105k-github-stars-in-7-weeks-112a)
- Agent persona files (SOUL.md) shareable as templates — [awesome-openclaw-agents](https://github.com/mergisi/awesome-openclaw-agents)
- Dockerised Linux desktop sandbox for the agent with host bridge; live document co-editing — Agent Zero [GitHub](https://github.com/agent0ai/agent-zero)
- Realtime voice calls with animated 3D avatar — Open WebUI [v0.12.0](https://openwebui.com/blog/v0-12-0-a-voice-that-talks-back-and-a-face-to-go-with-it)
- Remote use of another machine's model server over encrypted link (LM Link) — [insiderllm](https://insiderllm.com/guides/lm-studio-tips-tricks/)
- Own small fine-tuned agentic models (Jan-v1/v2-VL/v3) — [jan.ai/research](https://www.jan.ai/research)
- Malware scanning of marketplace skills (VirusTotal / ClawScan) — [The Hacker News](https://thehackernews.com/2026/02/openclaw-integrates-virustotal-scanning.html)
- Launcher-style global hotkey + AI commands on any selected text (Raycast) — [Raycast Pro](https://raycast.com/pro)

### Inferences — gaps vs Prometheus M0–M22 (judgement, based on the roadmap given in the brief)
1. **Messaging-channel gateway** (Telegram/Discord/WhatsApp/Slack) — not named in M0–M22 (M19 "integrations" is web research/data/finance). This is OpenClaw's main draw.
2. **MCP client/server as a first-class standard** — not named in the roadmap; Prometheus uses its own tool primitives. Supporting MCP would let it reuse thousands of existing servers and also expose Prometheus tools to other clients.
3. **Interop file standards** (SKILL.md, AGENTS.md) — Prometheus's repo-to-skill format is custom.
4. **Local model runner integration** (Ollama/LM Studio endpoint auto-detect, small 4B model for offline) — roadmap says "prefers free/cheap models", not explicit local inference.
5. **Self-improving skills** (auto-write a skill after a successful task) — not in roadmap (possibly overlaps M10 autonomy; would need scope check).
6. **Sandboxed VM/Docker desktop for risky tasks** — Prometheus has a runtime + cloud runner, but not an isolated GUI desktop.
7. **Realtime voice with avatar / launcher hotkey on selected text** — voice pipeline exists (M14-ish) but avatar and system-wide text actions are not named.
8. **Shareable persona/agent templates** — not named.

### Inferences — where Prometheus could stand out
- **Security in code, not prompts**: approval gates, safe-stop, path hardening, and a vetted repo-to-skill pipeline directly answer OpenClaw's biggest weakness (hundreds of malicious skills, exposed instances). A "skills are scanned + sandboxed + approval-gated" message is credible and timely.
- **Low-end Windows laptop first**: most competitors are Mac-first (Raycast, early Ollama app, OpenClaw's iMessage) or need 16 GB (AnythingLLM). Being tuned and tested for 8 GB no-GPU Windows is a real niche.
- **Bounded token cost**: OpenClaw users complain about huge token burn; Prometheus's free/cheap routing and budget caps can be a headline.
- **Student tools + phone control + PC control in one MIT app** — no single competitor found combines these.
- **Honest reliability** (evidence-based reports, tests on Windows CI) vs OpenClaw's breaking updates.

### Gaps
- Could not verify each competitor's exact Windows support level and installer quality.
- Mapping to M11–M22 is based only on the one-line roadmap descriptions in the brief.
