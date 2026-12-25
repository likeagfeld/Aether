#!/usr/bin/env python3
"""mkastal.py: the Astal online disc from the retail disc, Astal (USA) MK-81019 V1.003 as Redump has it (Track 1 md5
b89c9cc616ea75adb44314bdd74e2121). No other image is taken.

  mkastal.py RETAIL.cue OUTDIR --lib DIR [--hook build/hook.bin] [--name SBASTAL]   (mkonline.py SBASTAL runs it, then
                                                                                  mkdisc.py)

common/disclayout.py's layout: root `0` = LOADER.BIN, ASTAL/ (the retail root's own sectors, A0SYS.BIN first for the
launcher), ASTALIP.BIN and our other boot files, then the retail records, as the game finds its files by name in the
root. A0SYS.BIN (loaded at 0x060B0000, ends at 0x060F5BAF) gets the hook appended, in new sectors; every retail byte of it
stays (the hook patches it in RAM, in a session only), and every other retail file is byte for byte stock. ASTALIP.BIN is
the retail IP cut to 0x2000 bytes (the mailbox is its last 8) with its jump on hook_boot. Track 1 grows, so the audio track
moves by as many sectors. --plain: the stock boot and layout with the patched IP and the grown A0SYS.BIN, for the rig.
Never writes to the source."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
from disclayout import (IP_FIRST_READ, USER, Disc, all_areas_ip, finish, md5, parse_args, put32, sectors,  # noqa: E402
                        symbols, u32)

RETAIL_MD5 = "b89c9cc616ea75adb44314bdd74e2121"     # Redump Astal (USA), the same track in (1S), (2S) and (3S)
EXE, EXE_BASE, EXE_SIZE = "A0SYS.BIN", 0x060B0000, 285616
EXE_MD5 = "ac13d7ce26fa486e5333247dacecd2ea"
HOOK_BASE, HOOK_MAX = 0x060F5BB0, 0x060F8000        # hook.ld: right past A0SYS.BIN, below the hook's bss
IP_FILE = 0x2000
IP_SIZE_FIELD, IP_SIZE_STOCK, IP_CODE_END = 0xE0, 0x8000, 0xE4A
IP_JUMP_LIT = 0xE48                                 # the IP's one jump, to the first read
MAILBOX = 0x06003FF8
GAME_DIR, INFO_DIR, IP_NAME = "ASTAL", "ASTALINF", "ASTALIP.BIN"
GAME_ID = 0x00415354
TITLE = "ASTAL"
GFS_DIR_MAX = 300                                   # its table at 0x060D7A0C (0x060B3FFE)


def check_source(got):
    """Only the vanilla Redump Track 1."""
    if got != RETAIL_MD5:
        raise SystemExit("Track 1 md5 %s is not Astal (USA)'s Redump Track 1 %s" % (got, RETAIL_MD5))


def patched_ip(ip, sym, size=IP_FILE):
    """The retail IP with its jump on hook_boot, cut to size (the online file; the system IP keeps all 16 sectors)."""
    k = bytearray(ip)
    if u32(k, IP_SIZE_FIELD) != IP_SIZE_STOCK or u32(k, IP_FIRST_READ) != EXE_BASE or u32(k, IP_JUMP_LIT) != EXE_BASE:
        raise SystemExit("IP size / first read / jump literal are not the retail ones")
    if any(k[IP_CODE_END:]):
        raise SystemExit("the IP is not empty from %X" % IP_CODE_END)
    put32(k, IP_JUMP_LIT, sym["_hook_boot"])
    put32(k, IP_SIZE_FIELD, size)
    return bytes(k[:size])


def exe(stock, hook, sym):
    """A0SYS.BIN with the hook right behind it."""
    if md5(stock) != EXE_MD5 or len(stock) != EXE_SIZE or EXE_BASE + EXE_SIZE != HOOK_BASE:
        raise SystemExit("A0SYS.BIN is not the MK-81019 V1.003 one this patch was written for")
    if sym["_hook_start"] != HOOK_BASE or sym["_hook_end"] > HOOK_MAX or len(hook) != sym["_hook_end"] - HOOK_BASE:
        raise SystemExit("hook.bin is not linked for %08X..%08X" % (HOOK_BASE, HOOK_MAX))
    return bytes(stock) + hook


def main():
    a = parse_args(HERE / "build" / "hook.bin", "SBASTAL",
                   "the stock boot and layout with the patched IP and the grown A0SYS.BIN: the rig's disc")
    disc = Disc(a.cue)
    check_source(md5(disc.t1.data))
    disc.check_flat()
    disc.check_ecc(16)
    stock = disc.entries()
    if stock[0][1] != EXE:
        raise SystemExit("the retail root does not start with %s" % EXE)
    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    sysip = disc.ip(16 * USER)
    erec, stock_exe = disc.file(EXE)
    grown = exe(stock_exe, hook, sym)
    disc.cut()
    exe_lba = disc.append(grown)
    disc.set_extent(erec, exe_lba, len(grown))

    if a.plain:
        disc.close()
        disc.write_ip(patched_ip(sysip, sym, IP_SIZE_STOCK))
        cue = disc.write(a.outdir, a.name)
        assert Disc(cue).file(EXE)[1] == grown, "verify failed (A0SYS.BIN)"
        print("plain        A0SYS.BIN %d bytes at sector %d, hook %d bytes at %08X, jump -> %08X" % (
            len(grown), exe_lba, len(hook), HOOK_BASE, sym["_hook_boot"]))
        print("track01      md5 %s" % md5(disc.t1.data))
        return

    ip = patched_ip(sysip, sym)
    disc.write_ip(all_areas_ip(sysip))
    blobs = front.blobs(a)
    # `0` first (the BIOS boots the root's first file) and our entries in the root's first sector, then the retail records
    disc.lay_out(blobs, GAME_DIR, INFO_DIR, IP_NAME, ip, GAME_ID, TITLE, order=lambda ours, names: ["0"] + ours + names)
    if len(disc.names()) + 2 > GFS_DIR_MAX:
        raise SystemExit("the root has %d records, the game's GFS table %d" % (len(disc.names()) + 2, GFS_DIR_MAX))
    cue = disc.write(a.outdir, a.name)
    check = finish(a, cue, blobs, IP_NAME, ip, GAME_DIR, EXE)
    for folder in (None, GAME_DIR):
        for r in stock:
            want = (exe_lba, len(grown)) if r[1] == EXE else \
                (r[2] + (disc.delta if r[2] >= disc.old_end else 0), r[3])
            assert check.record(r[1], folder)[2:4] == want, "verify failed (%s)" % r[1]
        assert check.file(EXE, folder)[1] == grown, "verify failed (A0SYS.BIN)"
    print("ASTALIP.BIN  the retail IP cut to %X, mailbox %08X, jump %08X -> %08X" % (
        IP_FILE, MAILBOX, EXE_BASE, sym["_hook_boot"]))
    print("A0SYS.BIN    hook %d bytes at %08X (to %08X), at sector %d (%d sectors)" % (
        len(hook), HOOK_BASE, sym["_hook_end"], exe_lba, sectors(len(grown))))
    print("root         %d records of %d" % (len(check.names()) + 2, GFS_DIR_MAX))
    disc.print_layout()
    print("wrote        %s" % cue)
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
