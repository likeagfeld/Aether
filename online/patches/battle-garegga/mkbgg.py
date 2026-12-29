#!/usr/bin/env python3
"""Build Battle Garegga (Japan) as a lockstep disc with the co-op hook (two players, the shell's pad decode).

  mkbgg.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBGAREG] [--plain]

Track 01 keeps every stock sector in place; the stock root becomes the game directory GR/ (its CG/, OMAKE/, REP/ and
SND/ stay under it), and after the last data sector come the path tables, a one-sector root (`0` = LOADER.BIN,
FLD_KNL.BIN, GRIP.BIN, XBMAP.BIN, GR/, GRINFO/, XBAND/), GRINFO/{GAMEINFO.BIN, XBLIBNET.BIN} and XBAND/{XBAND.BIN,
DRAMDB.BIN, XBAND.DAT}. The track grows, so the audio tracks and the 32 GR/ records that point into them (BGM_*.DA,
BGM_*.ADA) move by as many sectors. GRIP.BIN is the game's IP grown to 0x2000 bytes with the hook at 0x06003200 and
its jmp to 00GR.BIN through hook_entry (which moves the body to low RAM); 00GR.BIN (GR/'s first file: FLD_KNL loads
it) is patched in place, its fresh save unlocked. mkdisc.py --mailbox 06003FFC --save GAREGGA_ON:002FC000:14D0 then puts the switchboard in XBAND.BIN.
--plain: the stock layout with the grown IP as the system IP (one-console probes, no modem). Never writes to SRC.
"""

import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
import onlinesave  # noqa: E402
from disclayout import (IP_FIRST_READ, LOADER_ADDR, USER, Disc, finish, md5, parse_args,  # noqa: E402
                        patch_lits, print_lits, put32, put_hook, rewrite_file, symbols, u32)

T1_MD5 = "b0c6d96fe425ac8468f9ea0eff44143d"
GAME_MD5 = "99a9e7ee30985008fd22417b9488af2c"
GAME_FILE = "00GR.BIN"
GAME_BASE = 0x06004000
IP_BASE = 0x06002000
IP_SIZE = 0x2000
IP_SIZE_FIELD, IP_SIZE_STOCK = 0xE0, 0x1180
IP_JUMP_LIT = 0xFB8               # the IP's own boot code ends `jmp` through this literal (00GR.BIN's entry)
IP_WORK_END = 0x060031E6          # that code's work RAM (0x06003174-0x060031E5): the hook starts past it
HOOK_BASE = 0x06003200
MAILBOX = 0x06003FF8
BSS_BASE = 0x06002100
SAVE_ADDR, SAVE_MAX = 0x06002700, 0x14D0    # hook.c LS_SAVE_AT (the header) / LS_SAVE_MAX
SAVE_HEAD = 44                    # magic, len, own, BupDir: what the hook keeps at SAVE_ADDR
SAVE_STAGE = 0x002FC000                                             # mkdisc.py --save GAREGGA_ON:002FC000:14D0
BODY_LO, BODY_HI = 0x002FD800, 0x00300000  # the hook body's low RAM: past the boot logos and the option screens' work
AETHER_STUB = 0x06002800          # Aether's in-game-reset stub (to 0x06002D47): the header must end before it
SAVE_NAME, RETAIL_SAVE = b"GAREGGA_ON", b"B_GAREGGA__"
SAVE_NAME_AT = 0x0601BD18         # the BupDir the save code passes to BUP Read and Write
OPTIONS_DEFAULT = 0x06020424      # the fresh save's options (0x5D longs), copied to the image's +0x1330 (0x0601BED0)
UNLOCKS = (                       # (option index, stock, unlocked): the fresh save starts with every unlock
    (23, 0xFFFFFFFF, 0),          # BLAST CHIP: -1 shows ????? until a score-attack clear (0x06042940)
    (24, 0xFFFFFFFF, 0),          # WAIT CONTROL: until a clear with 89 set (0x060429A0)
    (88, 0, 0xFFFFFFFF),          # the title's input code (sequence 0x06040B9C), read at plane select (0x0602B940)
    (89, 0, 0xFFFFFFFF),          # a clear (0x06043D60): the title's SUPER PLAY entry
)
GAME_DIR, INFO_DIR = "GR", "GRINFO"
IP_FILE = "GRIP.BIN"
GAME_ID = 0x00475201
TITLE = "BATTLE GAREGGA"
LITS = (                          # (literal in 00GR.BIN, stock value, hook symbol)
    (0x0601C71C, 0x0601CA54, "_hook_pad_entry"),    # 0x0601C690's call of the two-player read: the step
    (0x0601CAF0, 0x0601CB00, "_hook_rec"),          # the read's record conversion, both players
    (0x0601B300, 0x060292AC, "_hook_arcade_entry"),  # the shell's main loop entering the arcade program: lockstep starts
    (0x0600F608, 0x06000358, "_hook_bup_init_ptr"),  # BUP_Init, in the BUP wrapper
    (0x0600F654, 0x06000354, "_hook_bup_tbl"),       # the BIOS backup RAM table: Stat, Read, Write (with SetDate)
    (0x0600F66C, 0x06000354, "_hook_bup_tbl"),
    (0x0600F734, 0x06000354, "_hook_bup_tbl"),
)
PUSHES = (                        # the converted arcade program pushes words. An interrupt before the pop pushes its frame at an address not
    # divisible by 4, and the console stops, on any disc. The same values as longs: (address, stock bytes, new bytes)
    (0x060379F0, "C5012F05", "C5012F06"), (0x06037A04, "62F5C501", "62F6C501"),
    # D1.w and D0.w: read sign-extended (C503, C501), as the pops made them
    (0x06059810, "C6012F05C6002F05", "C5032F06C5012F06"), (0x06059824, "000960F5C20060F5", "000960F6C20060F6"),
    (0x06065E58, "C201C6012F05C6002F05E02A", "C201C5032F06C5012F06E02A"), (0x06065EB8, "60F5C20060F5C201", "60F6C20060F6C201"),
)
SESSION_CODE = (                  # what hook.c's set_stock() changes in a session: (address, stock bytes)
    (0x0601C6E4, bytes.fromhex("0601ca14")),         # the A+B+C+Start reset check, called from 0x0601C690
    (0x0601BAF4, bytes.fromhex("0514")),             # the vblank wait's timing stir of the random pool
    (0x0602A100, bytes.fromhex("0601bc10")),         # the frame-time burner's missed-vblank byte
)


