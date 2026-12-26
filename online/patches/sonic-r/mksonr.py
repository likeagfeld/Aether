#!/usr/bin/env python3
"""Build Sonic R (USA, Brazil) as an online disc with the lockstep hook (2 players).

  mksonr.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBSONR] [--plain]

0.BIN, the whole game, is changed in place (LITS, the end of its loops) and grows by the hook's .text2, which hook_boot
copies into place. The game's IP grows to 0x2000 bytes with the rest of the hook in its tail and its last jump through
hook_boot. --plain: 0.BIN as it stands, the IP with the hook as the system IP (rig probes). Never writes to SRC."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402,F401
from disclayout import (IP_FIRST_READ, USER, Disc, md5, parse_args, patch_lits, print_lits, put32, put_hook,  # noqa: E402
                        rewrite_file, sectors, symbols, u32)

T1_MD5 = "8874c43a33afb9e6799b531a387c02f2"
EXE_BASE, EXE_END, IP_BASE, HOOK_BASE = 0x06004000, 0x0603C898, 0x06002000, 0x06003480
GAME_FILE = "0.BIN"
IP_SIZE, IP_SIZE_FIELD, IP_JUMP_LIT = 0x2000, 0xE0, 0xFE0
LOOP, LOOP_STOCK = 0x060184E4, bytes.fromhex("2fe64f22")
JUMP = bytes.fromhex("d001402b00090009")        # mov.l @(4,pc),r0; jmp @r0; nop; nop; .long
LITS = tuple((a, 0x0601E728, "_hook_pads") for a in (0x0601ED5C, 0x0601EE40, 0x0601EE80, 0x0601EEC0)) + tuple(
    (a, 0x06000354, "_hook_bup_tbl") for a in (0x060363BC, 0x06036464)) + (
    (0x06036180, 0x06000358, "_hook_bup_init_ptr"),)


def main():
    a = parse_args(HERE / "build" / "hook.bin", "SBSONR", "0.BIN first, the hook in the system IP")
    disc = Disc(a.cue)
    if md5(disc.t1.data) != T1_MD5:
        raise SystemExit("Track 01 is not the USA, Brazil one this patch was written for")
    disc.check_ecc(16)
    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    n = sym["_hook_end"] - HOOK_BASE
    tail, text2 = hook[:n], hook[n:]
    rec, exe = disc.file(GAME_FILE)
    if len(exe) != EXE_END - EXE_BASE or len(text2) != sym["_text2_end"] - sym["_text2"]:
        raise SystemExit("0.BIN or .text2 is not the size expected")
    patch_lits(exe, EXE_BASE, LITS, sym)
    at = LOOP - EXE_BASE
    if exe[at:at + 4] != LOOP_STOCK:
        raise SystemExit("%08X is not the stock code" % LOOP)
    exe[at:at + 12] = JUMP + sym["_hook_loop"].to_bytes(4, "big")
    exe += text2
    ip = disc.ip(IP_SIZE)
    if u32(ip, IP_JUMP_LIT) != EXE_BASE or u32(ip, IP_FIRST_READ) != EXE_BASE:
        raise SystemExit("the IP's first read or jump is not where this patch was written for")
    put_hook(ip, HOOK_BASE - IP_BASE, tail)
    put32(ip, IP_JUMP_LIT, sym["_hook_boot"])
    put32(ip, IP_SIZE_FIELD, IP_SIZE)
    if not a.plain:
        raise SystemExit("only --plain so far")
    if sectors(len(exe)) > 142 - rec[2]:        # IP.BIN is the next file
        raise SystemExit("0.BIN with .text2 runs into the next file")
    disc.write_ip(ip)
    for i in range(0, len(exe), USER):
        disc.t1.write_user(rec[2] + i // USER, bytes(exe[i:i + USER]).ljust(USER, b"\0"))
    disc.set_extent(rec, rec[2], len(exe))
    cue = disc.write(a.outdir, a.name)
    print_lits("0.BIN", LITS, sym)
    print("wrote        %s" % cue)


if __name__ == "__main__":
    main()
