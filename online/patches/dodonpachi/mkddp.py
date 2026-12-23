#!/usr/bin/env python3
"""Build DoDonPachi (Japan) as a lockstep disc with the co-op hook (two players, the horizontal game 01AAAAAA.BIN).

  mkddp.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBDDP] [--plain]

Track 01 keeps every stock sector in place; the stock root becomes the game directory DD/, and after the last data
sector come the path tables, a one-sector root (`0` = LOADER.BIN, FLD_KNL.BIN, DDIP.BIN, XBMAP.BIN, DD/, DDINFO/,
XBAND/), DDINFO/{GAMEINFO.BIN, XBLIBNET.BIN} and XBAND/{XBAND.BIN, DRAMDB.BIN, XBAND.DAT}. The track grows, so the
audio tracks and the 12 DD/ records that point into them (ZBGM*) move by as many sectors. DDIP.BIN is the game's IP
grown to 0x2000 bytes with the hook at 0x06003300 and its jsr to 00AAAAAA.BIN through hook_boot; 01AAAAAA.BIN is
patched in place, and 00AAAAAA.BIN (DD/'s first file: FLD_KNL loads it, and it loads 01AAAAAA.BIN by name) only in its
backup RAM check's save name.
mkdisc.py --mailbox 06003FFC --save DODONPAC_ON:002FC000:1C0 then puts the switchboard in XBAND.BIN. --plain: the stock
layout with the grown IP as the system IP (one-console probes, no modem). Never writes to SRC.
"""

import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
import onlinesave  # noqa: E402
from disclayout import (IP_FIRST_READ, LOADER_ADDR, USER, Disc, finish, md5, parse_args,  # noqa: E402
                        patch_lits, print_lits, put32, put_hook, rewrite_file, symbols, u32)

T1_MD5 = "52a1db1f0a2f60b8dc19e96a0ef39203"
LOADER_FILE = "00AAAAAA.BIN"      # FLD_KNL loads it to 0x06004000; it loads GAME_FILE by name
LOADER_MD5 = "212c0808a04506115e832bc72ecf78a5"
LOADER_NAME_AT = 0x06004D38       # the name the loader's backup RAM check (0x06004D44) looks for
GAME_FILE = "01AAAAAA.BIN"        # the horizontal game (01ABCDEF.BIN, the vertical one, stays stock)
GAME_MD5 = "9186e76b2056fd7a690a47c1a9952031"
GAME_BASE = 0x06004000
IP_BASE = 0x06002000
IP_SIZE = 0x2000
IP_SIZE_FIELD, IP_SIZE_STOCK = 0xE0, 0x127C
IP_JUMP_LIT = 0xFB4               # the IP's own boot code ends `jsr` through this literal (00AAAAAA.BIN's entry)
IP_WORK_END = 0x060032E8          # that code's work RAM (0x06003270-0x060032E7): the hook starts past it
HOOK_BASE = 0x06003300
MAILBOX = 0x06003FF8
BSS_BASE = 0x06002100
SAVE_ADDR, SAVE_MAX = 0x06002300, 0x1C0     # hook.c LS_SAVE_AT / LS_SAVE_MAX
SAVE_STAGE = 0x002FC000                                             # mkdisc.py --save DODONPAC_ON:002FC000:1C0
GAME_WORD = 0x06002500            # 01AAAAAA.BIN's main stores 0x060007F0 here: the save must end before it
SAVE_NAME, RETAIL_SAVE = b"DODONPAC_ON", b"DODONPACHIS"
SAVE_NAME_AT = 0x06022DB0         # the name the save code passes to BUP Dir, Read and Write
GAME_DIR, INFO_DIR = "DD", "DDINFO"
IP_FILE = "DDIP.BIN"
GAME_ID = 0x00444401
TITLE = "DODONPACHI"
LITS = (                          # (literal in 01AAAAAA.BIN, stock value, hook symbol)
    (0x06004024, 0x0601F260, "_hook_main"),         # crt0's jump to main
    (0x0601F4C4, 0x0601F9B0, "_hook_step"),         # the main loop's first call: the step
    (0x06024510, 0x06023F74, "_hook_poll"),         # the frame's poll of the background read
    (0x060240D8, 0x06000358, "_hook_bup_init_ptr"),  # BUP_Init, in the BUP wrapper
    (0x060241B0, 0x06000354, "_hook_bup_tbl"),       # the BIOS backup RAM table: SetDate, Write
    (0x060242E0, 0x06000354, "_hook_bup_tbl"),       # Stat, Dir, Verify
    (0x06024358, 0x06000354, "_hook_bup_tbl"),       # Dir, Read
)
SGL_PER_PTR = 0x06005718          # SGL's Smpc_Peripheral: the game's 28 pool words for it read through hook_per
PER_LITS = (0x0601F998, 0x0601FB3C, 0x06020BC0, 0x06023140, 0x060232E0, 0x060244A4, 0x0602487C, 0x0602DA00,
            0x0602DBB8, 0x0602E07C, 0x0602E210, 0x060303E4, 0x06030C30, 0x0603108C, 0x06038F1C, 0x06039040,
            0x0603D8D4, 0x0603E108, 0x0603E214, 0x06042FB4, 0x060452B8, 0x060453E4, 0x0604559C, 0x0604CA7C,
            0x06050074, 0x0605015C, 0x06050238, 0x0606E418)
