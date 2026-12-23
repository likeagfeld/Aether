#!/usr/bin/env python3
"""Build a copy of Die Hard Arcade (USA) laid out as an online disc, with the network pad hook.

  mkdh.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBDHL] [--plain]

The layout is mkfm.py's for Fighters Megamix (the online-disc layout) with a one-sector root: `0` = LOADER.BIN (the
IP's first read and its jmp literal 0xE2C now 0x00280000), XBMAP.BIN, FLD_KNL.BIN, DHIP.BIN (the game's IP, 0x2000
bytes, with the hook in its tail and its jsr to 0.BIN through hook_boot), DHINFO/{GAMEINFO.BIN, XBLIBNET.BIN},
XBAND/{XBAND.BIN, DRAMDB.BIN, XBAND.DAT}, and DH/ with the game's files (0.BIN first: FLD_KNL loads the game
directory's first file), as the classic build H7 lays them out. mkdisc.py --mailbox 06003FFC then puts the switchboard in
XBAND.BIN. --plain keeps the stock boot with the hook in the system IP's tail: for single-console probes with no
modem; the hook then plays as the stock game. Never writes to SRC.
"""

import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
from disclayout import (IP_FIRST_READ, LOADER_ADDR, Disc, finish, md5, parse_args, put32, put_hook,  # noqa: E402
                        rewrite_file, symbols, u32)

IP_BASE = 0x06002000
IP_SIZE = 0x2000                  # DHIP.BIN: the IP's code ends at 0xE2F; the header's 0x1000 becomes 0x2000
MAILBOX = 0x06003FF8
HOOK_BASE = 0x06002E40
GAME_BASE = 0x06004000
GAME_MD5 = "a61f8d27fcf808efa87812f8c0878ebd"
IP_JUMP_LIT = 0xE2C               # the IP's code ends `jsr` through this literal (0.BIN's entry)
IP_SIZE_FIELD = 0xE0
GAME_DIR, INFO_DIR, IP_FILE = "DH", "DHINFO", "DHIP.BIN"
GAME_ID = 0x00444801
TITLE = "DIE HARD ARCADE"
GAME_FILE = "0.BIN"
GFS_NDIR = 200                    # the game's GFS_LoadDir table (0x06009DAE)

REL = (                           # (offset literal, the address it is added to, stock target, hook symbol)
    (0x0602A028, 0x06029FC4, 0x060158C8, "_hook_vbo_pad"),   # the vblank-out's call of the pad read
    (0x0601597C, 0x060158E6, 0x0604F114, "_hook_getper"),    # the pad read's SBL per-get
)
WAIT = 0x06029E24                 # the frame wait: its first 12 bytes become mov.l @(4,pc),r0; jmp @r0; nop; nop; .long
WAIT_STOCK = bytes.fromhex("2fe6e500d215e301d4156753")


def main():
    a = parse_args(HERE / "build" / "hook.bin", "SBDHL", "stock boot with the hook, no XBAND layout")
    disc = Disc(a.cue)
    disc.check_flat()
    grec, game = disc.file(GAME_FILE)
    if md5(game) != GAME_MD5:
        raise SystemExit("0.BIN is not the MK-81057 V1.001 one this patch was written for")
    disc.check_ecc(grec[2])

    sysip = disc.ip(IP_SIZE)
    if u32(sysip, IP_FIRST_READ) != GAME_BASE or u32(sysip, IP_JUMP_LIT) != GAME_BASE:
        raise SystemExit("IP first-read address / jmp literal are not the ones this patch was written for")
    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    if sym["_hook_wait"] != HOOK_BASE or sym["_hook_end"] > MAILBOX or sym["_bss_end"] > IP_BASE + 0x800:
        raise SystemExit("hook does not sit in the IP tail (%08X-%08X)" % (HOOK_BASE, sym["_hook_end"]))
    dhip = bytearray(sysip)
    put_hook(dhip, HOOK_BASE - IP_BASE, hook, HOOK_BASE - IP_BASE - 0x10)
    put32(dhip, IP_JUMP_LIT, sym["_hook_boot"])
    put32(dhip, IP_SIZE_FIELD, IP_SIZE)
    if a.plain:
        sysip = dhip
    else:
        put32(sysip, IP_FIRST_READ, LOADER_ADDR)
        put32(sysip, IP_JUMP_LIT, LOADER_ADDR)
    disc.write_ip(sysip)

    for lit, pc4, old, name in REL:
        off = lit - GAME_BASE
        if (pc4 + u32(game, off)) & 0xFFFFFFFF != old:
            raise SystemExit("bsrf literal at %08X does not reach %08X" % (lit, old))
        game[off:off + 4] = struct.pack(">i", sym[name] - pc4)
    off = WAIT - GAME_BASE
    if game[off:off + 12] != WAIT_STOCK:
        raise SystemExit("the frame wait at %08X is not the stock one" % WAIT)
    game[off:off + 12] = bytes.fromhex("d001402b00090009") + struct.pack(">I", sym["_hook_wait"])
    rewrite_file(disc.t1, grec, game)

    if a.plain:
        print("wrote        %s" % disc.write(a.outdir, a.name))
        print("plain        hook %d bytes at %08X in the system IP, jmp -> %08X" % (len(hook), HOOK_BASE,
                                                                                    sym["_hook_boot"]))
        return

    if disc.first() != GAME_FILE:
        raise SystemExit("0.BIN is not the root's first file")
    if 2 + len(disc.names()) > GFS_NDIR:
        raise SystemExit("the game's files would not all fit the game's directory table")
    # The root holds our entries only, as H7's does: the game's GFS reads the directory it was booted from, DH/.
    blobs = front.blobs(a)
    disc.cut()
    disc.lay_out(blobs, GAME_DIR, INFO_DIR, IP_FILE, dhip, GAME_ID, TITLE)
    cue = disc.write(a.outdir, a.name)
    print("wrote        %s" % cue)
    check = finish(a, cue, blobs, IP_FILE, dhip, GAME_DIR, GAME_FILE)
    assert check.file(GAME_FILE, GAME_DIR)[1] == game, "verify failed (game)"
    print("DHIP.BIN     hook %d bytes at %08X (to %08X), mailbox %08X, jmp %08X -> %08X" % (
        len(hook), HOOK_BASE, sym["_hook_end"], MAILBOX, GAME_BASE, sym["_hook_boot"]))
    for lit, pc4, old, name in REL:
        print("0.BIN        bsrf literal %08X: %08X -> %08X (%s)" % (lit, old, sym[name], name[1:]))
    print("0.BIN        frame wait %08X -> %08X" % (WAIT, sym["_hook_wait"]))
    disc.print_layout()
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
