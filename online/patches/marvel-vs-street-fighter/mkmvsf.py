#!/usr/bin/env python3
"""Build Marvel Super Heroes vs. Street Fighter (Japan) as an online disc with the lockstep hook (2 players).

  mkmvsf.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBMSHV] [--plain]

Three files change in place: 00LOAD.BIN gets the boot part behind it, in its last sector, SYS.BIN the rest in zeros of its own, and both
SYS.BIN and MM.BIN name it in place of the game's routines (LITS). The game's IP jumps to hook_boot.
--plain: the stock layout with the game's own IP (rig probes). Never writes to SRC."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
import onlinesave  # noqa: E402
from disclayout import (IP_FIRST_READ, LOADER_ADDR, Disc, finish, md5, parse_args, patch_lits, print_lits, put32,  # noqa: E402
                        rewrite_file, split_hook, symbols, u32)

T1_MD5 = "c3a959c587efa936c6f7d3e8fb77d1c5"
FIRST_FILE, FIRST_BASE, FIRST_SIZE = "00LOAD.BIN", 0x060F0000, 39296
SYS_FILE, SYS_BASE, SYS_SIZE = "SYS.BIN", 0x06002000, 61536
MAIN_FILE, MAIN_BASE, MAIN_SIZE = "MM.BIN", 0x06018B00, 848396
GAME_DIR, INFO_DIR, IP_FILE = "MVSF", "MVSFINFO", "MVSFIP.BIN"
GAME_ID, TITLE = 0x004D5653, "MARVEL VS STREET FIGHTER"
IP_SIZE, IP_SIZE_FIELD, IP_STOCK, IP_JUMP_LIT = 0x2000, 0xE0, 0x1800, 0xEB0
SYS_LITS = ((0x060020DC, 0x0600BD68, "_hook_main"), (0x0600BFA0, 0x0600C1C4, "_hook_vblank_out"),
            (0x0600C9F8, 0x0601A474, "_hook_pads"), (0x0600C990, 0x06010516, "_hook_movie_"),
            (0x0600BA9C, 0x06000354, "_hook_bup_tbl"), (0x0600BC44, 0x06000354, "_hook_bup_tbl"),
            (0x0600BA84, 0x06000358, "_hook_bup_init_ptr"))
MAIN_LITS = tuple((a, 0x0603FB14, "_hook_loaded") for a in (0x0604E98C, 0x06071A20, 0x0607285C, 0x060784AC, 0x060798FC, 0x06079E28,
                                                            0x0607A604)) + (
    (0x0603F960, 0x0603DB30, "_hook_request"),) + tuple((a, 0x0600E1F0, "_hook_voice") for a in (0x06071930, 0x06072738, 0x0607A2B8))
SAVE_NAME = 0x0601A38C


def main():
    a = parse_args(HERE / "build" / "hook.bin", "SBMSHV", "00LOAD.BIN first, the game's IP")
    disc = Disc(a.cue)
    if md5(disc.t1.data) != T1_MD5:
        raise SystemExit("Track 01 is not the Japanese one this patch was written for")
    disc.check_ecc(16)
    sym = symbols(Path(a.hook).with_suffix(".sym"))
    boot, rest = split_hook(Path(a.hook).read_bytes(), sym)
    (first_rec, first), (sys_rec, sysbin), (main_rec, main_bin) = (disc.file(n) for n in (FIRST_FILE, SYS_FILE, MAIN_FILE))
    at = sym["_text2"] - SYS_BASE
    if (len(first), len(sysbin), len(main_bin)) != (FIRST_SIZE, SYS_SIZE, MAIN_SIZE) or any(sysbin[at:at + len(rest)]) or \
            sym["_hook_start"] != FIRST_BASE + FIRST_SIZE:
        raise SystemExit("the game's programs or the hook are not the ones expected")
    patch_lits(sysbin, SYS_BASE, SYS_LITS, sym)
    patch_lits(main_bin, MAIN_BASE, MAIN_LITS, sym)
    sysbin[at:at + len(rest)] = rest
    onlinesave.rename(main_bin, SAVE_NAME - MAIN_BASE, b"MSH_VS_SF__", b"MSH_VS_ON__")
    first += boot
    for rec, data in ((first_rec, first), (sys_rec, sysbin), (main_rec, main_bin)):
        rewrite_file(disc.t1, rec, data)
    sysip = disc.ip(IP_SIZE)
    if u32(sysip, IP_JUMP_LIT) != FIRST_BASE or u32(sysip, IP_FIRST_READ) != FIRST_BASE:
        raise SystemExit("the IP's first read or jump is not where this patch was written for")
    ip = bytearray(sysip[:IP_STOCK]).ljust(IP_SIZE, b"\0")
    put32(ip, IP_SIZE_FIELD, IP_SIZE)
    put32(ip, IP_JUMP_LIT, sym["_hook_boot"])
    disc.cut()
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
        check = finish(a, cue, blobs, IP_FILE, bytes(ip), GAME_DIR, FIRST_FILE)
        assert check.file(SYS_FILE, GAME_DIR)[1] == sysbin and check.file(MAIN_FILE, GAME_DIR)[1] == main_bin, "verify failed"
    print("hook         %d bytes at %08X, %d at %08X" % (len(boot), sym["_hook_start"], len(rest), sym["_text2"]))
    print_lits(SYS_FILE, SYS_LITS, sym)
    print_lits(MAIN_FILE, MAIN_LITS, sym)
    print("wrote        %s" % cue)
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
