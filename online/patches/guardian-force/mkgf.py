#!/usr/bin/env python3
"""Build Guardian Force (Japan) as a lockstep disc with the co-op hook (two players, the kernel's frame function).

  mkgf.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBGFORCE] [--plain]

Track 01 keeps every stock sector in place; the stock root becomes the game directory GF/, and after the last data
sector come the path tables, a one-sector root (`0` = LOADER.BIN, FLD_KNL.BIN, GFIP.BIN, XBMAP.BIN, GF/, GFINFO/,
XBAND/), GFINFO/{GAMEINFO.BIN, XBLIBNET.BIN} and XBAND/{XBAND.BIN, DRAMDB.BIN, XBAND.DAT}. No record points past
Track 01 (the music is sequenced; track 2 is the data-disc warning), so only the audio track moves. GFIP.BIN is the
game's IP grown to 0x2000 bytes with the hook at 0x06003310 and its jsr to 0.BIN through hook_boot; 0.BIN (GF/'s first
file: FLD_KNL loads it) is stock; KERNEL.BIN is patched in place (it is reloaded at every return to the title, so the
literals live on the disc). mkdisc.py --mailbox 06003FFC --save GUARDF_ON:002FC000:1D0 then puts the switchboard in
XBAND.BIN. --plain: the stock layout with the grown IP as the system IP (one-console probes, no modem). Never writes to
SRC.
"""

import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
import onlinesave  # noqa: E402
from disclayout import (IP_FIRST_READ, LOADER_ADDR, USER, Disc, finish, md5, parse_args,  # noqa: E402
                        patch_lits, print_lits, put_hook, records, rewrite_file, symbols, u32)

T1_MD5 = "bcfc800d2697f324f4092d0f3c0b1286"
GAME_FILE, GAME_MD5 = "0.BIN", "f453e223e7014ebfb3c56dc66db95fd9"
KERNEL_FILE, KERNEL_MD5 = "KERNEL.BIN", "86247608642fc284b45d8140386500d6"
GAME_BASE = 0x06005000
KERNEL_BASE = 0x06016000
IP_BASE = 0x06002000
IP_SIZE = 0x2000
IP_SIZE_FIELD, IP_SIZE_STOCK = 0xE0, 0x1800
IP_JUMP_LIT = 0xFB4               # the IP's own boot code ends `jsr` through this literal (0.BIN's entry)
IP_WORK_END = 0x06003308          # the IP's boot code, then 0.BIN, write the tail to here: the hook starts past it
HOOK_BASE = 0x06003310
MAILBOX = 0x06003FF8
BSS_BASE = 0x06002100
SAVE_ADDR, SAVE_MAX = 0x060025FC, 0x1D0      # hook.c LS_SAVE_AT / LS_SAVE_MAX
SAVE_HEAD = 44                    # magic, len, own, BupDir
SAVE_STAGE = 0x002FC000                                              # mkdisc.py --save GUARDF_ON:002FC000:1D0
AETHER_STUB = 0x06002800          # Aether's in-game-reset stub (to 0x06002D47): the save must end at it
SAVE_NAME, RETAIL_SAVE = b"GUARDF_ON", b"GUARD_FORCE"
SAVE_NAME_AT = 0x060489F0         # the BupDir name the kernel's save code copies (0x060489D8: the save's three parts)
SAVE_PARTS = ((0x0604C300, 4), (0x0604C334, 4), (0x0600406C, 0x1C8))  # 0x060489D8: the save's parts, in order
SCORE_DEFAULT, OPTIONS_DEFAULT = 0x06049718, 0x06049768   # 0x0602FB3C's sources for a fresh block (no save)
SBL_RECS = 0x0600E92C             # 0.BIN: SBL's init points its record pointer 0x0600E6F0 here (literal 0x0600E0B4)
GAME_DIR, INFO_DIR = "GF", "GFINFO"
IP_FILE = "GFIP.BIN"
GAME_ID = 0x00475201
TITLE = "GUARDIAN FORCE"
LITS = (                          # (literal in KERNEL.BIN, stock value, hook symbol)
    (0x06016B68, 0x060108E6, "_hook_step"),         # the frame function's slSynch, before its latch: the step
    (0x06016930, 0x0601E0A8, "_hook_vbl_pad"),      # the vblank handler's pad read
    (0x06016934, 0x0602F1C4, "_hook_vbl_book"),     # ... its credits and coin pulses
    (0x06016944, 0x0601E884, "_hook_vbl_reset"),    # ... its A+B+C+Start check
    (0x0601C594, 0x06000358, "_hook_bup_init_ptr"),  # BUP_Init, in the backup init
    (0x0601C650, 0x06000354, "_hook_bup_tbl"),       # the BIOS backup RAM table: device scan, dir, save, load
    (0x0601C77C, 0x06000354, "_hook_bup_tbl"),
    (0x0601C854, 0x06000354, "_hook_bup_tbl"),
    (0x0601CA34, 0x06000354, "_hook_bup_tbl"),
    (0x0601CADC, 0x06000354, "_hook_bup_tbl"),
)
PER_LITS = (0x0601E14C, 0x0601E194, 0x0601E1C0)   # the kernel's reads of SBL's record pointer 0x0600E6F0 -> hook_per
SBL_PER = 0x0600E6F0
ALL_LITS = LITS + tuple((a, SBL_PER, "_hook_per") for a in PER_LITS)


