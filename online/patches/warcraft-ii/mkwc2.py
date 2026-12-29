#!/usr/bin/env python3
"""mkwc2.py: the WarCraft II 2P online disc from the retail disc, WarCraft II - The Dark Saga (USA) as Redump has it
(Track 01 md5 634edb3622c00b75f55bbcf8d377420e). No classic build is needed or taken.

  mkwc2.py RETAIL.cue OUTDIR [--hook build/hook.bin] [--name SBWC2]   (mkonline.py SBWC2 runs it, then mkdisc.py)

No retail file is written: the game's code changes (LikeAGFeld's port: the game's own network mode on his glue, with
link.c in place of the old network library) are put in RAM by the hook (sites.h). The layout: our loader as root `0`,
WC2IP.BIN, HOOK.BIN, the slots front.blobs gives (mkdisc.py's own_tree turns them into AETHER/SB.BIN and AETHER.DSC),
and WC2/ (the game directory: the retail root's own sectors and records, 1.BIN first, DATA/ through its own "..",
every retail file at its retail LBA; 1.BIN's hard-coded DATA file id, 7, still names DATA). HOOK.BIN is the hook
image (build/hook.bin to _image_end). WC2IP.BIN is the retail IP (0x1000 bytes) grown to 0x2000 with hook_boot
(.text2) at 0x06003000, the AIP's jump literal (IP+0xE28) on hook_boot and HOOK.BIN's LBA, size and CRC-32 in .text2's
last 12 bytes (wc2_hookfile); the front end's mailbox at 0x06003FF8/FC. The boot IP (sectors 0-15): the retail header
with area JTUBKAEL and a jump to our loader (every region boots). mkdisc.py then puts the switchboard in place
(--mailbox 06003FFC). New sectors go after the last retail file, with a fresh postgap. Every changed sector gets fresh
EDC/ECC; the audio track is linked or copied. Never writes to the source."""

import argparse
import struct
import sys
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
import hookroom  # noqa: E402
import mkdisc  # noqa: E402
from disclayout import (AREAS, IP_FIRST_READ, USER, Disc, all_areas_ip, boot_info, dir_record, finish,  # noqa: E402,F401
                        iso_key, listing, md5, pack_dir, put32, raw_records, read_files, split_hook, symbols, u32,
                        write_at)
# listing and read_files are test_wc2.py's

RETAIL_MD5 = "634edb3622c00b75f55bbcf8d377420e"     # Redump WarCraft II - The Dark Saga (USA), Track 01
EXE_MD5 = "af588710fba103857dd3feb0d800135d"        # its /1.BIN (1,032,192 bytes)
BIN2_MD5 = "851852b0829cf0e2343dc394eac31aa0"       # its /2.BIN (1,048,576 bytes)
RETAIL_IP_MD5 = "6e77fab907ad0fa01a082b9f2d56e69d"  # its system IP, sectors 0-15
EXE, EXE_SIZE = 0x06004000, 1032192
HOOK_BASE, HOOK_MAX = 0x002D0100, 0x002FF000
IP_BASE, IP_SIZE, IP_FILE = 0x06002000, 0x1000, 0x2000
IP_JUMP_LIT = 0xE28                                 # the AIP's jump literal
AIP_JUMP = bytes.fromhex("d1010009412b0009")         # mov.l (0xE28),r1; nop; jmp @r1; nop
TEXT2 = 0x06003000                                  # hook_boot's home in WC2IP.BIN
MAILBOX = 0x06003FFC                                # START's seed; the session seed at MAILBOX - 4 (boot.c)
GAME_DIR, INFO_DIR, IP_NAME = "WC2", "GAMEINFO", "WC2IP.BIN"
HOOK_NAME = "HOOK.BIN"
MAP_NAME, INFO_NAME, LIB_SLOT = front.OLD[7], front.OLD[6], "LIB.BIN"   # the layout's description slots, an empty
                                                                        # library slot (mkdisc.py own_tree drops it)
GAME_ID = 0x00574332                                # "WC2"
TITLE = "WARCRAFT II"
DATA_FID = 7                                        # 1.BIN 0x0604B1F0: GFS_LoadDir(7): DATA in the game directory


def check_source(md5):
    """Only the vanilla Redump Track 01: never RC2 or any other build."""
    if md5 != RETAIL_MD5:
        raise SystemExit("Track 01 md5 %s is not WarCraft II - The Dark Saga (USA)'s Redump Track 01 %s" % (
            md5, RETAIL_MD5))


