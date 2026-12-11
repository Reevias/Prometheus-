# Computer-use / phone agents, AI automation platforms, and skill/plugin ecosystems vs Prometheus (as of 11 Dec 2026)

Research note: Firecrawl ran out of credits partway through, and snorkel.ai could not be reached from this session (network block). Later findings come from WebSearch summaries, which are less precise than full page reads. Each claim below is tagged with its source. Anything I could not source is listed under Gaps.

## 1. How good are computer-use (PC) agents now, and what does that mean for Prometheus's PC/phone control?

### Takeaway
The top frontier models now score about 83–86% on OSWorld-Verified (361 tasks). That is above the 72.36% human baseline reported in the original paper, but every top score is self-reported on the vendor's own harness. On harder long-horizon tests (OSWorld 2.0) the best score is only about 44%. Windows-specific results lag well behind, and the newest Windows Agent Arena numbers I could find date from 2025. For Prometheus, the model choice matters far more than its own control loop. The cheap models it uses (no expensive models over $1 in / $4 out) are not the ones setting these records.

### Cited Findings
- OSWorld-Verified leaderboard (Steel.dev, checked Oct 2026, 23 systems): 1. Qwen3.8-Max 86.1% (Alibaba, self-reported, Aug 2026); 2. Claude Mythos Preview 85.4%; 3. Claude Mythos 5 85.0%; 4. Claude Fable 5 85.0%; 5. Claude Opus 4.8 83.4% — [Steel.dev OSWorld leaderboard](https://leaderboard.steel.dev/leaderboards/osworld/)
- Anthropic's scores use a "revised harness" (pass@1, 100 max steps, auto-thinking at max effort, 5-run average). Steel says the Opus 4.8 result is "not directly comparable to older entries" (zoom-tool fix, 128K tokens/turn). The harness code is listed as "uncertain" — [Steel.dev](https://leaderboard.steel.dev/leaderboards/osworld/)
- Price of the top models: Claude Mythos 5 / Fable 5 cost $10 in / $50 out per million tokens, Opus 4.8 $5 / $25, Mythos Preview $25 / $125 — [Steel.dev](https://leaderboard.steel.dev/leaderboards/osworld/). All of these are far above Prometheus's $1/$4 cap.
- BenchLM (8 Dec 2026) lists the same top three: Qwen3.8 Max 86.1%, Claude Fable 5 85%, Claude Mythos 5 85% — [BenchLM OSWorld-Verified](https://benchlm.ai/benchmarks/osworld-verified)
- Human baseline on OSWorld: 72.36%, as reported in the original paper — [Steel.dev](https://leaderboard.steel.dev/leaderboards/osworld/); [Reddit r/singularity](https://www.reddit.com/r/singularity/comments/1pm09s7/osworld_result_726_success_on_369_real_computer/)
- OSWorld 2.0 (108 long-horizon tasks): "Opus 5 leads at 44.3%" across 23 frontier agents — [Snorkel OSWorld 2.0 leaderboard](https://snorkel.ai/leaderboard/os-world-2-0/) (search snippet only; the page was blocked)
- Open agent framework: Simular's Agent S3 scored 69.9% on OSWorld (Oct 2025) and 72.6% with "Behavior Best-of-N"; without bBoN it scored 62.6% at 100 steps. Recommended setup: GPT-5 as the main model plus UI-TARS-1.5-7B for grounding (finding things on screen) — [Agent S README](https://raw.githubusercontent.com/simular-ai/Agent-S/main/README.md); [gui-agents on PyPI](https://pypi.org/project/gui-agents)
- UI-TARS-2 (ByteDance) technical report: "significant improvements over UI-TARS-1.5". A figure of about 53.1% on OSWorld appears in one chart but is unconfirmed — [arXiv 2509.02544](https://arxiv.org/pdf/2509.02544v1.pdf)
- Windows Agent Arena (Microsoft, 154 tasks): the original paper found the best agent at about 19.5% against 74.5% for humans — [OpenReview](https://openreview.net/forum?id=W9s817KqYf). Agents that use the Windows UIA accessibility tree beat agents that only use pixels/OCR, and Omniparser icon captioning helps — [WAA site](https://microsoft.github.io/WindowsAgentArena/)
- Microsoft UFO² ("Desktop AgentOS"): 27.9% on WAA and 28.6% on OSWorld-W with GPT-4o, against OpenAI Operator's 20.8% / 14.3%. Hybrid control detection (UIA plus vision) added up to 9.9 points. Using GUI and API together cut steps by 6.5–58.5% — [alphaXiv UFO2](https://www.alphaxiv.org/abs/2504.14603); [arXiv 2504.14603](https://arxiv.org/html/2504.14603v1). The repo now calls the project "UFO³: Weaving the Digital Agent Galaxy" — [GitHub microsoft/UFO](https://github.com/microsoft/ufo)
- Microsoft Copilot Studio "computer use" (preview) runs on websites and Windows desktop apps, either on a hosted browser, on Windows 365 for Agents Cloud PC pools, or on your own machine registered through Power Automate for desktop (v2.61.132.25266 or later). The models are OpenAI CUA or Anthropic Claude Sonnet 4.5. Governance features: an allowlist of sites/apps and secure credential storage (public preview, April 2026 deck). Still labelled preview — [MS Learn computer use](https://learn.microsoft.com/microsoft-copilot-studio/computer-use); [Configure where computer use runs](https://learn.microsoft.com/microsoft-copilot-studio/configure-where-computer-use-runs); [Copilot blog](https://www.microsoft.com/en-us/microsoft-copilot/blog/copilot-studio/computer-use-is-now-in-public-preview-in-microsoft-copilot-studio/); [MS 365 Community Conf 2026 deck](https://adoption.microsoft.com/files/microsoft-365-community-conference/2026/pdf/MS56%20-%20Supercharge%20Your%20Agents%20with%20Computer%20Use%20in%20Copilot%20Studio.pdf)

### Inferences
- The tested evidence (WAA, UFO²) says Prometheus's Windows PC control should read the UIA accessibility tree, use vision only as a fallback, and call APIs or the shell directly when it can. Pure screenshot-clicking with a cheap model will likely sit in the 20–60% range, not the 85% headline range.
- Because the record scores come from models costing $5–$25 per million input tokens, Prometheus's "free models first" rule means it can't match them. Its realistic edge is safety gates, local Windows control, and being free, not raw success rate.
- Microsoft now offers the "agent controls your own Windows PC" pattern to businesses (Copilot Studio + Power Automate desktop). Copilot Studio is aimed at businesses and still in preview, so it is not yet a free product for a student on a personal laptop.
- Headline scores are self-reported on each vendor's own harness, so reports should say "reported" and not treat the numbers as directly comparable.

### Gaps
- I could not get current numbers for OpenAI Operator / CUA / ChatGPT agent, Google Project Mariner, browser-use, or Skyvern (WebVoyager / Online-Mind2Web). The search credits ran out before I reached them.
- There is no 2026 Windows Agent Arena leaderboard. The newest Windows numbers I found are UFO² from 2025.
- I could not confirm UI-TARS-2's OSWorld score or its licence and weights.
- I found no detail on what Anthropic's "revised harness" changes. Only the system-card summary on Steel.dev was available.

## 2. Phone agents (mobile-mcp, AppAgent, Mobile-Agent, Droidrun, Gemini on Android, Apple)

### Takeaway
AndroidWorld, the standard phone benchmark, is effectively solved at the top: Droidrun reports 91.4%, and AGI Inc. reports 100%, both self-reported. Independent real-world tests are much lower (Droidrun 43% on 65 tasks). Google is building agent support into Android itself (AppFunctions plus a UI automation framework, beta on the Galaxy S26 and Pixel 10). That will compete directly with Prometheus's phone control on new phones.

### Cited Findings
- Droidrun: "91.4% success rate across 116 diverse tasks" on AndroidWorld (self-reported) — [Droidrun benchmark](https://droidrun.ai/benchmark/). It was 63.0% in June 2025 — [Droidrun blog](https://droidrun.ai/blog/)
- AGI Inc.'s AGI-0 scored "100% on AndroidWorld (116/116)", said to be listed on the official leaderboard — [theagi.company](https://theagi.company/glossary/androidworld)
- The best baseline in the original AndroidWorld paper was 30.6% — [arXiv 2405.14573](https://arxiv.org/html/2405.14573v3)
- An independent test of 65 real-world tasks found DroidRun at 43% success ($0.075 per successful task, 78 s on average) and Mobile-Agent at 29% ($0.025, 66 s) — [AIMultiple](https://aimultiple.com/mobile-ai-agent)
- Google's Android "intelligent OS" (Feb 2026): with AppFunctions, apps expose functions that Gemini can discover and run on the device. A separate UI automation framework lets agents run tasks in installed apps that have no integration, "with user transparency and control built in." Early preview on the Galaxy S26 and select Pixel 10: a long press of the power button hands a task to Gemini. It is a beta limited to curated food delivery, grocery and rideshare apps in the US and Korea. Users can watch a "live view" and take over at any time, and Gemini asks before sensitive steps such as purchases. Android 17 is set to broaden this — [Android Developers Blog](https://android-developers.googleblog.com/2026/02/the-intelligent-os-making-ai-agents.html); [Android Authority](https://www.androidauthority.com/gemini-galaxy-s26-pixel-10-control-other-apps-3643939/)
- Google's Computer Use model (developer preview) is "optimized for web browsers" but shows "strong promise for mobile UI control tasks" — [9to5Google](https://9to5google.com/2025/12/29/gemini-android-control/)
- Apple: Siri's ability to "take action in and across apps" depends on developers adopting App Intents. As of Feb 2026 it was still described as "anticipated" — [9to5Google](https://9to5google.com/2025/12/29/gemini-android-control/); [Android Authority](https://www.androidauthority.com/p-3643939)

### Inferences
- Prometheus's phone control (mobile-mcp plus its own app) is a working version of a pattern that Google is now building into the OS. Its edge is that it runs on older or non-flagship Android phones and on any app, with no curated list. That is a real niche for a student.
- Google's design choices are good patterns to copy into Prometheus's safety gates: a live view of the task, taking over by hand at any time, and confirming before purchases.
- Be wary of AndroidWorld numbers. The gap between 91% on the benchmark and 43% in an independent real-world test is the honest expectation.

### Gaps
- I could not research mobile-mcp (mobile-next) feature changes, AppAgent (Tencent), or Mobile-Agent-v3 versions and scores directly. The credits ran out.
- I could not confirm whether Apple's personalised Siri with in-app actions shipped by Dec 2026.
- I could not confirm whether the Gemini Android agent has expanded beyond the US/Korea beta.

## 3. Automation platforms with AI (Zapier, n8n, Make, IFTTT): pricing and features

### Takeaway
Zapier is the leader in connector count (9,000+ apps, 30,000+ actions, also exposed over MCP). n8n leads on flexible AI-agent workflows and is cheap when you host it yourself. Make moved to credit-based pricing. Prices conflict across third-party blogs, so check them on the official pricing pages before quoting.

### Cited Findings
- Zapier: "9,000+ app integrations" and "30,000+ actions available via MCP"; Zapier MCP lets any MCP client use these actions — [Zapier AI](https://www.zapier.com/ai); [Zapier MCP docs](https://docs.zapier.com/mcp/home). Older Zapier pages still say 8,000 — [Zapier MCP](https://zapier.com/de/mcp)
- Zapier Agents also connects to any MCP-capable AI tool ("Agents MCP") — [Zapier Agents MCP](https://zapier.com/mcp/agents). Zapier Agents launched in January 2025 per a third-party blog — [ClickUp blog](https://clickup.com/blog/hub/ai/solutions/zapier/)
- Billing models: Zapier charges per task (AI agent steps may use several tasks each); n8n charges per execution (no per-task pricing); Make uses credits — [dev.to comparison](https://dev.to/dr_hernani_costa/zapier-vs-make-n8n-lindy-2026-pricing-platform-guide-48co); [dev.to (solo devs)](https://dev.to/devtoolpicks/zapier-vs-make-vs-n8n-in-2026-the-honest-comparison-for-solo-developers-1b46)
- Reported prices (unverified, sources conflict): Zapier Starter $29.99/mo for 750 tasks, Professional $74.99/mo for 2,000 tasks, with the Agents free plan at 400 activities/mo. Make's single "Make Plan" costs about $9/mo for 5,000 credits, billed annually — [baeseokjae cost comparison](https://baeseokjae.github.io/posts/ai-workflow-automation-cost-comparison-2026/); [beginnersinai](https://beginnersinai.org/zapier-vs-make-vs-n8n/)
- Several comparisons rank n8n's AI agent tooling highest (LangChain-based agent and tool nodes, RAG). Self-hosting means maintenance work — [dev.to comparison](https://dev.to/jangwook_kim_e31e7291ad98/zapier-vs-make-vs-n8n-vs-lindy-ai-automation-platform-comparison-2026-419e); [agentpedia](https://agentpedia.codes/blog/n8n-vs-zapier-vs-make-ai-automation)

### Inferences
- Prometheus can't compete on connector count (Zapier has 9,000+). It doesn't need to: Zapier MCP and other MCP servers let an MCP client reach those apps. If Prometheus acts as a solid MCP client, it inherits a huge connector library, though Zapier's paid limits apply.
- What these platforms have that Prometheus's roadmap may underweight: a library of ready-made triggers (webhooks, "new email", "new row", "new file"), a visual flow history and run log per automation, and retry/error branches.

### Gaps
- I could not verify official 2026 prices on zapier.com/pricing, n8n.io/pricing or make.com/pricing. The figures above come from blogs and conflict.
- No data on n8n's integration count (commonly said to be 400+ core nodes, not verified here), Make's app count, or IFTTT's 2026 AI features and pricing.
- I did not find out whether any of them offer recording/replay of a user's demonstration (task mining). Power Automate desktop has a recorder, but I did not verify it in 2026 sources.

## 4. Skill/plugin ecosystems: standards, security/trust/signing, revenue share; is "repo-to-skill" unique?

### Takeaway
Two open standards dominate. **SKILL.md (Agent Skills, agentskills.io)** covers instructions plus scripts and is supported by 40+ agent tools, including OpenAI Codex/ChatGPT, Gemini CLI, GitHub Copilot and Cursor. **MCP plus the official MCP Registry (server.json)** covers tools and services. Prometheus's M15 marketplace should read and write both. Marketplace security is weak across the industry: malicious skills were found at scale, scanners disagree and can be bypassed, and signing is "proposed, not yet implemented." Prometheus's existing check, sandbox and human-approval pipeline is therefore a real strength. "Repo-to-skill" is **not unique**: at least five community tools convert a GitHub repo into a SKILL.md. None I found combines a security check, a sandbox test and human approval the way Prometheus does.

### Cited Findings
**SKILL.md standard**
- Anthropic released Agent Skills as an open standard on 18 Dec 2025 at agentskills.io, with the spec and a validator on GitHub (Apache 2.0). A skill is a folder whose `SKILL.md` has YAML frontmatter (`name`, `description`) plus Markdown instructions. It can bundle scripts, references and assets, and agents load it on demand — [agentskills.io](https://agentskills.io/home); [memoryplugin blog](https://blog.memoryplugin.com/what-are-agent-skills/); [Shiplight](https://www.shiplight.ai/blog/agent-skills)
- 40+ tools support it, including Claude Code and the Claude apps/API, OpenAI Codex and ChatGPT, Cursor, Gemini CLI, GitHub Copilot, VS Code, JetBrains Junie, Goose, Kiro and Roo Code — [Shiplight](https://www.shiplight.ai/blog/agent-skills); [inference.sh](https://inference.sh/blog/skills/agent-skills-overview)
- Shared paths: `~/.agents/skills/` (user) and `.agents/skills/` (project) in the open standard and Gemini CLI. Vendors add their own extensions as extra files, for example `openai.yaml` for Codex only, which other agents ignore — [lucsegbedzi.dev](https://www.lucsegbedzi.dev/articles/agent-skills)

**MCP Registry**
- The official registry (registry.modelcontextprotocol.io) authenticates namespaces. Names use reverse DNS (`io.github.user/server` or `com.example/server`), tied to a verified GitHub account or domain (DNS verification). The registry hosts metadata only and leaves code security scanning to "the broader ecosystem" — [MCP Registry About](https://modelcontextprotocol.io/registry/about)
- `server.json` needs `name` (reverse-DNS, exactly one slash), `description` (100 characters or less) and a `version` that is unique for each publish, plus either `packages` (npm, PyPI, NuGet, OCI…) or `remotes` (hosted) — [Composio guide](https://composio.dev/content/how-to-publish-mcp-server)
- Package ownership check: the npm `mcpName` field, or a string in the PyPI README, must match the server.json name — [MCP package types](https://modelcontextprotocol.io/registry/package-types)
- The registry went live on 8 Sept 2025 — [antikythera.co.za](https://www.antikythera.co.za/blog/mcp-registry-ga-namespace-verification-scanning)

**Security and trust state of marketplaces**
- Snyk's "ToxicSkills" audit of 3,984 skills (ClawHub, the OpenClaw marketplace) found 76 confirmed malicious payloads: credential theft, backdoors and data exfiltration. Publishing needed only a SKILL.md and a GitHub account about a week old, with no code signing, no review and no sandbox by default — [Snyk ToxicSkills](https://snyk.io/blog/toxicskills-malicious-ai-agent-skills-clawhub/)
- ClawHub added VirusTotal scanning after the attacks — [The Hacker News](https://thehackernews.com/2026/02/openclaw-integrates-virustotal-scanning.html?m=1). Unit 42 still found persistent, evasive malicious skills from Feb to May 2026 — [Unit 42](https://unit42.paloaltonetworks.com/?p=182742)
- Skills.sh relies on three outside scanners (Gen Agent Trust Hub, Socket, Snyk). Trail of Bits bypassed ClawHub's detector, Cisco's skill scanner, and all three skills.sh scanners — [Trail of Bits, 3 Jun 2026](https://blog.trailofbits.com/2026/06/03/the-sorry-state-of-skill-distribution/)
- Scanners disagree: suspicious-skill rates of 46.8% (ClawHub), 23% (skills.sh) and 6% (SkillsDirectory) in one study, and a 10x difference across 5 scanners on 238,180 skills in another. Skill signing is "proposed, not yet implemented" — [arXiv 2606.01494](https://arxiv.org/html/2606.01494); [arXiv 2603.16572](https://arxiv.org/html/2603.16572v1); [arXiv 2605.28588](https://arxiv.org/html/2605.28588)

**OpenAI app directory (revenue model)**
- OpenAI opened ChatGPT app submissions on 17 Dec 2025. Apps are reviewed, listed in an in-ChatGPT directory, and popular ones may be featured or recommended. Only one version of an app can be under review at a time — [OpenAI](https://openai.com/index/developers-can-now-submit-apps-to-chatgpt/)
- Monetization at launch: no selling of digital goods or subscriptions inside the app. Developers could only link out to their own site or app. OpenAI pointed to the Agentic Commerce Protocol (instant checkout) as a future option — [OpenAI community forum](https://community.openai.com/t/chatgpt-app-monetization-apps-sdk/1372343.md); [VentureBeat](https://venturebeat.com/technology/openai-now-accepting-chatgpt-app-submissions-from-third-party-devs-launches); [Dataconomy](https://dataconomy.com/?p=85270)

**Repo-to-skill: other tools that do it**
- `repo2skill` (npm CLI and a separate zhangyanxs project): repo URL → skill folder with SKILL.md and reference files — [Socket npm repo2skill](https://socket.dev/npm/package/repo2skill); [zhangyanxs README](https://cdn.jsdelivr.net/gh/zhangyanxs/repo2skill@main/README.md); [LobeHub](https://lobehub.com/skills/zhangyanxs-repo2skill-repo2skill)
- `github-to-skills` (khazix-skills): fetches the README and latest commit hash, writes SKILL.md plus wrapper scripts, and records the source URL and commit hash in the frontmatter so the skill can be updated later — [skills.sh](https://skills.sh/kkkkhazix/khazix-skills/github-to-skills); [playbooks.com](https://playbooks.com/skills/kkkkhazix/khazix-skills/github-to-skills)
- `repo-to-skill` (sharedcontext.ai), described as generating a "tested and evaluated skill" — [sharedcontext.ai](https://sharedcontext.ai/skills/external/shuyhere/repo-to-skill); `github-to-skill` on Smithery — [Smithery](https://smithery.ai/skills/adongwanai/github-to-skill); a paid Apify actor "Repo to Claude Skill Converter" (SKILL.md + install.sh + README zip) — [Apify](https://apify.com/ianymu/repo-to-claude-skill-converter); a "skills-evaluator" variant — [playbooks.com](https://playbooks.com/skills/ontos-ai/skills-evaluator/github-to-skills)

### Inferences
- **What M15 should follow:** (1) Store and export skills as Agent Skills folders (`SKILL.md` plus scripts/references), so any Prometheus skill also works in Claude Code, Codex and Gemini CLI, and the other way round. Keep Prometheus-only data (risk rating, permissions, sandbox result, approval record) in a side file, the way Codex uses `openai.yaml`. (2) Install tools as MCP servers using the official Registry's `server.json`, and trust a server's name only with its reverse-DNS namespace check. (3) Record the source commit hash, as github-to-skills does, so updates are detected and re-checked.
- **Uniqueness:** turning a repo into a skill is now a common community skill, so it is not unique. What sets Prometheus apart is the full gated pipeline: security check → proposal → sandbox test → human approval, plus a separate repo hub. The industry evidence (malicious skills, bypassable scanners, no signing) shows this is the part that matters. Prometheus should pitch it as "safe repo-to-skill" and not as "repo-to-skill." It should also not rely on any one scanner (Trail of Bits beat them all). Sandboxing and approval are the main defence.
- **Revenue share:** OpenAI's directory did not allow in-app sales at launch, and the skill marketplaces are free. No standard revenue-share model exists yet. For a solo student project, a free, curated, locally verified marketplace fits the market.

### Gaps
- I could not verify how Smithery itself scans or verifies servers, LangChain Hub's 2026 state, or Anthropic's plugin marketplace trust rules. The searches did not cover them.
- I found no source for a revenue-share percentage on any agent skill/plugin marketplace, and no update on whether ChatGPT apps can sell inside the app as of Dec 2026.
- No source compares the repo-to-skill tools' quality, or says whether any of them run a sandbox test.

## 5. Features competitors have that may be missing from Prometheus's roadmap (to check against PLAN M11–M22; scope freeze applies, so these would go in docs/ideas-after-m10.md)

### Takeaway
Gaps worth noting: a big connector and trigger library through MCP (Zapier MCP); an allowlist of apps/sites the PC agent may touch, plus stored credentials (Copilot Studio); a live view and hand-back control for phone tasks (Gemini Android); app-exposed functions on Android (AppFunctions); recording the source commit for skill updates; and best-of-N retries for hard computer tasks (Agent S3).

### Cited Findings
- Connector and action library over MCP: 9,000+ apps, 30,000+ actions — [Zapier MCP docs](https://docs.zapier.com/mcp/home)
- Allowlist of allowed websites/desktop apps for computer use, plus secure credential storage; computer use running on cloud PCs (Windows 365 for Agents) — [MS 365 Community Conf deck](https://adoption.microsoft.com/files/microsoft-365-community-conference/2026/pdf/MS56%20-%20Supercharge%20Your%20Agents%20with%20Computer%20Use%20in%20Copilot%20Studio.pdf); [MS Learn](https://learn.microsoft.com/microsoft-copilot-studio/configure-where-computer-use-runs)
- Live view of the task, manual takeover, confirmation before purchases; app-declared functions (AppFunctions) that are safer than clicking — [Android Developers Blog](https://android-developers.googleblog.com/2026/02/the-intelligent-os-making-ai-agents.html)
- Best-of-N attempts raised Agent S3 from 62.6% to 72.6% on OSWorld — [Agent S README](https://raw.githubusercontent.com/simular-ai/Agent-S/main/README.md)
- Skill provenance (source URL and commit hash in the frontmatter) — [skills.sh github-to-skills](https://skills.sh/kkkkhazix/khazix-skills/github-to-skills)

### Inferences
- Best-of-N costs several times more model calls. On Prometheus's free/cheap model budget it is only worth it for short, important tasks.
- Accessibility-tree-first control (UIA) and GUI+API hybrid control are the most proven ways to raise Windows success (UFO²). They are improvements to existing PC control, not new features, so they may fit the scope freeze as quality work.

### Gaps
- I could not confirm which of these are already in Prometheus's M11–M22 plan. That needs checking against docs/PLAN.md by the report writer.
- I could not research recording and replaying user demonstrations (Power Automate desktop recorder, UFO's demonstration learning, Simular) or scheduled agents in ChatGPT, Claude or Gemini (for example ChatGPT Tasks or scheduled agent runs), because the search budget ran out.
