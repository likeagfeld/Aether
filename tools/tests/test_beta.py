"""Numbered beta builds ("0.3 beta N"): manager/release/BETA is the one number; package.ps1 -Beta bumps it."""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import sbuild  # noqa: E402

BETA = ROOT / "manager" / "release" / "BETA"
PS1 = ROOT / "manager" / "release" / "package.ps1"


def test_the_beta_file_is_one_number():
    assert re.fullmatch(r"(0|[1-9][0-9]?)\n?", BETA.read_text(encoding="ascii"))


def test_the_menu_build_takes_the_beta_from_the_file(tmp_path, monkeypatch):
    monkeypatch.delenv("OM_BETA", raising=False)
    monkeypatch.delenv("OM_BUILD_ID", raising=False)
    f = tmp_path / "BETA"
    monkeypatch.setattr(sbuild, "BETA_FILE", f)
    f.write_text("0\n")
    assert sbuild.beta() == 0 and "-DOM_BETA=0" not in " ".join(sbuild.build_id_flags())
    f.write_text("3\n")
    assert sbuild.beta() == 3 and "-DOM_BETA=3" in sbuild.build_id_flags()


def test_OM_BETA_overrides_the_file(tmp_path, monkeypatch):
    f = tmp_path / "BETA"
    f.write_text("4\n")
    monkeypatch.setattr(sbuild, "BETA_FILE", f)
    monkeypatch.setenv("OM_BETA", "0")                       # package.ps1 -Final: no beta
    assert sbuild.beta() == 0 and not any(x.startswith("-DOM_BETA") for x in sbuild.build_id_flags())
    monkeypatch.setenv("OM_BETA", "12")
    assert sbuild.beta() == 12


def test_a_testers_build_says_so_and_a_release_cannot(monkeypatch):
    monkeypatch.delenv("OM_BUILD_ID", raising=False)
    monkeypatch.setenv("OM_BETA", "8")
    monkeypatch.delenv("OM_BETA_TEST", raising=False)
    assert sbuild.build_id_flags() == ["-DOM_BETA=8"]
    monkeypatch.setenv("OM_BETA_TEST", "1")
    assert sbuild.build_id_flags() == ["-DOM_BETA=8", "-DOM_BETA_TEST"]
    monkeypatch.setenv("OM_BETA", "0")
    with pytest.raises(SystemExit, match="OM_BETA_TEST"):
        sbuild.build_id_flags()
    assert "OM_BETA_TEST" not in _ps1()                      # package.ps1 never hands it to the build


@pytest.mark.skipif(shutil.which("sh") is None, reason="no sh")
@pytest.mark.parametrize("name", ["OM_BUILD_ID", "OM_BETA", "OM_BETA_TEST"])
def test_the_build_script_hands_the_name_to_the_container(tmp_path, name):
    fake = tmp_path / "docker"
    fake.write_bytes(b'#!/bin/sh\nprintf "%s\\n" "$@"\n')
    fake.chmod(0o755)
    env = {**os.environ, "PATH": str(tmp_path) + os.pathsep + os.environ["PATH"], "OM_BETA": "8", "OM_BETA_TEST": "1"}
    r = subprocess.run(["sh", "tools/sbuild.sh", "--app"], cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
    args = r.stdout.splitlines()
    assert args[:2] == ["run", "--rm"] and args[-1] == "--app", r.stdout + r.stderr
    assert ("-e", name) in zip(args, args[1:])


@pytest.mark.parametrize("bad", ["x", "-1", "100", "1.5"])
def test_a_bad_beta_number_stops_the_build(tmp_path, monkeypatch, bad):
    monkeypatch.setattr(sbuild, "BETA_FILE", tmp_path / "BETA")
    monkeypatch.setenv("OM_BETA", bad)
    with pytest.raises(SystemExit, match="beta"):
        sbuild.beta()


def test_version_h_reserves_room_for_the_widest_beta_tag():
    s = (ROOT / "menu/src/version.h").read_text(encoding="utf-8")
    assert '#define OM_VERSION_LINE2_WIDEST VIBEMENU_VERSION " BETA 99"' in s


def _ps1():
    return PS1.read_text(encoding="utf-8")


def test_package_beta_switch_bumps_and_commits_the_file_before_the_export():
    t = _ps1()
    assert re.search(r"\[switch\]\$Beta\b", t)
    bump = t.index("git commit")
    assert bump < t.index("$Sha = (git rev-parse") < t.index("git archive"), "the bump is not committed before HEAD is read"
    assert re.search(r'git add -- "?\$BetaFile"?', t) and re.search(r'git commit -m "Aether \$Version beta \$BetaN" -- "?\$BetaFile"?', t)
    assert "-Beta and -Final" in t, "-Beta -Final is not refused"


def test_package_passes_the_beta_to_every_consumer_and_names():
    t = _ps1()
    assert "-e OM_BETA" in t and "$env:OM_BETA" in t                     # the menu build (docker sbuild.py)
    assert "-p:AetherBeta=$BetaN" in t                                    # the Card Manager (Directory.Build.props)
    assert '$Tag = if ($BetaN -gt 0) { "$Version-beta$BetaN" } else { $Version }' in t
    assert '"Aether-$Tag-release-files"' in t
    assert t.count('"AetherCardManager-$rid-$Tag.') >= 4 and '"AetherCardManager-$rid-$Version.' not in t
    assert re.search(r"if \(\$BetaN -gt 0\) \{ \$vj\.beta = \$BetaN \}", t)   # version.json "beta"
    assert '"Aether $Version beta $BetaN"' in t                           # the draft release's name


def test_the_card_manager_reads_the_beta_file_by_default():
    p = (ROOT / "manager/Directory.Build.props").read_text(encoding="utf-8")
    assert "release/BETA" in p and '<AssemblyMetadata Include="AetherBeta" Value="$(AetherBeta)" />' in p


def test_package_ps1_parses():
    import shutil
    import subprocess
    pwsh = shutil.which("pwsh")
    if not pwsh:
        pytest.skip("no pwsh")
    cmd = ("$e=$null; [System.Management.Automation.Language.Parser]::ParseFile('%s', [ref]$null, [ref]$e) | Out-Null; "
           "$e | ForEach-Object { $_.Message }" % PS1)
    r = subprocess.run([pwsh, "-NoProfile", "-Command", cmd], capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.strip() == "", r.stdout