SESSION_CODE = (                  # what hook.c's patch() changes in a session: (address, stock bytes)
    (0x060231A0, bytes.fromhex("8b01")),             # bf to the A+B+C+Start reset
    (0x06022B1C, bytes.fromhex("ea01")),             # OPTION's exit: the mode changed, re-run the other exe
)


def patch_game(game, sym):
    """01AAAAAA.BIN: the literals to the hook, the online save name; every stock value checked first."""
    if md5(game) != GAME_MD5:
        raise SystemExit("01AAAAAA.BIN is not the T-14419G V1.002 one this patch was written for")
    for addr, stock in SESSION_CODE:
        if bytes(game[addr - GAME_BASE:addr - GAME_BASE + len(stock)]) != stock:
            raise SystemExit("01AAAAAA.BIN at %08X is not %s" % (addr, stock.hex()))
    patch_lits(game, GAME_BASE, LITS + tuple((a, SGL_PER_PTR, "_hook_per") for a in PER_LITS), sym,
               "01AAAAAA.BIN literal %08X does not hold %08X")
    onlinesave.rename(game, SAVE_NAME_AT - GAME_BASE, RETAIL_SAVE, SAVE_NAME)


def patch_loader(loader):
    """00AAAAAA.BIN: its backup RAM check (which can format a device and delete a copy) looks for the online save."""
    if md5(loader) != LOADER_MD5:
        raise SystemExit("00AAAAAA.BIN is not the T-14419G V1.002 one this patch was written for")
    onlinesave.rename(loader, LOADER_NAME_AT - GAME_BASE, RETAIL_SAVE, SAVE_NAME)


def loader_ip(sysip):
    """The system IP of the lockstep layout: its first read and its own jmp both go to LOADER.BIN."""
    for off in (IP_FIRST_READ, IP_JUMP_LIT):
        sysip[off:off + 4] = struct.pack(">I", LOADER_ADDR)


