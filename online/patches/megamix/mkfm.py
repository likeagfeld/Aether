#!/usr/bin/env python3
"""Build a copy of Fighters Megamix (USA) laid out as an online disc, with the network pad hook.

  mkfm.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBMEGA] [--plain]

The layout is the one mkgh.py builds for Guardian Heroes: root `0` = LOADER.BIN (the
IP's first read and its jmp literal 0xE28 now 0x00280000), XBMAP.BIN, FLD_KNL.BIN, FMIP.BIN (the game's IP, its
first 0x2000 bytes, with the hook in its tail and its jmp to 1ST_READ.DAT through hook_boot), FMINFO/{GAMEINFO.BIN,
XBLIBNET.BIN}, XBAND/{XBAND.BIN, DRAMDB.BIN, XBAND.DAT}; the game's files stay in the root and are listed again in
FM/ (1ST_READ.DAT first: FLD_KNL loads the game directory's first file), so the game finds them whichever directory
its GFS reads. mkdisc.py --mailbox 06003FFC then puts the switchboard in XBAND.BIN.
--plain keeps the stock boot (the system IP loads 1ST_READ.DAT itself) with the hook in the system IP's tail: a
disc for single-console probes with no modem; the hook then plays as the stock game.
Never writes to SRC.
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
from apart import apart  # noqa: E402
from sh2asm import assemble  # noqa: E402
import onlinesave  # noqa: E402
from disclayout import (IP_FIRST_READ, LOADER_ADDR, Disc, finish, md5, parse_args,  # noqa: E402
                        patch_lits, print_lits, put32, put_hook, rewrite_file, symbols, u32)

IP_BASE = 0x06002000
IP_SIZE = 0x2000                  # FMIP.BIN: the IP's code ends at 0xE2B; the header says 0x8000, all zero past it
MAILBOX = 0x06003FF8
HOOK_BASE = 0x06002E40
GAME_BASE = 0x06004000
GAME_MD5 = "4daea65694c29511d9bef8af5ef8cbb9"
IP_JUMP_LIT = 0xE28               # the IP's code ends `jmp` through this literal (1ST_READ.DAT's entry)
GAME_DIR, INFO_DIR, IP_FILE = "FM", "FMINFO", "FMIP.BIN"
GAME_FILE, DEFAULT_FILE = "1ST_READ.DAT", "BUP_DATA.DAT"
GAME_ID = 0x00464D01
TITLE = "FIGHTERS MEGAMIX"

LITS = (                          # (literal, stock value, hook symbol)
    (0x06020124, 0x0602F168, "_hook_pad"),       # the main loop's pad update
    (0x06020128, 0x0602F0AC, "_hook_types"),     # the main loop's port types
    (0x0602824C, 0x0602F0AC, "_hook_types"),
    (0x0603F594, 0x0602F0AC, "_hook_types"),
    (0x06028064, 0x0602F1B8, "_hook_padcopy"),
    (0x06028054, 0x0602F0FC, "_hook_presence"),
    (0x060292FC, 0x0602F0FC, "_hook_presence"),
    (0x06038C34, 0x0602F0FC, "_hook_presence"),
    (0x0603F830, 0x0602F0FC, "_hook_presence"),
    (0x060206AC, 0x060272E4, "_hook_title_init"),  # the state table: the title's init
    (0x06034940, 0x06053618, "_hook_bup_selpart"),  # the save module's backup RAM calls (SBL BUP wrappers)
    (0x06034BBC, 0x06053660, "_hook_bup_format"),
    (0x0603475C, 0x060536A0, "_hook_bup_stat"),
    (0x0603506C, 0x060536A0, "_hook_bup_stat"),
    (0x06034AF0, 0x060536F0, "_hook_bup_write"),
    (0x06034B18, 0x06053748, "_hook_bup_read"),
    (0x06034B98, 0x06053798, "_hook_bup_delete"),
    (0x06035148, 0x06053798, "_hook_bup_delete"),
    (0x06034B6C, 0x060537E0, "_hook_bup_dir"),
    (0x0603517C, 0x060537E0, "_hook_bup_dir"),
    (0x060351CC, 0x060537E0, "_hook_bup_dir"),
    (0x06034AE4, 0x060538CC, "_hook_bup_setdate"),
)
# Fight work the game gives both SH-2s with no wait between; here one SH-2 does both fighters in turn.
EDITS = (                         # 1ST_READ.DAT: (address, its words, ours)
    (0x0601F5DE, "C612 E130 D20B 1010 1021 700C C212 B017 0009",       # the walls: P1, P2, then r12 and r13 as before
                 "B01E 0009 B019 0009 2DCA 2CDA 2DCA 0009 0009"),
    (0x06004A6A, "C612 E130 D24E 1010 1021 700C C212",                 # the hit spheres: P2's, then on to P1's;
                 "E1A4 4108 E011 8012 BE7B 0009 0009"),                    # the cache emptied first: the slave moved P2
    # The hit test's second pass: each SH-2 reads the rows of the first pass that it wrote itself.
    (0x06007DCC, "DB0D ED54", "DB0D ED50"),                                # the master's: rows 20, 18, ...
    (0x06007E04, "00200000", "00100000"),
    (0x06007E40, "DB0F ED50", "DB0F ED54"),                                # the slave's: rows 21, 19, ...
    (0x06007E80, "00100000", "00200000"),
    # After its wait the master sets each hit's bit by column again: both SH-2s or into those longs with no lock. In place
    # of a counter nothing reads, and of two more dead copy routines.
    (0x06007D44, "D00E 2032 D10E", "D00E 400B 0009"),
    (0x06007D80, "06069C2C", "060040F0"),
    (0x060040F0, "6751 4610 2475 8FFB 75FE 000B 0009 6755 4610 2471 8FFB 7402 000B 0009 3540 890E E700 3670 890B 6763"
                 "3546 8D0A 4609 357C 347C 75FC 6752 4610 2476 8FFB 75FC 000B 0009 6756",
                 "D40C D20D D50D E716 E601 6146 6026 2008 890A 6353 2118 8907 4101 8B02 6032 206B 2302 2118 8FF8 7304"
                 "4710 8FEE 4600 D104 000B 0009 260E 1134 0600 8AE8 260E 10DC 0606 9A74"),
    # slRandom goes to vf2_rand (patches/virtua-fighter-2/hook.c) in copy routines that nothing calls: the slave SH-2,
    # which does player 2's step, draws from its own state.
    (0x0605B6FA, "C6CF", "412B"),
    (0x0605B8C4, "41C64E6D", "060040A8"),
    (0x060040A8, "3540 890C E700 3670 8909 3546 8909 356C 346C 75FF 6750 4610 2474 8FFB 75FF 000B 0009 6754 4610 2470"
                 "8FFB 7401 000B 0009 3540 890E E700 3670 890B 6763 3546 8D0A 4601 357C",
                 "E0E0 6002 4028 4000 8907 D10C C6CF 0017 D10B 001A 301C A009 C2CF D10A 6012 D107 0017 D107 001A 301C"
                 "D106 2102 6109 4029 431A 4100 E100 000B 301E 0009 41C6 4E6D 0000 3039"),
)
# Each fighter's step reads the other in a copy from just before both; the copies lie in the text windows' heap.
FIGHTERS = 0x060654D8, 0x060672D8
STEPS = dict(before=0x0600D0C8, step=0x0600D288, done=0x060FFFD2, fighters=FIGHTERS, copies=(0x0606CC30, 0x0606CD40),
             was=0x0606E1D0, pointer=0x58, spans=((0, 0x110), (0x560, 0x570), (0x650, 0x660), (0x19B0, 0x1A30)),
             counted=(0x50, 0x52, 2, 1), given=((0x20, "l"), (0x28, "l"), (0x65E, "b")),
             replay=(0x06015304, 0x06018388, (0xF0, 0x110)))
APART, APART_LABELS = apart(0x0606E200, (0x0600D20C, 0x0600D248, 0x0600D27C, 0x060182F0, 0x0601800C, 0x06018660), **STEPS)
# hook.c's state check, here because the hook has no room: slRandom's state, the loops, the mode, and in a fight (mode 8)
# where each fighter stands (+0xC, +0x14), his move and its frame number (+0x50), past the cache.
STATE_AT = 0x0606E500
STATE = """
      mov.l =0x060FFF3C,r1
      mov.l @r1,r0
      mov.l =0x060E1070,r1
      mov.l @r1,r1
      xor r1,r0
      mov.l =0x060E105C,r1
      mov.l @r1,r1
      mov r1,r2
      shll16 r2
      shll8 r2
      xor r2,r0
      mov #8,r2
      cmp/eq r2,r1
      bf out
      mov.l =0x260654D8,r1
      mov #1,r3
