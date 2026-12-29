#!/usr/bin/env python3
"""Build a Saturn spike into autoboot.iso (or autoboot.cue + tracks)."""
from __future__ import annotations

import argparse
import os
import re
import shutil
import struct
import subprocess
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from omsat.ipbin import build_sysid, set_ip_size  # noqa: E402

PFX = "saturn-sh2-elf-"
SGL = ROOT / "build" / "sgl"
SGL_INC_CLEAN = ROOT / "build" / "sgl_derived" / "inc_clean"
COMMON = ROOT / "menu" / "spikes" / "common"
SAT = ROOT / "menu" / "lib" / "satiator"
RUNTIME = ROOT / "menu" / "runtime"
APP = ROOT / "menu" / "app"
MSRC = ROOT / "menu" / "src"
UI = ROOT / "menu" / "ui"
VIEWS = ROOT / "menu" / "views"
FAKE = APP / "fake"
FAKECARD_BIN = ROOT / "build" / "fakecard" / "FAKECARD.BIN"
BOOTANIM_BIN = ROOT / "menu" / "app" / "assets" / "BOOTANIM.BIN"   # tools/omsat/bootanim.py, on the menu disc
BIGLOGO_BIN = ROOT / "menu" / "app" / "assets" / "BIGLOGO.BIN"     # tools/omsat/gen_biglogo.py, on the menu disc
LOADBG_BIN = ROOT / "menu" / "app" / "assets" / "LOADBG.BIN"       # on the fake disc only (fakesat serves it)
SOUND_BIN = ROOT / "menu" / "app" / "assets" / "SOUND.BIN"         # tools/omsat/sound.py bank, both discs
HW_END_MAX = 0x060F0000   # SGL work area start (menu/runtime/workarea.c)
HEADROOM_FLOOR = 0x10000
# Chosen by measurement (ledger "M6 memory plan"); never per-frame code (HOT).
COLD_OS = frozenset({
    "menu/views/diag.c", "menu/app/launch.c",
    "menu/app/themes.c", "menu/app/drive.c", "menu/app/card.c", "menu/src/scan.c", "menu/src/ini.c",
    "menu/src/settings.c", "menu/src/theme.c", "menu/src/plist.c", "menu/src/isodir.c", "menu/src/match.c",
    "menu/src/sysid.c", "menu/src/libidx.c", "menu/src/gamesdb.c", "menu/src/libsort.c",
    "menu/app/fwcheck.c",   # once at boot; -O2 1,116 B vs -Os 1,036 B text
    # once per launch (the loader choice, PERGAME.INI lookup, game id); the Task 15 ruling moved pergame.c
    # and gameid.c here for Task 18 -- Task 17 links them first (docs/ledger.md)
    "menu/src/loader.c", "menu/src/pergame.c", "menu/src/gameid.c",
    # the overlays' key handling runs once per key press, never per frame
    "menu/src/overlay.c",
    "menu/src/handoff.c",   # M6 Task 19 reclaim: built once per launch (menu/app/launch.c, already cold)
    "menu/src/sdwrite.c",   # once per save (and the diagnostics stress page), never per frame
    # the slot picker and ACTIVE.TXT (once per launch / picker key / selection change), and the planner's
    # folder names the picker borrows (the launcher builds its own copy -O2)
    "menu/src/slotpick.c", "menu/src/pgsplan.c",
    "menu/src/savegen.c",   # the slot status's reader rule (once per picker key, like slotpick.c)
    "menu/src/impscan.c",   # the import picker's scan and IMPORT.SEL (once per Settings > Import)
    "menu/app/main.c", "menu/ui/vertag.c", "menu/src/logoblend.c", "menu/src/biosid.c",
    "menu/src/cheatpak.c", "menu/src/cheatrec.c", "menu/src/cheatvar.c", "menu/src/cheatarm.c",
    "menu/app/cheats.c", "menu/src/bupfile.c", "menu/app/satfs.c", "menu/src/msgfmt.c", "menu/src/saver.c",
    "menu/src/fwver.c", "menu/src/msort.c", "menu/app/persist.c",
    "menu/src/discset.c",
    "menu/src/browse.c", "menu/src/libsort.c",
    # the console setup file /aether/DIAG.TXT (app/setup.h): once a boot, linked only into POPUP.BIN (pop/psetup.c)
    "menu/src/setupid.c", "menu/app/setupw.c",
    # Aether Online's hook (plan Task 7): wrappers into ONLINE.BIN, a call or two a frame while online, the open and the
    # launch gate once a press or launch
    "menu/app/online.c",
    "menu/app/popup.c", "menu/src/cheatfile.c",
    # the library tree: built once per card load, moved once per key; per frame only its one-line getters (-240 B)
    "menu/src/tree.c",
    # The ART.PAK reader: opened once a card load, looked up once an art job (a selection change), never per
    # frame
    "menu/src/artpak.c",
    "menu/src/om_fmt.c", "menu/src/sndfmt.c",
    # room for the menus' marquees: the exits (a fatal error, the console reset: once, slSynch-paced) and the virtual
    # folders' tiles (opened once a card load, decoded once an art job, as artpak.c)
    "menu/app/fatal.c", "menu/src/vrtile.c",
    "menu/src/layout.c", "menu/ui/text.c",
    "menu/src/bgfmt.c", "menu/src/slaveoff.c", "menu/src/padkind.c", "menu/app/boottime.c",
    "menu/app/bootline.c",  # the diagnostics' boot animation lines: DIAG.BIN's (POP_ARCHIVE_OK), once a visit
    "menu/app/audioboot.c", # SOUND.BIN read once a boot, paced by the disc
    "menu/app/sd.c", "menu/app/libupdld.c",   # a card command's setup, and once a load
})
HOT = frozenset({
    "menu/views/gamelist.c", "menu/views/listrows.c", "menu/views/details.c", "menu/views/status.c", "menu/views/frame.c",
    "menu/views/frametime.c", "menu/views/style.c", "menu/ui/v1.c", "menu/ui/uitext.c", "menu/app/bootplay.c", "menu/src/bootanim.c",
    "menu/src/title.c", "menu/src/uiline.c",
    "menu/src/loadbg.c", "menu/app/audio.c", "menu/app/audioscsp.c", "menu/app/audiosfx.c", "menu/app/audioplay.c",
    "menu/app/audiomusic.c", "menu/src/sndmix.c", "menu/ui/art.c", "menu/app/artjob.c",
    "menu/ui/vdp2theme.c", "menu/views/interstitial.c", "menu/views/istlscene.c", "menu/views/ovdraw.c",
    "menu/views/loading.c", "menu/views/preload.c", "menu/views/loadfilm.c", "menu/views/loaddraw.c", "menu/views/loadsteps.c",
})
BASE_CFLAGS = ["-m2", "-O2", "-std=gnu99", "-Wall", "-Wextra", "-fno-common", "-fno-builtin", "-fomit-frame-pointer"]
CFLAGS = BASE_CFLAGS + [f"-I{SGL_INC_CLEAN}", f"-I{SAT}", f"-I{COMMON}", f"-I{RUNTIME}", f"-I{MSRC}", "-c"]
LAUNCHER = ROOT / "menu" / "launcher"
LCFLAGS = BASE_CFLAGS + [f"-I{d}" for d in (LAUNCHER, MSRC, SAT, SGL_INC_CLEAN)] + ["-c", "-DSAT_INITIAL_MODE=s_api"]  # HWF-54
# LAUNCHER last: the menu includes only cdblk.h/vbwait.h from it; no launcher header shares a name with
# a menu one (checked when the path was added)
APP_CFLAGS = BASE_CFLAGS + [f"-I{d}" for d in (SGL_INC_CLEAN, SAT, MSRC, UI, VIEWS, APP, RUNTIME, LAUNCHER)] + ["-c"]
APP_GC_CFLAGS = ["-ffunction-sections", "-fdata-sections"]


def _clean_sgl_headers() -> None:
    SGL_INC_CLEAN.mkdir(parents=True, exist_ok=True)
    for src in (SGL / "inc").iterdir():
        if not src.is_file():
            continue
        data = src.read_bytes()
        if data.endswith(b"\x1a"):
            data = data[:-1]
        (SGL_INC_CLEAN / src.name).write_bytes(data)


SGL_LIB_FOLDED = ROOT / "build" / "sgl_derived" / "lib_folded"   # see SGL_INC_CLEAN's comment above
FOLDED_LIBS = ("SEGA_SYS.A", "LIBCD.A", "LIBSGL.A")


def _fold_sgl_libs() -> None:
    from omsat.coffrel import count_unfolded, normalise
    shutil.rmtree(SGL_LIB_FOLDED, ignore_errors=True)
    SGL_LIB_FOLDED.mkdir(parents=True)
    for name in FOLDED_LIBS:
        src = SGL / "lib" / name
        members = subprocess.run([PFX + "ar", "t", str(src)], check=True, capture_output=True, text=True).stdout.split()
        if len(set(members)) != len(members):
            raise SystemExit(f"_fold_sgl_libs FAILED: {name} has duplicate member names; ar x would drop some")
        tmp = SGL_LIB_FOLDED / (name + ".d")
        tmp.mkdir()
        subprocess.run([PFX + "ar", "x", str(src)], check=True, cwd=tmp)
        folded = 0
        for m in members:
            data, n = normalise((tmp / m).read_bytes())
            (tmp / m).write_bytes(data)
            folded += n
        subprocess.run([PFX + "ar", "rcs", str(SGL_LIB_FOLDED / name), *members], check=True, cwd=tmp)
        left = sum(count_unfolded((tmp / m).read_bytes()) for m in members)
        if left:
            raise SystemExit(f"_fold_sgl_libs FAILED: {name} still has {left} unfolded reloc addends")
        print(f"_fold_sgl_libs: {name}: {len(members)} members, {folded} addends folded, 0 left", flush=True)


SPK_START = 0x06004000


def run(cmd, cwd=None):
    print(" ".join(str(c) for c in cmd), flush=True)
    subprocess.run([str(c) for c in cmd], check=True, cwd=cwd)


AIP_MIN_SIZE = 0x20   # ST-040-R4 Table 4.1 "IP Structure": Application Initial Program size is 20H~71E0H


def build_sddrvs(out: Path) -> Path:
    sddrvs_bin = out / "sddrvs.bin"
    shutil.copy(SGL / "inc" / "SDDRVS.TSK", sddrvs_bin)
    run([PFX + "objcopy", "-I", "binary", "-O", "elf32-sh", "-B", "sh",
         "--redefine-sym", "_binary_sddrvs_bin_start=_sddrvs",
         "--redefine-sym", "_binary_sddrvs_bin_end=_sddrvs_end",
         "sddrvs.bin", "sddrvs.o"], cwd=out)
    return out / "sddrvs.o"


def _aip_stub_bytes(target: int) -> bytes:
    b = struct.pack(">H", 0xD001)        # mov.l @(1,PC),r0  (PC_base = here+4; loads from here+8)
    b += struct.pack(">H", 0x402B)       # jmp @r0
    b += struct.pack(">H", 0x0009)       # nop (branch delay slot)
    b += struct.pack(">H", 0x0009)       # nop (padding, aligns the constant to a 4-byte boundary)
    b += struct.pack(">I", target)       # the jump target, big-endian (SH-2 on Saturn is big-endian), offset 8
    while len(b) < AIP_MIN_SIZE:
        b += struct.pack(">H", 0x0009)   # nop, padding to the ST-040-R4 Table 4.1 AIP minimum (dead -- after jmp)
    assert len(b) == AIP_MIN_SIZE
    return b


def _nm_underscore_symbols(obj: Path) -> set[str]:
    out = subprocess.run([PFX + "nm", str(obj)], check=True, capture_output=True, text=True).stdout
    syms = set()
    for line in out.splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[2].startswith("_"):
            syms.add(parts[2])
    return syms


def check_workarea_symbols(workarea_obj: Path) -> None:
    ours = _nm_underscore_symbols(workarea_obj)
    theirs = _nm_underscore_symbols(SGL / "lib" / "SGLAREA.O")
    missing, extra = theirs - ours, ours - theirs
    if missing or extra:
        raise SystemExit(f"workarea.c symbol-set gate FAILED vs build/sgl/lib/SGLAREA.O: "
                          f"missing={sorted(missing)} extra={sorted(extra)}")


def verify_entry(elf: Path, aip_bin: Path, ip_bin: Path) -> None:
    nm_out = subprocess.run([PFX + "nm", str(elf)], check=True, capture_output=True, text=True).stdout
    sgl_start = entry = None
    for line in nm_out.splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[2] in ("SGL_Start", "_SGL_Start"):
            sgl_start = int(parts[0], 16)
    readelf_out = subprocess.run([PFX + "readelf", "-h", str(elf)], check=True, capture_output=True,
                                  text=True).stdout
    for line in readelf_out.splitlines():
        if "Entry point address" in line:
            entry = int(line.split(":", 1)[1].strip(), 16)
    sysid_1st_read = struct.unpack(">I", ip_bin.read_bytes()[0xF0:0xF4])[0]
    aip_target = struct.unpack(">I", aip_bin.read_bytes()[8:12])[0]
    got = {"SGL_Start (nm)": sgl_start, "ELF entry (readelf -h)": entry,
           "System ID 1st Read Address (IP.BIN+0xF0)": sysid_1st_read, "AIP stub jump target": aip_target}
    bad = {k: v for k, v in got.items() if v != SPK_START}
    if bad:
        raise SystemExit("verify_entry gate FAILED: expected all == "
                          f"{hex(SPK_START)}, got {', '.join(f'{k}={hex(v) if v is not None else v}' for k, v in bad.items())}")
    print(f"verify_entry: SGL_Start/entry/1st-read/AIP-target all == {hex(SPK_START)}", flush=True)


def _parse_nm(text: str) -> dict[str, int]:
    syms = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 3:
            try:
                syms[parts[2]] = int(parts[0], 16)
            except ValueError:
                pass
    return syms


def nm_symbols(elf: Path) -> dict[str, int]:
    return _parse_nm(subprocess.run([PFX + "nm", str(elf)], check=True, capture_output=True, text=True).stdout)


def check_hw_end(syms: dict, limit: int = HW_END_MAX, floor: int = HEADROOM_FLOOR) -> int:
    """M2 gate: the menu's HWRAM image + bss must end below SGL's work area (ledger)."""
    end = syms.get("_end")
    if end is None:
        raise SystemExit("check_hw_end FAILED: no _end symbol in the ELF")
    if end > limit:
        raise SystemExit(f"check_hw_end FAILED: _end={end:#x} > {limit:#x} (SGL work area); shrink the HWRAM buffers")
    if limit - end < floor:
        raise SystemExit(f"check_hw_end FAILED: _end={end:#x} leaves {limit - end} B headroom < {floor} B floor "
                         "for what is loaded later. What grew: compare .bss and .text in menu/app/out/menu.map with the last "
                         "build's; a field in an array of 2,048 (libsort.h, tree.h) costs KBs")
    print(f"check_hw_end: _end={end:#x} <= {limit:#x} ({limit - end} B headroom)", flush=True)
    return end


