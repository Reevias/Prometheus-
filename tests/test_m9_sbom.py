"""M9 9.6: the SBOM and the licence check."""
from __future__ import annotations

import json
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sbom = runpy.run_path(str(ROOT / "scripts" / "make_sbom.py"))
REVIEW = json.loads((ROOT / "docs" / "m9" / "licence_review.json").read_text(encoding="utf-8"))
ALLOWED = set(REVIEW["allowed"])


@pytest.mark.parametrize("expr,ok", [("MIT", True), ("Apache-2.0 AND MIT", True), ("MIT OR GPL-3.0", True), ("GPL-3.0", False),
                                      ("MIT AND GPL-3.0", False), ("MIT License", True), ("BSD License", True),
                                      ("Apache Software License", True), ("LGPL-3.0", False), ("MPL-2.0", False),
                                      ("UNKNOWN", False), ("(MIT OR Apache-2.0)", True), ("Apache-2.0 AND CNRI-Python", True)])
def test_licence_expressions_are_judged_the_way_agents_md_says(expr, ok):
    assert sbom["evaluate"](expr, ALLOWED)[0] is ok


def test_a_copyleft_or_unknown_licence_with_no_exception_fails_the_check(monkeypatch):
    fake = [{"name": "badlib", "version": "1", "type": "library", "source": "pip", "licence": "AGPL-3.0", "read_from": "x", "scope": "dependency"},
            {"name": "mystery", "version": "1", "type": "library", "source": "pip", "licence": "UNKNOWN", "read_from": "", "scope": "dependency"},
            {"name": "goodlib", "version": "1", "type": "library", "source": "pip", "licence": "MIT", "read_from": "x", "scope": "dependency"}]
    monkeypatch.setitem(sbom["build"].__globals__, "python_components", lambda strict: (fake, []))
    comps, problems, notes, _ = sbom["build"]({**REVIEW, "manual_components": []})
    text = " ".join(problems)
    assert "badlib" in text and "sign-off" in text and "mystery" in text and "goodlib" not in text


def test_a_reviewed_exception_passes_but_is_reported_as_unsigned(monkeypatch):
    fake = [{"name": "pywebpush", "version": "2", "type": "library", "source": "pip", "licence": "MPL-2.0", "read_from": "x", "scope": "dependency"}]
    monkeypatch.setitem(sbom["build"].__globals__, "python_components", lambda strict: (fake, []))
    comps, problems, notes, _ = sbom["build"]({**REVIEW, "manual_components": []})
    assert problems == [] and any("owner signed: False" in n for n in notes) and comps[0]["check"] == "exception"


def test_strict_fails_when_a_declared_extra_is_not_installed(monkeypatch):
    monkeypatch.setitem(sbom["build"].__globals__, "python_components", lambda strict: ([], ["vosk (extra voice)"]))
    assert sbom["build"]({**REVIEW, "manual_components": []}, strict=False)[1] == []
    assert any("vosk" in p for p in sbom["build"]({**REVIEW, "manual_components": []}, strict=True)[1])


def test_gradle_report_lines_become_components_with_a_licence_by_group():
    report = """releaseRuntimeClasspath
+--- com.google.androidbrowserhelper:androidbrowserhelper:2.5.0
|    +--- androidx.browser:browser:1.4.0 -> 1.8.0
|    |    \\--- androidx.core:core:1.9.0
\\--- org.example.unknown:thing:1.0
"""
    comps = sbom["gradle_components"](report, REVIEW)
    by = {c["name"]: c for c in comps}
    assert by["androidx.browser:browser"]["version"] == "1.8.0" and by["androidx.browser:browser"]["licence"] == "Apache-2.0"
    assert by["org.example.unknown:thing"]["licence"] == "UNKNOWN"


def test_the_real_list_for_this_environment_passes_and_the_json_is_cyclonedx(tmp_path):
    assert sbom["main"](["--out", str(tmp_path), "--check"]) == 0
    doc = json.loads((tmp_path / "sbom.cdx.json").read_text(encoding="utf-8"))
    assert doc["bomFormat"] == "CycloneDX" and doc["specVersion"] == "1.5" and doc["components"]
    names = {c["name"] for c in doc["components"]}
    assert {"fastapi", "@mobilenext/mobile-mcp", "highlight.js"} <= names
    assert all(c.get("licenses") for c in doc["components"])
    assert (tmp_path / "sbom.md").read_text(encoding="utf-8").startswith("# Prometheus: components and licences")


def test_the_list_is_the_same_each_time_for_the_same_parts(tmp_path):
    import os
    os.environ["SOURCE_DATE_EPOCH"] = "1700000000"
    try:
        sbom["main"](["--out", str(tmp_path / "a")])
        sbom["main"](["--out", str(tmp_path / "b")])
    finally:
        del os.environ["SOURCE_DATE_EPOCH"]
    assert (tmp_path / "a" / "sbom.cdx.json").read_bytes() == (tmp_path / "b" / "sbom.cdx.json").read_bytes()


def test_the_pyproject_extras_are_all_known_to_the_sbom():
    import tomllib
    extras = set(tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["optional-dependencies"])
    assert extras - {"dev"} == set(sbom["RUNTIME_EXTRAS"]), "a new extra must be added to make_sbom.py's RUNTIME_EXTRAS"


def test_licence_read_by_hand_replaces_unknown_and_never_claims_a_signature():
    """First Windows run: clr_loader and py_rust_stemmers gave no licence in their package files."""
    import json
    from pathlib import Path
    review = json.loads((Path(__file__).parent.parent / "docs/m9/licence_review.json").read_text(encoding="utf-8"))
    assert {o["name"] for o in review["licence_overrides"]} >= {"clr_loader", "py_rust_stemmers"}
    assert all(o["licence"] == "MIT" and o["read_from"].startswith("https://") for o in review["licence_overrides"])
    for e in review["exceptions"]:   # only the owner can sign: a builder must never write True
        assert e["owner_signed"] is False, e["name"]
    assert {"phonemizer-fork", "espeakng-loader"} <= {e["name"] for e in review["exceptions"]}


def test_publishing_refuses_an_unsigned_copyleft_exception(monkeypatch):
    fake = [{"name": "pywebpush", "version": "2", "type": "library", "source": "pip", "licence": "MPL-2.0", "read_from": "x", "scope": "dependency"}]
    monkeypatch.setitem(sbom["build"].__globals__, "python_components", lambda strict: (fake, []))
    review = {**REVIEW, "manual_components": []}
    assert sbom["build"](review, require_signed=True)[1] and "NOT signed" in sbom["build"](review, require_signed=True)[1][0]
    signed = {**review, "exceptions": [{**e, "owner_signed": True} for e in review["exceptions"]]}
    assert sbom["build"](signed, require_signed=True)[1] == []      # once the owner signs, publishing is allowed
    assert sbom["build"](review)[1] == []                           # a practice build is not blocked


def test_the_release_workflow_requires_signatures_when_publishing():
    wf = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    assert "--require-signed" in wf and "inputs.publish" in wf
