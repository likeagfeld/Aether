#!/usr/bin/env python3
"""Build Saturn Bomberman's online disc from the retail disc, Saturn Bomberman (USA) MK-81070 V1.003 as Redump has it.

  mkbomb.py SRC.cue OUTDIR [--hook build/hook.bin] [--name BM8] [--loader build/loader.bin]

No retail file is written and none moves: 0KRNL.BIN, Hudson's network library XBAND/H2HLIBUS.BIN, FLD_KNL.BIN, the
retail front end and every other file stay byte for byte at their retail LBAs, unreferenced where they are old network
files (nothing loads the library or boots the old launcher). New files go after the last retail file, with a fresh
postgap, in a new root (the PVD names it; the retail root's sector stays as it was):

  0            our loader (sb/build/loader.bin), the root's first file (the IP's first read, now 0x00280000); the
               retail root's other records follow in their order (no file id moves), then ours
  OLDBOOT/0    the retail launcher `0` (the NetLink front end), its record only: its extent is the retail one
  AETHER/SB.BIN an empty slot for the switchboard (mkdisc.py --own-boot --keep-retail fills it)
  AETHER.DSC   the description: game BOMSS, IP BOMBIP.BIN, no library, our launcher
  HOOK.BIN     the hook image (.text and .data of build/hook.bin, to _image_end), read to its home by hook_boot
  BOMBIP.BIN   SAMPLEIP.BIN with hook_boot (.text2) in its tail, the IP's last jump (literal IP+0xEA8) on hook_boot and
               HOOK.BIN's LBA, size and CRC-32 in .text2's last 12 bytes (bomb_hookfile)

hook_boot reads HOOK.BIN, puts 0KRNL.BIN's words in RAM (bomb_sites.h bomb_boot: the per-get and input-step literals,
the save names, and the 26 literals that name the library's table slots, which name the hook's bomb_lib instead) and
enters the kernel. Every changed sector gets fresh EDC/ECC; the audio tracks are linked or copied. Never writes to SRC.
"""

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
from disclayout import (IP_FIRST_READ, LOADER_ADDR, USER, Disc, dir_record, iso_key, md5, pack_dir, put32,  # noqa: E402,F401
                        raw_records, rewrite_file, split_hook, symbols, u32, write_at)
# other patch steps take rewrite_file and symbols from here

RETAIL_MD5 = "b0911243c1b96bdab6ecb5a641e81b4b"     # Redump Saturn Bomberman (USA) (1S), Track 01
KRNL_MD5 = "1838edbb4add33a42f379a8f5e23e1ff"       # BOMSS/0KRNL.BIN
IP_MD5 = None                                       # SAMPLEIP.BIN: checked by its first read and last jump below
KRNL_BASE = 0x06006000
IP_BASE = 0x06002000
IP_JUMP_LIT = 0xEA8                                 # SAMPLEIP.BIN's last jump: mov.l @(lit),r3; jmp @r3 (0x06002EA0)
SYS_JUMP_LIT = 0xE28                                # the system IP's own code: `jmp` through this literal
GAME_DIR, IP_NAME, NEW_IP, HOOK_NAME, OLD_DIR = "BOMSS", "SAMPLEIP.BIN", "BOMBIP.BIN", "HOOK.BIN", "OLDBOOT"


def check_source(md5):
    """Only the vanilla Redump Track 01: never a modified or classic build."""
    if md5 != RETAIL_MD5:
        raise SystemExit("Track 01 md5 %s is not Saturn Bomberman (USA)'s Redump Track 01 %s" % (md5, RETAIL_MD5))