SGL_VECTORS = ("BlankIn", "BlankOut")   # SGL's V-blank-in/out handlers; slInitInterrupt registers IMM_<name>


FORBIDDEN_APP_SYMBOLS = ("_slInitSound", "_slPCMOn", "_slCDDAOn", "_slSndVolume", "_SND_Init")


def check_forbidden_symbols(syms: dict) -> None:
    """Decision D2 (docs/decisions/m3-sound.md): the menu plays sound through SCSP slots directly."""
    bad = sorted(s for s in FORBIDDEN_APP_SYMBOLS if s in syms)
    if bad:
        raise SystemExit(f"check_forbidden_symbols FAILED: {bad} linked; menu sound is direct SCSP (decision D2)")
    print("check_forbidden_symbols: none of " + ", ".join(FORBIDDEN_APP_SYMBOLS) + " linked", flush=True)


def check_sgl_vectors(syms: dict, body: bytes, base: int = SPK_START) -> None:
    for name in SGL_VECTORS:
        lit, want = syms.get("IMM_" + name), syms.get("_" + name)
        if lit is None or want is None:
            raise SystemExit(f"check_sgl_vectors FAILED: IMM_{name} or _{name} missing from the ELF")
        got = struct.unpack(">I", body[lit - base:lit - base + 4])[0]
        if got != want:
            raise SystemExit(f"check_sgl_vectors FAILED: IMM_{name} holds {got:#x}, _{name} is {want:#x} "
                             f"({got - want:+#x}); SGL's V-blank handler would be entered mid-function")
    print("check_sgl_vectors: " + ", ".join(f"IMM_{n} == _{n} == {syms['_' + n]:#x}" for n in SGL_VECTORS), flush=True)


SGL_LONG_TABLES = ("_om_tex",         # TEXTURE table handed to slInitSystem (menu/ui/vdp1tex.c)
                   "_om_v1_cmd")      # SPRITE commands passed to slSetSprite (menu/ui/v1.c, Task 13a; the header logo
                                      # and the covers are raw commands now, so om_logo_attr is gone)


def check_sgl_tables(syms: dict) -> None:
    for name in SGL_LONG_TABLES:
        addr = syms.get(name)
        if addr is None:
            raise SystemExit(f"check_sgl_tables FAILED: {name} missing from the ELF")
        if addr % 4:
            raise SystemExit(f"check_sgl_tables FAILED: {name}={addr:#x} is not 4-byte aligned; SGL's slave would "
                             f"take an address error on its first sprite and slSynch would hang")
    print("check_sgl_tables: " + ", ".join(f"{n}={syms[n]:#x}" for n in SGL_LONG_TABLES) + " 4-byte aligned",
          flush=True)


UIFONT_MAX = 40_000   # tools/omsat/uifont.py MAX_BYTES: the UI font atlas + icons + flags


def check_uifont_size(obj: Path, limit: int = UIFONT_MAX) -> int:
    out = subprocess.run([PFX + "size", str(obj)], check=True, capture_output=True, text=True).stdout.splitlines()
    text, data = (int(v) for v in out[1].split()[:2])
    if text + data > limit:
        raise SystemExit(f"check_uifont_size FAILED: {obj.name} is {text + data} B > {limit} B")
    print(f"check_uifont_size: {obj.name} {text + data} B <= {limit} B", flush=True)
    return text + data


def embed_blob(out: Path, src: Path, sym: str) -> Path:
    """src as .data at C-visible sym/sym_end, 4-aligned (objcopy -I binary gives 1: a blob at an odd address turns
    every memcpy from it into a byte copy)."""
    name = f"{sym}.bin"
    shutil.copy(src, out / name)
    (out / f"{sym}.S").write_text(f'\t.data\n\t.balign 4\n\t.global _{sym}\n_{sym}:\n\t.incbin "{name}"\n'
                                  f'\t.global _{sym}_end\n_{sym}_end:\n', newline="\n")
    run([PFX + "gcc", "-m2", "-c", f"{sym}.S", "-o", f"{sym}.o"], cwd=out)
    return out / f"{sym}.o"


def _compile(srcs, out: Path, flags) -> list[Path]:
    objs = []
    for s in srcs:
        o = out / f"{s.parent.name}_{s.stem}.o"
        run([PFX + "gcc", *flags, s, "-o", o])
        objs.append(o)
    return objs


def _make_iso(out: Path, cd: Path, elf: Path, product: str, title: str, abstract: str, extras=(), patch=None) -> Path:
    run([PFX + "objcopy", "-O", "binary", elf, cd / "0.BIN"])
    if patch:
        body = bytearray((cd / "0.BIN").read_bytes())
        for off, (old, data) in patch.items():
            if body[off:off + len(old)] != old:   # in .data (a .bss word is not in 0.BIN), and the word it should be
                raise SystemExit(f"_make_iso FAILED: 0.BIN+{off:#x} holds {bytes(body[off:off + 4]).hex()}, not the "
                                 f"placeholder {old.hex()}")
            body[off:off + len(data)] = data
        (cd / "0.BIN").write_bytes(bytes(body))
    check_sgl_vectors(nm_symbols(elf), (cd / "0.BIN").read_bytes())  # black-screen gate
    for name, text in (("ABS.TXT", abstract), ("CPY.TXT", "See CREDITS.md"), ("BIB.TXT", "none")):
        (cd / name).write_text(text + "\n")
    for extra in extras:
        shutil.copy(extra, cd / extra.name)
    ip = build_ip(out, product=product, title=title)
    verify_entry(elf, out / "aip.bin", ip)  # Ruling R10 gate -- before genisoimage
    iso = out / "autoboot.iso"
    run(["genisoimage", "-quiet", "-sysid", "SEGA SATURN", "-volid", "AETHER", "-volset", "AETHER",
         "-publisher", "AETHER", "-preparer", "AETHER", "-appid", "OMSAT",
         "-abstract", "ABS.TXT", "-copyright", "CPY.TXT", "-biblio", "BIB.TXT",
         "-generic-boot", ip, "-full-iso9660-filenames", "-o", iso, "."], cwd=cd)
    return iso


BETA_FILE = ROOT / "manager" / "release" / "BETA"   # the beta number (0: none); package.ps1 -Beta bumps it


def beta() -> int:
    """OM_BETA (package.ps1 passes it; 0 for -Final), else manager/release/BETA."""
    raw = os.environ.get("OM_BETA", "").strip()
    if not raw:
        raw = BETA_FILE.read_text(encoding="ascii").strip() if BETA_FILE.is_file() else "0"
    if not re.fullmatch(r"0|[1-9][0-9]?", raw):
        raise SystemExit(f"beta number {raw!r}: 0..99 (OM_BETA or {BETA_FILE.name})")
    return int(raw)


def build_id_flags() -> list[str]:
    n = beta()
    flags = [f"-DOM_BETA={n}"] if n else []
    bid = os.environ.get("OM_BUILD_ID", "").strip()
    if not bid:
        return flags
    if not re.fullmatch(r"[0-9A-Za-z .:_-]{1,40}", bid):
        raise SystemExit(f"OM_BUILD_ID {bid!r}: only letters, digits, space and . : _ - (at most 40)")
    return [f'-DOM_BUILD_ID="{bid}"'] + flags


def _fresh(*dirs: Path) -> None:
    for d in dirs:
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)


def _app_sources(fake: bool) -> list[Path]:
    msrc = [p for p in sorted(MSRC.glob("*.c")) if (fake or p.name != "fakefs.c") and not p.name.endswith("_host.c")
            and p.name not in ONLINE_MSRC]   # Aether Online's screens: ONLINE.BIN's (build_online), not the menu's
    # Task 13c round 3: *_host.c holds host-test / tool helpers (menu/src/loadbg_host.c) the menu never calls
    srcs = [*msrc, *sorted(UI.glob("*.c")), *[p for p in sorted(VIEWS.glob("*.c")) if p.name not in ONLINE_VIEWS],
            *[p for p in sorted(APP.glob("*.c")) if p.name not in ONLINE_APP and p.name not in LIBUPD_APP
              and p.name != "keep.c"],
            *sorted(RUNTIME.glob("*.c"))]
    return srcs + (sorted(FAKE.glob("*.c")) if fake else [SAT / "satiator.c"])


def _split_cold(srcs: list[Path]) -> tuple[list[Path], list[Path]]:
    """partitions srcs into (cold, hot) by repo-relative POSIX path against COLD_OS. Object names are
    unaffected (_compile names by s.parent.name/s.stem alone, independent of which list/flags compiled it)."""
    cold, hot = [], []
    for s in srcs:
        rel = s.relative_to(ROOT).as_posix()
        (cold if rel in COLD_OS else hot).append(s)
    return cold, hot


POP = ROOT / "menu" / "pop"
POP_BASE, POP_END = 0x00268800, 0x0027F000   # omlayout.h OM_LW_LBG .. + OM_LW_LBG_MAX (pop.ld asserts the end too)
POP_CRC_UNSET = 0x504F5021                    # menu/app/popup.h: om_pop_crc's placeholder, replaced in 0.BIN
# the engines the popups run, the launcher's own files (each host-tested there); the menu links none of them
IMPORT_SRCS = ("pgsimp.c", "pgsimpgame.c", "pgsimpslot.c", "pgsimpfile.c")     # launcher/pgsimp.h
POP_LAUNCHER = ("svmgr.c", "svcard.c", "chedit.c", "chkai.c", "bram.c", "pgsbak.c", "pgsutil.c", *IMPORT_SRCS)
POP_OS = frozenset({"psetup.c", "pmain.c", "psave.c", "psavenames.c", "psaveimport.c", "pcheat.c", "pabout.c",
                    "pgeom.c", "ponline.c", "pdraw.c", "popaint.c", "cheatview.c", "saveview.c", "importview.c", "aboutview.c", "onlineview.c",
                    "pdiag.c", "pdiagpages.c", "pdiagmeasure.c", "pdiagstress.c"})
# objects whose state must exist once: the overlay binds to the menu's copy or fails the build (never a second copy)
POP_RESIDENT_ONLY = ("satiator_satiator.o", "app_sd.o", "app_audio.o", "app_audioscsp.o", "app_audioboot.o",
                     "app_audiosfx.o", "app_audioplay.o", "app_audiomusic.o", "fake_fakesat.o", "fake_fakepad.o",
                     "ui_uitext.o", "ui_v1.o", "ui_art.o", "src_yield.o")


DIAG_CRC_UNSET = 0x44494121                   # menu/app/popup.h: om_diag_crc's placeholder
DIAG_SRCS = frozenset({"pdiag.c", "pdiagpages.c", "pdiagmeasure.c", "pdiagstress.c",
                       "psetup.c", "ptrip.c",   # and the console setup run (once a boot), room for the cheats
                       "pon.c", "ponline.c", "onlineview.c"})
DIAG_SHARED = frozenset({"launcher_bram.o", "pop_psmpc.o",          # the setup run's backup-RAM probe (bram.c); Manage saves' too
                         "pop_popaint.o", "pop_pgeom.o"})   # what the popups are drawn with: only its functions (--gc-sections)


def build_popup(out: Path, menu_elf: Path, flags: list) -> tuple[list, dict]:
    pout = out / "pop"
    _fresh(pout)
    pflags = flags + [f"-I{POP}", "-DOM_SV_POPUP"]   # Manage saves' Format (bram.h): this overlay only
    pop_srcs = sorted(POP.glob("*.c"))
    objs = _compile([p for p in pop_srcs if p.name not in POP_OS], pout, pflags)
    objs += _compile([p for p in pop_srcs if p.name in POP_OS], pout, pflags + ["-Os"])
    objs += _compile([LAUNCHER / n for n in POP_LAUNCHER], pout, pflags + ["-Os"])   # Aether 0.2: room for the
    # Kai / Rings import, which runs here now; SD-bound, run once an operation, never per frame
    members = [o for o in sorted(out.glob("*.o")) if o.name.startswith(("src_", "app_", "launcher_", "satiator_", "fake_"))
               and o.name not in ("app_main.o",)]
    lib = pout / "libmenu.a"
    run([PFX + "ar", "rcs", lib, *members])
    diag_objs = [o for o in objs if o.name in {f"pop_{Path(n).stem}.o" for n in DIAG_SRCS}]
    from omsat import pontiles
    gen = pout / "pontiles.c"
    gen.write_text(pontiles.c_source(pontiles.bakes()), newline="\n")
    diag_objs += _compile([gen], pout, pflags + ["-Os"])
    shared = [o for o in objs if o.name in DIAG_SHARED]   # in both images (each its own copy, its own .bss)
    menu_syms = nm_symbols(menu_elf)
    imgs, patch = [], {}
    for name, part, crc_sym, unset in (("POPUP", [o for o in objs if o not in diag_objs], "_om_pop_crc", POP_CRC_UNSET),
                                       ("DIAG", diag_objs + shared, "_om_diag_crc", DIAG_CRC_UNSET)):
        img, crc = _link_overlay(out, pout, name, part, lib, menu_elf)
        need = lambda ok, why: None if ok else (_ for _ in ()).throw(SystemExit(f"build_popup FAILED: {why}"))
        need(crc != unset, f"{name}.BIN's CRC equals the placeholder: change any byte of the overlay")
        patch[menu_syms[crc_sym] - SPK_START] = (struct.pack(">I", unset), struct.pack(">I", crc))
        imgs.append(img)
    return imgs, patch


def _need_own_names(name: str, objs: list, menu_elf: Path) -> None:
    """with --just-symbols the linker drops an overlay's own variable or function for the menu's of the same name"""
    exported = lambda f: set(_parse_nm(subprocess.run([PFX + "nm", "-g", "--defined-only", str(f)], check=True,
                                                      capture_output=True, text=True).stdout))
    shared = sorted(exported(menu_elf) & set().union(*(exported(o) for o in objs)))
    if shared:
        raise SystemExit(f"{name}.BIN FAILED: the menu has these names too, so the overlay would use the menu's: {shared}")


