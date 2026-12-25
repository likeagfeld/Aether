#!/usr/bin/env python3
"""Build Virtual-On, NetLink Edition (USA) as an online disc with the lockstep hook (2 players).

  mkvon.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBVON] [--plain]

The retail disc holds two games beside its browser, network library and front end: VO/, the network game, whose first
program picks, and VO2/, the normal one. The online disc names those two folders alone, VO/ as the game directory: the
rest is in no directory any more, and nothing loads it. VO/VOX.BIN is changed in place (its trade of settings goes to
the hook, one message is not shown), VO/1.BIN gets VO2/'s new place in the root. VOXIP.BIN grows to 0x2000 bytes with the
hook in its tail and its last jump through hook_boot.
--plain: the network game's first program as the BIOS's own first file, the IP with the hook as the system IP (rig
probes). Never writes to SRC."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
from disclayout import (IP_FIRST_READ, LOADER_ADDR, USER, Disc, finish, md5, parse_args, put32, put_hook,  # noqa: E402
                        raw_records, records, rewrite_file, symbols, u32)

T1_MD5 = "af6ff757d9fb896a8971d2a1824487bc"
IP_BASE, HOOK_BASE, MAILBOX, IP_SIZE = 0x06002000, 0x06003000, 0x06003FF8, 0x2000
FIRST_BASE, VOX_BASE, OFF_BASE = 0x06007600, 0x06010E00, 0x06004000
GAME_DIR, NORMAL_DIR, INFO_DIR, IP_FILE = "VO", "VO2", "VOINFO", "VOXIP.BIN"
GAME_ID, TITLE = 0x00564F4E, "VIRTUAL-ON"
IP_SIZE_FIELD, IP_JUMP_LIT, SYS_JUMP_LIT = 0xE0, 0xEA8, 0xF08
CONFIG, CONFIG_STOCK = 0x06012392, bytes.fromhex("2fe62fd62fc62fb62fa6")     # the trade of settings: its first 10 bytes
JUMP = bytes.fromhex("d001402b0009")            # mov.l @(lit),r0; jmp @r0; nop; .long, at 2 past a multiple of 4
GOODBYE = 0x06016444                            # the call that says the network menu comes next: it does not
DIR_AT, DIR_STOCK = 0x0600450E, b"\xe3\x08"     # VO/1.BIN: mov #8,r3, VO2/'s record in the root


def swap(blob, base, addr, stock, new):
    if bytes(blob[addr - base:addr - base + len(stock)]) != stock:
        raise SystemExit("%08X is not the stock code: %s" % (addr, blob[addr - base:addr - base + len(stock)].hex()))
    blob[addr - base:addr - base + len(new)] = new


def main():
    a = parse_args(HERE / "build" / "hook.bin", "SBVON", "the network game first, the hook in the system IP")
    disc = Disc(a.cue)
    if md5(disc.t1.data) != T1_MD5:
        raise SystemExit("Track 01 is not the NetLink Edition (USA) one this patch was written for")
    disc.check_ecc(16)
    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    rec, vox = disc.file("VOX.BIN", GAME_DIR)
    swap(vox, VOX_BASE, CONFIG, CONFIG_STOCK, JUMP + sym["_hook_config"].to_bytes(4, "big"))
    swap(vox, VOX_BASE, GOODBYE, b"\x42\x0b", b"\x00\x09")
    rewrite_file(disc.t1, rec, vox)
    ip = disc.file(IP_FILE)[1]
    if u32(ip, IP_JUMP_LIT) != FIRST_BASE or u32(ip, IP_FIRST_READ) != FIRST_BASE:
        raise SystemExit("VOXIP.BIN's first read or jump is not where this patch was written for")
    ip += bytes(IP_SIZE - len(ip))
    ip[0x20:0x60] = disc.ip(USER)[0x20:0x60]    # the disc's product, date, areas and pads: this IP is for the USA alone
    put_hook(ip, HOOK_BASE - IP_BASE, hook)
    put32(ip, IP_JUMP_LIT, sym["_hook_boot"])
    put32(ip, IP_SIZE_FIELD, IP_SIZE)
    if a.plain:
        fid = [r[1] for r in records(disc.t1, *disc.root)].index(GAME_DIR)
        ip[0x1DFC:0x1DFE] = fid.to_bytes(2, "big")
        disc.write_ip(ip)
        disc.set_extent(disc.record("0"), *disc.record("0.BIN", GAME_DIR)[2:4])
        cue = disc.write(a.outdir, a.name)
    else:
        sysip = disc.ip(2 * USER)
        if u32(sysip, IP_FIRST_READ) != 0x06010000 or u32(sysip, SYS_JUMP_LIT) != 0x06010000:
            raise SystemExit("the system IP's first read / jump are not the retail launcher's 06010000")
        put32(sysip, IP_FIRST_READ, LOADER_ADDR)
        put32(sysip, SYS_JUMP_LIT, LOADER_ADDR)
        disc.write_ip(sysip)
        at = 4                                  # VO2/'s record on the online disc: `.`, `..`, 0, VO, VO2
        rec, off = disc.file("1.BIN", GAME_DIR)
        swap(off, OFF_BASE, DIR_AT, DIR_STOCK, bytes((0xE3, at)))
        rewrite_file(disc.t1, rec, off)
        normal = {r[1]: raw for r, raw in raw_records(disc.t1, *disc.root)}[NORMAL_DIR]
        disc.cut()
        blobs = front.blobs(a)
        disc.root = disc.dir(GAME_DIR)
        disc.lay_out(blobs, GAME_DIR, INFO_DIR, IP_FILE, bytes(ip), GAME_ID, TITLE, new_tables=True,
                     kept={NORMAL_DIR: normal})
        cue = disc.write(a.outdir, a.name)
        check = finish(a, cue, blobs, IP_FILE, bytes(ip), GAME_DIR, "0.BIN")
        names = [r[1] for r in records(check.t1, *check.root)]
        if sorted(names[2:]) != ["0", "AETHER", "AETHER.DSC", GAME_DIR, NORMAL_DIR, IP_FILE] or names[at] != NORMAL_DIR:
            raise SystemExit("the root names more than the game and ours, or in another order: %s" % names)
        assert check.file("VOX.BIN", GAME_DIR)[1] == vox, "verify failed (VOX.BIN)"
        print("root         %s" % " ".join(names[2:]))
    print("VOXIP.BIN    hook %d bytes at %08X, mailbox %08X, last jump -> %08X" % (len(hook), HOOK_BASE, MAILBOX,
                                                                              sym["_hook_boot"]))
    print("wrote        %s" % cue)
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
