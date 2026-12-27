#!/usr/bin/env python3
"""Build Elevator Action Returns (Japan) as an online disc with the lockstep hook (2 players).

  mkelev.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBELEV] [--plain]

AAAAAAAA.BIN, the program, is changed in place (LITS, UNLOCK) and grows by its cleared variables and the hook; it moves behind the
last file. The game's IP jumps through hook_boot: ELEVIP.BIN on the online disc, whose root lists the retail files too, as the game
finds them there. --plain: the stock layout with the game's own IP (rig probes). Never writes to SRC."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
import onlinesave  # noqa: E402
from disclayout import (IP_FIRST_READ, LOADER_ADDR, Disc, finish, md5, parse_args, patch_lits, print_lits,  # noqa: E402
                        put32, symbols, u32)

T1_MD5 = "b3ef66f9cbc8b007560c4a5d11c69aed"
EXE_BASE, EXE_SIZE, HOOK_BASE = 0x06004000, 969937, 0x060F1200
GAME_FILE, GAME_DIR, INFO_DIR, IP_FILE = "AAAAAAAA.BIN", "ELEVATOR", "ELEVINFO", "ELEVIP.BIN"
GAME_ID, TITLE = 0x454C4556, "ELEVATOR ACTION RETURNS"
IP_SIZE, IP_SIZE_FIELD, IP_STOCK, IP_JUMP_LIT = 0x2000, 0xE0, 0x1800, 0xF78
LITS = ((0x06050F98, 0x0606F850, "_hook_pads"), (0x0600416C, 0x060082A0, "_hook_vblank"), (0x06004188, 0x0600841C, "_hook_vsync"),
        (0x06007BC0, 0x060504CC, "_hook_open"), (0x060045F4, 0x060506B2, "_hook_stop"), (0x06004734, 0x060506B2, "_hook_stop"),
        (0x060044A4, 0x06050718, "_hook_save_read"), (0x060044AC, 0x060507B0, "_hook_save_write"),
        (0x0600731C, 0x060507B0, "_hook_save_write")) + tuple(
    (a, 0x06000354, "_hook_bup_tbl") for a in (0x0605091C, 0x06050A2C, 0x06050B6C, 0x06050CFC)) + tuple(
    (a, 0x06000358, "_hook_bup_init_ptr") for a in (0x060507D8, 0x060508AC))
# What hook_boot changes in a session: who asks for a read, for a seek, the yield while it seeks, the console's own stereo
SESSION = tuple((a, 0x0609EAB5) for a in (0x06004A4C, 0x06004EB8, 0x06017704, 0x06018280, 0x06018F00, 0x060192C8, 0x06029408)) + tuple(
    (a, 0x060C98FC) for a in (0x06027928, 0x06028DA0, 0x06028DEC)) + tuple(
    (a, 0x06008CBC) for a in (0x0602792C, 0x06028D9C, 0x06028DE8)) + ((0x06050E74, 0x0609FD14), )
# 0609FD12: the first Elevator Action is on the title, as after the ending (the game saves it). 0609FD11: SUB WEAPON and GRENADE
# STOCK are in OPTION, as after the code for them (never saved). 060C5FE4: the same in the first game's own OPTION, three lines
UNLOCK = ((0x0609FD11 - EXE_BASE, b"\0\0", b"\1\1"), (0x060C5FE4 - EXE_BASE, b"\0", b"\1"))
SAVE = (0x0609EAB8, b"ELEVATOR_AC", b"ELEVATOR_ON")


def change(exe, sym):
    if len(exe) != EXE_SIZE or any(u32(exe, a - EXE_BASE) != v for a, v in SESSION):
        raise SystemExit("AAAAAAAA.BIN is not the one this patch was written for")
    patch_lits(exe, EXE_BASE, LITS, sym)
    onlinesave.poke(exe, UNLOCK)
    onlinesave.rename(exe, SAVE[0] - EXE_BASE, SAVE[1], SAVE[2])


def main():
    a = parse_args(HERE / "build" / "hook.bin", "SBELEV", "AAAAAAAA.BIN first, the game's IP")
    disc = Disc(a.cue)
    if md5(disc.t1.data) != T1_MD5:
        raise SystemExit("Track 01 is not the Japanese one this patch was written for")
    disc.check_ecc(16)
    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    if len(hook) != sym["_hook_end"] - HOOK_BASE or sym["_hook_start"] != HOOK_BASE:
        raise SystemExit("the hook is not the size expected")
    rec, exe = disc.file(GAME_FILE)
    change(exe, sym)
    exe = exe.ljust(HOOK_BASE - EXE_BASE, b"\0") + hook
    sysip = disc.ip(IP_SIZE)
    if u32(sysip, IP_JUMP_LIT) != EXE_BASE or u32(sysip, IP_FIRST_READ) != EXE_BASE or any(sysip[IP_STOCK:]):
        raise SystemExit("the IP's first read or jump is not where this patch was written for")
    ip = bytearray(sysip)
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
