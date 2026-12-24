import hashlib
import shutil
from pathlib import Path

import pytest

from omsat.install import install
from omsat.lnchhdr import make_header

TINY_DB = (Path(__file__).resolve().parents[2] / "contract" / "fixtures" / "tiny.games.db").read_bytes()


def _db_v2() -> bytes:
    """another filled GAMES.DB (the same records, another build date)"""
    from omsat.gamesdb import read_gamesdb, write_gamesdb
    return write_gamesdb(*read_gamesdb(TINY_DB), 20261201)


def _setup(tmp_path):
    t = tmp_path / "sd"
    t.mkdir()
    (t / "menu.bin").write_bytes(b"official menu bytes")
    (t / "autoboot.iso").write_bytes(b"rings")
    (t / "autoboot.cue").write_bytes(b"cue")
    data = tmp_path / "data"
    data.mkdir()
    for n in ("ART.PAK", "LIBRARY.IDX"):
        (data / n).write_bytes(n.encode())
    (data / "GAMES.DB").write_bytes(TINY_DB)                         # filled: the install refuses a raw one
    iso = tmp_path / "new.iso"
    iso.write_bytes(b"our menu")
    body = b"\x09\x00" * 64
    lb = tmp_path / "LAUNCHER.BIN"
    lb.write_bytes(make_header(body) + body)
    return t, iso, lb, data


def test_install_backs_up_and_never_touches_menu_bin(tmp_path):
    t, iso, lb, data = _setup(tmp_path)
    h = hashlib.sha256((t / "menu.bin").read_bytes()).hexdigest()
    rep = install(t, iso, lb, data, stamp="S1")
    assert (t / "autoboot.iso").read_bytes() == b"our menu"
    assert (t / "autoboot.iso.bak-S1").read_bytes() == b"rings"
    assert (t / "autoboot.cue").read_bytes() == b"cue"          # only autoboot.iso is ever backed up
    assert not (t / "autoboot.cue.bak-S1").exists()
    assert sorted(p.name for p in (t / "aether").iterdir()) == ["ART.PAK", "GAMES.DB", "LAUNCHER.BIN", "LIBRARY.IDX",
                                                                     "SAVES", "VRTILES.BIN", "trip"]   # M6 C3
    assert not any((t / "aether" / "SAVES").iterdir())   # empty (made for a fresh card's first import)
    # 0.2: the cheat trip marker (menu/app/sd.h), its text pop/ptrip.c's; a card's own copy is kept on a re-install
    assert [p.name for p in (t / "aether" / "trip").iterdir()] == ["AETHER.TRP"]
    assert (t / "aether" / "trip" / "AETHER.TRP").read_bytes() == (
        b"Aether: the in-game reset leaves the Satiator in this folder when cheats stopped.\r\n")
    (t / "aether" / "trip" / "AETHER.TRP").write_bytes(b"mine")
    assert hashlib.sha256((t / "menu.bin").read_bytes()).hexdigest() == h
    assert rep["backups"] == ["autoboot.iso.bak-S1"] and rep["menu_bin_unchanged"] is True
    install(t, iso, lb, data, stamp="S2")                      # re-install: backs up ours, not the .bak files
    assert (t / "autoboot.iso.bak-S2").read_bytes() == b"our menu"
    assert (t / "autoboot.iso.bak-S1").read_bytes() == b"rings"
    assert (t / "aether" / "trip" / "AETHER.TRP").read_bytes() == b"mine"


def test_bad_launcher_is_refused_before_anything_changes(tmp_path):
    t, iso, lb, data = _setup(tmp_path)
    lb.write_bytes(b"garbage" * 1000)
    with pytest.raises(SystemExit):
        install(t, iso, lb, data, stamp="S1")
    assert (t / "autoboot.iso").read_bytes() == b"rings"


def test_a_gamesdb_without_the_card_builds_compat_fill_is_refused_before_anything_changes(tmp_path):
    from omsat import compat
    from omsat.gamesdb import GameRecord, region_flags_from, write_gamesdb
    t, iso, lb, data = _setup(tmp_path)
    raw = write_gamesdb([GameRecord("T-8113H", "Alien", genre=0, region_flags=region_flags_from("U"))], ["Action"], {}, 20261130)
    assert not compat.filled(raw)
    (data / "GAMES.DB").write_bytes(raw)
    with pytest.raises(SystemExit, match="GAMES.DB has no loader rules: build it for this card with omsat.cardbuild"):
        install(t, iso, lb, data, stamp="S1")
    (data / "GAMES.DB").write_bytes(b"GAMES.DB")
    with pytest.raises(SystemExit, match="GAMES.DB does not read"):
        install(t, iso, lb, data, stamp="S1")
    assert (t / "autoboot.iso").read_bytes() == b"rings" and not (t / "aether").exists()


