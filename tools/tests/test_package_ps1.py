import sys
import re
from pathlib import Path

PS1 = Path(__file__).resolve().parents[2] / "manager" / "release" / "package.ps1"


def _text():
    return PS1.read_text(encoding="utf-8")


def test_the_UI_and_CLI_are_published_from_the_clean_export_not_the_working_tree():
    t = _text()
    for proj in ("VibeMenuCardManager.UI/VibeMenuCardManager.UI.csproj", "VibeMenuCardManager.Cli/VibeMenuCardManager.Cli.csproj"):
        lines = [ln for ln in t.splitlines() if proj in ln and ln.lstrip().startswith("dotnet publish")]
        assert len(lines) == 1, f"expected exactly one `dotnet publish` line for {proj}, found {len(lines)}"
        assert "ExportDir" in lines[0], f"{proj} is published from {lines[0]!r}, not $ExportDir (the clean git archive)"


def test_NOTICE_txt_is_built_from_the_clean_export_not_the_working_tree():
    t = _text()
    i = t.index("VibeMenuCardManager.Cli.csproj")
    line_start = t.rindex("\n", 0, i) + 1
    line = t[line_start:t.index("\n", i)]
    assert line.lstrip().startswith("dotnet run --project"), f"not a `dotnet run --project` line: {line!r}"
    assert "ExportDir" in line, f"NOTICE.txt's vmcm is run from {line!r}, not $ExportDir (the clean git archive)"


def test_a_missing_BGM_source_fails_packaging_instead_of_only_warning():
    t = _text()
    # fd191cd: BGM300.MUS first, the WAV master second, and with neither the final else throws
    m = re.search(r"\}\s*else\s*\{\s*throw\s+\"neither build/music/BGM300\.MUS nor build/music/vmii_master_22k_s16\.wav", t)
    assert m, "a missing BGM source does not `throw` -- packaging can still succeed with no BGM.MUS"
    assert "Warn \"no build/music" not in t, "a missing BGM source is still only a Warn, not a throw"


def test_the_ready_made_BGM300_MUS_is_preferred_and_checked():
    t = _text()
    # It must be the first branch, validated by omsat.sound info (its "[]" problem list and start_frame 0).
    i300, iwav = t.index("if (Test-Path $Bgm300)"), t.index("elseif (Test-Path $MusicSrc)")
    assert i300 < iwav, "the WAV master is tried before BGM300.MUS"
    assert re.search(r'\$Bgm300\s*=\s*Join-Path \$Root "build/music/BGM300\.MUS"', t)
    block = t[i300:iwav]
    assert '"omsat.sound", "info", $Bgm300' in block, "BGM300.MUS is not checked with omsat.sound info"
    assert "start_frame" in block and r"\[\]" in block, "BGM300.MUS's start position or check list is not checked"
    assert re.search(r"Copy-Item \$Bgm300 \$BgmOut", block), "BGM300.MUS is not what goes in as BGM.MUS"


def test_a_failed_or_silent_BGM_build_also_fails_packaging():
    t = _text()
    # There must be a check, right after that PyRun call, that catches both: the process's own exit code and
    # BGM.MUS ($BgmOut) actually existing afterward.
    i = t.index('"omsat.sound", "music", $MusicSrc')
    block = t[i:i + 900]
    assert re.search(r"LASTEXITCODE", block), "no $LASTEXITCODE check after the BGM build"
    assert re.search(r"Test-Path \$BgmOut", block), "no Test-Path check that BGM.MUS was actually produced"


def test_CHEATS_PAK_goes_into_the_release_folder():
    t = _text()
    # CardPipeline.Run installs /aether/CHEATS.PAK only from the release folder's CHEATS.PAK
    assert re.search(r'Copy-Item \(Join-Path \$ExportDir "tools/data/cheats/CHEATS\.PAK"\) \(Join-Path \$ReleaseDir "CHEATS\.PAK"\)', t), \
        "CHEATS.PAK is never copied into the release folder -- a packaged Prepare installs no cheats"


