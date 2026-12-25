"""Builds every service once and wires them together."""
from __future__ import annotations

import dataclasses
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import prometheus
from prometheus.actions.atomic_fs import AtomicFiles
from prometheus.actions.files import FileActions
from prometheus.actions.journal import Journal
from prometheus.actions.terminal import AsyncTerminal
from prometheus.agents import REGISTRY
from prometheus.agents.base import AgentContext
from prometheus.agents.antigravity import AntigravityRunner
from prometheus.agents.github import GitHubAgent, github_action_handler
from prometheus.agents.opener import open_link_handler, open_local_handler
from prometheus.agents.system import laptop_action_handler, wifi_password_handler
from prometheus.laptop import Laptop, sweep_wifi_profiles
from prometheus.agents.repo_scout import clone_handler
from prometheus.config import Settings, data_dir, save_settings
from prometheus.memory.store import Store
from prometheus.models.base import Provider
from prometheus.models.router import ModelRouter, build_router
from prometheus.orchestrator.planner import Orchestrator, TaskOutcome
from prometheus.safety.approvals import Approvals
from prometheus.safety.budget import Budget
from prometheus.safety.killswitch import KillSwitch
from prometheus.safety.paths import PathPolicy
from prometheus.safety.permissions import Permissions
from prometheus.selfedit.patcher import Patcher
from prometheus.selfedit.prompts import PromptStore
from prometheus.skillbook import SkillBook

PACKAGE_DIR = Path(prometheus.__file__).resolve().parent
CODE_DIR = PACKAGE_DIR.parent