def _link_overlay(out: Path, pout: Path, name: str, objs: list, lib: Path, menu_elf: Path) -> tuple[Path, int]:
    """one overlay (POPUP or DIAG) linked by pop.ld at OM_LW_LBG and gated; (its .BIN, its CRC-32)"""
    _need_own_names(name, objs, menu_elf)
    elf = pout / f"{name.lower()}.elf"
    mapf = pout / f"{name.lower()}.map"
    run([PFX + "gcc", "-m2", "-nostartfiles", "-T", POP / "pop.ld", f"-Wl,-Map,{mapf}", "-Wl,--sort-section=alignment", "-Wl,--gc-sections",
         f"-Wl,--just-symbols={menu_elf}", *objs, lib, "-lc", "-lgcc", "-o", elf])
    syms = nm_symbols(elf)
    need = lambda ok, why: None if ok else (_ for _ in ()).throw(SystemExit(f"build_popup FAILED ({name}.BIN): {why}"))
    need(syms.get("_om_pop_header") == POP_BASE, "_om_pop_header is not at OM_LW_LBG (pop.ld .pophdr first)")
    need(syms.get("___pop_bss_end", 1 << 32) <= POP_END, "image + .bss past OM_LW_LBG's end")
    # a resident object's code in the overlay means the menu dropped a function the overlay needs: keep it in the menu
    dup = []
    for m in POP_RESIDENT_ONLY:
        if (out / m).is_file():
            for s in _parse_nm(subprocess.run([PFX + "nm", "-g", "--defined-only", str(out / m)], check=True,
                                              capture_output=True, text=True).stdout):
                if POP_BASE <= syms.get(s, 0) < POP_END and not (m == "satiator_satiator.o" and s in POP_DUP_OK):
                    dup.append(f"{m}:{s}")
    need(not dup, f"a second copy of resident state in the overlay: {dup} (keep them in the menu: POP_MENU_KEEP)")
    # every allocated section is one the file carries (or .bss): an orphan section would be left out of the file
    hdr = subprocess.run([PFX + "objdump", "-h", str(elf)], check=True, capture_output=True, text=True).stdout
    secs = re.findall(r"^\s+\d+\s+(\S+)\s+([0-9a-f]+)\s+([0-9a-f]+)", hdr, re.M)
    stray = [n for n, size, vma in secs if int(vma, 16) and int(size, 16) and n not in (".text", ".rodata", ".data", ".bss")]
    need(not stray, f"sections outside the file's .text/.rodata/.data/.bss: {stray} (pop.ld)")
    pulled = sorted(set(re.findall(r"libmenu\.a\(([A-Za-z0-9_]+\.o)\)", mapf.read_text(errors="replace"))))
    extra = [m for m in pulled if m not in POP_ARCHIVE_OK]
    need(not extra, f"menu objects copied into the overlay, not reviewed as stateless: {extra} (POP_ARCHIVE_OK)")
    img = pout / f"{name}.BIN"
    run([PFX + "objcopy", "-O", "binary", "-j", ".text", "-j", ".rodata", "-j", ".data", elf, img])
    data = img.read_bytes()
    need(len(data) == syms["___pop_img_len"], f"{name}.BIN is {len(data)} B, its header says {syms['___pop_img_len']}")
    crc = zlib.crc32(data) & 0xFFFFFFFF
    print(f"{name}.BIN: {len(data)} B at {POP_BASE:#x}, .bss to {syms['___pop_bss_end']:#x} "
          f"({POP_END - syms['___pop_bss_end']} B free of {POP_END - POP_BASE}), CRC {crc:08x}", flush=True)
    return img, crc


# kept in the menu although only the overlay reads it (the CRC word sbuild patches)
POP_MENU_KEEP = ("_om_pop_crc", "_om_diag_crc",
                 "_om_fw_rc", "_om_fw_string",   # the console setup run (psetup.c) reads the firmware the boot read
                 # the diagnostics screen (pop/pdiagpages.c) reads the menu's counters through these getters
                 "_om_text_cut_count", "_om_frames_missed", "_om_ut_pool_used", "_om_art_cache_slots",
                 "_om_v1_count",
                 "_om_v2_hwstat", "_om_audio_boot_vblanks", "_om_boot_timing_get", "_om_fw_status",
                 "_om_sdw_set_timer",            # the --sdtest page's timer: the menu's sdwrite.c reads it
                 "_s_mkdir", "_s_chdir", "_s_get_bootloader_version",
                 "_s_truncate")                  # 0.2: the Cheats popup's append (src/cheatfile.c) cuts a torn entry
POP_DUP_OK = frozenset({"_s_mkdir", "_s_chdir", "_s_rename", "_s_opendir", "_s_stat", "_s_unlink",
                        "_s_get_bootloader_version"})   # the diagnostics' BL line (pop/pdiagpages.c)
# menu objects reviewed as safe to copy into the overlay (no file state, or state the menu never sets either)
POP_ARCHIVE_OK = frozenset({"app_cheats.o", "satiator_satiator.o", "src_bupfile.o", "src_cheatpak.o", "src_cheatrec.o",
                            "src_cheatvar.o", "src_cheatarm.o", "src_impscan.o",
                            "src_pgsplan.o", "src_savegen.o", "src_sdwrite.o", "app_setupw.o", "src_setupid.o",
                            "src_biosid.o", "src_fwver.o",    # the diagnostics' BIOS and firmware lines (const tables)
                            "src_cheatfile.o",    # 0.2: the Cheats popup's card file (one static path buffer)
                            "app_bootline.o"})    # the diagnostics' boot animation lines (reads g_bootplay only)
# the fake card's libsatiator (menu/app/fake/fakesat.c) does keep state (the card, the working folder): one copy
POP_FAKE_KEEP = ("_s_mkdir", "_s_chdir", "_s_rename", "_s_opendir", "_s_stat", "_s_unlink",
                 "_s_get_bootloader_version")


ONLINE = ROOT / "online"
SATIO = ROOT / "menu" / "lib" / "saturn-io"
ON_BASE, ON_END = 0x00226000, 0x0023C000     # omlayout.h OM_LW_ONLINE .. + OM_LW_ONLINE_MAX (online.ld asserts the end)
ON_CRC_UNSET = 0x4F4E4C21                    # menu/app/online.h: om_online_crc's placeholder, replaced in 0.BIN
ONLINE_CLIENT = ("sbframe.c", "sbc.c", "nlc.c", "linkspeed.c", "linkheld.c")
ONLINE_MSRC = frozenset({"onui.c", "onuipress.c", "onuidialog.c", "onuiname.c", "onuiroom.c", "onuievent.c", "onuiwords.c",
                         "onhint.c", "onver.c", "onsess.c", "onterms.c", "onlink_fake.c", "onsmpc.c",
                         "onart.c", "onroom.c", "onpick.c", "onatsync.c", "ondte.c",
                         "onstamp.c"})   # a disc's stamp for the helper: its reader and ROOM_DO's trailer (ongluedisc.c)
# menu functions only the overlay calls (--just-symbols): the menu keeps them (a new call that is not listed fails
# ONLINE.BIN's link, it never runs stale)
ON_MENU_KEEP = ("_om_browse_add", "_om_browse_in_aether", "_om_sort_entries", "_om_sort_set",
                "_om_onini_defaults", "_om_onini_parse", "_om_onini_compose",   # ONLINE.INI (onini.c)
                "_om_discset_row",   # Change game's list (onpick.c): the browser, the sort and the disc sets
                "_om_ut_pick",       # which text slot (onpaint.c)
                "_slSetPortMode2",   # SGL leaves port 2 to the WiFi adapter (onport2.c)
                "_om_satfs_stamp")   # a disc's stamp for the helper (oncache.c disc_stamp)
ONLINE_APP = frozenset({"onport2.c", "onnet.c", "onlink.c", "onfakelink.c", "onidx.c", "onlib.c", "oncache.c", "ontitles.c", "onpicker.c",
                        "onlobbyfill.c", "onmodem.c", "onprefs.c", "ongames.c", "onglue.c", "ongluerooms.c",
                        "ongluedisc.c", "onglueact.c", "onidxscan.c"})   # onparts.h, onglueparts.h: which is which
ONLINE_VIEWS = frozenset({"ondraw.c", "onpaint.c", "onsignal.c", "onconnect.c", "onlobby.c", "onlists.c", "onroomview.c",
                          "ondialog.c"})   # the screens drawn (VDP1, the menu's text and quads)


def build_online(out: Path, menu_elf: Path, flags: list) -> tuple[Path, dict]:
    oout = out / "online"
    _fresh(oout)
    oflags = flags + [f"-I{ONLINE}", f"-I{SATIO / 'include'}", "-Os",
                      "-DSATURN_UART_BUS_HOOKS", "-DSATURN_UART_NO_SETTLE", "-DSB_P2LINK",   # the modem's registers by p2bus.c, as the room program
                      "-DSB_ROOM_IDX=1",   # online/sbc.h: the menu reads no member idx from ROOMS (onlobbyfill.c), one kept
                      "-DSB_MAX_PEERS=12"]   # and keeps the STATE rows the Lobby can list (ondraw.h OM_OD_PEERS)
    objs = _compile([ONLINE / n for n in ONLINE_CLIENT], oout, oflags)
    objs += _compile([ONLINE / "sb" / "p2bus.c"], oout, oflags)
    objs += _compile([SATIO / "src" / "net.c"], oout,   # net.c includes at.c; no TX buffer (README.md there)
                     oflags + [f"-I{SATIO / 'src'}", "-DSATURN_IO_TX_BUFFER_MAX=4",
                               "-DSATURN_IO_RINGBUF_SIZE=2",    # polled (onmodem.c use_irq false): the IRQ ring unused
                               "-DSATURN_IO_MAX_PAYLOAD=4"])    # raw I/O (saturn_io_read_raw): no frame is ever read
    objs += _compile([MSRC / n for n in sorted(ONLINE_MSRC)], oout, oflags)
    objs += _compile([APP / n for n in sorted(ONLINE_APP)], oout, oflags)
    objs += _compile([VIEWS / n for n in sorted(ONLINE_VIEWS)], oout, oflags)
    _need_own_names("ONLINE", objs, menu_elf)
    elf, mapf, img = oout / "online.elf", oout / "online.map", oout / "ONLINE.BIN"
    run([PFX + "gcc", "-m2", "-nostartfiles", "-T", APP / "online.ld", f"-Wl,-Map,{mapf}", "-Wl,--sort-section=alignment", "-Wl,--gc-sections",
         f"-Wl,--just-symbols={menu_elf}", *objs, "-lc", "-lgcc", "-o", elf])
    syms = nm_symbols(elf)
    need = lambda ok, why: None if ok else (_ for _ in ()).throw(SystemExit(f"build_online FAILED: {why}"))
    need(syms.get("_om_on_header") == ON_BASE, "_om_on_header is not at OM_LW_ONLINE (online.ld .onhdr first)")
    need(syms.get("___on_bss_end", 1 << 32) <= ON_END, "image + .bss past OM_LW_ONLINE's 88 KB")
    hdr = subprocess.run([PFX + "objdump", "-h", str(elf)], check=True, capture_output=True, text=True).stdout
    secs = re.findall(r"^\s+\d+\s+(\S+)\s+([0-9a-f]+)\s+([0-9a-f]+)", hdr, re.M)
    stray = [n for n, size, vma in secs if int(vma, 16) and int(size, 16) and n not in (".text", ".rodata", ".data", ".bss")]
    need(not stray, f"sections outside the file's .text/.rodata/.data/.bss: {stray} (online.ld)")
    run([PFX + "objcopy", "-O", "binary", "-j", ".text", "-j", ".rodata", "-j", ".data", elf, img])
    data = img.read_bytes()
    need(len(data) == syms["___on_img_len"], f"ONLINE.BIN is {len(data)} B, its header says {syms['___on_img_len']}")
    used = syms["___on_bss_end"] - ON_BASE
    need(used <= ON_END - ON_BASE, f"ONLINE.BIN + .bss is {used} B > {ON_END - ON_BASE} B")
    crc = zlib.crc32(data) & 0xFFFFFFFF
    need(crc != ON_CRC_UNSET, "ONLINE.BIN's CRC equals the placeholder: change any byte of the overlay")
    print(f"ONLINE.BIN: {len(data)} B at {ON_BASE:#x}, .bss to {syms['___on_bss_end']:#x} "
          f"({ON_END - syms['___on_bss_end']} B free of {ON_END - ON_BASE}), CRC {crc:08x}", flush=True)
    off = nm_symbols(menu_elf)["_om_online_crc"] - SPK_START
    return img, {off: (struct.pack(">I", ON_CRC_UNSET), struct.pack(">I", crc))}


LU_CRC_UNSET = 0x4C555021                    # menu/app/libupd.h: om_libupd_crc's placeholder, replaced in 0.BIN
# Its entry (libupd.c) and parts, and the card scan, the merge and the disc sets (src scan.c, libfix.c, pulled from an
# archive of the menu's own objects) live there; the menu keeps the loader (libupdld.c).
LIBUPD_APP = frozenset({"libupd.c", "libupdkeep.c", "libupdmerge.c", "libupdpart.c", "libupdrows.c", "libupdscan.c",
                        "libupduser.c"})
# The menu's state the overlay must bind to, never copy: satfs.c's scan table (its progress hook draws the
# loading screen's frames during a scan), sd.c's buffers, yield.c's hook, libsatiator's command state
LU_MENU_KEEP = ("_om_libupd_crc", "_om_satfs",
                # the menu had these only for its card scan, which left with LIBUPD.BIN; POPUP.BIN calls them too
                # (Manage saves' om_match, the cheats' om_put16/32), and its window has no room for copies
                "_om_match", "_om_keysrc_gamesdb", "_om_put16", "_om_put32")
LU_RESIDENT_ONLY = ("app_satfs.o", "app_sd.o", "src_yield.o", "satiator_satiator.o", "fake_fakesat.o", "app_popup.o")
# menu objects reviewed as safe to copy into the overlay (no file state, or none the menu sets)
LU_ARCHIVE_OK = frozenset({"src_scan.o", "src_libfix.o", "src_libidx.o", "src_msort.o", "src_match.o", "src_sysid.o",
                           "src_gamesdb.o", "src_om_fmt.o", "src_sdwrite.o", "src_carddir.o"})


