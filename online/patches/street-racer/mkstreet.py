#!/usr/bin/env python3
"""Build Street Racer Extra (Japan) as an online disc with the lockstep hook (2 to 8 players).

  mkstreet.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBSTREET] [--plain]

"0", the resident program, and MAPS/SRMJAP.BIN, the menus' program, are changed in place (LITS, MAPS_LITS, ENTRIES); "0" grows by
the hook, which its start code calls. The save has a name of its own (NAMES). The game's IP stays the retail one: STRTIP.BIN on the online disc, whose root lists the
retail files too, as the game finds them there. --plain: the stock layout (rig probes). Never writes to SRC."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
import onlinesave  # noqa: E402
from disclayout import (IP_FIRST_READ, LOADER_ADDR, USER, Disc, finish, md5, parse_args, patch_lits, print_lits,  # noqa: E402
                        put32, symbols, u32)

T1_MD5 = "c443dbeb05cee26a07dc177e89ff86ef"
EXE_BASE, EXE_SIZE, HOOK_BASE = 0x06008000, 228632, 0x0603FD18
MAPS_BASE, MAPS_SIZE = 0x00200000, 582472
GAME_FILE, GAME_DIR, INFO_DIR, IP_FILE = "0", "STREET", "STRTINFO", "STRTIP.BIN"
MAPS_FILE, MAPS_DIR = "SRMJAP.BIN", "MAPS"
GAME_ID, TITLE = 0x00535452, "STREET RACER EXTRA"
IP_SIZE, IP_JUMP_LIT = 0x2000, 0xEA8
LITS = ((0x0600804C, 0x06010464, "_hook_boot"), (0x060105B4, 0x0020F62C, "_hook_title"),
        (0x06026408, 0x06025724, "_hook_in"), (0x0602640C, 0x06025F90, "_hook_out"),
        (0x06021398, 0x060D64C4, "_hook_count"), (0x06021448, 0x060D64C4, "_hook_count"),
        (0x060107DC, 0x06020F94, "_hook_race"), (0x060107D8, 0x06022598, "_hook_draw"),
        (0x060163B0, 0x06022598, "_hook_draw"), (0x060165D4, 0x06022598, "_hook_draw"),
        (0x0601522C, 0x06018A88, "_hook_near"), (0x06018628, 0x06018A88, "_hook_near"),
        (0x060227D4, 0x00211924, "_hook_notes"), (0x06011118, 0x002031F8, "_hook_speeds"), (0x06011504, 0x00200000, "_hook_course"), (0x060115B4, 0x00202E34, "_hook_screen"),
        (0x060258EC, 0x060C7788, "_hook_views"), (0x06025B0C, 0x060C7788, "_hook_views"),
        (0x06025F2C, 0x060C7788, "_hook_views"), (0x06026540, 0x060C7788, "_hook_views"))
BUP_TBL = (0x0020073C, 0x002007AC, 0x00200A38, 0x00200B1C, 0x00200C28, 0x00200D48, 0x00200E2C, 0x002010D8)
MAPS_LITS = tuple((a, 0x06000354, "_hook_bup_tbl") for a in BUP_TBL) + (
    (0x002006B4, 0x06000358, "_hook_bup_init_ptr"), (0x00200D3C, 0x06000358, "_hook_bup_init_ptr"),
    (0x00214408, 0x060C7A08, "_hook_button"), (0x00214788, 0x00214168, "_hook_movie"),
    (0x00207DEC, 0x060D47CC, "_hook_none"), (0x00207DF0, 0x00203730, "_hook_page"),
    (0x00211F98, 0x0602179C, "_hook_sign"))
JUMP = bytes.fromhex("d001402b00090009")        # mov.l @(4,pc),r0; jmp @r0; nop; nop; .long
RETAIL_SAVE, ONLINE_SAVE, NAMES = b"STREETRACER", b"STREET_R_ON", (0x002007B0, 0x00210974)
ENTRIES = ((0x06020F94, "2f862f964f22d90bd40b6892", "_hook_frame"), (0x06020FDC, "4f22d105410b0009d2046122", "_hook_fade_out"))


def patch_entries(blob, base, entries, sym):
    for at, stock, name in entries:
        if blob[at - base:at - base + 12] != bytes.fromhex(stock):
            raise SystemExit("%08X is not the stock code" % at)
        blob[at - base:at - base + 12] = JUMP + sym[name].to_bytes(4, "big")


def main():
    a = parse_args(HERE / "build" / "hook.bin", "SBSTREET", "the retail root with the hook in the program")
    disc = Disc(a.cue)
    if md5(disc.t1.data) != T1_MD5:
        raise SystemExit("Track 01 is not the Japanese one this patch was written for")
    disc.check_ecc(16)
    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    rec, exe = disc.file(GAME_FILE)
    maps_rec, maps = disc.file(MAPS_FILE, MAPS_DIR)
    if len(exe) != EXE_SIZE or len(maps) != MAPS_SIZE or len(hook) != sym["_hook_end"] - HOOK_BASE:
        raise SystemExit("a program or the hook is not the size expected")
    patch_lits(exe, EXE_BASE, LITS, sym)
    patch_entries(exe, EXE_BASE, ENTRIES, sym)
    patch_lits(maps, MAPS_BASE, MAPS_LITS, sym)
    for at in NAMES:
        onlinesave.rename(maps, at - MAPS_BASE, RETAIL_SAVE, ONLINE_SAVE)
    exe += hook
    sysip = disc.ip(IP_SIZE)
    if u32(sysip, IP_JUMP_LIT) != EXE_BASE or u32(sysip, IP_FIRST_READ) != EXE_BASE:
        raise SystemExit("the IP's first read or jump is not where this patch was written for")
    ip = bytes(sysip)
    stock = [n for n in disc.names() if n != GAME_FILE]     # the root's own "0" is our loader; the game's is in GAME_DIR alone
    disc.cut()
    disc.set_extent(rec, disc.append(exe), len(exe))
    disc.set_extent(maps_rec, disc.append(maps), len(maps))
    if a.plain:
        disc.close()
        cue = disc.write(a.outdir, a.name)
    else:
        put32(sysip, IP_FIRST_READ, LOADER_ADDR)
        put32(sysip, IP_JUMP_LIT, LOADER_ADDR)
        disc.write_ip(sysip)
        blobs = front.blobs(a)
        disc.lay_out(blobs, GAME_DIR, INFO_DIR, IP_FILE, ip, GAME_ID, TITLE, new_tables=True,
                     order=lambda ours, _: ["0"] + ours + stock)
        cue = disc.write(a.outdir, a.name)
        check = finish(a, cue, blobs, IP_FILE, ip, GAME_DIR, GAME_FILE)
        assert check.names()[-len(stock):] == stock and check.file(GAME_FILE, GAME_DIR)[1] == exe, "verify failed (the root)"
    print_lits(GAME_FILE, LITS, sym)
    print_lits(MAPS_FILE, MAPS_LITS, sym)
    print("wrote        %s" % cue)
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
