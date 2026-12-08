"""One switch that stops every agent and model call."""
from __future__ import annotations

import threading


STOPPED_ACTION = "Everything is stopped, so this didn't run. Press Resume first."


class Stopped(Exception):
    pass


class KillSwitch:
    def __init__(self):
        self._event = threading.Event()
        self.reason = ""
        self._on_stop: list = []
        self.last_report: list[str] = []    # what each stop hook did the last time (M7 F18: written to the record)

    def on_stop(self, handler) -> None:
        if callable(handler):
            self._on_stop.append(handler)

    def off_stop(self, handler) -> None:
        """Take a hook off the list again (a PC-control session that has ended, R-16)."""
        try:
            self._on_stop.remove(handler)
        except ValueError:
            pass

    def trigger(self, reason: str) -> None:
        self.reason = reason
        self._event.set()
        report = []
        for h in list(self._on_stop):
            name = getattr(h, "__qualname__", None) or type(h).__name__
            try:
                h(reason)
                report.append(f"{name}: done")
            except Exception as e:
                report.append(f"{name}: failed ({type(e).__name__})")
        self.last_report = report

    def reset(self) -> None:
        self.reason = ""
        self._event.clear()

    @property
    def is_set(self) -> bool:
        return self._event.is_set()

    def check(self) -> None:
        if self._event.is_set():
            raise Stopped(f"Stopped: {self.reason}")
