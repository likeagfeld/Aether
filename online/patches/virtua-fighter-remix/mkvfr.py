#!/usr/bin/env python3
"""Build Virtua Fighter Remix for SegaNet (Japan) as an online disc with the lockstep hook (2 players).

  mkvfr.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBVFR] [--plain]

The game is a folder of the retail disc, DEMO/, beside its network library, front end and launcher. The online disc names
DEMO/ alone, as the game directory: the rest is in no directory any more, and nothing loads it. DEMO/AVF.BIN, the main
program, is changed in place (LITS, CODE). DEMO/IP.BIN grows to 0x2000 bytes with the hook in its tail and its last jump
through hook_boot. --plain: the main program as the BIOS's own first file, the IP with the hook as the system IP (rig
probes). Never writes to SRC."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
from disclayout import (IP_FIRST_READ, LOADER_ADDR, USER, Disc, finish, md5, parse_args, patch_lits, print_lits,  # noqa: E402
                        put32, put_hook, records, rewrite_file, symbols, u32)

T1_MD5 = "2f477a8f8d5b156c14bf2278ffa69370"
EXE_BASE, IP_BASE, HOOK_BASE, MAILBOX, IP_SIZE = 0x06006800, 0x06002000, 0x06003000, 0x06003FF8, 0x2000
GAME_DIR, INFO_DIR, GAME_FILE, IP_FILE = "DEMO", "DEMOINFO", "AVF.BIN", "IP.BIN"
GAME_ID, TITLE = 0x00564652, "VIRTUA FIGHTER REMIX"
IP_SIZE_FIELD, IP_JUMP_LIT, SYS_FIRST, SYS_JUMP_LIT = 0xE0, 0xE48, 0x00280000, 0xE28
CODE = (                          # (address, stock code, ours)
    (0x060168C8, "400b", "0009"),       # GAME OVER left for the network menu: on to the ranking, as the normal game does
    (0x06013EBC, "8b2e", "a02e"),       # A+B+C+Start of either pad left the game on every console: it is the hook's
)
LITS = ((0x06013F50, 0x06010CA0, "_hook_step"), (0x06006A44, 0x06000358, "_hook_bup_init_ptr")) + tuple(
    (a, 0x06000354, "_hook_bup_tbl") for a in (0x06006B58, 0x06006C44, 0x06006DF4, 0x06006F10))


def patch_exe(exe, sym):
    patch_lits(exe, EXE_BASE, LITS, sym)
    for a, stock, new in CODE:
        off, stock = a - EXE_BASE, bytes.fromhex(stock)
        if bytes(exe[off:off + len(stock)]) != stock:
            raise SystemExit("%08X is not the stock code" % a)
        exe[off:off + len(stock)] = bytes.fromhex(new)


def main():
    a = parse_args(HERE / "build" / "hook.bin", "SBVFR", "the main program first, the hook in the system IP")
    disc = Disc(a.cue)
    if md5(disc.t1.data) != T1_MD5:
        raise SystemExit("Track 01 is not the SegaNet (Japan) one this patch was written for")
    disc.check_ecc(16)
    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    rec, exe = disc.file(GAME_FILE, GAME_DIR)
    patch_exe(exe, sym)
    rewrite_file(disc.t1, rec, exe)
    ip = disc.file(IP_FILE, GAME_DIR)[1]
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
        if sorted(check.names()) != sorted(["0", "AETHER", "AETHER.DSC", GAME_DIR, IP_FILE]):
            raise SystemExit("the root names more than the game and ours: %s" % check.names())
        assert check.file(GAME_FILE, GAME_DIR)[1] == exe, "verify failed (DEMO/AVF.BIN)"
    print("IP.BIN       hook %d bytes at %08X, mailbox %08X, last jump -> %08X" % (len(hook), HOOK_BASE, MAILBOX,
                                                                              sym["_hook_boot"]))
    print_lits("DEMO/AVF.BIN", LITS, sym)
    print("wrote        %s" % cue)
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