fighter: mov.l @(12,r1),r2
      mov.l @(20,r1),r4
      add r4,r2
      add #64,r1
      mov.l @(16,r1),r4
      add r4,r2
times: add r2,r0
      dt r3
      bf times
      mov.l =0x260672D8,r2
      cmp/hs r2,r1
      bt out
      mov r2,r1
      bra fighter
      mov #3,r3                 ; player 2 three times
out:  rts
      nop
"""
EDITS += APART
EDITS += ((0x0600CCA8, "2000", "04C0"),)          # the heap's clearing at start-up (0x0600CC88) stops short of the copies
SLAVE_STATE_AT = 0x060040EC       # the routine's pointer to the slave's state: hook.c's G.seed, past the cache
SAVE_ADDR, SAVE_MAX = 0x06003A58, 0x574           # hook.c's session save; mkdisc.py --save FIGHTERS_ON:06003A58:574
SAVE_NAME, RETAIL_SAVE = b"FIGHTERS_ON", b"FIGHTERS_MM"
SAVE_NAME_AT = 0x060345E0                          # the save module's name string
UNLOCKS = (                       # BUP_DATA.DAT, the boot's save image before any read: every fighter, course and extra
    (0x0A8, bytes.fromhex("07FF85FF"), bytes.fromhex("FFFFFFFF")),     # fighters (the select reads -1 as all)
    (0x102, bytes.fromhex("060F"), bytes.fromhex("FFFF")),             # options rows (the game's own 23-press code)
    (0x104, bytes(2), bytes.fromhex("01FF")),                          # courses cleared: E-I listed, as after all nine
    (0x185, bytes(4), bytes.fromhex("01010101")),                      # the four extras the unlock checks set
)


def state_check():
    """hook.c calls it: an unsigned long function with no arguments."""
    code = assemble(STATE_AT, STATE)[0]
    return ((STATE_AT, "00" * len(code), code.hex()),)


EDITS += state_check()


def edits(sym):
    return EDITS + ((SLAVE_STATE_AT, "347C 75FC", "%08X" % (sym["_G"] + 0x20000000)),)


def edit(game, edits):
    """Every edit's stock words are checked before any is written."""
    edits = [(at, bytes.fromhex(old), bytes.fromhex(new)) for at, old, new in edits]
    for at, old, new in edits:
        if len(old) != len(new) or game[at - GAME_BASE:at - GAME_BASE + len(old)] != old:
            raise SystemExit("%s at %08X does not hold the words this patch was written for" % (GAME_FILE, at))
    for at, _, new in edits:
        game[at - GAME_BASE:at - GAME_BASE + len(new)] = new


