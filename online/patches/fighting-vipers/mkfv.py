#!/usr/bin/env python3
"""Build a copy of Fighting Vipers (USA) laid out the way the boot files boot a game, with the network pad hook.

  mkfv.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBFV] [--plain]

mkfm.py's layout: root `0` = LOADER.BIN (the IP's first read and its jmp literal 0xE28
now 0x00280000), XBMAP.BIN, FLD_KNL.BIN, FVIP.BIN (the game's IP, its first 0x2000 bytes, with the hook in its tail
and its jmp to AAFV.BIN through hook_boot), FVINFO/{GAMEINFO.BIN, XBLIBNET.BIN}, XBAND/{XBAND.BIN, DRAMDB.BIN,
XBAND.DAT}; the game's 180 files stay in the root and are listed again in FV/ (the stock root's sectors, AAFV.BIN
first: FLD_KNL loads the game directory's first file), so the game finds them whichever directory its GFS reads.
mkdisc.py --mailbox 06003FFC --save FVIPER_ON:002FC000:C10 then puts the switchboard in XBAND.BIN.
--plain keeps the stock boot (the system IP loads AAFV.BIN itself) with the hook in the system IP's tail: a
disc for single-console probes with no modem; the hook then plays as the stock game.
Never writes to SRC.
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
from apart import apart  # noqa: E402
import onlinesave  # noqa: E402
from fightcode import edit, own_random, whole_hits  # noqa: E402
from disclayout import (IP_FIRST_READ, LOADER_ADDR, Disc, finish, md5, parse_args, patch_lits,  # noqa: E402
                        print_lits, put32, put_hook, rewrite_file, symbols, u32)

IP_BASE = 0x06002000
IP_SIZE = 0x2000                  # FMIP.BIN: the IP's code ends at 0xE2B; the header says 0x8000, all zero past it
MAILBOX = 0x06003FF8
HOOK_BASE = 0x06002E40
GAME_BASE = 0x06004000
GAME_MD5 = "748be22aa0b78ca23ef05ff3da6a93da"     # AAFV.BIN
GAME_FILE = "AAFV.BIN"
IP_JUMP_LIT = 0xE28               # the IP's code ends `jmp` through this literal (AAFV.BIN's entry)
GAME_DIR, INFO_DIR, IP_FILE = "FV", "FVINFO", "FVIP.BIN"
GAME_ID = 0x00465601
TITLE = "FIGHTING VIPERS"

LITS = (                          # (literal, stock value, hook symbol), in AAFV.BIN
    (0x060226B8, 0x0602BA24, "_hook_pad"),          # the main loop's pad update
    (0x0605F3B0, 0x06028D08, "_hook_title_init"),   # the state table: the title's init
    (0x06030570, 0x06000358, "_hook_bup_init_ptr"),  # BUP_Init, at boot
    (0x06022B90, 0x0603109C, "_hook_vbl"),          # the boot's vblank list entry: the play-time callback
) + tuple((a, 0x06000354, "_hook_bup_tbl") for a in (   # the BIOS backup RAM table, in the save module and a menu
    0x060306D4, 0x060308B8, 0x06030A7C, 0x06030DA8, 0x06030E10, 0x06030E6C, 0x06030F7C, 0x06030FE8, 0x06031044,
    0x06031098, 0x06031730, 0x0603DBD0))
# What hook.c's set_stock() changes in a session, with the stock values it puts back (test_mkfv checks hook.c's tables):
# the disc must hold them, in AAFV.BIN or SELEPROG.BIN (at 0x05C78000 from boot on).
SELEPROG, SELEPROG_BASE = "SELEPROG.BIN", 0x05C78000
SESSION_WORDS = ((0x06029112, 0x8B17), (0x060228F2, 0x6441), (0x060228F0, 0xD406), (0x06057C38, 0xB064),
                 (0x0603109E, 0x6110), (0x0603109C, 0xD10B))
SESSION_LITS = tuple((a, 0x060FFC22) for a in (
    0x0601E0A8, 0x0601F570, 0x0601F63C, 0x0602475C, 0x060247D4, 0x0602ED20, 0x06035808, 0x06035AC8, 0x06035C1C,
    0x06036450, 0x060386DC, 0x0603A7E8, 0x060402D0, 0x06042A58,
    0x05C780A4, 0x05C78CD4, 0x05C79888, 0x05C7993C, 0x05C7996C)) + tuple((a, 0x06058C18) for a in (
        0x0602BA70, 0x0602BAD8, 0x0603A138, 0x0603E054, 0x0603ECDC, 0x06042EF4, 0x05C79C24, 0x05C79DC8)) + (
    (0x06037A4C, 0x060956C8), (0x06037A58, 0x060956C8))
# Fight work the game gives both SH-2s with no wait between; here one SH-2 does both fighters in turn.
EDITS = (                         # AAFV.BIN: (address, its words, ours)
    (0x0602191A, "C612 E130 D20E 1010 1021 700C C212 6C73 B01E 6D83",  # the walls: P1, P2, then r12 and r13 as before
                 "6C73 B025 6D83 B020 0009 2DCA 2CDA 2DCA 0009 0009"),
    (0x06004C26, "C612 E130 D246 1010 1021 700C C212",                 # the hit spheres: P2's, then on to P1's;
                 "E1A4 4108 E011 8012 BF81 0009 0009"),                    # the cache emptied first: the slave moved P2
    # The hit test's second pass, as in Megamix: its own rows for each SH-2, then the hits by column made whole.
    (0x0600898C, "DB0D ED54", "DB0D ED50"),                                # the master's: rows 20, 18, ...
    (0x060089C4, "00200000", "00100000"),
    (0x06008A00, "DB0F ED50", "DB0F ED54"),                                # the slave's: rows 21, 19, ...
    (0x06008A40, "00100000", "00200000"),
    (0x06008908, "D00D 2032 D10D", "D00D 400B 0009"),
    (0x06008940, "06068F40", "060040F0"),
    whole_hits(0x060E0128, 0x06009328, 0x060E00D0, 0x06067294),
    (0x0600C814, "D006 6000 2008 8BFB", "E1A4 4108 E011 8012"),        # P2's step empties the slave's cache first,
)                                                                          # in place of a wait on a flag always 0 by then
# Each fighter's step reads the other in a copy from just before both; the copies lie in the text windows' heap.
FIGHTERS = 0x060627D4, 0x060646D4
STEPS = dict(before=0x0600C688, step=0x0600C838, done=0x060FFFD2, fighters=FIGHTERS, copies=(0x0606A70C, 0x0606A80C),
             was=0x0606C000, pointer=0x60, spans=((0, 0x100), (0x560, 0x570), (0x1DB0, 0x1E10)), counted=None,
             given=((0x20, "l"), (0x28, "l")), replay=(0x060139B6, 0x06016BC0, (0xF0, 0x100)))
APART, APART_LABELS = apart(0x0606C040, (0x0600C7C4, 0x0600C800, 0x0600C82C, 0x06016B04, 0x06016834, 0x06016F88), **STEPS)
EDITS += APART
SAVE_STAGE, SAVE_MAX = 0x002FC000, 0xC10           # mkdisc.py --save FVIPER_ON:002FC000:C10; hook.c SAVE_STAGE
SAVE_NAME, RETAIL_SAVE = b"FVIPER_ON", b"FVIPER_MAST"
SAVE_NAME_AT = 0x0603049C                          # the save module's name string for the options and unlocks file
DEFAULT_FILE = "BACKUP.BIN"                        # loaded to 0x00200000 at boot: its first 0xC10 bytes are the save
UNLOCKS = (                       # BACKUP.BIN, the boot's save image before any read
    (0x080, bytes.fromhex("00FF"), bytes.fromhex("87FF")),           # fighters: + Mahler, bit 9, Kumachan, B.M.
    (0x048, bytes(4), (200).to_bytes(4, "big")),                     # the count Kumachan (50) and an option (200) need
    (0xAF0, bytes(2), (300).to_bytes(2, "big")),                     # the count another option needs (300)
)


def stock_words(game, seleprog):
    """Each SESSION_WORDS / SESSION_LITS address not holding its stock value (an empty list: the disc is right)."""
    bad = []
    for at, v in SESSION_WORDS + SESSION_LITS:
        blob, base = (seleprog, SELEPROG_BASE) if at < GAME_BASE else (game, GAME_BASE)
        n = 2 if (at, v) in SESSION_WORDS else 4
        if int.from_bytes(blob[at - base:at - base + n], "big") != v:
            bad.append(at)
    return bad


def edits(sym):
    """AAFV.BIN's edits; the slave SH-2's random state is hook.c's G.seed."""
    return EDITS + own_random(0x06057D04, 0x06057ED0, sym["_G"])