def test_refuses_when_menu_bin_would_be_overwritten(tmp_path, monkeypatch):
    import omsat.install as install_mod

    t, iso, lb, data = _setup(tmp_path)
    real_copyfile = shutil.copyfile

    def sabotaging_copyfile(src, dst):
        real_copyfile(src, dst)
        if Path(dst).name == "autoboot.iso.omsat-new":   # the staged name (stage, then rename)
            (t / "menu.bin").write_bytes(b"corrupted during install")

    monkeypatch.setattr(install_mod.shutil, "copyfile", sabotaging_copyfile)
    with pytest.raises(SystemExit, match="menu.bin changed"):
        install(t, iso, lb, data, stamp="S1")
    assert (t / "menu.bin").read_bytes() == b"corrupted during install"  # the damage is real; raising is the point


# --- Fix round 1 -------------------------------------------------------------


def test_backup_name_collision_gets_a_unique_name_and_is_never_re_backed_up(tmp_path):
    t, iso, lb, data = _setup(tmp_path)
    (t / "autoboot.iso.bak-S1").write_bytes(b"older backup")
    rep = install(t, iso, lb, data, stamp="S1")
    assert (t / "autoboot.iso.bak-S1").read_bytes() == b"older backup"       # untouched
    assert (t / "autoboot.iso.bak-S1.1").read_bytes() == b"rings"           # ours, uniquified
    assert "autoboot.iso.bak-S1.1" in rep["backups"]
    install(t, iso, lb, data, stamp="S2")            # re-install: no .bak- file is ever re-backed-up
    assert (t / "autoboot.iso.bak-S1").read_bytes() == b"older backup"
    assert (t / "autoboot.iso.bak-S1.1").read_bytes() == b"rings"
    assert (t / "autoboot.iso.bak-S2").read_bytes() == b"our menu"


def test_sabotaged_rename_midway_through_backups_rolls_back_completely(tmp_path, monkeypatch):
    import omsat.install as install_mod

    t, iso, lb, data = _setup(tmp_path)
    before = {p.name: p.read_bytes() for p in t.iterdir() if p.is_file()}
    real_rename = install_mod._rename
    calls = {"n": 0}

    def sabotaged(src, dst):
        calls["n"] += 1
        if calls["n"] == 2:            # fails the second forward rename; rollback calls succeed
            raise OSError("simulated rename failure")
        real_rename(src, dst)

    monkeypatch.setattr(install_mod, "_rename", sabotaged)
    with pytest.raises(SystemExit, match="install failed, card restored"):
        install(t, iso, lb, data, stamp="S1")
    after = {p.name: p.read_bytes() for p in t.iterdir() if p.is_file()}
    assert after == before           # the card is exactly as it was: no stray .bak- files, nothing renamed
    assert not (t / "aether").exists()


def test_missing_data_file_is_a_named_error_before_anything_changes(tmp_path):
    t, iso, lb, data = _setup(tmp_path)
    (data / "ART.PAK").unlink()
    with pytest.raises(SystemExit, match="ART.PAK"):
        install(t, iso, lb, data, stamp="S1")
    assert (t / "autoboot.iso").read_bytes() == b"rings"
    assert (t / "autoboot.cue").exists()
    assert not (t / "aether").exists()


# --- Fix round 2 (transactional install: stage, commit, undo-on-failure) ---------------------


def _snapshot(t):
    return {str(p.relative_to(t)): p.read_bytes() for p in t.rglob("*") if p.is_file()}


def _no_transient_files_left(t):
    return not any(p.name.endswith(".omsat-new") or p.name.endswith(".omsat-old") for p in t.rglob("*"))


def test_copy_failure_during_staging_leaves_card_byte_identical(tmp_path, monkeypatch):
    """Staging copies every new file under a transient name before anything old is touched."""
    import omsat.install as install_mod

    t, iso, lb, data = _setup(tmp_path)
    before = _snapshot(t)
    real_copyfile = shutil.copyfile

    def sabotaged_copyfile(src, dst):
        if Path(dst).name == "ART.PAK.omsat-new":
            raise OSError("simulated disk full")
        real_copyfile(src, dst)

    monkeypatch.setattr(install_mod.shutil, "copyfile", sabotaged_copyfile)
    with pytest.raises(SystemExit, match=r"install failed while staging: aether/ART\.PAK"):
        install(t, iso, lb, data, stamp="S1")
    assert _snapshot(t) == before
    assert _no_transient_files_left(t)
    assert not (t / "aether").exists()         # created fresh by this attempt, so removed again


def test_failure_at_nth_commit_rename_leaves_card_restored(tmp_path, monkeypatch):
    import omsat.install as install_mod

    t, iso, lb, data = _setup(tmp_path)
    before = _snapshot(t)
    real_rename = install_mod._rename
    failed_once = {"done": False}

    def sabotaged(src, dst):
        if not failed_once["done"] and dst.name == "LAUNCHER.BIN" and src.name.endswith(".omsat-new"):
            failed_once["done"] = True
            raise OSError("simulated rename failure")
        real_rename(src, dst)

    monkeypatch.setattr(install_mod, "_rename", sabotaged)
    with pytest.raises(SystemExit, match="install failed, card restored"):
        install(t, iso, lb, data, stamp="S1")
    assert _snapshot(t) == before
    assert _no_transient_files_left(t)
    assert not (t / "aether").exists()


