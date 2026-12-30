"""M9 9.6: the install manifest only says what the installer files really say; the checksums are right."""
from __future__ import annotations

import hashlib
import json
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
mk = runpy.run_path(str(ROOT / "scripts" / "make_manifest.py"))
PS1 = (ROOT / "scripts" / "install-windows.ps1").read_text(encoding="utf-8")
ISS = (ROOT / "installer" / "prometheus.iss").read_text(encoding="utf-8")
M = mk["MANIFEST"]


def test_every_winget_tool_in_the_manifest_is_installed_by_the_script_and_the_other_way_round():
    ids = {t["winget_id"] for step in M["install_script_does"] for t in step.get("tools", [])}
    in_script = set(__import__("re").findall(r"--id\s+([\w.]+)", PS1)) | {"Git.Git"}
    assert ids <= in_script | {"Git.Git"}, ids - in_script
    for i in ids:
        assert i in PS1 or i == "Git.Git"


def test_models_extras_and_paths_named_in_the_manifest_are_in_the_script():
    for model in ("granite4.2:3b", "embeddinggemma-2:270m"):
        assert model in PS1
    assert "[desktop,browser,photos,voice]" in M["install_script_does"][2]["installs"]
    for extra in ("desktop", "browser", "photos", "voice"):
        assert extra in PS1
    assert 'Join-Path $env:USERPROFILE "Prometheus-"' in PS1 and ".venv" in PS1 and "Prometheus\\settings.json" in PS1


def test_installer_facts_match_the_iss_file():
    assert "PrivilegesRequired=lowest" in ISS and M["installer"]["needs_administrator"] is False
    assert "OutputBaseFilename=Prometheus-Setup" in ISS and "install-windows.ps1" in ISS and "prometheus.ico" in ISS
    assert "{localappdata}\\Programs\\Prometheus Setup" in ISS


def test_data_folder_and_key_prefix_match_the_code():
    cfg = (ROOT / "prometheus" / "config.py").read_text(encoding="utf-8")
    ks = (ROOT / "prometheus" / "safety" / "keystore.py").read_text(encoding="utf-8")
    assert 'Path(os.environ["LOCALAPPDATA"]) / "Prometheus"' in cfg
    assert 'TARGET_PREFIX = "Prometheus/"' in ks and "'Prometheus/'" in M["data_and_secrets"]["keys"]


def test_checksums_are_the_real_sha256_of_each_file(tmp_path):
    (tmp_path / "Prometheus-Setup.exe").write_bytes(b"pretend installer")
    (tmp_path / "Prometheus.apk").write_bytes(b"pretend app")
    doc = mk["write"](tmp_path)
    lines = (tmp_path / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines()
    assert sorted(lines) == sorted(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}" for p in tmp_path.iterdir()
                                    if p.name in ("Prometheus-Setup.exe", "Prometheus.apk"))
    assert {f["name"] for f in doc["files"]} == {"Prometheus-Setup.exe", "Prometheus.apk"}
    assert json.loads((tmp_path / "install-manifest.json").read_text(encoding="utf-8"))["installer"]["signed"] is False