def test_GAMES_DB_is_checked_against_the_newest_commit_touching_the_tools_that_build_it():
    t = _text()
    assert "build/db/GAMES.DB" in t
    assert "coverproject.py" in t, "no mention of coverproject.py, the actual producer of build/db/GAMES.DB"
    assert "gamesdb.py" in t, "no mention of gamesdb.py (write_gamesdb's own format)"
    assert re.search(r"git[^\n]*log[^\n]*\$\w*[Tt]ools\b", t), "no `git log ...` staleness check against the producer pathspec"
    assert "tools/omsat tools/data" not in t, "the staleness pathspec is still the whole tools/omsat and tools/data trees"
    assert re.search(r"build_date", t), "no build_date read back from GAMES.DB to compare against"
    # The repro command in the throw message must actually clear the gate it just failed: coverproject.py's
    # own --date default is hardcoded 20261117, so a rebuild with no --date reproduces the same stale date forever.
    i = t.index("is stale:")
    throw_msg = t[i:t.index('"', i)]
    assert "--date" in throw_msg, "the staleness throw's repro command omits --date -- coverproject.py defaults to a fixed 20261117"
    # without the libretro DAT the sheet alone makes a smaller database (1,932 records, not 2,114: 2026-12-11)
    assert "--libretro-dat" in throw_msg, "the staleness throw's repro command omits --libretro-dat"


def test_GAMES_DB_is_also_copied_into_the_clean_export_for_the_embedded_resource():
    t = _text()
    # Since publishing moved to $ExportDir (a clean git archive, so build/ -- gitignored -- starts out empty
    # there), that embed would otherwise silently disappear from every shipped Card Manager.
    assert re.search(r"Copy-Item[^\n]*GAMES\.DB[^\n]*ExportDir[^\n]*build/db|Copy-Item[^\n]*ExportDir[^\n]*build/db[^\n]*GAMES\.DB", t), \
        "build/db/GAMES.DB is never copied into $ExportDir/build/db -- the Card Manager's embedded GAMES.DB would be dropped"



def test_the_adapter_tools_disc_is_required_checked_and_embedded():
    t = _text()
    assert re.search(r'if \(-not \(Test-Path \$Tool\)\) \{ throw', t) and "online/sb/build/SBADAPT/SBADAPT.bin" in t
    assert "online/sb/adapter/SBADAPT.md5" in t and re.search(r"if \(\$toolHave -ne \$toolWant\) \{ throw", t)
    assert re.search(r"Copy-Item \$Tool [^\n]*ExportDir[^\n]*online/sb/build/SBADAPT/SBADAPT\.bin", t)
    pin = (PS1.parents[2] / "online/sb/adapter/SBADAPT.md5").read_text(encoding="ascii")
    assert re.fullmatch(r"[0-9a-f]{32}\n", pin)


def test_the_Diagnostics_Tool_disc_is_required_checked_and_embedded():
    t = _text()
    # the Card Manager puts it on every card (Core/Online/DiagnosticsDisc.cs, embedded when the build has it): a
    # package without it, or with one that is not games.json's, would ship cards without the Diagnostics Tool
    assert "online/sb/build/SBLINK/SBLINK.bin" in t, "the Diagnostics Tool disc (online/sb/build/SBLINK) is never required"
    assert re.search(r"track01_md5", t) and re.search(r"Get-FileHash[^\n]*MD5", t), \
        "the Diagnostics Tool disc is not checked against online/games.json's track01_md5"
    assert re.search(r"Copy-Item[^\n]*Diag[^\n]*ExportDir[^\n]*online/sb/build/SBLINK", t), \
        "the Diagnostics Tool disc is never copied into $ExportDir, so the Card Manager would not embed it"



def test_package_ps1_parses():
    # a text check cannot see a PowerShell parse error ("$name:" reads as a scoped variable), and the script then
    # fails at its first line; parse it as pwsh does
    import shutil, subprocess, pytest
    pwsh = shutil.which("pwsh")
    if pwsh is None:
        pytest.skip("pwsh is not on this machine")
    path = str(Path(__file__).resolve().parents[2] / "manager" / "release" / "package.ps1")
    script = ("$e = $null; [void][System.Management.Automation.Language.Parser]::ParseFile('%s', [ref]$null, [ref]$e); "
              "$e | ForEach-Object { $_.Message }; exit $e.Count") % path.replace("'", "''")
    r = subprocess.run([pwsh, "-NoProfile", "-Command", script], capture_output=True, text=True)
    assert r.returncode == 0, "package.ps1 does not parse:\n" + r.stdout + r.stderr


