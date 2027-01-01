#!/usr/bin/env python3
"""mk3dd.py: the Three Dirty Dwarves 3P online disc from the retail disc, Three Dirty Dwarves (USA) T-30401H V1.011 as
Redump has it (Track 01 md5 14aad12cee42a5d1119cf3c8560e7d3a). No classic build is needed or taken.

  mk3dd.py RETAIL.cue OUTDIR --lib DIR [--hook build/hook.bin] [--name SBTDD3]   (mkonline.py SBTDD3 runs it, then
                                                                                mkdisc.py)

The game's code changes are the user's Three Dirty Dwarves port's (val12) hook sites, on the retail files: 46 pool
words (SITES) of 0BOOT.DAT, LOGO.OVL, DUKSEGA.BIN and STAGE2/7/10/13/14.OVL, each checked against its retail word,
and the online save's name in LOGO.OVL (3DWARVES_ON). 0BOOT.DAT and DUKSEGA.BIN are never written (RAM_FILES: the
old-bytes scanner flags both for the SDK code they share with the old boot files): their sites are tdd_sites.h's,
which the hook puts in RAM. The layout: our loader as root `0`, TDDIP.BIN, HOOK.BIN, the slots front.blobs gives
(mkdisc.py's own_tree turns them into AETHER/SB.BIN and AETHER.DSC), and TDD/ (the game directory: the retail root's
own sectors and records, with its 19 directories and every retail file at its retail LBA). LOGO.OVL and the five
STAGE overlays are patched in place (same LBAs and sizes). HOOK.BIN is the hook image (.text and .data of
build/hook.bin, to _image_end). TDDIP.BIN is the retail IP with hook_boot (.text2) in its zero tail, the AIP's jmp
literal (IP+0xE48) on it and HOOK.BIN's LBA, size and CRC-32 in .text2's last 12 bytes (tdd_hookfile): hook_boot reads
HOOK.BIN to 0x060FC100 and checks it, zeroes the RAM val12's stub left zero, puts 0BOOT's sites in RAM and enters
0BOOT. The boot IP (sectors 0-15): the retail header with area JTUBKAEL and a jump to our loader (every region boots).
mkdisc.py then puts the switchboard in place (--mailbox 060FC0FC --save 3DWARVES_ON:060FC000:10). New sectors go
after the last retail file, with a fresh postgap. Every changed sector gets fresh EDC/ECC; the audio tracks are linked
or copied. Never writes to the source."""

import argparse
import re
import struct
import sys
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
import hookroom  # noqa: E402
import onlinesave  # noqa: E402
from disclayout import (AREAS, IP_FIRST_READ, USER, Disc, all_areas_ip, finish, listing, md5,  # noqa: E402,F401
                        put32, read_files, rewrite_file, split_hook, symbols, system_area, u32, write_at)
from mkdisc import parse_cue, track01_md5  # noqa: E402,F401
# these two, listing, read_files and system_area are test_tdd3.py's

RETAIL_MD5 = "14aad12cee42a5d1119cf3c8560e7d3a"     # Redump Three Dirty Dwarves (USA), Track 01
BOOT_MD5 = "77b65382a708c5f6814fda1a4f608041"       # its /0BOOT.DAT
EXE, BOOT_SIZE = 0x06010000, 243464                 # 0BOOT.DAT's load address and size
OVL = 0x06060000                                    # DUKSEGA.BIN and every .OVL
HOOK_BASE, HOOK_MAX = 0x060FC100, 0x06100000
IP_BASE, IP_FILE = 0x06002000, 0x2000
IP_JUMP_LIT, IP_TAIL = 0xE48, 0xE4C    # the AIP's jmp literal
TEXT2 = 0x06003400                                  # hook_boot's home in TDDIP.BIN
SAVE_ADDR, SAVE_MAX = 0x060FC000, 0x10              # the session's save (mkonline.py --save, hook.c LS_SAVE_AT)
SAVE_NAME_AT, RETAIL_SAVE, SAVE_NAME = 0x060632D4, b"THREE_DIRTY", b"3DWARVES_ON"   # LOGO.OVL's BUP name
GAME_DIR, INFO_DIR, IP_NAME = "TDD", "GAMEINFO", "TDDIP.BIN"
HOOK_NAME = "HOOK.BIN"                              # the hook image hook_boot reads (hook.c tdd_hookfile)
RAM_FILES = ("0BOOT.DAT", "DUKSEGA.BIN")            # never written: their sites go in RAM (tdd_sites.h)
GAME_ID = 0x00010004                                # val12's GAMEINFO
TITLE = "THREE DIRTY DWARVES"