def test_undo_failure_produces_rollback_incomplete_with_stranded_files(tmp_path, monkeypatch):
    import omsat.install as install_mod

    t, iso, lb, data = _setup(tmp_path)
    real_rename = install_mod._rename

    def sabotaged(src, dst):
        if dst.name == "ART.PAK" and src.name.endswith(".omsat-new"):
            raise OSError("simulated commit failure")             # fails the ART.PAK placement
        if src.name == "autoboot.iso.bak-S1" and dst.name == "autoboot.iso":
            raise OSError("simulated undo failure")                # fails undoing the iso backup
        real_rename(src, dst)

    monkeypatch.setattr(install_mod, "_rename", sabotaged)
    with pytest.raises(SystemExit, match="install failed AND rollback incomplete") as ei:
        install(t, iso, lb, data, stamp="S1")
    msg = str(ei.value)
    assert "autoboot.iso.bak-S1" in msg and "autoboot.iso" in msg
    assert "manual fix" in msg.lower()
    # the stranded file is really left in its backed-up state -- not restored, not deleted
    assert (t / "autoboot.iso.bak-S1").read_bytes() == b"rings"
    assert not (t / "autoboot.iso").exists()
    # everything else that *could* be undone was: the new autoboot.iso and GAMES.DB placements
    # both rolled back cleanly before the stuck undo was even attempted; autoboot.cue was never touched
    assert not (t / "aether" / "GAMES.DB").exists()
    assert (t / "autoboot.cue").read_bytes() == b"cue"


def test_happy_path_run_twice_gives_unique_backups_and_correct_final_state(tmp_path):
    t, iso, lb, data = _setup(tmp_path)
    rep1 = install(t, iso, lb, data, stamp="S1")
    assert rep1["backups"] == ["autoboot.iso.bak-S1"]
    assert (t / "autoboot.iso").read_bytes() == b"our menu"
    assert (t / "aether" / "GAMES.DB").read_bytes() == TINY_DB
    assert (t / "aether" / "LAUNCHER.BIN").read_bytes() == lb.read_bytes()
    assert _no_transient_files_left(t)

    iso.write_bytes(b"our menu v2")
    (data / "GAMES.DB").write_bytes(_db_v2())
    rep2 = install(t, iso, lb, data, stamp="S2")
    assert rep2["backups"] == ["autoboot.iso.bak-S2"]
    assert (t / "autoboot.iso").read_bytes() == b"our menu v2"
    assert (t / "autoboot.iso.bak-S1").read_bytes() == b"rings"            # original Rings iso, untouched
    assert (t / "autoboot.iso.bak-S2").read_bytes() == b"our menu"         # first install's autoboot.iso
    assert (t / "aether" / "GAMES.DB").read_bytes() == _db_v2()
    assert _no_transient_files_left(t)


def test_old_openmenu_folder_is_left_alone_and_reported(tmp_path, capsys):
    t, iso, lb, data = _setup(tmp_path)
    old = t / "openmenu"
    old.mkdir()
    (old / "GAMES.DB").write_bytes(b"old project's GAMES.DB")

    from omsat.install import main as install_main
    rc = install_main(["--target", str(t), "--iso", str(iso), "--launcher", str(lb), "--data", str(data)])
    assert rc == 0
    assert (old / "GAMES.DB").read_bytes() == b"old project's GAMES.DB"      # untouched, not migrated
    assert (t / "aether" / "GAMES.DB").read_bytes() == TINY_DB             # the new folder, written normally
    out = capsys.readouterr().out
    assert "/openmenu/" in out and "no longer used" in out


def test_no_stray_notice_when_there_is_no_old_openmenu_folder(tmp_path, capsys):
    t, iso, lb, data = _setup(tmp_path)
    from omsat.install import main as install_main
    rc = install_main(["--target", str(t), "--iso", str(iso), "--launcher", str(lb), "--data", str(data)])
    assert rc == 0
    assert "no longer used" not in capsys.readouterr().out


def test_cli_installs_the_committed_terms_by_default(tmp_path):
    from omsat.install import TERMS_ASSET, main
    t, iso, lb, data = _setup(tmp_path)
    assert main(["--target", str(t), "--iso", str(iso), "--launcher", str(lb), "--data", str(data),
                 "--vrtiles", str(lb)]) == 0
    assert (t / "aether" / "TERMS.TXT").read_bytes() == TERMS_ASSET.read_bytes()


def test_main_reports_oserror_without_a_bare_traceback(tmp_path, monkeypatch, capsys):
    """A defensive net at the CLI entry point: any OSError that escapes install() (a bug, or a
    genuinely unhandled filesystem failure) must be reported by name, never a raw traceback."""
    import omsat.install as install_mod

    def boom(*a, **k):
        raise OSError("simulated unhandled failure")

    monkeypatch.setattr(install_mod, "install", boom)
    rc = install_mod.main(["--target", str(tmp_path), "--iso", "x", "--launcher", "y", "--data", "z"])
    assert rc == 1
    assert "install failed" in capsys.readouterr().err