def main():
    a = parse_args(HERE / "build" / "hook.bin", "SBMEGA", "stock boot with the hook, no XBAND layout")
    disc = Disc(a.cue)
    disc.check_flat()
    grec, game = disc.file(GAME_FILE)
    if md5(game) != GAME_MD5:
        raise SystemExit("1ST_READ.DAT is not the MK-81073 V1.004 one this patch was written for")
    disc.check_ecc(grec[2])
    onlinesave.rename(game, SAVE_NAME_AT - GAME_BASE, RETAIL_SAVE, SAVE_NAME)
    brec, bup = disc.file(DEFAULT_FILE)
    onlinesave.poke(bup, UNLOCKS)
    rewrite_file(disc.t1, brec, bup)

    sysip = disc.ip(IP_SIZE)
    if u32(sysip, IP_FIRST_READ) != GAME_BASE or u32(sysip, IP_JUMP_LIT) != GAME_BASE:
        raise SystemExit("IP first-read address / jmp literal are not the ones this patch was written for")
    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    if SAVE_ADDR + 8 + 36 + SAVE_MAX > MAILBOX:
        raise SystemExit("the shared save block runs into the mailbox")
    if sym["_hook_pad"] != HOOK_BASE or sym["_hook_end"] > SAVE_ADDR:
        raise SystemExit("hook does not sit in the IP tail (%08X-%08X)" % (HOOK_BASE, sym["_hook_end"]))
    fmip = bytearray(sysip)
    put_hook(fmip, HOOK_BASE - IP_BASE, hook, HOOK_BASE - IP_BASE - 0x10)
    put32(fmip, IP_JUMP_LIT, sym["_hook_boot"])
    if a.plain:
        sysip = fmip
    else:
        put32(sysip, IP_FIRST_READ, LOADER_ADDR)
        put32(sysip, IP_JUMP_LIT, LOADER_ADDR)
    disc.write_ip(sysip)
    patch_lits(game, GAME_BASE, LITS, sym)
    edit(game, edits(sym))
    rewrite_file(disc.t1, grec, game)

    if a.plain:
        print("wrote        %s" % disc.write(a.outdir, a.name))
        print("plain        hook %d bytes at %08X in the system IP, jmp -> %08X" % (len(hook), HOOK_BASE,
                                                                                    sym["_hook_boot"]))
        return

    if disc.first() != GAME_FILE:
        raise SystemExit("1ST_READ.DAT is not the root's first file")
    # The game's files before the library's entries: its GFS reads at most 12 records of the root (its GFS_Init table).
    blobs = front.blobs(a)
    disc.cut()
    disc.lay_out(blobs, GAME_DIR, INFO_DIR, IP_FILE, fmip, GAME_ID, TITLE,
                 order=lambda ours, stock: ["0"] + stock + ours)
    cue = disc.write(a.outdir, a.name)
    print("wrote        %s" % cue)
    check = finish(a, cue, blobs, IP_FILE, fmip, GAME_DIR, GAME_FILE)
    assert check.file(GAME_FILE, GAME_DIR)[1] == game, "verify failed (game)"
    assert check.file(GAME_FILE)[1] == game, "verify failed (root game)"
    assert check.file(DEFAULT_FILE)[1] == bup, "verify failed (BUP_DATA.DAT)"
    print("FMIP.BIN     hook %d bytes at %08X (bss to %08X), mailbox %08X, jmp %08X -> %08X" % (
        len(hook), HOOK_BASE, sym["_hook_end"], MAILBOX, GAME_BASE, sym["_hook_boot"]))
    print_lits(GAME_FILE, LITS, sym)
    print("%-12s fight code edited at %s" % (GAME_FILE, ", ".join("%08X" % e[0] for e in edits(sym))))
    print("save         %s (retail %s); BUP_DATA.DAT unlocked at %s" % (
        SAVE_NAME.decode(), RETAIL_SAVE.decode(), ", ".join("+%03X" % e[0] for e in UNLOCKS)))
    disc.print_layout()
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
