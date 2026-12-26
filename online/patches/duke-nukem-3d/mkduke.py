#!/usr/bin/env python3
"""Build Duke Nukem 3D (USA) as an online disc with the lockstep hook (2 players).

  mkduke.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBDUKE] [--plain]

The game is a folder of the retail disc, DUKE/, beside its browser, network library, front end and launcher. The online
disc names DUKE/ alone, as the game directory: the rest is in no directory any more, and nothing loads it. DUKE/0, the
game, is changed in place (LITS). DUKEIP.BIN grows to 0x2000 bytes with the hook in its tail and its last jump through
hook_boot. --plain: DUKE/0 as the BIOS's own first file, the IP with the hook as the system IP (rig probes). Never writes
to SRC."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
from disclayout import (IP_FIRST_READ, LOADER_ADDR, USER, Disc, finish, md5, parse_args, patch_lits, print_lits,  # noqa: E402
                        put32, put_hook, records, rewrite_file, symbols, u32)

T1_MD5 = "653f4d65c053e2f5b44ab1bd09ceb69a"
IP_BASE, HOOK_BASE, MAILBOX, IP_SIZE, GAME_BASE = 0x06002000, 0x06002E30, 0x06003FF8, 0x2000, 0x0600A300
GAME_DIR, INFO_DIR, GAME_FILE, IP_FILE = "DUKE", "DUKEINFO", "0", "DUKEIP.BIN"
GAME_ID, TITLE = 0x00444E33, "DUKE NUKEM 3D"
IP_SIZE_FIELD, IP_JUMP_LIT, SYS_FIRST, SYS_JUMP_LIT = 0xE0, 0xE28, 0x06010000, 0xE28
LITS = (                                        # DUKE/0: (literal, its stock value, hook symbol)
    # the menus of a call: the last 16 pads, whether there is a stick, whose console it is
    (0x0600F57C, 0x0607E860, "_hook_ring"), (0x0600F640, 0x0607E89A, "_hook_stick"),
    (0x0600F564, 0x06070B30, "_hook_first"),
    (0x060107F0, 0x0607E860, "_hook_ring"), (0x060107F8, 0x0607E89A, "_hook_stick"),
    (0x0601288C, 0x0607E860, "_hook_ring"),
) + tuple((a, 0x06000354, "_hook_bup_tbl") for a in (0x0600A7E0, 0x0600A918, 0x0600ACE4, 0x0600AFD4)) + tuple(
    (a, 0x06000358, "_hook_bup_init_ptr") for a in (0x0600A4E8, 0x0600A620, 0x0600E5C8, 0x0600EBB4))


def main():
    a = parse_args(HERE / "build" / "hook.bin", "SBDUKE", "the game first, the hook in the system IP")
    disc = Disc(a.cue)
    if md5(disc.t1.data) != T1_MD5:
        raise SystemExit("Track 01 is not the USA one this patch was written for")
    disc.check_ecc(16)
    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    rec, exe = disc.file(GAME_FILE, GAME_DIR)
    patch_lits(exe, GAME_BASE, LITS, sym)
    rewrite_file(disc.t1, rec, exe)
    ip = disc.file(IP_FILE)[1]
    if u32(ip, IP_JUMP_LIT) != GAME_BASE or u32(ip, IP_FIRST_READ) != GAME_BASE:
        raise SystemExit("%s's first read or jump is not where this patch was written for" % IP_FILE)
    ip += bytes(IP_SIZE - len(ip))
    ip[0x20:0x60] = disc.ip(USER)[0x20:0x60]    # the disc's product, date, areas and pads
    put_hook(ip, HOOK_BASE - IP_BASE, hook)
    put32(ip, IP_JUMP_LIT, sym["_hook_boot"])
    put32(ip, IP_SIZE_FIELD, IP_SIZE)
    if a.plain:
        fid = [r[1] for r in records(disc.t1, *disc.root)].index(GAME_DIR)
        ip[0x1FF4:0x1FF6] = fid.to_bytes(2, "big")
        disc.write_ip(ip)
        disc.set_extent(disc.record(disc.first()), *disc.record(GAME_FILE, GAME_DIR)[2:4])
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
        assert check.file(GAME_FILE, GAME_DIR)[1] == exe, "verify failed (DUKE/0)"
    print("%s   hook %d bytes at %08X, mailbox %08X, last jump -> %08X" % (IP_FILE, len(hook), HOOK_BASE, MAILBOX,
                                                                         sym["_hook_boot"]))
    print_lits("DUKE/0", LITS, sym)
    print("wrote        %s" % cue)
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