def build_libupd(out: Path, menu_elf: Path, flags: list) -> tuple[Path, dict]:
    lout = out / "libupd"
    _fresh(lout)
    objs = _compile([APP / n for n in sorted(LIBUPD_APP)], lout, flags + ["-Os"])
    members = [o for o in sorted(out.glob("*.o")) if o.name.startswith(("src_", "app_", "satiator_", "fake_"))
               and o.name not in ("app_main.o",)]
    lib = lout / "libmenu.a"
    run([PFX + "ar", "rcs", lib, *members])
    _need_own_names("LIBUPD", objs, menu_elf)
    elf, mapf, img = lout / "libupd.elf", lout / "libupd.map", lout / "LIBUPD.BIN"
    run([PFX + "gcc", "-m2", "-nostartfiles", "-T", APP / "libupd.ld", f"-Wl,-Map,{mapf}", "-Wl,--gc-sections",
         f"-Wl,--just-symbols={menu_elf}", *objs, lib, "-lc", "-lgcc", "-o", elf])
    syms = nm_symbols(elf)
    need = lambda ok, why: None if ok else (_ for _ in ()).throw(SystemExit(f"build_libupd FAILED: {why}"))
    need(syms.get("_om_lu_header") == ON_BASE, "_om_lu_header is not at OM_LW_ONLINE (libupd.ld .luhdr first)")
    need(syms.get("___lu_bss_end", 1 << 32) <= ON_END, "image + .bss past OM_LW_ONLINE's 88 KB")
    dup = []
    for m in LU_RESIDENT_ONLY:
        if (out / m).is_file():
            for sym in _parse_nm(subprocess.run([PFX + "nm", "-g", "--defined-only", str(out / m)], check=True,
                                                capture_output=True, text=True).stdout):
                if ON_BASE <= syms.get(sym, 0) < ON_END and sym not in POP_DUP_OK:
                    dup.append(f"{m}:{sym}")
    need(not dup, f"a second copy of resident state in the overlay: {dup} (keep them in the menu: LU_MENU_KEEP)")
    pulled = sorted(set(re.findall(r"libmenu\.a\(([A-Za-z0-9_]+\.o)\)", mapf.read_text(errors="replace"))))
    extra = [m for m in pulled if m not in LU_ARCHIVE_OK]
    need(not extra, f"menu objects copied into the overlay, not reviewed as stateless: {extra} (LU_ARCHIVE_OK)")
    hdr = subprocess.run([PFX + "objdump", "-h", str(elf)], check=True, capture_output=True, text=True).stdout
    secs = re.findall(r"^\s+\d+\s+(\S+)\s+([0-9a-f]+)\s+([0-9a-f]+)", hdr, re.M)
    stray = [n for n, size, vma in secs if int(vma, 16) and int(size, 16) and n not in (".text", ".rodata", ".data", ".bss")]
    need(not stray, f"sections outside the file's .text/.rodata/.data/.bss: {stray} (libupd.ld)")
    run([PFX + "objcopy", "-O", "binary", "-j", ".text", "-j", ".rodata", "-j", ".data", elf, img])
    data = img.read_bytes()
    need(len(data) == syms["___lu_img_len"], f"LIBUPD.BIN is {len(data)} B, its header says {syms['___lu_img_len']}")
    crc = zlib.crc32(data) & 0xFFFFFFFF
    need(crc != LU_CRC_UNSET, "LIBUPD.BIN's CRC equals the placeholder: change any byte of the overlay")
    print(f"LIBUPD.BIN: {len(data)} B at {ON_BASE:#x}, .bss to {syms['___lu_bss_end']:#x} "
          f"({ON_END - syms['___lu_bss_end']} B free of {ON_END - ON_BASE}), CRC {crc:08x}; from the menu's objects: "
          f"{', '.join(pulled)}", flush=True)
    off = nm_symbols(menu_elf)["_om_libupd_crc"] - SPK_START
    return img, {off: (struct.pack(">I", LU_CRC_UNSET), struct.pack(">I", crc))}


def _keep(out: Path, flags: list) -> Path:
    """keep.c with its own copy of the save-memory library calls (bram.c, psmpc.c): only om_keep_* stays global, since the
    overlays link bram.c themselves."""
    kout = out / "keep"
    _fresh(kout)
    parts = _compile([APP / "keep.c", LAUNCHER / "bram.c", POP / "psmpc.c"], kout, flags + ["-Os"])
    o = out / "keep.o"
    run([PFX + "ld", "-r", "--unique", "-o", o, *parts])
    run([PFX + "objcopy", *[f"--keep-global-symbol=_om_keep_{n}" for n in ("get", "put", "error")], o])
    return o


def build_app(fake: bool = False, no_biglogo: bool = False, sdtest: bool = False) -> Path:
    _clean_sgl_headers()
    _fold_sgl_libs()
    out, cd = (APP / "out_fake", APP / "cd_fake") if fake else (APP / "out", APP / "cd")
    if sdtest:
        out, cd = out.with_name(out.name + "_sdtest"), cd.with_name(cd.name + "_sdtest")
    if fake and not FAKECARD_BIN.is_file():
        raise SystemExit("build_app --app-fake: build/fakecard/FAKECARD.BIN missing; run "
                         "`cd tools && python -m omsat.fakecard` first")
    _fresh(out, cd)
    flags = APP_CFLAGS + APP_GC_CFLAGS + ([f"-I{FAKE}", "-DOMSAT_FAKECARD"] if fake else []) + build_id_flags()
    flags += ["-DOMSAT_SDTEST"] if sdtest else []
    cold_srcs, hot_srcs = _split_cold(_app_sources(fake))
    objs = _compile(hot_srcs, out, flags)
    if cold_srcs:
        objs += _compile(cold_srcs, out, flags + ["-Os"])
    # the boot animation streams through our own CD-block driver; the launcher's file, not a copy
    objs += _compile([LAUNCHER / "cdblk.c", LAUNCHER / "vbwait.c"], out, LCFLAGS)
    # the direct SMPC SSHOFF and its issue window, the menu's fallback when SGL refuses (launchj.c)
    # with -ffunction-sections, so --gc-sections drops smpcwait.c's pad-only functions
    objs += _compile([LAUNCHER / "sshoff.c", LAUNCHER / "smpcwait.c"], out, LCFLAGS + APP_GC_CFLAGS)
    objs.append(_keep(out, flags))
    check_workarea_symbols(out / "runtime_workarea.o")
    check_uifont_size(out / "src_uifont_data.o")
    objs.append(embed_blob(out, APP / "assets" / "logo.bin", "om_logo"))       # Ruling M3-R12; tools/omsat/gen_logo.py
    if fake:
        objs.append(embed_blob(out, FAKECARD_BIN, "om_fakecard"))
    elf = out / "menu.elf"
    run([PFX + "gcc", "-m2", "-nostartfiles", "-T", APP / "app.ld", f"-Wl,-Map,{out / 'menu.map'}", "-Wl,--sort-section=alignment",
         "-Wl,--gc-sections", "-Wl,--print-gc-sections",
         *[f"-Wl,--undefined={s}" for s in POP_MENU_KEEP + LU_MENU_KEEP +
           ("_om_online_crc", "_om_istl_online_draw", "_om_online_keep", "_om_online_fill", "_om_art_thumb") + ON_MENU_KEEP +
           (POP_FAKE_KEEP if fake else ())],   # om_istl_online_draw: ONLINE.BIN's connect screen calls it; om_art_thumb
                                               # its room lists' covers (onpaint.c on_thumb)
         *objs, SGL_LIB_FOLDED / "SEGA_SYS.A", SGL_LIB_FOLDED / "LIBCD.A", SGL_LIB_FOLDED / "LIBSGL.A", "-lc", "-lgcc", "-o", elf])
    syms = nm_symbols(elf)
    check_hw_end(syms, floor=0 if sdtest else HEADROOM_FLOOR)
    pop_imgs, pop_patch = build_popup(out, elf, flags + APP_GC_CFLAGS)   # POPUP.BIN, DIAG.BIN
    on_img, on_patch = build_online(out, elf, flags + APP_GC_CFLAGS)     # ONLINE.BIN
    lu_img, lu_patch = build_libupd(out, elf, flags + APP_GC_CFLAGS)     # LIBUPD.BIN
    if not fake:   # the fake-card build never calls om_launch_jump (launchgame.c, OMSAT_FAKECARD)
        dis = subprocess.run([PFX + "objdump", "-d", "-j", ".text", str(elf)], check=True, capture_output=True,
                             text=True).stdout
        check_slave_off(dis)
    check_forbidden_symbols(syms)
    check_sgl_tables(syms)
    return _make_iso(out, cd, elf, "OMSAT-FAKE" if fake else "OMSAT-SDT" if sdtest else "OMSAT-MENU",
                     ("AETHER FAKE" if fake else "AETHER") + (" SDTEST" if sdtest else ""), "Aether",
                     extras=[BOOTANIM_BIN, SOUND_BIN, *pop_imgs, on_img, lu_img] + ([] if no_biglogo else [BIGLOGO_BIN])
                     + ([LOADBG_BIN] if fake else []), patch={**pop_patch, **on_patch, **lu_patch})


_FN = re.compile(r"^[0-9a-f]+ <(_[A-Za-z0-9_.]+)>:$")


def fn_blocks(disasm: str) -> dict:
    """objdump -d text split by function label: {symbol: [(op, args), ...]} (literal-pool words included)."""
    out, cur = {}, None
    for line in disasm.splitlines():
        if (m := _FN.match(line.strip())):
            cur = out.setdefault(m.group(1), [])
        elif cur is not None and (m := _DIS.match(line)):
            cur.append((m.group(2), m.group(3)))
    return out


def check_slave_off(disasm: str) -> None:
    f = fn_blocks(disasm)
    def need(ok, why):
        if not ok:
            raise SystemExit(f"check_slave_off FAILED: {why}")
    lit = lambda ins, sym: any(op == "mov.l" and f"<{sym}>" in a for op, a in ins)
    jump = f.get("_om_launch_jump")
    need(jump is not None, "no _om_launch_jump in menu.elf")
    need("_om_slave_off_seq" in f, "no _om_slave_off_seq in menu.elf")
    need(not lit(jump, "_slRequestCommand"), "om_launch_jump calls slRequestCommand directly (the bare slSlaveOffWait)")
    seq = next((i for i, (op, a) in enumerate(jump) if op == "mov.l" and "<_om_slave_off_seq>" in a), None)
    mask = next((i for i, (op, a) in enumerate(jump) if op == "or" and a.startswith("#-16,")), None)
    need(seq is not None, "om_launch_jump does not call om_slave_off_seq")
    need(mask is not None and seq < mask, "om_slave_off_seq is not called before the interrupt mask in om_launch_jump")
    for fn, sym in (("_op_cancel", "_slIntBackCancel"), ("_op_offwait", "_slRequestCommand"),
                    ("_op_direct", "_om_smpc_sshoff")):
        need(fn in f and lit(f[fn], sym), f"{fn} does not call {sym}")
    need(any(op == "mov" and a.startswith("#2,r4") for op, a in f["_op_offwait"]),
         "op_offwait does not pass SMPC_SSHOFF (2) to slRequestCommand")
    print("check_slave_off: om_launch_jump -> om_slave_off_seq before the SR mask; ops slIntBackCancel, "
          "slRequestCommand(2, ...), om_smpc_sshoff", flush=True)


def check_launcher_sshoff(disasm: str) -> None:
    f = fn_blocks(disasm)
    def need(ok, why):
        if not ok:
            raise SystemExit(f"check_launcher_sshoff FAILED: {why}")
    run_ = f.get("_om_run_launch")
    need(run_ is not None, "no _om_run_launch in launcher.elf")
    def first(ins, sym):
        return next((i for i, (op, a) in enumerate(ins) if op == "mov.l" and f"<{sym}>" in a), None)
    at = first(run_, "_om_smpc_sshoff")
    if at is None and "_slave_off" in f and first(f["_slave_off"], "_om_smpc_sshoff") is not None:
        at = first(run_, "_slave_off")
        if at is None:
            at = next((i for i, (op, a) in enumerate(run_) if op == "bsr" and "<_slave_off>" in a), None)
    need(at is not None, "om_run_launch does not call om_smpc_sshoff (lseq.c slave_off)")
    boots = {b: first(run_, b) for b in ("_om_boot_disc", "_om_cwx_boot")}
    need(boots["_om_boot_disc"] is not None, "om_run_launch does not call om_boot_disc (objdump format changed?)")
    for boot, b in boots.items():
        need(b is None or at < b, f"om_smpc_sshoff is not called before {boot[1:]} in om_run_launch")
    print("check_launcher_sshoff: om_run_launch -> om_smpc_sshoff before " + " and ".join(b[1:] for b, i in boots.items() if i is not None), flush=True)
    # R11 #20 C: the return's RESDISA (relaunch.c om_ret_boot_resdisa) just before the JHL boot's hand-off to the BIOS
    jh = f.get("_boot_disc") or f.get("_om_boot_disc")
    need(jh is not None, "no boot_disc / om_boot_disc in launcher.elf")
    rd, ho = first(jh, "_om_ret_boot_resdisa"), first(jh, "_om_boot_handover")
    need(rd is not None and ho is not None and rd < ho,
         "boot_disc does not call om_ret_boot_resdisa before om_boot_handover")
    print("check_launcher_sshoff: boot_disc -> om_ret_boot_resdisa before om_boot_handover", flush=True)


def check_ip_objects(paths) -> None:
    """M2 deferred (b): the IP links SEGA's SYS_*.O directly (they are not in FOLDED_LIBS)."""
    from omsat.coffrel import count_unfolded
    paths = [Path(p) for p in paths]
    for p in paths:
        n = count_unfolded(p.read_bytes())
        if n:
            raise SystemExit(f"check_ip_objects FAILED: {p.name}: {n} unfolded reloc addend(s); fold it the way "
                             f"_fold_sgl_libs does before linking the IP")
    print(f"check_ip_objects: {len(paths)} SYS_*.O objects, 0 unfolded addends", flush=True)


def build_ip(out: Path, product: str, title: str) -> Path:
    sid = build_sysid(maker="SEGA TP OMSAT", product=product, version="V0.001", date="20261117", device="CD-1/1",
                      area="JTUE", peripherals="JA", title=title, ip_size=0x1000, first_read=SPK_START)
    (out / "sysid.bin").write_bytes(sid)
    run([PFX + "objcopy", "-I", "binary", "-O", "elf32-sh", "-B", "sh",
         "--rename-section", ".data=SYSID,alloc,load,contents", "sysid.bin", "sysid.o"], cwd=out)
    (out / "aip.bin").write_bytes(_aip_stub_bytes(SPK_START))
    run([PFX + "objcopy", "-I", "binary", "-O", "elf32-sh", "-B", "sh",
         "--rename-section", ".data=AIP,alloc,load,contents", "aip.bin", "aip.o"], cwd=out)
    objs = ["sysid.o"] + [SGL / "lib" / n for n in
                          ("SYS_SEC.O", "SYS_AREJ.O", "SYS_ARET.O", "SYS_AREU.O", "SYS_AREE.O", "SYS_INIT.O")
                          ] + ["aip.o"]
    check_ip_objects([o for o in objs if isinstance(o, Path)])      # M2 deferred (b)
    run([PFX + "ld", "-T", RUNTIME / "ip.ld", "-Map", "ip.map", "-o", "ip.elf", *objs], cwd=out)
    run([PFX + "objcopy", "-O", "binary", "ip.elf", "ip_raw.bin"], cwd=out)
    ip = set_ip_size((out / "ip_raw.bin").read_bytes())
    (out / "IP.BIN").write_bytes(ip)
    return out / "IP.BIN"


LAUNCHJ_SRCS = [APP / "launchj.c", MSRC / "slaveoff.c", LAUNCHER / "sshoff.c", LAUNCHER / "smpcwait.c"]   # M6 Task 18c


