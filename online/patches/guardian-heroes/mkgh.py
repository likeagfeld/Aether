#!/usr/bin/env python3
"""Build a copy of Guardian Heroes (USA) laid out as an online disc, with the network pad hook.

  mkgh.py SRC.cue OUTDIR [--hook build/hook.bin] [--name GH6] [--plain]

The layout is the online-disc layout, as on the online discs the switchboard already runs from:
root `0` = LOADER.BIN (the IP's first read, 0x00280000), XBMAP.BIN, FLD_KNL.BIN, GHIP.BIN (the game's own IP
with the hook in its tail and its jsr to 0KRNL.BIN through the hook's RAM clear), GHINFO/{GAMEINFO.BIN, XBLIBNET.BIN},
XBAND/{XBAND.BIN, DRAMDB.BIN, XBAND.DAT} and the game's files, still in the root (its GFS reads the root); GH/ holds
0KRNL.BIN alone (FLD_KNL loads the game directory's first file). mkdisc.py --mailbox 06003FFC --save
GUARDIAN_ON:002FC000:488 then puts the switchboard in XBAND.BIN. New files and the new root go after the last game
file; the postgap is rebuilt after them. Eleven 0KRNL.BIN literals and two of BUP_CHK.BIN's point at the hook and both
vblank-in handlers stop counting 0x0601D6B8. Never writes to SRC.
--plain keeps the stock boot and layout with the hook in the system IP's tail: for single-console probes.
"""

import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
import onlinesave  # noqa: E402
from disclayout import (IP_FIRST_READ, LOADER_ADDR, USER, Disc, dir_record, finish, iso_key, md5,  # noqa: E402,F401
                        pack_dir, parse_args, patch_lits, print_lits, put32, put_hook, raw_records, rewrite_file,
                        sectors, symbols, u32, write_at)     # other patch steps take dir_record and iso_key from here

IP_BASE = 0x06002000
IP_SIZE = 0x2000
MAILBOX = 0x06003FF8              # session seed + START seed, written by the switchboard after it copies GHIP.BIN
HOOK_BASE = 0x06003320              # the IP code (0x060030E2) clears 0x060032BC-0x0600331B before its jsr
KRNL_BASE = 0x06004000
KRNL_MD5 = "ca391411fb206128c13a1840deaf06b3"
BUPCHK_MD5 = "5e78d7ec2e61de6f9fd7d8c70f44f4d8"
IP_JUMP_LIT = 0xF98               # the AIP's jsr to the first-read address
KRNL, BUPCHK = "0KRNL.BIN", "BUP_CHK.BIN"
GAME_DIR, INFO_DIR, IP_FILE = "GH", "GHINFO", "GHIP.BIN"
GAME_ID = 0x00474801
TITLE = "GUARDIAN HEROES"

LITS = (                          # (literal, stock value, hook symbol)
    (0x06007374, 0x060155C2, "_hook_getper"),   # SBL per-get, from the vblank-out pad read 0x060072F4
    (0x060043B4, 0x0600731A, "_hook_step"),     # the pad step, from the gameplay vblank-in handler 0x060042DA
    (0x06004110, 0x06012330, "_hook_srand"),    # srand(RTC) at boot, 0x06004094
    (0x0600447C, 0x06009124, "_hook_ovl"),      # file load in the overlay dispatcher 0x0600443C
    (0x06009384, 0x06012B94, "_hook_nwfread"),  # GFS_NwFread in the background read 0x06009262
    (0x0600439C, 0x060042DA, "_hook_vbi"),      # the gameplay vblank-in handler, as 0x060042B0 installs it
    (0x060043A0, 0x0600432E, "_hook_vbo"),      # the gameplay vblank-out handler
    (0x06009E68, 0x06000358, "_hook_bup_init_ptr"),     # BUP_Init's vector, in the save's Read 0x06009DCC
    (0x06009E74, 0x06000354, "_hook_bup_tbl"),          # the BUP table's, there
    (0x06009FD0, 0x06000358, "_hook_bup_init_ptr"),     # and in its Write 0x06009E40
    (0x06009FE4, 0x06000354, "_hook_bup_tbl"),
)
BUPCHK_LITS = ((0x168, 0x06000358, "_hook_bup_init_ptr"), (0x178, 0x06000354, "_hook_bup_tbl"))
                                                # BUP_CHK.BIN (file offsets): its device check, before the Read
