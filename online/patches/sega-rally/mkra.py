#!/usr/bin/env python3
"""Build Sega Rally Championship Plus, NetLink Edition (USA) as an online disc with the lockstep hook (2 players).

  mkra.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBRALLY] [--plain]

The retail disc's race program is a folder, RALLY/, beside its browser, network library and front end. The online disc
names RALLY/ alone, as the game directory: the rest is in no directory any more, and nothing loads it. 0RALLY.DAT is
rewritten after the last data sector with the hook's .text2 before it (loaded at 0x06007000, the program at 0x06009000
as ever); RALLY_IP.BIN grows to 0x2000 bytes with the hook in its tail and its last jump through hook_boot.
--plain: the race program as the BIOS's own first file, the IP with the hook as the system IP (rig probes). Never writes
to SRC."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
import onlinesave  # noqa: E402
from disclayout import (IP_FIRST_READ, LOADER_ADDR, USER, Disc, finish, md5, parse_args, patch_lits, print_lits,  # noqa: E402
                        put32, put_hook, records, symbols, u32)

T1_MD5 = "8d7cce7bb1d6f2744c0ee68593527c86"
EXE_BASE, IP_BASE, TEXT2 = 0x06009000, 0x06002000, 0x06007000
HOOK_BASE, MAILBOX, IP_SIZE = 0x06003000, 0x06003FF8, 0x2000
GAME_DIR, INFO_DIR, GAME_FILE, IP_FILE = "RALLY", "RALINFO", "0RALLY.DAT", "RALLY_IP.BIN"
GAME_ID, TITLE = 0x0052414C, "SEGA RALLY PLUS"
IP_SIZE_FIELD, IP_JUMP_LIT, SYS_JUMP_LIT = 0xE0, 0xE28, 0xE28
SAVE_NAME, RETAIL_SAVE = b"RALLYPLS_ON", b"RALLYPLUS_0"     # mkdisc.py --save RALLYPLS_ON:002FC000:13C0
SAVE_NAME_AT = 0x06049C14
JUMP = bytes.fromhex("d001402b00090009")    # mov.l @(4,pc),r0; jmp @r0; nop; nop; .long
JUMP2 = bytes.fromhex("d001402b0009")       # ... at an address 2 past a multiple of 4
CODE = (                          # (address, stock bytes, hook symbol): 12 bytes each, 10 at an odd word
    (0x0600A62C, "2840e000400e608088008bfc", "_hook_wait"),      # a wait for one vblank state (r8, r4)
    (0x0600A63C, "d80b608088008bfc28406080", "_hook_wait2"),     # the frame wait of most loops
    (0x0600A650, "d8076080cb0128006080c801", "_hook_frame"),     # the online race's frame end
    (0x0601B14C, "4f22e0f0400ed080400b0009", "_hook_load"),      # the scene that loads a race
    (0x0601631C, "4f22e0f0400ed06f400b0009", "_hook_race"),      # ... and the race's start
    (0x060165CE, "d06e400b0009d86b6080c9fd", "_hook_over"),                              # ... and its end, whichever loop it ran in
)
LITS = (
    (0x0600A5F8, 0x0600AF08, "_hook_pads"),
    (0x06045430, 0x06000358, "_hook_bup_init_ptr"),
    (0x06045650, 0x06000354, "_hook_bup_tbl"),
    (0x06013F00, 0x0601E51C, "_hook_drive"),
    (0x06016570, 0x0601B958, "_hook_exchange"),
    (0x060167E4, 0x0601B958, "_hook_exchange"),
    (0x0600B6B8, 0x060124F4, "_hook_meet"),
    (0x0601655C, 0x0600ACF0, "_hook_grid"),
    (0x0600BE00, 0x0601A190, "_hook_clock"),
    (0x06017D80, 0x06019490, "_hook_goal"),
    (0x0600C870, 0x0603E8F4, "_hook_next"),
    (0x0600B6BC, 0x0600E1AC, "_hook_places"),
    (0x0600B6C0, 0x0600D6FC, "_hook_boost"),
    (0x0600B6C4, 0x0601AF54, "_hook_gap"),
    (0x0600B6A4, 0x0601E830, "_hook_joined"),
    (0x060169A8, 0x06017A88, "_hook_screen"),
    (0x0603EC18, 0x0601D5C4, "_hook_result"),
    (0x06032CB8, 0x06032780, "_hook_laps"),
    (0x06033908, 0x06032780, "_hook_laps"),
    (0x06033B30, 0x06032780, "_hook_laps"),
    (0x06033B14, 0x06033E94, "_hook_cursor"),
    (0x06033B4C, 0x06032996, "_hook_page"),
    (0x06033B44, 0x060344D2, "_hook_title"),
    (0x06033B0C, 0x06034458, "_hook_delayed"),
)
# The race program's own online race (its lobby 0x06026CF0, its result 0x060284C0): reached with NET bit 0 down at the start, or
# from the end of a race of type 12; no such start is left and race_out makes it type 10. The end's two pointers lead to 10's.
DEAD, DEAD_ENDS, RESULT = (("_more", 0x06027B80, 0x06028D88), ("_tail", 0x06026CF0, 0x06027B34)), ((0x0600C878, 0x060284C0), (0x060167B8, 0x060284C0)), 0x0603E8F4
TUNE_AT = 0x0600EEAA    # a car's step: which of the two cars' settings, by its address
SAVED_FLAGS = 0x06038AFC    # the save's loader: and #0xDF (a bit that is never saved) becomes or #6, Lakeside and the Stratos
START_LIT, START_NET, START_ALONE = 0x06009100, 0x0601B4F0, 0x0601B50C    # the start-up asks the old library how it was launched


def patch_exe(exe, text2, more, sym):
    """0RALLY.DAT with .text2 before it."""
    patch_lits(exe, EXE_BASE, LITS, sym)
    if u32(exe, START_LIT - EXE_BASE) != START_NET:
        raise SystemExit("the start-up literal is not at %08X" % START_LIT)
    put32(exe, START_LIT - EXE_BASE, START_ALONE)
    for addr, stock, name in CODE:
        off = addr - EXE_BASE
        jump = JUMP if addr % 4 == 0 else JUMP2
        if stock and exe[off:off + 12].hex() != stock:
            raise SystemExit("%08X is not the stock code: %s" % (addr, exe[off:off + 12].hex()))
        exe[off:off + len(jump)] = jump
        put32(exe, off + len(jump), sym[name])
    for addr, stock in DEAD_ENDS:
        if u32(exe, addr - EXE_BASE) != stock:
            raise SystemExit("%08X is not the stock pointer" % addr)
        put32(exe, addr - EXE_BASE, RESULT)
    for (name, lo, _), code in zip(DEAD, more):
        exe[lo - EXE_BASE:lo - EXE_BASE + len(code)] = code
    off = SAVED_FLAGS - EXE_BASE
    if exe[off - 2:off + 4].hex() != "6010c9df2100":
        raise SystemExit("%08X is not the stock code" % SAVED_FLAGS)
    exe[off:off + 2] = bytes.fromhex("cb06")
    off = TUNE_AT - EXE_BASE
    if exe[off:off + 10].hex() != "d1233e108901913c301c":
        raise SystemExit("%08X is not the stock code" % TUNE_AT)
    exe[off:off + 6] = bytes.fromhex("d101410b0009")    # mov.l @(4,pc),r1; jsr @r1; nop; .long: it returns past the address
    put32(exe, off + 6, sym["_more_tune"])
    onlinesave.rename(exe, SAVE_NAME_AT - EXE_BASE, RETAIL_SAVE, SAVE_NAME)
    return bytearray(text2.ljust(EXE_BASE - TEXT2, b"\0")) + exe


def main():
    a = parse_args(HERE / "build" / "hook.bin", "SBRALLY", "the race program first, the hook in the system IP")
    disc = Disc(a.cue)
    if md5(disc.t1.data) != T1_MD5:
        raise SystemExit("Track 01 is not the NetLink Edition (USA) one this patch was written for")
    disc.check_ecc(16)
    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    tail = hook[:sym["_hook_end"] - HOOK_BASE]
    text2, rest, more = hook[len(tail):][:sym["_text2_end"] - TEXT2], hook[len(tail) + sym["_text2_end"] - TEXT2:], []
    for name, lo, hi in DEAD:
        n = sym[name + "_end"] - lo
        if sym[name] != lo or not 0 <= n <= min(hi - lo, len(rest)):
            raise SystemExit("hook code at %08X does not fit where the race program's online race was" % lo)
        more.append(rest[:n])
        rest = rest[n:]
    if rest:
        raise SystemExit("hook.bin is longer than its parts")
    if sym["_text2"] != TEXT2 or len(text2) != sym["_text2_end"] - TEXT2 or sym["_text2_end"] > EXE_BASE:
        raise SystemExit("hook .text2 does not fit before the race program")
    exe = patch_exe(disc.file(GAME_FILE, GAME_DIR)[1], text2, more, sym)
    ip = disc.file(IP_FILE)[1]
    if u32(ip, IP_JUMP_LIT) != EXE_BASE or u32(ip, IP_FIRST_READ) != EXE_BASE:
        raise SystemExit("RALLY_IP.BIN's first read or jump is not where this patch was written for")
    ip += bytes(IP_SIZE - len(ip))
    put_hook(ip, HOOK_BASE - IP_BASE, tail)
    put32(ip, IP_JUMP_LIT, sym["_hook_boot"])
    put32(ip, IP_FIRST_READ, TEXT2)
    put32(ip, IP_SIZE_FIELD, IP_SIZE)
    ip[0x20:0x60] = disc.ip(USER)[0x20:0x60]    # the disc's product, date, areas and pads: this IP is for the USA alone

    disc.cut()
    disc.set_extent(disc.record(GAME_FILE, GAME_DIR), disc.append(exe), len(exe))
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
    assert check.file(GAME_FILE, folder)[1] == exe, "verify failed (0RALLY.DAT)"
    if not a.plain:
        if sorted(check.names()) != ["0", "AETHER", "AETHER.DSC", GAME_DIR, IP_FILE]:
            raise SystemExit("the root names more than the game and ours: %s" % check.names())
        print("root         %s" % " ".join(check.names()))
    print("RALLY_IP.BIN hook %d bytes at %08X, mailbox %08X, last jump -> %08X" % (len(tail), HOOK_BASE, MAILBOX,
                                                                              sym["_hook_boot"]))
    print("0RALLY.DAT   .text2 %d bytes at %08X" % (len(text2), TEXT2))
    print_lits(GAME_FILE, LITS, sym)
    print("save         %s (retail %s)" % (SAVE_NAME.decode(), RETAIL_SAVE.decode()))
    print("wrote        %s" % cue)
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