def build(spike: Path, tracks: Path | None) -> Path:
    _clean_sgl_headers()
    _fold_sgl_libs()
    out, cd = spike / "out", spike / "cd"
    _fresh(out, cd)
    srcs = sorted(spike.glob("*.c")) + sorted(COMMON.glob("*.c")) + sorted(RUNTIME.glob("*.c")) + [SAT / "satiator.c"]
    objs = _compile(srcs, out, CFLAGS)
    check_workarea_symbols(out / "runtime_workarea.o")  # M3: gate, not just an ad hoc ledger command
    if (spike / "USE_SDDRVS").exists():
        objs.append(build_sddrvs(out))  # opt-in SEGA sound-driver blob
    if (spike / "EMBED_LAUNCHER").exists():
        # the harness embeds its own launcher, built here with OM_L1_HARNESS
        objs += _compile([MSRC / "om_fmt.c", MSRC / "handoff.c"], out, CFLAGS + [f"-I{MSRC}", "-DOM_L1_HARNESS"])
        objs.append(embed_blob(out, build_launcher(l1=True), "om_launcher_bin"))
        # the harnesses jump through the menu's own om_launch_jump (the slave SH-2 stop), not a copy
        objs += _compile(LAUNCHJ_SRCS, out, APP_CFLAGS)
    if (spike / "EMBED_LOADBG").exists():   # the launcher's screens with no card: the harness puts it at OM_LG_FILE
        objs.append(embed_blob(out, LOADBG_BIN, "om_loadbg_bin"))
        # and a cover for its captures, if one was made locally (build/<spike>_cover.raw, 128x200 RGB555; never
        # committed); none: the harness draws a stand-in
        cover = ROOT / "build" / f"{spike.name}_cover.raw"
        if not cover.exists():
            cover = out / "nocover.raw"
            cover.write_bytes(bytes(4))
        objs.append(embed_blob(out, cover, "om_cover_bin"))
    elf = out / "spike.elf"
    run([PFX + "gcc", "-m2", "-nostartfiles", "-T", COMMON / "spike.ld", f"-Wl,-Map,{out / 'spike.map'}",
         *objs, SGL_LIB_FOLDED / "SEGA_SYS.A", SGL_LIB_FOLDED / "LIBCD.A", SGL_LIB_FOLDED / "LIBSGL.A",
         "-lc", "-lgcc", "-o", elf])
    tag = "".join(c for c in spike.name.upper() if c.isalnum())[:4]          # ST-040-R4 §4.2: alphanumerics only
    iso = _make_iso(out, cd, elf, "OMSAT-" + tag, "AETHER " + tag, "Aether spike",
                    extras=sorted(spike.glob("*.DAT")))
    if tracks:
        data = out / "autoboot_01.iso"
        iso.rename(data)
        lines = [f'FILE "{data.name}" BINARY', "  TRACK 01 MODE1/2048", "    INDEX 01 00:00:00"]
        for n, t in enumerate(sorted(tracks.glob("*.bin")), start=2):
            shutil.copy(t, out / f"autoboot_{n:02d}.bin")
            lines += [f'FILE "autoboot_{n:02d}.bin" BINARY', f"  TRACK {n:02d} AUDIO", "    INDEX 01 00:00:00"]
        (out / "autoboot.cue").write_text("\n".join(lines) + "\n")
        return out / "autoboot.cue"
    return iso


_DIS = re.compile(r"^\s*([0-9a-f]+):\t[0-9a-f ]+\t(\S+)\s*(.*)$")
HOP_INDIRECT = ("jsr", "jmp", "bsrf", "braf")         # register-target transfers: only the two computed jsr allowed
HOP_DIRECT = ("bra", "bsr", "bt", "bf", "bt.s", "bf.s", "bt/s", "bf/s")
CCR_ADDR = 0xFFFFFE92                                 # SH7604 CCR (HWF-13)


def hop_facts(disasm: str) -> dict:
    f = {m: 0 for m in HOP_INDIRECT}
    f.update(direct=[], order=[])
    for line in disasm.splitlines():
        m = _DIS.match(line)
        if not m:
            continue
        op, args = m.group(2), m.group(3)
        if op in HOP_INDIRECT:
            f[op] += 1
            f["order"].append(op)
        elif op in HOP_DIRECT:
            t = re.match(r"([0-9a-f]+)", args)
            f["direct"].append((op, int(t.group(1), 16) if t else -1))
        elif op == "mov" and args.startswith("#17,"):
            f["order"].append("purge")
        elif op == "or" and (im := re.match(r"#(-?\d+),r0", args)) and (int(im.group(1)) & 0xF0) == 0xF0:
            f["order"].append("sr")                   # SR |= 0xF0: I3-I0 = 1111 (objdump prints #-16)
        elif op == "mov.l" and ",r4" in args and args.rstrip().endswith("! 2f9862ac"):
            f["order"].append("r4arg")                # S_BOOT_NO_AUTOLOAD (HWF-22) as the official menu's argument
    return f


L1_ONLY_SYMS = ("_om_bram_format", "_om_bram_l1_roundtrip", "_om_bram_l1_finish",   # OM_L1_HARNESS only (bramtest.c)
                "_om_l1g_pre", "_om_l1g_halt",                                     # M6 Task 18c (lseq.c, l1gate.h)
                "_om_l1_sweep_plan",                                                # 0.2, the JHL location sweep (l1sweep.c)
                "_om_l1_sweep_plan_cwx")                                            # 0.2, the CWX cheat sweep (l1sweep.c)
# Aether 0.2: Manage saves' Format of an unformatted device (bram.c / svmgr.c under OM_SV_POPUP, which only
# build_popup defines): POPUP.BIN's, never any LAUNCHER.BIN's
POPUP_ONLY_SYMS = ("_om_bram_format_blank", "_om_sv_format")
# the Cheats and Manage saves models and the import (POPUP.BIN, host-tested in menu/host-tests): no LAUNCHER.BIN screen
# runs them
POPUP_ENGINES = ("svmgr.c", "svcard.c", "chedit.c", *IMPORT_SRCS)
GONE_SYMS = ("_om_pgs_import_sel", "_om_orbp_import_begin", "_om_orbp_import_prog", "_om_orbp_import_result")
IMPORT_REFUSAL = b"Import runs in Manage saves now"


LBG_LW = 0x00268800   # menu/src/omlayout.h OM_LW_LBG; test_sbuild_targets pins the gate


def check_launcher(syms: dict, hop: dict, body: bytes, libc_sys: int, l1: bool = False) -> None:
    """Gates for LAUNCHER.BIN"""
    def need(name, ok, why):
        if not ok:
            raise SystemExit(f"check_launcher FAILED: {name}: {why}")
    lo, hi = syms.get("__hop_start", 0), syms.get("__hop_end", 0)
    need("_lstart", syms.get("_lstart") == 0x00200000, f"entry {syms.get('_lstart')!r} != 0x200000")
    # the menu reads the body to 0x200000.. during the loading screen, while LOADBG.BIN's LW region
    # (omlayout.h OM_LW_LBG 0x268800) holds frames still to be shown: the body must end below it
    need("body_below_loadbg", len(body) + 4 <= LBG_LW - 0x00200000,   # launch.c: body + 4 <= OM_LAUNCHER_BODY_CAP
         f"body {len(body)} B reaches OM_LW_LBG {LBG_LW:#x} (max {LBG_LW - 0x00200000 - 4} B)")
    need("__hop_start", lo >= 0x00201000, f"{lo:#x} < 0x201000")
    need("__stack_top", syms.get("__stack_top") == 0x0027F000, "stack top must be OM_LW_HANDOFF")
    need("heap", syms.get("__heap_end", 0) - syms.get("__heap_start", 1 << 32) >= 0x38000,
         "heap < 64 KB + 0x28000 (cue2desc + the save swap's arena, pgsrun.h OM_PGS_ARENA; launcher.ld; M6 Task 23)")
    need("hop", hop["jsr"] == 2 and all(hop[m] == 0 for m in HOP_INDIRECT[1:]),
         "hop has " + " / ".join(f"{hop[m]} {m}" for m in HOP_INDIRECT) + " (want 2 jsr, 0 of the rest)")
    out = [(op, t) for op, t in hop["direct"] if op == "bsr" or not lo <= t < hi]
    need("hop", not out, f"hop branches outside .hop [{lo:#x},{hi:#x}) or uses bsr: {out}")
    seg = body[lo - 0x00200000:hi - 0x00200000]
    need("hop_purge", CCR_ADDR.to_bytes(4, "big") in seg, "no CCR 0xFFFFFE92 literal in .hop (HWF-13)")
    o = hop["order"]
    need("hop_purge", o.count("jsr") == 2 and "purge" in o[o.index("jsr") + 1:len(o) - o[::-1].index("jsr") - 1],
         f"no `mov #17` (CCR <- 0x11) between the two jsr in .hop: order {o}")
    j1 = o.index("jsr")
    j2 = len(o) - o[::-1].index("jsr") - 1
    need("hop_sr", "sr" in o[:j1], f"SR I3-I0 not set to 1111 (or #0xF0) before the first jsr in .hop: order {o}")
    need("hop_arg", "r4arg" in o[j1 + 1:j2],
         f"r4 = 0x2f9862ac (S_BOOT_NO_AUTOLOAD, HWF-22) not loaded between the two jsr in .hop: order {o}")
    need("libc_sys", libc_sys == 0, "newlib lib_a-syscalls.o (SH simulator traps) linked: lsys.c is missing a syscall")
    if not l1:   # the BRAM format / write-delete test is the L1 harness's only
        bad = sorted(s for s in L1_ONLY_SYMS if s in syms)
        need("l1_only", not bad, f"release LAUNCHER.BIN links the L1-only BRAM test code: {', '.join(bad)}")
    bad = sorted(s for s in POPUP_ONLY_SYMS if s in syms)
    need("popup_only", not bad, f"LAUNCHER.BIN links the save manager's Format: {', '.join(bad)}")
    bad = sorted(s for s in GONE_SYMS if s in syms)
    need("import_gone", not bad, f"LAUNCHER.BIN links the old import screen: {', '.join(bad)}")
    need("import_refusal", IMPORT_REFUSAL in body, "LAUNCHER.BIN does not refuse an older menu's OM_HO_IMPORT by name")
    check_vectab(syms, body)
    print("check_launcher: entry 0x200000, .hop >= 0x201000, hop 2 jsr / 0 jmp,bsrf,braf,bsr, branches in .hop, "
          "CCR purge between the jsr, SR masked, r4 = S_BOOT_NO_AUTOLOAD, 0 libc syscall members, heap >= 64 KB + 0x28000", flush=True)


VEC_N, VEC_STUB = 128, 8                              # menu/launcher/lvec.h


def check_vectab(syms: dict, body: bytes, base: int = 0x00200000) -> None:
    """VBR points at _om_vectab (menu/launcher/lvec.c)."""
    def need(ok, why):
        if not ok:
            raise SystemExit(f"check_vectab FAILED: {why}")
    tab, stubs, common = (syms.get(k) for k in ("_om_vectab", "_om_vec_stubs", "_om_vec_common"))
    need(None not in (tab, stubs, common), "missing _om_vectab / _om_vec_stubs / _om_vec_common")
    need(tab % 4 == 0 and stubs % 2 == 0, f"table {tab:#x} not 4-aligned (SH7604 sec. 4.8.2)")
    need(base <= tab and tab + 4 * VEC_N <= base + len(body), f"table {tab:#x} outside the body")
    for n in range(VEC_N):
        w = int.from_bytes(body[tab - base + 4 * n:tab - base + 4 * n + 4], "big")
        need(w == stubs + VEC_STUB * n, f"vector {n}: {w:#x} != stub {stubs + VEC_STUB * n:#x}")
        at = stubs + VEC_STUB * n
        ins = [int.from_bytes(body[at - base + 2 * i:at - base + 2 * i + 2], "big") for i in range(4)]
        disp = (common - (at + 4 + 4)) // 2         # bra at at+4: target = PC + 4 + 2*disp
        need(ins[0] == 0x2F06 and ins[1] == 0xE000 | n and ins[3] == 0x0009, f"stub {n} at {at:#x}: {ins}")
        need(ins[2] == 0xA000 | (disp & 0xFFF) and -2048 <= disp < 2048, f"stub {n}: bra does not reach common")
    print(f"check_vectab: {VEC_N} vectors at {tab:#x}, stubs {stubs:#x}..{stubs + VEC_STUB * VEC_N:#x}", flush=True)


IGR_STUB, IGR_STUB_END = 0x06002800, 0x06002D48      # menu/launcher/igr.h OM_IGR_STUB / _END
IGR_STAGE, IGR_STAGE_END = 0x06009700, 0x0600A000    # OM_IGR_STAGE (the hook's link address only) / _END
IGR_ERASE, IGR_ERASE_END = 0x06009FA0, 0x06009FC0    # igr.h OM_IGR_ERASE / _END: the eraser's home
IGR_HOOK_MAX = 0x110                                 # launcher.ld's ASSERT, omsat/igrfit.py HOOK
IGR_STUB_HW = ((0x25890000, 0x25890030), (0x25818000, 0x25818004), (0x25F80000, 0x25F80120),
               (0x25E7FFFE, 0x25E80000), (0x25B00400, 0x25B00402), (0x20100000, 0x20100080),
               (0x06002000, 0x06002001), (0x06001000, 0x0600100C), (0x3FFFF, 0x40000),
               (0x25D00004, 0x25D00006), (0x25FE0010, 0x25FE00A8), (0x20200000, 0x20200001),
               (0x2027F000, 0x2027F008), (0x00200000, 0x00200001), (0x06000000, 0x06000001))
IGR_NEVER = (0x25FE00B0, 0x05FE00B0)                 # SCU ASR0, the A-bus set register: the NetLink call's (any build)
IGR_HOOK_HW = ((0x0600026C, 0x06000270), (0x06002270, 0x06002274), (0x06000284, 0x06000288),
               (0x060003C0, 0x06000400))   # + SYS_EXECDMP's guard home (Astal; igrguard.c, HWF-80)
IGR_GUARD, IGR_GUARD_END, IGR_SEAL = 0x060003C0, 0x06000400, 0xFFFFFFA5   # igr.h OM_IGR_GUARD / _END / OM_IGR_SEAL


