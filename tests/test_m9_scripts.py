"""M9 9.1/9.2: the stress and measuring scripts run, tell the truth, and make their leak call by a fixed rule."""
from __future__ import annotations

import json
import runpy
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
stress = runpy.run_path(str(ROOT / "scripts" / "m9_stress.py"))


def samples(rss_start, per_minute, minutes=30, threads=40, handles=100):
    return [{"minute": float(m), "rss_mb": rss_start + per_minute * m, "threads": threads, "handles": handles, "operations": m * 100}
            for m in range(minutes + 1)]


def test_steady_memory_growth_is_called_a_leak_and_flat_memory_is_not():
    assert stress["leak_verdict"](samples(200, 2.0))["leak"] is True            # 120 MB per hour
    assert stress["leak_verdict"](samples(200, 0.0))["leak"] is False
    assert stress["leak_verdict"](samples(200, 0.2))["leak"] is False           # 12 MB per hour is allowed


def test_more_threads_or_handles_than_after_warm_up_is_called_a_leak():
    s = samples(200, 0.0)
    s[-1]["threads"] += 60
    assert stress["leak_verdict"](s)["leak"] is True and "threads" in stress["leak_verdict"](s)["why"]
    s = samples(200, 0.0)
    s[-1]["handles"] += 500
    assert "handles" in stress["leak_verdict"](s)["why"]


def test_warm_up_growth_in_the_first_quarter_is_ignored():
    s = samples(200, 0.0)
    for m in range(0, 7):
        s[m]["rss_mb"] = 120 + m * 12                                           # loading things at the start
    assert stress["leak_verdict"](s)["leak"] is False


def test_a_run_that_is_too_short_makes_no_claim():
    v = stress["leak_verdict"](samples(200, 50, minutes=3))
    assert v["leak"] is None and "too short" in v["why"]


def test_quick_stress_run_passes_and_writes_numbers(tmp_path):
    out = tmp_path / "s.json"
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "m9_stress.py"), "all", "--quick", "--out", str(out)],
                       capture_output=True, text=True, cwd=tmp_path, timeout=240)
    assert r.returncode == 0, r.stdout + r.stderr
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["jobs"]["finished_done"] == doc["jobs"]["started"] and doc["chat"]["found"] and doc["folder"]["found_needle"]


def test_quick_measure_run_writes_every_number_it_promises(tmp_path):
    out = tmp_path / "m.json"
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "m9_measure.py"), "--quick", "--out", str(out)],
                       capture_output=True, text=True, cwd=ROOT, timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr
    doc = json.loads(out.read_text(encoding="utf-8"))
    for key in ("startup_s", "idle_ram_mb", "ram_under_load_mb", "typed_command_answer_ms", "page_ms"):
        assert doc["median"][key], key
    assert doc["memory_search"]["notes"] and doc["machine"]["ram_total_gb"] > 0
