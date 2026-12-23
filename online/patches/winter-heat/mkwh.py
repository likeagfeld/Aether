#!/usr/bin/env python3
"""Build Winter Heat (USA) as an online disc with the lockstep hook (2-4 players from the multitap mode).

  mkwh.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBWH4] [--plain]

Track 01 keeps every stock sector in place; the stock root (1215 entries) becomes the game directory WH/, and after
the last data sector come a one-sector root (`0` = LOADER.BIN, FLD_KNL.BIN, WHIP.BIN, XBMAP.BIN, WH/, WHINFO/,
XBAND/), the path tables, WHINFO/{GAMEINFO.BIN, XBLIBNET.BIN} and XBAND/{XBAND.BIN, DRAMDB.BIN, XBAND.DAT}. The
track grows, so the audio tracks and the WH/ records that point into them (BGM*, the event themes) move by as many
sectors. WHIP.BIN is the game's IP at 0x2000 bytes with the hook in its tail and the AIP's jump through hook_boot;
00EXEC.EXE (WH/'s first file: FLD_KNL loads it) is patched in place. mkdisc.py --mailbox 06003FFC then puts the
switchboard in XBAND.BIN. --plain: the stock layout, with the hook in the system IP (one-console probes). Never writes
to SRC.
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
import onlinesave  # noqa: E402
from disclayout import (IP_FIRST_READ, LOADER_ADDR, USER, Disc, finish, md5, parse_args,  # noqa: E402
                        patch_lits, print_lits, put32, put_hook, rewrite_file, symbols, u32)

T1_MD5 = "3a10f37b8fec880a0981868242809b28"
EXE_MD5 = "402ec3902a283e084ac6f04398f57fb5"
IP_BASE = 0x06002000
IP_SIZE = 0x2000
MAILBOX = 0x06003FF8
HOOK_BASE = 0x06003640
SAVE_ADDR, SAVE_MAX = 0x06002D48, 0x8C8    # hook.c's session save, past Aether's stub (0x06002800-0x06002D47)
SAVE_NAME, RETAIL_SAVE = b"WINTERHT_ON", b"WINTER_HEAT"   # mkdisc.py --save WINTERHT_ON:002FC000:8C8
SAVE_NAME_AT = 0x0605242C         # the name the save code passes to BUP Read, Write and Dir
IGR_STUB_END = 0x06002D48
EXE_BASE = 0x06004000
TEXT2, TEXT2_MAX = 0x06018000, 0x06018D74      # 00EXEC.EXE's "SEGA" fill: no literal points into it
IP_SIZE_FIELD = 0xE0
AIP_JUMP_LIT = 0xF7C              # the AIP ends `jsr` through *(this literal): the first-read field 0x060020F0
GAME_DIR, INFO_DIR, IP_FILE = "WH", "WHINFO", "WHIP.BIN"
GAME_FILE = "00EXEC.EXE"
GAME_ID = 0x0057480A
TITLE = "WINTER HEAT"
SYNCH = 0x06010796                # slSynch: its first 10 bytes become mov.l @(4,pc),r0; jmp @r0; nop; .long
SYNCH_STOCK = bytes.fromhex("4f22e000c0a8c0a6c612")
LITS = (                          # (literal, stock value, hook symbol)
    (0x0602559C, 0x060277EC, "_hook_vbl"),           # the game's SGL vblank callback, as it registers it
    (0x0601AA80, 0x06000358, "_hook_bup_init_ptr"),  # BUP_Init, in SBL's BUP wrapper
    (0x0601AA98, 0x06000354, "_hook_bup_tbl"),       # the BIOS backup RAM table, in the wrappers
    (0x0601AC40, 0x06000354, "_hook_bup_tbl"),
    (0x06028990, 0x06027112, "_hook_title"),         # the title's first call after its fade-in: lockstep starts
) + tuple((a, 0x0600FA6C, "_hook_per") for a in (0x06042DA0, 0x0604336C, 0x060437CC, 0x06043D38, 0x0604C840)) + \
    tuple((a, 0x0600FA64, "_hook_stat") for a in (0x06025E44, 0x06025FAC, 0x060268BC, 0x06049CBC, 0x06049DE8, 0x06049F10))
SESSION_LITS = (                  # literals the hook points elsewhere in a session (hook.c lits)
    (0x06027884, 0x06056D13), (0x06027894, 0x0604C774), (0x060278A0, 0x06061DC4), (0x060278A4, 0x06061DD0),
    (0x0602789C, 0x0603D6A6), (0x06027898, 0x06031F74), (0x06028BEC, 0x00100000), (0x06025340, 0x00090700),
)


def patch_exe(exe, hook, sym):
    """The hook's .text2 into the fill, slSynch's entry and the literals (both layouts)."""
    for addr, stock in SESSION_LITS:
        if u32(exe, addr - EXE_BASE) != stock:
            raise SystemExit("00EXEC.EXE literal %08X does not hold %08X" % (addr, stock))
    patch_lits(exe, EXE_BASE, LITS, sym, "00EXEC.EXE literal %08X does not hold %08X")
    off = SYNCH - EXE_BASE
    if bytes(exe[off:off + 10]) != SYNCH_STOCK:
        raise SystemExit("slSynch at %08X is not the stock one" % SYNCH)
    exe[off:off + 6] = bytes.fromhex("d001402b0009")
    put32(exe, off + 6, sym["_hook_synch"])
    t2 = hook[sym["_hook_end"] - HOOK_BASE:]
    if sym["_text2"] != TEXT2 or sym["_text2_end"] > TEXT2_MAX or len(t2) != sym["_text2_end"] - TEXT2:
        raise SystemExit("hook .text2 does not fit the fill (%08X-%08X)" % (TEXT2, sym["_text2_end"]))
    off = TEXT2 - EXE_BASE
    if exe[off:off + len(t2)] != b"SEGA" * (len(t2) // 4) + b"SEGA"[:len(t2) % 4]:
        raise SystemExit("00EXEC.EXE at %08X is not the fill" % TEXT2)
    exe[off:off + len(t2)] = t2


def main():
    a = parse_args(HERE / "build" / "hook.bin", "SBWH4", "the stock layout, the hook in the system IP")
    disc = Disc(a.cue)
    if md5(disc.t1.data) != T1_MD5:
        raise SystemExit("Track 01 is not the Winter Heat (USA) V1.001 one this patch was written for")
    if disc.first() != GAME_FILE:
        raise SystemExit("00EXEC.EXE is not the root's first file: FLD_KNL loads the game directory's first file")
    erec, exe = disc.file(GAME_FILE)
    if md5(exe) != EXE_MD5:
        raise SystemExit("00EXEC.EXE is not the MK-81129 V1.001 one this patch was written for")
    disc.check_ecc(16)

    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    if sym["_hook_synch"] != HOOK_BASE or sym["_hook_end"] > (0x06003E00 if "_MB_HARNESS" in sym else MAILBOX) or \
            sym["_bss_end"] > 0x06002800 or SAVE_ADDR < IGR_STUB_END or SAVE_ADDR + 8 + 36 + SAVE_MAX > HOOK_BASE:
        raise SystemExit("hook does not sit in the IP tail (%08X-%08X)" % (HOOK_BASE, sym["_hook_end"]))
    patch_exe(exe, hook, sym)
    onlinesave.rename(exe, SAVE_NAME_AT - EXE_BASE, RETAIL_SAVE, SAVE_NAME)
    rewrite_file(disc.t1, erec, exe)

    sysip = disc.ip(16 * USER)
    if u32(sysip, IP_FIRST_READ) != EXE_BASE or u32(sysip, AIP_JUMP_LIT) != IP_BASE + IP_FIRST_READ or \
            u32(sysip, IP_SIZE_FIELD) != 0x1400:
        raise SystemExit("the IP's first read / AIP jump / size are not the ones this patch was written for")
    whip = sysip[:IP_SIZE]
    tail = hook[:sym["_hook_end"] - HOOK_BASE]
    put_hook(whip, HOOK_BASE - IP_BASE, tail)
    put32(whip, AIP_JUMP_LIT, sym["_hook_boot_ptr"])
    put32(whip, IP_SIZE_FIELD, IP_SIZE)
    if a.plain:
        sysip[:IP_SIZE] = whip
    else:
        put32(sysip, IP_FIRST_READ, LOADER_ADDR)
    disc.write_ip(sysip)

    bgm = disc.record("BGM1ONLY")[2]
    if not a.plain:
        blobs = front.blobs(a)
        disc.cut("Track 01 has data after its last file")
        disc.lay_out(blobs, GAME_DIR, INFO_DIR, IP_FILE, whip, GAME_ID, TITLE, new_tables=True)
    cue = disc.write(a.outdir, a.name)
    if a.plain:
        assert Disc(cue).file(GAME_FILE)[1] == exe, "verify failed (00EXEC.EXE)"
    else:
        check = finish(a, cue, blobs, IP_FILE, whip, GAME_DIR, GAME_FILE)
        assert check.file(GAME_FILE, GAME_DIR)[1] == exe, "verify failed (WH/00EXEC.EXE)"
        assert check.record("BGM1ONLY", GAME_DIR)[2] == bgm + disc.delta
        print("WH/          %d records past Track 01 moved by %d sectors" % (disc.moved, disc.delta))
    print("WHIP.BIN     hook %d bytes at %08X (to %08X), mailbox %08X, AIP jump -> %08X" % (
        len(tail), HOOK_BASE, sym["_hook_end"], MAILBOX, sym["_hook_boot"]))
    print("00EXEC.EXE   .text2 %d bytes at %08X; slSynch %08X -> %08X" % (
        sym["_text2_end"] - TEXT2, TEXT2, SYNCH, sym["_hook_synch"]))
    print_lits(GAME_FILE, LITS, sym)
    print("save         %s (retail %s)" % (SAVE_NAME.decode(), RETAIL_SAVE.decode()))
    print("layout       %s, %d sectors" % ("plain" if a.plain else "online", disc.sectors()))
    print("wrote        %s" % cue)
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
