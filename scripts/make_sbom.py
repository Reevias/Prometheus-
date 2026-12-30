"""M9 9.6: the list of every component Prometheus ships or uses, with its licence (an SBOM in CycloneDX 1.5 JSON),
and the licence check that fails when a licence isn't allowed.

    python scripts/make_sbom.py --out dist            # writes dist/sbom.cdx.json and dist/sbom.md
    python scripts/make_sbom.py --out dist --check    # ... and exits 1 if any licence is not allowed or not known
    python scripts/make_sbom.py --out dist --check --strict --gradle-report android-deps.txt   # what the Release job runs

No outside tool is used: Python parts come from the installed packages' own metadata, the rest from
docs/m9/licence_review.json (read by hand, each with where it was read). Nothing is guessed: a licence that can't be
read is "UNKNOWN" and fails the check. `--strict` also fails when a declared extra (voice, photos, ...) isn't installed,
because then the list would be incomplete.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
import uuid
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REVIEW = ROOT / "docs" / "m9" / "licence_review.json"
RUNTIME_EXTRAS = ("desktop", "browser", "photos", "voice", "antigravity")     # 'dev' is test-only and not shipped
COPYLEFT = re.compile(r"GPL|LGPL|AGPL|MPL|EPL|CDDL|EUPL|SSPL|CPL|OSL|Sleepycat", re.I)
ALIASES = {
    "mit license": "MIT", "mit": "MIT", "the mit license": "MIT", "mit-0": "MIT-0", "expat": "MIT",
    "apache software license": "Apache-2.0", "apache license 2.0": "Apache-2.0", "apache 2.0": "Apache-2.0", "apache-2.0": "Apache-2.0",
    "apache license, version 2.0": "Apache-2.0", "apache 2": "Apache-2.0", "apache license": "Apache-2.0", "apache": "Apache-2.0",
    "bsd license": "BSD", "bsd": "BSD", "bsd-2-clause": "BSD-2-Clause", "bsd-3-clause": "BSD-3-Clause", "new bsd license": "BSD-3-Clause",
    "bsd 3-clause": "BSD-3-Clause", "3-clause bsd license": "BSD-3-Clause", "simplified bsd": "BSD-2-Clause", "bsd 2-clause": "BSD-2-Clause",
    "isc license (iscl)": "ISC", "isc license": "ISC", "isc": "ISC", "python software foundation license": "PSF-2.0",
    "psf-2.0": "PSF-2.0", "psf": "PSF-2.0", "the unlicense (unlicense)": "Unlicense", "unlicense": "Unlicense",
    "mozilla public license 2.0 (mpl 2.0)": "MPL-2.0", "mpl-2.0": "MPL-2.0", "gnu lesser general public license v3 (lgplv3)": "LGPL-3.0",
    "gnu lesser general public license v3 or later (lgplv3+)": "LGPL-3.0", "lgpl-3.0": "LGPL-3.0", "lgpl-3.0-or-later": "LGPL-3.0",
    "cc0 1.0 universal (cc0 1.0) public domain dedication": "CC0-1.0", "cc0-1.0": "CC0-1.0", "public domain": "Unlicense",
    "zlib": "Zlib", "zlib/libpng license": "Zlib", "0bsd": "0BSD", "hpnd": "HPND", "blueoak-1.0.0": "BlueOak-1.0.0",
}


def canon(name: str) -> str:
    n = (name or "").strip()
    return ALIASES.get(n.lower(), n)


def licence_of(meta) -> tuple[str, str]:
    """(an SPDX-like expression, where it came from) from a package's metadata, or ('UNKNOWN', '')."""
    expr = (meta.get("License-Expression") or "").strip()
    if expr:
        return expr, "License-Expression"
    classes = [c.split("::")[-1].strip() for c in (meta.get_all("Classifier") or []) if c.startswith("License :: ")
               and "OSI Approved" in c or c.startswith("License :: Public Domain")]
    classes = [c for c in classes if c not in ("OSI Approved",)]
    if classes:
        return " OR ".join(dict.fromkeys(canon(c) for c in classes)), "Classifier"
    lic = (meta.get("License") or "").strip()
    if lic and "\n" not in lic and len(lic) <= 80:
        return lic, "License field"
    if lic:                                                     # a whole licence text pasted in: look for a clear name
        head = lic[:400].lower()
        for needle, name in (("apache license", "Apache-2.0"), ("mit license", "MIT"), ("permission is hereby granted, free of charge", "MIT"),
                             ("redistribution and use in source and binary forms", "BSD")):
            if needle in head:
                return name, "License text"
    return "UNKNOWN", ""