def patch_kernel(kernel, sym):
    """KERNEL.BIN: the literals to the hook, the online save name; every stock value checked first."""
    if md5(kernel) != KERNEL_MD5:
        raise SystemExit("KERNEL.BIN is not the T-9905G V1.002 one this patch was written for")
    patch_lits(kernel, KERNEL_BASE, ALL_LITS, sym, "KERNEL.BIN literal %08X does not hold %08X")
    onlinesave.rename(kernel, SAVE_NAME_AT - KERNEL_BASE, RETAIL_SAVE, SAVE_NAME)


def fresh_block(kernel):
    """The 0x1C8-byte block (0x0600406C) as 0x0602FB3C builds it with no save: the default table (10 entries of 8
    bytes) in each of five 88-byte tables, then the 16 option bytes at +0x1B8."""
    g = lambda a, n: bytes(kernel[a - KERNEL_BASE:a - KERNEL_BASE + n])  # noqa: E731
    b = bytearray(0x1C8)
    for t in range(5):
        b[88 * t:88 * t + 80] = g(SCORE_DEFAULT, 80)
    b[0x1B8:0x1C8] = g(OPTIONS_DEFAULT, 16)
    return bytes(b)


def save_image(block):
    """A save the kernel's load accepts (0x0601CA54): a byte sum of everything past +8 at +0 (0x0601C878), the
    version 1 at +4, then the block; 0x0601CB3C copies the three parts back to SAVE_PARTS."""
    body = bytes(block)
    return struct.pack(">II", sum(body) & 0xFFFFFFFF, 1) + body


def check_game(game):
    """0.BIN is stock: its SBL init points the record pointer at SBL_RECS (hook_boot's starting hook_per)."""
    if md5(game) != GAME_MD5:
        raise SystemExit("0.BIN is not the T-9905G V1.002 one this patch was written for")
    if u32(game, 0x0600E0B4 - GAME_BASE) != SBL_RECS or u32(game, 0x0600E2C4 - GAME_BASE) != SBL_PER:
        raise SystemExit("0.BIN's SBL init is not the one hook_boot assumes")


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
    if sym["_bss_start"] < BSS_BASE or sym["_bss_end"] > SAVE_ADDR or SAVE_ADDR + SAVE_HEAD + SAVE_MAX > AETHER_STUB:
        raise SystemExit("hook bss / shared save overlap (%08X-%08X, save %08X)" % (
            sym["_bss_start"], sym["_bss_end"], SAVE_ADDR))
    ip = bytearray(sysip[:IP_SIZE])
    if any(ip[IP_WORK_END - IP_BASE:IP_SIZE_STOCK]):
        raise SystemExit("IP has bytes past its boot code's work RAM")
    put_hook(ip, HOOK_BASE - IP_BASE, hook)
    ip[IP_JUMP_LIT:IP_JUMP_LIT + 4] = struct.pack(">I", sym["_hook_boot"])
    ip[IP_SIZE_FIELD:IP_SIZE_FIELD + 4] = struct.pack(">I", IP_SIZE)
    return ip


def main():
    a = parse_args(HERE / "build" / "hook.bin", "SBGFORCE", "the stock layout, the grown IP as the system IP")
    disc = Disc(a.cue)
    if md5(disc.t1.data) != T1_MD5:
        raise SystemExit("Track 01 is not the Guardian Force (Japan) V1.002 one this patch was written for")
    disc.check_ecc(16)
    if disc.first() != GAME_FILE:
        raise SystemExit("0.BIN is not the root's first file: FLD_KNL loads the game directory's first file")
    game = disc.file(GAME_FILE)[1]
    check_game(game)
    for d in disc.tree():
        for r in records(disc.t1, *d):
            if not r[4] and r[2] >= disc.old_end:
                raise SystemExit("%s points past Track 01: this layout moves the audio" % r[1])

    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    krec, kernel = disc.file(KERNEL_FILE)
    patch_kernel(kernel, sym)
    rewrite_file(disc.t1, krec, kernel)
    sysip = disc.ip(16 * USER)
    gfip = grow_ip(sysip, hook, sym)
    if a.plain:
        sysip[:IP_SIZE] = gfip
    else:
        loader_ip(sysip)
    disc.write_ip(sysip)

    if not a.plain:
        blobs = front.blobs(a)
        disc.cut("Track 01 has data after its last file")
        disc.lay_out(blobs, GAME_DIR, INFO_DIR, IP_FILE, gfip, GAME_ID, TITLE, new_tables=True)
    cue = disc.write(a.outdir, a.name)
    if a.plain:
        check = Disc(cue)
        assert check.file(KERNEL_FILE)[1] == kernel, "verify failed (KERNEL.BIN)"
        assert check.ip(IP_SIZE) == gfip, "verify failed (system IP)"
    else:
        check = finish(a, cue, blobs, IP_FILE, gfip, GAME_DIR, GAME_FILE)
        assert check.file(GAME_FILE, GAME_DIR)[1] == game, "verify (GF/0.BIN)"
        assert check.file(KERNEL_FILE, GAME_DIR)[1] == kernel, "verify (GF/KERNEL.BIN)"
    print("%-12s hook %d bytes at %08X (to %08X), bss %08X-%08X, save %08X, mailbox %08X, jsr -> %08X" % (
        "system IP" if a.plain else IP_FILE, len(hook), HOOK_BASE, sym["_hook_end"], sym["_bss_start"],
        sym["_bss_end"], SAVE_ADDR, MAILBOX, sym["_hook_boot"]))
    print_lits(KERNEL_FILE, ALL_LITS, sym)
    print("save         %s (retail %s)" % (SAVE_NAME.decode(), RETAIL_SAVE.decode()))
    print("layout       %s, %d sectors" % ("plain" if a.plain else "lockstep", disc.sectors()))
    print("wrote        %s" % cue)
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
