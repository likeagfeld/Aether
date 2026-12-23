#!/usr/bin/env python3
"""mksfa.py: the Street Fighter Alpha online disc from the retail disc, Street Fighter Alpha - Warriors' Dreams (USA)
T-1206H V1.000 as Redump has it (Track 01 md5 bdc3ac318f0b249b07399d7a7c4eeea4). No other image is taken.

  mksfa.py RETAIL.cue OUTDIR --lib DIR [--hook build/hook.bin] [--name SBSFA]   (mkonline.py SBSFA runs it, then
                                                                              mkdisc.py)

The layout is the online-disc layout, as mkcb.py makes it: root `0` = LOADER.BIN, SFA/, SFAINFO/
{GAMEINFO.BIN, XBLIBNET.BIN}, SFAIP.BIN, FLD_KNL.BIN, XBAND/{XBAND.BIN, DRAMDB.BIN, XBAND.DAT}, XBMAP.BIN, then the
game's records (its files and ENDING/). SFA/ (the game directory, in the retail root's own sectors) lists the same
records, 1STREAD.PRG first (FLD_KNL loads the game directory's first file); ENDING/ keeps its sectors, its parent SFA/.
The game opens its files by name through a GFS directory table of 255 records. 1STREAD.PRG gets the hook appended (it
loads at 0x06008000 and ends 0x060567DB: the hook runs from 0x060567E0), in new sectors. BACKUP.Z, in its own sectors,
gets the online save name, its BUP table and BUP_Init literals on the hook's, and its no-save defaults' tail call on
hook_fresh (every unlock on). Every other retail file is byte for
byte stock. SFAIP.BIN is the retail IP grown to 0x2000 bytes (the mailbox is its last 8) with its jmp literal
(IP+0xF64) on hook_boot. The boot IP (sectors 0-15) carries every region (JTUBKAEL) into the LOADER. mkdisc.py then puts
the switchboard in XBAND/XBAND.BIN (--mailbox 06003FFC --save SF_ALPHA_ON:002FC000:7D4). Track 01 grows, so the audio
tracks move by as many sectors. --plain: the stock boot and layout with SFAIP.BIN as the system IP, the grown
1STREAD.PRG and the patched BACKUP.Z, for offline probes. Never writes to the source."""

import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
import onlinesave  # noqa: E402
from disclayout import (AREAS, IP_FIRST_READ, USER, Disc, all_areas_ip, finish, md5, parse_args, put32,  # noqa: E402
                        records, rewrite_file, sectors, symbols, u32)

RETAIL_MD5 = "bdc3ac318f0b249b07399d7a7c4eeea4"     # Redump Street Fighter Alpha - Warriors' Dreams (USA)
EXE_MD5 = "9c2314abf1266f6143fd9ca5e82b160c"        # 1STREAD.PRG (321,499 bytes, at 0x06008000)
EXE, EXE_BASE, EXE_SIZE = "1STREAD.PRG", 0x06008000, 321499
BACKUP, BACKUP_MD5, BACKUP_BASE = "BACKUP.Z", "a0d267536f3079b2e471e7917aaa34a8", 0x06070000
IP_BASE, IP_FILE = 0x06002000, 0x2000
IP_SIZE_FIELD, IP_SIZE_STOCK = 0xE0, 0x1800
IP_JUMP_LIT = 0xF64                                 # the IP's own jmp literal (0x06002F64)
GAME_ENTRY = 0x0600D000
HOOK_BASE, HOOK_MAX = 0x060567E0, 0x06057500        # hook.ld: past 1STREAD.PRG, below its bss and the save
SAVE_ADDR, SAVE_MAX = 0x06057800, 0x7D4             # hook.c LS_SAVE_AT, LS_SAVE_MAX: the game's save image
MAILBOX = 0x06003FF8
SAVE_NAME_AT = 0x060720C8                           # BACKUP.Z's save name, read by its Read and Write
RETAIL_SAVE, ONLINE_SAVE = b"SF_ALPHA_00", b"SF_ALPHA_ON"
BUP_TBL_LITS = (0x060700A8, 0x060705E0, 0x060707D8, 0x06070A3C, 0x06071BA8)     # 0x06000354 in BACKUP.Z's pools
BUP_INIT_LITS = (0x060700C8, 0x06070A2C, 0x06071B98)                            # 0x06000358
FRESH_LIT, FRESH_NEXT = 0x060702CC, 0x0601507C      # the no-save defaults' tail call (mov.l at 0x060702B6 only)
GFS_DIR_MAX = 255                                   # the game's GFS directory table (0x06053EBC: 0xFF records)
GAME_DIR, INFO_DIR, IP_NAME = "SFA", "SFAINFO", "SFAIP.BIN"
SUBDIR = "ENDING"
GAME_ID = 0x00534641
TITLE = "STREET FIGHTER ALPHA"