def bomb_ip(ip, text2, sym, hook_lba, hook_size, hook_crc):
    """BOMBIP.BIN: SAMPLEIP.BIN, hook_boot (.text2) at its link address after it, the last jump on hook_boot and
    bomb_hookfile (.text2's last 12 bytes) naming HOOK.BIN."""
    if u32(ip, IP_FIRST_READ) != KRNL_BASE or u32(ip, IP_JUMP_LIT) != KRNL_BASE:
        raise SystemExit("SAMPLEIP.BIN's first read / last jump are not the retail ones (%08X)" % KRNL_BASE)
    lits = [o for o in range(0x100, len(ip) - 3, 2) if u32(ip, o) == KRNL_BASE]
    if lits != [IP_JUMP_LIT]:
        raise SystemExit("SAMPLEIP.BIN names %08X at %s, not at %X alone" % (KRNL_BASE, [hex(x) for x in lits],
                                                                             IP_JUMP_LIT))
    t2 = sym["_text2"]
    if t2 < IP_BASE + len(ip) or not t2 <= sym["_hook_boot"] < sym["_text2_end"] or len(text2) != sym["_text2_end"] - t2:
        raise SystemExit("hook .text2 is not linked after SAMPLEIP.BIN (%08X)" % (IP_BASE + len(ip)))
    d = sym["_bomb_hookfile"] - t2
    if sym["_bomb_hookfile"] + 12 != sym["_text2_end"] or any(text2[d:]):
        raise SystemExit("bomb_hookfile is not .text2's last 12 bytes, zero in the build")
    k = bytearray(ip) + bytes(t2 - IP_BASE - len(ip)) + bytearray(text2)
    struct.pack_into(">III", k, t2 - IP_BASE + d, hook_lba, hook_size, hook_crc)
    struct.pack_into(">I", k, IP_JUMP_LIT, sym["_hook_boot"])
    return bytes(k)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cue")
    ap.add_argument("outdir")
    ap.add_argument("--hook", default=str(HERE / "build" / "hook.bin"))
    ap.add_argument("--name", default="BM8")
    front.args(ap)                  # --loader: ours; mkdisc.py --own-boot --keep-retail then fills AETHER/SB.BIN
    hookroom.args(ap)
    a = ap.parse_args()

    disc = Disc(a.cue)
    t1, date = disc.t1, disc.date
    check_source(md5(t1.data))
    names = {r[1]: r for r in disc.entries()}
    if disc.first() != "0" or names["0"][4]:
        raise SystemExit("the retail root's first file is not 0")
    for n in (OLD_DIR, "AETHER", mkdisc.DESC_NAME, NEW_IP, HOOK_NAME):
        if n in names:
            raise SystemExit("the retail root already has %s" % n)
    if md5(disc.file("0KRNL.BIN", GAME_DIR)[1]) != KRNL_MD5:
        raise SystemExit("0KRNL.BIN is not the MK-81070 V1.003 one this port was written for")
    if disc.first(GAME_DIR) != "0KRNL.BIN":
        raise SystemExit("0KRNL.BIN is not BOMSS's first file: the launcher loads the game directory's first file")
    disc.check_ecc(disc.root[0])

    sym = symbols(Path(a.hook).with_suffix(".sym"))
    tail, text2 = split_hook(Path(a.hook).read_bytes(), sym)
    hf = tail + bytes(sym["_image_end"] - sym["_hook_start"] - len(tail))
    loader = front.blobs(a)["LOADER.BIN"]
    dsc = mkdisc.desc_text(dict(mkdisc.disc_desc(t1, disc.root)[0], info=None, ip=NEW_IP, lib=None, launcher=None))

    disc.cut()
    hookroom.leave(a, disc, hf)
    root, old_dir, sb_dir = disc.append(bytes(1)), disc.append(bytes(1)), disc.append(bytes(1))
    hook_lba = disc.append(hf)
    bip = bomb_ip(disc.file(IP_NAME)[1], text2, sym, hook_lba, len(hf), zlib.crc32(hf))
    new = {n: dir_record(n, lba if lba else disc.append(d), len(d), False, date) for n, lba, d in (
        ("0", 0, loader), (mkdisc.DESC_NAME, 0, dsc), (NEW_IP, 0, bip), (HOOK_NAME, hook_lba, hf))}
    image = dir_record(mkdisc.IMAGE, disc.append(bytes(front.SB_SLOT)), front.SB_SLOT, False, date)
    disc.close()

    # The retail root's records in their order, so no file id moves (BOMSS stays record 3, the boot directory), `0`
    # ours in place; our new records appended after them, as mkdisc.py appends COVER.BIN.
    retail = {r[1]: raw for r, raw in raw_records(t1, *disc.root) if r[1] not in (".", "..")}
    kept = [new["0"] if n == "0" else raw for n, raw in retail.items()]
    ours = ([dir_record("AETHER", sb_dir, USER, True, date)] +
            [new[n] for n in sorted((mkdisc.DESC_NAME, NEW_IP, HOOK_NAME), key=iso_key)] +
            [dir_record(OLD_DIR, old_dir, USER, True, date)])
    for lba, raws in ((root, kept + ours), (old_dir, [retail["0"]]), (sb_dir, [image])):
        write_at(t1, lba, pack_dir(lba, USER, root, USER, raws, date))
    # `..` of the retail root's subdirectories names the retail root: they stay as they were (no retail sector moves)

    sysip = disc.ip(2 * USER)
    if u32(sysip, IP_FIRST_READ) != 0x06010000 or u32(sysip, SYS_JUMP_LIT) != 0x06010000:
        raise SystemExit("the system IP's first read / jump are not the retail launcher's 06010000")
    put32(sysip, IP_FIRST_READ, LOADER_ADDR)
    put32(sysip, SYS_JUMP_LIT, LOADER_ADDR)
    disc.write_ip(sysip)
    pvd = bytearray(t1.user(16))
    pvd[156:190] = dir_record("\x00", root, USER, True, date)
    t1.write_user(16, bytes(pvd))
    mkdisc.path_tables(t1)

    cue = disc.write(a.outdir, a.name)
    front.finish(a, cue.parent / mkdisc.parse_cue(cue)[0], keep=True)
    check, src = Disc(cue), Disc(a.cue)
    assert check.first() == "0" and check.file("0")[1] == loader, "verify failed (loader first)"
    assert check.file(HOOK_NAME)[1] == hf, "verify failed (HOOK.BIN)"
    assert check.file(NEW_IP)[1] == bip, "verify failed (BOMBIP.BIN)"
    retail = mkdisc.iso_extents(src.t1.data)[0]
    for p, ext in retail.items():
        assert check.t1.extent(*ext) == src.t1.extent(*ext), "verify failed (retail %s changed)" % p
    print("HOOK.BIN     hook image %d bytes at %08X, lba %d, crc32 %08X" % (len(hf), sym["_hook_start"], hook_lba,
                                                                         zlib.crc32(hf)))
    print("BOMBIP.BIN   SAMPLEIP.BIN + hook_boot %d bytes at %08X; its last jump %08X -> %08X" % (
        len(text2), sym["_text2"], KRNL_BASE, sym["_hook_boot"]))
    print("0            our loader's slot (%d bytes); OLDBOOT/0 the retail launcher, unreferenced" % len(loader))
    print("retail       every file unchanged at its retail LBA (%d files)" % len(retail))
    print("wrote        %s" % cue)
    print("track01      md5 %s" % md5(check.t1.data))


if __name__ == "__main__":
    main()
