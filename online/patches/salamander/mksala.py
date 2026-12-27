#!/usr/bin/env python3
"""Build Salamander Deluxe Pack Plus (Japan) as an online disc with the lockstep hook (2 players).

  mksala.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBSALA] [--plain]

The disc's menu, its film and the three games are changed in place (PROGRAMS). The hook lies in the game's IP, which grows to
0x4000 bytes, reads A.BIN to 0x06010000 and jumps to hook_entry: SALAIP.BIN on the online disc, whose root lists the retail
files too, as the games find them there. --plain: the stock layout with the game's own IP (rig probes). Never writes to SRC."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
import onlinesave  # noqa: E402
from disclayout import (IP_FIRST_READ, LOADER_ADDR, Disc, finish, md5, parse_args, patch_lits, print_lits,  # noqa: E402
                        put32, rewrite_file, symbols, u32)

T1_MD5 = "169d675542c5515e1a04241419cf4d73"
GAME_FILE, GAME_DIR, INFO_DIR, IP_FILE = "A.BIN", "SALAGAME", "SALAINFO", "SALAIP.BIN"
GAME_ID, TITLE = 0x53414C41, "SALAMANDER DELUXE PACK"
IP_BASE, IP_SIZE, IP_SIZE_FIELD, IP_STOCK, IP_JUMP_LIT, HOOK_BASE = 0x06002000, 0x4000, 0xE0, 0x1800, 0xFD4, 0x06004000
MENU_BASE, MENU_FIRST = 0x00200000, 0x06010000
SAVE = b"SALAMANDER_", b"SALAMAND_ON"


# A fresh save's loops: LOOP 02 is on each game's title, as after its ending; Salamander 2's sound test has all its tunes. The
# menu writes the save for all three; the games' own are for a save that is broken
UNLOCK = {
    "A.BIN": ((0x002041E4, bytes.fromhex("2120"), bytes.fromhex("2170")), (0x002030AC, bytes.fromhex("e100"), bytes.fromhex("e101"))),
    "SALA/S_SALA1.BIN": ((0x06015916, bytes.fromhex("2211"), bytes.fromhex("2231")), ),
    "SALA/S_LIFE.BIN": ((0x06014EAE, bytes.fromhex("2211"), bytes.fromhex("2231")), ),
    "SALA2/SALA2.BIN": ((0x060067B6, bytes.fromhex("2171"), bytes.fromhex("2131")), ),
}


def bup(tables, inits):
    return tuple((a, 0x06000354, "_hook_bup_tbl") for a in tables) + tuple((a, 0x06000358, "_hook_bup_init_ptr") for a in inits)


# file: its base and size, the literals changed on the disc, the save's name, what hook_start changes in a session
PROGRAMS = {
    "A.BIN": (MENU_BASE, 819744, (
        (0x00200010, 0x00203B9C, "_hook_start_menu"), (0x00200590, 0x0020D7D4, "_hook_pads"), (0x002001E0, 0x00202A74, "_hook_drawn"),
        (0x00200A10, 0x0020028C, "_hook_vblank"), (0x00204074, 0x0020028C, "_hook_vblank"), (0x002002E0, 0x00200404, "_hook_logo_pads"),
        (0x002002E4, 0x00202960, "_hook_logo_skip"), (0x002058D0, 0x002006C4, "_hook_load"), (0x00205A1C, 0x002007B4, "_hook_loaded")) +
        bup((0x002032C0, 0x002034EC, 0x00203610, 0x00205B84, 0x00205C94), (0x002032B8, 0x002034E4, 0x00205B78, 0x00205C88)),
        0x00203184, ((0x00202938, 0x00283B5C), (0x002009F8, 0x002CF0C0))),
    "OPDEMO.BIN": (0x06002000, 71240, ((0x06002024, 0x06002050, "_hook_film"), (0x0600395C, 0x00200404, "_hook_film_pads")), None, ()),
    "SALA/S_SALA1.BIN": (0x06002000, 697828, (
        (0x06002010, 0x0601DCA8, "_hook_start_sala"), (0x06017378, 0x06032134, "_hook_pads"), (0x060153E0, 0x060171C4, "_hook_drawn"),
        (0x06017118, 0x06017174, "_hook_vblank")) + bup((0x06015590, 0x060157A8, 0x060158D0), (0x06015588, 0x060157A0)),
        0x06015444, ((0x0601716C, 0x060B14B4), (0x06015AD8, 0x060C60A0))),
    "SALA/S_LIFE.BIN": (0x06002000, 689312, (
        (0x06002010, 0x0601CF68, "_hook_start_life"), (0x06016914, 0x06031360, "_hook_pads"), (0x06014978, 0x06016760, "_hook_drawn"),
        (0x060166B4, 0x06016710, "_hook_vblank")) + bup((0x06014B28, 0x06014D40, 0x06014E68), (0x06014B20, 0x06014D38)),
        0x060149DC, ((0x06016708, 0x060AF364), (0x06015078, 0x060C3F50))),
    "SALA2/SALA2.BIN": (0x06002000, 688840, (
        (0x06002044, 0x0600236C, "_hook_start_sala2"), (0x060039AC, 0x0607364C, "_hook_pads"), (0x060027C4, 0x06003D4C, "_hook_drawn"),
        (0x06003CA4, 0x06003CFC, "_hook_vblank"), (0x06002648, 0x0600884C, "_hook_abort"), (0x0600B4A0, 0x0600884C, "_hook_abort")) +
        tuple((a, 0x060087E8, "_hook_request") for a in (0x0600C104, 0x0603FEF0, 0x0604B6AC, 0x06054FF0)) +
        tuple((a, 0x0600883C, "_hook_reading") for a in (0x0600B498, 0x0600C118, 0x0603FEF4, 0x0604B6BC, 0x06055168)) +
        bup((0x0600804C, 0x0600822C, 0x06008398, 0x06008464, 0x06008524), (0x06008044, 0x06008220, 0x06008458, 0x06008518)),
        0x06007F00, ((0x06003CF4, 0x060D0660), (0x06006A08, 0x060D0A10), (0x060024A4, 0x060D0A04))),
}


def change(blob, program, sym, unlock=()):
    base, size, lits, name, session = program
    if len(blob) != size or any(u32(blob, a - base) != v for a, v in session):
        raise SystemExit("a program is not the one this patch was written for")
    patch_lits(blob, base, lits, sym)
    onlinesave.poke(blob, [(a - base, old, new) for a, old, new in unlock])
    if name:
        onlinesave.rename(blob, name - base, *SAVE)


def main():
    a = parse_args(HERE / "build" / "hook.bin", "SBSALA", "A.BIN first, the game's IP")
    disc = Disc(a.cue)
    if md5(disc.t1.data) != T1_MD5:
        raise SystemExit("Track 01 is not the Japanese one this patch was written for")
    disc.check_ecc(16)
    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    if len(hook) != sym["_hook_end"] - HOOK_BASE or sym["_hook_start"] != HOOK_BASE or len(hook) > 0x2000:
        raise SystemExit("the hook is not the size expected")
    for name, program in PROGRAMS.items():
        rec, blob = disc.file(name)
        change(blob, program, sym, UNLOCK.get(name, ()))
        rewrite_file(disc.t1, rec, blob)
    sysip = disc.ip(0x2000)
    if u32(sysip, IP_JUMP_LIT) != MENU_BASE or u32(sysip, IP_FIRST_READ) != MENU_BASE or any(sysip[IP_STOCK:]):
        raise SystemExit("the IP's first read or jump is not where this patch was written for")
    ip = bytearray(sysip[:IP_STOCK]).ljust(HOOK_BASE - IP_BASE, b"\0") + hook.ljust(0x2000, b"\0")
    put32(ip, IP_SIZE_FIELD, IP_SIZE)
    put32(ip, IP_FIRST_READ, MENU_FIRST)
    put32(ip, IP_JUMP_LIT, sym["_hook_entry"])
    stock = disc.names()
    disc.cut()
    if a.plain:
        disc.write_ip(ip)
        disc.close()
        cue = disc.write(a.outdir, a.name)
    else:
        put32(sysip, IP_FIRST_READ, LOADER_ADDR)
        put32(sysip, IP_JUMP_LIT, LOADER_ADDR)
        disc.write_ip(sysip)
        blobs = front.blobs(a)
        disc.lay_out(blobs, GAME_DIR, INFO_DIR, IP_FILE, bytes(ip), GAME_ID, TITLE, new_tables=True,
                     order=lambda ours, stock: ["0"] + ours + stock)
        cue = disc.write(a.outdir, a.name)
        check = finish(a, cue, blobs, IP_FILE, bytes(ip), GAME_DIR, GAME_FILE)
        assert check.names()[-len(stock):] == stock, "verify failed (the root)"
    for name, program in PROGRAMS.items():
        print_lits(name, program[2], sym)
    print("wrote        %s" % cue)
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
