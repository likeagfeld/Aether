#!/usr/bin/env python3
"""Build DecAthlete (USA) as an online disc with the lockstep hook (2 players).

  mkda.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBDEC] [--plain]

Track 01 keeps every stock sector in place; the stock root becomes the game directory DA/, and the online layout
(common/disclayout.py) comes after the last data sector, its root listing the retail files too. 00EXEC.EXE grows to 0x06056000, where the event programs load,
in new sectors: its end holds the hook's .text2. DAIP.BIN is the game's IP at 0x2000 bytes with the hook in its tail
and the AIP's jump through hook_boot. --plain: the hook in the system IP (one-console probes). Never writes to SRC.
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
import onlinesave  # noqa: E402
from disclayout import (IP_FIRST_READ, LOADER_ADDR, USER, Disc, finish, md5, parse_args,  # noqa: E402
                        patch_lits, print_lits, put32, put_hook, symbols, u32)

T1_MD5 = "184a84079bb2fbca2f8486d32c313563"
EXE_MD5 = "598350e6f7ed76f483e5b7cc1125b70e"
IP_BASE = 0x06002000
IP_SIZE, IP_STOCK_SIZE = 0x2000, 0x1800
MAILBOX = 0x06003FF8
HOOK_BASE = 0x06003240
SAVE_ADDR, SAVE_MAX = 0x06002D48, 0x4B8    # hook.c's session save, past Aether's stub (0x06002800-0x06002D47)
SAVE_NAME, RETAIL_SAVE = b"DECATHLT_ON", b"DECATHLETE_"   # mkdisc.py --save DECATHLT_ON:002FC000:4B8
SAVE_NAME_AT = 0x0603BA90         # the name the save code passes to BUP Read, Write and Dir
IGR_STUB_END = 0x06002D48
EXE_BASE = 0x06004000
EXE_END = 0x06056000              # the event programs load here
TEXT2 = 0x06055780
IP_SIZE_FIELD = 0xE0
AIP_JUMP_LIT = 0xF10              # the AIP ends `jmp` to this literal, 00EXEC.EXE's start
AIP_LID, AIP_LID_STOCK = 0xEEC, 0x8903    # `bt` past the AIP's exit to the BIOS on HIRQ DCHG, still up from power on
GAME_DIR, INFO_DIR, IP_FILE = "DA", "DAINFO", "DAIP.BIN"
GAME_FILE = "00EXEC.EXE"
AUDIO_FILE = "DA1500"             # a record that points past Track 01
GAME_ID = 0x00444143
GFS_DIR_MAX = 450                 # the game's directory table (0x06049040)
TITLE = "DECATHLETE"
SYNCH = 0x060104BE                # slSynch: its first 10 bytes become mov.l @(4,pc),r0; jmp @r0; nop; .long
SYNCH_STOCK = bytes.fromhex("4f22e000c0a8c0a6c612")
LITS = (                          # (literal, stock value, hook symbol)
    (0x0602D624, 0x0603B25C, "_hook_vbl"),           # the game's SGL vblank callback, as it registers it
    (0x0602DB44, 0x060104BE, "_hook_main"),          # the main loop's slSynch: lockstep starts at its first
    (0x0602DC6C, 0x06060000, "_hook_alloc"),         # ALLOC's literal, the heap's lowest address
    (0x0602BE18, 0x06022EE2, "_hook_reads"),         # the background reads a loading screen waits for
    (0x06019954, 0x06000358, "_hook_bup_init_ptr"),  # BUP_Init
    (0x060195A0, 0x06000354, "_hook_bup_tbl"),       # the BIOS backup RAM table, in the save code
    (0x060196DC, 0x06000354, "_hook_bup_tbl"),
    (0x0601995C, 0x06000354, "_hook_bup_tbl"),
) + tuple((a, 0x0600FEF0, "_hook_per") for a in (0x06019AA0, 0x0601D6E0, 0x0602D2FC)) + \
    tuple((a, 0x0600FEE8, "_hook_stat") for a in (0x06019958, 0x06022538, 0x060227C4))
ALLOC = (                         # the allocator's out-of-memory stop becomes a jump to hook_alloc, its end goes there
    (0x0602DBF4, "d31d364876f036328901affe0009", "364876f0a0030009d01b402b0009"), (0x0602DC24, "4f266063", "afea0009"))
SESSION_LITS = ((0x0603B3CC, 0x0605024C), (0x0603B3D0, 0x06050258))    # hook.c patch(): the callback's counters


def patch_exe(exe, hook, sym):
    """The hook's .text2 into the grown end, slSynch's entry and the literals (both layouts)."""
    for addr, stock in SESSION_LITS:
        if u32(exe, addr - EXE_BASE) != stock:
            raise SystemExit("00EXEC.EXE literal %08X does not hold %08X" % (addr, stock))
    patch_lits(exe, EXE_BASE, LITS, sym, "00EXEC.EXE literal %08X does not hold %08X")
    off = SYNCH - EXE_BASE
    if bytes(exe[off:off + 10]) != SYNCH_STOCK:
        raise SystemExit("slSynch at %08X is not the stock one" % SYNCH)
    t2 = hook[sym["_hook_end"] - HOOK_BASE:]
    if sym["_text2"] != TEXT2 or sym["_text2_end"] > EXE_END or len(t2) != sym["_text2_end"] - TEXT2:
        raise SystemExit("hook .text2 does not fit under the event programs (to %08X)" % sym["_text2_end"])
    exe += bytes(EXE_END - EXE_BASE - len(exe))
    onlinesave.poke(exe, [(a - EXE_BASE, bytes.fromhex(old), bytes.fromhex(new)) for a, old, new in ALLOC])
    exe[off:off + 6] = bytes.fromhex("d001402b0009")
    put32(exe, off + 6, sym["_hook_synch"])
    exe[TEXT2 - EXE_BASE:TEXT2 - EXE_BASE + len(t2)] = t2


def main():
    a = parse_args(HERE / "build" / "hook.bin", "SBDEC", "the stock layout, the hook in the system IP")
    disc = Disc(a.cue)
    if md5(disc.t1.data) != T1_MD5:
        raise SystemExit("Track 01 is not the DecAthlete (USA) V1.000 one this patch was written for")
    if disc.first() != GAME_FILE:
        raise SystemExit("00EXEC.EXE is not the root's first file")
    erec, exe = disc.file(GAME_FILE)
    if md5(exe) != EXE_MD5:
        raise SystemExit("00EXEC.EXE is not the MK-81115 V1.000 one this patch was written for")
    disc.check_ecc(16)

    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    if sym["_hook_synch"] != HOOK_BASE or sym["_hook_end"] > (0x06003E00 if "_MB_HARNESS" in sym else MAILBOX) or \
            sym["_bss_end"] > 0x06002800 or SAVE_ADDR < IGR_STUB_END or SAVE_ADDR + 8 + 36 + SAVE_MAX > HOOK_BASE:
        raise SystemExit("hook does not sit in the IP tail (%08X-%08X)" % (HOOK_BASE, sym["_hook_end"]))
    patch_exe(exe, hook, sym)
    onlinesave.rename(exe, SAVE_NAME_AT - EXE_BASE, RETAIL_SAVE, SAVE_NAME)

    sysip = disc.ip(16 * USER)
    if u32(sysip, IP_FIRST_READ) != EXE_BASE or u32(sysip, AIP_JUMP_LIT) != EXE_BASE or \
            u32(sysip, IP_SIZE_FIELD) != IP_STOCK_SIZE:
        raise SystemExit("the IP's first read / AIP jump / size are not the ones this patch was written for")
    daip = sysip[:IP_SIZE]
    tail = hook[:sym["_hook_end"] - HOOK_BASE]
    put_hook(daip, HOOK_BASE - IP_BASE, tail)
    put32(daip, AIP_JUMP_LIT, sym["_hook_boot"])
    put32(daip, IP_SIZE_FIELD, IP_SIZE)
    if u32(daip, AIP_LID) >> 16 != AIP_LID_STOCK:
        raise SystemExit("the AIP's lid check is not where this patch was written for")
    daip[AIP_LID:AIP_LID + 2] = b"\xa0\x03"     # bra: always past it (hook_boot clears the flag)
    if a.plain:
        sysip[:IP_SIZE] = daip
    else:
        put32(sysip, IP_FIRST_READ, LOADER_ADDR)
        put32(sysip, AIP_JUMP_LIT, LOADER_ADDR)     # this AIP jumps by its own literal, not the header's field
    disc.write_ip(sysip)

    bgm = disc.record(AUDIO_FILE)[2]
    stock = disc.names()
    disc.cut("Track 01 has data after its last file")
    disc.set_extent(erec, disc.append(exe), len(exe))
    if a.plain:
        disc.close()
    else:
        blobs = front.blobs(a)
        # The game's GFS reads the root (0x060137D4), so the root lists the retail files too, after ours.
        disc.lay_out(blobs, GAME_DIR, INFO_DIR, IP_FILE, daip, GAME_ID, TITLE, new_tables=True,
                     order=lambda ours, stock: ["0"] + ours + stock)
    cue = disc.write(a.outdir, a.name)
    if a.plain:
        check, folder = Disc(cue), None
    else:
        check, folder = finish(a, cue, blobs, IP_FILE, daip, GAME_DIR, GAME_FILE), GAME_DIR
        assert check.names()[-len(stock):] == stock and check.file(GAME_FILE)[1] == exe, "verify failed (the root)"
        if len(check.names()) + 2 > GFS_DIR_MAX:
            raise SystemExit("the root has %d records, the game's table holds %d" % (len(check.names()) + 2, GFS_DIR_MAX))
    assert check.file(GAME_FILE, folder)[1] == exe, "verify failed (00EXEC.EXE)"
    assert check.record(AUDIO_FILE, folder)[2] == bgm + disc.delta, "verify failed (the audio records)"
    print("records      %d past Track 01 moved by %d sectors" % (disc.moved, disc.delta))
    print("DAIP.BIN     hook %d bytes at %08X (to %08X), mailbox %08X, AIP jump -> %08X" % (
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
