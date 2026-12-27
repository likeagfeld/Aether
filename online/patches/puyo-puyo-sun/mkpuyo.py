#!/usr/bin/env python3
"""Build Puyo Puyo Sun for SegaNet (Japan) as an online disc with the lockstep hook (2 players).

  mkpuyo.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBPUYO] [--plain]

The game is a folder of the retail disc, P3XB/, beside its network library, front end and launcher. The online disc names
P3XB/ alone, as the game directory: the rest is in no directory any more, and nothing loads it. P3XB/0 asks the network
library whether a call is up and loads P3L.BIN, the normal game, or P3N.BIN, the network game: with the hook in the
library's place always the first, which is changed in place (LITS, CODE, SYNCH). GAMEIP.BIN grows to 0x2000 bytes with
the hook in its tail and its last jump through hook_boot. --plain: P3XB/0 as the BIOS's own first file, the IP with the
hook as the system IP (rig probes). Never writes to SRC."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
from disclayout import (IP_FIRST_READ, LOADER_ADDR, USER, Disc, finish, md5, parse_args, patch_lits, print_lits,  # noqa: E402
                        put32, put_hook, records, rewrite_file, symbols, u32)

T1_MD5 = "09074d619ccc5d7a115f7d3d4f1127f4"
FIRST_BASE, GAME_BASE, IP_BASE, HOOK_BASE, MAILBOX = 0x06006000, 0x06020000, 0x06002000, 0x06003000, 0x06003FF8
GAME_DIR, INFO_DIR, FIRST_FILE, GAME_FILE, IP_FILE = "P3XB", "GAMEINFO", "0", "P3L.BIN", "GAMEIP.BIN"
GAME_ID, TITLE = 0x00503358, "PUYO PUYO SUN"
IP_SIZE, IP_SIZE_FIELD, IP_JUMP_LIT, SYS_FIRST, SYS_JUMP_LIT = 0x2000, 0xE0, 0xEB0, 0x00280000, 0xE30
SYNCH, SYNCH_STOCK = 0x060289F2, bytes.fromhex("4f22e000c0a8c0a6c612")
JUMP = bytes.fromhex("d001402b0009")            # mov.l @(lit),r0; jmp @r0; nop; .long, at 2 past a multiple of 4
CODE = (                                        # (address, stock code, ours)
    (0x0604458E, "d62e6161", "a0312888"),       # the soft reset by A+B+C+Start of either pad: passed by (060445F4)
    # the mode menu's script: this edition stops at entry 2 (endless, options), entries 0 and 1 are one and two players
    (0x06068F58, "1240f20000000002", "1240f20000000001"), (0x0606AADC, "1240f20000000002", "1240f20000000001"),
    (0x06069270, "1341f201", "1341f200"), (0x06069278, "1341f202", "1341f200"),
    (0x06069398, "1341f201", "1341f200"), (0x060693A0, "1341f202", "1341f200"),
)
LITS = (                                        # (literal, its stock value, hook symbol)
    (0x06044638, 0x060289F2, "_hook_frame"), (0x06044660, 0x06020AF4, "_hook_per"),
    (0x06041150, 0x06044538, "_hook_load"), (0x060412B0, 0x06044538, "_hook_load"),
    (0x060413E8, 0x06044538, "_hook_load"), (0x060438E4, 0x06040260, "_hook_film"),
    (0x06034568, 0x06000358, "_hook_bup_init_ptr"), (0x060334BC, 0x06000354, "_hook_bup_tbl"),
    (0x06033568, 0x06000354, "_hook_bup_tbl"), (0x06034578, 0x06000354, "_hook_bup_tbl"),
    (0x060691E4, 0x060699AC, "_hook_menu"),
)


def patch_exe(exe, sym):
    patch_lits(exe, GAME_BASE, LITS, sym)
    jump = JUMP + sym["_hook_synch"].to_bytes(4, "big")
    for a, stock, new in CODE + ((SYNCH, SYNCH_STOCK.hex(), jump.hex()),):
        off, stock = a - GAME_BASE, bytes.fromhex(stock)
        if bytes(exe[off:off + len(stock)]) != stock:
            raise SystemExit("%08X is not the stock code: %s" % (a, bytes(exe[off:off + len(stock)]).hex()))
        exe[off:off + len(stock)] = bytes.fromhex(new)


def main():
    a = parse_args(HERE / "build" / "hook.bin", "SBPUYO", "the main program first, the hook in the system IP")
    disc = Disc(a.cue)
    if md5(disc.t1.data) != T1_MD5:
        raise SystemExit("Track 01 is not the SegaNet (Japan) one this patch was written for")
    disc.check_ecc(16)
    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    rec, exe = disc.file(GAME_FILE, GAME_DIR)
    patch_exe(exe, sym)
    rewrite_file(disc.t1, rec, exe)
    ip = disc.file(IP_FILE)[1]
    if u32(ip, IP_JUMP_LIT) != FIRST_BASE or u32(ip, IP_FIRST_READ) != FIRST_BASE:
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
        disc.set_extent(disc.record("0"), *disc.record(FIRST_FILE, GAME_DIR)[2:4])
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
        check = finish(a, cue, blobs, IP_FILE, bytes(ip), GAME_DIR, FIRST_FILE)
        if sorted(check.names()) != sorted(["0", "AETHER", "AETHER.DSC", GAME_DIR, IP_FILE]):
            raise SystemExit("the root names more than the game and ours: %s" % check.names())
        assert check.file(GAME_FILE, GAME_DIR)[1] == exe, "verify failed (P3XB/P3L.BIN)"
    print("GAMEIP.BIN   hook %d bytes at %08X, mailbox %08X, last jump -> %08X" % (len(hook), HOOK_BASE, MAILBOX,
                                                                              sym["_hook_boot"]))
    print_lits("P3XB/P3L.BIN", LITS, sym)
    print("wrote        %s" % cue)
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
