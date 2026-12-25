"""The proactive helper (M10 10.3): tells you things without being asked, but only a few, and never at night.

Off until you switch it on (Settings → Features → "Proactive helper"). Switched off, every watcher notice behaves
exactly as it did before (a message in the Alerts chat, a Windows notification, the phone, a spoken line).

Switched on, every notice is still written to the Alerts chat (that is the record; it is silent). Then it is decided
whether it may also "make a sound": a Windows notification, a phone push, a spoken line. Those count together as one
notice and at most 4 are sent in any rolling 24 hours:
  - Quiet hours (default 23:00 to 07:00): nothing is sent; it waits for the summary.
  - Low-importance notices can use only the first 2 of the 4; the last 2 are kept for important ones, so a busy
    folder watcher can't use up the day before the battery warning.
  - Whatever is not sent is kept (the last 40) and shown under "While you were away" and in the evening wrap-up.
STOP ALL: nothing is sent or spoken, the waiting list is dropped from the queue and not sent later, and memory
upkeep doesn't start. Nothing here acts on the laptop; it only tells you.
"""
from __future__ import annotations

import threading
import time

LIMIT = 4                     # notices a day, phone push included
LOW_SLOTS = 2                 # how many of those a low-importance notice may use
IMPORTANT = 5                 # importance at or above this is "important" (1 to 10)
HELD_KEY, SENT_KEY, KEPT = "helper_held", "helper_sent", 40
DAY = 86400.0


class Helper:
    def __init__(self, services, clock=time.time):
        self.services = services
        self.clock = clock
        self._lock = threading.Lock()

    # -- state ----------------------------------------------------------------------------------------------
    def active(self) -> bool:
        from prometheus import features

        return features.on(self.services.settings, "proactive_helper")

    def stopped(self) -> bool:
        ks = getattr(self.services, "killswitch", None)
        return bool(ks is not None and ks.is_set) or bool(getattr(self.services.settings, "paused", False))

    def quiet_now(self) -> bool:
        s = self.services.settings
        a, b = int(getattr(s, "helper_quiet_from", 23)) % 24, int(getattr(s, "helper_quiet_to", 7)) % 24
        h = time.localtime(self.clock()).tm_hour
        if a == b:
            return False
        return (a <= h < b) if a < b else (h >= a or h < b)

    def sent_today(self) -> list[float]:
        now = self.clock()
        got = self.services.store.kv_get(SENT_KEY, [])
        return [t for t in (got if isinstance(got, list) else []) if isinstance(t, (int, float)) and now - t < DAY]

    # -- the decision -------------------------------------------------------------------------------------
    def decide(self, importance: int) -> str:
        """'send' or the reason it waits: 'stopped', 'quiet', 'limit'."""
        if self.stopped():
            return "stopped"
        if self.quiet_now():
            return "quiet"
        n = len(self.sent_today())
        if n >= LIMIT or (importance < IMPORTANT and n >= LOW_SLOTS):
            return "limit"
        return "send"

    def offer(self, source: str, text: str, importance: int = 3) -> str:
        """Ask to make a sound. Returns 'send' (the caller may notify and speak now) or why it waits. Counting and
        keeping happen here, under a lock, so two notices at the same moment can't both take the last slot."""
        with self._lock:
            verdict = self.decide(int(importance))
            if verdict == "send":
                sent = self.sent_today() + [self.clock()]
                self.services.store.kv_set(SENT_KEY, sent)
            elif verdict != "stopped":
                held = self.services.store.kv_get(HELD_KEY, [])
                held = (held if isinstance(held, list) else [])[-(KEPT - 1):]
                held.append({"at": self.clock(), "source": source, "text": str(text)[:300], "importance": int(importance),
                             "why": verdict})
                self.services.store.kv_set(HELD_KEY, held)
        self.services.store.audit("helper", verdict if verdict != "send" else "sent",
                                  {"source": source, "importance": int(importance)})
        return verdict

    # -- what waited -------------------------------------------------------------------------------------
    def held(self) -> list[dict]:
        got = self.services.store.kv_get(HELD_KEY, [])
        got = got if isinstance(got, list) else []
        return sorted(got, key=lambda h: (-int(h.get("importance", 0)), h.get("at", 0)))

    def take_held(self) -> list[dict]:
        """For the summary: the waiting notices, most important first. Clears the list."""
        got = self.held()
        self.services.store.kv_set(HELD_KEY, [])
        return got

    def summary_lines(self) -> list[str]:
        return [h["text"] for h in self.held()[:8]]

    def on_stop(self, _reason: str = "") -> None:
        """STOP ALL: queued notices are dropped (never sent later) and speech is cut off."""
        try:
            self.services.store.kv_set(HELD_KEY, [])
        except Exception:
            pass
        loop = getattr(getattr(self.services, "voice", None), "loop", None)
        sp = getattr(loop, "speaker", None)
        for name in ("stop", "stop_speaking", "interrupt"):
            fn = getattr(sp, name, None)
            if callable(fn):
                try:
                    fn()
                except Exception:
                    pass
                break