# (file, pool word, retail word, new: a hook symbol, a value, or None to leave it): the user's val12 ptr_swap sites
# (all 45 of them, each sole loader in the user's NOTES) and the sync read loop's (0x06037818, not a val12 site).
SITES = [
    ("0BOOT.DAT", 0x0602E8F4, 0x06040AAC, "_tdd_frame"),
    ("0BOOT.DAT", 0x0602904C, 0x0602E910, "_tdd_vbl"),
    ("0BOOT.DAT", 0x06029050, 0x0602E960, "_tdd_vbo"),
    ("0BOOT.DAT", 0x0602EC0C, 0x0602EC14, "_tdd_parse"),
    ("0BOOT.DAT", 0x06028E54, 0x06034624, "_tdd_fsinit"),
    ("0BOOT.DAT", 0x060289E4, 0x060347FC, "_tdd_load"),
    ("0BOOT.DAT", 0x06029F18, 0x060347FC, "_tdd_load"),
    ("0BOOT.DAT", 0x06035414, 0x060347FC, "_tdd_load"),
    ("0BOOT.DAT", 0x06028E7C, 0x060347FC, "_tdd_logo_load"),
    ("0BOOT.DAT", 0x06028B94, 0x060347FC, "_tdd_duk_load"),
    ("0BOOT.DAT", 0x06028BB4, 0x060315D4, "_tdd_post_video"),
    ("0BOOT.DAT", 0x0602A47C, 0x060351CC, "_tdd_pause_tick"),
    ("0BOOT.DAT", 0x06028E9C, 0x0602AD80, "_tdd_continue"),
    ("0BOOT.DAT", 0x0602953C, 0x0602A4FC, "_tdd_exitreq"),
    ("0BOOT.DAT", 0x06029208, 0x060346A0, None),            # val12 name barriers: no barrier in lockstep
    ("0BOOT.DAT", 0x0603498C, 0x060346A0, None),
    ("0BOOT.DAT", 0x06034E38, 0x060346A0, None),
    ("0BOOT.DAT", 0x06021874, 0x06037AFC, "_tdd_nwexec_c"),
    ("0BOOT.DAT", 0x06021848, 0x06034CA0, "_tdd_strstop_c"),
    ("0BOOT.DAT", 0x0602E950, 0x06040B38, "_tdd_fchg"),
    ("0BOOT.DAT", 0x0602E954, 0x0602F4F8, "_tdd_fstep"),
    ("0BOOT.DAT", 0x06029F24, 0x060FFFFC, 0x060FBFFC),      # heap carve (16 KB): the hook lives above it
    ("0BOOT.DAT", 0x06037818, 0x06037AFC, "_tdd_ldexec"),   # the sync read loop (not a val12 site): masked loads
    ("0BOOT.DAT", 0x0603B520, 0x0603CCE8, "_tdd_cdstat"),   # GFS's CD status poll (not a val12 site): masked waits
    ("LOGO/LOGO.OVL", 0x060619F0, 0x060347FC, "_tdd_load"),
    ("LOGO/LOGO.OVL", 0x06061B0C, 0x060347FC, "_tdd_load"),
    ("LOGO/LOGO.OVL", 0x06061648, 0x060FFFFC, 0x060FBFFC),
    ("LOGO/LOGO.OVL", 0x060616A8, 0x0602E9B0, "_tdd_padreset"),
    ("LOGO/LOGO.OVL", 0x060618D0, 0x0600026C, "_tdd_softreset_vec"),
    ("LOGO/LOGO.OVL", 0x060601D4, 0x06000354, "_tdd_bup_vec"),
    ("LOGO/LOGO.OVL", 0x06060344, 0x06000354, "_tdd_bup_vec"),
    ("LOGO/LOGO.OVL", 0x060604AC, 0x06000354, "_tdd_bup_vec"),
    ("LOGO/LOGO.OVL", 0x06061E60, 0x06000354, "_tdd_bup_vec"),
    ("LOGO/LOGO.OVL", 0x0606226C, 0x06000354, "_tdd_bup_vec"),
    ("LOGO/LOGO.OVL", 0x06062FC0, 0xE6006133, 0xE6E06133),   # the fresh save: level 15 reached on every difficulty
    ("STAGE2/STAGE2.OVL", 0x060604D4, 0x060347FC, "_tdd_load"),
    ("STAGE7/STAGE7.OVL", 0x06060340, 0x060347FC, "_tdd_load"),
    ("STAGE10/STAGE10.OVL", 0x0606033C, 0x060347FC, "_tdd_load"),
    ("STAGE13/STAGE13.OVL", 0x06060328, 0x060347FC, "_tdd_load"),
    ("STAGE14/STAGE14.OVL", 0x0606321C, 0x06037AFC, "_tdd_nwexec_c"),
    ("DUKSEGA.BIN", 0x060605EC, 0x060604E0, "_tdd_duk_vbl"),
    ("DUKSEGA.BIN", 0x060605F0, 0x06060544, "_tdd_duk_vbo"),
    ("DUKSEGA.BIN", 0x060605F4, 0x0602E9B0, "_tdd_padreset"),
    ("DUKSEGA.BIN", 0x06060A04, 0x0606D770, None),          # val12 video keepalives: the VBL keeps the line
    ("DUKSEGA.BIN", 0x06060F04, 0x0606D770, None),
    ("DUKSEGA.BIN", 0x060610AC, 0x0606D770, None),
    ("DUKSEGA.BIN", 0x060610A4, 0x06068F60, None),
    ("DUKSEGA.BIN", 0x060600C8, 0x06100000, 0x060FC000),
    ("DUKSEGA.BIN", 0x06061858, 0x06041F84, "_tdd_duk_malloc"),   # the allocation guard (the user's fix round 2)
    ("DUKSEGA.BIN", 0x060618A0, 0x06041F84, "_tdd_duk_calloc"),
]
FILES = sorted({e[0] for e in SITES})