def push_edits():
    """onlinesave.poke edits for 00GR.BIN: the word pushes as longs."""
    return [(at - GAME_BASE, bytes.fromhex(old), bytes.fromhex(new)) for at, old, new in PUSHES]


def unlock_edits():
    """onlinesave.poke edits for 00GR.BIN: the fresh save's options with every unlock set."""
    return [(OPTIONS_DEFAULT - GAME_BASE + 4 * i, struct.pack(">I", old), struct.pack(">I", new))
            for i, old, new in UNLOCKS]


def patch_game(game, sym):
    """00GR.BIN: the literals to the hook, the online save name, the fresh save unlocked; every stock value checked
    first."""
    if md5(game) != GAME_MD5:
        raise SystemExit("00GR.BIN is not the T-10627G V1.000 one this patch was written for")
    for addr, stock in SESSION_CODE:
        if bytes(game[addr - GAME_BASE:addr - GAME_BASE + len(stock)]) != stock:
            raise SystemExit("00GR.BIN at %08X is not %s" % (addr, stock.hex()))
    patch_lits(game, GAME_BASE, LITS, sym, "00GR.BIN literal %08X does not hold %08X")
    onlinesave.rename(game, SAVE_NAME_AT - GAME_BASE, RETAIL_SAVE, SAVE_NAME)
    onlinesave.poke(game, unlock_edits())
    onlinesave.poke(game, push_edits())


def fresh_image(game):
    """The save image a console with no file builds and writes (0x0601BE28, then 0x0601BE80's sums): from game's own
    tables, so a patched 00GR.BIN gives the unlocked one. 0x14D0 bytes."""
    g = lambda a, n: bytes(game[a - GAME_BASE:a - GAME_BASE + n])  # noqa: E731
    img = bytearray(0x1500)
    img[4:11] = b"GAREGGA"
    o = 0x10
    for k in range(24):                                 # 4 x 6 score tables of 10 (0x0601BF3C), the date word 0
        t = u32(game, 0x0601BF8C + 4 * k - GAME_BASE)
        score, step = struct.unpack(">II", g(t, 8))
        w0, w1 = g(t + 8, 2), g(t + 10, 2)
        for _ in range(10):
            img[o:o + 12] = struct.pack(">I", score) + w0 + w0 + w1 + bytes(2)
            score, o = (score - step) & 0xFFFFFFFF, o + 12
    w0, w1 = g(0x0601BF88, 2), g(0x0601BF8A, 2)
    for _ in range(56):                                 # the score-attack tables of 3 (100000 down by 10000)
        score = 100000
        for _ in range(3):
            img[o:o + 12] = struct.pack(">I", score) + w0 + w0 + w1 + bytes(2)
            score, o = score - 10000, o + 12
    assert o == 0x1330
    img[0x1330:0x1330 + 0x5D * 4] = g(OPTIONS_DEFAULT, 0x5D * 4)
    s = sum(b - 256 if b & 0x80 else b for b in img[0x10:0x14C0]) & 0xFFFF     # mov.b: signed bytes
    img[2:4] = img[0x14CC:0x14CE] = struct.pack(">H", s)
    img[0:2] = img[0x14CE:0x14D0] = struct.pack(">H", 1)
    return bytes(img[:SAVE_MAX])