@dataclass
class Services:
    settings: Settings
    home: Path
    store: Store
    policy: PathPolicy
    journal: Journal
    files: FileActions
    permissions: Permissions
    approvals: Approvals
    budget: Budget
    killswitch: KillSwitch
    router: ModelRouter
    orchestrator: Orchestrator
    patcher: Patcher
    prompts: PromptStore
    skills: SkillBook = None
    running: dict = dataclasses.field(default_factory=dict)
    archive: object = None
    voice: object = None
    updater: object = None
    daily: object = None
    reminders: object = None
    watchers: object = None
    helper: object = None
    briefing: object = None
    file_index: object = None
    clips: object = None
    sync: object = None
    laptop_jobs: object = None
    phone_waiter: object = None
    resumer: object = None
    focus: object = None
    photos: object = None
    laptop: object = None
    browser: object = None
    notifier: object = None          # shows a Windows notification (None when not on Windows)
    atomic_files: AtomicFiles | None = None
    terminal: AsyncTerminal | None = None
    jobs: object = None
    job_runner: object = None
    graphs: object = None            # task graphs (M5 5.2)
    remote: object = None            # control from the phone (M6 6.4b)
    runtime: object = None           # the runtimes every job starts through (M6 6.1)
    grants: object = None            # signed grants for pre-approved automations (M10 10.1)

    def notify(self, kind: str, text: str) -> bool:
        """A Windows notification, if the owner wants this kind (Settings → Notifications). Every notification is
        also kept for the bell in the app (the last 20)."""
        try:
            if self.store is not None:
                kept = self.store.kv_get("notifications", [])
                kept = (kept if isinstance(kept, list) else [])[-19:]
                kept.append({"kind": kind, "text": str(text)[:300], "at": time.time(), "read": False})
                self.store.kv_set("notifications", kept)
        except Exception:
            pass
        if self.focus is not None and kind != "reminder" and self.focus.hold(text):
            return False                       # focus mode: kept for the summary at the end
        wanted = {"task": "notify_tasks", "waiting": "notify_waiting", "briefing": "notify_briefing",
                  "repo": "notify_repo", "update": "notify_updates"}.get(kind)
        if wanted and not getattr(self.settings, wanted, True):
            return False
        if self.notifier is None:
            return False
        try:
            self.notifier(text)
            return True
        except Exception:
            return False

    def start_rewrite(self, chat_id: int, message_id: int, note: str = "") -> threading.Thread:
        """Rewrite an answer the owner marked 'could be better', in the background."""
        from prometheus.learning import rewrite

        def work():
            try:
                self.running[chat_id] = True
                rewrite(self, message_id, note)
            except Exception as e:      # no model right now: say so in the chat
                self.store.add_message(chat_id, "assistant", f"I couldn't rewrite that just now ({e}).", "rewrite")
            finally:
                self.running.pop(chat_id, None)

        from prometheus.runtime import start_job, thread_of

        job = start_job("rewrite", f"Rewrite message {message_id}", work, name="prometheus-rewrite")
        thread = thread_of(job)
        return thread

    def _task_slot(self, chat_id: int | None) -> bool:
        """Wait for a free chat-task slot (2, 3 with roomy RAM, 1 when low; laptop check, 25 Nov). False when the
        owner stopped this chat or everything while it waited."""
        from prometheus.jobs import limits
        from prometheus.jobs.runner import current_job_id, report_progress

        def give_up() -> bool:
            return self.killswitch.is_set or (chat_id is not None and chat_id in self.orchestrator.stopping)

        ok = limits.wait_for_slot(limits.task_slots(), give_up, lambda: report_progress("Waiting for a free slot"))
        if ok and current_job_id() is not None:
            report_progress("")
        return ok

    def start_task(self, chat_id: int, text: str, read_only: bool = False, typed: bool = False, origin: str = "",
                   grant=None) -> threading.Thread:
        """Run a task in the background so the browser can keep polling. read_only: only reading steps run.
        typed: the owner typed this request themselves (only then are remembered "always" rules used: M7 A14).
        origin: who started it ("chat", "voice", "automation", "goal", "phone", "cloud", "watcher", "job"; M10).
        grant: the GrantContext of a pre-approved automation (M10 10.1): the task may only do what it covers, and uses
        free or local AI only."""
        def work():
            import contextlib

            from prometheus.jobs import limits
            from prometheus.safety import grants as _grants
            from prometheus.safety.approvals import OWNER_TYPED

            OWNER_TYPED.set(bool(typed))
            _grants.ORIGIN.set(origin or ("chat" if typed else "task"))
            _grants.GRANT.set(grant)

            started, outcome = time.monotonic(), None
            self.running[chat_id] = True
            if not self._task_slot(chat_id):
                self.running.pop(chat_id, None)
                return
            try:
                free = (self.orchestrator.router.free_only() if grant is not None and hasattr(self.orchestrator.router, "free_only")
                        else contextlib.nullcontext())
                with free:                      # a pre-approved automation never spends money
                    outcome = (self.orchestrator.run(chat_id, text, read_only=True) if read_only
                               else self.orchestrator.run(chat_id, text))
            finally:
                limits.task_slots().release()
                self.running.pop(chat_id, None)
            if outcome is not None:
                self.after_task(outcome, text, time.monotonic() - started)
                if grant is not None:
                    try:
                        self.store.audit("automation", "finished", {"rule": grant.rule_id, "grant": grant.grant_id,
                                                                    "task": getattr(outcome, "task_id", 0),
                                                                    "status": getattr(outcome, "status", ""),
                                                                    "answer": str(getattr(outcome, "answer", ""))[:300]})
                    except Exception:
                        pass
                    helper = getattr(self, "helper", None)
                    if helper is not None and helper.active():        # a finished or failed granted run is worth a notice
                        ok = getattr(outcome, "status", "") == "done"
                        line = f"Your automation “{grant.name or 'automation'}” " + ("finished." if ok else "couldn't finish.")
                        if helper.offer("automation", line, 4 if ok else 7) == "send":
                            self.notify("task", line)

        from prometheus.runtime import start_job, thread_of

        job = start_job("task", f"Task in chat {chat_id}: {text[:50]}", work, name=f"prometheus-task-{chat_id}",
                        payload={"chat_id": chat_id, "text": text, "read_only": bool(read_only)})
        thread = thread_of(job)
        return thread

    def resume_task(self, task_id: int) -> threading.Thread:
        """Carry on a task the owner paused, from the step it stopped at (Tasks page: Carry on)."""
        t = self.store.task(task_id) or {}
        chat_id = t.get("chat_id")
        if chat_id is not None:
            self.running[chat_id] = True      # taken now, so a second Carry on can't run the same steps twice

        def work():
            from prometheus.jobs import limits

            started, outcome = time.monotonic(), None
            if not self._task_slot(chat_id):
                if chat_id is not None:
                    self.running.pop(chat_id, None)
                return
            try:
                outcome = self.orchestrator.resume_paused(task_id)
            finally:
                limits.task_slots().release()
                if chat_id is not None:
                    self.running.pop(chat_id, None)
            if outcome is not None:
                self.after_task(outcome, t.get("text") or "", time.monotonic() - started)

        from prometheus.runtime import start_job, thread_of

        job = start_job("task_resume", f"Resume task {task_id}", work, name=f"prometheus-resume-{task_id}")
        thread = thread_of(job)
        return thread


LONG_TASK = 30          # seconds: a task that took longer gets a "done" notification