def grow_ip(sysip, hook, sym):
    """The IP at 0x2000 bytes: the hook in its tail, the jsr through hook_boot, the size field 0x2000."""
    if u32(sysip, IP_FIRST_READ) != GAME_BASE or u32(sysip, IP_JUMP_LIT) != GAME_BASE or \
            u32(sysip, IP_SIZE_FIELD) != IP_SIZE_STOCK:
        raise SystemExit("the IP's first read / jsr literal / size are not the ones this patch was written for")
    if sym["_hook_start"] != HOOK_BASE or sym["_hook_end"] > MAILBOX or HOOK_BASE < IP_WORK_END or \
            len(hook) != sym["_hook_end"] - HOOK_BASE:
        raise SystemExit("hook does not sit in the IP tail (%08X-%08X)" % (HOOK_BASE, sym["_hook_end"]))
    if sym["_bss_start"] < BSS_BASE or sym["_bss_end"] > SAVE_ADDR or SAVE_ADDR + 8 + 36 + SAVE_MAX > GAME_WORD:
        raise SystemExit("hook bss / shared save overlap (%08X-%08X, save %08X)" % (
            sym["_bss_start"], sym["_bss_end"], SAVE_ADDR))
    ip = bytearray(sysip[:IP_SIZE])
    put_hook(ip, HOOK_BASE - IP_BASE, hook, IP_SIZE_STOCK)
    put32(ip, IP_JUMP_LIT, sym["_hook_boot"])
    put32(ip, IP_SIZE_FIELD, IP_SIZE)
    return ip


def main(argv=None):
    a = parse_args(HERE / "build" / "hook.bin", "SBDDP", "the stock layout, the grown IP as the system IP", argv)
    disc = Disc(a.cue)
    if md5(disc.t1.data) != T1_MD5:
        raise SystemExit("Track 01 is not the DoDonPachi (Japan) V1.002 one this patch was written for")
    disc.check_ecc(16)
    if disc.first() != LOADER_FILE:
        raise SystemExit("00AAAAAA.BIN is not the root's first file: FLD_KNL loads the game directory's first file")
    lrec, loader = disc.file(LOADER_FILE)
    patch_loader(loader)
    grec, game = disc.file(GAME_FILE)

    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    patch_game(game, sym)
    rewrite_file(disc.t1, lrec, loader)
    rewrite_file(disc.t1, grec, game)
    sysip = disc.ip(16 * USER)
    ddip = grow_ip(sysip, hook, sym)
    if a.plain:
        sysip[:IP_SIZE] = ddip
    else:
        loader_ip(sysip)
    disc.write_ip(sysip)

    bgm = disc.record("ZBGM00")[2]
    if not a.plain:
        blobs = front.blobs(a)
        disc.cut("Track 01 has data after its last file")
        disc.lay_out(blobs, GAME_DIR, INFO_DIR, IP_FILE, ddip, GAME_ID, TITLE, new_tables=True)
    cue = disc.write(a.outdir, a.name)
    if a.plain:
        check = Disc(cue)
        assert check.file(GAME_FILE)[1] == game, "verify failed (01AAAAAA.BIN)"
        assert check.ip(IP_SIZE) == ddip, "verify failed (system IP)"
    else:
        check = finish(a, cue, blobs, IP_FILE, ddip, GAME_DIR, LOADER_FILE)
        assert check.file(LOADER_FILE, GAME_DIR)[1] == loader, "verify failed (DD/00AAAAAA)"
        assert check.file(GAME_FILE, GAME_DIR)[1] == game, "verify failed (DD/01AAAAAA)"
        assert check.record("ZBGM00", GAME_DIR)[2] == bgm + disc.delta, "verify failed (DD/ZBGM00)"
        print("DD/          %d records past Track 01 moved by %d sectors" % (disc.moved, disc.delta))
    print("%-12s hook %d bytes at %08X (to %08X), bss %08X-%08X, save %08X, mailbox %08X, jsr -> %08X" % (
        "system IP" if a.plain else IP_FILE, len(hook), HOOK_BASE, sym["_hook_end"], sym["_bss_start"],
        sym["_bss_end"], SAVE_ADDR, MAILBOX, sym["_hook_boot"]))
    print_lits(GAME_FILE, LITS, sym)
    print("01AAAAAA.BIN %d pool words %08X -> %08X (hook_per)" % (len(PER_LITS), SGL_PER_PTR, sym["_hook_per"]))
    print("save         %s (retail %s), in 01AAAAAA.BIN and 00AAAAAA.BIN" % (SAVE_NAME.decode(), RETAIL_SAVE.decode()))
    print("layout       %s, %d sectors" % ("plain" if a.plain else "lockstep", disc.sectors()))
    print("wrote        %s" % cue)
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
