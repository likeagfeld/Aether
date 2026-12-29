#!/usr/bin/env python3
"""mkker4.py: the Keriotosse 4P online disc from the retail disc, Keriotosse! (Japan) T-30306G V1.003 as Redump has it
(Track 01 md5 dbad4a2f0025e096b9b1033c0fe44d8e). No classic build is needed or taken.

  mkker4.py RETAIL.cue OUTDIR --lib DIR [--hook build/hook.bin] [--name SBKER4]   (mkonline.py SBKER4 runs it, then
                                                                                  mkdisc.py)

The layout: our loader as root `0`, KERIIP.BIN, HOOK.BIN, the slots front.blobs gives (mkdisc.py's own_tree turns
them into AETHER/SB.BIN and AETHER.DSC), and KERI/ (the game directory, in the retail root's own sectors) with every
retail file, the kernel `0` included, unchanged at its retail LBA: no retail file is written (the old-bytes scanner
flags /0 and the modules for the SDK code they share with the old boot files). HOOK.BIN is the hook image (.text and
.data of build/hook.bin, to _image_end). KERIIP.BIN is the retail IP with hook_boot (.text2) in its zero tail, the
AIP's jsr literal (IP+0xFB4) on it and HOOK.BIN's LBA, size and CRC-32 in .text2's last 12 bytes (ker_hookfile):
hook_boot reads HOOK.BIN to 0x060F6000 and checks it, zeroes the RAM K10a's stub left zero, takes the shared save
(0x06003300), puts the kernel's three hook words in RAM (ker_patches.h ker_kernel_boot) and enters the kernel. The
boot IP (sectors 0-15) is K10a's kind: area JTUBKAEL, a jump to our loader. mkdisc.py then puts the switchboard in
place (--mailbox 060F3BFC --save KERIOTOSSO0:06003300:5C). New sectors go after the last retail file, with a fresh
postgap. Every changed sector gets fresh EDC/ECC; the audio tracks are linked or copied. Never writes to the
source."""

import argparse
import struct
import sys
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
import hookroom  # noqa: E402
from disclayout import (AREAS, IP_FIRST_READ, USER, Disc, all_areas_ip, finish, listing, md5,  # noqa: E402,F401
                        put32, read_files, rewrite_file, split_hook, symbols, system_area, u32)
from mkdisc import parse_cue, track01_md5  # noqa: E402,F401
# these two, listing, read_files and system_area are test_k4p.py's

RETAIL_MD5 = "dbad4a2f0025e096b9b1033c0fe44d8e"     # Redump Keriotosse! (Japan), Track 01
KERNEL_MD5 = "daaacf2be6ed894e2746f0a4333a477f"     # its /0 (78,056 bytes)
KERNEL_BASE, KERNEL_SIZE = 0x06004000, 0x130E8
HOOK_BASE, HOOK_MAX = 0x060F6000, 0x060FB790
IP_BASE, IP_FILE = 0x06002000, 0x2000
IP_JUMP_LIT = 0xFB4            # the AIP's jsr literal (0x06002F56)
TEXT2 = 0x06003400                                  # hook_boot's home in KERIIP.BIN
SAVE_ADDR, SAVE_MAX = 0x06003300, 0x5C              # the shared save (mkonline.py --save, hook.c SAVE)
GAME_DIR, INFO_DIR, IP_NAME = "KERI", "GAMEINFO", "KERIIP.BIN"
HOOK_NAME = "HOOK.BIN"                              # the hook image hook_boot reads (hook.c ker_hookfile)
GAME_ID = 0x004B4534
TITLE = "KERIOTOSSE"


def check_source(md5):
    """Only the vanilla Redump Track 01: never K10a, val6 or any other build."""
    if md5 != RETAIL_MD5:
        raise SystemExit("Track 01 md5 %s is not Keriotosse! (Japan)'s Redump Track 01 %s" % (md5, RETAIL_MD5))


def hook_file(tail, sym):
    """HOOK.BIN: the hook image (.text and .data), padded to _image_end, as hook_boot reads it to 0x060F6000."""
    if sym["_hook_start"] != HOOK_BASE or sym["_hook_end"] > HOOK_MAX:
        raise SystemExit("hook.bin is not linked for %08X..%08X" % (HOOK_BASE, HOOK_MAX))
    n = sym["_image_end"] - HOOK_BASE
    if len(tail) > n:
        raise SystemExit("hook image longer than its link map")
    return tail + bytes(n - len(tail))