def test_LICENSES_travels_next_to_NOTICE_txt():
    t = _text()
    # NOTICE.txt (Core/About/NoticeFile.cs) says the full license texts are in LICENSES/ next to it
    assert re.search(r'Copy-Item \(Join-Path \$ExportDir "LICENSES"\) \(Join-Path \$pkg "LICENSES"\) -Recurse', t), \
        "the packages carry NOTICE.txt but not the LICENSES/ folder it points to"


def test_SHA256SUMS_txt_has_LF_line_ends():
    t = _text()
    # `sha256sum -c` (what a Linux or macOS user runs) fails on CRLF; Set-Content writes CRLF on Windows
    i = t.index("$sumsPath = ")
    block = t[i:t.index("$Results +=", i)]
    assert "Set-Content -LiteralPath $sumsPath" not in block, "SHA256SUMS.txt is written by Set-Content (CRLF on Windows)"
    assert re.search(r"WriteAllText\(\$sumsPath[^\n]*`n", block), "SHA256SUMS.txt is not written with LF line ends"


def test_the_Linux_and_macOS_archives_are_written_with_Unix_modes():
    t = _text()
    # Windows' tar and Compress-Archive drop the modes: the binaries would unpack non-executable
    assert re.search(r'UnixPack @\("tar", \$pkg, \$tgzPath\)', t), "the Linux .tar.gz is not written by unixpack.py"
    assert re.search(r'UnixPack @\("zip", \$appDir, \$zipPath\)', t), "the macOS .app zip is not written by unixpack.py"
    assert "tar -czf" not in t and "Compress-Archive -Path $appDir" not in t
    assert '"AetherCardManager-$rid-$Tag.zip"' in t and '-app.zip"' not in t and "& hdiutil" not in t
    assert '$UnixPack = Join-Path $ExportDir "manager/release/unixpack.py"' in t, "unixpack.py is not run from the clean export"


def test_the_packaged_font_is_the_pinned_subset_not_the_variable_font():
    t = _text()
    assert not re.search(r'Join-Path \$Root "build/fonts"', t) and "NotoSansJP*" not in t,         "packaging still copies a font from build/fonts"
    assert "<VmcmFontSha>" in t and re.search(r"Get-FileHash -LiteralPath \$pkgFont[^\n]*\$FontSha", t), \
        "the packaged fonts/NotoSansJP-Regular.otf is not checked against the pinned SHA-256"


def test_unixpack_modes_and_archives(tmp_path):
    import importlib.util
    import stat
    import tarfile
    import zipfile
    spec = importlib.util.spec_from_file_location("unixpack", PS1.parent / "unixpack.py")
    up = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(up)
    top = tmp_path / "Thing.app"
    (top / "Contents" / "MacOS").mkdir(parents=True)
    (top / "Contents" / "MacOS" / "app").write_bytes(b"\xcf\xfa\xed\xfe" + b"\0" * 60)    # Mach-O 64
    (top / "Contents" / "MacOS" / "lib.so").write_bytes(b"\x7fELF" + b"\0" * 60)
    (top / "Contents" / "MacOS" / "data.json").write_text("{}")
    up.make_zip(top, tmp_path / "t.zip")
    up.make_tar(top, tmp_path / "t.tar.gz")
    want = {"Thing.app/": 0o755, "Thing.app/Contents/MacOS/app": 0o755, "Thing.app/Contents/MacOS/lib.so": 0o755,
            "Thing.app/Contents/MacOS/data.json": 0o644}
    for arc in ("t.zip", "t.tar.gz"):
        got = dict((n, m) for m, n in up.listing(tmp_path / arc))
        for n, m in want.items():
            assert got[n] == m, f"{arc}: {n} is {got[n]:o}, not {m:o}"
    with zipfile.ZipFile(tmp_path / "t.zip") as z:
        zi = z.getinfo("Thing.app/Contents/MacOS/app")
        assert zi.create_system == 3 and stat.S_ISREG(zi.external_attr >> 16)
    with tarfile.open(tmp_path / "t.tar.gz") as tf:
        assert all(m.uid == 0 and m.gid == 0 for m in tf.getmembers())