def hook_file(tail, sym):
    """HOOK.BIN: the hook image, padded to _image_end, as hook_boot reads it to 0x002D0100."""
    if sym["_hook_start"] != HOOK_BASE or sym["_hook_end"] > HOOK_MAX or sym["_XB_LIB_BASE"] != HOOK_BASE + 0x100:
        raise SystemExit("hook.bin is not linked for %08X..%08X" % (HOOK_BASE, HOOK_MAX))
    n = sym["_image_end"] - HOOK_BASE
    if len(tail) > n:
        raise SystemExit("hook image longer than its link map")
    return tail + bytes(n - len(tail))


def wc2_ip(ip, text2, sym, hook_lba, hook_size, hook_crc):
    """The retail IP (0x1000 bytes) grown to the 0x2000 our launcher copies to 0x06002000: hook_boot at 0x06003000,
    the AIP's jump literal on hook_boot, HOOK.BIN's LBA, size and CRC-32 in wc2_hookfile (.text2's last 12 bytes), the
    mailbox words zero."""
    if md5(ip) != RETAIL_IP_MD5:
        raise SystemExit("not the Redump image's system IP")
    k = bytearray(ip[:IP_SIZE]) + bytearray(IP_FILE - IP_SIZE)
    if u32(k, IP_FIRST_READ) != EXE or u32(k, IP_JUMP_LIT) != EXE or k[0xE20:0xE28] != AIP_JUMP:
        raise SystemExit("IP first read / AIP jump are not the retail ones (%08X)" % EXE)
    lits = [o for o in range(0x100, IP_SIZE, 4) if u32(k, o) == EXE]
    if lits != [IP_JUMP_LIT] or any(k[IP_JUMP_LIT + 4:]):
        raise SystemExit("the IP names %08X at %s, not at %X alone, or its tail is not empty" % (
            EXE, [hex(x) for x in lits], IP_JUMP_LIT))
    if sym["_text2"] != TEXT2 or not TEXT2 <= sym["_hook_boot"] < sym["_text2_end"] <= MAILBOX - 4 or \
            len(text2) != sym["_text2_end"] - TEXT2:
        raise SystemExit("hook .text2 is not linked for %08X..%08X" % (TEXT2, MAILBOX - 4))
    d = sym["_wc2_hookfile"] - IP_BASE
    if sym["_wc2_hookfile"] + 12 != sym["_text2_end"] or any(text2[d - (TEXT2 - IP_BASE):]):
        raise SystemExit("wc2_hookfile is not .text2's last 12 bytes, zero in the build")
    k[TEXT2 - IP_BASE:TEXT2 - IP_BASE + len(text2)] = text2
    struct.pack_into(">III", k, d, hook_lba, hook_size, hook_crc)
    put32(k, IP_JUMP_LIT, sym["_hook_boot"])
    return bytes(k)


def system_ip(ip):
    """Sectors 0-15 for a USA-only IP: every region (JTUBKAEL), a jump to our loader."""
    if md5(ip) != RETAIL_IP_MD5 or ip[0xE00:0xE20] != AREAS[0x40:0x60]:
        raise SystemExit("not the Redump image's system IP (area code USA)")
    return all_areas_ip(ip)