def igr_facts(disasm: str) -> dict:
    f = {"lits": [], "direct": [], "indirect": 0, "order": []}
    rows, pool = [], set()
    for line in disasm.splitlines():
        m = _DIS.match(line)
        if not m:
            continue
        op, args = m.group(2), m.group(3)
        rows.append((int(m.group(1), 16), op, args))
        if (lit := re.search(r"!\s*([0-9a-f]+)(?:\s*<[^>]*>)?\s*$", args)) and op in ("mov.l", "mov.w"):
            f["lits"].append(int(lit.group(1), 16))
            if t := re.match(r"([0-9a-f]+)", args):
                at = int(t.group(1), 16)
                pool.update((at, at + 2) if op == "mov.l" else (at,))
    for at, op, args in rows:
        if at in pool:
            continue
        if op in HOP_DIRECT:
            t = re.match(r"([0-9a-f]+)", args)
            f["direct"].append((op, int(t.group(1), 16) if t else -1))
        if op in ("bsrf", "braf"):
            f["indirect"] += 1
        if op in ("jsr", "jmp"):                    # check_cwx: the register-target calls, in order
            f["order"].append(op)
        elif op == "mov" and args.startswith("#17,"):
            f["order"].append("purge")               # CCR <- 0x11 (HWF-13)
    return f


def check_igr(syms: dict, stub: dict, hook: dict, l1: bool = False, erase: dict | None = None) -> None:
    def need(ok, why):
        if not ok:
            raise SystemExit(f"check_igr FAILED: {why}")
    s0, s1 = syms.get("___igr_stub_start"), syms.get("___igr_stub_end")
    h0, h1 = syms.get("___igr_hook_start"), syms.get("___igr_hook_end")
    need(None not in (s0, s1, h0, h1), "missing ___igr_* symbols")
    g0, g1 = syms.get("___igr_guard_start", IGR_GUARD), syms.get("___igr_guard_end", IGR_GUARD)
    need(s0 == IGR_STUB and s1 == IGR_STUB_END, f"stub {s0:#x}..{s1:#x} does not fill {IGR_STUB:#x}..{IGR_STUB_END:#x}")
    need(syms.get("___igr_code_end", s1 - 4) <= IGR_STUB_END - 4, "stub code runs into the seal word")
    need(syms.get("_om_igr_entry") == s0, "_om_igr_entry is not the stub home's first byte (the guard jumps there)")
    # (large IPs): the hook is staged per boot (om_igr_place), so it is position-free; its own link address
    # only names it.
    need(l1 or h1 - h0 <= IGR_HOOK_MAX, f"hook {h1 - h0:#x} B past {IGR_HOOK_MAX:#x} (omsat/igrfit.py HOOK)")
    for name in ("_om_igr_entry", "_om_igr_run"):
        need(s0 <= syms.get(name, 0) < s1, f"{name} not inside the stub")
    need(h0 <= syms.get("_om_igr_hook", 0) < h1, "_om_igr_hook not inside the hook section")

    def allowed(v, own, extra):
        if own[0] <= v < own[1] or s0 <= v < s1 or any(a <= v < b for a, b in extra):
            return True
        # anything that addresses BIOS ROM, LWRAM, HWRAM or the peripheral/register space (either cache alias) must be
        # on the lists above; other values are plain constants (poll counts, the '/' word)
        return not any(a <= v < b for a, b in ((0x10000, 0x80000), (0x00200000, 0x00300000), (0x06000000, 0x06100000),
                                              (0x20000000, 0x26100000)))
    # the hook loads no address inside itself (it runs wherever it is staged: mova reaches its data); it may name the
    # eraser's fixed home
    lit_own = [hex(v) for v in hook["lits"] if h0 <= v <= h1]          # its end too (the old ___igr_hook_end)
    need(not lit_own, f"hook loads addresses inside its own section {lit_own}: it must be position-free")
    for name, f, own, extra in (("stub", stub, (s0, s1), IGR_STUB_HW),
                                ("hook", hook, (h0, h1),
                                 IGR_HOOK_HW + ((IGR_ERASE, IGR_ERASE_END),)
                                 + (((0x06009FC8, 0x0600A000),) if l1 else ()))):   # l1sweep.h's table
        bad = [hex(v) for v in f["lits"] if not allowed(v, own, extra)]
        need(not bad, f"{name} loads addresses outside itself and the allowed list: {bad}")
        need(not any(v in IGR_NEVER for v in f["lits"]), f"{name} names the A-bus set register 0x25FE00B0")
        out = [(op, hex(t)) for op, t in f["direct"] if not own[0] <= t < own[1]]
        need(not out, f"{name} branches outside itself: {out}")
        need(f["indirect"] == 0, f"{name} uses bsrf/braf")
        need(f["lits"], f"{name}: no literal found (objdump format changed?)")
    if erase is not None:   # 0.2: the eraser (.igrerase) zeroes the window, then *(0x06000284): nothing else
        e0, e1 = syms.get("___igr_erase_start", IGR_ERASE), syms.get("___igr_erase_end", IGR_ERASE_END)
        bad = [hex(v) for v in erase["lits"] if v != 0x06000284]
        need(not bad, f"eraser loads anything but the BIOS read vector 0x06000284: {bad}")
        out = [(op, hex(t)) for op, t in erase["direct"] if not e0 <= t < e1]
        need(not out, f"eraser branches outside itself: {out}")
        need(erase["indirect"] == 0 and erase["lits"], "eraser: bsrf/braf, or no literal (objdump format changed?)")
    print(f"check_igr: stub {s0:#x}..{s1:#x} (code {syms.get('___igr_code_end', s1) - s0} B + seal), hook {h1 - h0} B "
          f"position-free, {len(stub['lits'])}+{len(hook['lits'])} literals and every branch inside", flush=True)


CWX_TAIL, CWX_TAIL_END = 0x002FF000, 0x002FFFF8   # menu/launcher/cwxplan.h OM_CWX_TAIL / _END: OM_WARM_MARK after it
CHK_MAX = 400                                     # menu/launcher/chkai.h OM_CHK_MAX: Kai's block, staged after the stub
CHK_GUARD = 76                                    # OM_CHK_GUARD: a JHL boot's cheat guard, staged after the block
CWX_HW = frozenset({0x06002000, 0x00200000, 0x06000290, 0x060002B0, 0x06000344, 0xFFFFFE92, 0x06002100, 0x0600026C,
                    0x06002270, 0x06000284})


def check_cwx(syms: dict, tail: dict) -> None:
    def need(ok, why):
        if not ok:
            raise SystemExit(f"check_cwx FAILED: {why}")
    t0, t1 = syms.get("___cwx_tail_start"), syms.get("___cwx_tail_end")
    s0, s1 = syms.get("___igr_stub_start"), syms.get("___igr_stub_end")
    need(None not in (t0, t1, s0, s1), "missing ___cwx_tail_* / ___igr_stub_* symbols")
    need(t0 == CWX_TAIL and t1 + (s1 - s0) + CHK_MAX <= CWX_TAIL_END,
         f"tail {t0:#x}..{t1:#x} + staged stub {s1 - s0} B + cheat block {CHK_MAX} B not inside "
         f"{CWX_TAIL:#x}..{CWX_TAIL_END:#x}")
    for name in ("_om_cwx_go", "_om_cwx_hook", "___cwx_cell", "___cwx_par", "___cwx_res", "___cwx_chk", "___cwx_ip"):
        need(t0 <= syms.get(name, 0) < t1, f"{name} not inside .cwxtail")
    need(syms.get("___cwx_chimg") == t1 + (s1 - s0), "the staged cheat block (___cwx_chimg) is not right after the stub")
    own = (t0, t1 + (s1 - s0) + 1)                    # the hook reads the staged images from ___cwx_img = tail end

    def addr_like(v):
        return any(a <= v < b for a, b in ((0x10000, 0x80000), (0x00200000, 0x00300000), (0x06000000, 0x06100000),
                                           (0x20000000, 0x26100000), (0xFFFFFE00, 0x100000000)))
    bad = [hex(v) for v in tail["lits"] if addr_like(v) and not own[0] <= v < own[1] and v not in CWX_HW]
    need(not bad, f"tail loads addresses outside itself and CWX_HW: {bad}")
    out = [(op, hex(t)) for op, t in tail["direct"] if not t0 <= t < t1]
    need(not out, f"tail branches outside itself: {out}")
    need(tail["indirect"] == 0, "tail uses bsrf/braf")
    need(tail["order"] == ["jsr", "purge", "jsr", "jmp"],
         f"tail transfers {tail['order']}, want jsr (SYS_CHGSCUIM), purge, jsr (IP), jmp (hook -> BIOS read)")
    for v, what in ((0x06002100, "the IP entry"), (0xFFFFFE92, "CCR"), (0x06002270, "the security cell")):
        need(v in tail["lits"], f"no {what} literal {v:#x} in the tail")
    print(f"check_cwx: tail {t0:#x}..{t1:#x} ({t1 - t0} B) + staged stub {s1 - s0} B = end {t1 + (s1 - s0):#x} "
          f"(<= {CWX_TAIL_END:#x}), {len(tail['lits'])} literals, order {tail['order']}", flush=True)


class _Sh2Stop(Exception):
    pass


def sh2_guard_run(code: bytes, base: int, mem: dict, steps: int = 200000) -> dict:
    r = [0] * 16
    st = {"sr": 0, "t": 0, "smpc": [], "pc": None, "why": ""}

    def rd(a, n):
        if base <= a and a + n <= base + len(code):
            return int.from_bytes(code[a - base:a - base + n], "big")
        if n == 4 and a in mem:
            return mem[a]
        if n == 2 and ("w", a) in mem:                        # a 16-bit register (the stub's entry: HIRQ)
            return mem[("w", a)]
        raise _Sh2Stop(f"read {a:#x}")

    def s8(v):
        return v - 0x100 if v & 0x80 else v

    def s12(v):
        return v - 0x1000 if v & 0x800 else v

    pc, slot = base, None
    try:
        for _ in range(steps):
            if not base <= pc < base + len(code):
                st["pc"], st["why"] = pc, "left the guard"
                return st
            op = rd(pc, 2)
            n, m, i8 = (op >> 8) & 15, (op >> 4) & 15, op & 0xFF
            nxt = pc + 2
            branch = op >> 8 in (0x89, 0x8B, 0x8D, 0x8F) or op >> 12 == 0xA or op & 0xF0FF == 0x402B
            if branch and slot is not None:
                raise _Sh2Stop(f"branch in a delay slot at {pc:#x}")
            if op >> 12 == 0xD:                                   # mov.l @(disp,PC),Rn
                r[n] = rd(((pc & ~3) + 4) + i8 * 4, 4)
            elif op >> 12 == 0x9:                                 # mov.w @(disp,PC),Rn
                w = rd(pc + 4 + i8 * 2, 2)
                r[n] = (w - 0x10000 if w & 0x8000 else w) & 0xFFFFFFFF
            elif op >> 12 == 0xE:                                 # mov #imm,Rn
                r[n] = s8(i8) & 0xFFFFFFFF
            elif op >> 12 == 0x7:                                 # add #imm,Rn
                r[n] = (r[n] + s8(i8)) & 0xFFFFFFFF
            elif op & 0xF00F == 0x6003:                           # mov Rm,Rn
                r[n] = r[m]
            elif op & 0xF00F == 0x300C:                           # add Rm,Rn
                r[n] = (r[n] + r[m]) & 0xFFFFFFFF
            elif op & 0xF00F == 0x6001:                           # mov.w @Rm,Rn
                w = rd(r[m], 2)
                r[n] = (w - 0x10000 if w & 0x8000 else w) & 0xFFFFFFFF
            elif op & 0xF00F == 0x2008:                           # tst Rm,Rn
                st["t"] = int(r[n] & r[m] == 0)
            elif op & 0xF00F == 0x6006:                           # mov.l @Rm+,Rn
                r[n] = rd(r[m], 4)
                if m != n:
                    r[m] = (r[m] + 4) & 0xFFFFFFFF
            elif op & 0xF00F == 0x2000:                           # mov.b Rm,@Rn
                if not 0x20100000 <= r[n] < 0x20100080:
                    raise _Sh2Stop(f"byte write outside the SMPC: {r[n]:#x}")
                st["smpc"].append((r[n], r[m] & 0xFF))
            elif op & 0xF0FF == 0x4010:                           # dt Rn
                if slot is None and rd(pc + 2, 2) == 0x8BFD:      # dt Rn; bf <the dt>: the delay loop
                    r[n], st["t"], nxt = 0, 1, pc + 4
                else:
                    r[n] = (r[n] - 1) & 0xFFFFFFFF
                    st["t"] = int(r[n] == 0)
            elif op & 0xF0FF == 0x4028:                           # shll16 Rn
                r[n] = (r[n] << 16) & 0xFFFFFFFF
            elif op >> 8 == 0x88:                                 # cmp/eq #imm,R0
                st["t"] = int(r[0] == (s8(i8) & 0xFFFFFFFF))
            elif op >> 8 == 0xCB:                                 # or #imm,R0
                r[0] |= i8
            elif op & 0xF0FF == 0x0002:                           # stc sr,Rn
                r[n] = st["sr"]
            elif op & 0xF0FF == 0x400E:                           # ldc Rm,sr
                st["sr"] = r[n] & 0x3F3
            elif op == 0x0009:                                    # nop
                pass
            elif branch:
                if op >> 12 == 0xA:                               # bra
                    tgt, delayed = pc + 4 + 2 * s12(op & 0xFFF), True
                elif op & 0xF0FF == 0x402B:                       # jmp @Rm
                    tgt, delayed = r[n], True
                else:                                             # bt / bf / bt.s / bf.s
                    take = st["t"] == (1 if op >> 8 in (0x89, 0x8D) else 0)
                    delayed = op >> 8 in (0x8D, 0x8F)
                    tgt = pc + 4 + 2 * s8(i8) if take else pc + 4
                    if not delayed:
                        tgt = tgt if take else pc + 2
                if delayed:
                    slot, pc = tgt, pc + 2
                    continue
                nxt = tgt
            else:
                raise _Sh2Stop(f"unknown opcode {op:#06x} at {pc:#x}")
            if slot is not None:
                nxt, slot = slot, None
            pc = nxt
        st["why"] = "step limit"
    except _Sh2Stop as e:
        st["why"] = str(e)
    return st