def test_the_release_files_zip_is_made_from_the_clean_export_and_summed():
    t = _text()
    i = t.index('$RfName = "Aether-$Tag-release-files"')
    block = t[i:t.index("$Results +=", i) + 200]
    # the release folder, and tools/ pinned to this commit: copied from $ExportDir (git archive), never the working tree
    assert 'Copy-Item $ReleaseDir (Join-Path $RfDir "release")' in block
    for p in ('"tools/omsat", "tools/data"', '"online/sb"', '"online/patches"', '"online/tools"', '"online/helper"', '"online/games.json"', '"online/helper/sbhelper.py"', '"menu/src/onterms.txt"'):
        assert p in block, p
    assert not re.search(r"Join-Path \$Root \"(tools|online|menu)", block), "the release files copy from the working tree"
    assert '"online/games"' not in block                       # no games list or patches of ours: R11's feed only
    assert 'UnixPack @("zip", $RfDir, $rfZip)' in block
    assert '$Results += [pscustomobject]@{ Rid = "all"; Kind = "zip (files)"; Path = $rfZip }' in block
    # every $Results entry goes into SHA256SUMS.txt, and the zip is added before the sums are written
    assert t.index("$Results += [pscustomobject]@{ Rid = \"all\"; Kind = \"zip (files)\"") < t.index("$sumsPath = ")
    assert re.search(r"\$sums = \$Results \|", t)


def test_an_absolute_OutDir_is_used_as_it_is():
    """-OutDir C:\somewhere was joined onto the repo root ("W:\repo\C:\somewhere"); a relative one still is."""
    import shutil
    import subprocess
    line = next(l for l in _text().splitlines() if l.startswith("$DistDir = "))
    pwsh = shutil.which("pwsh")
    if pwsh is None:
        import pytest
        pytest.skip("pwsh is not on this machine")
    def dist(out):
        script = "$Root = 'W:\\repo'; $OutDir = '%s'\n%s\n$DistDir" % (out, line)   # the line's own comment ends its line
        r = subprocess.run([pwsh, "-NoProfile", "-Command", script], capture_output=True, text=True)
        return r.stdout.strip()
    absolute = "C:\elsewhere\dist" if sys.platform == "win32" else "/tmp/elsewhere/dist"
    assert dist(absolute) == absolute
    assert dist("build/dist").replace("\\", "/").endswith("repo/build/dist")


def _unixpack():
    import importlib.util
    spec = importlib.util.spec_from_file_location("unixpack", PS1.parent / "unixpack.py")
    up = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(up)
    return up


def test_every_package_lists_its_own_files(tmp_path):
    # the list the Card Manager's update reads (Core/Update/AppUpdate.cs ManifestName): it replaces and removes only
    # the files named there, so a player's own files in the same folder are never touched
    up = _unixpack()
    top = tmp_path / "win-x64"
    (top / "release" / "THEMES").mkdir(parents=True)
    (top / "AetherCardManager.exe").write_bytes(b"MZ")
    (top / "release" / "BGM.MUS").write_bytes(b"m")
    (top / "release" / "THEMES" / "a b.txt").write_text("t")
    assert up.main(["manifest", str(top)]) == 0
    raw = (top / "aether-files.txt").read_bytes()
    assert b"\r" not in raw and raw.endswith(b"\n")
    # sha256sum's format ("<sha256>  <path>"; `sha256sum -c aether-files.txt` checks a folder): by the hash the update
    # sees that a player changed a shipped file (their own music under BGM.MUS) and keeps their copy. The list is not
    # in itself.
    import hashlib
    sha = lambda b: hashlib.sha256(b).hexdigest()
    assert raw.decode("utf-8").splitlines() == [sha(b"MZ") + "  AetherCardManager.exe", sha(b"m") + "  release/BGM.MUS",
                                                sha(b"t") + "  release/THEMES/a b.txt"]
    assert up.main(["manifest", str(top)]) == 0 and (top / "aether-files.txt").read_bytes() == raw     # made again: the same
    t = _text()
    assert t.count('UnixPack @("manifest", $pkg)') == 1, "package.ps1 does not write the packages' file list"
    assert t.index('UnixPack @("manifest", $pkg)') < t.index("if ($tgtWin) {"), "the file list is written after the packages are made"


