#!/usr/bin/env python3
"""mkcho.py: the Cho Aniki online disc from the retail disc, Chou Aniki - Kyuukyoku... Otoko no Gyakushuu (Japan)
T-2503G V1.000 as Redump has it (Track 01 md5 4cfc765d24e06db5872f599c05d7d7bd). No other image is taken.

  mkcho.py RETAIL.cue OUTDIR --lib DIR [--hook build/hook.bin] [--name SBCHO]   (mkonline.py SBCHO runs it, then
                                                                               mkdisc.py)

The layout is the online-disc layout, as mkoasis.py makes it: root `0` = LOADER.BIN, CHOANIKI/, the
game's files, FLD_KNL.BIN, CHOINFO/{GAMEINFO.BIN, XBLIBNET.BIN}, CHOIP.BIN, XBAND/{XBAND.BIN, DRAMDB.BIN, XBAND.DAT},
XBMAP.BIN. CHOANIKI/ (the game directory, in the retail root's own sectors) lists the same retail files, 0KRNL.BIN
first (FLD_KNL loads the game directory's first file). The game opens its files by name through a GFS directory table
of 96 records. CHOIP.BIN is the retail IP grown to 0x2000 bytes with the hook in its zero tail (0x06003200) and the
IP's own jmp literal (IP+0xF64) on hook_boot; 0KRNL.BIN stays byte for byte stock (the hook patches it in RAM, in a
session only). The boot IP (sectors 0-15) is mkker4.system_ip's: every region (JTUBKAEL) into the LOADER. mkdisc.py
then puts the switchboard in XBAND/XBAND.BIN (--mailbox 06003FFC; no save). New sectors go after the last file, with a
fresh postgap; the audio tracks are linked or copied (the game plays them by track number). --plain: the stock boot
and layout with CHOIP.BIN as the system IP, for offline probes. Never writes to the source."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
sys.path.insert(0, str(HERE.parent / "keriotosse"))
import front  # noqa: E402
from disclayout import IP_FIRST_READ, USER, Disc, finish, md5, parse_args, put32, symbols, u32  # noqa: E402
from mkker4 import system_ip  # noqa: E402

RETAIL_MD5 = "4cfc765d24e06db5872f599c05d7d7bd"     # Redump Chou Aniki - Kyuukyoku... Otoko no Gyakushuu (Japan)
KRNL_MD5 = "86eeb0991304a1682d84820264f4f642"       # 0KRNL.BIN (478,618 bytes, at 0x06010000)
KRNL, KRNL_BASE = "0KRNL.BIN", 0x06010000
IP_BASE, IP_FILE = 0x06002000, 0x2000
IP_SIZE_FIELD, IP_SIZE_STOCK = 0xE0, 0x1190
IP_JUMP_LIT = 0xF64                                 # the IP's own jmp literal (0x06002F64)
IP_WORK_END = 0x06003200                            # the IP's boot code uses 0x06003184-0x060031F3
HOOK_BASE, MAILBOX = 0x06003200, 0x06003FF8
GFS_DIR_MAX = 96                                    # the game's GFS directory table (0x060117B8 mov #96)
GAME_DIR, INFO_DIR, IP_NAME = "CHOANIKI", "CHOINFO", "CHOIP.BIN"
GAME_ID = 0x00434841
TITLE = "CHO ANIKI"


def check_source(md5):
    """Only the vanilla Redump Track 01."""
    if md5 != RETAIL_MD5:
        raise SystemExit("Track 01 md5 %s is not Chou Aniki (Japan)'s Redump Track 01 %s" % (md5, RETAIL_MD5))


def choip(ip, hook, sym):
    """The retail IP grown to 0x2000 bytes: the hook in its zero tail, the IP's jmp to hook_boot, size field 0x2000."""
    k = bytearray(ip[:IP_FILE])
    if u32(k, IP_SIZE_FIELD) != IP_SIZE_STOCK or u32(k, IP_FIRST_READ) != KRNL_BASE or \
            u32(k, IP_JUMP_LIT) != KRNL_BASE:
        raise SystemExit("IP size / first read / jmp literal are not the retail ones")
    if [o for o in range(0x100, IP_SIZE_STOCK, 4) if u32(k, o) == KRNL_BASE] != [IP_JUMP_LIT]:
        raise SystemExit("the IP names %08X other than at %X" % (KRNL_BASE, IP_JUMP_LIT))
    if any(k[IP_SIZE_STOCK:]):
        raise SystemExit("the IP tail from %X is not empty" % IP_SIZE_STOCK)
    if sym["_hook_start"] != HOOK_BASE or sym["_hook_end"] > MAILBOX or len(hook) != sym["_hook_end"] - HOOK_BASE:
        raise SystemExit("hook.bin is not linked for %08X..%08X" % (HOOK_BASE, MAILBOX))
    k[HOOK_BASE - IP_BASE:HOOK_BASE - IP_BASE + len(hook)] = hook
    put32(k, IP_JUMP_LIT, sym["_hook_boot"])
    put32(k, IP_SIZE_FIELD, IP_FILE)
    return bytes(k)