def main():
    a = parse_args(HERE / "build" / "hook.bin", "SBFV", "stock boot with the hook, no H2H layout")
    disc = Disc(a.cue)
    disc.check_flat()
    grec, game = disc.file(GAME_FILE)
    if md5(game) != GAME_MD5:
        raise SystemExit("AAFV.BIN is not the MK-81041 V2.000 one this patch was written for")
    seleprog = disc.file(SELEPROG)[1]
    if stock_words(game, seleprog):
        raise SystemExit("session patch sites do not hold their stock values: %s" %
                         " ".join("%08X" % a for a in stock_words(game, seleprog)))
    disc.check_ecc(grec[2])
    onlinesave.rename(game, SAVE_NAME_AT - GAME_BASE, RETAIL_SAVE, SAVE_NAME)
    brec, bup = disc.file(DEFAULT_FILE)
    onlinesave.poke(bup, UNLOCKS)
    rewrite_file(disc.t1, brec, bup)

    sysip = disc.ip(IP_SIZE)
    if u32(sysip, IP_FIRST_READ) != GAME_BASE or u32(sysip, IP_JUMP_LIT) != GAME_BASE:
        raise SystemExit("IP first-read address / jmp literal are not the ones this patch was written for")
    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    if sym["_hook_pad"] != HOOK_BASE or sym["_hook_end"] > MAILBOX:
        raise SystemExit("hook does not sit in the IP tail (%08X-%08X)" % (HOOK_BASE, sym["_hook_end"]))
    fvip = bytearray(sysip)
    put_hook(fvip, HOOK_BASE - IP_BASE, hook, HOOK_BASE - IP_BASE - 0x10)
    put32(fvip, IP_JUMP_LIT, sym["_hook_boot"])
    if a.plain:
        sysip = fvip
    else:
        put32(sysip, IP_FIRST_READ, LOADER_ADDR)
        put32(sysip, IP_JUMP_LIT, LOADER_ADDR)
    disc.write_ip(sysip)
    patch_lits(game, GAME_BASE, LITS, sym)
    edit(game, GAME_BASE, GAME_FILE, edits(sym))
    rewrite_file(disc.t1, grec, game)

    if a.plain:
        print("wrote        %s" % disc.write(a.outdir, a.name))
        print("plain        hook %d bytes at %08X in the system IP, jmp -> %08X" % (len(hook), HOOK_BASE,
                                                                                    sym["_hook_boot"]))
        return

    stock = disc.names()
    if stock[0] != GAME_FILE:
        raise SystemExit("%s is not the root's first file" % GAME_FILE)
    # The library's entries before the game's files: FLD_KNL opens FV/ by fid; the game's GFS_Init table holds 256
    # records of the 187 here.
    blobs = front.blobs(a)
    disc.cut()
    disc.lay_out(blobs, GAME_DIR, INFO_DIR, IP_FILE, fvip, GAME_ID, TITLE,
                 order=lambda ours, stock: ["0"] + ours + stock)
    cue = disc.write(a.outdir, a.name)
    print("wrote        %s" % cue)
    check = finish(a, cue, blobs, IP_FILE, fvip, GAME_DIR, GAME_FILE)
    assert check.names(GAME_DIR) == stock, "verify failed (FV/)"
    assert check.file(GAME_FILE, GAME_DIR)[1] == game, "verify failed (game)"
    assert check.file(GAME_FILE)[1] == game, "verify failed (root game)"
    assert check.file(DEFAULT_FILE)[1] == bup, "verify failed (BACKUP.BIN)"
    print("FVIP.BIN     hook %d bytes at %08X (bss to %08X), mailbox %08X, jmp %08X -> %08X" % (
        len(hook), HOOK_BASE, sym["_hook_end"], MAILBOX, GAME_BASE, sym["_hook_boot"]))
    print_lits(GAME_FILE, LITS, sym)
    print("%-12s fight code edited at %s" % (GAME_FILE, ", ".join("%08X" % e[0] for e in edits(sym))))
    print("save         %s (retail %s); BACKUP.BIN unlocked at %s" % (
        SAVE_NAME.decode(), RETAIL_SAVE.decode(), ", ".join("+%03X" % e[0] for e in UNLOCKS)))
    disc.print_layout()
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
