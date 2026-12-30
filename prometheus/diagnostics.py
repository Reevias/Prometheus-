"""M9 9.4: "Copy a report": one block of plain text the owner can paste to someone helping fix a problem.

It holds: version, Python, Windows, memory and disk, the health check (9.1), the AIs and their state, counts of tasks
and approvals, and which workers are running. It never holds: key values, passwords, chat or memory text, task titles,
file names, e-mail or the user name (the home folder is written as ~). The finished text is scanned for secrets
before it is returned; if the scan finds anything the report is refused rather than shown.
"""
from __future__ import annotations

import os
import platform
import re
import sys
import time
from pathlib import Path

from prometheus import selfcheck


class ReportBlocked(RuntimeError):
    """The scanner found something that looks like a secret in the report: nothing is shown."""


def _scrub(text: str) -> str:
    """Home folder → ~, and the Windows user name wherever it still appears."""
    home = str(Path.home())
    names = {Path.home().name, os.environ.get("USERNAME", ""), os.environ.get("USER", "")}
    for h in {home, home.replace("\\", "/")}:
        if h and len(h) > 3:
            text = text.replace(h, "~")
    for n in names:
        if n and len(n) >= 3 and n.lower() not in ("user", "home", "root", "users"):
            text = re.sub(re.escape(n), "<user>", text, flags=re.IGNORECASE)
    return text


def build_report(services, telemetry=None, now: float | None = None) -> str:
    from prometheus.launcher import version
    from prometheus.safety.secrets import find_secrets

    now = time.time() if now is None else now
    lines = ["Prometheus diagnostics report", f"Made: {time.strftime('%d %b %Y %H:%M', time.localtime(now))}",
             "No keys, passwords, chat text or file names are in this report.", ""]
    lines += [f"Version: {version()}", f"Python: {platform.python_version()}",
              f"System: {platform.system()} {platform.release()} ({platform.machine()})"]
    t = telemetry.get_telemetry() if telemetry is not None else {}
    if t.get("ram"):
        lines.append(f"Memory: {t['ram']['used_gb']} of {t['ram']['total_gb']} GB used")
    if t.get("disk"):
        lines.append(f"Disk: {t['disk']['free_gb']} GB free of {t['disk']['total_gb']} GB")
    lines.append("GPU: " + (f"{t['gpu']['model']} at {t['gpu']['percent']}%" if t.get("gpu") else "not available (not readable on this computer)")
                 if t else "GPU: not read")
    try:
        import psutil

        lines.append(f"Prometheus uses {round(psutil.Process(os.getpid()).memory_info().rss / 1048576)} MB of memory, "
                     f"{psutil.Process(os.getpid()).num_threads()} threads")
    except Exception:                                    # noqa: BLE001
        pass
    lines += ["", "Health check", selfcheck.render_text(selfcheck.run_checks(services, now=now)), ""]
    lines.append("AIs: " + ", ".join(f"{m['name']} ({'resting' if m['resting'] else 'ready' if m['available'] else 'not set up'})"
                                     for m in services.router.status_detail()))
    try:
        unfinished = services.jobs.list_unfinished() if services.jobs is not None else []
        by_state: dict[str, int] = {}
        for j in unfinished:
            by_state[j.state] = by_state.get(j.state, 0) + 1
        lines.append("Unfinished tasks: " + (", ".join(f"{n} {s}" for s, n in sorted(by_state.items())) or "none"))
        lines.append(f"Approvals waiting: {len(services.store.big_approvals())}")
    except Exception:                                    # noqa: BLE001
        lines.append("Tasks: couldn't be read")
    text = _scrub("\n".join(lines))
    if find_secrets(text):
        raise ReportBlocked("The report looked like it held a secret, so it was not made.")
    return text
