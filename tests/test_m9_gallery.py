"""M9 9.5: the gallery script opens every page at laptop and phone size with made-up data and none of them errors."""
from __future__ import annotations

import os
import runpy
import sys
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")


def test_gallery_makes_one_picture_per_page_and_size_and_every_page_answers(tmp_path):
    exe = os.environ.get("PROMETHEUS_CHROMIUM", "")
    try:
        with sync_api.sync_playwright() as pw:
            (pw.chromium.launch(executable_path=exe) if exe else pw.chromium.launch()).close()
    except Exception as e:                                          # no browser here: the CI job installs one
        pytest.skip(f"Chromium isn't available here: {e}")
    script = Path(__file__).resolve().parents[1] / "scripts" / "m9_gallery.py"
    ns = runpy.run_path(str(script))
    assert ns["main"](["--out", str(tmp_path / "g"), "--browser", exe]) == 0
    pages = len(ns["PAGES"])
    assert len(list((tmp_path / "g").glob("*.png"))) == pages * 2
    index = (tmp_path / "g" / "index.html").read_text(encoding="utf-8")
    assert "Laptop" in index and "Phone" in index and index.count("<img") == pages * 2