def check_source(md5):
    """Only the vanilla Redump Track 01."""
    if md5 != RETAIL_MD5:
        raise SystemExit("Track 01 md5 %s is not Street Fighter Alpha (USA)'s Redump Track 01 %s" % (md5, RETAIL_MD5))


def sfaip(ip, sym):
    """The retail IP grown to 0x2000 bytes (a zero tail: the mailbox), its jmp literal on hook_boot."""
    k = bytearray(ip[:IP_FILE])
    if u32(k, IP_SIZE_FIELD) != IP_SIZE_STOCK or u32(k, IP_FIRST_READ) != EXE_BASE or u32(k, IP_JUMP_LIT) != GAME_ENTRY:
        raise SystemExit("IP size / first read / jmp literal are not the retail ones")
    if [o for o in range(0x100, IP_SIZE_STOCK, 4) if u32(k, o) == GAME_ENTRY] != [IP_JUMP_LIT]:
        raise SystemExit("the IP names %08X other than at %X" % (GAME_ENTRY, IP_JUMP_LIT))
    if any(k[IP_SIZE_STOCK:]):
        raise SystemExit("the IP tail from %X is not empty" % IP_SIZE_STOCK)
    put32(k, IP_JUMP_LIT, sym["_hook_boot"])
    put32(k, IP_SIZE_FIELD, IP_FILE)
    return bytes(k)


def system_ip(ip):
    if ip[0xE00:0xE20] != AREAS[0x40:0x60]:
        raise SystemExit("the IP's area code is not the retail USA one")
    return all_areas_ip(ip)


def exe(stock, hook, sym):
    """1STREAD.PRG with the hook appended at HOOK_BASE."""
    if md5(stock) != EXE_MD5:
        raise SystemExit("1STREAD.PRG is not the T-1206H one this patch was written for")
    pad = HOOK_BASE - EXE_BASE - len(stock)
    if sym["_hook_start"] != HOOK_BASE or sym["_hook_end"] > HOOK_MAX or len(hook) != sym["_hook_end"] - HOOK_BASE \
            or not 0 <= pad < 8:
        raise SystemExit("hook.bin is not linked for %08X..%08X" % (HOOK_BASE, HOOK_MAX))
    return stock + bytes(pad) + hook


def backup(stock, sym):
    """BACKUP.Z with the online save name and every literal of the BIOS's BUP table and BUP_Init on the hook's."""
    if md5(stock) != BACKUP_MD5:
        raise SystemExit("BACKUP.Z is not the T-1206H one this patch was written for")
    b = bytearray(stock)
    for v, want in ((0x06000354, BUP_TBL_LITS), (0x06000358, BUP_INIT_LITS)):
        found = tuple(BACKUP_BASE + o for o in range(0, len(b) - 3, 2) if u32(b, o) == v)
        if found != want:
            raise SystemExit("BACKUP.Z names %08X at %s" % (v, [hex(x) for x in found]))
    onlinesave.rename(b, SAVE_NAME_AT - BACKUP_BASE, RETAIL_SAVE, ONLINE_SAVE)
    edits = [(a - BACKUP_BASE, struct.pack(">I", 0x06000354), struct.pack(">I", sym["_hook_bup_tbl"]))
             for a in BUP_TBL_LITS]
    edits += [(a - BACKUP_BASE, struct.pack(">I", 0x06000358), struct.pack(">I", sym["_hook_bup_init_ptr"]))
              for a in BUP_INIT_LITS]
    readers = [BACKUP_BASE + o for o in range(0, len(b) - 1, 2) if b[o] >> 4 == 0xD and
               ((BACKUP_BASE + o) & ~3) + 4 + b[o + 1] * 4 == FRESH_LIT]
    if readers != [0x060702B6]:
        raise SystemExit("BACKUP.Z reads %08X at %s" % (FRESH_LIT, [hex(x) for x in readers]))
    edits.append((FRESH_LIT - BACKUP_BASE, struct.pack(">I", FRESH_NEXT), struct.pack(">I", sym["_hook_fresh"])))
    onlinesave.poke(b, edits)
    return bytes(b)