def test_packages_carry_no_debug_files():
    # the .pdb files (libSkiaSharp.pdb alone is 84 MB) are 26 MiB of the zip and nothing reads them; they go before
    # the list of files is written, so the list does not name them
    t = _text()
    rm = "Get-ChildItem -LiteralPath $pkg -Recurse -File -Filter *.pdb | Remove-Item -Force"
    assert t.count(rm) == 1 and t.index(rm) < t.index('UnixPack @("manifest", $pkg)')
    assert t.index(rm) > t.index('Copy-Item "$pubCli/*" $pkg -Recurse -Force')


def test_the_windows_zip_has_one_folder_of_its_own(tmp_path):
    # unpacked next to a player's own files, the Card Manager's stay in their own folder
    import zipfile
    up = _unixpack()
    top = tmp_path / "win-x64"
    (top / "release").mkdir(parents=True)
    (top / "AetherCardManager.exe").write_bytes(b"MZ")
    (top / "release" / "BGM.MUS").write_bytes(b"m")
    assert up.main(["zip", str(top), str(tmp_path / "w.zip"), "AetherCardManager"]) == 0
    with zipfile.ZipFile(tmp_path / "w.zip") as z:
        assert sorted(z.namelist()) == ["AetherCardManager/", "AetherCardManager/AetherCardManager.exe",
                                        "AetherCardManager/release/", "AetherCardManager/release/BGM.MUS"]
    t = _text()
    assert 'UnixPack @("zip", $pkg, $zipPath, "AetherCardManager")' in t and "Compress-Archive -Path" not in t


def test_the_menu_music_is_in_no_package_and_its_pin_is_required():
    t = _text()
    # built beside the packages, never into the release folder that every package copies
    assert re.search(r'\$MusicDir = Join-Path \$Root "build/dist_music"', t)
    assert re.search(r'\$BgmOut = Join-Path \$MusicDir "BGM\.MUS"', t)
    assert "$BgmOut = Join-Path $ReleaseDir" not in t
    # both copies of the release folder drop a BGM.MUS that a -ReleaseDirOverride folder may still hold
    assert t.count("Copy-Item $ReleaseDir ") == 2
    for dst in ("$RfDir", "$pkg"):
        i = t.index('Copy-Item $ReleaseDir (Join-Path %s "release")' % dst)
        nxt = t[t.index("\n", i) + 1:].split("\n", 1)[0]
        assert nxt.lstrip().startswith('Remove-Item -LiteralPath (Join-Path %s "release/BGM.MUS")' % dst), nxt
    # every publish is refused with an empty or unpinned manifest (Core/Music/Music.targets) ...
    assert re.search(r'else \{ \$Identity \+= "-p:AetherMusicPin=required" \}', t)
    assert len([ln for ln in t.splitlines() if ln.lstrip().startswith("dotnet publish")]) == 2
    assert t.count("@Identity -o $pub") == 2
    # ... and the music built here must be the file the manifest in the clean export pins
    assert '"check", (Join-Path $ExportDir "manager/VibeMenuCardManager.Core/Music/music-manifest.json"), $MusicDir, "--pieces", (Join-Path $Root "music"))' in t
    i = t.index('"check", (Join-Path $ExportDir "manager/VibeMenuCardManager.Core/Music/music-manifest.json")')
    assert "$LASTEXITCODE -ne 0) { throw" in t[i:i + 400]
    # only -AllowNoMusicPin (never a release) packages without the pin, and it says so
    assert "[switch]$AllowNoMusicPin" in t and 'if ($AllowNoMusicPin) { Warn "-AllowNoMusicPin' in t


def test_the_release_files_readme_says_where_the_music_is():
    t = _text()
    i = t.index('$rfReadme = @"')
    block = t[i:t.index('"@', i)]
    assert "BGM.MUS, THEMES" not in block
    assert "The menu music is a separate download (945 MB, one time)" in block and "$MusicUrl" in block
    assert "vmcm music <card>" in block and "download BGM.MUS yourself" not in block   # it is pieces on main, not one file
    assert '$MusicUrl = "$($MusicPin.base_url)"' in t

