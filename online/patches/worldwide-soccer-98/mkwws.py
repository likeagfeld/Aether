#!/usr/bin/env python3
"""Build Sega Worldwide Soccer 98 (Japan) as an online disc with the lockstep hook (2 players).

  mkwws.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBWWS] [--plain]

The game is a folder of the retail disc, WWE98/, beside its network library, front end and launcher. The online disc names
WWE98/ alone, as the game directory: the rest is in no directory any more, and nothing loads it (the entries Z_DA* were
the CD-DA tracks', which the game plays by number). AKERNEL.BIN, the program that stays in memory, and two of its
overlays are changed in place (LITS, OVERLAYS). WWE98IP.BIN grows to 0x2000 bytes with the hook in its tail and its last
jump through hook_boot. --plain: AKERNEL.BIN as the BIOS's own first file, the IP with the hook as the system IP (rig
probes). Never writes to SRC."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
from disclayout import (IP_FIRST_READ, LOADER_ADDR, USER, Disc, finish, md5, parse_args, patch_lits, print_lits,  # noqa: E402
                        put32, put_hook, records, rewrite_file, symbols, u32)

T1_MD5 = "764ac185df0074cf9e38235f1a0d7505"
ENTRY, KERNEL_BASE, OVERLAY_BASE, IP_BASE = 0x0600E1F4, 0x06005100, 0x06020000, 0x06002000
HOOK_BASE, MAILBOX = 0x06003000, 0x06003FF8
GAME_DIR, INFO_DIR, GAME_FILE, IP_FILE = "WWE98", "WWE98INF", "AKERNEL.BIN", "WWE98IP.BIN"
GAME_ID, TITLE = 0x00575753, "SEGA WORLDWIDE SOCCER 98"
IP_SIZE, IP_SIZE_FIELD, IP_JUMP_LIT, SYS_FIRST, SYS_JUMP_LIT = 0x2000, 0xE0, 0xE60, 0x00280000, 0xF10
LITS = (                                        # AKERNEL.BIN: (literal, its stock value, hook symbol)
    (0x06005584, 0x0600DE48, "_hook_pads"), (0x060056DC, 0x0600DE48, "_hook_pads"),
    (0x0600E3B4, 0x0600DE48, "_hook_pads"),
    (0x0600DFFC, 0x060116EC, "_hook_ports"), (0x0600DFF8, 0x06010DC8, "_hook_ready"),
    (0x0600DCD8, 0x06010DCC, "_hook_raw"), (0x0600DE28, 0x06010DCC, "_hook_raw"),
    (0x060052B8, 0x0600ED2C, "_hook_loaded"), (0x0600F278, 0x0600ED2C, "_hook_loaded"),
    (0x0600D8E8, 0x06010AFC, "_hook_one"),
    (0x0600E590, 0x0600DA4C, "_hook_reset"),
    (0x06010074, 0x06000358, "_hook_bup_init_ptr"), (0x0600FFAC, 0x06000354, "_hook_bup_tbl"),
    (0x0601019C, 0x06000354, "_hook_bup_tbl"), (0x060102B8, 0x06000354, "_hook_bup_tbl"),
    (0x0601055C, 0x06000354, "_hook_bup_tbl"),
)
OVERLAYS = {
    "LOGO.PRG": ((0x06020870, 0x0600ED2C, "_hook_loaded"),),
    "GM_PRG.PRG": tuple((a, 0x0604A94A, "_hook_second") for a in (0x06020B14, 0x06030F18, 0x060317F0, 0x06032674,
                                                                 0x06032B10, 0x06052EB4)) +
    ((0x060397E4, 0x06005190, "_hook_splash"),),
}

def main():
    a = parse_args(HERE / "build" / "hook.bin", "SBWWS", "the main program first, the hook in the system IP")
    disc = Disc(a.cue)
    if md5(disc.t1.data) != T1_MD5:
        raise SystemExit("Track 01 is not the Japanese one this patch was written for")
    disc.check_ecc(16)
    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    rec, exe = disc.file(GAME_FILE, GAME_DIR)
    patch_lits(exe, KERNEL_BASE, LITS, sym)
    rewrite_file(disc.t1, rec, exe)
    for name, lits in OVERLAYS.items():
        rec, prg = disc.file(name, GAME_DIR)
        patch_lits(prg, OVERLAY_BASE, lits, sym)
        rewrite_file(disc.t1, rec, prg)
    ip = disc.file(IP_FILE)[1]
    if u32(ip, IP_JUMP_LIT) != ENTRY or u32(ip, IP_FIRST_READ) != KERNEL_BASE:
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
        assert check.file(GAME_FILE, GAME_DIR)[1] == exe, "verify failed (WWE98/AKERNEL.BIN)"
    print("WWE98IP.BIN  hook %d bytes at %08X, mailbox %08X, last jump -> %08X" % (len(hook), HOOK_BASE, MAILBOX,
                                                                              sym["_hook_boot"]))
    print_lits("WWE98/AKERNEL.BIN", LITS, sym)
    print("wrote        %s" % cue)
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