def keri_ip(ip, text2, sym, hook_lba, hook_size, hook_crc):
    """The retail IP (0x2000 bytes) the switchboard copies to 0x06002000: hook_boot in its zero tail, the AIP's jsr to
    hook_boot, HOOK.BIN's LBA, size and CRC-32 in ker_hookfile (.text2's last 12 bytes). The shared save's home
    0x06003300 stays zero."""
    k = bytearray(ip[:IP_FILE])
    if u32(k, IP_FIRST_READ) != KERNEL_BASE or u32(k, IP_JUMP_LIT) != KERNEL_BASE:
        raise SystemExit("IP first read / AIP jsr literal are not the retail ones (%08X)" % KERNEL_BASE)
    lits = [o for o in range(0x100, SAVE_ADDR - IP_BASE, 4) if u32(k, o) == KERNEL_BASE]
    if lits != [IP_JUMP_LIT]:
        raise SystemExit("the IP names %08X at %s, not at %X alone" % (
            KERNEL_BASE, [hex(x) for x in lits], IP_JUMP_LIT))
    if sym["_text2"] != TEXT2 or not TEXT2 <= sym["_hook_boot"] < sym["_text2_end"] <= KERNEL_BASE or \
            len(text2) != sym["_text2_end"] - TEXT2:
        raise SystemExit("hook .text2 is not linked for %08X..%08X" % (TEXT2, KERNEL_BASE))
    if any(k[SAVE_ADDR - IP_BASE:]):
        raise SystemExit("the IP tail from %08X is not empty" % SAVE_ADDR)
    d = sym["_ker_hookfile"] - IP_BASE
    if sym["_ker_hookfile"] + 12 != sym["_text2_end"] or any(text2[d - (TEXT2 - IP_BASE):]):
        raise SystemExit("ker_hookfile is not .text2's last 12 bytes, zero in the build")
    k[TEXT2 - IP_BASE:TEXT2 - IP_BASE + len(text2)] = text2
    struct.pack_into(">III", k, d, hook_lba, hook_size, hook_crc)
    put32(k, IP_JUMP_LIT, sym["_hook_boot"])
    return bytes(k)


def system_ip(ip):
    """Sectors 0-15 for a Japan-only IP: every region (JTUBKAEL), a jump to our loader."""
    if ip[0xE00:0xE20] != AREAS[:0x20]:
        raise SystemExit("the IP's area code is not the retail JAPAN one")
    return all_areas_ip(ip)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cue", help="the retail disc's .cue (Redump)")
    ap.add_argument("outdir")
    ap.add_argument("--hook", default=str(HERE / "build" / "hook.bin"), help="the hook (hook.sym beside it)")
    front.args(ap)
    hookroom.args(ap)
    ap.add_argument("--name", default="SBKER4")
    a = ap.parse_args()

    disc = Disc(a.cue)
    check_source(md5(disc.t1.data))
    disc.check_flat()
    if disc.first() != "0":
        raise SystemExit("/0 is not the root's first file: FLD_KNL loads the game directory's first file")
    krec, k0 = disc.file("0")
    if md5(k0) != KERNEL_MD5:
        raise SystemExit("/0 is not the retail kernel")
    disc.check_ecc(krec[2])

    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    tail, text2 = split_hook(hook, sym)
    hf = hook_file(tail, sym)
    sysip = disc.ip(16 * USER)
    disc.write_ip(system_ip(sysip))

    # KERI/ is the retail root, unchanged: the game reads it by its boot directory (the switchboard's dir_fid).
    blobs = front.blobs(a)
    disc.cut()
    hookroom.leave(a, disc, hf)
    disc.lay_out(blobs, GAME_DIR, INFO_DIR, IP_NAME, sysip[:IP_FILE], GAME_ID, TITLE, extra=[(HOOK_NAME, hf)])
    hook_lba = disc.record(HOOK_NAME)[2]
    kip = keri_ip(sysip, text2, sym, hook_lba, len(hf), zlib.crc32(hf))
    rewrite_file(disc.t1, disc.record(IP_NAME), kip)
    cue = disc.write(a.outdir, a.name)
    check = finish(a, cue, blobs, IP_NAME, kip, GAME_DIR, "0")
    assert check.file("0", GAME_DIR)[1] == k0, "verify failed (KERI/0 is not the retail kernel)"
    hrec, got = check.file(HOOK_NAME)
    assert hrec[2] == hook_lba and got == hf, "verify failed (HOOK.BIN)"
    print("KERIIP.BIN   hook_boot %d bytes at %08X, AIP jsr %08X -> %08X; shared save %08X" % (
        len(text2), TEXT2, KERNEL_BASE, sym["_hook_boot"], SAVE_ADDR))
    print("HOOK.BIN     hook image %d bytes (to %08X at %08X), lba %d, crc32 %08X" % (
        len(hf), sym["_image_end"], HOOK_BASE, hook_lba, zlib.crc32(hf)))
    print("KERI/0       the retail kernel, unchanged (lba %d)" % krec[2])
    disc.print_layout()
    print("wrote        %s" % cue)
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
