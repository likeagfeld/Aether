#!/usr/bin/env python3
"""Build X-Men vs. Street Fighter (Japan) (3M) as an online disc with the lockstep hook (2 players).

  mkxvsf.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBXVSF] [--plain]

The hook lies in zeros of the boot program, the file `0`; the word at its +0x14 names where the game's IP jumps. Everything else of the game is changed in RAM by hook_boot, in a session only.
--plain: the stock layout with the game's own IP (rig probes). Never writes to SRC."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
import onlinesave  # noqa: E402
from disclayout import (IP_FIRST_READ, LOADER_ADDR, Disc, finish, md5, parse_args, put32, rewrite_file, split_hook,
                        symbols, u32)  # noqa: E402

T1_MD5 = "0c9a8b0b0e062943b458c7f2bf381119"
EXE_BASE, EXE_SIZE, ENTRY_WORD, EXE_ENTRY = 0x06008000, 48032, 0x14, 0x060084B4
SAVE_NAME = 0x060096C8
GAME_FILE, GAME_DIR, INFO_DIR, IP_FILE = "0", "XVSF", "XVSFINFO", "XVSFIP.BIN"
GAME_ID, TITLE = 0x00585653, "XMEN VS STREET FIGHTER"
IP_SIZE, IP_SIZE_FIELD, IP_STOCK = 0x2000, 0xE0, 0x1800
IP_STACK, STACK_STOCK, STACK_TOP = 0xEAC, 0x06001800, 0x06008000     # the boot program's, off the adapter's module; hook.c STACK_TOP
IP_LAST, IP_JUMP_LIT = 0xEA4, 0xEB0             # mov.l @(20,r0),r0; jmp @r0, r0 = the literal: through the program's +0x14


def main():
    a = parse_args(HERE / "build" / "hook.bin", "SBXVSF", "the boot program first, the game's IP")
    disc = Disc(a.cue)
    if md5(disc.t1.data) != T1_MD5:
        raise SystemExit("Track 01 is not the Japanese (3M) one this patch was written for")
    disc.check_ecc(16)
    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    rec, exe = disc.file(GAME_FILE)
    at = sym["_hook_start"] - EXE_BASE
    tail, text2 = split_hook(hook, sym)
    if len(exe) != EXE_SIZE or u32(exe, ENTRY_WORD) != EXE_ENTRY or any(exe[at:at + len(tail)]) or sym["_text2"] != EXE_BASE + EXE_SIZE:
        raise SystemExit("the boot program or the hook is not the one expected")
    put32(exe, ENTRY_WORD, sym["_hook_boot"])
    onlinesave.rename(exe, SAVE_NAME - EXE_BASE, b"XMEN_VS_SF_", b"XMEN_VS_ON_")
    exe[at:at + len(tail)] = tail
    exe += text2
    sysip = disc.ip(IP_SIZE)
    if u32(sysip, IP_LAST) != 0x5005402B or u32(sysip, IP_JUMP_LIT) != EXE_BASE or \
            u32(sysip, IP_FIRST_READ) != EXE_BASE or u32(sysip, IP_STACK) != STACK_STOCK:
        raise SystemExit("the IP's first read or jump is not where this patch was written for")
    ip = bytearray(sysip[:IP_STOCK]).ljust(IP_SIZE, b"\0")
    put32(ip, IP_SIZE_FIELD, IP_SIZE)
    put32(ip, IP_STACK, STACK_TOP)
    rewrite_file(disc.t1, rec, exe)             # still its 24 sectors
    disc.cut()
    if a.plain:
        disc.write_ip(ip)
        disc.close()
        cue = disc.write(a.outdir, a.name)
    else:
        put32(sysip, IP_FIRST_READ, LOADER_ADDR)
        put32(sysip, IP_LAST, 0x0009402B)       # the loader has no such word
        put32(sysip, IP_JUMP_LIT, LOADER_ADDR)
        disc.write_ip(sysip)
        blobs = front.blobs(a)
        disc.lay_out(blobs, GAME_DIR, INFO_DIR, IP_FILE, bytes(ip), GAME_ID, TITLE, new_tables=True,
                     order=lambda ours, stock: ["0"] + ours + [n for n in stock if n != "0"])
        cue = disc.write(a.outdir, a.name)
        check = finish(a, cue, blobs, IP_FILE, bytes(ip), GAME_DIR, GAME_FILE)
        assert check.file(GAME_FILE, GAME_DIR)[1] == exe, "verify failed (the boot program)"
    print("hook         %d bytes at %08X" % (len(hook), sym["_hook_start"]))
    print("wrote        %s" % cue)
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