def check_igr_guard(syms: dict, code: bytes, text: str, hook_lits: list) -> None:
    """Astal (hardware 2026-11-23, 3c64908): the game GFS_Loads its title overlays to 0x06002000, over the stub, and
    A+B+C+Start froze because SYS_EXECDMP pointed straight into it. SYS_EXECDMP's guard (igrguard.c) sits at
    0x060003C0..0x06000400 (the BIOS copyright text, HWF-80), and the linked bytes are RUN on sh2_guard_run:
    - the stub home sealed (it sums to OM_IGR_SEAL): control leaves for 0x06002800 and nothing is written;
    - the home overwritten (synthetic overlay bytes), zeroed, or one long changed: control never leaves, interrupts
      are masked (SR I = 15), and SMPC SF = 1 then COMREG = 0x0D, repeated (SYSRES retried);
    - om_cwx_boot points 0x0600026C at the guard (CWX, armed or not) and the JHL hook loads its address."""
    def need(ok, why):
        if not ok:
            raise SystemExit(f"check_igr_guard FAILED: {why}")
    g0, g1 = syms.get("___igr_guard_start"), syms.get("___igr_guard_end")
    need(None not in (g0, g1), "missing ___igr_guard_* symbols (SYS_EXECDMP points straight at the stub)")
    need(g0 == IGR_GUARD and g0 < g1 <= IGR_GUARD_END,
         f"guard {g0:#x}..{g1:#x} not inside {IGR_GUARD:#x}..{IGR_GUARD_END:#x}")
    need(syms.get("_om_igr_guard") == g0, "_om_igr_guard is not the guard's first byte")
    need(len(code) == g1 - g0, f"guard bytes {len(code)} != section {g1 - g0}")
    longs = (IGR_STUB_END - IGR_STUB) // 4

    def home(vals):
        return {IGR_STUB + 4 * k: v & 0xFFFFFFFF for k, v in enumerate(vals)}
    img = [((k + 1) * 2654435761 ^ 0x2F06E000) & 0xFFFFFFFF for k in range(longs)]
    img[-1] = (IGR_SEAL - sum(img[:-1])) & 0xFFFFFFFF
    ok = sh2_guard_run(code, g0, home(img))
    need(ok["pc"] == IGR_STUB and not ok["smpc"],
         f"intact stub: the guard went to {ok['pc']} ({ok['why']}) and wrote {ok['smpc']}")
    bad_cases = {"overlay": [0x8B0B53E5 ^ (k * 0x9E3779B9) for k in range(longs)], "zeroed": [0] * longs,
                 "one long": img[:longs // 2] + [img[longs // 2] ^ 0x10000] + img[longs // 2 + 1:]}
    for what, vals in bad_cases.items():
        st = sh2_guard_run(code, g0, home(vals), steps=4000)
        w = st["smpc"]
        need(st["pc"] is None, f"{what}: the guard left for {st['pc'] or 0:#x} instead of resetting the console")
        need((st["sr"] >> 4) & 15 == 15, f"{what}: interrupts not masked before SYSRES (SR {st['sr']:#x})")
        need(len(w) >= 4 and w[:4] == [(0x20100063, 1), (0x2010001F, 0x0D)] * 2,
             f"{what}: no repeated SMPC SYSRES (SF = 1, COMREG = 0x0D): {w[:4]} ({st['why']})")
    boot = fn_blocks(text).get("_om_cwx_boot", [])
    lit = lambda v: any(op == "mov.l" and re.search(rf"!\s*{v:x}\b", a) for op, a in boot)
    need(lit(0x0600026C) and lit(g0), "om_cwx_boot does not point 0x0600026c at the guard")
    need(g0 in hook_lits, "the JHL hook does not load the guard's address")
    print(f"check_igr_guard: {g0:#x}..{g1:#x} ({g1 - g0} B) run: intact -> {IGR_STUB:#x}; overlay, zeroed, one long -> "
          f"SYSRES retried; CWX and JHL point SYS_EXECDMP at it", flush=True)


def check_igr_entry(syms: dict, body: bytes) -> None:
    def need(ok, why):
        if not ok:
            raise SystemExit(f"check_igr_entry FAILED: {why}")
    s0, s1, lma = syms.get("___igr_stub_start"), syms.get("___igr_stub_end"), syms.get("___igr_stub_lma")
    at = syms.get("_om_igr_bios_execdmp")
    need(None not in (s0, s1, lma, at) and s0 <= at < s1 - 4 and not (at - s0) % 4,
         "missing or misplaced _om_igr_bios_execdmp / ___igr_stub_* symbols")
    img = bytearray(body[lma - 0x00200000:lma - 0x00200000 + (s1 - s0)])
    need(len(img) == s1 - s0, "stub image not in the body")
    need(int.from_bytes(img[at - s0:at - s0 + 4], "big") == 0, "the linked image records a BIOS entry (must be 0)")
    bios = 0x0000186C                               # BIOS 1.01 (Mednafen sega_101.bin): 0x0600026C = 0x186C, ROM 0x11B6

    def run(rec, hirq):
        code = bytearray(img)
        code[at - s0:at - s0 + 4] = rec.to_bytes(4, "big")
        return sh2_guard_run(bytes(code), s0, {("w", 0x25890008): hirq}, steps=200)
    st = run(bios, 0x0021)
    need(st["pc"] == bios and not st["smpc"], f"lid exit: went to {st['pc']} ({st['why']}), not the BIOS's {bios:#x}")
    run_at = syms.get("_om_igr_run")
    for what, rec, hirq in (("A+B+C+Start", bios, 0x0001), ("CWX (not recorded)", 0, 0x0021)):
        st = run(rec, hirq)   # the entry jumps to om_igr_run (no rts there); the model stops at its first instruction
        need(st["pc"] is None and run_at is not None and st["why"].endswith(f" at {run_at:#x}"),
             f"{what}: the entry left for {st['pc']} or stopped elsewhere ({st['why']}), not om_igr_run's first byte")
    print(f"check_igr_entry: lid exit (DCHG) -> the recorded BIOS SYS_EXECDMP; A+B+C+Start or none recorded -> the "
          f"in-game reset", flush=True)


def check_chkai(syms: dict, body: bytes, kai_objs: dict, base: int = 0x00200000) -> None:
    from omsat import sh2kai

    def need(ok, why):
        if not ok:
            raise SystemExit(f"check_chkai FAILED: {why}")
    got = {}
    for sym, n, ref in (("_asm_cheat_bootstrap_ihr", 40, sh2kai.KAI_BOOT), ("_asm_cheatcodes_hdlr_ram", 96, sh2kai.KAI_HDLR)):
        a = syms.get(sym)
        need(a is not None and base <= a and a + n <= base + len(body), f"{sym} missing or outside the body")
        b = body[a - base:a - base + n]
        need(b == kai_objs.get(sym, b"")[:n], f"{sym}: linked bytes differ from the assembled verbatim source")
        need(b == ref, f"{sym}: linked bytes differ from sh2kai's pinned copy")
        got[sym] = b
    boot, hdlr = got["_asm_cheat_bootstrap_ihr"], got["_asm_cheatcodes_hdlr_ram"]
    o4, o0 = int.from_bytes(boot[12:14], "big"), int.from_bytes(boot[14:16], "big")
    need(o4 >> 8 == 0xD4 and 12 + 4 + 4 * (o4 & 0xFF) == sh2kai.BOOT_P_CFG, "the bootstrap's config literal is not +44")
    need(o0 >> 8 == 0xD0 and (14 & ~3) + 4 + 4 * (o0 & 0xFF) == sh2kai.BOOT_P_HDLR, "the handler literal is not +40")
    need(boot[sh2kai.BOOT_SLOT:sh2kai.BOOT_SLOT + 2] == bytes((0, 9)), "the displaced-instruction slot is not a nop at +32")
    place, master = 0x06002580, 0x06000914
    regs = [0x11111111 * i for i in range(15)]
    try:
        blk = sh2kai.config(place, 0x224B, [(0x06078A5C, 0x0080, 1), (0x06070001, 0x1263, 3)], boot=boot, hdlr=hdlr)
        cpu, m = sh2kai.run_trap(blk, place, master, 0xC305, {0x06078A5C: 0x0001, 0x06070000: 0}, regs=regs)
        ok16, ok8 = m.rd(0x06078A5C, 2) == 0x0080, m.rd(0x06070000, 2) == 0x0063
        want = list(regs)
        want[2] |= regs[4]
        back = cpu.pc == master + 2 and cpu.r[:15] == want and cpu.r[15] == 0x06002000
        blk = sh2kai.config(place, 0x224B, [(0x06070100, 0xBEEF, 1)], en=(0x06070000, 7), boot=boot, hdlr=hdlr)
        _, m1 = sh2kai.run_trap(blk, place, master, 0xC305, {0x06070000: 6, 0x06070100: 0})
        _, m2 = sh2kai.run_trap(blk, place, master, 0xC305, {0x06070000: 7, 0x06070100: 0})
        en = m1.rd(0x06070100, 2) == 0 and m2.rd(0x06070100, 2) == 0xBEEF
    except sh2kai.Stop as e:
        raise SystemExit(f"check_chkai FAILED: the linked bytes stopped on the SH-2 model: {e}")
    need(ok16 and ok8, "a 16-bit or 8-bit code did not land")
    need(en, "the enable code did not gate the codes")
    need(back, "the bootstrap did not return to the master's next instruction with the game's registers")
    print(f"check_chkai: Kai bootstrap {syms['_asm_cheat_bootstrap_ihr']:#x} (40 B) + handler "
          f"{syms['_asm_cheatcodes_hdlr_ram']:#x} (96 B) = the assembled sources; literals +40/+44, slot +32; "
          "SH-2 model: 16/8-bit codes, enable code, rte back", flush=True)


def check_igr_hook(syms: dict, body: bytes, base: int = 0x00200000) -> None:
    from omsat import sh2kai

    def need(ok, why):
        if not ok:
            raise SystemExit(f"check_igr_hook FAILED: {why}")
    names = ("___igr_hook_start", "___igr_hook_end", "___igr_stub_start", "___igr_stub_end", "___igr_guard_start",
             "___igr_guard_end", "___igr_lma", "___igr_stub_lma", "___igr_erase_start", "___igr_erase_end",
             "___igr_erase_lma", "_om_igr_hook", "___igr_data", "_om_igr_guard", "_om_igr_erase")
    need(all(n in syms for n in names), "missing " + ", ".join(n for n in names if n not in syms))
    h0, h1 = syms["___igr_hook_start"], syms["___igr_hook_end"]
    s0, s1 = syms["___igr_stub_start"], syms["___igr_stub_end"]
    g0, g1 = syms["___igr_guard_start"], syms["___igr_guard_end"]
    e0, e1 = syms["___igr_erase_start"], syms["___igr_erase_end"]
    need(e0 == IGR_ERASE and e1 <= IGR_ERASE_END and syms["_om_igr_erase"] == e0, "the eraser is not at OM_IGR_ERASE")
    hook = body[syms["___igr_lma"] - base:syms["___igr_lma"] - base + (h1 - h0)]
    erase = body[syms["___igr_erase_lma"] - base:syms["___igr_erase_lma"] - base + (e1 - e0)]
    img = bytearray(body[syms["___igr_stub_lma"] - base:syms["___igr_stub_lma"] - base + (s1 - s0) + (g1 - g0)])
    longs = lambda b: [int.from_bytes(b[i:i + 4], "big") for i in range(0, len(b), 4)]
    be = lambda vs: b"".join((v & 0xFFFFFFFF).to_bytes(4, "big") for v in vs)
    stub = longs(img[:s1 - s0])
    stub[-1] = (IGR_SEAL - sum(stub[:-1])) & 0xFFFFFFFF                    # om_igr_seal
    img[:s1 - s0] = be(stub)
    igr_sum = sum(longs(img)) & 0xFFFFFFFF
    place, master, read = 0x06002580, 0x06000914, 0x00001C90
    TRAPA, VEC = 0xC307, 0x06000000 + 4 * 7
    blk = sh2kai.config(place, 0x224B, [(0x06078A5C, 0x0080, 1)])
    grd = sh2kai.guard(place, sh2kai.block_sum(blk), master, 0x224B, len(blk) // 4)
    blk_sum = sum(longs(blk + grd)) & 0xFFFFFFFF                          # the staging's sum: block and guard
    D = syms["___igr_data"] - h0

    def run(win, igr_on, cheats, damaged=False, igr_damaged=False):
        """om_igr_w_arm's staging at `win`, then the hook from the security code's jsr"""
        stage = bytearray(hook)
        dat = [0] * 14                                                     # igr.c D_*
        off = len(hook)
        if igr_on:
            dat[1], dat[2], dat[3] = (igr_sum + (1 if igr_damaged else 0)) & 0xFFFFFFFF, 1, win + off
            stage += img
            off += len(img)
        if cheats:
            dat[4:11] = [place, len(blk), (blk_sum + (1 if damaged else 0)) & 0xFFFFFFFF, master, TRAPA, VEC,
                         sh2kai.GUARD_HOME]
            dat[11] = win + off
            stage += blk + grd
            off += len(blk) + len(grd)
        dat[12], dat[13], dat[0] = win, off // 4, win + (syms["_om_igr_hook"] - h0)
        stage[D:D + 56] = be(dat)
        need(win + len(stage) <= IGR_ERASE, f"window {win:#x}+{len(stage)} past the eraser")
        m = sh2kai.Mem()
        m.load(0x06000000, bytes(0x400))                                   # vectors, BIOS cells, the guard's home
        m.load(0x06000900, bytes(0x100))                                   # the dispatcher (the master)
        m.load(0x06001000, bytes(0x1000))                                  # a stack
        m.load(0x06002000, bytes(0x8000))                                  # the IP (zero where the window lies)
        m.load(0x46000910, bytes(0x10))                                    # the master line's associative purge
        m.load(win, bytes(stage))
        m.load(e0, erase)
        m.load(0x06000284, read.to_bytes(4, "big"))
        m.load(0x06002270, (win + D).to_bytes(4, "big"))                   # *(0x06002270) = the cell, D_CELL
        m.load(master, (0x224B).to_bytes(2, "big"))
        cpu = sh2kai.Cpu(m)
        regs = [0x11111111 * i for i in range(15)]
        cpu.r[:15] = list(regs)
        cpu.r[15] = 0x06001F00
        cpu.pc = m.rd(m.rd(0x06002270, 4), 4)                              # the security code's mov.l @r2,r2; jsr
        m.writes.clear()
        cpu.run(read, steps=40000)
        need(all(cpu.r[i] == regs[i] for i in (4, 5, 6, 7)) and cpu.r[15] == 0x06001F00,
             "r4-r7 or r15 not as the security code left them")
        need(m.rd(0x06002270, 4) == 0x06000284, "the security-code cell not put back")
        left = [hex(win + i) for i in range(len(stage)) if m.rd(win + i, 1)]
        need(not left, f"the window at {win:#x} not zero again before the BIOS read: {left[:4]}")
        need(bytes(m.rd(e0 + i, 1) for i in range(len(erase))) == erase, "the eraser wrote over itself")
        w = m.writes
        ok = ((win, win + len(stage)), (s0, s1), (g0, g1), (0x0600026C, 0x06000270), (0x06002270, 0x06002274),
              (place, place + len(blk)), (sh2kai.GUARD_HOME, sh2kai.GUARD_HOME + len(grd)), (VEC, VEC + 4),
              (master, master + 2), (0x46000910, 0x46000920), (0x06001E00, 0x06001F00))   # .. the hook's pushes
        stray = [hex(x[0]) for x in w if not any(a <= x[0] and x[0] + x[1] <= b for a, b in ok)]
        need(not stray, f"writes outside the window, the homes, the cells and the stack: {stray[:4]}")
        disp = [x for x in w if 0x06000900 <= x[0] < 0x06000A00]
        purge = [i for i, x in enumerate(w) if 0x40000000 <= x[0] < 0x48000000]
        if cheats and not damaged:
            blk_w = [i for i, x in enumerate(w) if place <= x[0] < place + len(blk)]
            grd_w = [i for i, x in enumerate(w) if sh2kai.GUARD_HOME <= x[0] < sh2kai.GUARD_HOME + len(grd)]
            vec_w = [i for i, x in enumerate(w) if x[0] == VEC and x[1] == 4]
            tr_w = [i for i, x in enumerate(w) if x[0] == master and x[1] == 2]
            need(blk_w and grd_w and vec_w and tr_w and max(blk_w) < min(grd_w) and max(grd_w) < vec_w[0] < tr_w[0],
                 "cheats: not block, guard, vector, then trapa")
            need(len(purge) == 1 and purge[0] > tr_w[0] and w[purge[0]][0] == 0x46000910,
                 "cheats: not one purge of the master's line, after the trapa")
            need([(x[0], x[1]) for x in disp] == [(master, 2)], "cheats: a write in the dispatcher besides the trapa")
        else:
            need(not disp and not purge, "no cheats armed, yet the dispatcher or a cache line was written")
        return m
    n_all = (h1 - h0) + len(img) + len(blk) + len(grd)
    try:
        for win in ((IGR_ERASE - n_all) & ~3, (0x06009010 - n_all) & ~3):   # past an IP's end; Grandia's zero run
            m = run(win, True, False)
            need(m.rd(0x0600026C, 4) == syms["_om_igr_guard"], "IGR on: SYS_EXECDMP is not the guard")
            need(m.rd(s0, 4) == stub[0] and m.rd(s1 - 4, 4) == stub[-1], "IGR on: the stub did not go home")
            need(m.rd(master, 2) == 0x224B and m.rd(VEC, 4) == 0, "cheats off: the master or vector 7 changed")
            m = run(win, False, True)
            need(m.rd(0x0600026C, 4) == 0 and m.rd(s0, 4) == 0 and m.rd(g0, 4) == 0,
                 "IGR off: the stub, the guard or SYS_EXECDMP was written")
            need(bytes(m.rd(place + i, 1) for i in range(len(blk))) == blk, "cheats on: the block did not go home")
            need(bytes(m.rd(sh2kai.GUARD_HOME + i, 1) for i in range(len(grd))) == grd,
                 "cheats on: the guard did not go home")
            need(m.rd(VEC, 4) == sh2kai.GUARD_HOME and m.rd(master, 2) == TRAPA and m.rd(0x06000014, 4) == 0,
                 "cheats on: vector 7 is not the guard, no trapa #7, or vector 5 written")
            m = run(win, True, True)
            need(m.rd(0x0600026C, 4) == syms["_om_igr_guard"] and m.rd(master, 2) == TRAPA, "both on: one is missing")
            m = run(win, True, True, damaged=True)
            need(m.rd(master, 2) == 0x224B and m.rd(VEC, 4) == 0, "a damaged block still armed the trapa")
            need(m.rd(0x0600026C, 4) == syms["_om_igr_guard"], "a damaged block disarmed the in-game reset")
            m = run(win, True, True, igr_damaged=True)
            need(m.rd(0x0600026C, 4) == 0, "a damaged in-game-reset staging still set SYS_EXECDMP")
            need(m.rd(VEC, 4) == sh2kai.GUARD_HOME and m.rd(master, 2) == TRAPA,
                 "a damaged IGR staging stopped the cheats")
    except sh2kai.Stop as e:
        raise SystemExit(f"check_igr_hook FAILED: the linked hook stopped on the SH-2 model: {e}")
    print(f"check_igr_hook: the linked hook on the SH-2 model at two windows (past an IP's end; inside its zero bytes) -- "
          f"IGR alone, cheats alone, both, a damaged block, a damaged IGR staging; block, vector, trapa, purge in that "
          f"order, no other dispatcher write; registers and the cell kept, the window zero again, ends in the BIOS read",
          flush=True)


def check_lorb(syms: dict, obj: Path) -> None:
    lo, hi = syms["___lui_start"], syms["___lui_end"]
    und = []
    for o in (obj, obj.with_name("src_uifont.o"), obj.with_name("src_om_fmt.o"), obj.with_name("launcher_lgap.o")):
        und += subprocess.run([PFX + "nm", "-u", str(o)], check=True, capture_output=True, text=True).stdout.split()
    und += [n for n in syms if n.startswith(("_om_uf_", "_om_crc32", "_om_lclock_"))]
    # uifont.c's om_face_get and om_flag_for name the .lui faces and flags; the page takes its faces from the VRAM stash
    und = [u for u in und if not u.startswith(("_om_face_", "_om_flags"))]
    own = [n for n, a in syms.items() if n.startswith("_om_orb_")]
    bad = [n for n in [u for u in und if u != "U"] + own if lo <= syms.get(n, 0) < hi]
    if bad or not own:
        raise SystemExit(f"check_lorb FAILED: in .lui (gone after step 9): {', '.join(bad) or 'no om_orb_ symbols'}")
    print(f"check_lorb: lorb.o, its callees and theirs outside .lui", flush=True)


LAUNCHER_OS = frozenset({"pgsrun.c", "pgsswap.c", "pgsops.c", "pgscheck.c", "pgsset.c", "pgsvers.c", "pgsstate.c",
                         "pgsbram.c", "pgscard.c", "pgsutil.c"})


IGR_TESTS = {"spin": 1, "sysres": 2, "neoff": 3}     # igrstub.c OM_IGR_TEST: the hardware ear tests, never shipped
RET_DIAGS = {"bios": 0, "warm": 1}                   # lmain.c OM_RET_WARM, with igr.h's stage colours: never shipped


def check_ret_diag(body: bytes, ret_diag: str | None) -> None:
    """The return's diagnostic kits name themselves on screen (lmain.c ret_screen); the shipped launcher has neither."""
    want = {None: (False, False), "bios": (True, False), "warm": (False, True)}[ret_diag]
    got = tuple(b"DIAGNOSTIC KIT: " + s in body for s in (b"BIOS BOOT", b"WARM ENTRY"))
    if got != want:
        raise SystemExit(f"check_ret_diag FAILED: kit {ret_diag}, screens (bios, warm) {got}, want {want}")
    print(f"check_ret_diag: {ret_diag + ' kit, NOT FOR RELEASE' if ret_diag else 'no diagnostic screen'}", flush=True)


def build_launcher(l1: bool = False, igr_test: str | None = None, ret_diag: str | None = None) -> Path:
    """LAUNCHER.BIN: SGL-free LWRAM program (spec §7.1)."""
    from omsat.lnchhdr import make_header
    _clean_sgl_headers()
    _fold_sgl_libs()
    out = LAUNCHER / ("out_l1" if l1 else f"out_igr_{igr_test}" if igr_test else
                      f"out_ret_{ret_diag}" if ret_diag else "out")
    _fresh(out)
    srcs = [*(p for p in sorted(LAUNCHER.glob("*.c")) if p.name not in POPUP_ENGINES), MSRC / "om_fmt.c", MSRC / "handoff.c", MSRC / "msgfmt.c", MSRC / "padgest.c",
            MSRC / "isodir.c", MSRC / "bupfile.c", MSRC / "sdwrite.c", MSRC / "pgsplan.c", MSRC / "gameid.c",
            MSRC / "frcgap.c", MSRC / "savegen.c", MSRC / "cheatpak.c", MSRC / "cheatrec.c", MSRC / "cheatvar.c",
            MSRC / "cheatarm.c", MSRC / "cheatfile.c",
            MSRC / "marquee.c",
            MSRC / "loadbg.c", MSRC / "bootanim.c", MSRC / "uifont.c", MSRC / "uifont_data.c", MSRC / "biglogo.c",
            MSRC / "logoblend.c", MSRC / "yield.c",
            SAT / "satiator.c", *sorted((LAUNCHER / "kai").glob("*.s"))]
    lflags = LCFLAGS + ["-DOM_CD_DIAG"] + (["-DOM_L1_HARNESS"] if l1 else [])   # cdblk.c's error-screen registers
    lflags += [f"-DOM_IGR_TEST={IGR_TESTS[igr_test]}"] if igr_test else []
    lflags += ["-DOM_IGR_STAGE_COLOURS=1", f"-DOM_RET_WARM={RET_DIAGS[ret_diag]}"] if ret_diag else []
    objs = _compile([s for s in srcs if s.name not in LAUNCHER_OS], out, lflags)
    objs += _compile([s for s in srcs if s.name in LAUNCHER_OS], out, lflags + ["-Os"])
    elf = out / "launcher.elf"

    def link(bss_base: int, probe: int) -> None:
        run([PFX + "gcc", "-m2", "-nostartfiles", "-T", LAUNCHER / "launcher.ld", f"-Wl,-Map,{out / 'launcher.map'}",
             f"-Wl,--defsym=__bss_base={bss_base:#x}", f"-Wl,--defsym=__ld_probe={probe}",
             *objs, SGL_LIB_FOLDED / "SEGA_SYS.A", SGL_LIB_FOLDED / "LIBCD.A", "-lc", "-lgcc", "-o", elf])
    # .bss goes at the top of LWRAM, under the stack (launcher.ld): link once to measure it, then for real
    link(0x00400000, 1)
    s0 = nm_symbols(elf)
    link((0x0027B000 - (s0["__bss_end"] - s0["__bss_start"])) & ~0xF, 0)
    hop = subprocess.run([PFX + "objdump", "-d", "-j", ".hop", str(elf)], check=True, capture_output=True, text=True).stdout
    (out / "hop.dis").write_text(hop)
    libc_sys = len(set(re.findall(r"libc\.a\(lib_a-syscalls\.o\)", (out / "launcher.map").read_text())))
    run([PFX + "objcopy", "-O", "binary", elf, out / "body.bin"])
    body = (out / "body.bin").read_bytes()
    check_launcher(nm_symbols(elf), hop_facts(hop), body, libc_sys=libc_sys, l1=l1)
    end = nm_symbols(elf).get("___lnch_body_end")
    if end is None or end - 0x00200000 != len(body):    # igr.c om_igr_ret_patch: the size the in-game reset reads back
        raise SystemExit(f"___lnch_body_end {end} is not the body's end ({0x00200000 + len(body):#x})")
    igr = {sec: subprocess.run([PFX + "objdump", "-d", "-j", sec, str(elf)], check=True, capture_output=True,
                               text=True).stdout for sec in (".igrstub", ".igrhook", ".igrerase")}
    (out / "igr.dis").write_text(igr[".igrstub"] + igr[".igrhook"] + igr[".igrerase"])
    check_igr(nm_symbols(elf), igr_facts(igr[".igrstub"]), igr_facts(igr[".igrhook"]), l1=l1,
              erase=igr_facts(igr[".igrerase"]))
    cwx = subprocess.run([PFX + "objdump", "-d", "-j", ".cwxtail", str(elf)], check=True, capture_output=True,
                         text=True).stdout
    (out / "cwx.dis").write_text(cwx)
    check_cwx(nm_symbols(elf), igr_facts(cwx))
    text = subprocess.run([PFX + "objdump", "-d", "-j", ".text", str(elf)], check=True, capture_output=True,
                          text=True).stdout
    syms = nm_symbols(elf)
    g_off = syms.get("___igr_guard_lma", 0x00200000) - 0x00200000
    g_len = syms.get("___igr_guard_end", 0) - syms.get("___igr_guard_start", 0)
    check_igr_guard(syms, body[g_off:g_off + max(g_len, 0)], text, igr_facts(igr[".igrhook"])["lits"])
    check_igr_entry(syms, body)
    check_launcher_sshoff(text)
    kai = {}
    for s_, sym in (("cheat_bootstrap_ihr", "_asm_cheat_bootstrap_ihr"), ("cheat_codes_hdlr_ram", "_asm_cheatcodes_hdlr_ram")):
        o = out / f"kai_alone_{s_}.o"
        run([PFX + "as", LAUNCHER / "kai" / f"{s_}.s", "-o", o])
        run([PFX + "objcopy", "-O", "binary", "-j", ".text", o, out / f"kai_alone_{s_}.bin"])
        kai[sym] = (out / f"kai_alone_{s_}.bin").read_bytes()
    check_chkai(syms, body, kai)
    check_igr_hook(syms, body)
    check_lorb(syms, out / "launcher_lorb.o")
    check_ret_diag(body, ret_diag)
    (out / "LAUNCHER.BIN").write_bytes(make_header(body) + body)
    heap = syms["__heap_end"] - syms["__heap_start"]
    print(f"LAUNCHER.BIN: body {len(body)} B, file {len(body) + 0x1000} B, .lui {syms['___lui_end'] - syms['___lui_start']} B "
          f"(HWRAM), heap {heap} B = floor + {heap - 0x38000} B", flush=True)
    return out / "LAUNCHER.BIN"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("spike", nargs="?")
    ap.add_argument("--tracks")
    ap.add_argument("--app", action="store_true")
    ap.add_argument("--app-fake", action="store_true")
    ap.add_argument("--launcher", action="store_true")
    ap.add_argument("--igr-test", choices=sorted(IGR_TESTS),
                    help="with --launcher: the in-game reset stops after the emulation ends and spins, or issues SYSRES or "
                         "NEOFF alone (menu/launcher/out_igr_<name>); hardware ear tests only")
    ap.add_argument("--ret-diag", choices=sorted(RET_DIAGS),
                    help="with --launcher: the in-game reset's return names its stage by colour and its launcher steps in "
                         "text, through the BIOS boot or the warm entry (menu/launcher/out_ret_<name>); diagnosis only")
    ap.add_argument("--sdtest", action="store_true",
                    help="M6 Task 21: with --app/--app-fake, the H2 test disc with the diagnostics SD stress page")
    ap.add_argument("--no-biglogo", action="store_true",
                    help="M6 C2 mutation: a menu disc without BIGLOGO.BIN (the interstitial's logo stays blank, named)")
    a = ap.parse_args()
    if a.app:
        print("built", build_app(no_biglogo=a.no_biglogo, sdtest=a.sdtest))
    elif a.app_fake:
        print("built", build_app(fake=True, no_biglogo=a.no_biglogo, sdtest=a.sdtest))
    elif a.launcher:
        print("built", build_launcher(igr_test=a.igr_test, ret_diag=a.ret_diag))
    elif a.spike:
        print("built", build(Path(a.spike).resolve(), Path(a.tracks).resolve() if a.tracks else None))
    else:
        ap.error("give a spike directory, --app or --launcher")
    return 0


if __name__ == "__main__":
    sys.exit(main())