def test_install_loadbg_task13c(tmp_path):
    """LOADBG.BIN goes to /aether with the rest, transactionally; a missing one is refused up front."""
    t, iso, lb, data = _setup(tmp_path)
    bg = tmp_path / "LOADBG.BIN"
    bg.write_bytes(b"OMSATLBG test bytes")
    rep = install(t, iso, lb, data, stamp="S1", loadbg=bg)
    assert (t / "aether" / "LOADBG.BIN").read_bytes() == bg.read_bytes()
    assert "LOADBG.BIN" in rep["copied"]
    with pytest.raises(SystemExit):
        install(t, iso, lb, data, stamp="S2", loadbg=tmp_path / "missing.bin")
    assert (t / "aether" / "LOADBG.BIN").read_bytes() == bg.read_bytes()


def test_install_music_task1415(tmp_path):
    """BGM.MUS goes to /aether/MUSIC/ (created), transactionally; optional; a missing one is refused."""
    t, iso, lb, data = _setup(tmp_path)
    rep = install(t, iso, lb, data, stamp="S0")
    assert not (t / "aether" / "MUSIC").exists() and "MUSIC/BGM.MUS" not in rep["copied"]
    mus = tmp_path / "BGM.MUS"
    mus.write_bytes(b"OMSATMUS test bytes")
    rep = install(t, iso, lb, data, stamp="S1", music=mus)
    assert (t / "aether" / "MUSIC" / "BGM.MUS").read_bytes() == mus.read_bytes()
    assert "MUSIC/BGM.MUS" in rep["copied"]
    with pytest.raises(SystemExit):
        install(t, iso, lb, data, stamp="S2", music=tmp_path / "missing.mus")
    assert (t / "aether" / "MUSIC" / "BGM.MUS").read_bytes() == mus.read_bytes()


def test_install_theme_task16(tmp_path, monkeypatch):
    """--theme NAME=DIR puts THEME.INI (+ BG.BIN) in /aether/THEMES/NAME, inside the same transaction; a
    failed commit leaves no THEMES folder behind; no theme, no THEMES folder."""
    import omsat.install as inst
    t, iso, lb, data = _setup(tmp_path)
    rep = install(t, iso, lb, data, stamp="S0")
    assert not (t / "aether" / "THEMES").exists()
    th = tmp_path / "SAMPLE"
    th.mkdir()
    (th / "THEME.INI").write_bytes(b"[theme]\nname=SAMPLE\n")
    (th / "BG.BIN").write_bytes(b"OMSATBG test")
    rep = install(t, iso, lb, data, stamp="S1", themes={"SAMPLE": th})
    assert (t / "aether" / "THEMES" / "SAMPLE" / "BG.BIN").read_bytes() == b"OMSATBG test"
    assert {"THEMES/SAMPLE/THEME.INI", "THEMES/SAMPLE/BG.BIN"} <= set(rep["copied"])
    shutil.rmtree(t / "aether" / "THEMES")
    real = inst._rename
    n = {"i": 0}

    def flaky(src, dst):
        n["i"] += 1
        if n["i"] == 4:
            raise OSError("injected")
        real(src, dst)
    monkeypatch.setattr(inst, "_rename", flaky)
    with pytest.raises(SystemExit, match="card restored"):
        install(t, iso, lb, data, stamp="S2", themes={"SAMPLE": th})
    assert not (t / "aether" / "THEMES").exists()
    with pytest.raises(SystemExit):
        install(t, iso, lb, data, stamp="S3", themes={"bad/name": th})


def test_install_vrtiles_m6_c3(tmp_path):
    """VRTILES.BIN (the virtual root folders' tiles, out of HWRAM) is part of every install, by default the
    committed menu/app/assets/VRTILES.BIN; a missing one is refused before anything changes."""
    from omsat.install import VRTILES_ASSET
    t, iso, lb, data = _setup(tmp_path)
    rep = install(t, iso, lb, data, stamp="S0")
    assert (t / "aether" / "VRTILES.BIN").read_bytes() == VRTILES_ASSET.read_bytes()
    assert "VRTILES.BIN" in rep["copied"]
    with pytest.raises(SystemExit, match="missing"):
        install(t, iso, lb, data, stamp="S1", vrtiles=tmp_path / "missing.bin")
    assert (t / "aether" / "VRTILES.BIN").read_bytes() == VRTILES_ASSET.read_bytes()



