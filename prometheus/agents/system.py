"""Laptop control: a fixed list of actions (Wi-Fi, Bluetooth, location, battery). No free command line."""
from __future__ import annotations

import re
import time
import webbrowser
from pathlib import Path

from prometheus.agents.base import Agent, AgentContext, StepResult, register
from prometheus.laptop import AppNotInstalled, Laptop, LaptopError
from prometheus.sites import site_for

open_site = webbrowser.open        # replaced in tests
from prometheus.safety.approvals import TryAgain

SUBMIT_KEYS = {"enter", "ctrl+enter"}
# keys that select, delete, cut or close: they wait for a yes too (owner, M7 4 Dec); arrows, copy, undo stay free
DANGER_KEYS = {"ctrl+a", "delete", "del", "backspace", "ctrl+x", "ctrl+w", "alt+f4", "alt+tab", "shift+delete",
               "ctrl+shift+w", "ctrl+f4"}
ASK_POWER = {"sleep", "shutdown", "restart", "logoff"}
ACTIONS = {"wifi_status", "wifi_list", "wifi_connect", "wifi_disconnect", "bluetooth_status", "bluetooth_on",
           "bluetooth_off", "location", "battery", "apps_running", "app_open", "app_close", "window", "volume",
           "mute", "brightness", "dark_mode", "screenshot", "type_text", "press_keys", "click", "power",
           "install_app", "store_open"}
READ = {"wifi_status", "wifi_list", "bluetooth_status", "location", "battery", "apps_running"}
CHANGE = ACTIONS - READ
SMALL = {"click", "press_keys", "type_text"}
VERIFY_TRIES, VERIFY_WAIT = 4, 1.5        # look for the new window for about 6 seconds          # asked in the chat; installs, power and Wi-Fi stay on the Approvals page


def needs_approval(action: str, params: dict) -> str:
    """Why this action must wait for the owner's tap ('' = it may run right away)."""
    keys = str(params.get("keys", "")).strip().lower().replace(" ", "")
    if action == "press_keys" and keys in SUBMIT_KEYS:
        return "Pressing Enter can send or submit something."
    if action == "press_keys" and keys in DANGER_KEYS:
        return f"{keys} can select, delete, cut or close what's in the window in front."
    if action == "app_close":
        return "Closing an app can lose work that isn't saved."
    if action == "click":
        return "A click could press Send or Buy; Prometheus can't tell what is under the pointer."
    if action == "type_text":
        return "Typing goes into whatever window is in front."
    if action == "power" and str(params.get("mode", "")).lower() in ASK_POWER:
        return "This changes the power state of the laptop."
    if action == "install_app":
        return "Installing software."
    return ""


def perform(action: str, params: dict, lp: Laptop) -> str:
    """Run one laptop action. Raises LaptopError. Used both directly and after the owner approves."""
    t = params.get("target")
    if action == "app_open":
        return lp.app_open(t)
    if action == "app_close":
        return lp.app_close(t)
    if action == "window":
        return lp.window(t, str(params.get("mode", "focus")))
    if action == "volume":
        return lp.volume(params.get("level"))
    if action == "mute":
        return lp.mute()
    if action == "brightness":
        return lp.brightness(params.get("level"))
    if action == "dark_mode":
        return lp.dark_mode(str(params.get("mode", "")))
    if action == "screenshot":
        return f"Saved a screenshot: {lp.screenshot()}"
    if action == "type_text":
        return lp.type_text(params.get("text"))
    if action == "press_keys":
        return lp.press_keys(params.get("keys", ""))
    if action == "click":
        return lp.click(params.get("x"), params.get("y"))
    if action == "power":
        return lp.power(str(params.get("mode", "")))
    if action == "install_app":
        return lp.install_app(t, str(params.get("source") or ""))
    if action == "store_open":
        return lp.store_open(str(t or ""))
    if action == "wifi_disconnect":
        return lp.wifi_disconnect()
    if action == "wifi_connect_open":
        return lp.wifi_connect_new(str(t or ""), None)
    raise LaptopError(f"'{action}' is not something I can do on the laptop.")