def evaluate(expr: str, allowed: set[str]) -> tuple[bool, list[str]]:
    """Is this licence expression allowed? 'A OR B': one allowed alternative is enough; 'A AND B': all must be.
    Returns (ok, the names that are not allowed)."""
    expr = expr.replace("(", " ").replace(")", " ")
    ors = [p for p in re.split(r"\s+OR\s+|\s*;\s*|\s+or\s+|\s*/\s*", expr) if p.strip()]
    bad_all: list[str] = []
    for alt in ors:
        parts = [canon(p) for p in re.split(r"\s+AND\s+|\s+and\s+", alt) if p.strip()]
        bad = [p for p in parts if p not in allowed and p.replace("-only", "").replace("-or-later", "") not in allowed]
        if not bad:
            return True, []
        bad_all = bad
    return False, bad_all


def requirement_name(req: str) -> str:
    return re.split(r"[ ;\[<>=!~(]", req, maxsplit=1)[0].strip()


def python_components(strict: bool) -> tuple[list[dict], list[str]]:
    """Every installed distribution reachable from `prometheus` and its runtime extras."""
    top = metadata.distribution("prometheus")
    seen: dict[str, metadata.Distribution] = {}
    missing: list[str] = []
    queue = [(requirement_name(r), "required") for r in (top.requires or []) if "extra ==" not in r]
    for r in top.requires or []:
        m = re.search(r"extra\s*==\s*['\"]([^'\"]+)['\"]", r)
        if m and m.group(1) in RUNTIME_EXTRAS:
            queue.append((requirement_name(r), f"extra {m.group(1)}"))
    scope = {}
    while queue:
        name, why = queue.pop()
        key = re.sub(r"[-_.]+", "-", name).lower()
        if key in seen:
            continue
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            if why != "marker" and "extra" in why:
                missing.append(f"{name} ({why})")
            continue
        seen[key] = dist
        scope[key] = why
        for r in dist.requires or []:
            if "extra ==" in r:
                continue
            if ";" in r and "platform_system" in r and "Windows" not in r and "win32" not in r and "linux" in r.lower():
                continue
            queue.append((requirement_name(r), "marker" if ";" in r else "dependency"))
    out = []
    for key, dist in sorted(seen.items()):
        expr, where = licence_of(dist.metadata)
        out.append({"name": dist.metadata["Name"], "version": dist.version, "type": "library", "source": "pip",
                    "licence": expr, "read_from": where or "not found in the package", "scope": scope[key]})
    return out, missing


def gradle_components(report: str, review: dict) -> list[dict]:
    out, seen = [], set()
    groups = review.get("android_licences_by_group", {})
    for line in report.splitlines():
        m = re.search(r"[+\\|\- ]+---\s+([\w.\-]+):([\w.\-]+):([\w.\-\[\],+]+?)(?:\s*->\s*([\w.\-]+))?(?:\s|\(|$)", line)
        if not m:
            continue
        group, art, ver = m.group(1), m.group(2), m.group(4) or m.group(3)
        if (group, art) in seen:
            continue
        seen.add((group, art))
        lic = next((v for prefix, v in sorted(groups.items(), key=lambda kv: -len(kv[0])) if group.startswith(prefix)), "UNKNOWN")
        out.append({"name": f"{group}:{art}", "version": ver, "type": "library", "source": "gradle (the Android app)",
                    "licence": lic, "read_from": "docs/m9/licence_review.json by group", "scope": "android"})
    return out


def build(review: dict, gradle_report: str = "", strict: bool = False, require_signed: bool = False):
    comps, missing = python_components(strict)
    for m in review.get("manual_components", []):
        comps.append({"name": m["name"], "version": m["version"], "type": m["type"], "source": m["source"], "licence": m["licence"],
                      "read_from": m["read_from"], "scope": "manual", "status": m.get("status", "reviewed")})
    if gradle_report:
        comps += gradle_components(gradle_report, review)
    overrides = {o["name"].lower().replace("_", "-"): o for o in review.get("licence_overrides", [])}
    for c in comps:    # a licence read by hand from the project's own LICENSE file, when its package file gives none
        o = overrides.get(c["name"].lower().replace("_", "-"))
        if o and c["licence"] == "UNKNOWN":
            c["licence"], c["read_from"] = o["licence"], o["read_from"]
    allowed = set(review["allowed"])
    exceptions = {e["name"].lower(): e for e in review.get("exceptions", [])}
    problems, notes = [], []
    for c in comps:
        ok, bad = evaluate(c["licence"], allowed)
        exc = exceptions.get(c["name"].lower())  # exact names as the generator writes them
        c["check"] = "allowed" if ok else "exception" if exc else "FAIL"
        if not ok and exc:
            notes.append(f"{c['name']} ({c['licence']}) is on the reviewed-exception list; owner signed: {exc['owner_signed']}")
            if require_signed and exc.get("owner_signed") is not True:   # AGENTS.md: copyleft needs the owner's sign-off
                problems.append(f"{c['name']} {c['version']}: {c['licence']}: reviewed but NOT signed by the owner (owner_signed in docs/m9/licence_review.json)")
        elif not ok:
            kind = "needs the owner's sign-off (copyleft)" if COPYLEFT.search(c["licence"]) else "licence unknown or not on the allowed list"
            problems.append(f"{c['name']} {c['version']}: {c['licence']}: {kind}")
        if c.get("status") == "unchecked":
            notes.append(f"{c['name']}: licence not re-read yet ({c['read_from']})")
    if strict and missing:
        problems += [f"declared but not installed here, so not listed: {m}" for m in missing]
    return comps, problems, notes, missing


