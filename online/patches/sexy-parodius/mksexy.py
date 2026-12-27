#!/usr/bin/env python3
"""Build Sexy Parodius (Japan) as an online disc with the lockstep hook (2 players).

  mksexy.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBSEXY] [--plain]

A.BIN, the program, is changed in place (LITS) and grows by its cleared variables and the hook; it moves behind the last file.
The game's IP jumps through hook_boot at its end: SEXYIP.BIN on the online disc, whose root lists the retail files too, as the
game finds them there. --plain: the stock layout with the game's own IP (rig probes). Never writes to SRC."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
import onlinesave  # noqa: E402
from disclayout import (IP_FIRST_READ, LOADER_ADDR, USER, Disc, finish, md5, parse_args, patch_lits, print_lits,  # noqa: E402
                        put32, rewrite_file, symbols, u32)

T1_MD5 = "84dca55d9d6d3ce5a0e9855aa2d4fc96"
EXE_BASE, EXE_SIZE, HOOK_BASE = 0x06004000, 672884, 0x060CE000
GAME_FILE, GAME_DIR, INFO_DIR, IP_FILE = "A.BIN", "SEXY", "SEXYINFO", "SEXYIP.BIN"
GAME_ID, TITLE = 0x53455859, "SEXY PARODIUS"
IP_SIZE, IP_SIZE_FIELD, IP_STOCK, IP_JUMP_LIT = 0x2000, 0xE0, 0x1800, 0xFD4
LITS = ((0x0601E068, 0x0606E328, "_hook_pads"), (0x060217CC, 0x06021800, "_hook_vblank"), (0x0602406C, 0x06025F88, "_hook_bank"),
        (0x0601D7F8, 0x06021850, "_hook_drawn")) + tuple(
    (a, 0x0601EA9C, "_hook_request") for a in (0x0601CD84, 0x0605FDE8, 0x06062434)) + tuple(
    (a, 0x06000354, "_hook_bup_tbl") for a in (0x0601E24C, 0x0601E424, 0x0601E4A8, 0x0601E570, 0x0601E630)) + tuple(
    (a, 0x06000358, "_hook_bup_init_ptr") for a in (0x0601E244, 0x0601E41C, 0x0601E564, 0x0601E624))
SESSION = ((0x0600942C, 0x06082DE8), (0x0600947C, 0x06082DE8), (0x06009600, 0x06082DE8), (0x0600ACCC, 0x06082DE8),
           (0x060281E8, 0x06082DE8), (0x06028F84, 0x06082DE8), (0x060220CC, 0x0607F888), (0x060214B4, 0x060CCCF0))
SESSION_W = (0x0600C480, 0x06028F6C, 0x0605FF94, 0x06062392)       # what hook_boot changes in a session: long, or the word 52B0
# A fresh save's +0xB (060B11F6): 3, SPECIAL is on the title and all of it is open, as after the special stage
UNLOCK = ((0x060212A8 - EXE_BASE, bytes.fromhex("6183710b2120"), bytes.fromhex("7109e3032130")), )
SAVE = (0x0601E164, b"SEXY_PARO__", b"SEXYPARO_ON")


def main():
    a = parse_args(HERE / "build" / "hook.bin", "SBSEXY", "A.BIN first, the game's IP")
    disc = Disc(a.cue)
    if md5(disc.t1.data) != T1_MD5:
        raise SystemExit("Track 01 is not the Japanese one this patch was written for")
    disc.check_ecc(16)
    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    rec, exe = disc.file(GAME_FILE)
    if len(exe) != EXE_SIZE or len(hook) != sym["_hook_end"] - HOOK_BASE or sym["_hook_start"] != HOOK_BASE:
        raise SystemExit("A.BIN or the hook is not the size expected")
    patch_lits(exe, EXE_BASE, LITS, sym)
    if any(u32(exe, a - EXE_BASE) != v for a, v in SESSION) or any(exe[a - EXE_BASE:][:2] != b"\x52\xb0" for a in SESSION_W):
        raise SystemExit("A.BIN is not the one hook_boot was written for")
    onlinesave.poke(exe, UNLOCK)
    onlinesave.rename(exe, SAVE[0] - EXE_BASE, SAVE[1], SAVE[2])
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
