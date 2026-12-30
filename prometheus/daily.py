"""The end-of-day jobs: repo of the day, then updating Prometheus. Runs once a day at DAILY_AT (laptop time).

If the laptop was off at that time, the jobs run a few minutes after the next start instead. Updating needs no
approval; it only fast-forwards and waits while a task is running.
"""
from __future__ import annotations

import threading
import time

DAILY_AT = (23, 30)          # hour, minute: the end of the day
CHECK_EVERY = 300            # seconds between looks at the clock
CATCH_UP_AFTER = 30 * 3600   # missed for this long (laptop was off): run soon after start
START_DELAY = 300


def due(now: float, last: float, at=DAILY_AT) -> bool:
    """True when today's end-of-day time has passed and the jobs haven't run since then, or a day was missed."""
    lt = time.localtime(now)
    today_at = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, at[0], at[1], 0, 0, 0, -1))
    return (now >= today_at and last < today_at) or (now - last >= CATCH_UP_AFTER)


class _Stopped(Exception):
    pass


class DailyJobs:
    def __init__(self, services, clock=time.time):
        self.services = services
        self.clock = clock
        self._stop = threading.Event()
        self.log: list[str] = []

    def practice_after_update(self) -> None:
        """After an update: re-check the practice tests and say so in the alerts if any now fail."""
        if self._stopped():              # STOP ALL or paused: no practice run now (M7 review Q48)
            return
        orchestrator = getattr(self.services, "orchestrator", None)
        if orchestrator is None:
            return
        try:
            from prometheus import practice

            result = practice.run(orchestrator)
            if result["failed"] and hasattr(self.services, "notify"):
                self.services.notify("alert", "After the update, practice tests: " + practice.describe(result))
        except Exception:
            pass

    def _stopped(self) -> bool:
        from prometheus.features import paused

        ks = getattr(self.services, "killswitch", None)
        return paused(self.services.settings) or bool(ks is not None and ks.is_set)

    def run_once(self, background: bool = False) -> list[str]:
        store, s = self.services.store, self.services.settings
        store.kv_set("daily_last", self.clock())
        done = []
        try:
            self._run_jobs(done, s, store)
        except _Stopped:                     # STOP ALL between two jobs: the rest wait until tomorrow (M7 F13)
            done.append("Stopped: the rest of tonight's jobs wait until tomorrow.")
        self.log = done
        try:
            store.prune_audit()              # the record is kept 90 days: also on a laptop that never restarts (M7 audit)
        except Exception:                    # noqa: BLE001 - housekeeping never stops the night's report
            pass
        store.audit("system", "daily", {"done": done})
        return done

    def _run_jobs(self, done: list, s, store) -> None:
        def check():
            if self._stopped():
                raise _Stopped()

        check()
        try:
            from prometheus.learning import learn

            lesson = learn(self.services) if getattr(self.services, "prompts", None) is not None else ""
            done.append(f"Learned: {lesson}" if lesson else "Nothing new to learn.")
        except Exception as e:               # no model available tonight: the ratings wait for tomorrow
            done.append(f"Learning skipped: {type(e).__name__}")
        orchestrator = getattr(self.services, "orchestrator", None)
        from prometheus.features import on as _on

        if orchestrator is not None and getattr(orchestrator, "facts", None) is not None and _on(s, "tidy"):
            try:
                tidied = orchestrator.facts.tidy()
                done.append(f"Memory tidy-up: {len(tidied)} changes." if tidied else "Memory is tidy.")
            except Exception as e:
                done.append(f"Memory tidy-up skipped: {type(e).__name__}")
        check()
        try:
            from prometheus.memory import upkeep

            if upkeep.start(self.services) is not None:         # off by default; only when idle (M10 10.3)
                done.append("Memory upkeep started.")
        except Exception as e:
            done.append(f"Memory upkeep skipped: {type(e).__name__}")
        if getattr(s, "repo_of_day", True):
            try:
                from prometheus.repo_of_day import RepoOfTheDay

                done.append(RepoOfTheDay(self.services).suggest())
            except Exception as e:           # offline or GitHub changed its page: try again tomorrow
                done.append(f"Repo of the day failed: {type(e).__name__}")
        check()
        if getattr(s, "backup_on", False):
            try:
                from prometheus import backup

                done.append(backup.run(self.services))
            except Exception as e:           # offline, or Google needs signing in again: try tomorrow
                done.append(f"Backup skipped: {type(e).__name__}: {str(e)[:120]}")
                store.kv_set("backup_error", f"{type(e).__name__}: {str(e)[:200]}")
        check()
        if getattr(s, "cloudroom_storage", False):
            try:
                from prometheus import cloudroom_storage

                done.append(cloudroom_storage.run_once(self.services))
            except Exception as e:           # offline, no recovery code or Google needs signing in: try tomorrow
                done.append(f"Cloudroom storage skipped: {type(e).__name__}: {str(e)[:120]}")
        check()
        updater = self.services.updater
        if updater is not None:
            msg = updater.check_once()
            done.append(msg or "No update needed.")
            if msg and hasattr(self.services, "notify"):
                self.services.notify("update", f"Prometheus updated: {msg[:120]}")
            if msg:
                self.practice_after_update()
                updater.restart_when_idle()         # same way it was started, once nothing is running

    def loop(self, background: bool = False) -> None:
        if self._stop.wait(START_DELAY):
            return
        while True:
            from prometheus.features import paused

            if paused(self.services.settings):
                pass
            elif due(self.clock(), float(self.services.store.kv_get("daily_last", 0) or 0)):
                try:
                    self.run_once(background)
                except Exception as e:       # one bad night must not end the nightly jobs for good (Q48)
                    import logging

                    logging.getLogger("prometheus.daily").warning("Tonight's jobs failed: %s", type(e).__name__)
            if self._stop.wait(CHECK_EVERY):
                return

    def start(self, background: bool = False) -> None:
        from prometheus.runtime import start_job

        start_job("daily", "Daily background jobs loop", self.loop, args=(background,), name="prometheus-daily", service=True)

    def stop(self) -> None:
        self._stop.set()