BUPCHK_SIZE = 0x1508                            # the hook's .text2 follows (hook_ovl copies it from 0x06061508)
TEXT2 = 0x06002E00
DEMO_MD5 = "7524d341fc89933414d9948adf7a903e"
DEMO_LITS = ((0x53C, 0x0600731A, "_hook_step"),)    # DEMO.BIN (file offset): the pad step in its vblank-in
VBL_ADDS = (0x060041AC, 0x060042E0)             # `add #1,r3` on 0x0601D6B8 in both vblank-in handlers: the hook counts
SAVE_NAME, RETAIL_SAVE = b"GUARDIAN_ON", b"GUARDIAN_HE"
SAVE_NAME_AT = 0x0601D5F0                       # the save's name, for BUP_CHK.BIN's boot check and 0KRNL's Read/Write
FRESH_FILL = tuple((a, b"\x25\x40", b"\x25\xE0") for a in (0x06004B60, 0x06004B68, 0x06004B6E, 0x06004B88,
                                                         0x06004B90, 0x06004BA0)) + \
    ((0x06004B52, b"\x21\x40", b"\x21\xE0"),)
                                                # the fresh save's roster, versus stages, endings seen and option tier:
                                                # mov.b r4 (0) -> r14 (1)
OVERLAY_BASE = 0x06060000
UNLOCK_READS = {                                # (md5, [(address, stock, new)]): a lock byte read becomes mov #1
    "VSTART.BIN": ("b07a3d3f9540287c33c222103f60e33c",          # the versus stage select's left and right steps
                   [(0x06064946, b"\x60\xC0", b"\xE0\x01"), (0x06064970, b"\x60\xC0", b"\xE0\x01")]),
    "OPTION.BIN": ("c6bdea38e80638ffa0e2ba793b569008",          # the option tier an ending unlocks (0x0601D7CE)
                   [(0x060607F8, b"\x61\x30", b"\xE1\x01")]),
}


def path_table(entries, big):       # for the patch steps common/disclayout.py does not lay out
    """entries: (name, lba, parent number) in path-table order."""
    out = bytearray()
    for name, lba, parent in entries:
        ident = name.encode()
        out += bytes([len(ident), 0]) + struct.pack(">I" if big else "<I", lba) + \
            struct.pack(">H" if big else "<H", parent) + ident + (b"\x00" if len(ident) & 1 else b"")
    return bytes(out)


def move_file(disc, rec, data):
    """Write data after the last file and point rec's directory record there: a file grown past its own sectors."""
    lba = max(r[2] + sectors(r[3]) for r in disc.entries())
    if lba + sectors(len(data)) > disc.sectors() - 2:
        raise SystemExit("%s needs %d bytes: no room after the last file in Track 01" % (rec[1], len(data)))
    disc.set_extent(rec, lba, len(data))
    write_at(disc.t1, lba, data)