def site_off(fname, site):
    return site - (EXE if fname == "0BOOT.DAT" else OVL)


def check_source(md5):
    """Only the vanilla Redump Track 01: never val12, a region-patched copy or any other build."""
    if md5 != RETAIL_MD5:
        raise SystemExit("Track 01 md5 %s is not Three Dirty Dwarves (USA)'s Redump Track 01 %s" % (md5, RETAIL_MD5))


def new_word(entry, sym):
    _, _, old, new = entry
    return sym[new] if isinstance(new, str) else old if new is None else new


def ram_sites(path=None):
    """tdd_sites.h's tables as SITES entries: [(file, pool word, retail word, "_symbol" or a value)]."""
    out = []
    src = Path(path or HERE / "tdd_sites.h").read_text()
    for m in re.finditer(r"/\* @table \w+ (\S+) \*/(.*?)/\* @end \*/", src, re.S):
        for a, o, v in re.findall(r"TS\((0x[0-9A-Fa-f]+), (0x[0-9A-Fa-f]+), (\w+)\)", m.group(2)):
            out.append((m.group(1), int(a, 16), int(o, 16), int(v, 16) if v.startswith("0x") else "_" + v))
    return out


def patch_files(files, sym):
    """The retail files (name -> bytes) -> ours: every site checked against its retail word first, then those outside
    RAM_FILES written; the online save's name. Refuses anything that is not the retail files."""
    if len(files["0BOOT.DAT"]) != BOOT_SIZE:
        raise SystemExit("0BOOT.DAT is %d bytes, not the retail %d" % (len(files["0BOOT.DAT"]), BOOT_SIZE))
    out = {k: bytearray(v) for k, v in files.items()}
    for f, site, old, _ in SITES:
        if u32(out[f], site_off(f, site)) != old:
            raise SystemExit("not the retail %s: %08X holds %08X, not %08X" % (
                f, site, u32(out[f], site_off(f, site)), old))
    for e in SITES:
        if e[0] not in RAM_FILES:
            put32(out[e[0]], site_off(e[0], e[1]), new_word(e, sym))
    onlinesave.rename(out["LOGO/LOGO.OVL"], SAVE_NAME_AT - OVL, RETAIL_SAVE, SAVE_NAME)
    return {k: bytes(v) for k, v in out.items()}