def test_install_terms_txt(tmp_path):
    from omsat.install import TERMS_ASSET
    from omsat.online_idx import TERMS_SRC
    assert TERMS_ASSET == TERMS_SRC and TERMS_ASSET.is_file()
    t, iso, lb, data = _setup(tmp_path)
    rep = install(t, iso, lb, data, stamp="S0")
    assert not (t / "aether" / "TERMS.TXT").exists() and "TERMS.TXT" not in rep["copied"]
    rep = install(t, iso, lb, data, stamp="S0b", terms=TERMS_ASSET)
    assert (t / "aether" / "TERMS.TXT").read_bytes() == TERMS_ASSET.read_bytes()
    assert "TERMS.TXT" in rep["copied"]
    mine = tmp_path / "terms.txt"
    mine.write_bytes(b"new terms")
    install(t, iso, lb, data, stamp="S1", terms=mine)
    assert (t / "aether" / "TERMS.TXT").read_bytes() == b"new terms"
    assert not list((t / "aether").glob("TERMS.TXT.*"))       # no staged or held copy left
    before = _snapshot(t)
    with pytest.raises(SystemExit, match="missing"):
        install(t, iso, lb, data, stamp="S2", terms=tmp_path / "missing.txt")
    assert _snapshot(t) == before


# after a fully committed install, deleting a moved-aside original that is read-only raised
# PermissionError, and the CLI then said "install failed" (exit 1) although the new files were all in place.

@pytest.mark.skipif(__import__("sys").platform != "win32", reason="Windows read-only attribute semantics")
def test_read_only_old_file_is_replaced_and_its_held_copy_removed(tmp_path, capsys):
    import os
    import stat
    from omsat.install import HOLD_SUFFIX, main as install_main
    t, iso, lb, data = _setup(tmp_path)
    install(t, iso, lb, data, stamp="S1")
    db = t / "aether" / "GAMES.DB"
    os.chmod(db, stat.S_IREAD)                                  # FAT/exFAT cards keep a read-only attribute
    (data / "GAMES.DB").write_bytes(_db_v2())
    rc = install_main(["--target", str(t), "--iso", str(iso), "--launcher", str(lb), "--data", str(data)])
    cap = capsys.readouterr()
    assert rc == 0 and "install failed" not in cap.err
    assert db.read_bytes() == _db_v2()
    assert not (t / "aether" / ("GAMES.DB" + HOLD_SUFFIX)).exists()
    assert _no_transient_files_left(t)


def test_undeletable_held_copy_is_a_warning_not_a_failure(tmp_path, monkeypatch, capsys):
    import json
    import omsat.install as install_mod
    t, iso, lb, data = _setup(tmp_path)
    install(t, iso, lb, data, stamp="S1")
    (data / "GAMES.DB").write_bytes(_db_v2())
    real_unlink = Path.unlink

    def stuck(self, missing_ok=False):
        if self.name.endswith(install_mod.HOLD_SUFFIX):
            raise PermissionError(13, "Access is denied", str(self))
        return real_unlink(self, missing_ok=missing_ok)
    monkeypatch.setattr(Path, "unlink", stuck)
    rc = install_mod.main(["--target", str(t), "--iso", str(iso), "--launcher", str(lb), "--data", str(data)])
    cap = capsys.readouterr()
    assert rc == 0 and "install failed" not in cap.err
    assert (t / "aether" / "GAMES.DB").read_bytes() == _db_v2()     # the install committed
    held = t / "aether" / ("GAMES.DB" + install_mod.HOLD_SUFFIX)
    assert held.exists() and str(held) in cap.err and "warning" in cap.err.lower()
    rep = json.loads(cap.out[cap.out.index("{"):])
    assert str(held) in rep["leftovers"][0]


def test_a_card_from_before_the_aether_rename_is_refused_untouched(tmp_path):
    t, iso, lnc, data = _setup(tmp_path)
    (t / "vibemenu" / "SAVES").mkdir(parents=True)
    (t / "vibemenu" / "SAVES" / "ACTIVE.TXT").write_text("SAVES/T-1 1 1\n")
    before = sorted(p.relative_to(t).as_posix() for p in t.rglob("*"))
    with pytest.raises(SystemExit, match="before the Aether rename"):
        install(t, iso, lnc, data)
    assert sorted(p.relative_to(t).as_posix() for p in t.rglob("*")) == before
    assert not (t / "aether").exists()



def test_install_then_reinstall_keeps_every_other_root_file_by_name_and_bytes(tmp_path):
    t, iso, lb, data = _setup(tmp_path)
    (t / "autoboot.cue").unlink()
    theirs = {
        "autoboot.rings.iso": b"the Rings menu, swapped in by the user's scripts",
        "autobootdesc.txt": b"Satiator autoboot descriptor\r\n",
        "autoboot.cue": b'FILE "autoboot.bin" BINARY\n',
        "autoboot.elf": b"\x7fELF",
        "AUTOBOOT.TXT": b"notes",
        "menu.bin": b"the official menu",
    }
    for n, b in theirs.items():
        (t / n).write_bytes(b)
    (t / "autoboot.iso").write_bytes(b"Satiator Rings")

    rep1 = install(t, iso, lb, data, stamp="s1")
    rep2 = install(t, iso, lb, data, stamp="s2")

    for n, b in theirs.items():
        assert (t / n).read_bytes() == b, n
    root = sorted(p.name for p in t.iterdir() if p.is_file())
    assert root == sorted(list(theirs) + ["autoboot.iso", "autoboot.iso.bak-s1", "autoboot.iso.bak-s2"])
    assert (t / "autoboot.iso.bak-s1").read_bytes() == b"Satiator Rings"
    assert (t / "autoboot.iso").read_bytes() == iso.read_bytes()
    assert rep1["backups"] == ["autoboot.iso.bak-s1"]
    assert rep2["backups"] == ["autoboot.iso.bak-s2"]
    assert any("autoboot.elf" in w for w in rep1["warnings"])


