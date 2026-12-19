"""FastAPI app: login wall, CSRF check, and the routes."""
from __future__ import annotations

import html
import hashlib
import hmac
import json
from contextlib import asynccontextmanager

from fastapi import FastAPI, Form, Request
from starlette.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from prometheus.app import Services
from prometheus.auth import DEVICE_SECONDS, DeviceTokens, LoginLimiter, Sessions, verify_password

SESSION_COOKIE = "prom_session"
DEVICE_COOKIE = "prom_device"        # M7 7.6: "Remember this device"
CSRF_COOKIE = "csrf_token"
OPEN_PATHS = ("/login", "/healthz", "/google/callback", "/manifest.webmanifest", "/sw.js")
MANIFEST = {"name": "Prometheus", "short_name": "Prometheus", "start_url": "/", "scope": "/", "display": "standalone",
            "background_color": "#0B0B10", "theme_color": "#0B0B10", "description": "Your own AI assistant",
            "icons": [{"src": "/static/icon-192.png", "sizes": "192x192", "type": "image/png"},
                      {"src": "/static/icon-512.png", "sizes": "512x512", "type": "image/png"},
                      {"src": "/static/icon-maskable.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}]}
APP_ID = "prometheus"


def _login_page(message: str = "") -> str:
    """The login screen in the v3 look: the orbital sphere above a small card (colours from tokens.css)."""
    note = f'<p class="login-error" role="alert">{html.escape(message)}</p>' if message else ""
    return ("<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width, initial-scale=1'><title>Prometheus</title>"
            "<link rel='icon' type='image/png' href='/static/favicon.png'><link rel='manifest' href='/manifest.webmanifest'>"
            "<meta name='theme-color' content='#0B0B10'><link rel='apple-touch-icon' href='/static/icon-192.png'>"
            "<link rel='stylesheet' href='/static/v3/tokens.css'><link rel='stylesheet' href='/static/v3/theme.css'>"
            "<script src='/static/v3/sphere.js' defer></script></head>"
            "<body class='login-page'><main class='login'>"
            "<canvas class='login-sphere' data-sphere='hero' aria-hidden='true'></canvas>"
            "<form class='login-card' method='post' action='/login'>"
            "<h1>Prometheus</h1><p class='muted'>Your own AI assistant</p>" + note +
            "<label for='password'>Password</label>"
            "<input id='password' type='password' name='password' autocomplete='current-password' autofocus required>"
            "<label class='remember'><input type='checkbox' name='remember'> Remember this device</label>"
            "<button type='submit'>Log in</button></form></main></body></html>")


def device_name(user_agent: str) -> str:
    """A short, plain name for the device list, from the browser's own words ("Chrome on Windows")."""
    ua = user_agent or ""
    os_name = next((n for key, n in (("Windows", "Windows"), ("Android", "Android"), ("iPhone", "iPhone"),
                                      ("iPad", "iPad"), ("Mac OS", "Mac"), ("Linux", "Linux")) if key in ua), "")
    browser = next((n for key, n in (("Edg/", "Edge"), ("OPR/", "Opera"), ("Firefox/", "Firefox"), ("Chrome/", "Chrome"),
                                      ("Safari/", "Safari")) if key in ua), "")
    if browser and os_name:
        return f"{browser} on {os_name}"
    return browser or os_name or "Unknown device"


def _security_page(rows: list[dict], current: str | None) -> str:
    import time as _time
    from datetime import datetime

    def when(ts: float) -> str:
        return datetime.fromtimestamp(ts).strftime("%d %b %Y, %H:%M") if ts else "never"

    items = "".join(
        f"<li data-device='{html.escape(r['id'])}'><span><b>{html.escape(r['name'])}</b>"
        f"{' <em>(this device)</em>' if r['id'] == current else ''}<br>"
        f"<small class='muted'>Last used {when(r['last_used'])}</small></span>"
        f"<button type='button' onclick=\"promDevice('/security/devices/{html.escape(r['id'])}/remove')\">Remove</button></li>"
        for r in rows) or "<li class='muted'>No remembered devices.</li>"
    return ("<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width, initial-scale=1'><title>Security · Prometheus</title>"
            "<link rel='icon' type='image/png' href='/static/favicon.png'>"
            "<link rel='stylesheet' href='/static/v3/tokens.css'><link rel='stylesheet' href='/static/v3/theme.css'>"
            "</head><body class='login-page'><main class='login'><section class='login-card security-card'>"
            "<h1>Security</h1><p class='muted'>Devices that stay logged in for 30 days. Changing your password "
            "logs all of them out.</p><ul class='device-list'>" + items + "</ul>"
            "<button type='button' onclick=\"promDevice('/security/logout-all', '/login')\">Log out everywhere</button>"
            "<hr><h2>Has my password leaked?</h2>"
            "<p class='muted'>Only the first 5 characters of a SHA-1 fingerprint are sent to Have I Been Pwned "
            "(padded). Your password stays on this laptop and is never saved or logged.</p>"
            "<form id='pwned-form' onsubmit='return promPwned(this)'>"
            "<label for='leak-password'>Password to check</label>"
            "<input id='leak-password' type='password' name='password' autocomplete='off' required>"
            "<button type='submit'>Check if password leaked</button></form>"
            "<p id='pwned-result' role='status' class='muted'></p>"
            "<p><a class='muted' href='/'>Back to Prometheus</a></p></section></main>"
            "<script>function promCsrf(){var m=document.cookie.match(/(?:^|; )csrf_token=([^;]+)/);"
            "return m?decodeURIComponent(m[1]):'';}"
            "function promDevice(url, to){"
            "fetch(url,{method:'POST',headers:{'X-CSRF-Token':promCsrf()}})"
            ".then(function(){location.href=to||'/security'});}"
            "function promPwned(form){var inp=form.password, out=document.getElementById('pwned-result');"
            "var body=new URLSearchParams({password:inp.value}); inp.value=''; out.textContent='Checking...';"
            "fetch('/security/pwned',{method:'POST',headers:{'X-CSRF-Token':promCsrf()},body:body})"
            ".then(function(r){return r.json().catch(function(){return {message:'Check failed.'};});})"
            ".then(function(d){out.textContent=d.message||'Check failed.';}); return false;}</script></body></html>")


def describe_hook(github_event: str, data: dict) -> tuple[str, str]:
    """A short sentence from a webhook: GitHub test runs and pushes are understood, anything else shown as text."""
    data = data if isinstance(data, dict) else {"text": str(data)}
    repo = str((data.get("repository") or {}).get("full_name", "")) if isinstance(data.get("repository"), dict) else ""
    if github_event == "workflow_run":
        run = data.get("workflow_run") or {}
        if data.get("action") != "completed":
            return "GitHub", f"{run.get('name', 'A check')} started on {repo}."
        verdict = {"success": "passed", "failure": "failed", "cancelled": "was cancelled"}.get(run.get("conclusion"),
                                                                                            run.get("conclusion", "ended"))
        return "GitHub", f"{run.get('name', 'Tests')} {verdict} on {repo} ({run.get('head_branch', '')})."
    if github_event == "push":
        return "GitHub", f"New push to {repo}: {str((data.get('head_commit') or {}).get('message', ''))[:120]}"
    if github_event:
        return "GitHub", f"{github_event.replace('_', ' ')} on {repo}."
    for key in ("text", "message", "title", "content"):
        if data.get(key):
            return str(data.get("source") or "Webhook")[:40], str(data[key])
    return "Webhook", json.dumps(data)[:300]


def _say_whats_new(services) -> None:
    """Just restarted after an update: say which version this is and what's new, once."""
    store = services.store
    if not store.kv_get("just_updated"):
        return
    store.kv_set("just_updated", "")
    from prometheus.launcher import CODE_DIR, version

    news = []
    try:
        lines = (CODE_DIR / "CHANGELOG.md").read_text(encoding="utf-8").splitlines()
        start = next(i for i, l in enumerate(lines) if l.startswith("## "))
        for l in lines[start + 1:]:
            if l.startswith("## "):
                break
            if l.startswith("- "):
                news.append(l[2:].split(":")[0][:90])
    except (OSError, StopIteration):
        pass
    text = f"Prometheus updated itself to version {version()}." + (
        " What's new: " + "; ".join(news[:6]) + "." if news else "")
    try:
        chat = services.watchers.alerts_chat() if services.watchers is not None else store.create_chat("Prometheus alerts")
        store.add_message(chat, "assistant", text, "update")
        services.notify("update", text[:200])
    except Exception:
        pass


def create_app(services: Services, background: bool = False) -> FastAPI:
    from prometheus.logfilter import install_log_redaction

    install_log_redaction()                  # the webhook token never shows in the access log (M3 B3)

    @asynccontextmanager
    async def lifespan(_app):
        if services.voice is not None:          # listening for "Prometheus" lives as long as the app
            services.voice.start_if_enabled()
        _say_whats_new(services)
        if services.daily is not None:          # end of each day: repo of the day, then updating
            services.daily.start(background=background)
        if services.reminders is not None:
            services.reminders.start()
        if services.watchers is not None:
            services.watchers.start()
        if services.briefing is not None:
            services.briefing.start()
        cloud = getattr(services.settings, "role", "laptop") == "cloud"
        if services.file_index is not None and not cloud:      # the cloud copy has no files, photos or clipboard
            services.file_index.start()
        if services.photos is not None and not cloud:
            services.photos.start()
        if services.clips is not None and not cloud:
            services.clips.start()
        if services.sync is not None and not cloud:
            services.sync.start()
        if getattr(services, "laptop_jobs", None) is not None and not cloud:
            services.laptop_jobs.start()
        if getattr(services, "phone_waiter", None) is not None:
            services.phone_waiter.start()
        if services.photos is not None and cloud:
            services.photos.start()            # on the cloud copy: only photos sent from the phone
        if services.focus is not None:
            services.focus.start_clock()
        if getattr(services, "resumer", None) is not None:
            services.resumer.start()
        yield
        if getattr(services, "resumer", None) is not None:
            services.resumer.stop()
        if getattr(services, "phone_waiter", None) is not None:
            services.phone_waiter.stop()
        if services.focus is not None:
            services.focus.stop_clock()
        if services.clips is not None:
            services.clips.stop()
        if services.file_index is not None:
            services.file_index.stop()
        if services.photos is not None:
            services.photos.stop()
        if services.watchers is not None:
            services.watchers.stop()
        if services.reminders is not None:
            services.reminders.stop()
        if services.daily is not None:
            services.daily.stop()
        if services.voice is not None:
            services.voice.stop()
        if services.browser is not None:
            services.browser.close()

    app = FastAPI(title="Prometheus", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.services = services
    sessions, limiter = Sessions(), LoginLimiter()
    from prometheus.config import data_dir, load_settings
    devices = DeviceTokens(data_dir() / "devices.json")
    app.state.sessions = sessions
    app.state.devices = devices

    def current_password_hash() -> str:
        """The password in use now. `prometheus init` in a terminal changes settings.json while this runs, so the
        file wins when it has a password; otherwise the settings this copy started with."""
        try:
            if (data_dir() / "settings.json").exists():
                saved = load_settings().password_hash
                if saved:
                    return saved
        except Exception:
            pass
        return services.settings.password_hash

    _password = {"stamp": (), "hash": services.settings.password_hash}

    def password_now() -> str:
        """The password in use now, read again only when settings.json changes. When it changed (`prometheus init`
        or `--reset` in a terminal while this runs), every open session ends at once, so a reset after a stolen
        password locks the thief out without a restart (M7 review Q41)."""
        try:
            st = (data_dir() / "settings.json").stat()
            stamp = (st.st_mtime_ns, st.st_size)
        except OSError:
            stamp = None
        if stamp != _password["stamp"]:
            now = current_password_hash()
            _password["stamp"] = stamp
            if now != _password["hash"]:
                _password["hash"] = now
                if now:
                    services.settings.password_hash = now   # "password again" checks use it too (Q46)
                sessions.drop_all()
                try:
                    services.store.audit("system", "sessions_ended", {"why": "the password changed"})
                except Exception:                       # noqa: BLE001 - the record never blocks this
                    pass
        return _password["hash"]

    def start_session(request: Request, resp: Response) -> None:
        sid, csrf = sessions.create()
        secure = request.url.scheme == "https" or request.headers.get("x-forwarded-proto", "").lower() == "https"
        resp.set_cookie(SESSION_COOKIE, sid, httponly=True, samesite="strict", max_age=12 * 3600, secure=secure)
        resp.set_cookie(CSRF_COOKIE, csrf, httponly=False, samesite="strict", max_age=12 * 3600, secure=secure)
    app.state.limiter = limiter

    @app.middleware("http")
    async def guard(request: Request, call_next):
        path = request.url.path
        if path in OPEN_PATHS or path.startswith(("/static/", "/hooks/", "/api/remote/")) or path in (
                "/hooks", "/api/mcp", "/api/sync", "/api/notify", "/api/laptop-jobs"):
            # hooks and the tool server check their own secret
            return await call_next(request)
        password_now()                                   # a password changed in a terminal ends open sessions (Q41)
        csrf = sessions.get(request.cookies.get(SESSION_COOKIE))
        if csrf is None:
            if request.headers.get("HX-Request") or request.method != "GET":
                return Response(status_code=401)
            device_id = devices.check(request.cookies.get(DEVICE_COOKIE), current_password_hash())
            if device_id:
                here = request.url.path
                if not here.startswith("/") or here.startswith(("//", "/\\")):
                    here = "/"                           # never to another site, e.g. "//evil.example" (review Q55)
                keep = here == request.url.path and request.url.query
                resp = RedirectResponse(here + ("?" + request.url.query if keep else ""), status_code=303)
                start_session(request, resp)             # a remembered device: a fresh 12 hours, same page
                try:                                     # recorded like a typed login (M7 review Q20)
                    name = next((d["name"] for d in devices.devices(current_password_hash())
                                 if d["id"] == device_id), "")
                    services.store.audit("user", "login", {"client": _client_ip(request), "device": name,
                                                           "how": "remembered device"})
                except Exception:                        # noqa: BLE001 - the record never blocks a login
                    pass
                return resp
            resp = RedirectResponse("/login", status_code=303)
            if request.cookies.get(DEVICE_COOKIE):
                resp.delete_cookie(DEVICE_COOKIE)         # removed, expired or from before a password change
            return resp
        if request.method not in ("GET", "HEAD"):
            sent = request.headers.get("X-CSRF-Token", "")
            if not hmac.compare_digest(sent, csrf):
                return Response("CSRF check failed", status_code=403)
        request.state.csrf = csrf
        from prometheus.memory.store import AUDIT_WHO

        # every record entry made for this request says which browser session and device it came from (M7 7.3)
        sid = hashlib.sha256((request.cookies.get(SESSION_COOKIE) or "").encode()).hexdigest()[:8]
        host = request.client.host if request.client else "?"
        if host in ("127.0.0.1", "::1") and request.headers.get("x-forwarded-for"):
            host = request.headers["x-forwarded-for"].split(",")[-1].strip()[:64] + " (via the cloud copy)"
        token = AUDIT_WHO.set(f"browser {sid} · {host} · {device_name(request.headers.get('user-agent', ''))}")
        try:
            return await call_next(request)
        finally:
            AUDIT_WHO.reset(token)

    @app.get("/login", response_class=HTMLResponse)
    def login_form():
        return _login_page()

    def _client_ip(request: Request) -> str:
        client = request.client.host if request.client else "unknown"
        if client in ("127.0.0.1", "::1"):
            fwd = request.headers.get("x-forwarded-for", "").split(",")[-1].strip()[:64]
            client = fwd or client
        return client

    @app.post("/login")
    def login(request: Request, password: str = Form(""), remember: str = Form("")):
        client = _client_ip(request)
        if not limiter.attempt(client):
            return HTMLResponse(_login_page("Too many tries. Wait 5 minutes."), status_code=429)
        current = password_now()                         # the password in use now, not the one at start (Q41)
        if not current or not verify_password(password, current):
            return HTMLResponse(_login_page("Wrong password."), status_code=401)
        limiter.reset(client)
        resp = RedirectResponse("/", status_code=303)
        start_session(request, resp)
        if remember:
            secure = request.url.scheme == "https" or request.headers.get("x-forwarded-proto", "").lower() == "https"
            token = devices.issue(device_name(request.headers.get("user-agent", "")), current_password_hash())
            resp.set_cookie(DEVICE_COOKIE, token, httponly=True, samesite="strict", max_age=DEVICE_SECONDS, secure=secure)
        services.store.audit("user", "login", {"client": client, "remembered": bool(remember)})
        return resp

    @app.post("/logout")
    def logout(request: Request):
        sessions.drop(request.cookies.get(SESSION_COOKIE))
        mine = _device_id(request)
        if mine:
            devices.remove(mine)                          # logging out here forgets this device too
        resp = RedirectResponse("/login", status_code=303)
        resp.delete_cookie(SESSION_COOKIE)
        resp.delete_cookie(DEVICE_COOKIE)
        resp.delete_cookie(CSRF_COOKIE)
        return resp

    def _device_id(request: Request) -> str | None:
        token = request.cookies.get(DEVICE_COOKIE)
        if not token:
            return None
        import hashlib
        return hashlib.sha256(token.encode("utf-8")).hexdigest()[:16]

    @app.get("/security", response_class=HTMLResponse)
    def security_page(request: Request):
        return _security_page(devices.devices(current_password_hash()), _device_id(request))

    @app.post("/security/devices/{device_id}/remove")
    def security_remove_device(device_id: str):
        names = {d["id"]: d["name"] for d in devices.devices(current_password_hash())}
        if not devices.remove(device_id):
            return Response("No such device.", status_code=404)
        services.store.audit("user", "device_removed", {"device": names.get(device_id, "unknown device")})
        return Response(status_code=200)

    @app.post("/security/logout-all")
    def security_logout_all():
        names = [d["name"] for d in devices.devices(current_password_hash())]
        devices.clear()
        sessions.drop_all()
        services.store.audit("user", "logout_everywhere", {"devices": names})
        return Response(status_code=200)

    @app.post("/security/pwned")
    def security_pwned(request: Request, password: str = Form("")):
        from prometheus.safety import pwned

        if services.killswitch.is_set:                  # stopped means nothing goes out (M7 review Q25)
            return JSONResponse({"ok": False, "message": "Everything is stopped, so nothing was checked. Press Resume "
                                 "first."}, status_code=423)
        client_key = "pwned:" + _client_ip(request)
        if not limiter.attempt(client_key):
            return JSONResponse({"ok": False, "message": "Too many checks. Wait 5 minutes and try again."}, status_code=429)
        if not password:
            return JSONResponse({"ok": False, "message": "Enter a password to check."}, status_code=400)
        res = pwned.check_password(password)
        services.store.audit("user", "leak check run", {})
        return JSONResponse(res)

    @app.get("/manifest.webmanifest")
    def manifest():
        return Response(json.dumps(MANIFEST), media_type="application/manifest+json")

    @app.get("/sw.js")
    def service_worker():
        from pathlib import Path as _P

        body = (_P(__file__).resolve().parent / "web" / "static" / "sw.js").read_text(encoding="utf-8")
        return Response(body, media_type="application/javascript", headers={"Service-Worker-Allowed": "/"})

    def _from_here(request: Request) -> bool:
        """M7 round 4 (A35, F24/Q8): a "this laptop / private link only" caller. A request with no proxy headers
        must come from this machine itself. One that came through a local proxy (the cloud copy's) counts only when
        the address that proxy added last is this machine or a Tailscale address: a stranger on the internet
        reaching the proxy is refused even with the key."""
        import ipaddress

        from prometheus.remote_control import PRIVATE_NETS, PROXY_HEADERS

        host = request.client.host if request.client else ""
        if host not in ("127.0.0.1", "::1", "testclient"):
            return False
        names = {k.lower() for k in request.headers.keys()}
        if not any(h in names for h in PROXY_HEADERS):
            return True
        forwarded = request.headers.get("x-forwarded-for", "")
        if not forwarded or "forwarded" in names:       # a header we don't read: not trusted
            return False
        try:
            ip = ipaddress.ip_address(forwarded.split(",")[-1].strip())
        except ValueError:
            return False
        return any(ip in net for net in PRIVATE_NETS)

    def _sync_key_ok(request: Request) -> bool:
        from prometheus.sync import token

        sent = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        expected = token(create=False)
        local = _from_here(request)
        return bool(expected) and local and hmac.compare_digest(sent.encode(), expected.encode())

    @app.post("/api/notify")
    async def notify_endpoint(request: Request):
        """The laptop handing a notification to the cloud copy, which sends it to the phone."""
        import asyncio

        from prometheus.phone import push

        if not _sync_key_ok(request):
            return Response(status_code=401)
        try:
            body = json.loads((await request.body())[:20000] or b"{}")
        except ValueError:
            return Response(status_code=400)
        n = await asyncio.to_thread(push, services.store, str(body.get("title") or "Prometheus"),
                                    str(body.get("text") or ""), str(body.get("url") or "/"))
        return Response(json.dumps({"sent": n}), media_type="application/json")

    @app.post("/api/laptop-jobs")
    async def laptop_jobs(request: Request):
        """The laptop picking up what the phone asked for that only the laptop can do."""
        import time as _t

        from prometheus.phone import take_jobs

        if not _sync_key_ok(request):
            return Response(status_code=401)
        services.store.kv_set("laptop_seen", _t.time())
        return Response(json.dumps({"jobs": take_jobs(services.store)}), media_type="application/json")

    def hook_token_ok(request: Request, token: str = "") -> bool:
        """The webhook token, from the address (old way) or from a header (X-Webhook-Token or Bearer), so it
        needn't sit in a URL that gets logged."""
        from prometheus.config import webhook_token

        expected = webhook_token(services.settings)
        sent = (token or request.headers.get("X-Webhook-Token")
                or request.headers.get("Authorization", "").removeprefix("Bearer ").strip())
        return bool(expected) and bool(sent) and hmac.compare_digest(sent.encode(), expected.encode())

    @app.post("/hooks/sms")
    async def sms_hook_header(request: Request):
        return await sms_hook(request, "")

    @app.post("/hooks/{token}/sms")
    async def sms_hook(request: Request, token: str):
        """Bank SMS forwarded from the phone (MacroDroid or another SMS forwarder) into the money tracker."""
        from prometheus.agents import money_agent
        from prometheus.phone import sms_to_money

        if not hook_token_ok(request, token):
            return Response(status_code=404)
        raw = (await request.body())[:20000]
        try:
            body = json.loads(raw or b"{}")
        except ValueError:
            body = {"text": raw.decode("utf-8", errors="replace")}
        if money_agent.MONEY is None:
            return Response("Money tracker is off.", status_code=503)
        sender = str(body.get("from") or body.get("sender") or "")
        said = sms_to_money(money_agent.MONEY, sender,
                            str(body.get("text") or body.get("message") or body.get("body") or ""))
        services.store.audit("webhook", "sms", {"from": sender[:40], "result": str(said)[:120]})   # M7 F28
        return Response(said)

    @app.post("/api/sync")
    async def sync_endpoint(request: Request):
        """The laptop and the cloud copy swapping changes. Only with the sync key, only through the private link."""
        import asyncio
        import time as _t

        from prometheus.sync import export, merge, token

        sent = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        expected = token(create=False)
        local = _from_here(request)
        if not expected or not local or not hmac.compare_digest(sent.encode(), expected.encode()):
            return Response(status_code=401)
        try:
            body = json.loads((await request.body())[:50_000_000] or b"{}")
        except ValueError:
            return Response(status_code=400)
        since = float(body.get("since") or 0)
        got = await asyncio.to_thread(merge, services.store, body.get("data") or {},
                                      prefer_incoming=(getattr(services.settings, "role", "laptop") == "cloud"))
        services.store.kv_set("laptop_seen", _t.time())
        back = await asyncio.to_thread(export, services.store, since)
        return Response(json.dumps({"data": back, "got": got}), media_type="application/json")

    @app.post("/api/mcp")
    async def mcp_endpoint(request: Request):
        """Prometheus as a tool for other AI apps. Only callers with the token (and only from this laptop)."""
        from prometheus.mcp_server import PrometheusMCP, token

        sent = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        expected = token(create=False)
        local = _from_here(request)
        if not expected or not local or not hmac.compare_digest(sent.encode(), expected.encode()):
            return Response(status_code=401)
        try:
            msg = json.loads((await request.body())[:200_000] or b"{}")
        except ValueError:
            return Response(status_code=400)
        server = PrometheusMCP(services)
        import asyncio

        if isinstance(msg, list):
            replies = [r for r in [await asyncio.to_thread(server.handle, m) for m in msg] if r]
            return Response(json.dumps(replies), media_type="application/json") if replies else Response(status_code=202)
        reply = await asyncio.to_thread(server.handle, msg)
        if reply is None:
            return Response(status_code=202)
        return Response(json.dumps(reply), media_type="application/json")

    @app.post("/hooks")
    async def webhook_header(request: Request):
        return await webhook(request, "")

    @app.post("/hooks/{token}")
    async def webhook(request: Request, token: str):
        """Other apps call this to make Prometheus speak up. The token (in a header, or in the address) is the password."""
        if not hook_token_ok(request, token):
            return Response(status_code=404)
        body = (await request.body())[:65536]
        try:
            data = json.loads(body or b"{}")
        except ValueError:
            data = {"text": body.decode("utf-8", errors="replace")}
        source, text = describe_hook(request.headers.get("X-GitHub-Event", ""), data)
        if services.watchers is not None:
            services.watchers.webhook(source, text)
        services.store.audit("webhook", "received", {"source": source})
        return JSONResponse({"ok": True})

    @app.get("/healthz")
    def healthz():
        # Open, so a second window can find this copy. Says nothing private.
        return JSONResponse({"app": APP_ID})

    @app.get("/health")
    def health():
        return JSONResponse({"ok": True, "models": services.router.status(),
                             "budget": services.budget.state().__dict__, "stopped": services.killswitch.is_set})

    # Refuse requests whose Host header isn't this laptop (blocks DNS-rebinding pages in the browser).
    allowed = ["*"] if services.settings.allow_lan else ["127.0.0.1", "localhost", "[::1]"]
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed)

    from prometheus.web.routes import register_routes

    register_routes(app, services)
    from prometheus.web.remote_routes import register_remote_routes

    register_remote_routes(app, services)           # M6 6.4b: the phone's own key checks, not the browser login
    return app
