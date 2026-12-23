#!/usr/bin/env python3
"""mkcb.py: the Cotton Boomerang online disc from the retail disc, Magical Night Dreams - Cotton Boomerang (Japan)
T-9906G V1.001 as Redump has it (Track 01 md5 b84b0a35d3e4dec786862cb12e7a36bd). No other image is taken.

  mkcb.py RETAIL.cue OUTDIR --lib DIR [--hook build/hook.bin] [--name SBCOTTON]   (mkonline.py SBCOTTON runs it, then
                                                                                mkdisc.py)

The layout is the online-disc layout, as mkcho.py makes it: root `0` = LOADER.BIN, COTTON/,
CBINFO/{GAMEINFO.BIN, XBLIBNET.BIN}, CBIP.BIN, FLD_KNL.BIN, XBAND/{XBAND.BIN, DRAMDB.BIN, XBAND.DAT}, XBMAP.BIN, then
the game's files.
COTTON/ (the game directory, in the retail root's own sectors) lists the same retail files, A00.BIN first (FLD_KNL loads
the game directory's first file). The game opens its files by name through a GFS directory table of 240 records.
A00.BIN gets the hook appended (it loads at 0x06004000 and its bss ends 0x0604F74C: the hook runs from 0x0604F750),
the online save name and the fresh save's call on hook_fresh, in new sectors; every other retail file is byte for byte
stock. CBIP.BIN is the retail IP grown to 0x2000 bytes (the mailbox is its last 8) with its jsr literal (IP+0xFAC) on
hook_boot. The boot IP (sectors 0-15) is mkker4.system_ip's: every region (JTUBKAEL) into the LOADER. mkdisc.py then
puts the switchboard in XBAND/XBAND.BIN (--mailbox 06003FFC --save COTTONBM_ON:002FC000:658). Track 01 grows, so the
audio track and SEGA_WRN.DA, its record, move by as many sectors. --plain: the stock boot and layout with CBIP.BIN as
the system IP and the grown A00.BIN, for offline probes. Never writes to the source."""

import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
sys.path.insert(0, str(HERE.parent / "keriotosse"))
import front  # noqa: E402
import onlinesave  # noqa: E402
from disclayout import IP_FIRST_READ, USER, Disc, finish, md5, parse_args, put32, symbols, u32  # noqa: E402
from mkker4 import system_ip  # noqa: E402

RETAIL_MD5 = "b84b0a35d3e4dec786862cb12e7a36bd"     # Redump Magical Night Dreams - Cotton Boomerang (Japan)
EXE_MD5 = "b6a730d87a8aa516704f275189890154"        # A00.BIN (309,072 bytes, at 0x06004000)
EXE, EXE_BASE, EXE_SIZE = "A00.BIN", 0x06004000, 309072
IP_BASE, IP_FILE = 0x06002000, 0x2000
IP_SIZE_FIELD, IP_SIZE_STOCK = 0xE0, 0x1800
IP_JUMP_LIT = 0xFAC                                 # the IP's own jsr literal (0x06002FAC)
HOOK_BASE, HOOK_MAX = 0x0604F750, 0x06058000        # hook.ld: past A00.BIN's bss, below its bss and the save
SAVE_ADDR, SAVE_MAX = 0x06059000, 0x658             # hook.c LS_SAVE_AT, LS_SAVE_MAX: the game's save image
MAILBOX = 0x06003FF8
FRESH_LIT, FRESH = 0x06004300, 0x06018A50           # init's call of the fresh save
SAVE_NAME_AT = 0x06018DD8
RETAIL_SAVE, ONLINE_SAVE = b"COTTONBMDAT", b"COTTONBM_ON"
GFS_DIR_MAX = 240                                   # the game's GFS directory table (0x06007204 mov.w #0xF0)
GAME_DIR, INFO_DIR, IP_NAME = "COTTON", "CBINFO", "CBIP.BIN"
GAME_ID = 0x00434254
TITLE = "COTTON BOOMERANG"


def check_source(md5):
    """Only the vanilla Redump Track 01."""
    if md5 != RETAIL_MD5:
        raise SystemExit("Track 01 md5 %s is not Cotton Boomerang (Japan)'s Redump Track 01 %s" % (md5, RETAIL_MD5))


def cbip(ip, sym):
    """The retail IP grown to 0x2000 bytes (a zero tail: the mailbox), its jsr literal on hook_boot."""
    k = bytearray(ip[:IP_FILE])
    if u32(k, IP_SIZE_FIELD) != IP_SIZE_STOCK or u32(k, IP_FIRST_READ) != EXE_BASE or u32(k, IP_JUMP_LIT) != EXE_BASE:
        raise SystemExit("IP size / first read / jsr literal are not the retail ones")
    if [o for o in range(0x100, IP_SIZE_STOCK, 4) if u32(k, o) == EXE_BASE] != [IP_JUMP_LIT]:
        raise SystemExit("the IP names %08X other than at %X" % (EXE_BASE, IP_JUMP_LIT))
    if any(k[IP_SIZE_STOCK:]):
        raise SystemExit("the IP tail from %X is not empty" % IP_SIZE_STOCK)
    put32(k, IP_JUMP_LIT, sym["_hook_boot"])
    put32(k, IP_SIZE_FIELD, IP_FILE)
    return bytes(k)