def main():
    a = parse_args(HERE / "build" / "hook.bin", "SBSFA", "the stock boot and layout with SFAIP.BIN as the system IP, "
                   "the grown 1STREAD.PRG and the patched BACKUP.Z: an offline probe disc, never a release disc")
    disc = Disc(a.cue)
    check_source(md5(disc.t1.data))
    stock = disc.entries()
    if stock[0][1] != EXE or [r[1] for r in stock if r[4]] != [SUBDIR]:
        raise SystemExit("the retail root is not the one with %s first and %s/ its one directory" % (EXE, SUBDIR))
    if any(r[4] for r in disc.entries(SUBDIR)):
        raise SystemExit("%s/ holds a directory" % SUBDIR)
    if any(r[2] + sectors(r[3]) > disc.old_end for r in stock + disc.entries(SUBDIR)):
        raise SystemExit("a record lies past Track 01")

    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    sysip = disc.ip(16 * USER)
    ip = sfaip(sysip, sym)
    erec, stock_exe = disc.file(EXE)
    if len(stock_exe) != EXE_SIZE:
        raise SystemExit("1STREAD.PRG is %d bytes, not %d" % (len(stock_exe), EXE_SIZE))
    grown = exe(stock_exe, hook, sym)
    brec, stock_bk = disc.file(BACKUP)
    bk = backup(stock_bk, sym)
    rewrite_file(disc.t1, brec, bk)
    disc.cut(runout=2)
    exe_lba = disc.append(grown)
    disc.set_extent(erec, exe_lba, len(grown))

    if a.plain:
        disc.close()
        disc.write_ip(ip)
        disc.write(a.outdir, a.name)
        print("plain        1STREAD.PRG %d bytes at sector %d, hook %d bytes at %08X, jmp -> %08X" % (
            len(grown), exe_lba, len(hook), HOOK_BASE, sym["_hook_boot"]))
        print("track01      md5 %s" % md5(disc.t1.data))
        return

    disc.write_ip(system_ip(sysip))
    blobs = front.blobs(a)
    # `0` first (the BIOS boots the root's first file), then SFA/ (FLD_KNL's directory) and the other online-disc entries,
    # in the root's first sector (the LOADER finds XBAND/ there), then the retail records in their stock order.
    disc.lay_out(blobs, GAME_DIR, INFO_DIR, IP_NAME, ip, GAME_ID, TITLE,
                 order=lambda ours, stock: ["0", GAME_DIR] + [n for n in ours if n != GAME_DIR] + stock)
    if len(disc.names()) + 2 > GFS_DIR_MAX:
        raise SystemExit("the root has %d records, the game's GFS table %d" % (len(disc.names()) + 2, GFS_DIR_MAX))
    cue = disc.write(a.outdir, a.name)
    check = finish(a, cue, blobs, IP_NAME, ip, GAME_DIR, EXE)
    for folder in (None, GAME_DIR):
        for r in stock:
            want = (exe_lba, len(grown)) if r[1] == EXE else r[2:4]
            assert check.record(r[1], folder)[2:4] == want, "verify failed (%s)" % r[1]
        assert check.file(EXE, folder)[1] == grown, "verify failed (1STREAD.PRG)"
        assert check.file(BACKUP, folder)[1] == bk, "verify failed (BACKUP.Z)"
    print("SFAIP.BIN    the retail IP grown to %X, mailbox %08X, jmp %08X -> %08X" % (
        IP_FILE, MAILBOX, GAME_ENTRY, sym["_hook_boot"]))
    print("1STREAD.PRG  hook %d bytes at %08X (to %08X); BACKUP.Z save %s" % (
        len(hook), HOOK_BASE, sym["_hook_end"], ONLINE_SAVE.decode()))
    print("layout       root at %d (%d sectors), %d new sectors from %d, track %d -> %d sectors (+%d)" % (
        disc.root[0], disc.root[1] // USER, disc.end - disc.last, disc.last, disc.old_end, disc.sectors(), disc.delta))
    print("wrote        %s" % cue)
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
