#!/usr/bin/env python3
"""Build Daytona USA C.C.E., NetLink Edition (USA) as an online disc with the lockstep hook (2 players).

  mkday.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBDAY] [--plain]

The game is a folder of the retail disc, DAYTONA/, beside its browser, network library and front end. The online disc
names DAYTONA/ alone, as the game directory: the rest is in no directory any more, and nothing loads it. DAYTONA/0, the
main program, is rewritten after the last data sector with the hook's .text2 before it (loaded at 0x06005800, the program
at 0x06006100 as ever), and the three programs that use the backup RAM with their calls' two pointers on the hook.
DAYT_IP.BIN grows to 0x2000 bytes with the hook in its tail and its last jump through hook_boot.
--plain: the main program as the BIOS's own first file, the IP with the hook as the system IP (rig probes). Never writes
to SRC."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
import onlinesave  # noqa: E402
from disclayout import (IP_FIRST_READ, LOADER_ADDR, USER, Disc, finish, md5, parse_args, patch_lits,  # noqa: E402
                        put32, put_hook, records, symbols, u32)

T1_MD5 = "7c17cd2cbdfbd5dbe6caff6387cdd73f"
EXE_BASE, IP_BASE, TEXT2 = 0x06006100, 0x06002000, 0x06005800
HOOK_BASE, MAILBOX, IP_SIZE = 0x06003000, 0x06003FF8, 0x2000
GAME_DIR, INFO_DIR, GAME_FILE, IP_FILE = "DAYTONA", "DAYINFO", "0", "DAYT_IP.BIN"
GAME_ID, TITLE = 0x00444159, "DAYTONA USA CE"
IP_SIZE_FIELD, IP_JUMP_LIT, SYS_JUMP_LIT = 0xE0, 0xE28, 0xE28
SAVE_NAME, RETAIL_SAVE = b"DAYTONA97ON", b"DAYTONA97_0"     # mkdisc.py --save DAYTONA97ON:002FC000:FC4
LITS = (                          # (the load of the literal, its stock value, hook symbol)
    (0x060065A2, 0x060072F4, "_hook_pads"),
    (0x06006132, 0x0601A20A, "_hook_scene"),
    (0x06006164, 0x0601A55C, "_hook_step"),
)
OVL_BASE = 0x06028000             # (program, its save's name, its literals for BUP_Init and the BIOS's table)
SAVES = (("BKUP.BIN", 0xE908, 0x16D30, 0x16F50), ("NAME.BIN", 0x13D0C, 0x18928, 0x18B48),
         ("SLCT.BIN", 0x198D0, 0x2FABC, 0x2FCDC))


def literal(exe, base, code):
    """Where the `mov.l @(disp,pc)` at code takes its value from."""
    op = exe[code - base] << 8 | exe[code - base + 1]
    if op >> 12 != 0xD:
        raise SystemExit("%08X is no literal load" % code)
    return (code & ~3) + 4 + (op & 0xFF) * 4


def patch_exe(exe, text2, sym):
    """The main program with .text2 before it."""
    patch_lits(exe, EXE_BASE, [(literal(exe, EXE_BASE, c), v, n) for c, v, n in LITS], sym)
    return bytearray(text2.ljust(EXE_BASE - TEXT2, b"\0")) + exe


def patch_save(name, blob, at, init, table, sym):
    """A program's save under its online name, its backup RAM calls through the hook."""
    onlinesave.rename(blob, at, RETAIL_SAVE, SAVE_NAME)
    patch_lits(blob, 0, ((init, 0x06000358, "_hook_bup_init_ptr"), (table, 0x06000354, "_hook_bup_tbl")), sym)
    return blob


