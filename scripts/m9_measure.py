"""M9 9.2: how fast is Prometheus on THIS computer? Real numbers, three runs each, written to a file.

    python scripts/m9_measure.py --out measure-before.json            # 3 runs of everything (about 3 minutes)
    python scripts/m9_measure.py --out measure-after.json --label after
    python scripts/m9_measure.py --quick                              # 1 short run (for a test; the numbers mean little)

It starts its OWN copy of Prometheus in a temporary data folder (your real memory, keys and settings are never read or
changed) and measures: start-up time, idle memory, memory under load, how fast each page opens, how fast a typed
command is answered (no AI involved, so this is Prometheus's own time), and memory search time on 2,000 notes.
First-answer time with a real AI depends on that AI: add --with-ollama to also time a small local question if Ollama
is running (free, nothing is sent out). Also written: what else was running, because that changes every number.
Nothing here tunes anything. Goals are agreed with the owner first (docs/m9/M9_PLAN.md, 9.2).
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import socket
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

PAGES = ["/", "/v3/tasks", "/v3/agents", "/v3/skills", "/v3/memory", "/v3/approvals", "/v3/system", "/settings", "/v3/chats"]
PASSWORD = "measure password 123"
ROOT = Path(__file__).resolve().parents[1]


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def machine() -> dict:
    import psutil

    vm = psutil.virtual_memory()
    top = sorted(((p.info["memory_info"].rss if p.info["memory_info"] else 0, p.info["name"] or "?")
                  for p in psutil.process_iter(["name", "memory_info"])), reverse=True)[:6]
    return {"os": f"{platform.system()} {platform.release()}", "python": platform.python_version(), "cpu": platform.processor() or platform.machine(),
            "cpu_count": os.cpu_count(), "ram_total_gb": round(vm.total / 1024 ** 3, 2), "ram_free_gb_before": round(vm.available / 1024 ** 3, 2),
            "processes_running": len(psutil.pids()), "biggest_other_programs_mb": [[n, round(b / 1048576)] for b, n in top]}


def tree_rss_mb(pid: int) -> float:
    import psutil

    try:
        p = psutil.Process(pid)
        procs = [p] + p.children(recursive=True)
        return round(sum(x.memory_info().rss for x in procs if x.is_running()) / 1048576, 1)
    except psutil.Error:
        return 0.0


def one_run(idle_seconds: int, with_ollama: bool, quick: bool) -> dict:
    import httpx

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        env = {**os.environ, "PROMETHEUS_HOME": str(Path(tmp) / "data"), "HOME": tmp, "USERPROFILE": tmp, "PYTHONUTF8": "1"}
        subprocess.run([sys.executable, "-m", "prometheus.cli", "init", "--password-stdin"], input=PASSWORD + "\n", text=True,
                       env=env, cwd=ROOT, check=True, capture_output=True)
        port = free_port()
        t0 = time.perf_counter()
        proc = subprocess.Popen([sys.executable, "-m", "prometheus.cli", "serve", "--port", str(port)], env=env, cwd=ROOT,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        base = f"http://127.0.0.1:{port}"
        try:
            started = None
            while time.perf_counter() - t0 < 120:
                try:
                    if httpx.get(base + "/healthz", timeout=1).status_code == 200:
                        started = time.perf_counter() - t0
                        break
                except httpx.HTTPError:
                    time.sleep(0.1)
            if started is None:
                return {"error": "Prometheus did not start in 120 seconds"}
            c = httpx.Client(base_url=base, follow_redirects=False, timeout=30)
            r = c.post("/login", data={"password": PASSWORD})
            csrf = c.cookies.get("csrf_token")
            out = {"startup_s": round(started, 2)}
            time.sleep(1 if quick else idle_seconds)
            out["idle_ram_mb"] = tree_rss_mb(proc.pid)
            pages = {}
            for path in PAGES:
                times = []
                for _ in range(3):
                    t = time.perf_counter()
                    c.get(path, follow_redirects=True)
                    times.append(time.perf_counter() - t)
                pages[path] = round(statistics.median(times) * 1000)
            out["page_ms_median"] = pages
            # a typed command with no AI: a timer is understood by Prometheus itself
            t = time.perf_counter()
            r = c.post("/api/v3/send", data={"text": "remember that the measure test ran"}, headers={"X-CSRF-Token": csrf})
            chat = r.json().get("chat_id")
            while time.perf_counter() - t < 20:
                if "Saved to memory" in c.get(f"/c/{chat}/messages").text:
                    break
                time.sleep(0.05)
            out["typed_command_answer_ms"] = round((time.perf_counter() - t) * 1000)
            # memory under load: 30 pages at once, three times, sampling memory while it runs
            peak = [0.0]
            stop = threading.Event()

            def sample():
                while not stop.is_set():
                    peak[0] = max(peak[0], tree_rss_mb(proc.pid))
                    time.sleep(0.1)

            threading.Thread(target=sample, daemon=True).start()
            def hit(p):
                try:
                    httpx.get(base + p, cookies=dict(c.cookies), timeout=60, follow_redirects=True)
                except httpx.HTTPError:
                    pass
            for _ in range(1 if quick else 3):
                ts = [threading.Thread(target=hit, args=(PAGES[i % len(PAGES)],)) for i in range(30)]
                [x.start() for x in ts]
                [x.join() for x in ts]
            stop.set()
            out["ram_under_load_mb"] = round(peak[0], 1)
            if with_ollama:
                out["first_answer_with_ollama_s"] = ollama_first_answer(c, csrf)
            return out
        finally:
            proc.terminate()
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                proc.kill()


def ollama_first_answer(c, csrf) -> float | None:
    import httpx

    try:
        if httpx.get("http://127.0.0.1:11434/api/tags", timeout=2).status_code != 200:
            return None
    except httpx.HTTPError:
        return None
    t = time.perf_counter()
    chat = c.post("/api/v3/send", data={"text": "Say hello in five words."}, headers={"X-CSRF-Token": csrf}).json().get("chat_id")
    while time.perf_counter() - t < 180:
        if "assistant" in c.get(f"/c/{chat}/messages").text and "model-tag" in c.get(f"/c/{chat}/messages").text:
            return round(time.perf_counter() - t, 1)
        time.sleep(0.3)
    return None


def search_times(notes: int, repeats: int) -> dict:
    """Memory search on `notes` made-up notes, in a temporary data folder."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        os.environ["PROMETHEUS_HOME"] = str(Path(tmp) / "data")
        from prometheus.memory import search
        from prometheus.memory.store import Store

        store = Store(Path(tmp) / "m.db")
        words = ["physics", "maths", "exam", "revision", "lecture", "assignment", "project", "download", "report", "budget"]
        for i in range(notes):
            store.add_memory(f"Note {i}: {words[i % 10]} {words[(i * 7) % 10]} about topic {i % 97} on day {i % 28}", source="chat")
        times = []
        for q in ("physics exam revision", "budget report", "assignment topic 42", "lecture day 12"):
            for _ in range(repeats):
                t = time.perf_counter()
                search.search(store, q)
                times.append((time.perf_counter() - t) * 1000)
        return {"notes": notes, "median_ms": round(statistics.median(times), 1), "worst_ms": round(max(times), 1)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="measure.json")
    ap.add_argument("--label", default="before")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--idle-seconds", type=int, default=30)
    ap.add_argument("--with-ollama", action="store_true")
    ap.add_argument("--quick", action="store_true")
    args = ap.parse_args(argv)
    runs = 1 if args.quick else args.runs
    doc = {"label": args.label, "when": time.strftime("%Y-%m-%d %H:%M"), "machine": machine(), "runs": [], "note":
           "Three runs each; compare medians. Other programs running change every number: see machine.biggest_other_programs_mb."}
    for i in range(runs):
        print(f"run {i + 1} of {runs} ...", flush=True)
        doc["runs"].append(one_run(args.idle_seconds, args.with_ollama, args.quick))
    doc["memory_search"] = search_times(200 if args.quick else 2000, 2 if args.quick else 5)
    ok = [r for r in doc["runs"] if "error" not in r]
    if ok:
        doc["median"] = {k: round(statistics.median(r[k] for r in ok), 2) for k in ("startup_s", "idle_ram_mb", "ram_under_load_mb", "typed_command_answer_ms")}
        doc["median"]["page_ms"] = {p: round(statistics.median(r["page_ms_median"][p] for r in ok)) for p in PAGES}
    Path(args.out).write_text(json.dumps(doc, indent=2), encoding="utf-8")
    print(json.dumps(doc.get("median", doc["runs"]), indent=2))
    print("memory search:", doc["memory_search"])
    print("written to", args.out)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
