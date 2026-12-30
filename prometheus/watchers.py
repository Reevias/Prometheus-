"""Watchers: Prometheus speaks up by itself. Battery low, disk almost full, CPU busy for a while, new files in a
chosen folder (which can start a standing goal, e.g. "file new PDFs into Documents/PDFs").

Alerts go to the "Prometheus alerts" chat, a Windows notification, and the voice if it's on. Each alert is said once
until things change (battery charged again, disk freed, CPU calm).
"""
from __future__ import annotations

import os
import shutil
import threading
import time
from pathlib import Path

from prometheus.features import on

CHECK_EVERY = 60
BATTERY_LOW, BATTERY_OK = 20, 25
DISK_FULL = 0.90
CPU_BUSY, CPU_MINUTES = 90, 5
ALERTS_CHAT = "Prometheus alerts"
NEW_FILES_SHOWN = 20
EMAIL_EVERY = 5                 # ticks (minutes) between mail checks


def _sender_matches(address: str, wanted: str) -> bool:
    """'ravi@x.com' matches only that address; '@college.edu' or 'college.edu' matches that domain."""
    wanted = wanted.strip().lower()
    if "@" in wanted and not wanted.startswith("@"):
        return address == wanted
    domain = wanted.lstrip("@")
    return address.endswith("@" + domain) or address.endswith("." + domain)


# how much a notice matters (1 to 10) for the proactive helper's daily limit; unknown kinds count as 3
IMPORTANCE = {"battery": 8, "disk": 8, "cpu": 4, "mail": 5, "folder": 2, "hook": 3}


