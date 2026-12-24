#!/usr/bin/env python3
"""Build a copy of Radiant Silvergun (Japan) laid out for the switchboard's online boot, with the network pad hook.

  mkrsg.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBRSG] [--plain]

The layout is mkdh.py's (the online layout): root `0` = LOADER.BIN (the system IP's first read and its jmp
literal 0xE30 now 0x00280000), XBMAP.BIN, FLD_KNL.BIN, RSIP.BIN, RSGINFO/{GAMEINFO.BIN, XBLIBNET.BIN}, the library's
own directory, and RSG/ = the stock root (0BIOS.BIN first, FUROKU/, SS/, STV/ and the CD-DA entries).
RSIP.BIN is the game's IP grown to 0x2000 bytes: hook.bin from 0xE40 (the entry stub in the IP tail, the hook body in
the second page), the first-read address moved to 0x060E0000 so 0BIOS.BIN cannot overwrite the second page before
the stub copies the body out, and the AIP's jmp literal 0xE30 at the stub. mkdisc.py --mailbox 06002FFC then puts the
switchboard in the library's boot file. --plain keeps the stock boot with RSIP.BIN as the system IP: for
single-console probes with no modem; the hook then plays as the stock game. Never writes to SRC.
In place: 0BIOS.BIN's save name RADIANT_S_G becomes RADIANT_ON, and SS/BACK_CHK.BIN's three BUP table literals point
at the hook's hook_bup_tbl and its fresh save starts unlocked (chk_patches).
"""

import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
import onlinesave  # noqa: E402
from disclayout import (IP_FIRST_READ, LOADER_ADDR, Disc, finish, md5, parse_args, patch_lits, put32,  # noqa: E402
                        put_hook, rewrite_file, symbols, u32)

IP_BASE = 0x06002000
IP_SIZE = 0x2000                  # RSIP.BIN: the stock header's 0x1000 becomes 0x2000
MAILBOX = 0x06002FF8
HOOK_OFF = 0xE40                  # hook.bin's first byte in the IP: the stock IP's code ends at 0xE3B
BIOS_BASE = 0x06003000
FLD_TEMP = 0x060E0000             # hook.c FLD_TEMP
BIOS_MD5 = "ba182fead73cc764afc32bb6f2042363"
BIOS_FILE = "0BIOS.BIN"
IP_JUMP_LIT = 0xE30               # the AIP: mov.l @(5,pc),r0 (0x06002E30); mov.l @r0,r0; jmp @r0
IP_SIZE_FIELD = 0xE0
GAME_DIR, INFO_DIR, IP_FILE = "RSG", "RSGINFO", "RSIP.BIN"
GAME_ID = 0x00525301
TITLE = "RADIANT SILVERGUN"
SAVE_NAME, RETAIL_SAVE = b"RADIANT_ON", b"RADIANT_S_G"
SAVE_NAME_AT = 0x06015C38                   # 0BIOS's BUP name: the save's BupDir and its Verify
CHK_FILE, CHK_MD5, CHK_BASE = "BACK_CHK.BIN", "5b8dcb79428c13462d994f5c15fc0120", 0x06043000
CHK_BUP_LITS = (0x06043D08, 0x06043E30, 0x06043F90)     # *0x06000354 for Stat, Read, Write and Verify -> hook_bup_tbl
UNLOCK_MAX_POINTS = 14000000                # Saturn mode's level 33 (GAME.BIN 0x06075154[32]) for each of A, B, C


def chk_patches():
    """BACK_CHK.BIN's fresh save (0x0604351C), as (address, stock bytes, new bytes): the special options byte +50 all
    five (Stage Select, Game Speed, Look HitArea, Player Speed, INVINCIBLE), and Saturn mode's first weapon slot
    (+88, three longs: points by weapon) at the maximum level, the other two empty (-1) as stock."""
    slot = bytes.fromhex("D607" "61A3" "7158" "2162" "1161" "1162" "E6FF" "1163" "1164" "1165" "1166" "1167" "1168"
                         "A002" "0009") + struct.pack(">I", UNLOCK_MAX_POINTS)
    return ((0x06043564, bytes.fromhex("612371322130"), bytes.fromhex("E032E11F0214")),
            (0x060435FA, bytes.fromhex("e900e502e6ff67a3637373586273725c61737160216222622362790139578ff3770c"), slot))