def _after_task(self, outcome, text: str, took: float) -> None:
    short = " ".join(text.split())[:70]
    try:
        from prometheus.phone_wait import WAIT_TEXT

        # waiting for the phone is not waiting for a yes (M3 review)
        waiting = any(s.status == "waiting_approval" and not (s.result or "").startswith(WAIT_TEXT)
                      for s in self.store.steps(outcome.task_id))
    except Exception:
        waiting = False
    if waiting:
        self.notify("waiting", f"Waiting for your yes: {short}")
    elif took >= LONG_TASK and outcome.status in ("done", "failed"):
        self.notify("task", ("Done: " if outcome.status == "done" else "Couldn't finish: ") + short)


Services.after_task = _after_task


def make_loop(orchestrator, settings):
    """The step-by-step loop, except on the cloud copy: there a long job that needs the laptop must wait for the
    laptop (the plan's hand-off), never run its laptop tools on the server (M3 review)."""
    if getattr(settings, "role", "laptop") == "cloud":
        return None
    from prometheus.orchestrator.loop import ThinkActLoop

    return ThinkActLoop(orchestrator)


def _apply_cards(router, settings) -> None:
    """Model cards (M3.4) and the "cheap paid AI for heavy jobs" switch."""
    from prometheus.config import data_dir
    from prometheus.features import on
    from prometheus.models.cards import load_cards

    router.cards, router.cards_note = load_cards(data_dir())
    router.paid_heavy = on(settings, "paid_heavy")
    # the owner's own picks in Settings stay first; cards only fill in after them (M3 review)
    from prometheus.models.router import CODE_BRAINS, RESEARCH_BRAINS

    pinned = {}
    brain = getattr(settings, "research_brain", "auto")
    if RESEARCH_BRAINS.get(brain):
        pinned["research"] = RESEARCH_BRAINS[brain]
    elif getattr(settings, "openrouter_fast_model", ""):
        pinned["research"] = f"openrouter:{settings.openrouter_fast_model}"
    code = getattr(settings, "code_brain", "auto")
    router.cards_off = {"code"} if code == "off" else set()
    if code not in ("auto", "off") and code:
        pinned["code"] = CODE_BRAINS.get(code, code)
    router.pinned = pinned


def apply_settings(services: "Services") -> None:
    """Make changed models, providers and the budget cap take effect without a restart."""
    from prometheus.models.router import build_routes

    s, router = services.settings, services.router
    services.budget.cap_usd = s.budget_usd
    from prometheus.agents.email_agent import EmailAgent

    EmailAgent.private_outputs = not s.email_cloud_ok
    services.orchestrator.step_tries = max(1, min(int(s.step_tries), 6))
    services.orchestrator.task_budget = max(0.01, min(float(s.task_budget_usd), 10.0))
    router.head = s.head_model
    router.paid_needs_yes = bool(getattr(s, "paid_needs_yes", True))
    _apply_cards(router, s)
    services.policy.extra_roots = usable_extra_folders(s, services.home)
    for name, model in (("openrouter", s.openrouter_model), ("anthropic", s.anthropic_model),
                        ("ollama", s.ollama_model)):
        provider = router.providers.get(name)
        if provider is not None and hasattr(provider, "model") and model:
            provider.model = model
    from prometheus.models.router import provider_on

    for name, provider in router.providers.items():
        if hasattr(provider, "enabled") and hasattr(provider, "info"):
            provider.enabled = provider_on(provider.info, s)
            provider.billing_enabled = not provider.info.keyless and name in s.billed_providers
            if s.provider_models.get(name):
                provider.model = s.provider_models[name]
    for purpose, entries in build_routes(s).items():
        if purpose != "private" and any(e.split(":")[0] in router.providers for e in entries):
            router.routes[purpose] = entries


def usable_extra_folders(settings: Settings, home: Path) -> list[Path]:
    """The extra places from Settings that are still safe to use (checked again at every start)."""
    from prometheus.safety.paths import extra_root_problem

    return [Path(f).resolve() for f in settings.extra_folders if not extra_root_problem(f, home)]