def main():
    a = parse_args(HERE / "build" / "hook.bin", "GH6", "stock boot with the hook, no XBAND layout")
    disc = Disc(a.cue)
    disc.check_flat()
    if disc.first() != KRNL:
        raise SystemExit("0KRNL.BIN is not the root's first file: FLD_KNL loads the game directory's first file")
    files = {}

    def retail(name, want):
        files[name] = disc.file(name)
        if md5(files[name][1]) != want:
            raise SystemExit("%s is not the MK-81035 V1.002 one this patch was written for" % name)
        return files[name][1]

    krnl = retail(KRNL, KRNL_MD5)
    disc.check_ecc(files[KRNL][0][2])

    # The hook: in GHIP.BIN's tail (what the switchboard and the LOADER copy to 0x06002000), not the system area.
    sysip = disc.ip(IP_SIZE)
    if u32(sysip, 0xE0) != IP_SIZE or u32(sysip, IP_FIRST_READ) != KRNL_BASE:
        raise SystemExit("IP size / first-read address are not the ones this patch was written for")
    if u32(sysip, IP_JUMP_LIT) != KRNL_BASE:
        raise SystemExit("IP code does not jump through %X" % IP_JUMP_LIT)
    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    if sym["_hook_getper"] != HOOK_BASE or sym["_hook_end"] > MAILBOX:
        raise SystemExit("hook does not sit in the IP tail (%08X-%08X)" % (HOOK_BASE, sym["_hook_end"]))
    hook, text2 = hook[:sym["_hook_end"] - HOOK_BASE], hook[sym["_hook_end"] - HOOK_BASE:]
    if sym["_text2"] != TEXT2 or len(text2) != sym["_text2_end"] - TEXT2:
        raise SystemExit("hook .text2 is not at %08X" % TEXT2)
    ghip = bytearray(sysip)
    put_hook(ghip, HOOK_BASE - IP_BASE, hook)
    put32(ghip, IP_JUMP_LIT, sym["_hook_boot"])     # the AIP's jsr to 0KRNL.BIN
    if a.plain:
        sysip = ghip
    else:
        put32(sysip, IP_FIRST_READ, LOADER_ADDR)
        put32(sysip, IP_JUMP_LIT, LOADER_ADDR)
    disc.write_ip(sysip)

    patch_lits(krnl, KRNL_BASE, LITS, sym)
    for at in VBL_ADDS:
        off = at - KRNL_BASE
        if krnl[off:off + 2] != b"\x73\x01":
            raise SystemExit("%08X is not add #1,r3" % at)
        krnl[off + 1] = 0
    onlinesave.rename(krnl, SAVE_NAME_AT - KRNL_BASE, RETAIL_SAVE, SAVE_NAME)
    onlinesave.poke(krnl, [(at - KRNL_BASE, old, new) for at, old, new in FRESH_FILL])
    for name, (want, edits) in UNLOCK_READS.items():
        onlinesave.poke(retail(name, want), [(at - OVERLAY_BASE, old, new) for at, old, new in edits])
    bupchk = retail(BUPCHK, BUPCHK_MD5)
    patch_lits(bupchk, 0, BUPCHK_LITS, sym, "BUP_CHK.BIN +%X is not %08X")
    if len(bupchk) != BUPCHK_SIZE:
        raise SystemExit("BUP_CHK.BIN is not %X bytes" % BUPCHK_SIZE)
    bupchk += text2
    patch_lits(retail("DEMO.BIN", DEMO_MD5), 0, DEMO_LITS, sym, "DEMO.BIN +%X is not %08X")
    for rec, data in files.values():
        if sectors(len(data)) > sectors(rec[3]):        # .text2 is past BUP_CHK.BIN's last sector
            move_file(disc, rec, data)
        else:
            rewrite_file(disc.t1, rec, data)
    if a.plain:
        disc.write(a.outdir, a.name)
        print("plain        hook %d bytes at %08X in the system IP, jsr -> %08X" % (len(hook), HOOK_BASE, sym["_hook_boot"]))
        return

    # Our entries go first: the CD block's directory reads see 254 records at a time and the LOADER looks for XBAND/
    # in the first batch only.
    blobs = front.blobs(a)
    stock_size = disc.root[1]
    disc.cut()
    disc.lay_out(blobs, GAME_DIR, INFO_DIR, IP_FILE, ghip, GAME_ID, TITLE,
                 order=lambda ours, stock: ["0"] + ours + stock)
    # GFS in this game reads the root (it predates the DDS boot-directory field), so GH/ holds only 0KRNL.BIN, the
    # first file FLD_KNL loads.
    gh = disc.record(GAME_DIR)
    raws = [raw for r, raw in raw_records(disc.t1, *gh[2:4]) if r[1] == KRNL]
    write_at(disc.t1, gh[2], bytes(stock_size))
    rewrite_file(disc.t1, gh, pack_dir(gh[2], USER, *disc.root, raws, disc.date))
    cue = disc.write(a.outdir, a.name)
    check = finish(a, cue, blobs, IP_FILE, ghip, GAME_DIR, KRNL)
    assert check.names(GAME_DIR) == [KRNL], "verify failed (GH/)"
    assert check.file(KRNL, GAME_DIR)[1] == krnl, "verify failed (krnl)"
    for name, (_, data) in files.items():
        assert check.file(name)[1] == data, "verify failed (%s)" % name
    print("GHIP.BIN     hook %d bytes at %08X (to %08X), mailbox %08X, AIP jsr %08X -> %08X" % (
        len(hook), HOOK_BASE, sym["_hook_end"], MAILBOX, KRNL_BASE, sym["_hook_boot"]))
    print_lits(KRNL, LITS, sym)
    for off, old, name in BUPCHK_LITS:
        print("BUP_CHK.BIN  literal +%X: %08X -> %08X (%s)" % (off, old, sym[name], name[1:]))
    print("0KRNL.BIN    add #1 -> add #0 at %s" % " ".join("%08X" % x for x in VBL_ADDS))
    print("save         %s (retail %s); the fresh save unlocked at %s" % (
        SAVE_NAME.decode(), RETAIL_SAVE.decode(), " ".join("%08X" % e[0] for e in FRESH_FILL)))
    for name, (_, edits) in UNLOCK_READS.items():
        print("%-12s unlock read -> mov #1 at %s" % (name, " ".join("%08X" % e[0] for e in edits)))
    disc.print_layout()
    print("wrote        %s" % cue)
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