def test_autoboot_elf_warning_is_printed_and_absent_without_one(tmp_path, capsys):
    from omsat.install import main as install_main
    t, iso, lb, data = _setup(tmp_path)
    args = ["--target", str(t), "--iso", str(iso), "--launcher", str(lb), "--data", str(data)]
    rep = install(t, iso, lb, data, stamp="S0")
    assert rep["warnings"] == []
    (t / "AutoBoot.ELF").write_bytes(b"\x7fELF")
    assert install_main(args) == 0
    err = capsys.readouterr().err
    assert "warning:" in err and "autoboot.elf" in err
    assert (t / "AutoBoot.ELF").read_bytes() == b"\x7fELF"


def test_without_cheats_the_cards_cheats_pak_is_untouched_and_with_them_it_is_merged(tmp_path):
    from omsat import cheatpak as cp
    t, iso, lb, data = _setup(tmp_path)
    (t / "aether").mkdir()
    card = cp.write_pak({"K1": cp.Record(0x06000914, 0xC305, cp.G_MASTER | cp.G_CWX, 0x06002800, 39,
                                          [cp.Cheat("Mine", cp.C_ON | cp.C_USER, [(0x06030000, 7, 3)])])})
    card = card + b"torn tail bytes"                                 # whatever it holds: not ours to rewrite
    (t / "aether" / "CHEATS.PAK").write_bytes(card)
    rep = install(t, iso, lb, data, stamp="S1")
    assert (t / "aether" / "CHEATS.PAK").read_bytes() == card and rep["cheats"] is None
    assert "CHEATS.PAK" not in rep["copied"] and not list((t / "aether").glob("CHEATS*.BAK"))
    shipped = tmp_path / "SHIPPED.PAK"
    shipped.write_bytes(cp.write_pak({"K2": cp.Record(0x06000914, 0xC305, cp.G_MASTER | cp.G_CWX, 0x06002800, 39,
                                                     [cp.Cheat("Kai", 0, [(0x06010000, 1, 1)])])}))
    rep = install(t, iso, lb, data, stamp="S2", cheats=shipped)
    got = cp.read_pak((t / "aether" / "CHEATS.PAK").read_bytes())
    assert sorted(got) == ["K1", "K2"] and got["K1"].cheats[0].name == "Mine" and rep["cheats"]["kept_card_only"] == 1


# ---------------- the two modes (Core/Install/Installer.cs, InstallModeTests) ----------------

def _aether(build="Aether 0.3 test"):
    from omsat.iphdr import make_system_id
    return make_system_id(title="AETHER", product="OMSAT-MENU") + bytes(2048) + build.encode() + b"\0"


def _kai():
    from omsat.iphdr import make_system_id
    return make_system_id(title="PSEUDO SATURN KAI", product="KAI") + bytes(512)


def _mode_setup(tmp_path):
    tmp_path.mkdir(parents=True, exist_ok=True)
    t, iso, lb, data = _setup(tmp_path)
    (t / "autoboot.iso").unlink()
    (t / "autoboot.cue").unlink()
    iso.write_bytes(_aether("Aether 0.3 new"))
    return t, iso, lb, data


def _transients(t):
    return [p for p in t.rglob("*") if p.name.endswith(".omsat-new") or ".omsat-old" in p.name]


def test_other_menu_writes_the_alt_image_and_never_touches_another_menus_autoboot(tmp_path):
    from omsat import menuimage
    t, iso, lb, data = _mode_setup(tmp_path)
    (t / "autoboot.iso").write_bytes(_kai())
    rep = install(t, iso, lb, data, stamp="S1", mode="other-menu")
    assert (t / "aether" / "Aether.iso").read_bytes() == iso.read_bytes()
    assert (t / "autoboot.iso").read_bytes() == _kai()
    assert rep["backups"] == [] and not list(t.glob("autoboot.iso.bak-*"))
    assert rep["image"] == "aether/Aether.iso" and rep["copied"][-1] == "Aether.iso" and "autoboot.iso" not in rep["copied"]
    assert rep["menu_bin_written"] is False and (t / "menu.bin").read_bytes() == b"official menu bytes"
    assert menuimage.mode(t) == "other-menu" and not _transients(t)
    # the default is the card's mode: an update keeps it
    rep = install(t, iso, lb, data, stamp="S2")
    assert rep["image"] == "aether/Aether.iso" and (t / "autoboot.iso").read_bytes() == _kai() and rep["backups"] == []


