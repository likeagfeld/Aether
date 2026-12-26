#!/usr/bin/env python3
"""Build Virtua Racing (USA) as an online disc with the lockstep hook (2 players).

  mkvr.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBVRACE] [--plain]

0 (the first program) and VRSRCDIR/VRCODELO (the second, at 0x00200000) are changed in place at their own sectors: LITS,
CODE and the waits for a vblank (WAITS). The game's IP grows to 0x2000 bytes with the hook in its tail and its last jump
through hook_boot: VRIP.BIN on the online disc. The hook's .late goes over VRSRCDIR/CARS0000/TEMPTITL, a picture nothing
reads. --plain: the stock layout, the hook in the system IP (rig probes). Never writes to SRC."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
import onlinesave  # noqa: E402
from disclayout import (IP_FIRST_READ, LOADER_ADDR, Disc, finish, md5, parse_args, patch_lits, print_lits,  # noqa: E402
                        put32, put_hook, rewrite_file, symbols, u32)

T1_MD5 = "3879222252c6cd12c5311ef9e05ec9e3"
EXE_BASE, EXE_SIZE, LO_BASE, LO_SIZE = 0x06010000, 116784, 0x00200000, 122756
IP_BASE, HOOK_BASE = 0x06002000, 0x06003000
GAME_FILE, LO_FILE, LO_DIR, GAME_DIR, INFO_DIR, IP_FILE = "0", "VRCODELO", "VRSRCDIR", "VRACE", "VRINFO", "VRIP.BIN"
LATE_FILE = ("TEMPTITL", "VRSRCDIR/CARS0000")
GAME_ID, TITLE = 0x00565243, "VIRTUA RACING"
IP_SIZE, IP_SIZE_FIELD, IP_JUMP_LIT = 0x2000, 0xE0, 0xF08
# mov.w @rN,r1; tst r1,r1; bf back: who waits until a vblank clears 0x06074E96. A trapa #34 comes first in place of the branch
WAITS = (0x0601C0BA, 0x0601C0E6, 0x0601C258, 0x0601CE78, 0x0601F908, 0x0601F93E, 0x06022586, 0x060225E2, 0x06022778,
         0x06022784, 0x06022790)
WAITS_LO = (0x00200FA2, 0x00200FD4, 0x00201090, 0x00203796, 0x00203C26, 0x0020587A, 0x00205B7C, 0x00206026, 0x00206544,
         0x00206550, 0x0020655C, 0x00206F0A, 0x00207294, 0x002078AA, 0x002081D6, 0x00208B68, 0x00208C1A, 0x00208DFA,
         0x00208F82, 0x00209012, 0x002091DA, 0x0020A572, 0x0020B676, 0x0020BA40, 0x0020BA66, 0x0020F1EE, 0x0020F64E,
         0x0020F864, 0x0021128C, 0x002124D2, 0x00215C7E, 0x00215D1A, 0x002169F8, 0x00216BC8, 0x00216C2C, 0x0021AF6A)
TRAP = bytes.fromhex("c322")
LITS = ((0x06010310, 0x0601DEB0, "_hook_vblank"), (0x0601DF84, 0x06022948, "_hook_pads"), (0x060125B0, 0x002169BC, "_hook_frame"),
        (0x06012E84, 0x0601D41C, "_hook_until"), (0x0601010C, 0x00216BFE, "_hook_loaded"), (0x06012AFC, 0x06018074, "_hook_camera"),
        (0x06012B00, 0x0601B124, "_hook_scene"), (0x06012CD0, 0x06021C10, "_hook_texts"),
        (0x06012E20, 0x00215E60, "_hook_sky"))
LITS += ((0x06013198, 0x0601A078, "_hook_go"), (0x060131B0, 0x06019C5C, "_hook_radar"), (0x060131B4, 0x06019744, "_hook_radar2"),
         (0x060131B8, 0x060190AC, "_hook_revs"), (0x06021340, 0x002161BE, "_hook_best"), (0x060221CC, 0x002161BE, "_hook_lap"),
         (0x0601A4BC, 0x00201D2A, "_hook_result"))
LITS += tuple((a, 0x0021625C, "_hook_says") for a in (0x06020F0C, 0x06020FE0, 0x06021148, 0x060211C4))
SWAPS = (0x0020154C, 0x00204164, 0x00204418, 0x00205FD4, 0x00207CDC, 0x00207E0C, 0x00208380, 0x00208EF4, 0x0020BA80, 0x0020D220,
         0x0020D380, 0x0020F3F8, 0x0020F8BC, 0x0021501C, 0x00215120)
LITS_LO = tuple((a, 0x06012D9C, "_hook_swap") for a in SWAPS) + ((0x0021825C, 0x06021C10, "_hook_texts"),
     (0x00219D24, 0x0601E3BA, "_hook_film"), (0x0020931C, 0x002122F2, "_hook_records"))
CODE = ()
CODE_LO = ()


def waits(blob, base, places):
    out = []
    for a in places:
        at = a - base
        was = bytes(blob[at:at + 6])
        if was[:2] not in (b"\x61\x21", b"\x61\x31") or was[2:5] not in (b"\x21\x18\x8b", b"\x21\x18\x8f") or was[5] != 0xFC:
            raise SystemExit("%08X is no wait" % a)
        out.append((at, was, TRAP + was[:4]))
    onlinesave.poke(blob, out)


def edits(base, code):
    return [(p - base, bytes.fromhex(was), bytes.fromhex(new)) for p, was, new in code]


def main():
    a = parse_args(HERE / "build" / "hook.bin", "SBVRACE", "0 first, the hook in the system IP")
    disc = Disc(a.cue)
    if md5(disc.t1.data) != T1_MD5:
        raise SystemExit("Track 01 is not the USA one this patch was written for")
    disc.check_ecc(16)
    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    n = sym["_hook_end"] - HOOK_BASE
    tail, late = hook[:n], hook[n:]
    rec, exe = disc.file(GAME_FILE)
    lorec, lo = disc.file(LO_FILE, LO_DIR)
    if (len(exe), len(lo)) != (EXE_SIZE, LO_SIZE) or len(late) != sym["_text2_end"] - sym["_text2"] or \
            sym["_hook_start"] != HOOK_BASE:
        raise SystemExit("0, VRCODELO or the hook is not the size expected")
    patch_lits(exe, EXE_BASE, LITS, sym)
    patch_lits(lo, LO_BASE, LITS_LO, sym)
    waits(exe, EXE_BASE, WAITS)
    waits(lo, LO_BASE, WAITS_LO)
    onlinesave.poke(exe, edits(EXE_BASE, CODE))
    onlinesave.poke(lo, edits(LO_BASE, CODE_LO))
    sysip = disc.ip(IP_SIZE)
    if u32(sysip, IP_JUMP_LIT) != EXE_BASE or u32(sysip, IP_FIRST_READ) != EXE_BASE:
        raise SystemExit("the IP's first read or jump is not where this patch was written for")
    ip = bytearray(sysip)
    put_hook(ip, HOOK_BASE - IP_BASE, tail)
    put32(ip, IP_JUMP_LIT, sym["_hook_boot"])
    put32(ip, IP_SIZE_FIELD, IP_SIZE)
    rewrite_file(disc.t1, rec, exe)
    rewrite_file(disc.t1, lorec, lo)
    rewrite_file(disc.t1, disc.file(*LATE_FILE)[0], late)
    if a.plain:
        disc.write_ip(ip)
        cue = disc.write(a.outdir, a.name)
    else:
        put32(sysip, IP_FIRST_READ, LOADER_ADDR)
        put32(sysip, IP_JUMP_LIT, LOADER_ADDR)
        disc.cut()
        disc.write_ip(sysip)
        blobs = front.blobs(a)
        disc.lay_out(blobs, GAME_DIR, INFO_DIR, IP_FILE, bytes(ip), GAME_ID, TITLE, new_tables=True,
                     order=lambda ours, stock: ["0"] + ours + [n for n in stock if n != GAME_FILE])   # `0` is our loader here
        cue = disc.write(a.outdir, a.name)
        check = finish(a, cue, blobs, IP_FILE, bytes(ip), GAME_DIR, GAME_FILE)
        assert check.file(GAME_FILE, GAME_DIR)[1] == exe and check.file(LO_FILE, LO_DIR)[1] == lo and \
            check.file(*LATE_FILE)[1] == late, "verify failed (the game's files)"
    print_lits(GAME_FILE, LITS, sym)
    print_lits(LO_FILE, LITS_LO, sym)
    print("wrote        %s" % cue)
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