def loader_ip(sysip):
    """The system IP of the lockstep layout: its first read and its own jmp both go to LOADER.BIN."""
    for off in (IP_FIRST_READ, IP_JUMP_LIT):
        sysip[off:off + 4] = struct.pack(">I", LOADER_ADDR)


def grow_ip(sysip, hook, sym):
    """The IP at 0x2000 bytes: the hook in its tail, the jmp through hook_entry, the size field 0x2000."""
    if u32(sysip, IP_FIRST_READ) != GAME_BASE or u32(sysip, IP_JUMP_LIT) != GAME_BASE or \
            u32(sysip, IP_SIZE_FIELD) != IP_SIZE_STOCK:
        raise SystemExit("the IP's first read / jmp literal / size are not the ones this patch was written for")
    if sym["_hook_start"] != HOOK_BASE or sym["_hook_end"] > MAILBOX or HOOK_BASE < IP_WORK_END or \
            len(hook) != sym["_hook_end"] - HOOK_BASE or sym["_hook_entry"] != HOOK_BASE:
        raise SystemExit("hook does not sit in the IP tail (%08X-%08X)" % (HOOK_BASE, sym["_hook_end"]))
    if sym["_body_start"] < BODY_LO or sym["_body_end"] > BODY_HI:
        raise SystemExit("hook body is not in its low RAM (%08X-%08X)" % (sym["_body_start"], sym["_body_end"]))
    if sym["_bss_start"] < BSS_BASE or sym["_bss_end"] > SAVE_ADDR or SAVE_ADDR + SAVE_HEAD > AETHER_STUB or \
            SAVE_STAGE + SAVE_HEAD + SAVE_MAX > BODY_LO:
        raise SystemExit("hook bss / shared save overlap (%08X-%08X, save %08X)" % (
            sym["_bss_start"], sym["_bss_end"], SAVE_ADDR))
    ip = bytearray(sysip[:IP_SIZE])
    put_hook(ip, HOOK_BASE - IP_BASE, hook, IP_SIZE_STOCK)
    put32(ip, IP_JUMP_LIT, sym["_hook_entry"])
    put32(ip, IP_SIZE_FIELD, IP_SIZE)
    return ip


def main():
    a = parse_args(HERE / "build" / "hook.bin", "SBGAREG", "the stock layout, the grown IP as the system IP")
    disc = Disc(a.cue)
    if md5(disc.t1.data) != T1_MD5:
        raise SystemExit("Track 01 is not the Battle Garegga (Japan) V1.000 one this patch was written for")
    disc.check_ecc(16)
    if disc.first() != GAME_FILE:
        raise SystemExit("00GR.BIN is not the root's first file: FLD_KNL loads the game directory's first file")
    grec, game = disc.file(GAME_FILE)

    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    patch_game(game, sym)
    rewrite_file(disc.t1, grec, game)
    sysip = disc.ip(16 * USER)
    grip = grow_ip(sysip, hook, sym)
    if a.plain:
        sysip[:IP_SIZE] = grip
    else:
        loader_ip(sysip)
    disc.write_ip(sysip)

    bgm = disc.record("BGM_01.DA")[2]
    if not a.plain:
        blobs = front.blobs(a)
        disc.cut("Track 01 has data after its last file")
        disc.lay_out(blobs, GAME_DIR, INFO_DIR, IP_FILE, grip, GAME_ID, TITLE, new_tables=True)
    cue = disc.write(a.outdir, a.name)
    if a.plain:
        check = Disc(cue)
        assert check.file(GAME_FILE)[1] == game, "verify failed (00GR.BIN)"
        assert check.ip(IP_SIZE) == grip, "verify failed (system IP)"
    else:
        check = finish(a, cue, blobs, IP_FILE, grip, GAME_DIR, GAME_FILE)
        assert check.file(GAME_FILE, GAME_DIR)[1] == game, "verify failed (GR/00GR.BIN)"
        assert check.record("BGM_01.DA", GAME_DIR)[2] == bgm + disc.delta, "verify failed (GR/BGM_01.DA)"
        print("GR/          %d records past Track 01 moved by %d sectors" % (disc.moved, disc.delta))
    print("%-12s hook %d bytes at %08X (to %08X; body %08X-%08X), bss %08X-%08X, save %08X, mailbox %08X, "
          "jmp -> %08X" % ("system IP" if a.plain else IP_FILE, len(hook), HOOK_BASE, sym["_hook_end"],
                           sym["_body_start"], sym["_body_end"], sym["_bss_start"], sym["_bss_end"], SAVE_ADDR, MAILBOX,
                           sym["_hook_entry"]))
    print_lits(GAME_FILE, LITS, sym)
    print("save         %s (retail %s), fresh save unlocked (options %s)" % (
        SAVE_NAME.decode(), RETAIL_SAVE.decode(), ", ".join(str(i) for i, _, _ in UNLOCKS)))
    print("layout       %s, %d sectors" % ("plain" if a.plain else "lockstep", disc.sectors()))
    print("wrote        %s" % cue)
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