class Watchers:
    def __init__(self, services, laptop=None, notify=None, clock=time.time):
        self.services, self.laptop, self.notify, self.clock = services, laptop, notify, clock
        self.said: set[str] = set()
        self.cpu_high = 0
        self.fired: set[str] = set()      # events that already ran the automations waiting for them (until it clears)
        self.seen: dict[str, set[str]] = {}
        self.ticks = 0
        self._stop = threading.Event()

    # -- telling the owner ----------------------------------------------------------------
    def alerts_chat(self) -> int:
        store = self.services.store
        for chat_id, title in store.chats():
            if title == ALERTS_CHAT:
                return chat_id
        chat_id = store.create_chat(ALERTS_CHAT)
        store.rename_chat(chat_id, ALERTS_CHAT, by="user")
        return chat_id

    def alert(self, key: str, text: str) -> bool:
        if key in self.said:
            return False
        self.said.add(key)
        self.services.store.add_message(self.alerts_chat(), "assistant", text, "watcher")
        helper = getattr(self.services, "helper", None)
        if helper is not None and helper.active() and helper.offer(
                key.split(":")[0], text, IMPORTANCE.get(key.split(":")[0], 3)) != "send":
            return True              # kept in the Alerts chat and the summary; no sound (M10 proactive helper)
        if self.notify is not None:
            try:
                self.notify(text)
            except Exception:
                pass
        loop = getattr(getattr(self.services, "voice", None), "loop", None)
        focusing = getattr(getattr(self.services, "focus", None), "active", lambda: False)()
        if loop is not None and not loop.muted and not focusing:
            try:
                (loop.announce if hasattr(loop, "announce") else loop.speaker.say)(f"Sir, {text[0].lower() + text[1:]}")
            except Exception:
                pass
        return True

    def event(self, key: str, happening: bool, detail: dict | None = None) -> None:
        """Automations you built (Automations → New): run once each time this starts happening."""
        if not happening:
            self.fired.discard(key)
            return
        if key in self.fired:
            return
        self.fired.add(key)
        try:
            from prometheus import automations
            automations.fire(self.services, key, detail)
        except Exception:
            pass

    def _wanted(self, event: str) -> bool:
        try:
            from prometheus import automations
            return bool(automations.rules(self.services.store, event, enabled_only=True))
        except Exception:
            return False

    # -- the checks ------------------------------------------------------------------------
    def check_battery(self) -> None:
        try:
            b = self.laptop.battery()
        except Exception:
            return
        if b["charging"] or b["percent"] >= BATTERY_OK:
            self.said.discard("battery")
            self.event("battery", False)
        elif b["percent"] < BATTERY_LOW:
            if self.services.settings.watch_battery:
                self.alert("battery", f"Battery is at {b['percent']}%. Plug in the charger soon.")
            self.event("battery", True, {"percent": b["percent"]})

    def check_disk(self) -> None:
        try:
            usage = shutil.disk_usage(self.services.home)
        except OSError:
            return
        used = usage.used / usage.total if usage.total else 0
        if used < DISK_FULL - 0.02:
            self.said.discard("disk")
            self.event("disk", False)
        elif used >= DISK_FULL:
            free_gb = usage.free / 1024 ** 3
            if self.services.settings.watch_disk:
                self.alert("disk", f"Your main drive is {used:.0%} full ({free_gb:.1f} GB left). Ask me to find big "
                                   "files to clear.")
            self.event("disk", True, {"used": round(used, 3)})

    def check_cpu(self) -> None:
        try:
            load = self.laptop.cpu_load()
        except Exception:
            return
        self.cpu_high = self.cpu_high + 1 if load >= CPU_BUSY else 0
        if self.cpu_high == 0:
            self.said.discard("cpu")
            self.event("cpu", False)
        elif self.cpu_high * CHECK_EVERY >= CPU_MINUTES * 60:
            if self.services.settings.watch_cpu:
                self.alert("cpu", f"The CPU has been over {CPU_BUSY}% for {CPU_MINUTES} minutes. Ask me which apps "
                                  "are open if you want to close something.")
            self.event("cpu", True)

    def check_folders(self) -> None:
        policy = self.services.policy
        own = list(self.services.settings.watch_folders or []) if on(self.services.settings, "watch_folders") else []
        try:
            from prometheus import automations
            extra = [{"path": f, "goal": "", "rule_only": True} for f in automations.watched_folders(self.services)
                     if f not in {w.get("path") for w in own}]
        except Exception:
            extra = []
        for w in own + extra:
            folder = Path(w.get("path", ""))
            try:
                policy.check_read(folder)
                names = {e.name for e in os.scandir(folder) if e.is_file() and not e.name.startswith((".", "~$"))
                         and not e.name.endswith((".crdownload", ".part", ".tmp"))}
            except Exception:
                continue
            key = str(folder)
            if key not in self.seen:                 # first look: remember what is already there
                self.seen[key] = names
                continue
            new = sorted(names - self.seen[key])
            self.seen[key] = names
            if not new:
                continue
            paths = [str(folder / n) for n in new[:NEW_FILES_SHOWN]]
            self.fired.discard(f"new_file:{key}")
            try:
                from prometheus import automations
                automations.fire(self.services, "new_file", {"folder": str(folder), "files": paths})
            except Exception:
                pass
            if w.get("rule_only"):
                continue
            goal = " ".join(str(w.get("goal") or "").split())
            chat = self.alerts_chat()
            if goal and chat not in self.services.running:
                self.services.store.add_message(chat, "assistant", f"New in {folder.name}: {', '.join(new[:5])}. "
                                                                   f"Doing your goal: {goal}", "watcher")
                from prometheus.agents.base import untrusted

                try:                                       # M7 F4: a watched folder's goal is recorded when it starts
                    self.services.store.audit("watcher", "watcher_goal_started", {"folder": folder.name, "files": len(new)})
                except Exception:
                    pass
                self.services.start_task(chat, f"{goal}\n" + untrusted("\n".join(paths), "names of the new files"))
            elif not goal:
                self.said.discard(f"folder:{key}")
                self.alert(f"folder:{key}", f"New in {folder.name}: {', '.join(new[:5])}"
                                            + (f" and {len(new) - 5} more" if len(new) > 5 else "") + ".")

    def check_email(self) -> list[str]:
        """New mail from the senders the owner chose: told at once, each email once."""
        from prometheus.agents.email_agent import mailbox

        s, store = self.services.settings, self.services.store
        wanted = [w.lower() for w in getattr(s, "email_alert_senders", None) or [] if w.strip()]
        if not wanted or not getattr(s, "email_address", ""):
            return []
        try:
            unread = mailbox().search(unread=True, limit=20)
        except Exception:
            return []
        seen = set(store.kv_get("email_alert_seen", []))
        told = []
        for m in unread:
            import email.utils

            address = email.utils.parseaddr(m["from"])[1].lower()
            if m["id"] in seen or not address or not any(_sender_matches(address, w) for w in wanted):
                continue
            seen.add(m["id"])
            sender = m["from"].split("<")[0].strip().strip('"') or m["from"]
            if self.alert(f"mail:{m['id']}", f"New email from {sender}: {m['subject']}"):
                told.append(m["id"])
        store.kv_set("email_alert_seen", sorted(seen)[-300:])
        return told

    def webhook(self, source: str, text: str) -> None:
        """Something outside called Prometheus's webhook address: say it (its text is shown, never obeyed)."""
        from prometheus.features import running

        if not running(self.services.settings, "webhooks"):
            return
        self.alert(f"hook:{time.time()}", f"{source}: {' '.join(text.split())[:300]}")

    def tick(self) -> None:
        from prometheus.sync import quiet

        if quiet(self.services):          # the cloud copy, while the laptop is on: the laptop does this
            return None
        s = self.services.settings
        from prometheus.features import on, paused

        if paused(s):
            return None
        self.ticks += 1
        if (self.ticks % EMAIL_EVERY == 1 or EMAIL_EVERY == 1) and on(s, "email_alerts"):
            self.check_email()
        if (s.watch_battery or self._wanted("battery")) and self.laptop is not None:
            self.check_battery()
        if s.watch_disk or self._wanted("disk"):
            self.check_disk()
        if (s.watch_cpu or self._wanted("cpu")) and self.laptop is not None:
            self.check_cpu()
        if (s.watch_folders and on(s, "watch_folders")) or self._wanted("new_file"):
            self.check_folders()

    def loop(self) -> None:
        while not self._stop.wait(CHECK_EVERY):
            try:
                self.tick()
            except Exception:
                pass

    def start(self) -> None:
        from prometheus.runtime import start_job

        start_job("watchers", "Watchers clock loop", self.loop, name="prometheus-watchers", service=True)

    def stop(self) -> None:
        self._stop.set()