def build_services(settings: Settings, providers: dict[str, Provider] | None = None,
                   home: Path | None = None) -> Services:
    data = data_dir()
    home = Path(home or Path.home())
    store = Store(data / "memory.db")
    store.prune_audit()                 # the record is kept for 90 days (M7 7.3)
    # keys still in .env (a new install, an update, a restored backup) move into Windows Credential Manager once;
    # the function itself does nothing on the cloud copy, without Credential Manager, or under tests (review Q1)
    from prometheus import config as _config
    from prometheus.config import migrate_env_to_keystore

    # every save or delete of a key is recorded by name only (review Q3)
    _config.KEY_RECORDER = lambda action, name: store.audit("user", action, {"key": str(name)})

    try:
        keys_moved = migrate_env_to_keystore()
    except Exception:                    # noqa: BLE001 - a failed move leaves the keys where they were
        keys_moved = {}
    try:                                 # the webhook token joins the keys (review R-19)
        _config.move_webhook_token(settings)
    except Exception:                    # noqa: BLE001 - it keeps working from settings.json until the next start
        pass
    failed_keys = sorted(f.get("name", "") for f in keys_moved.get("failed") or [])
    if failed_keys == (store.kv_get("keys_failed_to_move") or []) and not keys_moved.get("moved"):
        keys_moved = {}                  # the same keys failed last start too: said once, not on every start (Q36)
    store.kv_set("keys_failed_to_move", failed_keys)
    if keys_moved.get("moved") or keys_moved.get("failed"):
        store.audit("system", "keys_moved", {"moved": list(keys_moved.get("moved") or []), "failed": failed_keys})
    store.mark_interrupted()
    from prometheus.jobs.store import JobStore

    job_store = JobStore(store)
    job_store.recover_after_restart()       # before anything of this run starts a job (M5 review R1)
    from prometheus.jobs.graph import recover_graphs

    recover_graphs(job_store)               # graphs that can't carry on in a new run are closed with a reason
    job_store.prune_finished(days=30)       # finished jobs older than a month are tidied away (M5 audit F6)
    from prometheus.jobs import limits as job_limits

    try:
        job_limits.end_leftovers(job_store)     # programs of child agents left by a crash (same program only)
    except Exception:                           # noqa: BLE001 - starting Prometheus matters more
        import logging

        logging.getLogger(__name__).exception("Couldn't end programs left over from the last run")
    from prometheus.runtime import setup_local

    runtimes = setup_local(job_store)       # M6 6.1: every job starts through the runtime (the laptop by default)
    job_runner = runtimes.local.runner
    if providers is None and settings.embed_model:
        from prometheus.models.fastembed_embedder import pick

        # a built-in fastembed model ("fastembed:<name>", M8) or a local Ollama one; never anything off the laptop
        store.embedder = pick(settings.embed_model, settings.ollama_url)
    sweep_wifi_profiles()
    from prometheus.memory.archive import ChatArchive, default_folder

    memory_folder = Path(settings.memory_folder).expanduser() if settings.memory_folder else default_folder(home)
    archive = ChatArchive(store, memory_folder)
    from prometheus.features import memory_collects

    archive.allowed = lambda chat_id: memory_collects(settings, chat_id)      # replaced below by the live settings
    archive.left_out = lambda chat_id: chat_id in (settings.memory_off_chats or [])
    store.listeners.append(archive.sync)
    from prometheus.runtime import start_job

    start_job("archive_sync", "Sync chat archives", archive.sync_all, name="prometheus-archive-sync")   # file away chats from older versions
    policy = PathPolicy(home=home, data_dir=data, code_dir=CODE_DIR, protected=(memory_folder,),
                        extra_roots=usable_extra_folders(settings, home))
    journal = Journal(data / "journals")
    files = FileActions(policy, journal)
    permissions = Permissions({name: cls.tools for name, cls in REGISTRY.items()})
    killswitch = KillSwitch()
    files.killswitch = killswitch          # approved bulk file jobs stop at STOP ALL (M7 F13)
    approvals = Approvals(store, killswitch)
    budget = Budget(store, settings.budget_usd)
    if providers is None:
        router = build_router(settings, budget, killswitch)
    else:
        router = ModelRouter(providers, settings.routes, budget, killswitch)
    router.head = settings.head_model
    router.paid_needs_yes = bool(getattr(settings, "paid_needs_yes", True))
    _apply_cards(router, settings)
    prompts = PromptStore(data / "prompts")
    patcher = Patcher(PACKAGE_DIR, approvals, data / "backups")
    approvals.register("apply_patch", patcher.apply)
    from prometheus.agents.base import GRANT_KIND as _GRANT_KIND
    approvals.register(_GRANT_KIND, lambda payload: "Allowed once. Ask again and it will run.")   # a yes from before a restart (M7 audit)
    from prometheus.agents.files import recycle_handler

    approvals.register("recycle_files", lambda payload: recycle_handler(payload, policy, files))
    from prometheus.agents.files import copy_move_handler

    approvals.register("copy_move_runnable", lambda payload: copy_move_handler(payload, policy, files))
    approvals.register("clone_repo", lambda payload: clone_handler(payload, data / "quarantine"))
    approvals.register("open_link", open_link_handler)
    approvals.register("open_local", lambda payload: open_local_handler(payload, policy))
    def _too_expensive(provider: str, model: str) -> str:
        """The owner's line, in code (M7 F30): no model over $1 in or $4 out per million tokens."""
        from prometheus.models.cards import CHEAP_IN, CHEAP_OUT, load_cards

        price = None
        if provider == "anthropic":
            from prometheus.models.anthropic_provider import PRICES

            price = PRICES.get(model, PRICES["claude-opus-5-5"])      # an unknown one is billed as the dearest
        elif provider == "openrouter":
            card = next((c for c in load_cards(data)[0] if c.entry == f"openrouter:{model}"), None)
            if card is not None and card.price_in is not None and card.price_out is not None:
                price = (card.price_in, card.price_out)
        if price and (price[0] > CHEAP_IN or price[1] > CHEAP_OUT):
            return (f"Not switched: {model} costs ${price[0]:g} in / ${price[1]:g} out per million tokens, over the "
                    f"${CHEAP_IN:g} / ${CHEAP_OUT:g} line.")
        return ""

    def set_model(payload: dict) -> str:
        provider, model = str(payload["provider"]), str(payload["model"])
        field = {"openrouter": "openrouter_model", "anthropic": "anthropic_model", "ollama": "ollama_model"}[provider]
        too_dear = _too_expensive(provider, model)
        if too_dear:
            return too_dear
        from prometheus import undo

        undo.record(store, "setting", f"switching {provider} to {model}",
                    {"field": field, "old": getattr(settings, field), "provider": provider})
        setattr(settings, field, model)
        save_settings(settings)
        live = router.providers.get(provider)
        if live is not None:
            live.model = model
        return f"Now using {model} for {provider}."

    approvals.register("set_model", set_model)
    approvals.register("github_action", lambda payload: github_action_handler(payload, GitHubAgent()))
    approvals.register("laptop_action", lambda payload: laptop_action_handler(payload, Laptop()))
    # installing an app the owner tried to open: asked right in the chat, and only for that one package
    from prometheus.agents.email_agent import send_email_handler

    approvals.register("send_email", send_email_handler)
    from prometheus.agents.google_agent import event_handler

    approvals.register("google_event", event_handler)
    from prometheus.agents import browser_agent
    from prometheus.connectors.browser import BrowserSession

    browser_agent.SESSION = BrowserSession(data / "browser")
    approvals.register("browser_click", browser_agent.click_handler)
    approvals.register("browser_type", browser_agent.type_handler)          # M7 round 4 (A2)
    approvals.register("browser_password", browser_agent.password_handler, needs_secret=True)
    from prometheus.agents import code_agent

    approvals.register("code_run", code_agent.run_handler)
    approvals.register("code_network", code_agent.run_handler)
    from prometheus.agents import apps_agent
    from prometheus.connectors.manager import ConnectionManager

    apps_agent.MANAGER = ConnectionManager(settings)
    approvals.register("mcp_call", apps_agent.mcp_call_handler)
    approvals.register("install_app_chat", lambda payload: laptop_action_handler(payload, Laptop()))
    approvals.register("wifi_password", lambda payload, secret: wifi_password_handler(payload, secret, Laptop()),
                       needs_secret=True)

    antigravity = AntigravityRunner(store, budget, killswitch)

    approvals.register("antigravity_job", antigravity.submit)

    (data / "skills").mkdir(exist_ok=True)
    skills = SkillBook(PACKAGE_DIR / "skills", data / "skills")

    def make_context(task_id: int, step_id: int) -> AgentContext:
        return AgentContext(task_id=task_id, step_id=step_id, store=store, router=router, policy=policy, files=files,
                            permissions=permissions, approvals=approvals, killswitch=killswitch, home=home,
                            skills=skills)

    orchestrator = Orchestrator(store, router, dict(REGISTRY), make_context, killswitch, prompts.folder, skills=skills)
    orchestrator.front_door = providers is None        # M3.1 (tests with stand-in AIs switch it on themselves)

    orchestrator.loop = make_loop(orchestrator, settings)    # M3.3: complex jobs, up to 12 rounds
    from prometheus.orchestrator.live_context import line as _live_line

    orchestrator.live_context = lambda: _live_line(services)   # M3.6 (services is filled in below)
    orchestrator.extra_catalog = apps_agent.MANAGER.catalog_text
    orchestrator.settings = settings          # Features switches and Stop everything
    orchestrator.graphs = runtimes.local.make_graphs(killswitch)     # M5 5.2 task graphs, run by the runtime
    orchestrator.runtime = runtimes.local
    from prometheus import features as _features

    _features.CURRENT = settings
    if getattr(settings, "paused", False):
        killswitch.trigger("Stopped by the user (Stop all is still on)")   # stays stopped after a restart
    orchestrator.step_tries = max(1, min(int(settings.step_tries), 6))
    orchestrator.task_budget = max(0.01, min(float(settings.task_budget_usd), 10.0))
    services = Services(settings, home, store, policy, journal, files, permissions, approvals, budget, killswitch,
                        router, orchestrator, patcher, prompts, skills)
    if keys_moved.get("moved") or keys_moved.get("failed"):
        services.notify("update", str(keys_moved.get("message", "")))       # said once: next time nothing moves
    from prometheus import own_agents as _own

    _own.install(orchestrator.registry, permissions, settings, set(REGISTRY))     # the owner's own agents (M5 5.4)
    approvals.register(_own.APPROVAL_KIND, lambda payload: _own.open_handler(payload, policy))
    from prometheus.features import skill_on
    skills.is_off = lambda name: not skill_on(services.settings, name)   # the Skills page's switches
    from prometheus.repos import library as _library

    skills.library = _library.Library(data, repo=_library.library_repo(settings))      # M4.5: index only, a few KB
    approvals.register(_library.PUBLISH_KIND,
                       lambda payload: _library.publish_handler(skills.library, data / "skills", payload, store))
    if providers is None:                       # the real app (tests never reach GitHub)
        _library.start_daily_refresh(skills.library)
    archive.allowed = lambda chat_id: memory_collects(services.settings, chat_id)       # Memory → Privacy
    archive.left_out = lambda chat_id: chat_id in (services.settings.memory_off_chats or [])
    store.hidden_chats = lambda: set(services.settings.memory_off_chats or [])     # never recalled anywhere
    from prometheus.memory import auto as _auto_memory

    # M8 8.6: after each answer, the owner's own new words may hold facts: kept as guesses until confirmed
    store.listeners.append(lambda chat_id: _auto_memory.collect(store, services.settings, chat_id))
    from prometheus.memory import corrections as _corrections

    # M8 8.3: corrections in the owner's own words become lessons (safeguards checked in code first)
    store.listeners.append(lambda chat_id: _corrections.collect(store, services.settings, chat_id))
    services.atomic_files = AtomicFiles(policy=policy, backup_dir=data / "backups")
    services.terminal = AsyncTerminal(policy=policy)
    services.archive = archive
    job_limits.connect_stop_all(killswitch, job_store)   # pause every job first, then end children's programs
    services.jobs = job_store
    services.graphs = orchestrator.graphs
    services.job_runner = job_runner
    services.runtime = runtimes
    connect_cloudroom(services)                 # M6 6.2: only when the Render address and the Cloudroom key are set

    def _carry_on_after_answer(approval_id: int, status: str, result: str) -> None:
        """A loop task that waited for this yes carries on by itself once everything it waited for is answered."""
        from prometheus.orchestrator.loop import approval_resolved

        for task_id in approval_resolved(store, approval_id, status, result):
            t = store.task(task_id) or {}
            if t.get("status") == "paused" and t.get("chat_id") not in services.running:
                services.resume_task(task_id)
    approvals.on_resolved.append(_carry_on_after_answer)
    from prometheus.voice.service import VoiceService

    services.voice = VoiceService(services, data / "voice")
    from prometheus.autoupdate import AutoUpdater

    services.updater = AutoUpdater(services)
    from prometheus.daily import DailyJobs
    from prometheus.repo_of_day import RepoOfTheDay

    services.daily = DailyJobs(services)
    from prometheus.reminders import ReminderClock

    def _notify(text: str) -> None:
        import sys

        if sys.platform == "win32":
            try:
                from prometheus.laptop import Laptop

                Laptop().notify(text)
            except Exception:
                pass
        _to_phone(text)

    def _to_phone(text: str) -> None:
        """The phone too: straight from the cloud copy, or handed to it by the laptop."""
        import threading as _th

        def go():
            from prometheus import phone, sync

            try:
                if getattr(settings, "role", "laptop") == "cloud":
                    phone.push(store, "Prometheus", text)
                elif getattr(settings, "cloud_url", "") and sync.token(create=False):
                    import httpx

                    httpx.post(settings.cloud_url.rstrip("/") + "/api/notify", json={"title": "Prometheus", "text": text},
                               headers={"Authorization": f"Bearer {sync.token(create=False)}"}, timeout=15)
                else:
                    phone.push(store, "Prometheus", text)
            except Exception:
                pass

        _th.Thread(target=go, daemon=True).start()

    services.notifier = _notify

    def _budget_warning(text: str) -> None:
        services.notify("budget", text)
        chat = services.briefing.chat() if services.briefing is not None else 0
        if chat:
            store.add_message(chat, "assistant", f"💸 {text}", "budget")

    budget.on_warn = _budget_warning
    from prometheus import automations as _automations

    _automations.ready(store)                     # automations you build (M2.3): rules and the ask-first switch
    from prometheus import projects as _projects

    _projects.ready(store)                        # projects (M2.3): folders, chats, notes and instructions
    _projects.empty_old_trash(store)              # projects in the trash for over 30 days (records only; files stay)
    orchestrator.project_context = lambda chat_id: _projects.context(store, chat_id)
    approvals.register(_automations.APPROVAL_KIND, lambda payload: _automations.approved(services, payload))
    from prometheus.safety.grants import Grants as _Grants

    services.grants = _Grants(store)
    services.reminders = ReminderClock(services, notify=_notify)
    import sys as _sys

    from prometheus.watchers import Watchers

    if _sys.platform == "win32":
        from prometheus.laptop import Laptop as _Laptop

        _lp = _Laptop()
    else:
        _lp = None
    from prometheus.helper import Helper

    services.helper = Helper(services)
    killswitch.on_stop(services.helper.on_stop)         # STOP ALL drops queued notices and cuts speech (M10 10.3)
    services.watchers = Watchers(services, laptop=_lp, notify=lambda text: services.notify("alert", text))
    services.laptop = _lp
    services.browser = browser_agent.SESSION
    code_agent.SERVICES = services
    from prometheus.agents import tools_agent
    from prometheus.own_tools import OwnTools

    tools_agent.TOOLS, tools_agent.SERVICES = OwnTools(data / "tools"), services
    approvals.register("approve_tool", tools_agent.approve_handler)
    orchestrator.extra_sections.append(("Own tools (use the tools agent with action run)", tools_agent.TOOLS.catalog))
    from prometheus.briefing import BriefingClock

    services.briefing = BriefingClock(services, notify=lambda text: services.notify("briefing", text))
    from prometheus import briefing as _briefing
    from prometheus import quick as _quick

    _quick.WEATHER = lambda day: _briefing.weather(services, day_offset=day)
    from prometheus.agents import briefing_agent

    briefing_agent.SERVICES = services
    from prometheus import file_index as _fi

    services.file_index = _fi.FileIndex(store, policy, usable_extra_folders(settings, home))
    _fi.CURRENT = services.file_index
    from prometheus import photos as _ph

    services.photos = _ph.PhotoIndex(store, policy)
    _ph.CURRENT = services.photos
    approvals.register("photo_sort", lambda payload: _ph.sort_handler(payload, policy, files))
    approvals.register("add_skill", lambda payload: RepoOfTheDay(services).add(payload))
    from prometheus.repos import skillmaker as _skillmaker

    approvals.register(_skillmaker.APPROVAL_KIND, lambda payload: _skillmaker.prepare(services, payload))
    orchestrator.interceptors.append(lambda chat_id, text: RepoOfTheDay(services).answer(chat_id, text))
    from prometheus import resume as _resume

    orchestrator.interceptors.append(lambda chat_id, text: _resume.answer(store, chat_id, text))
    services.resumer = _resume.Resumer(services)
    from prometheus.mcp_server import action_handler
    from prometheus.mcp_server import token as _mcp_token

    _mcp_token()                                  # made once; the stdio bridge reads it from the key store

    approvals.register("mcp_action", action_handler(services))
    from prometheus import undo as _undo
    from prometheus.agents import google_agent as _ga

    _undo.SERVICES, _ga.UNDO_STORE = services, store
    approvals.register("undo", _undo.handler)
    from prometheus import study as _study
    from prometheus.agents import study_agent as _sa

    _sa.STUDY = _study.Study(store, router, settings)
    _sa.STUDY.folder = home / "Documents" / "Prometheus Study"
    orchestrator.interceptors.append(_sa.STUDY.answer)
    from prometheus import money as _money
    from prometheus.agents import money_agent as _ma

    _ma.MONEY = _money.Money(store, settings)
    import sys as _sys2

    from prometheus import clipboard as _clip

    def _ocr(path):
        return _ocr.looker.text(path)

    _ocr.looker = None
    try:
        from prometheus.photos import Looker as _Looker

        _ocr.looker = _Looker()
    except Exception:
        pass
    services.clips = _clip.ClipMemory(store, home, settings,
                                      reader=_clip.windows_clipboard_text if _sys2.platform == "win32" else None,
                                      ocr=_ocr if _ocr.looker is not None else None)
    _clip.CURRENT = services.clips
    from prometheus import focus as _focus
    from prometheus.agents import focus_agent as _fa

    services.focus = _fa.FOCUS = _focus.Focus(services, laptop=_lp)
    from prometheus import health as _health
    from prometheus.agents import health_agent as _ha

    _ha.SERVICES = services
    from prometheus import exams as _exams
    from prometheus.agents import exams_agent as _ea

    _ea.EXAMS, _ea.SERVICES = _exams.Exams(store, router, settings), services
    orchestrator.interceptors.append(_ea.EXAMS.answer_checkin)
    approvals.register("exam_calendar", _ea.calendar_handler)
    from prometheus.agents import lecture_agent as _la

    _la.SERVICES = services
    from prometheus.voice import reader as _reader

    _reader.CURRENT = _reader.Reader(services)
    from prometheus import assignments as _assign
    from prometheus.agents import assignments_agent as _aa

    _aa.TRACKER, _aa.SERVICES = _assign.Assignments(store, settings), services
    approvals.register("assignment_calendar", _aa.calendar_handler)
    from prometheus.agents import reminders_agent as _ra

    _ra.STORE = store
    from prometheus.sync import SyncClock

    services.sync = SyncClock(services)

    def _ok_synced_goal(payload: dict) -> str:
        store._write("UPDATE reminders SET state = 'waiting' WHERE id = ? AND state = 'needs_ok'", (int(payload["id"]),))
        return "OK: this laptop will run that standing goal on schedule."

    approvals.register("synced_goal", _ok_synced_goal)
    from prometheus import phone as _phone

    services.laptop_jobs = _phone.LaptopJobs(services)
    approvals.register("laptop_job", lambda payload: services.laptop_jobs.run_approved(payload))
    from prometheus.remote_control import APPROVAL_KIND as _remote_kind, RemoteControl

    services.remote = RemoteControl(services)                           # M6 6.4b
    approvals.register(_remote_kind, lambda payload: services.remote.run_approved(payload))
    from prometheus.phone_wait import PhoneWaiter

    services.phone_waiter = PhoneWaiter(services)          # phone jobs asked while the phone was away (M3.2)
    from prometheus.agents import phone_agent as _pa

    _pa.SERVICES = services
    approvals.register("phone_action", _pa.action_handler)
    # every approval kind gets its handler at start, so a yes given after a restart works (review of 6.3–6.5)
    _pa.register_approvals(approvals, router=router)
    from prometheus.pc_control.agent import register_approvals as _pc_approvals

    _pc_approvals(approvals, killswitch=services.killswitch)          # also hooks Stop all into PC control

    def _to_laptop(chat_id: int, text: str, plan, read_only: bool = False) -> str:
        """On the cloud copy: a request that needs the laptop (its screen, files or apps) waits for the laptop."""
        if getattr(settings, "role", "laptop") != "cloud":
            return ""
        from prometheus.orchestrator.registry import needs_laptop

        if not needs_laptop(plan.steps):              # every tool says where it runs (M3.2)
            return ""
        _phone.queue_for_laptop(store, dict(store.chats()).get(chat_id, _phone.PHONE_CHAT), text, read_only=read_only)
        from prometheus.sync import laptop_away

        return ("Sent to your laptop: it's on, so it'll do it in a moment and the answer will appear here."
                if not laptop_away(store) else
                "That needs your laptop. It's off right now, so it'll be done as soon as the laptop is on.")

    orchestrator.before_steps = _to_laptop
    approvals.register("standing_goal", _ra.goal_handler)
    from prometheus.agents import screen_agent as _scr

    _scr.SERVICES = services
    approvals.register("screen_click", _scr.screen_click_handler)
    approvals.register(_scr.CLOUD_KIND, lambda payload: "Allowed. Ask me again and I'll look at your screen.")
    approvals.register("clone_and_check", lambda payload: _scr.clone_and_check_handler(payload, data / "quarantine"))

    def _health_fix(payload: dict) -> str:
        if payload.get("fix") == "settings":
            if services.laptop is None:
                return "That only works on Windows."
            return services.laptop.open_settings_page(str(payload.get("page", "")))
        return "Unknown fix."

    approvals.register("health_fix", _health_fix)
    approvals.register("health_clean", lambda payload: _health.clear_temp())
    return services


__all__ = ["Services", "build_services", "TaskOutcome"]


def connect_cloudroom(services) -> bool:
    """Register Cloudroom (the owner's Render service) and its approvals, when its address and key are set (M6 audit
    A12). Returns whether it is connected now."""
    url = str(getattr(services.settings, "cloudroom_url", "") or "").strip().rstrip("/")
    from prometheus.config import get_secret

    if not url.startswith("https://") or not get_secret("CLOUDROOM_TOKEN"):
        return False
    import httpx

    from prometheus.runtime.cloudroom import CloudroomRuntime

    cloud = CloudroomRuntime(services.jobs, httpx.Client(base_url=url, timeout=20),
                             killswitch=services.killswitch)   # STOP ALL stops it on Render too (M7 F11)
    from prometheus.runtime.cloudroom import tell_chat

    cloud.on_finished = tell_chat(services.store)       # the answer comes back to the chat it was asked in
    services.runtime.register(cloud)
    cloud.connect_approvals(services.approvals, services.runtime)
    return True
