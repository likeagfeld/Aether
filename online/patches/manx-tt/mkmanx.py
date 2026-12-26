#!/usr/bin/env python3
"""Build Manx TT SuperBike (USA) as an online disc with the lockstep hook (2 players).

  mkmanx.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBMANX] [--plain]

0.AAA, the whole game, is changed in place (LITS, CODE) at its own sectors; the hook's .more goes over its debug texts, in
memory the game clears before it starts, and hook_boot copies it down first. The game's IP grows to 0x2000 bytes with the
rest of the hook in its tail and its last jump through hook_boot: MANXIP.BIN on the online disc, whose root lists the
retail files too, as the game finds them there. The saves have names of their own (SAVES). --plain: the stock layout, the
hook in the system IP (rig probes). Never writes to SRC."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
import onlinesave  # noqa: E402
from disclayout import (IP_FIRST_READ, LOADER_ADDR, Disc, finish, md5, parse_args, patch_lits, print_lits, put32,  # noqa: E402
                        put_hook, rewrite_file, symbols, u32)

T1_MD5 = "9cd6757b4d14a8009e7f60cb7b7749ea"
EXE_BASE, EXE_SIZE, IP_BASE, HOOK_BASE, MORE_AT = 0x06010000, 499684, 0x06002000, 0x06003000, 0x06079190
GAME_FILE, GAME_DIR, INFO_DIR, IP_FILE = "0.AAA", "MANXTT", "MANXINFO", "MANXIP.BIN"
GAME_ID, TITLE = 0x004D4E58, "MANX TT SUPERBIKE"
IP_SIZE, IP_SIZE_FIELD, IP_JUMP_LIT = 0x2000, 0xE0, 0xE68
SAVES = ((0x060204C4, b"MANXTT__001", b"MANXTT_ON01"),) + tuple(
    (0x0601FEC0 - 12 * i, b"MANXTT__G0%d" % (i + 1), b"MANXTT_OG0%d" % (i + 1)) for i in range(4))
# The count of vblanks, where it isn't the picture's own business: a session counts steps (hook_fields)
FIELDS = (0x06015560, 0x0601608C, 0x0601C924, 0x0601F8EC, 0x0601A29C, 0x0601C284, 0x0601C304, 0x06021E18,
          0x06022FD8, 0x06024390, 0x060325CC, 0x0603C10C, 0x0603C340, 0x06041534)
BUP_TBL = (0x0604D0DC, 0x0604D1A0, 0x0604D214, 0x0604D3B0, 0x0604D42C, 0x0604D4BC, 0x0604D52C)
# A race's drawing and set-up ask for the views and the mode; a race for two shows each console's own player, full screen
MODES = (0x06027DD8, 0x06027F7C, 0x060287C0, 0x0602882C, 0x0602898C, 0x06028A18, 0x06028A98, 0x06028BA8, 0x06028E68,
         0x06028F0C, 0x06028FD4, 0x06029068)
TEXTS = (0x060395EC, 0x06039A98, 0x06039C80, 0x06039F30, 0x0603A084, 0x0603A20C, 0x0603A30C, 0x0603A418, 0x0603A554,
         0x0603AD14, 0x0603AEA8, 0x0603B02C)
LITS = tuple((a, 0x0606FFD8, "_hook_fields") for a in FIELDS) + tuple((a, 0x06000354, "_hook_bup_tbl") for a in BUP_TBL) + (
    (0x0604D05C, 0x06000358, "_hook_bup_init_ptr"), (0x06041520, 0x060472BC, "_hook_step"),
    (0x0603EBC8, 0x0603FA90, "_hook_over"), (0x0603E0B4, 0x0603FA90, "_hook_shown"),
    (0x060148E8, 0x060153F8, "_hook_fresh"),
    (0x06046A80, 0x06046D70, "_hook_vblank"), (0x060256C4, 0x060195A0, "_hook_setup"),
    (0x060259C8, 0x060274C4, "_hook_art"), (0x06027A0C, 0x06027474, "_hook_vri"), (0x06027A10, 0x0602749C, "_hook_rbh"),
    (0x06025BA8, 0x060412E8, "_hook_rect"), (0x06025ED0, 0x060412E8, "_hook_half"), (0x06025ED4, 0x06040C28, "_hook_port"),
    (0x06025EE4, 0x06040E24, "_hook_centre"), (0x06025EE8, 0x0604D660, "_hook_lens"), (0x06025EC8, 0x06046070, "_hook_near"),
    (0x06025ECC, 0x06046094, "_hook_far"), (0x0602618C, 0x06043EFC, "_hook_open"), (0x06025F00, 0x06023E84, "_hook_first"),
    (0x06025F04, 0x06023F08, "_hook_second"), (0x06025EFC, 0x06023FC0, "_hook_dials"), (0x06023CA4, 0x0602D218, "_hook_look"),
    (0x06038E80, 0x0606F2B8, "_hook_views"), (0x06028DC0, 0x06033030, "_hook_speed"), (0x06028F10, 0x06033000, "_hook_gear"))
LITS += tuple((a, 0x0607FD44, "_hook_mode") for a in MODES) + \
    tuple((a, 0x06014C30, "_hook_text") for a in TEXTS)
MODEL, MODEL_STOCK = 0x06045E58, bytes.fromhex("2f862f962fa62fb64f226a43")
JUMP = bytes.fromhex("d001402b00090009")        # mov.l @(4,pc),r0; jmp @r0; nop; nop; .long
CODE = ()


def main():
    a = parse_args(HERE / "build" / "hook.bin", "SBMANX", "0.AAA first, the hook in the system IP")
    disc = Disc(a.cue)
    if md5(disc.t1.data) != T1_MD5:
        raise SystemExit("Track 01 is not the USA one this patch was written for")
    disc.check_ecc(16)
    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    n = sym["_hook_end"] - HOOK_BASE
    tail, more = hook[:n], hook[n:]
    rec, exe = disc.file(GAME_FILE)
    if len(exe) != EXE_SIZE or len(more) != sym["_more_end"] - sym["_more"] or sym["_hook_start"] != HOOK_BASE:
        raise SystemExit("0.AAA or the hook is not the size expected")
    at = MORE_AT - EXE_BASE
    if at + len(more) > EXE_SIZE:
        raise SystemExit("the hook does not fit over the program's debug texts")
    patch_lits(exe, EXE_BASE, LITS, sym)
    onlinesave.poke(exe, [(p - EXE_BASE, bytes.fromhex(was), bytes.fromhex(new)) for p, was, new in CODE])
    at = MODEL - EXE_BASE
    if exe[at:at + 12] != MODEL_STOCK:
        raise SystemExit("%08X is not the stock code" % MODEL)
    exe[at:at + 12] = JUMP + sym["_hook_model"].to_bytes(4, "big")
    at = MORE_AT - EXE_BASE
    for p, retail, online in SAVES:
        onlinesave.rename(exe, p - EXE_BASE, retail, online)
    exe[at:at + len(more)] = more
    sysip = disc.ip(IP_SIZE)
    if u32(sysip, IP_JUMP_LIT) != EXE_BASE or u32(sysip, IP_FIRST_READ) != EXE_BASE:
        raise SystemExit("the IP's first read or jump is not where this patch was written for")
    ip = bytearray(sysip)
    put_hook(ip, HOOK_BASE - IP_BASE, tail)
    put32(ip, IP_JUMP_LIT, sym["_hook_boot"])
    put32(ip, IP_SIZE_FIELD, IP_SIZE)
    stock = disc.names()
    rewrite_file(disc.t1, rec, exe)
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
                     order=lambda ours, stock: ["0"] + ours + stock)
        cue = disc.write(a.outdir, a.name)
        check = finish(a, cue, blobs, IP_FILE, bytes(ip), GAME_DIR, GAME_FILE)
        assert check.names()[-len(stock):] == stock and check.file(GAME_FILE)[1] == exe, "verify failed (the root)"
    print_lits(GAME_FILE, LITS, sym)
    print("wrote        %s" % cue)
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