def test_switching_to_other_menu_moves_aether_off_autoboot_and_restores_the_other_menu_only_when_asked(tmp_path):
    from omsat import menuimage
    for restore in (False, True):
        t, iso, lb, data = _mode_setup(tmp_path / str(restore))
        (t / "autoboot.iso").write_bytes(_aether("Aether 0.3 old"))
        (t / "autoboot.iso.bak-20261101-100000").write_bytes(_kai())
        rep = install(t, iso, lb, data, stamp="S1", mode="other-menu", restore_other_menu=restore)
        assert (t / "aether" / "Aether.iso").read_bytes() == iso.read_bytes()
        assert (t / "autoboot.iso.bak-S1").read_bytes() == _aether("Aether 0.3 old")
        assert menuimage.mode(t) == "other-menu"
        if restore:
            assert (t / "autoboot.iso").read_bytes() == _kai() and rep["restored"] == "autoboot.iso.bak-20261101-100000"
            assert not (t / "autoboot.iso.bak-20261101-100000").exists()
        else:
            assert not (t / "autoboot.iso").exists() and rep["restored"] is None
        assert not _transients(t)


def test_restore_never_writes_over_another_menus_autoboot(tmp_path):
    t, iso, lb, data = _mode_setup(tmp_path)
    (t / "autoboot.iso").write_bytes(_kai())
    (t / "autoboot.iso.bak-20261101-100000").write_bytes(b"Satiator Rings")
    rep = install(t, iso, lb, data, stamp="S1", mode="other-menu", restore_other_menu=True)
    assert (t / "autoboot.iso").read_bytes() == _kai() and rep["restored"] is None
    assert (t / "autoboot.iso.bak-20261101-100000").read_bytes() == b"Satiator Rings"


def test_switching_to_main_backs_up_the_other_menu_and_removes_the_alt_image(tmp_path):
    from omsat import menuimage
    t, iso, lb, data = _mode_setup(tmp_path)
    (t / "autoboot.iso").write_bytes(_kai())
    (t / "aether").mkdir()
    (t / "aether" / "Aether.iso").write_bytes(_aether("Aether 0.3 old"))
    rep = install(t, iso, lb, data, stamp="S1", mode="main")
    assert (t / "autoboot.iso").read_bytes() == iso.read_bytes()
    assert rep["backups"] == ["autoboot.iso.bak-S1"] and (t / "autoboot.iso.bak-S1").read_bytes() == _kai()
    assert not (t / "aether" / "Aether.iso").exists() and rep["image"] == "autoboot.iso"
    assert menuimage.mode(t) == "main" and not _transients(t)


def test_a_failure_at_any_rename_of_a_switch_leaves_the_card_as_it_was(tmp_path, monkeypatch):
    import omsat.install as omi

    def arrange(t, which):
        if which == "other-menu":
            (t / "autoboot.iso").write_bytes(_aether("Aether 0.3 old"))
            (t / "autoboot.iso.bak-20261101-100000").write_bytes(_kai())
        else:
            (t / "autoboot.iso").write_bytes(_kai())
            (t / "aether").mkdir()
            (t / "aether" / "Aether.iso").write_bytes(_aether("Aether 0.3 old"))

    def tree(t):
        return {str(p.relative_to(t)): p.read_bytes() if p.is_file() else None for p in t.rglob("*")}

    real = omi._rename
    for which in ("other-menu", "main"):
        count = []
        t, iso, lb, data = _mode_setup(tmp_path / f"{which}-count")
        arrange(t, which)
        monkeypatch.setattr(omi, "_rename", lambda a, b: (count.append(1), real(a, b)))
        install(t, iso, lb, data, stamp="S1", mode=which, restore_other_menu=True)
        assert len(count) >= 8
        for k in range(1, len(count) + 1):
            t, iso, lb, data = _mode_setup(tmp_path / f"{which}-{k}")
            arrange(t, which)
            before = tree(t)
            n = []

            def failing(a, b, k=k, n=n):
                n.append(1)
                if len(n) == k:
                    raise OSError(f"injected at rename {k}")
                real(a, b)
            monkeypatch.setattr(omi, "_rename", failing)
            with pytest.raises(SystemExit, match="install failed, card restored"):
                install(t, iso, lb, data, stamp="S1", mode=which, restore_other_menu=True)
            assert tree(t) == before, (which, k)


def test_a_missing_menu_bin_gets_the_verified_official_one_in_the_same_install(tmp_path, monkeypatch):
    t, iso, lb, data = _mode_setup(tmp_path)
    (t / "menu.bin").unlink()
    official = tmp_path / "official.bin"
    official.write_bytes(b"the official menu")
    sha = hashlib.sha256(b"the official menu").hexdigest()
    rep = install(t, iso, lb, data, stamp="S1", menu_bin=official, menu_bin_sha256=sha)
    assert (t / "menu.bin").read_bytes() == b"the official menu"
    assert rep["menu_bin_written"] is True and rep["menu_bin_present"] is False and rep["copied"][-1] == "menu.bin"
    # an existing /menu.bin, whatever it holds, is never written
    (t / "menu.bin").write_bytes(b"somebody's own menu")
    import omsat.install as omi
    real, staged = omi.shutil.copyfile, []
    monkeypatch.setattr(omi.shutil, "copyfile", lambda a, b: (staged.append(Path(b).name), real(a, b))[1])
    rep = install(t, iso, lb, data, stamp="S2", menu_bin=official, menu_bin_sha256=sha)
    assert (t / "menu.bin").read_bytes() == b"somebody's own menu" and rep["menu_bin_written"] is False
    assert "menu.bin.omsat-new" not in staged and len(staged) > 4      # not even copied on under a transient name
    assert not any("menu.bin" in w for w in rep["warnings"]) and rep["menu_bin_present"] is True
    # a file that is not the official one: refused before anything is written
    (t / "menu.bin").unlink()
    official.write_bytes(b"something else")
    with pytest.raises(SystemExit, match="not the official Satiator menu"):
        install(t, iso, lb, data, stamp="S3", menu_bin=official, menu_bin_sha256=sha)
    assert not (t / "menu.bin").exists()


