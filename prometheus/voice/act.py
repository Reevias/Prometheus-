"""Voice that acts (M10 10.2): the words that never go to the AI, and the one small yes you may say out loud.

Checked in code before a spoken line becomes a task, in this order:
  1. "stop everything" / "stop all" = STOP ALL, the same as the red button. Always first, always works.
  2. "mute" / "be quiet" = the microphone stops listening until you unmute it on the screen.
  3. "yes" / "no" answer only the one question Prometheus just asked out loud: same Voice chat, within a minute,
     read back to you first, and only for opening a page on a known site (YouTube, GitHub, Wikipedia). Never while STOP ALL
     is on. Everything else (changing anything, running code, files, GitHub, other people) needs the screen.
There is no spoken way to make, widen, renew or change an automation or its grant (safety/grants.py refuses it
in any task that started from a voice line).

R-26 is still open: nothing here checks WHO is speaking. That is why a spoken yes is so narrow, and why audio from a
video or a speaker can at worst open a YouTube, GitHub or Wikipedia page.
"""
from __future__ import annotations

import re
import threading
import time

SPOKEN_OK = frozenset({"open_link"})                      # the only kind a spoken yes can approve (not files: audio can name any file)
SPOKEN_HOSTS = ("youtube.com", "youtu.be", "github.com", "wikipedia.org")   # and only these sites: a video can't send you elsewhere
ANSWER_WINDOW = 60.0                                      # seconds a question stays open for a spoken yes
STOP = re.compile(r"^\W*(?:please\s+)?(?:stop\s+(?:everything|all)|emergency\s+stop|stop\s+all\s+now)\W*$", re.I)
MUTE = re.compile(r"^\W*(?:please\s+)?(?:mute(?:\s+(?:yourself|the\s+mic(?:rophone)?))?|be\s+quiet|stop\s+listening)\W*$", re.I)
YES = re.compile(r"^\W*(?:yes|yeah|yep|ok|okay|sure|do\s+it|go\s+ahead)(?:\s+please)?\W*$", re.I)
NO = re.compile(r"^\W*(?:no|nope|don'?t|cancel|never\s*mind|stop)(?:\s+(?:it|that|please))?\W*$", re.I)


class SpokenGate:
    """Holds the single open question (if any). One per voice service."""

    def __init__(self, services, clock=time.monotonic):
        self.services = services
        self.clock = clock
        self._lock = threading.Lock()
        self._open: dict | None = None
        self.last_said = ""

    # -- what was asked out loud ------------------------------------------------------------------
    def offer(self, approval_id: int, kind: str, chat_id: int, said: str) -> bool:
        """Remember that this approval was read out. Returns False (and remembers nothing) if it may not be
        answered by voice."""
        if kind not in SPOKEN_OK or self.stopped() or not self._host_ok(approval_id):
            return False
        with self._lock:
            self._open = {"id": int(approval_id), "kind": kind, "chat": int(chat_id), "at": self.clock(), "said": said}
        self.last_said = said
        return True

    def _host_ok(self, approval_id: int) -> bool:
        """A spoken yes may open only a page on a known site. Anything else (or anything unreadable) waits for the screen."""
        from urllib.parse import urlparse

        try:
            url = str((self.services.store.approval(int(approval_id)).payload or {}).get("url") or "")
            u = urlparse(url)
            host = (u.hostname or "").lower()
            return u.scheme == "https" and any(host == h or host.endswith("." + h) for h in SPOKEN_HOSTS)
        except Exception:
            return False

    def stopped(self) -> bool:
        ks = getattr(self.services, "killswitch", None)
        return bool(ks is not None and ks.is_set) or bool(getattr(self.services.settings, "paused", False))

    def _take(self) -> dict | None:
        with self._lock:
            q, self._open = self._open, None
        return q

    # -- one spoken line ------------------------------------------------------------------------------
    def handle(self, text: str, chat_id: int, own_echo=lambda t: False) -> str | None:
        """The answer to speak, or None when the line is an ordinary command for the AI."""
        text = (text or "").strip()
        store = self.services.store
        if STOP.match(text):
            self._stop_all()
            return "Stopped everything. Nothing will run until you resume it on the screen."
        if MUTE.match(text):
            v = getattr(self.services, "voice", None)
            if v is not None and getattr(v, "loop", None) is not None:
                v.loop.set_muted(True)
            store.audit("voice", "mute", {"by": "voice"})
            return "Muted. Unmute me on the screen when you want me again."
        yn = "yes" if YES.match(text) else "no" if NO.match(text) else ""
        if not yn:
            return None
        q = self._take()
        if q is None:
            return None                                # a bare "yes" with no question open is just ignored
        if own_echo(text):                             # our own voice coming back through the speaker
            store.audit("voice", "yes_ignored", {"why": "echo"})
            return ""
        if self.clock() - q["at"] > ANSWER_WINDOW:
            store.audit("voice", "yes_ignored", {"why": "too late"})
            return "That question has timed out. Ask me again, or answer it on the screen."
        if self.stopped():
            store.audit("voice", "yes_ignored", {"why": "stopped"})
            return "Stop all is on, so I can't do that. Resume on the screen first."
        if q["chat"] != chat_id or q["kind"] not in SPOKEN_OK:
            store.audit("voice", "yes_ignored", {"why": "wrong chat or kind"})
            return "Please answer that one on the screen."
        item = store.approval(q["id"])
        if item.status != "pending" or item.kind != q["kind"]:
            return "That one was already answered."
        approved = yn == "yes"
        result = self.services.approvals.resolve(q["id"], approved=approved)       # never remembers "always"
        store.audit("voice", "spoken_" + yn, {"approval": q["id"], "kind": q["kind"]})
        return ("Done." if approved else "Okay, I won't.") if result is not None else ""

    def _stop_all(self) -> None:
        from prometheus.config import save_settings

        s = self.services
        s.killswitch.trigger("Stopped by voice")
        s.settings.paused = True
        save_settings(s.settings)
        with self._lock:
            self._open = None
        s.store.audit("voice", "kill", {"by": "voice"})