def laptop_action_handler(payload: dict, lp: Laptop) -> str:
    try:
        return perform(str(payload.get("action", "")), payload, lp)
    except LaptopError as e:
        raise RuntimeError(str(e)) from e


def wifi_password_handler(payload: dict, secret: str, laptop: Laptop, workdir: Path | None = None) -> str:
    """Runs when the owner types the Wi-Fi password into the app. The password goes straight to Windows."""
    try:
        return laptop.wifi_connect_new(str(payload.get("ssid", "")), secret, workdir=workdir)
    except LaptopError as e:
        if "password" in str(e).lower():
            raise TryAgain(str(e)) from e      # a typo: keep the approval so it can be tried again
        raise RuntimeError(str(e)) from e


@register
class SystemAgent(Agent):
    name = "system"
    description = ("Controls this laptop with a fixed list of actions. Inputs: action, one of wifi_status, wifi_list, "
                   "wifi_connect (ssid), wifi_disconnect, bluetooth_status, bluetooth_on, bluetooth_off, location, "
                   "battery, apps_running, app_open (target = app name), app_close (target), window (target, mode = "
                   "minimize|maximize|restore|focus), volume (level 0-100), mute, brightness (level 0-100), dark_mode "
                   "(mode = on|off), screenshot, type_text (text, one line), press_keys (keys, e.g. ctrl+c, enter), "
                   "click (x, y), power (mode = lock|sleep|shutdown|restart|logoff), store_open (target = app to search "
                   "for in the Microsoft Store, or empty), install_app (target = the app's name, e.g. Spotify, or its "
                   "winget id). app_open opens the installed app, or its website if it isn't installed (Spotify, "
                   "WhatsApp, Netflix, Discord…). Pressing Enter, clicking, power changes and installs wait for the "
                   "owner's approval. "
                   "If a Wi-Fi password is needed the app asks the owner for it; never put a password in the inputs.")
    tools = {"system_read", "system_change"}
    required_inputs = ("action",)
    private_outputs = True     # network names and location are personal: answers about them stay local
    accepts_private = False

    def __init__(self, laptop: Laptop | None = None):
        self.laptop = laptop or Laptop()

    def _wifi_connect(self, ctx: AgentContext, ssid: str) -> StepResult:
        lp = self.laptop
        if ssid in lp.wifi_known():
            return StepResult("done", lp.wifi_connect_known(ssid))
        net = next((n for n in lp.wifi_networks() if n["ssid"] == ssid), None)
        if net is None:
            seen = ", ".join(n["ssid"] for n in lp.wifi_networks()[:8]) or "none"
            return StepResult("failed", f"I can't see a Wi-Fi network called '{ssid}'. In range: {seen}.")
        if net["open"]:
            ctx.approvals.request("laptop_action", f"Join the open Wi-Fi network '{ssid}' (anyone nearby can pose as an "
                                                   "open network, and it is not encrypted)",
                                  {"action": "wifi_connect_open", "target": ssid})
            return StepResult("waiting_approval", f"'{ssid}' is an open network. Approve joining it on the Approvals page.")
        ctx.approvals.request("wifi_password", f"Wi-Fi password needed for '{ssid}'", {"ssid": ssid},
                              secret_label="Wi-Fi password")
        return StepResult("waiting_approval",
                          f"'{ssid}' needs a password I don't have. Type it on the Approvals page and I'll connect.")

    def verify(self, goal: str, inputs: dict, result: StepResult, ctx: AgentContext) -> str:
        """After opening an app: is its window really open? (A website fallback can't be checked.)"""
        if str(inputs.get("action", "")).lower() != "app_open" or result.data.get("url"):
            return ""
        name = str(inputs.get("target") or "").lower().removesuffix(".exe")
        if not name:
            return ""
        for _ in range(VERIFY_TRIES):
            try:
                windows = self.laptop.apps_running()
            except LaptopError:
                return ""                         # can't look: don't fail the task over it
            words = [w for w in re.findall(r"[a-z0-9]+", name) if len(w) > 2] or [name]
            if any(all(w in f"{a.get('name', '')} {a.get('title', '')}".lower() for w in words) for a in windows):
                return ""
            time.sleep(VERIFY_WAIT)
        return f"Windows said {inputs.get('target')} opened, but no window for it appeared."

    def _app_open(self, ctx: AgentContext, name: str) -> StepResult:
        """Open the installed app; if it isn't installed, its website (for well-known apps), else point to the Store."""
        try:
            text = self.laptop.app_open(name)
            ctx.store.audit(self.name, "app_open", {"target": str(name)[:60]})
            return StepResult("done", text)
        except AppNotInstalled:
            return self._not_installed(ctx, name)

    def _offer_install(self, ctx: AgentContext, name: str) -> str:
        """Find the app and ask in the chat whether to install it. Returns what to tell the owner ('' = not found)."""
        try:
            found = self.laptop.find_package(name)
        except LaptopError:
            found = []
        if not found:
            return ""
        best = found[0]
        where = "the Microsoft Store" if best["source"] == "msstore" else "winget"
        ctx.approvals.ask("install_app_chat", f"Install {best['name']} (from {where})",
                          {"action": "install_app", "target": best["id"], "source": best["source"]},
                          (f"install:{best['id']}", ""), chat_id=ctx.chat_id())
        return f"{best['name']} can be installed from {where}"

    def _not_installed(self, ctx: AgentContext, name: str) -> StepResult:
        """The app isn't on this laptop: its website first; if that isn't what you want, install it; if it can't be
        found to install, the Microsoft Store opens on a search for it."""
        site = site_for(name)
        if site:
            open_site(site)
            ctx.store.audit(self.name, "open_site", {"target": str(name)[:60], "url": site})
            offer = self._offer_install(ctx, name)
            extra = f" If you'd rather have the app, {offer}: tap Install below." if offer else ""
            return StepResult("done", f"{name} isn't installed, so I opened {site} in your browser.{extra}",
                              {"url": site})
        offer = self._offer_install(ctx, name)
        if offer:
            return StepResult("waiting_approval", f"{name} isn't installed and has no website I know. {offer}: "
                                                  "tap Install below and I'll set it up.")
        try:
            self.laptop.store_open(name)
            return StepResult("done", f"{name} isn't installed and I couldn't find it to install, so I opened the "
                                      f"Microsoft Store on a search for {name}.", {"url": "ms-store"})
        except LaptopError:
            return StepResult("failed", f"{name} isn't installed on this laptop and I couldn't find it to install.")

    def _install(self, ctx: AgentContext, target: str) -> StepResult:
        """Find the exact package first, so the approval names exactly what will be installed."""
        target = target.strip()
        lp = self.laptop
        source = ""
        if "." in target or (target.isalnum() and target.isupper() and len(target) >= 10):
            package, label = target, target                         # already a winget or Store id
        else:
            found = lp.find_package(target)
            if not found:
                return StepResult("failed", f"I couldn't find an app called '{target}' in winget or the Microsoft "
                                            "Store. Say 'open the Microsoft Store' to look yourself.")
            best = found[0]
            package, source, label = best["id"], best["source"], f"{best['name']} ({best['id']}, {best['source'] or 'winget'})"
        ctx.approvals.request("laptop_action", f"Install {label}: installing software",
                              {"action": "install_app", "target": package, "source": source})
        return StepResult("waiting_approval", f"Found {label}. Approve installing it on the Approvals page.")

    def run(self, goal: str, inputs: dict, ctx: AgentContext) -> StepResult:
        action = str(inputs.get("action") or "").strip().lower()
        if action not in ACTIONS:
            return StepResult("failed", f"'{action}' is not something I can do on the laptop. I can do: "
                                        + ", ".join(sorted(ACTIONS)) + ".")
        ctx.use(self.name, "system_change" if action in CHANGE else "system_read")
        lp = self.laptop
        try:
            if action == "wifi_status":
                s = lp.wifi_status()
                text = f"Connected to {s['ssid']} (signal {s['signal']})." if s["connected"] else "Not connected to Wi-Fi."
            elif action == "wifi_list":
                nets = lp.wifi_networks()
                text = "Wi-Fi in range:\n" + "\n".join(
                    f"- {n['ssid']} ({n['signal']}{', open' if n['open'] else ''})" for n in nets) if nets else "No Wi-Fi in range."
            elif action == "wifi_connect":
                result = self._wifi_connect(ctx, str(inputs.get("ssid") or "").strip())
                ctx.store.audit(self.name, action, {"ssid": str(inputs.get("ssid") or "")[:32], "status": result.status})
                return result
            elif action == "app_open":
                return self._app_open(ctx, str(inputs.get("target") or "").strip())
            elif action == "install_app":
                return self._install(ctx, str(inputs.get("target") or ""))
            elif action == "store_open":
                text = lp.store_open(str(inputs.get("target") or ""))
                ctx.store.audit(self.name, action, {"target": str(inputs.get("target") or "")[:60]})
                return StepResult("done", text)
            elif action in ACTIONS - {"wifi_status", "wifi_list", "wifi_connect", "wifi_disconnect", "bluetooth_status",
                                      "bluetooth_on", "bluetooth_off", "location", "battery", "apps_running"}:
                why = needs_approval(action, inputs)
                if why and (action in SMALL or action == "app_close"):   # asked right in the chat
                    shown = {k: str(inputs.get(k, ""))[:200] for k in ("keys", "x", "y", "text", "target")
                             if inputs.get(k) not in (None, "")}
                    exact = f"{action}:{shown.get('keys') or shown.get('text') or shown.get('target') or (shown.get('x', '') + ',' + shown.get('y', ''))}"
                    label = f"type “{shown.get('text', '')[:120]}”: {why}" if action == "type_text" else \
                        f"close {shown.get('target', '')[:60]}: {why}" if action == "app_close" else \
                        f"{action.replace('_', ' ')}: {why}"
                    # "always" for Enter covers Enter only: a remembered yes never reaches delete, close and the rest
                    enter = action == "press_keys" and str(inputs.get("keys", "")).strip().lower() in SUBMIT_KEYS
                    return ctx.ask("laptop_action", label, {"action": action, **shown},
                                   exact=exact.lower(), broad="press_keys" if enter else "",
                                   broad_label="Pressing Enter in any window" if enter else "",
                                   waiting=f"{why} Allow it below in the chat?")
                if why:
                    shown = {k: v for k, v in inputs.items() if k not in ("action",) and k in
                             ("target", "mode", "level", "text", "keys", "x", "y")}
                    ctx.approvals.request("laptop_action", f"{action.replace('_', ' ')}: {why}",
                                          {"action": action, **{k: str(v)[:200] for k, v in shown.items()}})
                    return StepResult("waiting_approval", f"{why} Approve it on the Approvals page and I'll do it.")
                text = perform(action, inputs, lp)
                ctx.store.audit(self.name, action, {k: str(v)[:60] for k, v in inputs.items() if k != "text"})
                return StepResult("done", text)
            elif action == "apps_running":
                apps = lp.apps_running()
                text = "Open windows:\n" + "\n".join(f"- {a['name']}: {a['title']}" for a in apps) if apps else "No open windows."
            elif action == "wifi_disconnect":
                # turning Wi-Fi off cuts the phone and the cloud copy off from the laptop: ask first (owner, M7)
                return ctx.ask("laptop_action", "turn Wi-Fi off: the phone and the cloud copy lose the laptop",
                               {"action": "wifi_disconnect"}, exact="wifi_disconnect",
                               waiting="Turning Wi-Fi off cuts the phone off from the laptop. Allow it below in the chat?")
            elif action.startswith("bluetooth"):
                want = {"bluetooth_status": "status", "bluetooth_on": "On", "bluetooth_off": "Off"}[action]
                text = f"Bluetooth is {lp.bluetooth(want).lower()}."
            elif action == "location":
                loc = lp.location()
                text = (f"Your laptop is near latitude {loc['latitude']:.4f}, longitude {loc['longitude']:.4f} "
                        f"(within about {loc['accuracy_m']:.0f} m).")
            else:
                b = lp.battery()
                text = f"Battery is at {b['percent']}%{', charging' if b['charging'] else ''}."
        except LaptopError as e:
            return StepResult("failed", str(e))
        if action in CHANGE:
            ctx.store.audit(self.name, action, {})
        return StepResult("done", text)
