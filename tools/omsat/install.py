"""`python -m omsat.install --target SDROOT --iso autoboot.iso --launcher LAUNCHER.BIN --data DIR [--mode main|other-menu]`

The mode (omsat.menuimage; default: the card's, else main): main puts the image at /autoboot.iso (any /autoboot.iso
backed up as .bak-<stamp>, an /aether/Aether.iso removed); other-menu puts it at /aether/Aether.iso and never names
another menu's /autoboot.iso (only an Aether one is backed up; --restore-other-menu puts the newest non-Aether
autoboot.iso.bak-* back when /autoboot.iso is then free). An existing /menu.bin is never touched; an absent one can get
the official Satiator menu (--official-menu: downloaded, verified, in the same transaction). Core/Install/Installer.cs
is the Card Manager's port.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import shutil
import stat
import struct
import sys
import tempfile
import time
from pathlib import Path

from . import menuimage, officialmenu
from .binfmt import FormatError
from .lnchhdr import parse_header

TRIP_MARK = "AETHER.TRP"                 # menu/app/sd.h OM_TRIP_MARK, in /aether/trip (OM_TRIP_DIR)
TRIP_TEXT = b"Aether: the in-game reset leaves the Satiator in this folder when cheats stopped.\r\n"   # pop/ptrip.c

DATA_FILES = ("GAMES.DB", "ART.PAK", "LIBRARY.IDX")
STAGE_SUFFIX = ".omsat-new"   # transient: a freshly-copied file, not yet renamed into place
HOLD_SUFFIX = ".omsat-old"    # transient: an existing destination, moved aside during commit


def _sha(p: Path):
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None


def _rename(src: Path, dst: Path) -> None:
    """Thin wrapper around Path.rename so fix-round tests can inject a mid-batch failure
    (e.g. a simulated FileExistsError/OSError on Windows) without monkeypatching Path itself."""
    src.rename(dst)


def _remove_held(p: Path) -> str | None:
    """Delete a moved-aside original once the install has committed."""
    for attempt in (0, 1):
        try:
            p.unlink(missing_ok=True)
            return None
        except OSError as e:
            if attempt or not p.exists():
                return f"{type(e).__name__}: {e}"
            try:
                os.chmod(p, stat.S_IWRITE | stat.S_IREAD)
            except OSError as e2:
                return f"{type(e2).__name__}: {e2}"
    return None


def _unique(path: Path, claimed: set[str]) -> Path:
    candidate = path
    n = 0
    while candidate.exists() or candidate.name in claimed:
        n += 1
        candidate = path.with_name(f"{path.name}.{n}")
    claimed.add(candidate.name)
    return candidate


def _plan_commit(target: Path, stamp: str, sources, staged: list[Path], mode: str = "main", restore_other_menu: bool = False,
                 never_hold: Path | None = None):
    """never_hold (/menu.bin): a file there is never moved aside; whether ours is placed is decided at its rename."""
    will_exist: dict[Path, bool] = {}

    def exists(p: Path) -> bool:
        return will_exist.get(p, p.exists())

    plan: list[tuple[Path, Path]] = []
    claimed: set[str] = set()

    def add(src: Path, dst: Path) -> None:
        plan.append((src, dst))
        will_exist[src] = False
        will_exist[dst] = True

    backup_names: list[str] = []
    restore_from = menuimage.other_menu_backup(target) if mode == "other-menu" and restore_other_menu else None
    for p in sorted(target.iterdir()):
        # Only /autoboot.iso itself, the one root file this install replaces (any case, as FAT matches names);
        # other-menu: only an Aether one (another menu's is never named).
        if p.is_file() and p.name.lower() == "autoboot.iso" and (mode == "main" or menuimage.is_aether(p)):
            dst = _unique(p.with_name(f"{p.name}.bak-{stamp}"), claimed)
            add(p, dst)
            backup_names.append(dst.name)

    held: list[Path] = []
    alt = target / menuimage.ALT     # main: whatever is there goes (the menu and the launcher would boot it first)
    if mode == "main" and alt.is_file():
        old = _unique(alt.with_name(alt.name + HOLD_SUFFIX), claimed)
        add(alt, old)
        held.append(old)
    for (_label, final, _source), tmp in zip(sources, staged):
        if final != never_hold and exists(final):
            old = _unique(final.with_name(final.name + HOLD_SUFFIX), claimed)
            add(final, old)
            held.append(old)
        add(tmp, final)

    restored = None
    autoboot = target / "autoboot.iso"
    if restore_from is not None and not exists(autoboot):
        add(target / restore_from, autoboot)
        restored = restore_from
    return plan, backup_names, held, restored


LOADBG_ASSET = Path(__file__).resolve().parents[2] / "menu" / "app" / "assets" / "LOADBG.BIN"   # Task 13c
VRTILES_ASSET = Path(__file__).resolve().parents[2] / "menu" / "app" / "assets" / "VRTILES.BIN"   # M6 C3 (SPEC §5.18)
TERMS_ASSET = Path(__file__).resolve().parents[2] / "menu" / "src" / "onterms.txt"   # /aether/TERMS.TXT (onterms.h)
MUSIC_ASSET = Path(__file__).resolve().parents[2] / "build" / "music" / "BGM.MUS"   # python -m omsat.sound music


THEME_FILES = ("THEME.INI", "BG.BIN")      # spec §7.6: THEME.INI required, BG.BIN optional


def install(target, iso, launcher, data, stamp=None, loadbg=None, music=None, themes=None, vrtiles=VRTILES_ASSET,
            cheats=None, terms=None, mode=None, restore_other_menu=False, menu_bin=None, menu_bin_sha256=None) -> dict:
    """mode: 'main' or 'other-menu' (None: the card's, else main). menu_bin: the official menu.bin's file, written as
    /menu.bin only when the card has none (checked against menu_bin_sha256, default the pinned one)."""
    target, iso, launcher, data = Path(target), Path(iso), Path(launcher), Path(data)
    themes = {n: Path(d) for n, d in (themes or {}).items()}
    for n, d in themes.items():
        if not n or "/" in n or "\\" in n or len(n) > 31 or not (d / "THEME.INI").is_file():
            raise SystemExit(f"theme {n!r}: needs a plain name (31 chars at most) and {d / 'THEME.INI'}")
    if not target.is_dir():
        raise SystemExit(f"target {target} is not a directory")
    mode = mode or menuimage.mode(target) or "main"
    if mode not in menuimage.MODES:
        raise SystemExit(f"mode {mode!r}: one of {', '.join(menuimage.MODES)}")
    for p in (iso, launcher, Path(vrtiles)) + ((Path(menu_bin),) if menu_bin is not None else ()) + ((Path(terms),) if terms is not None else ()) + ((Path(loadbg),) if loadbg is not None else ()) + ((Path(music),) if music is not None else ()):
        if not p.is_file():
            raise SystemExit(f"missing {p}")
    # A missing data file must fail loudly, by name, before anything changes.
    missing = [n for n in DATA_FILES if not (data / n).is_file()]
    if missing:
        raise SystemExit(f"missing data file(s): {', '.join(missing)}")
    lb = launcher.read_bytes()
    try:
        parse_header(lb[:0x1000], len(lb))
    except ValueError as e:
        raise SystemExit(f"LAUNCHER.BIN rejected: {e}")
    from .compat import filled
    try:
        db_filled = filled((data / "GAMES.DB").read_bytes())
    except (FormatError, struct.error, UnicodeDecodeError, ValueError) as e:
        raise SystemExit(f"GAMES.DB does not read ({e}): build it for this card with omsat.cardbuild")
    if not db_filled:
        raise SystemExit("GAMES.DB has no loader rules: build it for this card with omsat.cardbuild")
    from .gamesdb import VERSION as GDB_VERSION, gamesdb_version
    if gamesdb_version((data / "GAMES.DB").read_bytes()) != GDB_VERSION:   # SPEC §5.3.1: the menu reads v2 only
        raise SystemExit("GAMES.DB is format version 1, which the menu refuses: build it for this card with omsat.cardbuild")

    # an existing /menu.bin is never staged, planned or renamed: read-only. An absent one gets the verified official
    # menu (menu_bin) staged and renamed into place with everything else, so the undo takes it away again.
    menu = target / "menu.bin"
    before = _sha(menu)
    new_menu = None
    if menu_bin is not None and before is None:
        new_menu = _sha(Path(menu_bin))
        if new_menu != (menu_bin_sha256 or officialmenu.BIN_SHA256):
            raise SystemExit("the downloaded menu.bin is not the official Satiator menu; nothing was written")
    stamp = stamp or time.strftime("%Y%m%d-%H%M%S")

    old_om = target / "openmenu"
    old_om_notice = old_om.is_dir()
    # Installing beside it would leave two folders (the menu then refuses save swaps), so this tool refuses
    # and leaves the move to Aether Card Manager's Update card (PC backup, verified, one atomic folder rename).
    if (target / "vibemenu").is_dir():
        raise SystemExit(f"{target / 'vibemenu'} is the menu's folder from before the Aether rename: run Aether Card "
                         "Manager > Update card on this card first (it backs it up and moves it to /aether); nothing "
                         "was written")

    vm = target / "aether"
    vm_existed = vm.is_dir()
    vm.mkdir(exist_ok=True)

    image = menuimage.ALT if mode == "other-menu" else menuimage.MAIN
    sources = [(image, target / image, iso)]
    if new_menu is not None:
        sources += [("menu.bin", menu, Path(menu_bin))]
    sources += [(f"aether/{n}", vm / n, data / n) for n in DATA_FILES]
    sources += [("aether/LAUNCHER.BIN", vm / "LAUNCHER.BIN", launcher)]
    sources += [("aether/VRTILES.BIN", vm / "VRTILES.BIN", Path(vrtiles))]     # M6 C3
    if terms is not None:                       # the Online Terms (onterms.h)
        sources += [("aether/TERMS.TXT", vm / "TERMS.TXT", Path(terms))]
    if loadbg is not None:                      # the loading screen's background (SPEC §5.11), optional
        sources += [("aether/LOADBG.BIN", vm / "LOADBG.BIN", Path(loadbg))]
    cheats_rep, cheats_tmp = None, None
    if cheats is not None:                      # SPEC §5.15: merged, never a plain overwrite
        from .cheatpak import NAME as CHEATS_NAME, merged_for
        merged, cheats_rep = merged_for(vm, Path(cheats).read_bytes())
        fd, tmpname = tempfile.mkstemp(suffix=".PAK")
        with os.fdopen(fd, "wb") as fh:
            fh.write(merged)
        cheats_tmp = Path(tmpname)
        cheats_rep["sha256"] = hashlib.sha256(merged).hexdigest()
        sources += [(f"aether/{CHEATS_NAME}", vm / CHEATS_NAME, cheats_tmp)]
    mus_dir = vm / "MUSIC"
    mus_existed = mus_dir.is_dir()
    if music is not None:                       # the streamed background music (SPEC §5.12), optional
        mus_dir.mkdir(exist_ok=True)
        sources += [("aether/MUSIC/BGM.MUS", mus_dir / "BGM.MUS", Path(music))]

    th_root = vm / "THEMES"
    new_dirs = [(th_root, th_root.is_dir())]
    if themes:
        th_root.mkdir(exist_ok=True)
    for n, d in sorted(themes.items()):
        td = th_root / n
        new_dirs.insert(0, (td, td.is_dir()))
        td.mkdir(exist_ok=True)
        sources += [(f"aether/THEMES/{n}/{f}", td / f, d / f) for f in THEME_FILES if (d / f).is_file()]

    def drop_new_dirs() -> None:
        for d, existed in new_dirs + [(mus_dir, mus_existed), (vm, vm_existed)]:
            if not existed:
                try:
                    d.rmdir()
                except OSError:
                    pass

    # 1. Stage: copy every new file under a transient name. Nothing old is touched yet.
    staged: list[Path] = []
    for label, final, source in sources:
        tmp = final.with_name(final.name + STAGE_SUFFIX)
        try:
            shutil.copyfile(source, tmp)
        except OSError as e:
            for s in staged:
                s.unlink(missing_ok=True)
            drop_new_dirs()
            raise SystemExit(f"install failed while staging: {label}: {e}")
        staged.append(tmp)

    # 2. Commit: a flat plan of plain renames (backups, then each staged file into place).
    plan, backup_names, held, restored = _plan_commit(target, stamp, sources, staged, mode, restore_other_menu, never_hold=menu)
    done: list[tuple[Path, Path]] = []
    appeared = None      # a /menu.bin that was not there at the start and is there now: left as it is, ours not placed
    try:
        for src, dst in plan:
            if dst == menu and menu.exists():
                appeared, new_menu = _sha(menu), None
                continue
            _rename(src, dst)
            done.append((src, dst))
    except OSError as commit_err:
        # 3. Undo on failure: reverse every rename already done. Each undo is independent, so
        # one stuck file never stops the rest from being attempted.
        undo_failures: list[tuple[Path, Path, Exception]] = []
        for src, dst in reversed(done):
            try:
                _rename(dst, src)
            except OSError as undo_err:
                undo_failures.append((src, dst, undo_err))
        if not undo_failures:
            # Fully restored: the staged files simply never got placed. Remove them (and the
            # aether/ dir, if this install created it) so the card is exactly as it was.
            for tmp in staged:
                tmp.unlink(missing_ok=True)
            drop_new_dirs()
            raise SystemExit(f"install failed, card restored: {commit_err}")
        # Partial rollback: leave every file exactly where the undo loop left it -- no further
        # cleanup -- and name precisely what is stranded and how to put it back by hand.
        stranded = "; ".join(f"{dst} should be renamed back to {src} ({err})"
                              for src, dst, err in undo_failures)
        manual = "; ".join(f'mv "{dst}" "{src}"' for src, dst, _ in undo_failures)
        raise SystemExit(
            f"install failed AND rollback incomplete: {commit_err}. "
            f"Stranded: {stranded}. Manual fix: {manual}"
        )

    # One that cannot be deleted (read-only even after clearing the attribute, or in use) is left behind and
    # reported, never a failure.
    leftovers = []
    for old in held:
        err = _remove_held(old)
        if err:
            leftovers.append(f"{old} ({err})")

    if appeared is not None:
        menu.with_name(menu.name + STAGE_SUFFIX).unlink(missing_ok=True)      # ours, never placed
    after = _sha(menu)          # unchanged, unless it was absent and this install wrote it (then the verified one)
    if (new_menu or appeared or before) != after:
        raise SystemExit("menu.bin changed during install -- this must never happen")
    if cheats_tmp is not None:
        cheats_tmp.unlink()
    warnings = []
    if appeared is not None:
        warnings.append("a /menu.bin was put on the card during the install: it was left as it is, and the official "
                        "Satiator menu was not added")
    try:
        (vm / "SAVES").mkdir(exist_ok=True)
    except OSError as e:
        warnings.append(f"could not make /aether/SAVES: {e}; the menu makes it when it needs it")
    # 0.2, the cheat trip marker (menu/app/sd.h): the in-game reset leaves the Satiator in /aether/trip after the
    # cheats stopped, and the menu finds TRIP_MARK there; kept as it is when present
    try:
        (vm / "trip").mkdir(exist_ok=True)
        if not (vm / "trip" / TRIP_MARK).is_file():
            (vm / "trip" / TRIP_MARK).write_bytes(TRIP_TEXT)
    except OSError as e:
        warnings.append(f"could not make /aether/trip/{TRIP_MARK}: {e}; the menu makes it at its next start")
    if any(p.is_file() and p.name.lower() == "autoboot.elf" for p in target.iterdir()):
        warnings.append("/autoboot.elf is on the card: the Satiator menu may start it before /autoboot.iso "
                        "(unverified); it was left as it is")

    return {"target": str(target), "backups": sorted(backup_names),
            "copied": list(DATA_FILES) + ["LAUNCHER.BIN", "VRTILES.BIN"] + (["TERMS.TXT"] if terms is not None else []) + (["LOADBG.BIN"] if loadbg is not None else [])
                      + (["MUSIC/BGM.MUS"] if music is not None else [])
                      + [f"THEMES/{n}/{f}" for n, d in sorted(themes.items()) for f in THEME_FILES if (d / f).is_file()]
                      + (["CHEATS.PAK"] if cheats is not None else []) + [Path(image).name]
                      + (["menu.bin"] if new_menu is not None else []),
            "image": image, "restored": restored,
            "menu_bin_present": before is not None or appeared is not None, "menu_bin_unchanged": True, "menu_bin_written": new_menu is not None,
            "old_openmenu_folder_untouched": old_om_notice, "leftovers": leftovers, "cheats": cheats_rep,
            "warnings": warnings}


def add_mode_args(ap) -> None:
    """--mode, --restore-other-menu and --official-menu (install and omsat prepare)."""
    ap.add_argument("--mode", choices=menuimage.MODES, default=None,
                    help="main: Aether is the main menu (/autoboot.iso); other-menu: launched from another menu "
                         "(/aether/Aether.iso, the other menu keeps /autoboot.iso). Default: the card's, else main")
    ap.add_argument("--restore-other-menu", action="store_true",
                    help="with --mode other-menu: put the newest non-Aether autoboot.iso.bak-* back as /autoboot.iso")
    ap.add_argument("--official-menu", action="store_true",
                    help=f"when the card has no /menu.bin: download the official Satiator menu (v{officialmenu.VERSION}, "
                         "info.satiator.net, checked) and add it")


@contextlib.contextmanager
def official_menu_for(target, wanted: bool):
    """The official menu.bin as a temporary file when wanted and the card has none, else None."""
    if not wanted or (Path(target) / "menu.bin").exists():
        yield None
        return
    try:
        b = officialmenu.fetch()
    except officialmenu.OfficialMenuError as e:
        raise SystemExit(f"the official Satiator menu could not be downloaded ({e}): nothing was written")
    fd, name = tempfile.mkstemp(suffix=".bin")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(b)
        yield Path(name)
    finally:
        Path(name).unlink(missing_ok=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", required=True)
    ap.add_argument("--iso", required=True)
    ap.add_argument("--launcher", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--loadbg", default=str(LOADBG_ASSET) if LOADBG_ASSET.is_file() else None,
                    help="LOADBG.BIN for /aether (default: the committed menu/app/assets/LOADBG.BIN)")
    ap.add_argument("--vrtiles", default=str(VRTILES_ASSET),
                    help="VRTILES.BIN for /aether (M6 C3; default: the committed menu/app/assets/VRTILES.BIN)")
    ap.add_argument("--terms", default=str(TERMS_ASSET),
                    help="TERMS.TXT for /aether, the Online Terms (default: the committed menu/src/onterms.txt)")
    ap.add_argument("--music", default=None,
                    help=f"BGM.MUS for /aether/MUSIC/ (about 1 GB; only when given: the release passes {MUSIC_ASSET})")
    ap.add_argument("--cheats", default=None,
                    help="CHEATS.PAK for /aether, merged with the card's copy (M6 Task 26b; e.g. tools/data/cheats/CHEATS.PAK)")
    ap.add_argument("--theme", action="append", default=[], metavar="NAME=DIR",
                    help="a theme directory (THEME.INI, optional BG.BIN) for /aether/THEMES/NAME (Task 16)")
    add_mode_args(ap)
    a = ap.parse_args(argv)
    themes = {}
    for spec in a.theme:
        n, sep, d = spec.partition("=")
        if not sep:
            ap.error(f"--theme {spec!r}: give NAME=DIR")
        themes[n] = d
    try:
        with official_menu_for(a.target, a.official_menu) as menu_bin:
            rep = install(a.target, a.iso, a.launcher, a.data, loadbg=a.loadbg, music=a.music, themes=themes,
                          vrtiles=a.vrtiles, cheats=a.cheats, terms=a.terms, mode=a.mode,
                          restore_other_menu=a.restore_other_menu, menu_bin=menu_bin,
                          menu_bin_sha256=officialmenu.BIN_SHA256)
    except OSError as e:
        # never let a bare traceback escape the CLI entry point.
        print(f"install failed: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    for w in rep.get("warnings", []):
        print(f"warning: {w}", file=sys.stderr)
    for left in rep.get("leftovers", []):
        print(f"warning: installed, but an old copy could not be deleted -- delete it by hand: {left}",
              file=sys.stderr)
    if rep.get("old_openmenu_folder_untouched"):
        print("note: an old /openmenu/ folder exists on this card -- it is no longer used "
              "(Aether now reads /aether/) and was left untouched.")
    print(json.dumps(rep, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