def version_of_prometheus() -> str:
    return metadata.version("prometheus")


def cyclonedx(comps: list[dict], when: float) -> dict:
    items = []
    for c in sorted(comps, key=lambda c: (c["source"], c["name"].lower())):
        entry = {"type": c["type"], "name": c["name"], "version": c["version"],
                 "licenses": [{"expression": c["licence"]}] if re.search(r"\s(AND|OR)\s", c["licence"]) else [{"license": {"name" if c["licence"] == "UNKNOWN" else "id": c["licence"]}}],
                 "properties": [{"name": "prometheus:source", "value": c["source"]}, {"name": "prometheus:licence-read-from", "value": c["read_from"]},
                                {"name": "prometheus:check", "value": c["check"]}, {"name": "prometheus:scope", "value": c["scope"]}]}
        if c["source"] == "pip":
            entry["purl"] = f"pkg:pypi/{c['name'].lower().replace('_', '-')}@{c['version']}"
        elif c["source"].startswith("npm"):
            entry["purl"] = f"pkg:npm/{c['name'].replace('@', '%40', 1)}@{c['version']}"
        elif c["source"].startswith("gradle"):
            g, a = c["name"].split(":", 1)
            entry["purl"] = f"pkg:maven/{g}/{a}@{c['version']}"
        items.append(entry)
    body = json.dumps(items, sort_keys=True)
    return {"bomFormat": "CycloneDX", "specVersion": "1.5", "version": 1,
            "serialNumber": "urn:uuid:" + str(uuid.uuid5(uuid.NAMESPACE_URL, hashlib.sha256(body.encode()).hexdigest())),
            "metadata": {"timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(when)),
                         "component": {"type": "application", "name": "Prometheus", "version": version_of_prometheus(),
                                       "licenses": [{"license": {"id": "PolyForm-Strict-1.0.0"}}]},
                         "tools": {"components": [{"type": "application", "name": "scripts/make_sbom.py", "version": "1"}]}},
            "components": items}


def markdown(comps: list[dict], problems: list[str], notes: list[str]) -> str:
    lines = [f"# Prometheus: components and licences ({len(comps)})", "",
             "Made by `scripts/make_sbom.py` from the installed packages' own metadata and `docs/m9/licence_review.json`.", ""]
    if problems:
        lines += ["## Problems (the check fails)", *[f"- {p}" for p in problems], ""]
    if notes:
        lines += ["## Needs a look", *[f"- {n}" for n in notes], ""]
    lines += ["| Component | Version | Licence | Where it comes from | Check |", "|---|---|---|---|---|"]
    for c in sorted(comps, key=lambda c: (c["source"], c["name"].lower())):
        lines.append(f"| {c['name']} | {c['version']} | {c['licence']} | {c['source']} | {c['check']} |")
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="dist")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--require-signed", action="store_true", help="fail while any copyleft exception is not signed by the owner (used when publishing)")
    ap.add_argument("--gradle-report", default="")
    args = ap.parse_args(argv)
    review = json.loads(REVIEW.read_text(encoding="utf-8"))
    report = Path(args.gradle_report).read_text(encoding="utf-8", errors="replace") if args.gradle_report else ""
    comps, problems, notes, _ = build(review, report, args.strict, args.require_signed)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    when = float(os.environ.get("SOURCE_DATE_EPOCH", time.time()))
    (out / "sbom.cdx.json").write_text(json.dumps(cyclonedx(comps, when), indent=2, sort_keys=True), encoding="utf-8")
    (out / "sbom.md").write_text(markdown(comps, problems, notes), encoding="utf-8")
    print(f"{len(comps)} components written to {out}")
    for n in notes:
        print("note:", n)
    for p in problems:
        print("PROBLEM:", p)
    return 1 if (args.check and problems) else 0


if __name__ == "__main__":
    sys.exit(main())
