#!/usr/bin/env python3
"""Build Puzzle Bobble 3 for SegaNet (Japan) as an online disc with the lockstep hook (2 players).

  mkpb3.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBPB3] [--plain]

The game is a folder of the retail disc, PB3/, beside its network library, front end and launcher. The online disc names
PB3/ alone, as the game directory: the rest is in no directory any more, and nothing loads it. PB3/0, the main program, is
changed in place: slSynch's first 10 bytes, the pad table's address and the two pad counts, CODE's few places and the
head of the versus options. PB3IP.BIN grows to 0x2000 bytes with the hook in its tail and its last jump through hook_boot.
 --plain: the main program as the BIOS's own first file, the IP with the hook as the system IP (rig probes).
Never writes to SRC."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
from disclayout import (IP_FIRST_READ, LOADER_ADDR, USER, Disc, finish, md5, parse_args, patch_lits, print_lits,  # noqa: E402
                        put32, put_hook, records, rewrite_file, symbols, u32)

T1_MD5 = "249f9e028652bf784570cfd5ed4f3edb"
EXE_BASE, IP_BASE, HOOK_BASE, MAILBOX, IP_SIZE = 0x06006000, 0x06002000, 0x06003000, 0x06003FF8, 0x2000
GAME_DIR, INFO_DIR, GAME_FILE, IP_FILE = "PB3", "PB3INFO", "0", "PB3IP.BIN"
GAME_ID, TITLE = 0x00504233, "PUZZLE BOBBLE 3"
IP_SIZE_FIELD, IP_JUMP_LIT, SYS_FIRST, SYS_JUMP_LIT = 0xE0, 0xEB0, 0x00280000, 0xE30
SYNCH, SYNCH_STOCK = 0x060895E2, bytes.fromhex("4f22e000c0a8c0a6c612")
CODE = (                          # (address, stock code, ours)
    (0x06006E4E, "cb01", "cb00"), (0x06007764, "cb01", "cb00"),     # RESET held ends the match, on this console alone
    (0x06007B1A, "cb02", "cb00"),                                   # so does its drive's door
    (0x06042D94, "400b", "0009"),                                   # CONTINUE: no page about the retail service's fees
    (0x06043510, "d0024f22", "a0340009"),                           # NO at CONTINUE: on as after two YES (0604357C)
)
HEAD = 0x06076D28                               # the versus options' head: x, y, a line's name and "VS OPTION"
JUMP = bytes.fromhex("d001402b0009")            # mov.l @(lit),r0; jmp @r0; nop; .long, at 2 past a multiple of 4
LOADS = (                         # (the load of the literal, its stock value, hook symbol)
    (0x06006A20, 0x06088F24, "_hook_per"), (0x06006E7C, 0x06088F24, "_hook_per"), (0x0600760A, 0x06088F24, "_hook_per"),
    (0x06007C42, 0x06088F24, "_hook_per"), (0x06007C86, 0x06088F24, "_hook_per"),
    (0x06006E38, 0x06088F2A, "_hook_n"), (0x06006E3C, 0x06088F2B, "_hook_n+1"),
)
LITS = ((0x060340CC, 0x060B24E4, "_hook_view"), (0x06006D2C, 0x060B2520, "_hook_fields"))


def literal(exe, code):
    """Where the `mov.l @(disp,pc)` at code takes its value from."""
    op = exe[code - EXE_BASE] << 8 | exe[code - EXE_BASE + 1]
    if op >> 12 != 0xD:
        raise SystemExit("%08X is no literal load" % code)
    return (code & ~3) + 4 + (op & 0xFF) * 4


def patch_exe(exe, sym):
    sym = dict(sym, **{"_hook_n+1": sym["_hook_n"] + 1})
    lits = {literal(exe, c): (v, n) for c, v, n in LOADS}
    patch_lits(exe, EXE_BASE, [(a, v, n) for a, (v, n) in sorted(lits.items())] + list(LITS), sym)
    off = SYNCH - EXE_BASE
    if bytes(exe[off:off + 10]) != SYNCH_STOCK:
        raise SystemExit("slSynch at %08X is not the stock one" % SYNCH)
    exe[off:off + 10] = JUMP + sym["_hook_synch"].to_bytes(4, "big")
    for a, stock, new in CODE:
        off, stock = a - EXE_BASE, bytes.fromhex(stock)
        if bytes(exe[off:off + len(stock)]) != stock:
            raise SystemExit("%08X is not the stock code" % a)
        exe[off:off + len(stock)] = bytes.fromhex(new)
    off = HEAD - EXE_BASE
    if exe[off:off + 4] != b"\x00\x60\x00\x20" or exe[off + 10:off + 20] != b"VS OPTION\0":
        raise SystemExit("the versus options' head is not the stock one")
    exe[off:off + 20] = b"\x00\x78\x00\x20" + b"VS OPTION".ljust(16, b"\0")


def main():
    a = parse_args(HERE / "build" / "hook.bin", "SBPB3", "the main program first, the hook in the system IP")
    disc = Disc(a.cue)
    if md5(disc.t1.data) != T1_MD5:
        raise SystemExit("Track 01 is not the SegaNet (Japan) one this patch was written for")
    disc.check_ecc(16)
    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    rec, exe = disc.file(GAME_FILE, GAME_DIR)
    patch_exe(exe, sym)
    rewrite_file(disc.t1, rec, exe)
    ip = disc.file(IP_FILE)[1]
    if u32(ip, IP_JUMP_LIT) != EXE_BASE or u32(ip, IP_FIRST_READ) != EXE_BASE:
        raise SystemExit("%s's first read or jump is not where this patch was written for" % IP_FILE)
    ip += bytes(IP_SIZE - len(ip))
    ip[0x20:0x60] = disc.ip(USER)[0x20:0x60]    # the disc's product, date, areas and pads
    put_hook(ip, HOOK_BASE - IP_BASE, hook)
    put32(ip, IP_JUMP_LIT, sym["_hook_boot"])
    put32(ip, IP_SIZE_FIELD, IP_SIZE)
    if a.plain:
        fid = [r[1] for r in records(disc.t1, *disc.root)].index(GAME_DIR)
        ip[0x1DFC:0x1DFE] = fid.to_bytes(2, "big")
        ip[0x40:0x50] = b"U".ljust(16)          # this IP has room for one area alone: the rig's console's
        ip[0xE04:0xE20] = b"For USA and CANADA.".ljust(28)
        disc.write_ip(ip)
        disc.set_extent(disc.record("0"), *disc.record(GAME_FILE, GAME_DIR)[2:4])
        cue = disc.write(a.outdir, a.name)
    else:
        sysip = disc.ip(2 * USER)
        if u32(sysip, IP_FIRST_READ) != SYS_FIRST or u32(sysip, SYS_JUMP_LIT) != SYS_FIRST:
            raise SystemExit("the system IP's first read / jump are not the retail launcher's %08X" % SYS_FIRST)
        put32(sysip, IP_FIRST_READ, LOADER_ADDR)
        put32(sysip, SYS_JUMP_LIT, LOADER_ADDR)
        disc.write_ip(sysip)
        disc.cut()
        blobs = front.blobs(a)
        disc.root = disc.dir(GAME_DIR)          # the only retail folder the online layout keeps
        disc.lay_out(blobs, GAME_DIR, INFO_DIR, IP_FILE, bytes(ip), GAME_ID, TITLE, new_tables=True)
        cue = disc.write(a.outdir, a.name)
        check = finish(a, cue, blobs, IP_FILE, bytes(ip), GAME_DIR, GAME_FILE)
        if sorted(check.names()) != ["0", "AETHER", "AETHER.DSC", GAME_DIR, IP_FILE]:
            raise SystemExit("the root names more than the game and ours: %s" % check.names())
        assert check.file(GAME_FILE, GAME_DIR)[1] == exe, "verify failed (PB3/0)"
    print("PB3IP.BIN    hook %d bytes at %08X, mailbox %08X, last jump -> %08X" % (len(hook), HOOK_BASE, MAILBOX,
                                                                              sym["_hook_boot"]))
    print_lits("PB3/0", LITS, sym)
    print("wrote        %s" % cue)
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