def main():
    a = parse_args(HERE / "build" / "hook.bin", "SBRSG", "stock boot with the hook as the system IP")
    disc = Disc(a.cue)
    if disc.first() != BIOS_FILE:
        raise SystemExit("0BIOS.BIN is not the root's first file: FLD_KNL loads the game directory's first file")
    brec, bios = disc.file(BIOS_FILE)
    if md5(bios) != BIOS_MD5:
        raise SystemExit("0BIOS.BIN is not the T-32902G V1.002 one this patch was written for")
    if len(bios) > 0x13200:
        raise SystemExit("0BIOS.BIN is larger than hook.c FLD_SIZE")
    disc.check_ecc(16)
    onlinesave.rename(bios, SAVE_NAME_AT - BIOS_BASE, RETAIL_SAVE, SAVE_NAME)
    rewrite_file(disc.t1, brec, bios)

    crec, chk = disc.file(CHK_FILE, "SS")
    if md5(chk) != CHK_MD5:
        raise SystemExit("SS/BACK_CHK.BIN is not the T-32902G V1.002 one this patch was written for")
    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    patch_lits(chk, CHK_BASE, [(lit, 0x06000354, "_hook_bup_tbl") for lit in CHK_BUP_LITS], sym,
               "BACK_CHK.BIN literal %08X is not *0x%08X")
    for at, stock, new in chk_patches():
        if chk[at - CHK_BASE:at - CHK_BASE + len(stock)] != stock or len(new) != len(stock):
            raise SystemExit("BACK_CHK.BIN %08X is not the stock fresh-save code" % at)
        chk[at - CHK_BASE:at - CHK_BASE + len(new)] = new
    rewrite_file(disc.t1, crec, chk)

    sysip = disc.ip(IP_SIZE)
    want = ((IP_SIZE_FIELD, 0x1000), (IP_FIRST_READ, BIOS_BASE), (IP_JUMP_LIT, BIOS_BASE), (0xE38, IP_BASE + IP_JUMP_LIT))
    if any(u32(sysip, o) != v for o, v in want):
        raise SystemExit("IP size / first-read address / AIP jmp are not the ones this patch was written for")
    if sym["_hook_entry"] != IP_BASE + HOOK_OFF or sym["_hook_load"] != BIOS_BASE or \
            sym["_hook_load"] + sym["_hook_end"] - sym["_hook_start"] > MAILBOX + 0x1000 or HOOK_OFF + len(hook) > IP_SIZE:
        raise SystemExit("hook.bin is not laid out for RSIP.BIN (hook.ld)")
    rsip = bytearray(sysip)
    put_hook(rsip, HOOK_OFF, hook)
    if any(rsip[MAILBOX - IP_BASE:MAILBOX - IP_BASE + 8]):
        raise SystemExit("hook.bin runs into the mailbox")
    put32(rsip, IP_SIZE_FIELD, IP_SIZE)
    put32(rsip, IP_FIRST_READ, FLD_TEMP)
    put32(rsip, IP_JUMP_LIT, sym["_hook_entry"])
    if a.plain:
        sysip = rsip
    else:
        put32(sysip, IP_FIRST_READ, LOADER_ADDR)
        put32(sysip, IP_JUMP_LIT, LOADER_ADDR)
    disc.write_ip(sysip)

    if a.plain:
        print("wrote        %s" % disc.write(a.outdir, a.name))
        print("plain        hook %d bytes at %08X in the system IP, jmp -> %08X, first read -> %08X" % (
            len(hook), IP_BASE + HOOK_OFF, sym["_hook_entry"], FLD_TEMP))
        return

    blobs = front.blobs(a)
    disc.cut()
    disc.lay_out(blobs, GAME_DIR, INFO_DIR, IP_FILE, rsip, GAME_ID, TITLE)
    cue = disc.write(a.outdir, a.name)
    print("wrote        %s" % cue)
    check = finish(a, cue, blobs, IP_FILE, rsip, GAME_DIR, BIOS_FILE)
    assert check.file(BIOS_FILE, GAME_DIR)[1] == bios, "verify failed (RSG/0BIOS.BIN)"
    assert check.record("..", GAME_DIR + "/SS")[2] == check.dir(GAME_DIR)[0], "verify failed (SS/..)"
    assert check.file(CHK_FILE, GAME_DIR + "/SS")[1] == chk, "verify failed (SS/BACK_CHK.BIN)"
    print("RSIP.BIN     hook %d bytes at %08X (body %08X-%08X), mailbox %08X, jmp -> %08X, first read -> %08X" % (
        len(hook), IP_BASE + HOOK_OFF, sym["_hook_start"], sym["_hook_end"], MAILBOX, sym["_hook_entry"], FLD_TEMP))
    print("layout       root at %d, %d new sectors from %d, track %d -> %d sectors, %d audio records moved by %d" % (
        disc.root[0], disc.end - disc.last, disc.last, disc.old_end, disc.sectors(), disc.moved, disc.delta))
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
