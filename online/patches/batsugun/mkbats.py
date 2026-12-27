#!/usr/bin/env python3
"""Build Batsugun (Japan) as an online disc with the lockstep hook (2 players).

  mkbats.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBBATS] [--plain]

00BT.BIN is changed in place (LITS, the save's name, the hook's .text2 at TEXT2). The rest of the hook lies in the game's IP,
which grows to 0x2000 bytes and jumps to hook_boot: BTIP.BIN on the online disc, where the game's root becomes BT/. The music's
records (BGM_*) move with the audio tracks. --plain: the stock layout with the game's own IP (rig probes). Never writes to SRC."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
import onlinesave  # noqa: E402
from disclayout import (IP_FIRST_READ, LOADER_ADDR, USER, Disc, finish, md5, parse_args, patch_lits, print_lits,  # noqa: E402
                        put32, put_hook, rewrite_file, symbols, u32)

T1_MD5 = "f926cebcc89bc05f85133987c2dde2da"
GAME_FILE, GAME_DIR, INFO_DIR, IP_FILE = "00BT.BIN", "BT", "BTINFO", "BTIP.BIN"
GAME_ID, TITLE = 0x00425401, "BATSUGUN"
GAME_BASE, GAME_MD5 = 0x06004000, "ac2f3a610b3b6e8c27fdc8852a6cda67"
IP_BASE, IP_SIZE, IP_SIZE_FIELD, IP_STOCK, IP_JUMP_LIT, HOOK_BASE = 0x06002000, 0x2000, 0xE0, 0x1190, 0xF64, 0x06003200
MAILBOX, AETHER_STUB = 0x06003FF8, 0x06002800
TEXT2, TEXT2_END = 0x0601902C, 0x06019D54
SAVE_AT, SAVE = 0x06021D6C, (b"BATSUGUN___", b"BATSUGUN_ON")
LITS = (                          # (literal in 00BT.BIN, stock value, hook symbol)
    (0x06023294, 0x060234C8, "_hook_pad_entry"),     # the pad decode's read of both players: the step
    (0x06023554, 0x0602355C, "_hook_rec"),           # one record -> the game's pad, both players
    (0x06021864, 0x0602322C, "_hook_pause_entry"),   # the pad decode, in the pause loop
    (0x060214EC, 0x06021548, "_hook_drawn_entry"),   # the wait for VDP1's end: the option screen's ...
    (0x06021570, 0x06021548, "_hook_drawn_entry"),   # ... and play's
    (0x060210C8, 0x06073820, "_hook_arcade_entry"),  # the shell's loop entering the arcade program
    (0x0600F608, 0x06000358, "_hook_bup_init_ptr"),
    (0x0600F654, 0x06000354, "_hook_bup_tbl"),       # the BIOS's backup RAM table: Stat, Read, Write
    (0x0600F66C, 0x06000354, "_hook_bup_tbl"),
    (0x0600F734, 0x06000354, "_hook_bup_tbl"),
)
# The picture list's copy to VDP1: 0x3EA0 bytes stop short of its end command (0x060BFF00), so VDP1 runs on into whatever lies there
LIST_COPY = 0x060262E0, bytes.fromhex("00003ea0"), bytes.fromhex("00003f20")
SESSION = ((0x06021B98, bytes.fromhex("2342")),)     # what the hook changes in a session, and its stock bytes


def change(game, hook, sym):
    """00BT.BIN with the hook's .text2; the hook's other part."""
    n = sym["_hook_end"] - HOOK_BASE
    if sym["_hook_start"] != HOOK_BASE or sym["_hook_end"] > MAILBOX or sym["_text2"] != TEXT2 or \
            sym["_text2_end"] > TEXT2_END or len(hook) != n + sym["_text2_end"] - TEXT2 or sym["_bss_end"] > AETHER_STUB:
        raise SystemExit("the hook is not the size expected")
    if md5(game) != GAME_MD5:
        raise SystemExit("00BT.BIN is not the one this patch was written for")
    for a, old in SESSION:
        if bytes(game[a - GAME_BASE:a - GAME_BASE + len(old)]) != old:
            raise SystemExit("00BT.BIN at %08X is not %s" % (a, old.hex()))
    patch_lits(game, GAME_BASE, LITS, sym)
    onlinesave.poke(game, [(LIST_COPY[0] - GAME_BASE,) + LIST_COPY[1:]])
    onlinesave.rename(game, SAVE_AT - GAME_BASE, *SAVE)
    game[TEXT2 - GAME_BASE:sym["_text2_end"] - GAME_BASE] = hook[n:]
    return hook[:n]


def grow_ip(sysip, tail, sym):
    if u32(sysip, IP_FIRST_READ) != GAME_BASE or u32(sysip, IP_JUMP_LIT) != GAME_BASE or u32(sysip, IP_SIZE_FIELD) != IP_STOCK:
        raise SystemExit("the IP's first read, jump or size is not where this patch was written for")
    ip = bytearray(sysip[:IP_SIZE])
    put_hook(ip, HOOK_BASE - IP_BASE, tail, IP_STOCK)
    put32(ip, IP_JUMP_LIT, sym["_hook_boot"])
    put32(ip, IP_SIZE_FIELD, IP_SIZE)
    return ip


def main():
    a = parse_args(HERE / "build" / "hook.bin", "SBBATS", "the stock layout, the game's own IP")
    disc = Disc(a.cue)
    if md5(disc.t1.data) != T1_MD5:
        raise SystemExit("Track 01 is not the Japanese one this patch was written for")
    disc.check_ecc(16)
    if disc.first() != GAME_FILE:
        raise SystemExit("00BT.BIN is not the root's first file")
    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    rec, game = disc.file(GAME_FILE)
    tail = change(game, hook, sym)
    rewrite_file(disc.t1, rec, game)
    sysip = disc.ip(16 * USER)
    ip = grow_ip(sysip, tail, sym)
    if a.plain:
        sysip[:IP_SIZE] = ip
        disc.write_ip(sysip)
        cue = disc.write(a.outdir, a.name)
    else:
        put32(sysip, IP_FIRST_READ, LOADER_ADDR)
        put32(sysip, IP_JUMP_LIT, LOADER_ADDR)
        disc.write_ip(sysip)
        blobs, bgm = front.blobs(a), disc.record("BGM_01.DA")[2]
        disc.cut()
        disc.lay_out(blobs, GAME_DIR, INFO_DIR, IP_FILE, ip, GAME_ID, TITLE, new_tables=True)
        cue = disc.write(a.outdir, a.name)
        check = finish(a, cue, blobs, IP_FILE, ip, GAME_DIR, GAME_FILE)
        assert check.file(GAME_FILE, GAME_DIR)[1] == game, "verify failed (00BT.BIN)"
        assert disc.moved == 33 and check.record("BGM_01.DA", GAME_DIR)[2] == bgm + disc.delta, "verify failed (the music's records)"
    print_lits(GAME_FILE, LITS, sym)
    print("wrote        %s" % cue)
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
