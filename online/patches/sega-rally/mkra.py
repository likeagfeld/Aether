#!/usr/bin/env python3
"""Build Sega Rally Championship Plus, NetLink Edition (USA) as an online disc with the lockstep hook (2 players).

  mkra.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBRALLY] [--plain]

--plain: the race program as the BIOS's own first file, the hook in the system IP (rig probes). Never writes to SRC."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402,F401
import onlinesave  # noqa: E402
from disclayout import (IP_FIRST_READ, USER, Disc, md5, parse_args, patch_lits, print_lits, put32, put_hook,  # noqa: E402
                        records, rewrite_file, symbols, u32)

T1_MD5 = "cc19a4caafe2b731c9036bcf974ee6b0"
EXE_BASE, IP_BASE = 0x06009000, 0x06002000
HOOK_BASE, MAILBOX, IP_SIZE = 0x06003000, 0x06003FF8, 0x2000
GAME_DIR, GAME_FILE, IP_FILE = "RALLY", "0RALLY.DAT", "RALLY_IP.BIN"
IP_SIZE_FIELD, IP_JUMP_LIT = 0xE0, 0xE28
JUMP = bytes.fromhex("d001402b00090009")    # mov.l @(4,pc),r0; jmp @r0; nop; nop; .long
JUMP2 = bytes.fromhex("d001402b0009")       # ... at an address 2 past a multiple of 4
CODE = (                          # (address, stock bytes, hook symbol): 12 bytes each, 10 at an odd word
    (0x0600A62C, "2840e000400e608088008bfc", "_hook_wait"),      # a wait for one vblank state (r8, r4)
    (0x0600A63C, None, "_hook_wait2"),                             # the frame wait of most loops
    (0x0600A650, None, "_hook_frame"),                             # the online race's frame end
    (0x0601B14C, None, "_hook_load"),                              # the scene that loads a race
    (0x0601631C, None, "_hook_race"),                              # ... and the race's start
    (0x060165CE, None, "_hook_over"),                               # ... and its end, whichever loop it ran in
)
LITS = (
    (0x0600A5F8, 0x0600AF08, "_hook_pads"),
    (0x06013F00, 0x0601E51C, "_hook_drive"),
    (0x06016570, 0x0601B958, "_hook_exchange"),
    (0x060167E4, 0x0601B958, "_hook_exchange"),
)
START_LIT, START_NET, START_ALONE = 0x06009100, 0x0601B4F0, 0x0601B50C    # the start-up asks the old library how it was launched


def main():
    a = parse_args(HERE / "build" / "hook.bin", "SBRALLY", "the race program first, the hook in the system IP")
    disc = Disc(a.cue)
    if md5(disc.t1.data) != T1_MD5:
        raise SystemExit("Track 01 is not the NetLink Edition (USA) one this patch was written for")
    erec, exe = disc.file(GAME_FILE, GAME_DIR)
    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    patch_lits(exe, EXE_BASE, LITS, sym)
    if u32(exe, START_LIT - EXE_BASE) != START_NET:
        raise SystemExit("the start-up literal is not at %08X" % START_LIT)
    put32(exe, START_LIT - EXE_BASE, START_ALONE)
    for addr, stock, name in CODE:
        off = addr - EXE_BASE
        jump = JUMP if addr % 4 == 0 else JUMP2
        if stock and exe[off:off + 12].hex() != stock:
            raise SystemExit("%08X is not the stock code: %s" % (addr, exe[off:off + 12].hex()))
        exe[off:off + len(jump)] = jump
        put32(exe, off + len(jump), sym[name])
    rewrite_file(disc.t1, erec, exe)
    ip = disc.file(IP_FILE)[1]
    if u32(ip, IP_JUMP_LIT) != EXE_BASE:
        raise SystemExit("RALLY_IP.BIN's jump is not where this patch was written for")
    ip += bytes(IP_SIZE - len(ip))
    put_hook(ip, HOOK_BASE - IP_BASE, hook)
    put32(ip, IP_JUMP_LIT, sym["_hook_boot"])
    put32(ip, IP_SIZE_FIELD, IP_SIZE)
    if not a.plain:
        raise SystemExit("only --plain yet")
    fid = [r[1] for r in records(disc.t1, *disc.root)].index(GAME_DIR)
    ip[0x1DFC:0x1DFE] = fid.to_bytes(2, "big")
    disc.write_ip(ip)
    disc.set_extent(disc.record("0"), erec[2], len(exe))
    cue = disc.write(a.outdir, a.name)
    print("hook %d bytes, RALLY is record %d" % (len(hook), fid))
    print_lits(GAME_FILE, LITS, sym)
    print("wrote        %s" % cue)


if __name__ == "__main__":
    main()
