#!/usr/bin/env python3
"""Build Super Puzzle Fighter II Turbo (USA) as an online disc with the lockstep hook (2 players).

  mkspf.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBPUZZ] [--plain]

1STREAD.PRG, the program, is changed in place (LITS) and grows by the hook; it moves behind the last file. The game's IP jumps
through hook_boot at its end: SPFIP.BIN on the online disc, whose root lists the retail files too, as the game finds them there.
--plain: the stock layout with the game's own IP (rig probes). Never writes to SRC."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
import onlinesave  # noqa: E402
from disclayout import (IP_FIRST_READ, LOADER_ADDR, USER, Disc, finish, md5, parse_args, patch_lits, print_lits,  # noqa: E402
                        put32, rewrite_file, symbols, u32)

T1_MD5 = "b1e230ce20706615af0f1edaf2291345"
EXE_BASE, EXE_SIZE, HOOK_BASE = 0x06010000, 451668, 0x0607E460
GAME_FILE, GAME_DIR, INFO_DIR, IP_FILE = "1STREAD.PRG", "SPF", "SPFINFO", "SPFIP.BIN"
GAME_ID, TITLE = 0x00535046, "SUPER PUZZLE FIGHTER II"
IP_SIZE, IP_SIZE_FIELD, IP_STOCK, IP_JUMP_LIT = 0x2000, 0xE0, 0x1800, 0xF78
# The two picture buffers leave 0x06002000: Aether's return code is there
LITS = ((0x060104EC, 0x060431C4, "_hook_pads"), (0x060107E4, 0x0601122C, "_hook_vblank"), (0x0601D2AC, 0x06005000, "_buffer_2")) + tuple(
    (a, 0x06002000, "_buffer_1") for a in (0x0601D1F0, 0x0601D2C4, 0x0601D81C, 0x0601D9A4, 0x0601DD04, 0x0601DEB0)) + tuple(
    (a, 0x0601B3B4, "_hook_music") for a in (0x0602DD5C, 0x0602F5C4, 0x060323C4, 0x0603F578))

MAIN_FILE, MAIN_BASE = "PZL_L.X", 0x00220000        # the menus and the save, loaded to low RAM
MAIN_LITS = tuple((a, 0x06000354, "_hook_bup_tbl") for a in (0x002207AC, 0x00220968, 0x00221994, 0x00221A40, 0x00221AE0)) + tuple(
    (a, 0x06000358, "_hook_bup_init_ptr") for a in (0x00220624, 0x00220958)) + tuple(       # the BIOS's save library and its work
    (a, 0x06002000, "_buffer_1") for a in (0x00220630, 0x00220964)) + tuple(
    (a, 0x06006000, "_save_work") for a in (0x0022062C, 0x00220960))
SAVE = (0x0023668C, b"PZL_F_TURBO", b"PZL_F_ON_01")


def main():
    a = parse_args(HERE / "build" / "hook.bin", "SBPUZZ", "1STREAD.PRG first, the game's IP")
    disc = Disc(a.cue)
    if md5(disc.t1.data) != T1_MD5:
        raise SystemExit("Track 01 is not the USA one this patch was written for")
    disc.check_ecc(16)
    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    rec, exe = disc.file(GAME_FILE)
    if len(exe) != EXE_SIZE or len(hook) != sym["_hook_end"] - HOOK_BASE or sym["_hook_start"] != HOOK_BASE:
        raise SystemExit("1STREAD.PRG or the hook is not the size expected")
    patch_lits(exe, EXE_BASE, LITS, sym)
    main_rec, main_file = disc.file(MAIN_FILE)
    patch_lits(main_file, MAIN_BASE, MAIN_LITS, sym)
    onlinesave.rename(main_file, SAVE[0] - MAIN_BASE, SAVE[1], SAVE[2])
    rewrite_file(disc.t1, main_rec, main_file)
    exe = exe.ljust(HOOK_BASE - EXE_BASE, b"\0") + hook
    sysip = disc.ip(IP_SIZE)
    if u32(sysip, IP_JUMP_LIT) != EXE_BASE or u32(sysip, IP_FIRST_READ) != EXE_BASE:
        raise SystemExit("the IP's first read or jump is not where this patch was written for")
    ip = bytearray(sysip[:IP_STOCK]).ljust(IP_SIZE, b"\0")
    put32(ip, IP_SIZE_FIELD, IP_SIZE)
    put32(ip, IP_JUMP_LIT, sym["_hook_boot"])
    stock = disc.names()
    disc.cut()
    disc.set_extent(rec, disc.append(exe), len(exe))
    if a.plain:
        disc.write_ip(ip)
        disc.close()
        cue = disc.write(a.outdir, a.name)
    else:
        put32(sysip, IP_FIRST_READ, LOADER_ADDR)
        put32(sysip, IP_JUMP_LIT, LOADER_ADDR)
        disc.write_ip(sysip)
        blobs = front.blobs(a)
        disc.lay_out(blobs, GAME_DIR, INFO_DIR, IP_FILE, bytes(ip), GAME_ID, TITLE, new_tables=True,
                     order=lambda ours, stock: ["0"] + ours + stock)
        cue = disc.write(a.outdir, a.name)
        check = finish(a, cue, blobs, IP_FILE, bytes(ip), GAME_DIR, GAME_FILE)
        assert check.names()[-len(stock):] == stock and check.file(GAME_FILE)[1] == exe, "verify failed (the root)"
    print_lits(GAME_FILE, LITS, sym)
    print("wrote        %s" % cue)
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
