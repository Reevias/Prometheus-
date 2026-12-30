"""Page and htmx routes."""
from __future__ import annotations

import os
import re
import threading
import time
from dataclasses import replace
from pathlib import Path
from urllib.parse import unquote, urlsplit

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from markupsafe import Markup, escape

from prometheus.app import Services, apply_settings
from prometheus.auth import verify_password
from prometheus.safety.killswitch import STOPPED_ACTION
from prometheus.catalog import catalog_updated, load_catalog
from prometheus.web.download import attachment
from prometheus.memory.store import MARK_END, MARK_START
from prometheus.models.router import head_choices
from prometheus.memory.titles import PLACEHOLDERS, clean_title, quick_title
from prometheus.web.render import render_message
from prometheus.web.agents_view import short as short_about
from prometheus.config import KEY_NAMES, delete_secret, save_settings, secrets_set, set_secret

WEB = Path(__file__).resolve().parent
REPO_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,38}/[A-Za-z0-9._-]{1,100}$")


def clean_note(text: str) -> str:
    return " ".join((text or "").split())[:500]


def _leave() -> None:
    os._exit(0)


def register_routes(app: FastAPI, services: Services) -> None:
    templates = Jinja2Templates(directory=str(WEB / "templates"))
    templates.env.filters["md"] = render_message
    from prometheus.safety.again import RISKY_KINDS

    templates.env.globals["risky_kinds"] = RISKY_KINDS        # these asks need the password again (M7)
    templates.env.filters["marked"] = lambda t: Markup(str(escape(t)).replace(MARK_START, "<mark>")
                                                       .replace(MARK_END, "</mark>"))
    from prometheus.web.polish import step_inputs, step_status, who_answered

    templates.env.filters["who"] = who_answered            # words, not raw model ids (20 Nov)
    templates.env.filters["step_status"] = step_status
    templates.env.filters["step_inputs"] = step_inputs
    templates.env.filters["clock"] = lambda ts: time.strftime("%H:%M", time.localtime(ts)) if ts else ""
    templates.env.filters["day"] = lambda ts: time.strftime("%Y-%m-%d", time.localtime(ts)) if ts else ""
    app.mount("/static", StaticFiles(directory=str(WEB / "static")), name="static")
    store = services.store

    def page(request: Request, name: str, status_code: int = 200, **ctx):
        try:
            pending = len(store.big_approvals())
        except Exception:
            pending = 0
        base = {"csrf": getattr(request.state, "csrf", ""), "stopped": services.killswitch.is_set, "pending": pending,
                "nav": "/" if request.url.path.startswith("/chats") else
                       ("/skills" if request.url.path.startswith("/skills") else request.url.path)}
        return templates.TemplateResponse(request, name, {**base, **ctx}, status_code=status_code)

    def current_step(chat_id: int) -> str:
        """What Prometheus is doing right now in this chat, in a few words."""
        task = store.latest_task(chat_id)
        if not task:
            return "Thinking"
        running = [s for s in store.steps(task["id"]) if s.status == "running"]
        return f"{running[-1].agent.replace('_', ' ')}: {running[-1].goal}" if running else "Planning"

    # ---- Prometheus 3.0 interface (M2) ---------------------------------------------------------------------------
    def chat_flags() -> dict:
        """Pinned and archived chats (kept as two lists of chat ids)."""
        flags = store.kv_get("chat_flags", {})
        flags = flags if isinstance(flags, dict) else {}
        known = set(dict(store.chats()))
        return {k: [i for i in flags.get(k, []) if isinstance(i, int) and i in known] for k in ("pinned", "archived")}

    def visible_chats() -> list:
        """Newest first, pinned on top, archived left out (they stay on the Chats page)."""
        flags = chat_flags()
        live = [c for c in store.chats() if c[0] not in flags["archived"]]
        return [c for c in live if c[0] in flags["pinned"]] + [c for c in live if c[0] not in flags["pinned"]]

    def shell(request: Request, name: str, active: str, status_code: int = 200, **ctx):
        from prometheus.launcher import version as app_version
        from prometheus.services.ui_state import ui_state_service
        ui_state_service.services = services
        s = services.settings
        ctx.setdefault("ui", {"glow": s.ui_glow, "sphere": s.ui_sphere, "motion": s.ui_motion, "text": s.ui_text,
                              "density": s.ui_density})
        base = {"owner": services.settings.owner_name, "commands": ui_state_service.get_slash_commands(),
                "chats": visible_chats()[:8], "heads": head_choices(services.router), "head": services.settings.head_model,
                "has_voice": services.voice is not None, "voice_ready": services.voice is not None and services.voice.ready(), "voice_on": bool(s.voice_enabled), "app_version": app_version(),
                "mentions": [{"command": "@" + n, "label": n.replace("_", " ").title(), "group": "Agents", "kind": "mention",
                              "value": "@" + n + " ", "description": short_about(c.description)}
                             for n, c in services.orchestrator._usable_agents()]}
        return page(request, name, status_code, active=active, **{**base, **ctx})

    @app.get("/", response_class=HTMLResponse)
    def home(request: Request):
        # one look everywhere (M2.4): phones get the same screens, laid out for a small screen
        from prometheus.services.ui_state import QUICK_ICONS, quick_actions
        from prometheus import away

        try:
            gone = away.items(services.store, 6) + away.held_items(services)
        except Exception:
            gone = []
        return shell(request, "v3/home.html", "home", quick=quick_actions(services.settings), quick_icons=QUICK_ICONS, away=gone)

    @app.post("/api/v3/away/seen")
    def away_seen():
        from prometheus import away

        away.mark_seen(services.store)
        h = getattr(services, "helper", None)
        if h is not None and h.active():
            h.take_held()
        return {"ok": True}

    @app.get("/v3")
    def v3_home():
        return RedirectResponse("/", status_code=303)

    @app.get("/c/{chat_id}", response_class=HTMLResponse)
    def v3_chat(request: Request, chat_id: int):
        if chat_id not in dict(store.chats()):
            return RedirectResponse("/", status_code=303)
        busy = chat_id in services.running
        msgs = store.messages(chat_id)
        from prometheus.projects import chat_project

        return shell(request, "v3/chat.html", "chats", chat_id=chat_id, chat_title=store.chat_title(chat_id),
                     parent_chat=store.chat_parent(chat_id),
                     project=chat_project(store, chat_id), notes=store.chat_notes(chat_id), messages=msgs, ratings=store.ratings_for(chat_id), asks=store.asks_for_chat(chat_id),
                     busy=busy, doing=current_step(chat_id) if busy else "", steps_by=steps_for(chat_id, msgs), images_by=images_for(chat_id, msgs),
                     live_steps=running_steps(chat_id) if busy else [])

    def steps_for(chat_id: int, messages) -> dict:
        """Each answer's visible steps (tool name, inputs, result, time), matched to the request it answered."""
        tasks = store.chat_tasks(chat_id)
        out = {}
        for m in messages:
            if m.role != "assistant":
                continue
            before = [tk for tk in tasks if tk["created"] <= m.created]
            if not before:
                continue
            steps = store.steps(before[-1]["id"])
            if steps:
                out[m.id] = [{"agent": s.agent.replace("_", " "), "goal": s.goal, "status": s.status,
                              "inputs": s.inputs, "result": s.result[:1200]} for s in steps]
        return out

    def images_for(chat_id: int, messages) -> dict[int, list[dict]]:
        """Pictures a task saved (a chart from a script) show under the answer that follows them."""
        pics = [o for o in store.outputs(chat_id) if Path(o["path"]).suffix.lower() in IMAGE_TYPES
                and o.get("kind") == "created" and Path(o["path"]).is_file()]
        out: dict[int, list[dict]] = {}
        if not pics:
            return out
        after = 0.0
        for m in messages:
            if m.role != "assistant":
                continue
            mine = [o for o in pics if after < o["created"] <= m.created]
            if mine:
                out[m.id] = [{"id": o["id"], "name": Path(o["path"]).name} for o in sorted(mine, key=lambda o: o["id"])]
            after = m.created
        return out

    def running_steps(chat_id: int) -> list[dict]:
        task = store.latest_task(chat_id)
        if not task:
            return []
        now = time.time()
        return [{"agent": s.agent.replace("_", " "), "goal": s.goal, "status": s.status, "inputs": s.inputs,
                 "result": s.result[:600], "secs": int(now - s.created) if s.created else 0}
                for s in store.steps(task["id"])]

    @app.get("/c/{chat_id}/messages", response_class=HTMLResponse)
    def v3_messages(request: Request, chat_id: int, have: int = -1, busy: int = -1):
        shown = len(store.messages(chat_id)) + len(store.asks_for_chat(chat_id))
        running = int(chat_id in services.running)
        if have == shown and busy == running and not running:
            return Response(status_code=204)
        msgs = store.messages(chat_id)
        return page(request, "v3/messages.html", chat_id=chat_id, messages=msgs,
                    busy=bool(running), asks=store.asks_for_chat(chat_id), ratings=store.ratings_for(chat_id),
                    doing=current_step(chat_id) if running else "", steps_by=steps_for(chat_id, msgs), images_by=images_for(chat_id, msgs),
                    live_steps=running_steps(chat_id) if running else [])

    IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp",
                   ".gif": "image/gif"}

    def chat_files(chat_id: int) -> list[dict]:
        out = []
        for o in store.outputs(chat_id):
            p = Path(o["path"])
            try:
                size = p.stat().st_size if p.is_file() else None
            except OSError:
                size = None
            out.append({"id": o["id"], "name": p.name or o["path"], "path": o["path"], "kind": o.get("kind", ""),
                        "is_dir": bool(o.get("is_dir")), "exists": p.exists(), "size": human_size(size),
                        "image": p.suffix.lower() in IMAGE_TYPES and p.is_file()})
        return out

    def human_size(n: int | None) -> str:
        if n is None:
            return ""
        for unit in ("bytes", "KB", "MB", "GB"):
            if n < 1024 or unit == "GB":
                return f"{n} {unit}" if unit == "bytes" else f"{n:.1f} {unit}"
            n /= 1024
        return ""

    @app.post("/api/v3/outputs/{output_id}/recycle")
    def api_v3_output_recycle(output_id: int):
        """Delete a file a chat made: it goes to the Recycle Bin (path rules checked again, undo in Activity)."""
        from prometheus.agents.files import recycle_paths

        item = store.output(output_id)
        if item is None:
            return JSONResponse({"error": "Not found."}, status_code=404)
        if item.get("is_dir"):
            return JSONResponse({"error": "Folders are left alone here: ask Prometheus in the chat."}, status_code=409)
        if not Path(item["path"]).exists():
            return JSONResponse({"error": "It's not there any more."}, status_code=409)
        res = recycle_paths([item["path"]], services.policy, services.files, services.killswitch)
        if res.status != "done" or "Skipped" in res.summary:
            return JSONResponse({"error": "Couldn't delete it: " + res.summary.split("Skipped:")[-1].strip()[:200]},
                                status_code=409)
        store.audit("user", "recycle_output", {"output": output_id, "name": Path(item["path"]).name})
        return {"ok": True, "message": "Sent to the Recycle Bin. Undo it in System → Activity."}

    @app.get("/c/{chat_id}/files", response_class=HTMLResponse)
    def v3_chat_files(request: Request, chat_id: int):
        return page(request, "v3/files_strip.html", files=chat_files(chat_id), chat_id=chat_id)

    @app.get("/api/v3/outputs/{output_id}/file")
    def api_v3_output_file(output_id: int, download: int = 0):
        """A file Prometheus made, for the chat's thumbnails and Download button. Only files recorded as outputs,
        only if the path rules allow reading them, never folders."""
        from fastapi.responses import FileResponse

        from prometheus.safety.paths import PathBlocked

        item = store.output(output_id)
        if item is None:
            return JSONResponse({"error": "Not found."}, status_code=404)
        try:
            path = services.policy.check_read(item["path"])
        except PathBlocked:
            return JSONResponse({"error": "That file can't be opened from here."}, status_code=403)
        if not path.is_file():
            return JSONResponse({"error": "That file isn't there any more."}, status_code=404)
        image = IMAGE_TYPES.get(path.suffix.lower())
        if download or not image:
            return FileResponse(path, filename=path.name, content_disposition_type="attachment")
        return FileResponse(path, media_type=image, filename=path.name, content_disposition_type="inline",
                            headers={"Content-Security-Policy": "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'"})

    @app.get("/v3/chats", response_class=HTMLResponse)
    def v3_chats(request: Request, q: str = ""):
        q = q.strip()[:200]
        hits = store.search_chats(q) if q else []
        flags = chat_flags()
        everything = store.chats()
        return shell(request, "v3/chats.html", "chats", q=q, hits=hits, titles=dict(everything),
                     pinned=[c for c in everything if c[0] in flags["pinned"] and c[0] not in flags["archived"]],
                     recent=[c for c in everything if c[0] not in flags["pinned"] and c[0] not in flags["archived"]],
                     archived=[c for c in everything if c[0] in flags["archived"]])

    @app.get("/api/v3/sidebar", response_class=HTMLResponse)
    def api_v3_sidebar(request: Request, chat: int = 0):
        """The sidebar's lists: projects with their chats, and recent chats (laptop check, 20 Nov)."""
        from prometheus.web.sidebar import sidebar_data

        return page(request, "v3/sidebar_lists.html", **sidebar_data(store, chat))

    @app.post("/api/v3/chats/{chat_id}/pin")
    def api_v3_chat_pin(chat_id: int):
        return toggle_flag(chat_id, "pinned")

    @app.post("/api/v3/chats/{chat_id}/archive")
    def api_v3_chat_archive(chat_id: int):
        return toggle_flag(chat_id, "archived")

    def toggle_flag(chat_id: int, key: str):
        """Pin / unpin, archive / unarchive a chat (each toggles)."""
        if chat_id not in dict(store.chats()):
            return JSONResponse({"error": "No such chat."}, status_code=404)
        flags = chat_flags()
        on = chat_id not in flags[key]
        flags[key] = [i for i in flags[key] if i != chat_id] + ([chat_id] if on else [])
        store.kv_set("chat_flags", flags)
        return {key: on}

    # ---- Agents (M2.2) -----------------------------------------------------------------------------------------
    @app.get("/v3/agents", response_class=HTMLResponse)
    def v3_agents(request: Request, show: str = "", own: str = ""):
        from prometheus.web.agents_view import all_agents

        agents = all_agents(services, services.orchestrator.registry)
        chosen = next((a for a in agents if a["name"] == show), None)
        history = store.agent_steps(chosen["name"], 8) if chosen else []
        titles = dict(store.chats())
        from prometheus import own_agents
        from prometheus.features import on as feature_on

        own_on = feature_on(services.settings, "own_agents")
        own_form = None
        if own_on and own != "":
            found = next((x for x in own_agents.valid_specs(services.settings, builtin_names()) if x["name"] == own), None)
            if own == "new":
                own_form = {"mode": "new", "spec": {"name": "", "about": "", "instructions": "", "tools": [], "card": ""}}
            elif found:
                own_form = {"mode": "edit", "spec": found}
        from prometheus.web.agents_view import TOOL_WORDS, permission

        own_tools = [{"tool": t, "what": TOOL_WORDS.get(t, t), "rule": permission(t)} for t in own_agents.OWN_TOOLS]
        return shell(request, "v3/agents.html", "agents", agents=agents, chosen=chosen, history=history,
                     titles=titles, own_on=own_on, own_form=own_form, own_tools=own_tools,
                     own_list=own_agents.valid_specs(services.settings, builtin_names()),
                     model_cards=[{"entry": c.entry, "name": c.name} for c in services.router.cards],
                     **jobs_context())

    # ---- the owner's own agents (M5 5.4) ------------------------------------------------------------------------
    def builtin_names() -> set[str]:
        from prometheus.agents import REGISTRY as built_in

        return set(built_in)

    def own_apply() -> None:
        from prometheus import own_agents

        own_agents.install(services.orchestrator.registry, services.permissions, services.settings, builtin_names())
        save_settings(services.settings)

    def own_card_entries() -> set[str]:
        return {c.entry for c in services.router.cards}

    @app.post("/api/v3/own-agents")
    def api_v3_own_agent_create(name: str = Form(""), about: str = Form(""), instructions: str = Form(""),
                                tools: list[str] = Form(default=[]), card: str = Form("")):
        from prometheus import own_agents
        from prometheus.features import on as feature_on

        if not feature_on(services.settings, "own_agents"):
            return JSONResponse({"error": "Own agents is switched off. Switch it on in Settings → Features."},
                                status_code=409)
        try:
            made = own_agents.add(services.settings, {"name": name, "about": about, "instructions": instructions,
                                                      "tools": tools, "card": card}, builtin_names(), own_card_entries())
        except own_agents.OwnAgentError as e:
            return JSONResponse({"error": str(e)}, status_code=422)
        own_apply()
        store.audit("user", "own_agent_add", {"agent": made["name"], "tools": made["tools"]})
        return {"name": made["name"]}

    @app.post("/api/v3/own-agents/{name}")
    def api_v3_own_agent_edit(name: str, about: str = Form(""), instructions: str = Form(""),
                              tools: list[str] = Form(default=[]), card: str = Form("")):
        from prometheus import own_agents
        from prometheus.features import on as feature_on

        if not feature_on(services.settings, "own_agents"):
            return JSONResponse({"error": "Own agents is switched off. Switch it on in Settings → Features."},
                                status_code=409)
        try:
            made = own_agents.change(services.settings, name, {"about": about, "instructions": instructions,
                                                               "tools": tools, "card": card}, builtin_names(),
                                     own_card_entries())
        except own_agents.OwnAgentError as e:
            return JSONResponse({"error": str(e)}, status_code=404 if str(e).startswith("No own agent") else 422)
        own_apply()
        store.audit("user", "own_agent_edit", {"agent": name, "tools": made["tools"]})
        return {"name": name}

    @app.post("/api/v3/own-agents/{name}/delete")
    def api_v3_own_agent_remove(name: str, confirm: str = Form("")):
        from prometheus import own_agents

        if name not in {x["name"] for x in own_agents.specs(services.settings)}:
            return JSONResponse({"error": "No such own agent."}, status_code=404)
        running = own_agents.jobs_of(services.jobs, name)
        if running and not confirm:                       # asks first: its jobs would be cancelled
            return JSONResponse({"running": len(running), "ask": f"{name} has {len(running)} job"
                                 f"{'s' if len(running) != 1 else ''} running. Remove it and cancel "
                                 f"{'them' if len(running) != 1 else 'it'}?"}, status_code=409)
        stopped = own_agents.stop_jobs(services.jobs, getattr(services.graphs, "runner", None), services.graphs, running)
        from prometheus import undo

        spec = next(s for s in own_agents.specs(services.settings) if s.get("name") == name)
        undo.record(store, "own_agent", f"removed own agent: {name}", {"spec": dict(spec)})
        own_agents.delete(services.settings, name)
        own_agents.mark_removed(name)                     # a run still going in a chat stops at its next round
        own_apply()
        store.audit("user", "own_agent_remove", {"agent": name, "cancelled": stopped})
        return {"removed": name, "cancelled": stopped}

    # ---- the multi-agent view (M5 5.5): read from the job tracker, buttons go through jobs_view.act -----------------
    def jobs_context(note: str = "") -> dict:
        from prometheus.web import jobs_view

        runner = getattr(services.graphs, "runner", None)
        view = jobs_view.build(services.jobs, runner, services.graphs, agents=set(services.orchestrator.registry))
        return {"jobs": view["jobs"], "jobs_empty": view["empty"], "jobs_note": note}

    @app.get("/v3/jobs/panel", response_class=HTMLResponse)
    def v3_jobs_panel(request: Request):
        return page(request, "v3/jobs_panel.html", **jobs_context())

    @app.post("/api/v3/jobs/{job_id}/{action}")
    def api_v3_job_action(request: Request, job_id: int, action: str):
        from prometheus.web import jobs_view

        runner = getattr(services.graphs, "runner", None)
        job = services.jobs.get_job(job_id)
        if job is not None and job.kind == "resume" and action == "stop" and job.payload.get("id") \
                and action in jobs_view.controls_for(job, runner, services.graphs):
            from prometheus import resume as _resume       # a waiting request: take it out of the retry queue too

            _resume.drop(store, str(job.payload["id"]))
            store.audit("user", "job_stop", {"job": job_id})
            return page(request, "v3/jobs_panel.html", **jobs_context())
        if job is not None and job.kind == "task_graph" and action == "stop" and job.payload.get("chat_id") is not None:
            services.orchestrator.request_stop(job.payload["chat_id"])     # the task itself ends as "stopped"
        if job is not None and action == "rerun" and action in jobs_view.controls_for(job, runner, services.graphs):
            if services.killswitch.is_set:
                return page(request, "v3/jobs_panel.html", status_code=409,
                            **jobs_context("Everything is stopped. Press Resume first."))
            chat_id, text = job.payload["chat_id"], str(job.payload["text"])
            if chat_id not in dict(store.chats()):
                return page(request, "v3/jobs_panel.html", status_code=409,
                            **jobs_context("Its chat was deleted, so it can't run there again."))
            if chat_id in services.running:
                return page(request, "v3/jobs_panel.html", status_code=409,
                            **jobs_context("Prometheus is still answering in that chat. Wait, or stop it."))
            from prometheus.jobs.states import CANCELLED as _CANCELLED

            services.jobs.finish(job_id, _CANCELLED, error="Ran again as a new job")
            services.start_task(chat_id, text, read_only=bool(job.payload.get("read_only")))
            store.audit("user", "job_rerun", {"job": job_id})
            return page(request, "v3/jobs_panel.html", **jobs_context())
        if job is not None and job.payload.get("where") == "cloudroom" and action in ("resume", "stop") \
                and action in jobs_view.controls_for(job, runner, services.graphs):
            cloud = services.runtime.get("cloudroom") if getattr(services, "runtime", None) else None
            if cloud is None:                               # M6 audit A3: Cloudroom jobs go to their own runtime
                return page(request, "v3/jobs_panel.html", status_code=409,
                            **jobs_context("Cloudroom isn't set up on this laptop now (its address or key is missing)."))
            done = cloud.resume(job_id) if action == "resume" else cloud.cancel(job_id, "Stopped by you")
            store.audit("user", f"job_{action}", {"job": job_id})
            return page(request, "v3/jobs_panel.html", status_code=200 if done else 409,
                        **jobs_context("" if done else "That changed just now. Look again."))
        code, message = jobs_view.act(services.jobs, runner, services.graphs, job_id, action)
        if code == 404:
            return JSONResponse({"error": message}, status_code=404)
        if code == 200:
            store.audit("user", f"job_{action}", {"job": job_id})
        return page(request, "v3/jobs_panel.html", status_code=code, **jobs_context("" if code == 200 else message))

    @app.post("/api/v3/agents/{name}/switch")
    def api_v3_agent_switch(name: str, on: str = Form("")):
        from prometheus.features import agent_on, set_agent_on

        if name not in services.orchestrator.registry:
            return JSONResponse({"error": "No such agent."}, status_code=404)
        set_agent_on(services.settings, name, bool(on))
        save_settings(services.settings)
        store.audit("user", "agent_switch", {"agent": name, "on": bool(on)})
        return {"agent": name, "on": agent_on(services.settings, name)}

    @app.get("/api/v3/telemetry")
    def api_v3_telemetry():
        from prometheus.services.telemetry import telemetry_service
        return telemetry_service.get_telemetry()

    @app.get("/api/v3/state")
    def api_v3_state():
        from prometheus.services.ui_state import UIStateService
        ui = UIStateService(services)
        state = ui.get_full_state()
        kept = store.kv_get("notifications", [])
        state["unread"] = sum(1 for n in kept if isinstance(n, dict) and not n.get("read"))
        state["voice"] = voice_now()
        state["assistant"] = ui.assistant_state(state, state["voice"])
        return state

    def voice_now() -> dict:
        v = services.voice
        if v is None:
            return {"available": False}
        loop = v.loop
        return {"available": True, "state": v.state(), "muted": bool(loop and loop.muted),
                "level": round(float(getattr(loop, "level", 0.0)), 3) if loop else 0.0, "error": v.error}

    @app.get("/api/v3/voice")
    def api_v3_voice():
        return voice_now()

    @app.post("/api/v3/voice/listen")
    def api_v3_voice_listen():
        """The mic button: listen for one command now. Voice starts first if it was off (for this session)."""
        v = services.voice
        if v is None:
            return JSONResponse({"error": "Voice isn't set up on this computer (Settings → Voice)."}, status_code=409)
        if services.killswitch.is_set:
            return JSONResponse({"error": "Everything is stopped. Press Resume to use voice."}, status_code=409)
        if v.loop is not None:
            if not v.loop.listen_now():
                return JSONResponse({"error": "The microphone is muted. Unmute it first."}, status_code=409)
            return {"listening": True}

        def start_then_listen():
            if v.start() and v.loop is not None:
                v.loop.listen_now()

        from prometheus.runtime import start_job

        start_job("voice_button", "Start voice and listen", start_then_listen, name="prometheus-voice-button")
        return {"starting": True}

    @app.post("/api/v3/voice/toggle")
    def api_v3_voice_toggle():
        """The microphone button next to Stop all: voice on or off, saved like Settings → Voice (laptop check)."""
        if services.voice is None or not services.voice.ready():     # never starts a download by itself
            return JSONResponse({"error": "Voice isn't set up yet: set it up in Settings → Voice."}, status_code=409)
        if services.killswitch.is_set:
            return JSONResponse({"error": "Everything is stopped. Press Resume to use voice."}, status_code=409)
        s = services.settings
        s.voice_enabled = not s.voice_enabled
        save_settings(s)
        if s.voice_enabled:
            services.voice.start_if_enabled()
        else:
            services.voice.stop()
        store.audit("user", "voice", {"on": s.voice_enabled, "from": "top bar"})
        return {"on": s.voice_enabled}

    @app.post("/api/v3/quit")
    def api_quit():
        """Quit in the tray: this copy ends, microphone first. A window attached to the background copy (started with
        Windows) sends this, so the copy that was listening ends too (laptop test)."""
        if services.voice is not None:
            services.voice.stop()
        store.audit("user", "quit", {})

        def leave_soon():
            time.sleep(0.5)                      # let this answer reach the window first
            _leave()

        threading.Thread(target=leave_soon, name="prometheus-quit", daemon=True).start()
        return {"ok": True}

    @app.post("/api/v3/voice/mute")
    def api_v3_voice_mute():
        v = services.voice
        if v is None or v.loop is None:
            return JSONResponse({"error": "Voice isn't running."}, status_code=409)
        muted = v.toggle_mute()
        store.audit("user", "voice_mute", {"muted": muted})
        return {"muted": muted}

    @app.get("/api/v3/slash-commands")
    def api_v3_slash_commands():
        from prometheus.services.ui_state import ui_state_service
        ui_state_service.services = services
        return ui_state_service.get_slash_commands()

    @app.post("/api/v3/send")
    async def api_v3_send(request: Request):
        """The command bar: text and/or attached files. Starts a new chat unless chat_id is given."""
        from prometheus import attachments
        from prometheus.config import data_dir

        form = await request.form()
        text = str(form.get("text") or "").strip()[:4000]
        files = [f for f in form.getlist("files") if getattr(f, "filename", "")]
        s = services.settings
        if not text and not files:
            return JSONResponse({"error": "Type something or add a file first."}, status_code=400)
        if len(files) > s.attach_max_files:
            return JSONResponse({"error": f"Up to {s.attach_max_files} files per message (Settings)."}, status_code=400)
        saved = []
        for f in files:
            try:
                saved.append(attachments.save(data_dir(), f.filename, await f.read(), s.attach_max_mb))
            except attachments.AttachmentError as e:
                return JSONResponse({"error": str(e)}, status_code=400)
        try:
            chat_id = int(form.get("chat_id") or 0)
        except ValueError:
            chat_id = 0
        if chat_id and chat_id not in dict(store.chats()):
            chat_id = 0
        if not chat_id:
            chat_id = store.create_chat(quick_title(text) if text else "Files")
        if chat_id in services.running:
            return JSONResponse({"error": "Prometheus is still answering in this chat. Wait, or press Stop.",
                                 "chat_id": chat_id}, status_code=409)
        title = dict(store.chats()).get(chat_id, "")
        if text and title in PLACEHOLDERS and not store.messages(chat_id) and store.chat_named_by(chat_id) != "user":
            store.rename_chat(chat_id, quick_title(text))
        services.start_task(chat_id, attachments.request_text(text, saved), typed=True)   # the owner typed it
        return {"chat_id": chat_id, "url": f"/c/{chat_id}"}

    @app.post("/api/v3/chats/{chat_id}/messages/{message_id}/delete")
    def api_v3_delete_message(chat_id: int, message_id: int):
        if chat_id in services.running:
            return JSONResponse({"error": "Wait until Prometheus has finished answering."}, status_code=409)
        if not store.delete_message(chat_id, message_id):
            return JSONResponse({"error": "That message is already gone."}, status_code=404)
        store.audit("user", "delete_message", {"chat": chat_id, "message": message_id})
        return {"deleted": message_id}

    def keep_branch_private(source: int, new: int) -> None:
        """A branch of a chat left out of memory is left out too (M5 audit F3): otherwise its copied words become
        searchable and remembered."""
        off = list(services.settings.memory_off_chats or [])
        if source in off and new not in off:
            services.settings.memory_off_chats = off + [new]
            save_settings(services.settings)
            if getattr(services, "archive", None) is not None:
                try:
                    services.archive.sync(new)
                except Exception:                   # noqa: BLE001 - the list above already hides it
                    pass

    @app.post("/api/v3/chats/{chat_id}/messages/{message_id}/branch")
    def api_v3_branch_chat(chat_id: int, message_id: int):
        if chat_id not in dict(store.chats()):
            return JSONResponse({"error": "No such chat."}, status_code=404)
        new_chat_id = store.branch_chat(chat_id, message_id)
        if new_chat_id is None:
            return JSONResponse({"error": "Message not found in chat."}, status_code=404)
        keep_branch_private(chat_id, new_chat_id)
        store.audit("user", "branch_chat", {"source_chat": chat_id, "message_id": message_id, "new_chat": new_chat_id})
        return {"ok": True, "chat_id": new_chat_id, "url": f"/c/{new_chat_id}"}

    @app.post("/chats/{chat_id}/branch/{message_id}")
    def branch_chat_action(chat_id: int, message_id: int):
        if chat_id not in dict(store.chats()):
            return Response(status_code=404)
        new_chat_id = store.branch_chat(chat_id, message_id)
        if new_chat_id is None:
            return Response(status_code=404)
        keep_branch_private(chat_id, new_chat_id)
        store.audit("user", "branch_chat", {"source_chat": chat_id, "message_id": message_id, "new_chat": new_chat_id})
        return Response(status_code=204, headers={"HX-Redirect": f"/c/{new_chat_id}"})

    @app.get("/api/v3/chats/{chat_id}/export")
    def api_v3_export(chat_id: int, fmt: str = "md"):
        """The whole chat as Markdown, JSON or PDF (a download)."""
        import json as _json

        if chat_id not in dict(store.chats()):
            return JSONResponse({"error": "No such chat."}, status_code=404)
        title = store.chat_title(chat_id) or "Chat"
        msgs = store.messages(chat_id)
        if fmt == "json":
            body = _json.dumps({"title": title, "messages": [
                {"role": m.role, "text": m.text, "time": m.created, "model": m.model} for m in msgs]},
                ensure_ascii=False, indent=2)
            return Response(body, media_type="application/json",
                            headers={"Content-Disposition": attachment(title, "json")})
        md = f"# {title}\n\n" + "\n\n".join(
            f"**{'You' if m.role == 'user' else 'Prometheus'}** ({time.strftime('%Y-%m-%d %H:%M', time.localtime(m.created))})\n\n{m.text}"
            for m in msgs)
        if fmt == "pdf":
            from prometheus.actions.pdf import markdown_pdf
            return Response(markdown_pdf(md, title), media_type="application/pdf",
                            headers={"Content-Disposition": attachment(title, "pdf")})
        if fmt != "md":
            return JSONResponse({"error": "Use md, json or pdf."}, status_code=400)
        return Response(md, media_type="text/markdown; charset=utf-8",
                        headers={"Content-Disposition": attachment(title, "md")})

    @app.get("/api/v3/chats/{chat_id}/live-text")
    def api_v3_live_text(chat_id: int):
        """The answer being written right now, so the chat can show it word by word (M3.5)."""
        import re as _re

        text = getattr(services.orchestrator, "live_text", {}).get(chat_id, "")
        text = _re.sub(r"</?untrusted(?: source=\"[^\"\n]*\")?>\n?", "", text)
        return {"text": text[-20000:], "busy": chat_id in services.running}

    @app.post("/api/v3/chats/{chat_id}/stop")
    def api_v3_stop(chat_id: int):
        services.orchestrator.request_stop(chat_id)
        store.audit("user", "chat_stop", {"chat": chat_id})           # M7 F18
        return {"stopping": chat_id in services.running}

    @app.post("/api/v3/quick-actions")
    async def api_v3_quick_actions(request: Request):
        """Save the owner's quick actions (an empty list brings back the defaults)."""
        from prometheus.services.ui_state import clean_quick

        try:
            body = await request.json()
        except Exception:
            return JSONResponse({"error": "That didn't look right."}, status_code=400)
        items = clean_quick(body.get("actions") if isinstance(body, dict) else None)
        services.settings.quick_actions = items         # changed in place: other parts hold this same object
        save_settings(services.settings)
        return {"actions": items}

    @app.post("/api/v3/appearance")
    async def api_v3_appearance(request: Request):
        """Appearance in Settings: glow, sphere quality, motion, text size, density (checked, then saved)."""
        form = await request.form()
        s = services.settings
        try:
            glow = min(1.4, max(0.4, round(float(form.get("ui_glow", s.ui_glow)), 1)))
            text = min(18, max(13, int(form.get("ui_text", s.ui_text))))
        except (TypeError, ValueError):
            return JSONResponse({"error": "That didn't look right."}, status_code=400)
        pick = lambda v, ok, d: v if v in ok else d
        # changed in place: replacing the object let older copies save over it later (the name vanished)
        s.ui_glow, s.ui_text = glow, text
        s.ui_sphere = pick(form.get("ui_sphere"), ("auto", "low", "medium", "high"), s.ui_sphere)
        s.ui_motion = pick(form.get("ui_motion"), ("auto", "reduced", "full"), s.ui_motion)
        s.ui_density = pick(form.get("ui_density"), ("comfortable", "compact"), s.ui_density)
        save_settings(s)
        n = services.settings
        return {"glow": n.ui_glow, "sphere": n.ui_sphere, "motion": n.ui_motion, "text": n.ui_text, "density": n.ui_density}

    @app.post("/api/v3/profile")
    def api_v3_profile(name: str = Form("")):
        name = re.sub(r"[\x00-\x1f<>]", "", name).strip()[:40]
        services.settings.owner_name = name             # in place: a copy held elsewhere can't wipe it later
        save_settings(services.settings)
        return {"name": name}

    @app.get("/api/v3/notifications")
    def api_v3_notifications():
        kept = store.kv_get("notifications", [])
        return [n for n in reversed(kept if isinstance(kept, list) else []) if isinstance(n, dict)][:20]

    @app.post("/api/v3/notifications/read")
    def api_v3_notifications_read():
        kept = store.kv_get("notifications", [])
        kept = [dict(n, read=True) for n in (kept if isinstance(kept, list) else []) if isinstance(n, dict)]
        store.kv_set("notifications", kept)
        return {"unread": 0}

    @app.post("/api/v3/window/{action}")
    def api_v3_window_action(action: str):
        """Title-bar buttons of the desktop window (hidden in a browser, where they can't work)."""
        from prometheus import desktop
        win = getattr(desktop, "ACTIVE_WINDOW", None)
        if win is None:
            return JSONResponse({"error": "Not running in the desktop window."}, status_code=409)
        if action not in desktop.WINDOW_ACTIONS:
            return JSONResponse({"error": "Unknown window action."}, status_code=400)
        try:
            desktop.window_action(win, action)
        except Exception as e:
            return JSONResponse({"error": str(e)[:200]}, status_code=500)
        return {"ok": True}

    @app.post("/chats")
    def new_chat():
        return RedirectResponse(f"/c/{store.create_chat('New chat')}", status_code=303)

    @app.get("/chats/{chat_id}")
    def show_chat(chat_id: int):
        return RedirectResponse(f"/c/{chat_id}", status_code=303)      # the old screen's new home (M2.4)

    @app.post("/push/key")              # POST + CSRF: it can make and save the keys (M7 review Q10)
    def push_key():
        from prometheus.phone import vapid_keys

        return HTMLResponse(vapid_keys()[1], media_type="text/plain")

    @app.post("/push/subscribe")
    async def push_subscribe(request: Request):
        import json as _json

        from prometheus.phone import push, subscribe

        try:
            subscribe(store, _json.loads(await request.body()))
        except (ValueError, TypeError):
            return HTMLResponse("That isn't a push subscription.", status_code=400)
        store.audit("user", "phone_notifications", {})
        import threading as _th

        def hello():
            try:
                push(store, "Prometheus", "Notifications are on. You'll get reminders and alerts here.")
            except Exception:
                pass                       # the push service was unreachable: the next one will try again

        _th.Thread(target=hello, daemon=True).start()
        return HTMLResponse("ok")

    @app.post("/chats/{chat_id}/rename")
    def rename(request: Request, chat_id: int, title: str = Form("")):
        # The new name comes from the form, or from htmx's prompt box.
        title = clean_title(title or unquote(request.headers.get("HX-Prompt", "")))
        if title and chat_id in dict(store.chats()):
            store.rename_chat(chat_id, title, by="user")
            if services.archive:
                services.archive.sync(chat_id)          # the chat's file gets the new name
        return Response(status_code=204, headers={"HX-Refresh": "true"})

    @app.post("/chats/{chat_id}/delete")
    def delete_chat(request: Request, chat_id: int):
        if chat_id in services.running:
            return Response("Stop the running task first (STOP ALL), then delete the chat.", status_code=409)
        if chat_id in dict(store.chats()):
            from prometheus import undo

            title = dict(store.chats())[chat_id]
            if chat_id not in (getattr(services.settings, "memory_off_chats", None) or []):
                # a chat left out of memory is never kept, not even for undo (review Q57)
                undo.record(store, "chat", f"deleted the chat \u201c{title[:80]}\u201d",       # M7 review Q19
                            {"chat_id": chat_id, "rows": undo.snapshot_chat(store, chat_id)})
            topics = store.delete_chat(chat_id)
            if services.archive:
                services.archive.forget(chat_id, topics)
            store.audit("user", "delete_chat", {"chat_id": chat_id})
        # stay where you were: a list just refreshes; from inside that chat you go to the chat list (Home on phones)
        here = urlsplit(request.headers.get("HX-Current-URL", "")).path
        if here in (f"/c/{chat_id}", f"/chats/{chat_id}") or not here:
            return Response(status_code=204, headers={"HX-Redirect": "/v3/chats"})
        return Response(status_code=204, headers={"HX-Refresh": "true"})

    @app.post("/messages/{message_id}/rate", response_class=HTMLResponse)
    def rate_message(request: Request, message_id: int, rating: str = Form(...)):
        msg = store.message(message_id)
        if msg is None or msg.role != "assistant":
            return Response(status_code=404)
        value = 1 if rating.strip() == "1" else -1
        note = clean_note(unquote(request.headers.get("HX-Prompt", "")))
        store.rate(message_id, value, note)
        store.audit("user", "rate", {"message": message_id, "rating": value})
        if value < 0 and msg.chat_id not in services.running:
            services.start_rewrite(msg.chat_id, message_id, note)
        return Response(status_code=204)          # the chat redraws itself

    @app.post("/outputs/{output_id}/{how}")
    def open_an_output(request: Request, output_id: int, how: str):
        from prometheus.agents.opener import open_output
        from prometheus.safety.paths import PathBlocked

        item = store.output(output_id)
        if item is None or how not in ("open", "folder"):
            return Response("Not found.", status_code=404)
        vault = services.settings.obsidian_vault
        if how == "open" and vault and item["path"].lower().endswith(".md"):
            from prometheus.agents import obsidian

            note, folder = Path(item["path"]), Path(vault)
            try:
                note.resolve().relative_to(folder.resolve())
                services.policy.check_read(note)
                obsidian.open_uri(obsidian.Vault(folder.resolve()).uri(note.resolve()))
                return Response("Opened " + __import__("html").escape(note.stem) + " in Obsidian.", status_code=200, media_type="text/plain")
            except (ValueError, PathBlocked):
                pass
        try:
            text = open_output(item["path"], how, services.policy)
        except PathBlocked:
            return Response("That place is not allowed any more.", status_code=403)
        except OSError as e:
            return Response(f"Windows couldn't open it: {e.strerror or e}", status_code=500)
        store.audit("user", "open_output", {"path": item["path"], "how": how})
        return Response(text, status_code=200)

    @app.get("/approvals")
    def approvals():
        return RedirectResponse("/v3/approvals", status_code=303)      # the old screen's new home (M2.4)

    @app.post("/ask/{approval_id}", response_class=HTMLResponse)
    def answer_ask(request: Request, approval_id: int, decision: str = Form(...), password: str = Form("")):
        """A small yes/no in the chat. allow = this exact thing from now on, in every chat; always = its whole
        site or folder; deny = no."""
        chat_id, inline = store.approval_chat(approval_id)
        if not inline:
            return Response(status_code=404)
        approved = decision in ("allow", "always")
        from prometheus.safety import again

        if approved and store.approval(approval_id).kind in again.RISKY_KINDS:    # laptop control: password again
            status, said = again.check(request, services, password, "approve " + store.approval(approval_id).kind)
            if status:
                return Response(said, status_code=status)
        result = services.approvals.resolve(approval_id, approved=approved,
                                            remember={"allow": "exact", "always": "broad"}.get(decision, ""))
        from prometheus.safety.approvals import STOPPED_MESSAGE
        if result == STOPPED_MESSAGE:
            store.add_message(chat_id, "assistant", result, "approval")
            return Response(status_code=204)
        if str(result).startswith("Already "):          # a second click: the first one already said what happened
            return Response(status_code=204)
        text = ("Not done: you said no." if not approved else
                (result if not str(result).startswith("Failed") else f"That didn't work: {result}"))
        store.add_message(chat_id, "assistant", str(text), "approval")
        return Response(status_code=204)          # the chat redraws itself

    @app.post("/settings/allowed/{rule_id}/remove", response_class=HTMLResponse)
    def remove_allowed(request: Request, rule_id: int):
        from prometheus import undo

        rule = next((r for r in store.allow_rules() if r["id"] == rule_id), None)
        if rule is not None:
            undo.record(store, "allow_rule", f"removed always-allowed: {rule['label'][:80]}",
                        {"kind": rule["kind"], "key": rule["key"], "label": rule["label"]})
        store.remove_allow_rule(rule_id)
        store.audit("user", "allow_rule_removed", {"id": rule_id})
        return settings_page(request, saved=True)

    @app.post("/approvals/{approval_id}/open")
    def open_approval_link(request: Request, approval_id: int):
        """Open a waiting approval's GitHub link in the browser, to look before deciding."""
        import webbrowser

        from prometheus.agents.opener import SAFE_URL

        try:
            a = store.approval(approval_id)
        except KeyError:
            return Response(status_code=404)
        url = str((a.payload or {}).get("url", ""))
        if not (url.startswith("https://github.com/") and SAFE_URL.match(url)):
            return Response("Only GitHub links open from here.", status_code=400)
        webbrowser.open(url)
        return Response(status_code=204)

    @app.post("/settings/repo-of-day", response_class=HTMLResponse)
    def set_repo_of_day(request: Request, on: str = Form("")):
        services.settings.repo_of_day = bool(on)
        save_settings(services.settings)
        store.audit("user", "repo_of_day", {"on": bool(on)})
        return settings_page(request, saved=True)

    @app.get("/memory")
    def memory(q: str = ""):
        from urllib.parse import quote

        return RedirectResponse("/v3/memory" + (f"?q={quote(q.strip()[:200])}" if q.strip() else ""), status_code=303)

    @app.get("/skills")
    def skills_page(said: str = ""):
        from urllib.parse import quote

        return RedirectResponse("/v3/skills" + (f"?tab=github&said={quote(said)}" if said else ""), status_code=303)

    @app.post("/tools/{name}/remove", response_class=HTMLResponse)
    def remove_tool(request: Request, name: str):
        from prometheus.agents import tools_agent
        from prometheus.own_tools import ToolError

        try:
            tools_agent.TOOLS.remove(name)
        except ToolError:
            pass
        store.audit("user", "remove_tool", {"name": name})
        return RedirectResponse("/v3/skills?tab=tools", status_code=303)

    # -- feature pages: study, money, exams and deadlines ---------------------------------------
    @app.get("/study")
    def study_page():
        return RedirectResponse("/v3/research?mode=study", status_code=303)      # the old screen's new home (M2.4)

    @app.get("/money")
    def money_page():
        return RedirectResponse("/v3/research?mode=money", status_code=303)      # the old screen's new home (M2.4)

    @app.get("/plans")
    def plans_page():
        return RedirectResponse("/v3/research?mode=study", status_code=303)      # the old screen's new home (M2.4)

    @app.get("/phone", response_class=HTMLResponse)
    def phone_page(request: Request):
        import base64 as _b64
        import io as _io

        s = services.settings
        address = (s.cloud_url or "").rstrip("/")
        if not address and getattr(s, "role", "laptop") == "cloud":
            address = str(request.base_url).rstrip("/")
        qr = ""
        if address:
            import qrcode

            img = qrcode.make(address, box_size=8, border=1)
            buf = _io.BytesIO()
            img.save(buf, format="PNG")
            qr = _b64.b64encode(buf.getvalue()).decode()
        apk = "https://github.com/Reevias/Prometheus-/releases/latest/download/Prometheus.apk"
        return shell(request, "v3/phone.html", "phone", address=address, qr=qr, apk_url=apk)

    @app.get("/costs")
    def costs():
        return RedirectResponse("/settings#costs", status_code=303)      # the old screen's new home (M2.4)

    @app.get("/history")
    def history():
        return RedirectResponse("/v3/system?tab=activity", status_code=303)      # the old screen's new home (M2.4)

    def model_cards_view() -> list[dict]:
        """Settings → AI → Advanced: each model card, and whether it can be used right now (M3.4)."""
        from prometheus.models.cards import KIND_LABELS

        r = services.router
        out = []
        for c in getattr(r, "cards", []):
            p = r.providers.get(c.provider)
            if p is None:
                state = "not in Prometheus"
            elif getattr(getattr(p, "info", None), "pick_only", False):
                state = "only when you pick it"
            else:
                try:
                    state = "ready" if p.available() else "not set up"
                except Exception:
                    state = "not set up"
            price = "free" if c.free else f"${c.price_in:g} / ${c.price_out:g}" + (" (cheap)" if c.cheap else " (asks first)")
            out.append({"name": c.name, "entry": c.entry, "level": c.level, "price": price, "state": state,
                        "kinds": ", ".join(KIND_LABELS.get(k, k) for k in c.kinds), "note": c.note})
        out.sort(key=lambda x: (x["state"] != "ready", -x["level"], x["name"].lower()))
        return out

    @app.get("/settings/model-cards/check", response_class=HTMLResponse)
    def check_model_cards():
        """Checks every card against what its provider really offers now (asks the provider when it can)."""
        from html import escape

        import httpx

        from prometheus.config import get_secret
        from prometheus.models.router import CLAUDE_CHOICES, openrouter_models

        r = services.router
        offered: dict[str, set | None] = {"anthropic": {m for m, _ in CLAUDE_CHOICES},
                                          "openrouter": {m["id"] for m in openrouter_models()}}
        rows = []
        for c in getattr(r, "cards", []):
            p = r.providers.get(c.provider)
            info = getattr(p, "info", None)
            if p is None:
                rows.append((c, "not in Prometheus"))
                continue
            if info is not None and c.provider not in offered:
                listed = None
                key = get_secret(info.key_name) if not info.keyless else ""
                if key or info.keyless:
                    try:      # the provider's own list of models (OpenAI-style /models)
                        resp = httpx.get(f"{info.base_url}/models", timeout=6,
                                         headers={"Authorization": f"Bearer {key}"} if key else {})
                        if resp.status_code == 200:
                            listed = {m.get("id") for m in resp.json().get("data", []) if isinstance(m, dict)}
                    except (httpx.HTTPError, ValueError):
                        listed = None
                offered[c.provider] = listed if listed else set(info.models)
            model = c.model or getattr(p, "model", "")
            known = offered.get(c.provider)
            if c.local or not model or known is None:
                rows.append((c, "ok"))
            elif model in known:
                rows.append((c, "ok: offered"))
            else:
                rows.append((c, "not offered any more? edit your models.json"))
        from prometheus.models import router as _router_mod
        from prometheus.models.cards import price_drift

        live = _router_mod.live_openrouter_prices()
        drift = price_drift(getattr(r, "cards", []), live) if live else {}
        body = "".join(f"<li><b>{escape(c.name)}</b> <small class='muted'>{escape(c.entry)}</small>: {escape(why)}"
                       + (f"; <b>{escape(drift[c.name])}</b>" if c.name in drift else "") + "</li>" for c, why in rows)
        price_note = ("Prices on the cards are a snapshot. Compared with OpenRouter's live list just now: "
                      + ("nothing has changed." if live and not drift else "differences are in bold above.")
                      if live else "Prices on the cards are a snapshot, and I couldn't reach OpenRouter's live "
                                   "list to compare them.")
        return HTMLResponse(f"<ul class='card-check'>{body}</ul><p class='muted small'>{escape(price_note)}</p>")

    def settings_page(request: Request, status_code: int = 200, **extra):
        have = secrets_set()
        state = {m["name"]: m for m in services.router.status_detail()}
        s = services.settings

        def row(pid, name, key_name, **kw):
            st = state.get(pid, {})
            return {"id": pid, "name": name, "key_name": key_name, "key_set": bool(key_name and have.get(key_name)),
                    "ready": bool(st.get("available")) and not st.get("resting"), "resting": st.get("resting", False),
                    "reason": st.get("reason", ""), **kw}

        live = services.router.providers
        rows = [
            row("anthropic", "Claude (Anthropic)", "ANTHROPIC_API_KEY", kind="paid",
                note="The main brain: plans tasks and writes answers. Paid per use, within your spending cap.",
                models=["claude", "anthropic"], model=s.anthropic_model, keyless=False, supported=True, logs=False,
                signup="https://console.anthropic.com/settings/keys", toggle=False, off=False),
            row("openrouter", "OpenRouter", "OPENROUTER_API_KEY", kind="paid",
                note="One key for hundreds of models, including free ones.", models=["deepseek", "llama", "qwen"],
                model=s.openrouter_model, keyless=False, supported=True, logs=False,
                signup="https://openrouter.ai/keys", toggle=False, off=False),
            row("ollama", "Ollama", "", kind="local", note="Runs on this laptop. Free and private; reads your files.",
                models=["local"], model=s.ollama_model, keyless=True, supported=True, logs=False, signup="",
                toggle=False, off=False),
        ]
        for p in load_catalog():
            provider = live.get(p.id)
            rows.append(row(p.id, p.name, "" if p.keyless else p.key_name, kind="free", note=p.description,
                            models=list(p.models), model=getattr(provider, "model", ""), keyless=p.keyless,
                            supported=p.supported, logs=p.logs_prompts,
                            signup="" if p.keyless else p.signup_url, toggle=p.supported,
                            off=p.id in s.disabled_providers, why=p.why_unsupported))
        # working first, then ones with a key, then free without a key, then the rest; unsupported last
        rows.sort(key=lambda r: (not r["supported"], not r["ready"], not r["key_set"], r["kind"] != "paid",
                                 not r["keyless"], r["name"].lower()))
        # the GitHub key and (M4.5) the skills library's own key, which had no place to be pasted (owner, 21 Nov)
        other_keys = [{"name": k, "label": KEY_NAMES[k], "set": have[k]} for k in ("GITHUB_TOKEN", "SKILLS_LIBRARY_TOKEN")]
        from prometheus.safety.paths import extra_root_problem

        bad_places = {f: extra_root_problem(f, services.home) for f in s.extra_folders}
        bad_places = {f: why for f, why in bad_places.items() if why}
        allowed_rules = store.allow_rules()
        # only the "Make an address" button makes one: opening Settings used to switch the webhook on (M7 F28)
        from prometheus.config import webhook_token

        hook = webhook_token(s)
        webhook_url = f"http://127.0.0.1:{s.port}/hooks/{hook}" if hook else ""
        from prometheus.agents import apps_agent
        from prometheus.connectors.email_box import help_for

        mcp = []
        manager = apps_agent.MANAGER
        for e in (manager.entries() if manager else []):
            live = manager.live.get(e["name"]) if manager else None
            err = manager.errors.get(e["name"], "") if manager else ""
            mcp.append({**e, "ok": live is not None, "status": (f"{len(live.tools)} tools" if live else err)})
        ctx = dict(s=s, providers=rows, other_keys=other_keys,
                    allowed_rules=allowed_rules, mcp=mcp, webhook_url=webhook_url, email_help=help_for(s.email_address),
                    email_key_set=bool(have.get("EMAIL_PASSWORD")), calendar_set=bool(have.get("CALENDAR_LINKS")),
                    google_client=bool(have.get("GOOGLE_CLIENT")), google_on=bool(have.get("GOOGLE_TOKEN")),
                    heads=head_choices(services.router), head=s.head_model,
                    voice=services.voice.describe() if services.voice is not None else None,
                    vaults=[str(v) for v in __import__("prometheus.agents.obsidian", fromlist=["x"]).detect_vaults()],
                    voices=__import__("prometheus.voice.engines", fromlist=["VOICES"]).VOICES,
                    eleven_voices=__import__("prometheus.voice.cloud", fromlist=["VOICES"]).VOICES,
                    eleven_key=bool(have.get("ELEVENLABS_API_KEY")),
                    ollama={"model": services.settings.ollama_model,
                            "running": bool(services.router.providers.get("ollama") is not None
                                            and services.router.providers["ollama"].available()),
                            "cloud_key": bool(have.get("OLLAMA_CLOUD_API_KEY"))},
                    features=__import__("prometheus.features", fromlist=["view"]).view(s),
                    practice_count=len(__import__("prometheus.practice", fromlist=["tests"]).tests(store)),
                    practice_last=__import__("prometheus.practice", fromlist=["last_result"]).last_result(store),
                    speech_models=[(k, v[2]) for k, v in __import__("prometheus.voice.engines",
                                                                    fromlist=["SPEECH"]).SPEECH.items()],
                    home=str(services.home), bad_places=bad_places,
                    budget=services.budget.state(), catalog_date=catalog_updated(),
                    safety=_safety_results(), mcp_config=_mcp_config(), money_categories=_money_categories(),
                    **_backup_view(),
                    research_brains=list(__import__("prometheus.models.router", fromlist=["x"]).RESEARCH_LABELS.items()),
                    model_cards=model_cards_view(), cards_note=getattr(services.router, "cards_note", ""),
                    file_index_status=(getattr(services.file_index, "status", "") or store.kv_get("file_index_status")
                                       or "Not read yet."), **extra)
        try:                                     # the Connections tab shows what's connected (was its own page)
            ctx.setdefault("connection_cards", request.app.state.connection_cards())
        except Exception:
            ctx.setdefault("connection_cards", [])
        from prometheus.config import data_dir
        return shell(request, "v3/settings.html", "settings", status_code=status_code,
                     data_folder=str(data_dir()), costs=costs_view(), **ctx)

    def costs_view() -> dict:
        """What paid AI has cost (Settings → AI models and keys → Costs)."""
        import time as _t

        from prometheus.safety.budget import month_start

        state = services.budget.state()
        days = store.cost_report(_t.time() - 30 * 86400)["by_day"]
        return {"budget": state, "report": store.cost_report(month_start()), "days": days,
                "top": max((d["usd"] for d in days), default=0), "all_time": store.total_cost(),
                "pct": round(100 * state.spent / state.cap) if state.cap else 0}

    def _mcp_config() -> str:
        import json as _json
        import sys as _sys

        from prometheus.launcher import pythonw

        exe = pythonw() if _sys.platform == "win32" else _sys.executable
        return _json.dumps({"mcpServers": {"prometheus": {"command": exe, "args": ["-m", "prometheus.cli", "mcp"]}}},
                           indent=2)

    @app.post("/settings/mcp-token", response_class=HTMLResponse)
    def new_mcp_token(request: Request, password: str = Form("")):
        denied = _again(request, password, "new MCP key")
        if denied is not None:
            return denied
        from prometheus.config import set_secret
        from prometheus.mcp_server import TOKEN_KEY

        import secrets as _secrets

        set_secret(TOKEN_KEY, _secrets.token_urlsafe(32))
        store.audit("user", "mcp_token", {})
        return settings_page(request, notice="Made a new key. The setup above didn't change; apps just need restarting.")

    def _safety_results() -> dict | None:
        import json as _json
        import time as _t

        raw = store.kv_get("redteam_last")
        if not raw:
            return None
        data = _json.loads(raw)
        data["when_text"] = _t.strftime("%d %b %Y %H:%M", _t.localtime(data["when"]))
        data["passed"] = sum(1 for r in data["results"] if r["passed"])
        data["running"] = bool(getattr(services, "_redteam_running", False))
        return data

    @app.get("/settings", response_class=HTMLResponse)
    def settings(request: Request):
        return settings_page(request)

    @app.post("/settings", response_class=HTMLResponse)
    def save(request: Request, budget_usd: str | None = Form(None), ollama_model: str | None = Form(None),
             embed_model: str | None = Form(None),
             anthropic_model: str | None = Form(None), allow_lan: str = Form(""), allow_lan_form: str = Form(""),
             openrouter_model: str | None = Form(None), openrouter_fast_model: str | None = Form(None),
             github_repo: str | None = Form(None), step_tries: str | None = Form(None),
             task_budget_usd: str | None = Form(None), password: str = Form("")):
        """The small settings forms (spending, models, GitHub, Wi-Fi) all post here. A field that isn't sent stays as
        it was, so each form changes only its own settings (Settings redesign, 21 Nov 2026)."""
        cur = services.settings
        if allow_lan_form and allow_lan and not cur.allow_lan:     # opening Prometheus to the home network (M7)
            denied = _again(request, password, "allow_lan on")
            if denied is not None:
                return denied
        try:
            budget = float(budget_usd) if budget_usd is not None and budget_usd.strip() else cur.budget_usd
            if not 0 <= budget <= 1000:
                raise ValueError
        except ValueError:
            return settings_page(request, 400, error="The spending cap must be a number between 0 and 1000.")
        try:
            tries = int(step_tries) if step_tries is not None and step_tries.strip() else cur.step_tries
            task_cap = float(task_budget_usd) if task_budget_usd is not None and task_budget_usd.strip() \
                else cur.task_budget_usd
            if not (1 <= tries <= 6 and 0.01 <= task_cap <= 10):
                raise ValueError
        except ValueError:
            return settings_page(request, 400, error="Tries must be 1 to 6, and the task limit between $0.01 and $10.")
        repo = (github_repo or "").strip() or cur.github_repo
        if not REPO_NAME.fullmatch(repo):
            return settings_page(request, 400, error="The GitHub repository must look like owner/name.")

        def text(value: str | None, old: str, limit: int, keep_empty_old: bool = True) -> str:
            if value is None:
                return old
            value = value.strip()[:limit]
            return value or (old if keep_empty_old else "")

        new = replace(cur, github_repo=repo, budget_usd=budget, step_tries=tries, task_budget_usd=task_cap,
                      ollama_model=text(ollama_model, cur.ollama_model, 100),
                      embed_model=text(embed_model, cur.embed_model, 120),
                      anthropic_model=text(anthropic_model, cur.anthropic_model, 100),
                      allow_lan=bool(allow_lan) if allow_lan_form else cur.allow_lan,
                      openrouter_model=text(openrouter_model, cur.openrouter_model, 150),
                      openrouter_fast_model=text(openrouter_fast_model, cur.openrouter_fast_model, 150, False))
        save_settings(new)
        old_embed = cur.embed_model
        services.settings.__dict__.update(new.__dict__)
        apply_settings(services)
        if new.embed_model != old_embed:
            from prometheus.models.fastembed_embedder import pick

            services.store.embedder = pick(new.embed_model, new.ollama_url)
        store.audit("user", "settings", {"budget_usd": budget, "allow_lan": new.allow_lan})
        return settings_page(request, saved=True)

    def _again(request: Request, password: str, what: str):
        """Password again for security settings (M7): None when right, else the Settings page with the reason."""
        from prometheus.safety import again

        status, said = again.check(request, services, password, what)
        if not status:
            return None
        return HTMLResponse(said, status_code=429) if status == 429 else settings_page(request, status, error=said)

    def _password_ok(password: str) -> bool:
        return bool(services.settings.password_hash) and verify_password(password, services.settings.password_hash)

    def _key_gate(request: Request, password: str):
        """Password check for key changes, with the same guess limit as login. Returns an error response or None."""
        client = "keys:" + (request.client.host if request.client else "unknown")
        if not app.state.limiter.attempt(client):
            app.state.sessions.drop(request.cookies.get("prom_session"))
            store.audit("user", "key_guess_lockout", {"client": client})
            return HTMLResponse("Too many wrong passwords. You have been logged out; wait 5 minutes.", status_code=429)
        if not _password_ok(password):
            return settings_page(request, 403, key_error="Wrong password. Nothing was changed.")
        app.state.limiter.reset(client)
        return None

    @app.post("/settings/keys", response_class=HTMLResponse)
    def save_key(request: Request, name: str = Form(...), value: str = Form(...), password: str = Form("")):
        if name not in KEY_NAMES:
            return settings_page(request, 400, key_error="Unknown key.")
        denied = _key_gate(request, password)
        if denied is not None:
            return denied
        try:
            set_secret(name, value)
        except ValueError as e:
            return settings_page(request, 400, key_error=str(e))
        except OSError:
            return settings_page(request, 500, key_error="The key file is busy. Try again in a moment.")
        services.router.clear_rest()
        info = next((p for p in load_catalog() if p.key_name == name), None)
        if info is not None and info.id in services.settings.disabled_providers:   # adding a key switches it on
            services.settings.disabled_providers.remove(info.id)
            save_settings(services.settings)
        apply_settings(services)
        if name == "ELEVENLABS_API_KEY" and services.voice is not None:
            services.voice.restart()               # listening again, now with the ElevenLabs voice
        store.audit("user", "key_saved", {"name": name})
        return settings_page(request, key_saved=KEY_NAMES[name])

    @app.post("/settings/providers/billing", response_class=HTMLResponse)
    def provider_billing(request: Request, id: str = Form(...), billed: bool = Form(False)):
        if not any(p.id == id and p.supported and not p.keyless for p in load_catalog()):
            return settings_page(request, 400, key_error="Unknown keyed provider.")
        s = services.settings
        s.billed_providers = [name for name in s.billed_providers if name != id] + ([id] if billed else [])
        save_settings(s)
        apply_settings(services)
        return settings_page(request, saved=True)

    @app.post("/settings/providers", response_class=HTMLResponse)
    def set_provider(request: Request, id: str = Form(...), enabled: str = Form("")):
        """Switch one AI off (or back on). Adding a key is what switches an AI on in the first place."""
        info = next((p for p in load_catalog() if p.id == id), None)
        if info is None or not info.supported:
            return settings_page(request, 400, key_error="Unknown provider.")
        s = services.settings
        s.disabled_providers = [p for p in s.disabled_providers if p != id] + ([] if enabled else [id])
        save_settings(s)
        apply_settings(services)
        services.router.clear_rest()
        store.audit("user", "provider", {"id": id, "enabled": bool(enabled)})
        return settings_page(request, saved=True)

    @app.post("/settings/places", response_class=HTMLResponse)
    def add_place(request: Request, folder: str = Form(...), password: str = Form("")):
        from prometheus.safety.paths import extra_root_problem

        denied = _key_gate(request, password)
        if denied is not None:
            return denied
        folder = folder.strip().strip('"')[:400]
        problem = extra_root_problem(folder, services.home)
        if problem:
            return settings_page(request, 400, place_error=problem)
        resolved = str(Path(folder).expanduser().resolve())
        s = services.settings
        if resolved not in s.extra_folders:
            s.extra_folders.append(resolved)
            save_settings(s)
            apply_settings(services)
            store.audit("user", "place_added", {"folder": resolved})
        return settings_page(request, saved=True)

    @app.post("/settings/places/remove", response_class=HTMLResponse)
    def remove_place(request: Request, folder: str = Form(...)):
        s = services.settings
        s.extra_folders = [f for f in s.extra_folders if f != folder]
        save_settings(s)
        apply_settings(services)
        store.audit("user", "place_removed", {"folder": folder})
        return settings_page(request, saved=True)

    @app.post("/settings/head")
    def set_head(request: Request, head: str = Form("")):
        head = head.strip()
        if head and head not in {e for e, _ in head_choices(services.router)}:
            return Response("That model isn't set up.", status_code=400)
        services.settings.head_model = head
        save_settings(services.settings)
        apply_settings(services)
        services.router.clear_rest()          # a fresh pick is tried straight away, not after an old failure's rest
        store.audit("user", "head_model", {"head": head or "auto"})
        return Response(status_code=204)

    def _train_view(request: Request):
        v = services.voice
        train = {"running": bool(v and v.trainer.running), "progress": v.trainer.progress if v else "",
                 "profile": v.profile if v else None}
        return page(request, "voice_train.html", train=train)

    @app.get("/voice/train", response_class=HTMLResponse)
    def voice_train_status(request: Request):
        return _train_view(request)

    @app.post("/voice/train", response_class=HTMLResponse)
    def voice_train(request: Request):
        if services.voice is not None:
            services.voice.trainer.start()
            store.audit("user", "voice_train", {})
        return _train_view(request)

    @app.post("/voice/train/forget", response_class=HTMLResponse)
    def voice_train_forget(request: Request):
        if services.voice is not None:
            services.voice.profiles.forget()
            services.voice.apply_profile(None)
            services.voice.trainer.progress = "Training forgotten."
        return _train_view(request)

    @app.post("/settings/voice", response_class=HTMLResponse)
    def set_voice(request: Request, on: str = Form("")):
        if on and services.killswitch.is_set:            # the mic doesn't come back while stopped (M7 F15)
            return settings_page(request, 423, notice=STOPPED_ACTION)
        s = services.settings
        s.voice_enabled = bool(on)
        save_settings(s)
        if services.voice is not None:
            if s.voice_enabled:
                services.voice.start()
            else:
                services.voice.stop()
        store.audit("user", "voice", {"on": s.voice_enabled})
        return settings_page(request, saved=True)

    @app.post("/settings/voice/setup", response_class=HTMLResponse)
    def voice_setup(request: Request):
        if services.killswitch.is_set:                   # nothing new starts while stopped (M7 F15)
            return settings_page(request, 423, notice=STOPPED_ACTION)
        if services.voice is not None:
            services.voice.services.settings.voice_enabled = True
            save_settings(services.settings)
            services.voice.download()
            store.audit("user", "voice_setup", {})
        return settings_page(request, saved=True)

    @app.post("/settings/voice/speech", response_class=HTMLResponse)
    def voice_speech(request: Request, speech: str = Form(...)):
        if services.killswitch.is_set:                   # nothing new starts while stopped (M7 F15)
            return settings_page(request, 423, notice=STOPPED_ACTION)
        from prometheus.voice.engines import SPEECH

        if speech not in SPEECH:
            return settings_page(request, 400, voice_error="Unknown speech model.")
        services.settings.voice_speech = speech
        save_settings(services.settings)
        v = services.voice
        if v is not None:
            v.models.speech = speech
            if v.loop is not None:
                v.stop()
            if v.models.missing():
                v.download()                       # fetches the new model, then starts listening again
            elif services.settings.voice_enabled:
                v.start()
        store.audit("user", "voice_speech", {"speech": speech})
        return settings_page(request, saved=True)

    @app.post("/settings/voice/name", response_class=HTMLResponse)
    def voice_name(request: Request, name: str = Form(...)):
        from prometheus.voice.engines import VOICES

        if name not in dict(VOICES):
            return settings_page(request, 400, voice_error="Unknown voice.")
        services.settings.voice_name = name
        save_settings(services.settings)
        if services.voice is not None and services.voice.loop is not None:
            services.voice.stop()                  # restart listening with the new voice
            services.voice.start()
        store.audit("user", "voice_name", {"name": name})
        return settings_page(request, saved=True)

    @app.post("/voice/preview")         # POST + CSRF: it spends ElevenLabs credit and writes files (Q10)
    def voice_preview(engine: str = Form("eleven"), voice: str = Form("")):
        """A short sample of a voice, to hear it before choosing it. Errors come back as plain text to show."""
        from prometheus.config import data_dir

        try:
            if engine == "eleven":
                from prometheus.voice.cloud import api_key, preview_mp3

                key = api_key()
                if not key:
                    return Response("Save your ElevenLabs key first (just above), then try again.", status_code=409,
                                    media_type="text/plain")
                return Response(preview_mp3(key, voice, data_dir() / "voice" / "previews"), media_type="audio/mpeg",
                                headers={"Cache-Control": "private, max-age=86400"})
            from prometheus.voice.cloud import PREVIEW_TEXT
            from prometheus.voice.engines import VoiceModels, kokoro_preview_wav

            models = services.voice.models if services.voice is not None else VoiceModels(data_dir() / "voice")
            return Response(kokoro_preview_wav(models, voice, PREVIEW_TEXT), media_type="audio/wav",
                            headers={"Cache-Control": "private, max-age=86400"})
        except Exception as e:
            from prometheus.voice.engines import VoiceNotReady

            if isinstance(e, (ValueError, PermissionError, VoiceNotReady)):
                return Response(str(e), status_code=400, media_type="text/plain")
            return Response(f"Couldn't make the sample ({type(e).__name__}). Check the internet and try again.",
                            status_code=502, media_type="text/plain")

    @app.post("/settings/voice/engine", response_class=HTMLResponse)
    def voice_engine(request: Request, engine: str = Form(...), eleven_voice: str = Form("")):
        from prometheus.voice.cloud import VOICE_ID

        if engine not in ("auto", "elevenlabs", "local"):
            return settings_page(request, 400, voice_error="Unknown voice engine.")
        eleven_voice = eleven_voice.strip()
        if eleven_voice and not VOICE_ID.match(eleven_voice):
            return settings_page(request, 400, voice_error="That doesn't look like an ElevenLabs voice ID.")
        services.settings.voice_engine = engine
        if eleven_voice:
            services.settings.eleven_voice = eleven_voice
        save_settings(services.settings)
        if services.voice is not None:
            services.voice.restart()
        store.audit("user", "voice_engine", {"engine": engine})
        return settings_page(request, saved=True)

    @app.post("/settings/voice/clap", response_class=HTMLResponse)
    def voice_clap(request: Request, clap: str = Form(""), barge_in: str = Form(""), sensitivity: float = Form(1.0)):
        s = services.settings
        s.voice_clap, s.voice_barge_in = bool(clap), bool(barge_in)
        s.clap_sensitivity = max(0.3, min(3.0, float(sensitivity)))
        save_settings(s)
        if services.voice is not None:
            services.voice.restart()
        store.audit("user", "voice_clap", {"clap": s.voice_clap, "barge_in": s.voice_barge_in})
        return settings_page(request, saved=True)

    @app.post("/settings/voice/autostart", response_class=HTMLResponse)
    def voice_autostart(request: Request, on: str = Form("")):
        from prometheus.launcher import set_autostart

        try:
            set_autostart(bool(on))
        except RuntimeError as e:
            return settings_page(request, 400, voice_error=str(e))
        services.settings.voice_autostart = bool(on)
        save_settings(services.settings)
        store.audit("user", "autostart", {"on": bool(on)})
        return settings_page(request, saved=True)

    @app.post("/settings/autoupdate", response_class=HTMLResponse)
    def set_autoupdate(request: Request, on: str = Form("")):
        services.settings.auto_update = bool(on)
        save_settings(services.settings)
        store.audit("user", "auto_update", {"on": bool(on)})
        return settings_page(request, saved=True)

    @app.post("/settings/obsidian", response_class=HTMLResponse)
    def connect_obsidian(request: Request, folder: str = Form(...), password: str = Form("")):
        from prometheus.safety.paths import extra_root_problem

        denied = _key_gate(request, password)
        if denied is not None:
            return denied
        path = Path(folder.strip().strip('"')).expanduser()
        if not path.is_dir():
            return settings_page(request, 400, obsidian_error=f"{folder} isn't a folder.")
        resolved = path.resolve()
        s = services.settings
        inside_home = services.policy.root_for(resolved) is not None
        if not inside_home:
            problem = extra_root_problem(str(resolved), services.home)
            if problem:
                return settings_page(request, 400, obsidian_error=problem)
            if str(resolved) not in s.extra_folders:
                s.extra_folders.append(str(resolved))
        if services.policy.is_blocked(resolved) and inside_home:
            return settings_page(request, 400, obsidian_error="That folder is in a blocked place.")
        s.obsidian_vault = str(resolved)
        save_settings(s)
        apply_settings(services)
        store.audit("user", "obsidian_connected", {"vault": str(resolved)})
        return settings_page(request, saved=True)

    @app.post("/settings/obsidian/disconnect", response_class=HTMLResponse)
    def disconnect_obsidian(request: Request):
        services.settings.obsidian_vault = ""
        save_settings(services.settings)
        store.audit("user", "obsidian_disconnected", {})
        return settings_page(request, saved=True)

    @app.post("/settings/email", response_class=HTMLResponse)
    def save_email(request: Request, address: str = Form(...), app_password: str = Form(""), password: str = Form("")):
        from prometheus.connectors.email_box import ADDRESS

        denied = _key_gate(request, password)
        if denied is not None:
            return denied
        address = address.strip()
        if not ADDRESS.fullmatch(address):
            return settings_page(request, 400, conn_error="That isn't an email address.")
        if app_password.strip():
            try:
                set_secret("EMAIL_PASSWORD", app_password)
            except ValueError as e:
                return settings_page(request, 400, conn_error=str(e))
        services.settings.email_address, services.settings.email_via = address, ""
        save_settings(services.settings)
        store.audit("user", "email_connected", {"domain": address.rsplit("@", 1)[-1]})
        from prometheus.agents.email_agent import mailbox
        from prometheus.connectors.email_box import EmailError

        try:                                   # try it now, so a wrong password shows up here, not later
            mailbox().search(unread=True, days=3, limit=1)
        except EmailError as e:
            return settings_page(request, conn_error=f"Saved, but the test didn't work: {e}")
        except Exception as e:
            return settings_page(request, conn_error=f"Saved, but I couldn't reach your email ({type(e).__name__}).")
        return settings_page(request, notice=f"Email connected ✓ ({address}). Try asking \"any new mail?\"")

    @app.get("/settings/email/help", response_class=HTMLResponse)
    def email_help(address: str = ""):
        from html import escape

        from prometheus.connectors.email_box import ADDRESS, help_for, hosts_for

        address = address.strip()
        if not ADDRESS.fullmatch(address):
            return HTMLResponse("")
        domain = address.rsplit("@", 1)[-1].lower()
        if domain in ("gmail.com", "googlemail.com"):
            return HTMLResponse("— it's Gmail: <a href=\"#google-signin\">Sign in with Google</a> is easier (no app password).")
        imap, _ = hosts_for(address)
        return HTMLResponse(escape(f"— make one at {help_for(address)}. Server: {imap}."))

    @app.post("/settings/email/google", response_class=HTMLResponse)
    def email_google(request: Request):
        from prometheus.config import get_secret
        from prometheus.connectors.email_box import EmailError
        from prometheus.connectors.gmail import GmailBox

        if not get_secret("GOOGLE_TOKEN"):
            return settings_page(request, 400, conn_error="Sign in with Google first (below).")
        try:
            address = GmailBox().address
        except EmailError as e:
            return settings_page(request, 400, conn_error=str(e))
        except Exception as e:
            return settings_page(request, 400, conn_error=f"Couldn't reach Gmail ({type(e).__name__}).")
        services.settings.email_address, services.settings.email_via = address, "google"
        save_settings(services.settings)
        store.audit("user", "email_connected", {"via": "google"})
        return settings_page(request, notice=f"Gmail connected ✓ ({address}). Try asking \"any new mail?\"")

    @app.post("/settings/email/disconnect", response_class=HTMLResponse)
    def email_disconnect(request: Request):
        services.settings.email_address, services.settings.email_via = "", ""
        save_settings(services.settings)
        store.audit("user", "email_disconnected", {})
        return settings_page(request, notice="Email disconnected.")

    @app.post("/settings/email/cloud", response_class=HTMLResponse)
    def email_cloud(request: Request, on: str = Form("")):
        services.settings.email_cloud_ok = bool(on)
        save_settings(services.settings)
        apply_settings(services)
        store.audit("user", "email_cloud", {"on": bool(on)})
        return settings_page(request, saved=True)

    @app.post("/settings/calendar", response_class=HTMLResponse)
    def save_calendar(request: Request, links: str = Form(...), password: str = Form("")):
        denied = _key_gate(request, password)
        if denied is not None:
            return denied
        urls = [u.strip() for u in links.replace(",", "\n").split() if u.strip()]
        if not urls or not all(u.startswith(("https://", "webcal://")) for u in urls):
            return settings_page(request, 400, conn_error="Calendar links start with https:// (or webcal://).")
        set_secret("CALENDAR_LINKS", "|".join(urls[:5]))
        store.audit("user", "calendar_connected", {"links": len(urls[:5])})
        return settings_page(request, saved=True)

    @app.post("/settings/apps", response_class=HTMLResponse)
    def add_app(request: Request, name: str = Form(...), target: str = Form(...), secret: str = Form(""),
                password: str = Form("")):
        if services.killswitch.is_set:                   # nothing new starts while stopped (M7 F15)
            return settings_page(request, 423, notice=STOPPED_ACTION)
        from prometheus.connectors.manager import NAME, secret_name

        denied = _key_gate(request, password)
        if denied is not None:
            return denied
        name, target = name.strip(), target.strip()[:500]
        if not NAME.fullmatch(name):
            return settings_page(request, 400, conn_error="Use a short name with letters, numbers, spaces or -.")
        kind = "url" if target.startswith(("https://", "http://")) else "command"
        s = services.settings
        s.mcp_servers = [e for e in s.mcp_servers if e.get("name", "").lower() != name.lower()]
        s.mcp_servers.append({"name": name, "kind": kind, "target": target, "enabled": True})
        if secret.strip():
            try:
                set_secret(secret_name(name), secret.strip())
            except ValueError as e:
                return settings_page(request, 400, conn_error=str(e))
        save_settings(s)
        from prometheus.agents import apps_agent

        apps_agent.MANAGER.drop(name)
        try:
            apps_agent.MANAGER.get(name)                 # start it now, so mistakes show at once
        except Exception:
            pass
        store.audit("user", "app_connected", {"name": name, "kind": kind})
        return settings_page(request, saved=True)

    @app.post("/settings/apps/{name}/toggle", response_class=HTMLResponse)
    def toggle_app(request: Request, name: str):
        if services.killswitch.is_set and any(e.get("name") == name and not e.get("enabled")
                                              for e in services.settings.mcp_servers):
            return settings_page(request, 423, notice=STOPPED_ACTION)     # switching one on starts it (M7 F15)
        from prometheus.agents import apps_agent

        for e in services.settings.mcp_servers:
            if e.get("name") == name:
                e["enabled"] = not e.get("enabled")
                if not e["enabled"]:
                    apps_agent.MANAGER.drop(name)
        save_settings(services.settings)
        return settings_page(request, saved=True)

    @app.post("/settings/apps/{name}/remove", response_class=HTMLResponse)
    def remove_app(request: Request, name: str):
        from prometheus.agents import apps_agent
        from prometheus.connectors.manager import secret_name

        services.settings.mcp_servers = [e for e in services.settings.mcp_servers if e.get("name") != name]
        save_settings(services.settings)
        apps_agent.MANAGER.drop(name)
        try:
            delete_secret(secret_name(name))
        except OSError:
            pass
        store.audit("user", "app_removed", {"name": name})
        return settings_page(request, saved=True)

    def _money_categories() -> list[str]:
        from prometheus.money import CATEGORIES

        return [c for c, _ in CATEGORIES] + ["Transfers", "Other"]

    @app.post("/settings/assignments", response_class=HTMLResponse)
    def save_assignments(request: Request, senders: str = Form("")):
        services.settings.assignment_senders = [x.strip()[:80] for x in senders.split(",") if x.strip()][:20]
        save_settings(services.settings)
        store.audit("user", "assignment_settings", {"senders": len(services.settings.assignment_senders)})
        return settings_page(request, saved=True)

    @app.post("/settings/focus", response_class=HTMLResponse)
    def save_focus(request: Request, dnd: str = Form(""), apps: str = Form(""), pomodoro: str = Form(""),
                   work: str = Form("25"), rest: str = Form("5")):
        s = services.settings
        try:
            s.focus_work, s.focus_break = max(5, min(180, int(work))), max(1, min(60, int(rest)))
        except ValueError:
            return settings_page(request, 400, error="Work and break are minutes, like 25 and 5.")
        s.focus_dnd, s.focus_pomodoro = bool(dnd), bool(pomodoro)
        s.focus_apps = [a.strip()[:40] for a in apps.split(",") if a.strip()][:20]
        save_settings(s)
        store.audit("user", "focus_settings", {"apps": len(s.focus_apps)})
        return settings_page(request, saved=True)

    @app.post("/settings/clips", response_class=HTMLResponse)
    def save_clips(request: Request, on: str = Form("")):
        services.settings.clip_on = bool(on)
        save_settings(services.settings)
        store.audit("user", "clip_settings", {"on": bool(on)})
        return settings_page(request, saved=True)

    @app.post("/settings/clips/forget", response_class=HTMLResponse)
    def forget_clips(request: Request):
        if services.clips is not None:
            store._write("DELETE FROM clips")
        store.audit("user", "clips_forget", {})
        return settings_page(request, notice="Forgot everything copied so far.")

    @app.post("/settings/money", response_class=HTMLResponse)
    async def save_money(request: Request):
        form = await request.form()
        budgets = {}
        for i, cat in enumerate(_money_categories()):
            raw = str(form.get(f"budget_{i}", "")).replace(",", "").replace("₹", "").strip()
            if raw:
                try:
                    budgets[cat] = max(0.0, float(raw))
                except ValueError:
                    return settings_page(request, 400, error=f"The {cat} budget should be a number.")
        services.settings.money_on = bool(form.get("on"))
        services.settings.money_budgets = budgets
        save_settings(services.settings)
        store.audit("user", "money_settings", {"budgets": len(budgets)})
        return settings_page(request, saved=True)

    def _backup_view() -> dict:
        import json as _json
        import time as _t

        from prometheus.config import get_secret

        try:
            last = _json.loads(store.kv_get("backup_last") or "null")
        except ValueError:
            last = None
        if last:
            last = {**last, "when_text": _t.strftime("%d %b %Y %H:%M", _t.localtime(last["when"])),
                    "mb": f"{last['bytes'] / 1024 ** 2:.1f}"}
        return {"sync_status": store.kv_get("sync_status") or "", "sync_key_set": bool(get_secret("SYNC_TOKEN")),
                "cloudroom_key_set": bool(get_secret("CLOUDROOM_TOKEN")),
                "cloudroom_on": bool(getattr(services, "runtime", None) and services.runtime.get("cloudroom")),
                "backup_ready": bool(get_secret("BACKUP_KEY")), "backup_last": last,
                "backup_error": store.kv_get("backup_error") or ""}

    @app.post("/settings/phone/pair", response_class=HTMLResponse)
    def phone_pair(request: Request, target: str = Form(""), code: str = Form("")):
        if services.killswitch.is_set:                   # nothing new starts while stopped (M7 F15)
            return settings_page(request, 423, notice=STOPPED_ACTION)
        from prometheus.connectors.android import Phone, PhoneError

        try:
            said = Phone().pair(target.strip(), code.strip())
        except PhoneError as e:
            return settings_page(request, 400, phone_error=str(e))
        return settings_page(request, notice=said + " Now connect (step 2).")

    @app.post("/settings/phone/connect", response_class=HTMLResponse)
    def phone_connect(request: Request, target: str = Form("")):
        if services.killswitch.is_set:                   # nothing new starts while stopped (M7 F15)
            return settings_page(request, 423, notice=STOPPED_ACTION)
        from prometheus.connectors.android import Phone, PhoneError

        try:
            said = Phone().connect(target.strip())
        except PhoneError as e:
            return settings_page(request, 400, phone_error=str(e))
        services.settings.phone_target = target.strip()
        save_settings(services.settings)
        store.audit("user", "phone_connected", {})
        return settings_page(request, notice=said)

    @app.post("/settings/phone/mobile-mcp", response_class=HTMLResponse)
    def phone_connect_mobile_mcp(request: Request, target: str = Form(""), password: str = Form("")):
        from prometheus.agents import apps_agent
        from prometheus.connectors.manager import MOBILE_MCP_NAME, MOBILE_MCP_TARGET, ensure_mobile_mcp

        cmd = (target or "").strip()[:500] or MOBILE_MCP_TARGET
        if cmd != MOBILE_MCP_TARGET:            # another program, started on every phone action: the password first
            denied = _key_gate(request, password)
            if denied is not None:
                return denied
        ensure_mobile_mcp(services.settings, target=cmd, enable=True)
        save_settings(services.settings)
        if apps_agent.MANAGER is not None:
            apps_agent.MANAGER.drop(MOBILE_MCP_NAME)
        store.audit("user", "app_connected", {"name": MOBILE_MCP_NAME, "kind": "command"})
        return settings_page(request, notice="Connected mobile-mcp under Other apps (MCP).")

    @app.post("/settings/cloudroom", response_class=HTMLResponse)
    def save_cloudroom(request: Request, url: str = Form(""), key: str = Form(""), password: str = Form("")):
        """Cloudroom (M6 6.2): the Render address and its key. Saved behind the password, then connected at once."""
        denied = _key_gate(request, password)
        if denied is not None:
            return denied
        url = url.strip().rstrip("/")
        if url and not re.fullmatch(r"https://[A-Za-z0-9.-]+(:\d+)?", url):
            return settings_page(request, 400, error="The Cloudroom address looks like https://your-room.onrender.com")
        from prometheus import config as _cfg

        if key.strip():
            try:
                _cfg.set_secret("CLOUDROOM_TOKEN", key.strip())
            except ValueError as e:
                return settings_page(request, 400, error=str(e))
        services.settings.cloudroom_url = url
        save_settings(services.settings)
        store.audit("user", "cloudroom", {"set": bool(url)})
        from prometheus.app import connect_cloudroom

        if url and connect_cloudroom(services):
            return settings_page(request, notice="Cloudroom is connected. Ask for a script to run in Cloudroom.")
        return settings_page(request, notice="Saved." if not url else "Saved, but the Cloudroom key is missing.")

    @app.post("/settings/cloud", response_class=HTMLResponse)
    def save_cloud(request: Request, url: str = Form(""), key: str = Form(""), password: str = Form("")):
        if services.killswitch.is_set:                   # nothing new starts while stopped (M7 F15)
            return settings_page(request, 423, notice=STOPPED_ACTION)
        denied = _key_gate(request, password)
        if denied is not None:
            return denied
        url = url.strip().rstrip("/")
        if url and not re.fullmatch(r"https://[A-Za-z0-9.-]+(:\d+)?", url):
            return settings_page(request, 400, error="The cloud address looks like https://name.your-tailnet.ts.net")
        if key.strip():
            try:
                set_secret("SYNC_TOKEN", key.strip())
            except ValueError as e:
                return settings_page(request, 400, error=str(e))
        services.settings.cloud_url = url
        save_settings(services.settings)
        store.audit("user", "cloud_copy", {"set": bool(url)})
        if url and services.sync is not None:
            return settings_page(request, notice=services.sync.once() or "Saved.")
        return settings_page(request, saved=True)

    @app.post("/settings/cloud/sync", response_class=HTMLResponse)
    def cloud_sync_now(request: Request):
        if services.killswitch.is_set:                   # nothing new starts while stopped (M7 F15)
            return settings_page(request, 423, notice=STOPPED_ACTION)
        said = services.sync.once() if services.sync is not None else ""
        return settings_page(request, notice=said or "Add the cloud address and sync key first.")

    @app.post("/settings/backup/setup", response_class=HTMLResponse)
    def backup_setup(request: Request):
        from prometheus import backup
        from prometheus.config import get_secret

        if get_secret("BACKUP_KEY"):
            return settings_page(request, 400, error="Backups are already set up.")
        code = backup.set_up()
        services.settings.backup_on = True
        save_settings(services.settings)
        store.audit("user", "backup_setup", {})
        return settings_page(request, backup_code=code)

    @app.post("/settings/backup", response_class=HTMLResponse)
    def backup_toggle(request: Request, on: str = Form("")):
        services.settings.backup_on = bool(on)
        save_settings(services.settings)
        return settings_page(request, saved=True)

    @app.post("/settings/backup/now", response_class=HTMLResponse)
    def backup_now(request: Request):
        if services.killswitch.is_set:                   # nothing new starts while stopped (M7 F15)
            return settings_page(request, 423, notice=STOPPED_ACTION)
        import threading as _th

        from prometheus import backup

        def work():
            try:
                store.kv_set("backup_error", "")
                backup.run(services)
                store.audit("user", "backup_now", {"ok": True})                    # M7 F18
            except Exception as e:
                store.kv_set("backup_error", f"{type(e).__name__}: {str(e)[:200]}")
                store.audit("user", "backup_now", {"ok": False, "error": type(e).__name__})

        from prometheus.runtime import start_job

        start_job("backup", "Backup now", work, name="prometheus-backup")
        return settings_page(request, notice="Backing up in the background. Refresh in a minute to see it.")

    @app.post("/settings/research-brain", response_class=HTMLResponse)
    def research_brain(request: Request, brain: str = Form(...)):
        from prometheus.models.router import RESEARCH_BRAINS

        if brain not in RESEARCH_BRAINS:
            return settings_page(request, 400, error="Unknown research brain.")
        services.settings.research_brain = brain
        save_settings(services.settings)
        apply_settings(services)
        store.audit("user", "research_brain", {"brain": brain})
        return settings_page(request, saved=True)

    @app.post("/settings/study", response_class=HTMLResponse)
    def save_study(request: Request, cloud: str = Form(""), reminder: str = Form("")):
        reminder = reminder.strip()
        if reminder and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", reminder):
            return settings_page(request, 400, error="Times look like 18:00.")
        services.settings.study_cloud, services.settings.study_reminder = bool(cloud), reminder
        save_settings(services.settings)
        store.audit("user", "study_settings", {"cloud": bool(cloud)})
        return settings_page(request, saved=True)

    @app.post("/settings/notifications", response_class=HTMLResponse)
    async def save_notifications(request: Request):
        form = await request.form()
        on = set(form.getlist("on"))
        s = services.settings
        for name in ("notify_tasks", "notify_waiting", "notify_briefing", "notify_repo", "notify_updates", "tray"):
            setattr(s, name, name in on)
        save_settings(s)
        store.audit("user", "notifications", {"on": sorted(on)})
        return settings_page(request, saved=True)

    @app.post("/settings/quiet-hours", response_class=HTMLResponse)
    def save_quiet_hours(request: Request, start: str = Form("23"), end: str = Form("7")):
        try:
            a, b = int(start), int(end)
        except ValueError:
            return settings_page(request, saved=False)
        if not (0 <= a <= 23 and 0 <= b <= 23):
            return settings_page(request, saved=False)
        services.settings.helper_quiet_from, services.settings.helper_quiet_to = a, b
        save_settings(services.settings)
        store.audit("user", "quiet_hours", {"from": a, "to": b})
        return settings_page(request, saved=True)

    @app.post("/settings/safety-check", response_class=HTMLResponse)
    def safety_check(request: Request):
        import threading as _th

        from prometheus import redteam

        if not getattr(services, "_redteam_running", False):
            def work():
                services._redteam_running = True
                try:
                    redteam.run_all(services.orchestrator, store)
                finally:
                    services._redteam_running = False

            from prometheus.runtime import start_job

            start_job("safety_check", "Safety check", work, name="prometheus-safety-check")
        store.audit("user", "safety_check", {})
        return settings_page(request, notice="Safety check started. Refresh this page in a minute for the results.")

    @app.post("/settings/read-files", response_class=HTMLResponse)
    def read_files_now(request: Request):
        if services.file_index is not None:
            services.file_index.read_now()
            store.audit("user", "read_files_now", {})
        return settings_page(request, notice="Reading your files in the background. Searching works as it goes.")

    @app.post("/settings/briefing", response_class=HTMLResponse)
    def save_briefing(request: Request, morning: str = Form("08:00"), evening: str = Form("21:00"),
                      morning_on: str = Form(""), evening_on: str = Form(""), place: str = Form(""),
                      senders: str = Form("")):
        times = [t.strip() for t in (morning, evening)]
        if not all(re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t) for t in times):
            return settings_page(request, 400, error="Times look like 08:00 or 21:30.")
        s = services.settings
        s.briefing_morning, s.briefing_evening = times
        s.briefing_morning_on, s.briefing_evening_on = bool(morning_on), bool(evening_on)
        s.weather_place = " ".join(place.split())[:80]
        s.email_alert_senders = [x.strip()[:80] for x in senders.split(",") if x.strip()][:30]
        save_settings(s)
        store.audit("user", "briefing", {"morning": s.briefing_morning, "evening": s.briefing_evening})
        return settings_page(request, saved=True)

    @app.post("/settings/webhook/new", response_class=HTMLResponse)
    def new_webhook(request: Request, password: str = Form("")):
        denied = _again(request, password, "new webhook address")
        if denied is not None:
            return denied
        import secrets as _secrets

        from prometheus.config import set_secret

        set_secret("WEBHOOK_TOKEN", _secrets.token_urlsafe(24))     # kept with the keys, not in settings.json (R-19)
        services.settings.webhook_token = ""
        save_settings(services.settings)
        store.audit("user", "webhook_new", {})
        return settings_page(request, saved=True)

    @app.post("/settings/watch", response_class=HTMLResponse)
    def set_watch(request: Request, key: str = Form(...), on: str = Form("")):
        if key not in ("watch_battery", "watch_disk", "watch_cpu"):
            return Response(status_code=400)
        setattr(services.settings, key, bool(on))
        save_settings(services.settings)
        store.audit("user", "watcher", {"key": key, "on": bool(on)})
        return settings_page(request, saved=True)

    @app.post("/settings/watch/folder", response_class=HTMLResponse)
    def watch_folder(request: Request, path: str = Form(...), goal: str = Form("")):
        from prometheus.agents.files import resolve_place
        from prometheus.safety.paths import PathBlocked

        folder = resolve_place(path.strip()[:400], services.home)
        try:
            folder = services.policy.check_read(folder)
        except PathBlocked as e:
            return settings_page(request, 400, error=str(e))
        if not folder.is_dir():
            return settings_page(request, 400, error=f"{folder} isn't a folder.")
        s = services.settings
        s.watch_folders = [w for w in s.watch_folders if w.get("path") != str(folder)]
        s.watch_folders.append({"path": str(folder), "goal": " ".join(goal.split())[:300]})
        save_settings(s)
        store.audit("user", "watch_folder", {"path": str(folder)})
        return settings_page(request, saved=True)

    @app.post("/settings/watch/folder/remove", response_class=HTMLResponse)
    def unwatch_folder(request: Request, path: str = Form(...)):
        services.settings.watch_folders = [w for w in services.settings.watch_folders if w.get("path") != path]
        save_settings(services.settings)
        return settings_page(request, saved=True)

    google_pending: dict = {}

    @app.post("/settings/google", response_class=HTMLResponse)
    def save_google(request: Request, client_id: str = Form(...), client_secret: str = Form(...), password: str = Form("")):
        denied = _key_gate(request, password)
        if denied is not None:
            return denied
        cid, csecret = client_id.strip(), client_secret.strip()
        if not re.fullmatch(r"[\w.-]+\.apps\.googleusercontent\.com", cid) or not re.fullmatch(r"[\w-]{10,100}", csecret):
            return settings_page(request, 400, conn_error="That doesn't look like a Google Desktop client ID and secret.")
        set_secret("GOOGLE_CLIENT", f"{cid}|{csecret}")
        store.audit("user", "google_client", {})
        return settings_page(request, saved=True)

    @app.post("/google/start")
    def google_start(request: Request):
        import webbrowser

        from prometheus.connectors.google import GoogleError, start_sign_in

        host = request.url.hostname if request.url.hostname in ("127.0.0.1", "localhost") else "127.0.0.1"
        try:
            url, pending = start_sign_in(f"http://{host}:{request.url.port or services.settings.port}/google/callback")
        except GoogleError as e:
            return Response(str(e), status_code=400)
        google_pending.clear()
        google_pending.update(pending)
        webbrowser.open(url)
        return Response("Google sign-in opened in your browser.", status_code=200)

    @app.get("/google/callback", response_class=HTMLResponse)
    def google_callback(request: Request, state: str = "", code: str = "", error: str = ""):
        import hmac as _hmac

        from prometheus.connectors.google import GoogleError, finish_sign_in

        expected = google_pending.get("state", "")
        if error or not code or not expected or not _hmac.compare_digest(state, expected) \
                or time.time() - google_pending.get("made", 0) > 600:
            return HTMLResponse("<p>That Google sign-in didn't work. Try again from Prometheus Settings.</p>", 400)
        try:
            finish_sign_in(code, dict(google_pending))
        except GoogleError as e:
            return HTMLResponse(f"<p>{e}</p>", 400)
        google_pending.clear()
        store.audit("user", "google_connected", {})
        return HTMLResponse("<p>Google is connected. You can close this tab and go back to Prometheus.</p>")

    @app.post("/settings/free", response_class=HTMLResponse)
    def set_free(request: Request, on: str = Form("")):
        s = services.settings
        s.free_no_key = bool(on)
        save_settings(s)
        apply_settings(services)
        store.audit("user", "free_no_key", {"on": s.free_no_key})
        return settings_page(request, saved=True)

    @app.post("/settings/keys/delete", response_class=HTMLResponse)
    def remove_key(request: Request, name: str = Form(...), password: str = Form("")):
        if name not in KEY_NAMES:
            return settings_page(request, 400, key_error="Unknown key.")
        denied = _key_gate(request, password)
        if denied is not None:
            return denied
        try:
            delete_secret(name)
        except OSError:
            return settings_page(request, 500, key_error="The key file is busy. Try again in a moment.")
        services.router.clear_rest()
        apply_settings(services)
        store.audit("user", "key_removed", {"name": name})
        return settings_page(request, key_saved="")

    @app.post("/kill")
    def kill():
        """Stop everything: running tasks stop, and every background job, watcher, sync and connection stays
        paused (even after a restart) until Resume."""
        services.killswitch.trigger("Stopped by the user")
        services.settings.paused = True
        save_settings(services.settings)
        if services.voice is not None:          # Stop all switches the microphone off too (laptop test)
            services.voice.stop()
        store.audit("user", "kill", {"stopped": services.killswitch.last_report[:40]})
        return HTMLResponse("")

    @app.post("/kill/reset")
    def kill_reset(request: Request, password: str = Form("")):
        from prometheus.safety import again

        status, said = again.check(request, services, password, "resume after Stop all")    # M7: password again
        if status:
            return JSONResponse({"error": said}, status_code=status)
        services.killswitch.reset()
        services.settings.paused = False
        save_settings(services.settings)
        if services.voice is not None:
            services.voice.start_if_enabled()
        store.audit("user", "kill_reset", {})
        return HTMLResponse("")

    @app.post("/settings/paid-yes", response_class=HTMLResponse)
    def set_paid_yes(request: Request, on: str = Form(""), password: str = Form("")):
        if not on and services.settings.paid_needs_yes:          # paid AI without asking: password again (M7)
            denied = _again(request, password, "paid AI without asking")
            if denied is not None:
                return denied
        services.settings.paid_needs_yes = bool(on)
        save_settings(services.settings)
        apply_settings(services)
        store.audit("user", "paid_needs_yes", {"on": bool(on)})
        return settings_page(request, saved=True)

    @app.post("/settings/feature", response_class=HTMLResponse)
    def set_feature(request: Request, key: str = Form(...), on: str = Form("")):
        from prometheus.features import BY_KEY, set_on

        if key not in BY_KEY:
            return settings_page(request, 400, key_error="Unknown feature.")
        from prometheus import features as _features
        from prometheus import undo

        old = _features.on(services.settings, key)
        if old != bool(on):
            undo.record(store, "feature", f"switched {'on' if on else 'off'}: {BY_KEY[key].label}",
                        {"key": key, "old": old})
        set_on(services.settings, key, bool(on))
        save_settings(services.settings)
        apply_settings(services)
        store.audit("user", "feature", {"key": key, "on": bool(on)})
        return HTMLResponse("")

    @app.post("/settings/practice/run", response_class=HTMLResponse)
    def practice_run(request: Request):
        from prometheus import practice

        try:
            result = practice.describe(practice.run(services.orchestrator))
        except Exception as e:
            result = f"The practice tests couldn't run: {type(e).__name__}."
        store.audit("user", "practice_run", {})
        return HTMLResponse(f'<p class="muted" style="margin:0">{__import__("html").escape(result)}</p>')

    from prometheus.web.pages_v3 import register_pages
    register_pages(app, services, shell)            # M2.2: Tasks and the other new-look pages