def hook_file(tail, sym):
    """HOOK.BIN: the hook image (.text and .data), padded to _image_end, as hook_boot reads it to 0x060FC100."""
    if sym["_hook_start"] != HOOK_BASE or sym["_hook_end"] > HOOK_MAX:
        raise SystemExit("hook.bin is not linked for %08X..%08X" % (HOOK_BASE, HOOK_MAX))
    n = sym["_image_end"] - HOOK_BASE
    if len(tail) > n:
        raise SystemExit("hook image longer than its link map")
    return tail + bytes(n - len(tail))


def tdd_ip(ip, text2, sym, hook_lba, hook_size, hook_crc):
    """The retail IP (0x2000 bytes) the switchboard copies to 0x06002000: hook_boot in its zero tail, the AIP's jmp
    literal on hook_boot, HOOK.BIN's LBA, size and CRC-32 in tdd_hookfile (.text2's last 12 bytes)."""
    k = bytearray(ip[:IP_FILE])
    if u32(k, IP_FIRST_READ) != EXE or u32(k, IP_JUMP_LIT) != EXE:
        raise SystemExit("IP first read / AIP jmp literal are not the retail ones (%08X)" % EXE)
    lits = [o for o in range(0x100, IP_FILE, 4) if u32(k, o) == EXE]
    if lits != [IP_JUMP_LIT]:
        raise SystemExit("the IP names %08X at %s, not at %X alone" % (EXE, [hex(x) for x in lits], IP_JUMP_LIT))
    if sym["_text2"] != TEXT2 or not TEXT2 <= sym["_hook_boot"] < sym["_text2_end"] <= IP_BASE + IP_FILE or \
            len(text2) != sym["_text2_end"] - TEXT2:
        raise SystemExit("hook .text2 is not linked for %08X..%08X" % (TEXT2, IP_BASE + IP_FILE))
    if any(k[IP_TAIL:]):
        raise SystemExit("the IP tail from %08X is not empty" % (IP_BASE + IP_TAIL))
    d = sym["_tdd_hookfile"] - IP_BASE
    if sym["_tdd_hookfile"] + 12 != sym["_text2_end"] or any(text2[d - (TEXT2 - IP_BASE):]):
        raise SystemExit("tdd_hookfile is not .text2's last 12 bytes, zero in the build")
    k[TEXT2 - IP_BASE:TEXT2 - IP_BASE + len(text2)] = text2
    struct.pack_into(">III", k, d, hook_lba, hook_size, hook_crc)
    put32(k, IP_JUMP_LIT, sym["_hook_boot"])
    return bytes(k)


