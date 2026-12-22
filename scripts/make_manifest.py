"""M9 9.6: the install manifest (what Setup.exe puts where, and what it can change on the computer) and the SHA-256 list.

    python scripts/make_manifest.py --dist dist       # writes dist/install-manifest.json and dist/SHA256SUMS.txt

The manifest is written from facts in scripts/install-windows.ps1, installer/prometheus.iss and prometheus/config.py:
tests/test_m9_manifest.py checks that every path, package and command named here still appears in those files, so the
manifest can't quietly go out of date. SHA256SUMS.txt lists every file in dist (the installer, the phone app, the
component list) so a download can be checked: in PowerShell, `Get-FileHash .\\Prometheus-Setup.exe -Algorithm SHA256`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

MANIFEST = {
    "installer": {
        "file": "Prometheus-Setup.exe", "kind": "Inno Setup (built by .github/workflows/release.yml)", "signed": False,
        "needs_administrator": False,
        "puts": [{"where": r"%LOCALAPPDATA%\Programs\Prometheus Setup", "what": ["install-windows.ps1", "prometheus.ico"]}],
        "then_runs": r"scripts\install-windows.ps1 (a PowerShell window shows the progress)",
    },
    "install_script_does": [
        {"step": "Gets missing tools with winget", "tools": [
            {"name": "Git", "winget_id": "Git.Git"}, {"name": "Python 3.14", "winget_id": "Python.Python.3.14"},
            {"name": "Android Platform Tools (adb)", "winget_id": "Google.PlatformTools"}, {"name": "Ollama", "winget_id": "Ollama.Ollama"}]},
        {"step": "Downloads Prometheus", "where": r"%USERPROFILE%\Prometheus-", "how": "git clone (updates later with git pull --ff-only)"},
        {"step": "Makes a private Python environment", "where": r"%USERPROFILE%\Prometheus-\.venv", "installs": "pip install -e .[desktop,browser,photos,voice]"},
        {"step": "Downloads the private laptop AI and the memory-search model through Ollama (if Ollama is there)", "models": ["granite4.2:3b", "embeddinggemma-2:270m"]},
        {"step": "Asks the owner for a password (first install only)", "stores": r"%LOCALAPPDATA%\Prometheus\settings.json (a salted hash, never the password)"},
        {"step": "Makes shortcuts", "where": ["Desktop", "Start menu"], "icon": "prometheus.ico", "app_id": "Reevias.Prometheus"},
        {"step": "Voice (only where it installs): downloads voice models, starts with Windows", "where": r"Start menu\Programs\Startup\Prometheus (background).lnk"},
    ],
    "data_and_secrets": {
        "data_folder": r"%LOCALAPPDATA%\Prometheus", "holds": ["settings.json", "memory.db", "models", "journals"],
        "keys": "Windows Credential Manager, names starting 'Prometheus/' (values are never written to a file)",
        "kept_when_uninstalled": True,
    },
    "network_use": ["github.com (download and updates)", "the AI services the owner turns on (OpenRouter, Anthropic, Gemini)",
                    "the cloud copy the owner sets up (Render or a private address)", "winget, PyPI and Ollama's library during install"],
    "uninstall": {"removes": ["Desktop shortcut", "Start-menu shortcut", "Startup shortcut"], "keeps": ["the Prometheus- folder", "the data folder", "keys"],
                  "full_removal": r"scripts\uninstall-windows.ps1"},
    "android": {"file": "Prometheus.apk", "kind": "a thin app that opens the owner's own cloud copy; no data stored in the app",
                "signing": "the ANDROID_KEYSTORE secret if set, otherwise a throwaway test key (each version must then be installed fresh)"},
}


def version() -> str:
    try:
        return metadata.version("prometheus")
    except metadata.PackageNotFoundError:
        return re.search(r'^version\s*=\s*"([^"]+)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"), re.M).group(1)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write(dist: Path) -> dict:
    dist.mkdir(parents=True, exist_ok=True)
    skip = {"install-manifest.json", "SHA256SUMS.txt"}
    files = sorted(p for p in dist.iterdir() if p.is_file() and p.name not in skip)
    sums = {p.name: sha256(p) for p in files}
    doc = {"prometheus_version": version(), "made": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **MANIFEST,
           "files": [{"name": n, "sha256": s, "bytes": (dist / n).stat().st_size} for n, s in sums.items()]}
    (dist / "install-manifest.json").write_text(json.dumps(doc, indent=2), encoding="utf-8")
    (dist / "SHA256SUMS.txt").write_text("".join(f"{s}  {n}\n" for n, s in sums.items()), encoding="utf-8")
    return doc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dist", default="dist")
    args = ap.parse_args(argv)
    doc = write(Path(args.dist))
    print(f"manifest for {len(doc['files'])} file(s) in {args.dist}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