def main():
    a = parse_args(HERE / "build" / "hook.bin", "SBCHO", "the stock boot and layout with CHOIP.BIN as the system IP "
                   "(IP size 0x2000): an offline probe disc, never a release disc")
    disc = Disc(a.cue)
    check_source(md5(disc.t1.data))
    stock = disc.entries()
    if any(r[4] for r in stock) or stock[0][1] != KRNL:
        raise SystemExit("the retail root is not the flat one with %s first" % KRNL)
    if any(r[2] >= disc.old_end for r in stock):
        raise SystemExit("a retail file points past Track 01")

    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    sysip = disc.ip(16 * USER)
    ip = choip(sysip, hook, sym)
    krnl = disc.file(KRNL)[1]
    if md5(krnl) != KRNL_MD5:
        raise SystemExit("0KRNL.BIN is not the T-2503G V1.000 one this patch was written for")

    if a.plain:
        disc.write_ip(ip)
        disc.write(a.outdir, a.name)
        print("plain        hook %d bytes at %08X in the system IP, jmp -> %08X" % (len(hook), HOOK_BASE,
                                                                               sym["_hook_boot"]))
        print("track01      md5 %s" % md5(disc.t1.data))
        return

    disc.write_ip(system_ip(sysip))
    blobs = front.blobs(a)
    disc.cut(runout=2)
    # `0` first (the BIOS boots the root's first file), then CHOANIKI/ (FLD_KNL's directory), the retail files in their
    # stock order, the other online-disc entries last; all within the game's 96-record GFS table.
    disc.lay_out(blobs, GAME_DIR, INFO_DIR, IP_NAME, ip, GAME_ID, TITLE,
                 order=lambda ours, stock: ["0", GAME_DIR] + stock + [n for n in ours if n != GAME_DIR])
    if len(disc.names()) + 2 > GFS_DIR_MAX:
        raise SystemExit("the root has %d records, the game's GFS table %d" % (len(disc.names()) + 2, GFS_DIR_MAX))
    cue = disc.write(a.outdir, a.name)
    check = finish(a, cue, blobs, IP_NAME, ip, GAME_DIR, KRNL)
    for folder in (None, GAME_DIR):
        for r in stock:
            assert check.record(r[1], folder)[2:4] == r[2:4], "verify failed (%s)" % r[1]
        assert check.file(KRNL, folder)[1] == krnl, "verify failed (0KRNL.BIN)"
    print("CHOIP.BIN    hook %d bytes at %08X (to %08X), mailbox %08X, jmp %08X -> %08X" % (
        len(hook), HOOK_BASE, sym["_hook_end"], MAILBOX, KRNL_BASE, sym["_hook_boot"]))
    print("layout       root at %d (%d sectors), %d new sectors from %d, track %d -> %d sectors" % (
        disc.root[0], disc.root[1] // USER, disc.end - disc.last, disc.last, disc.old_end, disc.sectors()))
    print("wrote        %s" % cue)
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