def system_ip(ip):
    """Sectors 0-15 for a USA and Taiwan IP: every region (JTUBKAEL), a jump to our loader."""
    if ip[0xE00:0xE20] != AREAS[0x40:0x60] or ip[0xE20:0xE40] != AREAS[0x20:0x40]:
        raise SystemExit("the IP's area codes are not the retail USA and TAIWAN ones")
    return all_areas_ip(ip)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cue", help="the retail disc's .cue (Redump)")
    ap.add_argument("outdir")
    ap.add_argument("--hook", default=str(HERE / "build" / "hook.bin"), help="the hook (hook.sym beside it)")
    front.args(ap)
    hookroom.args(ap)
    ap.add_argument("--name", default="SBTDD3")
    a = ap.parse_args()

    disc = Disc(a.cue)
    check_source(md5(disc.t1.data))
    if disc.first() != "0BOOT.DAT":
        raise SystemExit("0BOOT.DAT is not the root's first record: FLD_KNL loads the game directory's first file")
    brec, b0 = disc.file("0BOOT.DAT")
    if md5(b0) != BOOT_MD5:
        raise SystemExit("0BOOT.DAT is not the retail one")
    disc.check_ecc(brec[2])
    for r in disc.entries():                # their ".." names the retail root, which becomes TDD/ in place
        if r[4] and (disc.record("..", r[1])[2:4] != disc.root or any(x[4] for x in disc.entries(r[1]))):
            raise SystemExit("%s is not one level below the root" % r[1])

    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    tail, text2 = split_hook(hook, sym)
    retail = {f: disc.file(f) for f in FILES}
    new = patch_files({f: data for f, (_, data) in retail.items()}, sym)
    hf = hook_file(tail, sym)
    sysip = disc.ip(16 * USER)
    disc.write_ip(system_ip(sysip))
    # The patched game files in place (same LBA, same size; the last sector's tail kept); RAM_FILES are not written.
    for f in FILES:
        if f not in RAM_FILES:
            rec, size = retail[f][0], len(new[f])
            if size != rec[3]:
                raise SystemExit("%s changed size" % f)
            write_at(disc.t1, rec[2], new[f] + disc.t1.extent(rec[2], size + -size % USER)[size:])

    # TDD/ is the retail root, unchanged: the game reads it by its boot directory (the switchboard's dir_fid), its 19
    # directories through their own ".." (the retail root's LBA).
    blobs = front.blobs(a)
    disc.cut()
    hookroom.leave(a, disc, hf)
    disc.lay_out(blobs, GAME_DIR, INFO_DIR, IP_NAME, sysip[:IP_FILE], GAME_ID, TITLE, extra=[(HOOK_NAME, hf)])
    hook_lba = disc.record(HOOK_NAME)[2]
    kip = tdd_ip(sysip, text2, sym, hook_lba, len(hf), zlib.crc32(hf))
    rewrite_file(disc.t1, disc.record(IP_NAME), kip)
    cue = disc.write(a.outdir, a.name)
    check = finish(a, cue, blobs, IP_NAME, kip, GAME_DIR, "0BOOT.DAT")
    trec, got = check.file("0BOOT.DAT", GAME_DIR)
    assert trec[2:4] == brec[2:4] and got == b0, "verify failed (TDD/0BOOT.DAT is not the retail file at its LBA)"
    hrec, got = check.file(HOOK_NAME)
    assert hrec[2] == hook_lba and got == hf, "verify failed (HOOK.BIN)"
    for f in FILES:
        rec, got = check.file(f, GAME_DIR)
        assert rec[2:4] == retail[f][0][2:4], f + " moved"
        assert got == new[f], f
    print("TDDIP.BIN    hook_boot %d bytes at %08X, AIP jmp %08X -> %08X" % (
        len(text2), TEXT2, EXE, sym["_hook_boot"]))
    print("HOOK.BIN     hook image %d bytes (to %08X at %08X), lba %d, crc32 %08X" % (
        len(hf), sym["_image_end"], HOOK_BASE, hook_lba, zlib.crc32(hf)))
    print("sites        %d of %d on the disc in %d files, %d in RAM (0BOOT.DAT, DUKSEGA.BIN unchanged); save name %s" % (
        sum(1 for e in SITES if e[0] not in RAM_FILES and new_word(e, sym) != e[2]), len(SITES),
        len(FILES) - len(RAM_FILES), len(ram_sites()), SAVE_NAME.decode()))
    disc.print_layout()
    print("wrote        %s" % cue)
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