def lay_out(disc, blobs, hf, make_ip):
    """The online layout, after cut(); make_ip: WC2IP.BIN given HOOK.BIN's LBA. Returns (that LBA, WC2IP.BIN). Not
    disclayout's: only the slots own_tree reads, the switchboard's under its final name."""
    t1, date, retail = disc.t1, disc.date, disc.root
    root, info_dir, front_dir = disc.append(b""), disc.append(b""), disc.append(b"")
    hook_lba = disc.append(hf)
    kip = make_ip(hook_lba)
    xbmap, info = boot_info(blobs, GAME_DIR, INFO_DIR, IP_NAME, GAME_ID, TITLE)
    info = info[:0xD8] + LIB_SLOT.encode().ljust(16, b"\0") * 2 + info[0xF8:]

    def files(named):
        return {n: dir_record(n, disc.append(d), len(d), False, date) for n, d in named}
    raws = files([("0", blobs[front.OLD[0]]), (IP_NAME, kip), (MAP_NAME, xbmap)])
    in_info = files([(INFO_NAME, info), (LIB_SLOT, bytes(1))])
    in_front = files([(mkdisc.IMAGE, blobs[front.OLD[3]])])
    disc.close()
    raws[HOOK_NAME] = dir_record(HOOK_NAME, hook_lba, len(hf), False, date)
    raws[GAME_DIR] = dir_record(GAME_DIR, *retail, True, date)
    raws[INFO_DIR] = dir_record(INFO_DIR, info_dir, USER, True, date)
    raws[mkdisc.FRONT] = dir_record(mkdisc.FRONT, front_dir, USER, True, date)
    # WC2/: the retail root's records, unchanged and in order, in its own sectors; the game reads them by its boot
    # directory (the switchboard's dir_fid), DATA/ through its own ".." (the retail root's LBA).
    game = [raw for r, raw in raw_records(t1, *retail) if r[1] not in (".", "..")]
    for lba, size, held in ((root, USER, [raws[n] for n in sorted(raws, key=iso_key)]), (*retail, game),
                            (info_dir, USER, list(in_info.values())), (front_dir, USER, list(in_front.values()))):
        write_at(t1, lba, pack_dir(lba, size, root, USER, held, date))
    pvd = bytearray(t1.user(16))
    pvd[156:190] = dir_record("\x00", root, USER, True, date)
    t1.write_user(16, bytes(pvd))
    mkdisc.path_tables(t1)
    disc.root = root, USER
    return hook_lba, kip


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cue", help="the retail disc's .cue (Redump)")
    ap.add_argument("outdir")
    ap.add_argument("--hook", default=str(HERE / "build" / "hook.bin"), help="the hook (hook.sym beside it)")
    front.args(ap)
    hookroom.args(ap)
    ap.add_argument("--name", default="SBWC2")
    a = ap.parse_args()

    disc = Disc(a.cue)
    check_source(md5(disc.t1.data))
    if disc.first() != "1.BIN":
        raise SystemExit("1.BIN is not the root's first record: our launcher loads the game directory's first file")
    erec, e0 = disc.file("1.BIN")
    if md5(e0) != EXE_MD5 or len(e0) != EXE_SIZE:
        raise SystemExit("1.BIN is not the retail one")
    b2 = disc.file("2.BIN")[1]
    if md5(b2) != BIN2_MD5 or any(b2[0xD0000:]):
        raise SystemExit("2.BIN is not the retail one (or holds data past the hook's load cap)")
    if disc.names()[DATA_FID - 2] != "DATA":
        raise SystemExit("record %d of the root is not DATA (1.BIN's GFS_LoadDir(%d))" % (DATA_FID, DATA_FID))
    disc.check_ecc(erec[2])
    for r in disc.entries():                # their ".." names the retail root, which becomes WC2/ in place
        if r[4] and (disc.record("..", r[1])[2:4] != disc.root or any(x[4] for x in disc.entries(r[1]))):
            raise SystemExit("%s is not one level below the root" % r[1])

    sym = symbols(Path(a.hook).with_suffix(".sym"))
    tail, text2 = split_hook(Path(a.hook).read_bytes(), sym)
    hf = hook_file(tail, sym)
    sysip = disc.ip(16 * USER)
    disc.write_ip(system_ip(sysip))
    blobs = front.blobs(a)                  # our loader and the switchboard image's slot (own_tree takes it from here)
    disc.cut()
    hookroom.leave(a, disc, hf)
    hook_lba, kip = lay_out(disc, blobs, hf, lambda lba: wc2_ip(sysip, text2, sym, lba, len(hf), zlib.crc32(hf)))
    cue = disc.write(a.outdir, a.name)
    check = finish(a, cue, blobs, IP_NAME, kip, GAME_DIR, "1.BIN")
    rec, got = check.file("1.BIN", GAME_DIR)
    assert rec[2:4] == erec[2:4] and got == e0, "verify failed (WC2/1.BIN is not the retail file at its LBA)"
    assert check.names(GAME_DIR)[DATA_FID - 2] == "DATA", "verify failed (WC2's record %d is not DATA)" % DATA_FID
    hrec, got = check.file(HOOK_NAME)
    assert hrec[2] == hook_lba and got == hf, "verify failed (HOOK.BIN)"
    print("WC2IP.BIN    hook_boot %d bytes at %08X, AIP jump %08X -> %08X" % (len(text2), TEXT2, EXE, sym["_hook_boot"]))
    print("HOOK.BIN     hook image %d bytes (to %08X at %08X), lba %d, crc32 %08X" % (
        len(hf), sym["_image_end"], HOOK_BASE, hook_lba, zlib.crc32(hf)))
    print("WC2/         the retail root's records, every retail file unchanged at its LBA")
    disc.print_layout()
    print("wrote        %s" % cue)
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
