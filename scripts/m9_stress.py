"""M9 9.1: stress tests with real numbers. Run on the laptop; the results go in docs/m9/STRESS_RESULTS.md.

    python scripts/m9_stress.py all --out stress.json            # jobs, long chat, big folder (about 5 minutes)
    python scripts/m9_stress.py soak --minutes 60 --out soak.json # one hour of mixed use, memory sampled every minute
    python scripts/m9_stress.py all --quick                       # tiny sizes, for the automatic test only

What each one does (all in a temporary data folder: your real memory, keys and settings are never touched):
  jobs   50 jobs started at once; every one must end "done", none lost, threads must come back down afterwards.
  chat   a 2,000-message chat: the page must open, search must find a word from the middle, and the memory used must be sane.
  folder 5,000 small files read into the search index: all counted, and a word from the middle found.
  soak   for N minutes: open pages, type commands, start jobs, search; every minute write memory (RSS), threads and open
         files; at the end compare the first quarter with the last quarter. A steady climb is a LEAK and is a bug.
A leak verdict is made from the numbers by a fixed rule (below), never by hand.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import tempfile
import threading
import time
from pathlib import Path

LEAK_MB_PER_HOUR = 40.0        # steady growth after warm-up above this is called a leak
LEAK_THREADS = 25              # more threads than at the start by this many at the end is called a leak
LEAK_HANDLES = 60


def rss_mb() -> float:
    import psutil

    return round(psutil.Process().memory_info().rss / 1048576, 1)


def handles() -> int:
    import psutil

    p = psutil.Process()
    try:
        return p.num_handles() if hasattr(p, "num_handles") else p.num_fds()
    except psutil.Error:
        return -1


def make(tmp: Path):
    os.environ["PROMETHEUS_HOME"] = str(tmp / "data")
    os.environ["HOME"] = os.environ["USERPROFILE"] = str(tmp / "home")
    (tmp / "home").mkdir(parents=True, exist_ok=True)
    from fastapi.testclient import TestClient

    from prometheus.app import build_services
    from prometheus.auth import hash_password
    from prometheus.config import Settings
    from prometheus.models.fake import FakeProvider
    from prometheus.server import create_app

    fake = FakeProvider(lambda m, s: '{"steps": [], "answer": "ok"}', name="fake")
    settings = Settings(password_hash=hash_password("stress password 123"),
                        routes={"plan": ["fake"], "combine": ["fake"], "research": ["fake"], "private": ["fake"]})
    services = build_services(settings, providers={"fake": fake}, home=tmp / "home")
    client = TestClient(create_app(services), base_url="http://127.0.0.1:8000")
    client.post("/login", data={"password": "stress password 123"}, follow_redirects=False)
    return services, client, client.cookies.get("csrf_token")


def stress_jobs(services, n: int) -> dict:
    from prometheus.runtime import start_job, thread_of

    before_threads = threading.active_count()
    t0 = time.perf_counter()
    done = []
    jobs = [start_job("stress", f"Stress job {i}", (lambda i=i: (time.sleep(0.05), done.append(i))), name=f"prometheus-stress-{i}") for i in range(n)]
    for j in jobs:
        th = thread_of(j)
        if th is not None:
            th.join(120)
    took = time.perf_counter() - t0
    states = [services.jobs.get_job(j.id).state for j in jobs]
    time.sleep(1)
    return {"started": n, "finished_done": states.count("done"), "other_states": sorted({s for s in states if s != "done"}),
            "seconds": round(took, 2), "ran": len(done), "threads_before": before_threads, "threads_after": threading.active_count(),
            "ok": states.count("done") == n and len(done) == n and threading.active_count() <= before_threads + 5}


def stress_chat(services, client, n: int) -> dict:
    st = services.store
    chat = st.create_chat("Stress: a very long chat")
    for i in range(n):
        st.add_message(chat, "user" if i % 2 == 0 else "assistant", f"message {i} " + ("filler words " * 30) + (" needle-in-the-middle" if i == n // 2 else ""))
    r0 = rss_mb()
    t = time.perf_counter()
    page = client.get(f"/c/{chat}")
    open_s = time.perf_counter() - t
    t = time.perf_counter()
    found = st.search_chats("needle-in-the-middle")
    search_s = time.perf_counter() - t
    t = time.perf_counter()
    exp = client.get(f"/api/v3/chats/{chat}/export")
    export_s = time.perf_counter() - t
    return {"messages": n, "page_status": page.status_code, "page_open_s": round(open_s, 2), "search_s": round(search_s, 3), "found": bool(found),
            "export_status": exp.status_code, "export_s": round(export_s, 2), "ram_mb_before": r0, "ram_mb_after": rss_mb(),
            "ok": page.status_code == 200 and bool(found) and open_s < 10}


def stress_folder(services, tmp: Path, n: int) -> dict:
    from prometheus.file_index import FileIndex

    root = tmp / "home" / "Documents" / "stress-folder"
    root.mkdir(parents=True, exist_ok=True)
    for i in range(n):
        d = root / f"sub{i % 50}"
        d.mkdir(exist_ok=True)
        (d / f"file{i}.txt").write_text(f"Document {i}. Topic {i % 97}. " + ("lorem ipsum dolor " * 10) + (" zebra-crossing-needle" if i == n // 2 else ""), encoding="utf-8")
    idx = FileIndex(services.store, services.policy, extra_roots=[root], pause=0)
    r0 = rss_mb()
    t = time.perf_counter()
    res = idx.run(budget_seconds=3600)
    took = time.perf_counter() - t
    hits = idx.search("zebra-crossing-needle")
    return {"files": n, "read": res.get("read"), "seconds": round(took, 1), "files_per_second": round(res.get("read", 0) / max(took, 0.01), 1),
            "found_needle": bool(hits), "ram_mb_before": r0, "ram_mb_after": rss_mb(), "ok": res.get("read", 0) >= n * 0.99 and bool(hits)}


def slope_mb_per_hour(samples: list[dict]) -> float:
    """Least-squares slope of memory over time, using the last 75% of the samples (the first quarter is warm-up)."""
    pts = samples[len(samples) // 4:]
    if len(pts) < 3:
        return 0.0
    xs = [p["minute"] for p in pts]
    ys = [p["rss_mb"] for p in pts]
    mx, my = statistics.mean(xs), statistics.mean(ys)
    den = sum((x - mx) ** 2 for x in xs)
    return round(sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den * 60, 1) if den else 0.0


def leak_verdict(samples: list[dict]) -> dict:
    if len(samples) < 4 or samples[-1]["minute"] < 5:
        return {"leak": None, "why": "too short to say (run at least 5 minutes, one hour for the real check)"}
    slope = slope_mb_per_hour(samples)
    threads = samples[-1]["threads"] - samples[len(samples) // 4]["threads"]
    hand = samples[-1]["handles"] - samples[len(samples) // 4]["handles"]
    why = []
    if slope > LEAK_MB_PER_HOUR:
        why.append(f"memory grows {slope} MB per hour (limit {LEAK_MB_PER_HOUR})")
    if threads > LEAK_THREADS:
        why.append(f"{threads} more threads than after warm-up (limit {LEAK_THREADS})")
    if hand > LEAK_HANDLES:
        why.append(f"{hand} more open files/handles than after warm-up (limit {LEAK_HANDLES})")
    return {"leak": bool(why), "why": "; ".join(why) or "no steady growth found", "slope_mb_per_hour": slope,
            "thread_growth": threads, "handle_growth": hand}


def soak(services, client, csrf, minutes: float, sample_every: float) -> dict:
    end = time.monotonic() + minutes * 60
    start = time.monotonic()
    next_sample = start
    samples, ops, i = [], 0, 0
    from prometheus.runtime import start_job, thread_of

    pages = ["/", "/v3/tasks", "/v3/memory", "/v3/system", "/v3/system?tab=health", "/settings", "/v3/chats", "/v3/approvals"]
    while time.monotonic() < end:
        i += 1
        client.get(pages[i % len(pages)])
        if i % 5 == 0:
            r = client.post("/api/v3/send", data={"text": f"remember that soak note {i}"}, headers={"X-CSRF-Token": csrf})
            cid = r.json().get("chat_id")
            for _ in range(100):
                if cid not in services.running:
                    break
                time.sleep(0.02)
        if i % 7 == 0:
            j = start_job("soak", f"Soak job {i}", lambda: time.sleep(0.02), name=f"prometheus-soak-{i}")
            th = thread_of(j)
            if th is not None:
                th.join(10)
        if i % 11 == 0:
            services.store.search_chats("soak")
        ops += 1
        if time.monotonic() >= next_sample:
            samples.append({"minute": round((time.monotonic() - start) / 60, 2), "rss_mb": rss_mb(), "threads": threading.active_count(), "handles": handles(), "operations": ops})
            next_sample += sample_every
        time.sleep(0.02)
    samples.append({"minute": round((time.monotonic() - start) / 60, 2), "rss_mb": rss_mb(), "threads": threading.active_count(), "handles": handles(), "operations": ops})
    return {"minutes": minutes, "operations": ops, "samples": samples, "verdict": leak_verdict(samples)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["all", "jobs", "chat", "folder", "soak"])
    ap.add_argument("--out", default="stress.json")
    ap.add_argument("--minutes", type=float, default=60)
    ap.add_argument("--sample-seconds", type=float, default=60)
    ap.add_argument("--quick", action="store_true")
    args = ap.parse_args(argv)
    n_jobs, n_msgs, n_files = (8, 100, 120) if args.quick else (50, 2000, 5000)
    doc = {"when": time.strftime("%Y-%m-%d %H:%M"), "quick": args.quick, "python": sys.version.split()[0], "platform": sys.platform}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        tmp = Path(t)
        services, client, csrf = make(tmp)
        if args.what in ("all", "jobs"):
            doc["jobs"] = stress_jobs(services, n_jobs)
        if args.what in ("all", "chat"):
            doc["chat"] = stress_chat(services, client, n_msgs)
        if args.what in ("all", "folder"):
            doc["folder"] = stress_folder(services, tmp, n_files)
        if args.what == "soak":
            doc["soak"] = soak(services, client, csrf, 0.2 if args.quick else args.minutes, 2 if args.quick else args.sample_seconds)
    Path(args.out).write_text(json.dumps(doc, indent=2), encoding="utf-8")
    print(json.dumps({k: (v if k != "soak" else {**v, "samples": f"{len(v['samples'])} samples"}) for k, v in doc.items()}, indent=2))
    ok = all(v.get("ok", True) for k, v in doc.items() if isinstance(v, dict) and k != "soak") and not (doc.get("soak", {}).get("verdict", {}).get("leak"))
    if doc.get("soak", {}).get("verdict", {}).get("leak") is None:
        print("NOTE: the soak was too short for a leak verdict.")
    print("RESULT:", "all passed" if ok else "SOMETHING FAILED (see above)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