def main():
    a = parse_args(HERE / "build" / "hook.bin", "SBDAY", "the main program first, the hook in the system IP")
    disc = Disc(a.cue)
    if md5(disc.t1.data) != T1_MD5:
        raise SystemExit("Track 01 is not the NetLink Edition (USA) one this patch was written for")
    disc.check_ecc(16)
    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    tail = hook[:sym["_hook_end"] - HOOK_BASE]
    text2 = hook[len(tail):]
    if sym["_text2"] != TEXT2 or len(text2) != sym["_text2_end"] - TEXT2 or sym["_text2_end"] > EXE_BASE:
        raise SystemExit("hook .text2 does not fit before the main program")
    exe = patch_exe(disc.file(GAME_FILE, GAME_DIR)[1], text2, sym)
    ip = disc.file(IP_FILE)[1]
    if u32(ip, IP_JUMP_LIT) != EXE_BASE or u32(ip, IP_FIRST_READ) != EXE_BASE:
        raise SystemExit("DAYT_IP.BIN's first read or jump is not where this patch was written for")
    ip += bytes(IP_SIZE - len(ip))
    put_hook(ip, HOOK_BASE - IP_BASE, tail)
    put32(ip, IP_JUMP_LIT, sym["_hook_boot"])
    put32(ip, IP_FIRST_READ, TEXT2)
    put32(ip, IP_SIZE_FIELD, IP_SIZE)
    ip[0x20:0x60] = disc.ip(USER)[0x20:0x60]    # the disc's product, date, areas and pads: this IP is for the USA alone

    saves = [(n, patch_save(n, disc.file(n, GAME_DIR)[1], *w, sym)) for n, *w in SAVES]

    disc.cut()
    for name, blob in [(GAME_FILE, exe)] + saves:
        disc.set_extent(disc.record(name, GAME_DIR), disc.append(blob), len(blob))
    if a.plain:
        fid = [r[1] for r in records(disc.t1, *disc.root)].index(GAME_DIR)
        ip[0x1DFC:0x1DFE] = fid.to_bytes(2, "big")
        disc.write_ip(ip)
        disc.set_extent(disc.record("0"), *disc.record(GAME_FILE, GAME_DIR)[2:4])
        disc.close()
    else:
        sysip = disc.ip(2 * USER)
        if u32(sysip, IP_FIRST_READ) != 0x06010000 or u32(sysip, SYS_JUMP_LIT) != 0x06010000:
            raise SystemExit("the system IP's first read / jump are not the retail launcher's 06010000")
        put32(sysip, IP_FIRST_READ, LOADER_ADDR)
        put32(sysip, SYS_JUMP_LIT, LOADER_ADDR)
        disc.write_ip(sysip)
        blobs = front.blobs(a)
        disc.root = disc.dir(GAME_DIR)          # the only retail folder the online layout keeps
        disc.lay_out(blobs, GAME_DIR, INFO_DIR, IP_FILE, bytes(ip), GAME_ID, TITLE, new_tables=True)
    cue = disc.write(a.outdir, a.name)
    folder = GAME_DIR
    check = Disc(cue) if a.plain else finish(a, cue, blobs, IP_FILE, bytes(ip), GAME_DIR, GAME_FILE)
    for name, blob in [(GAME_FILE, exe)] + saves:
        assert check.file(name, folder)[1] == blob, "verify failed (%s)" % name
    if not a.plain:
        if sorted(check.names()) != ["0", "AETHER", "AETHER.DSC", GAME_DIR, IP_FILE]:
            raise SystemExit("the root names more than the game and ours: %s" % check.names())
        print("root         %s" % " ".join(check.names()))
    print("DAYT_IP.BIN hook %d bytes at %08X, mailbox %08X, last jump -> %08X" % (len(tail), HOOK_BASE, MAILBOX,
                                                                              sym["_hook_boot"]))
    print("DAYTONA/0    .text2 %d bytes at %08X" % (len(text2), TEXT2))
    print("save         %s (retail %s)" % (SAVE_NAME.decode(), RETAIL_SAVE.decode()))
    print("wrote        %s" % cue)
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