def exe(stock, hook, sym):
    """A00.BIN with the online save name, init's fresh save on hook_fresh, and the hook appended."""
    if md5(stock) != EXE_MD5:
        raise SystemExit("A00.BIN is not the T-9906G one this patch was written for")
    if sym["_hook_start"] != EXE_BASE + len(stock) or sym["_hook_end"] > HOOK_MAX or \
            len(hook) != sym["_hook_end"] - HOOK_BASE:
        raise SystemExit("hook.bin is not linked for %08X..%08X" % (HOOK_BASE, HOOK_MAX))
    b = bytearray(stock)
    onlinesave.rename(b, SAVE_NAME_AT - EXE_BASE, RETAIL_SAVE, ONLINE_SAVE)
    onlinesave.poke(b, [(FRESH_LIT - EXE_BASE, struct.pack(">I", FRESH), struct.pack(">I", sym["_hook_fresh"]))])
    return bytes(b) + hook


def main():
    a = parse_args(HERE / "build" / "hook.bin", "SBCOTTON", "the stock boot and layout with CBIP.BIN as the system IP "
                   "and the grown A00.BIN: an offline probe disc, never a release disc")
    disc = Disc(a.cue)
    check_source(md5(disc.t1.data))
    stock = disc.entries()
    if any(r[4] for r in stock) or stock[0][1] != EXE:
        raise SystemExit("the retail root is not the flat one with %s first" % EXE)
    past = [r[1] for r in stock if r[2] >= disc.old_end]
    if past != ["SEGA_WRN.DA"]:
        raise SystemExit("records past Track 01 are %s, not SEGA_WRN.DA alone" % past)

    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    sysip = disc.ip(16 * USER)
    ip = cbip(sysip, sym)
    erec, stock_exe = disc.file(EXE)
    if len(stock_exe) != EXE_SIZE:
        raise SystemExit("A00.BIN is %d bytes, not %d" % (len(stock_exe), EXE_SIZE))
    grown = exe(stock_exe, hook, sym)
    disc.cut(runout=2)
    exe_lba = disc.append(grown)
    disc.set_extent(erec, exe_lba, len(grown))

    if a.plain:
        disc.close()
        disc.write_ip(ip)
        disc.write(a.outdir, a.name)
        print("plain        A00.BIN %d bytes at sector %d, hook %d bytes at %08X, jsr -> %08X" % (
            len(grown), exe_lba, len(hook), HOOK_BASE, sym["_hook_boot"]))
        print("track01      md5 %s" % md5(disc.t1.data))
        return

    disc.write_ip(system_ip(sysip))
    blobs = front.blobs(a)
    # `0` first (the BIOS boots the root's first file), then COTTON/ (FLD_KNL's directory) and the other online-disc entries,
    # in the root's first sector (the LOADER finds XBAND/ there, not past the 224 retail files), then the retail files.
    disc.lay_out(blobs, GAME_DIR, INFO_DIR, IP_NAME, ip, GAME_ID, TITLE,
                 order=lambda ours, stock: ["0", GAME_DIR] + [n for n in ours if n != GAME_DIR] + stock)
    if len(disc.names()) + 2 > GFS_DIR_MAX:
        raise SystemExit("the root has %d records, the game's GFS table %d" % (len(disc.names()) + 2, GFS_DIR_MAX))
    cue = disc.write(a.outdir, a.name)
    check = finish(a, cue, blobs, IP_NAME, ip, GAME_DIR, EXE)
    for folder in (None, GAME_DIR):
        for r in stock:
            want = {EXE: (exe_lba, len(grown)), "SEGA_WRN.DA": (r[2] + disc.delta, r[3])}.get(r[1], r[2:4])
            assert check.record(r[1], folder)[2:4] == want, "verify failed (%s)" % r[1]
        assert check.file(EXE, folder)[1] == grown, "verify failed (A00.BIN)"
    print("CBIP.BIN     the retail IP grown to %X, mailbox %08X, jsr %08X -> %08X" % (
        IP_FILE, MAILBOX, EXE_BASE, sym["_hook_boot"]))
    print("A00.BIN      hook %d bytes at %08X (to %08X), save %s, fresh save -> %08X" % (
        len(hook), HOOK_BASE, sym["_hook_end"], ONLINE_SAVE.decode(), sym["_hook_fresh"]))
    print("layout       root at %d (%d sectors), %d new sectors from %d, track %d -> %d sectors (+%d)" % (
        disc.root[0], disc.root[1] // USER, disc.end - disc.last, disc.last, disc.old_end, disc.sectors(), disc.delta))
    print("wrote        %s" % cue)
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