def _official_zip(monkeypatch, body=b"the official menu"):
    import io
    import zipfile
    from omsat import officialmenu
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("menu.bin", body)
    zb = b.getvalue()
    asked = []
    monkeypatch.setattr(officialmenu, "http_get", lambda url: asked.append(url) or zb)   # a fake fetch: never the network
    monkeypatch.setattr(officialmenu, "ZIP_SHA256", hashlib.sha256(zb).hexdigest())
    monkeypatch.setattr(officialmenu, "BIN_SHA256", hashlib.sha256(body).hexdigest())
    return asked


def test_the_command_line_takes_the_mode_and_downloads_a_missing_menu_bin(tmp_path, monkeypatch, capsys):
    import json
    from omsat import install as omi, officialmenu
    t, iso, lb, data = _mode_setup(tmp_path)
    (t / "menu.bin").unlink()
    (t / "autoboot.iso").write_bytes(_kai())
    asked = _official_zip(monkeypatch)
    args = ["--target", str(t), "--iso", str(iso), "--launcher", str(lb), "--data", str(data)]
    assert omi.main(args + ["--mode", "other-menu", "--official-menu"]) == 0
    rep = json.loads(capsys.readouterr().out)
    assert rep["image"] == "aether/Aether.iso" and rep["menu_bin_written"] is True and asked == [officialmenu.URL]
    assert (t / "menu.bin").read_bytes() == b"the official menu" and (t / "autoboot.iso").read_bytes() == _kai()
    # present now: never fetched again; the mode is the card's
    assert omi.main(args + ["--official-menu"]) == 0
    rep = json.loads(capsys.readouterr().out)
    assert rep["menu_bin_written"] is False and rep["image"] == "aether/Aether.iso" and len(asked) == 1
    # a failed download writes nothing
    (t / "menu.bin").unlink()
    before = sorted(str(p) for p in t.rglob("*"))
    monkeypatch.setattr(officialmenu, "http_get", lambda url: b"not a zip")
    with pytest.raises(SystemExit, match="official Satiator menu could not be downloaded"):
        omi.main(args + ["--official-menu"])
    assert sorted(str(p) for p in t.rglob("*")) == before
    with pytest.raises(SystemExit):
        omi.main(args + ["--mode", "sideways"])


@pytest.mark.parametrize("when", ["staging", "planned"])
@pytest.mark.parametrize("mode", ["main", "other-menu"])
def test_a_menu_bin_that_appears_during_the_install_is_left_as_it_is(tmp_path, monkeypatch, when, mode):
    """Not there at the start, there when ours would be placed (copied on while the install ran): never moved aside,
    never deleted, ours not placed."""
    import os
    import omsat.install as omi
    t, iso, lb, data = _mode_setup(tmp_path)
    (t / "menu.bin").unlink()
    official = tmp_path / "official.bin"
    official.write_bytes(b"the official menu")
    sha = hashlib.sha256(b"the official menu").hexdigest()
    theirs = b"a menu.bin copied on while the install ran"

    def appear():
        (t / "menu.bin").write_bytes(theirs)
        os.utime(t / "menu.bin", (1_600_000_000, 1_600_000_000))

    if when == "staging":
        real = omi.shutil.copyfile
        monkeypatch.setattr(omi.shutil, "copyfile",
                            lambda a, b: (appear() if Path(b).name.startswith("LAUNCHER.BIN") else None, real(a, b))[1])
    else:
        real = omi._plan_commit
        monkeypatch.setattr(omi, "_plan_commit", lambda *a, **k: (real(*a, **k), appear())[0])
    rep = install(t, iso, lb, data, stamp="S1", mode=mode, menu_bin=official, menu_bin_sha256=sha)
    assert (t / "menu.bin").read_bytes() == theirs and (t / "menu.bin").stat().st_mtime == 1_600_000_000
    assert rep["menu_bin_written"] is False and rep["menu_bin_present"] is True and "menu.bin" not in rep["copied"]
    assert any("/menu.bin" in w and "left as it is" in w for w in rep["warnings"])
    assert not [p for p in t.iterdir() if p.name.lower().startswith("menu.bin.")] and not _transients(t)
