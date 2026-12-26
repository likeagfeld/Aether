#!/usr/bin/env python3
"""Build NiGHTS into Dreams (USA) as an online disc with the lockstep hook (2 players).

  mknights.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBNIGHT] [--plain]

0NIGHTS, the resident program, is changed in place (LITS, CODE) and grows by the hook. The game's IP jumps through hook_boot at
its end: NITSIP.BIN on the online disc, whose root lists the retail files too, as the game finds them there. The saves have
names of their own (SAVES). What is new lies where the disc had big pictures for a PC (ROOM), so that nothing else moves:
track 2, the movies, is data with its own addresses. --plain: the stock layout with the game's own IP (rig probes). Never writes to SRC."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
import onlinesave  # noqa: E402
from disclayout import (IP_FIRST_READ, LOADER_ADDR, USER, Disc, finish, md5, parse_args, patch_lits, print_lits,  # noqa: E402
                        put32, sectors, symbols, u32, write_at)

T1_MD5 = "fed63f3007dfb6c1777a5e52dcb1fc4a"
EXE_BASE, EXE_SIZE, HOOK_BASE = 0x06004000, 447868, 0x06071580
GAME_FILE, GAME_DIR, INFO_DIR, IP_FILE = "0NIGHTS", "NIGHTS", "NITSINFO", "NITSIP.BIN"
GAME_ID, TITLE = 0x004E4954, "NIGHTS INTO DREAMS"
SAVES = ((0x06051260, b"NIGHTS___01", b"NIGHTS_ON01"), (0x0605126C, b"NIGHTS___02", b"NIGHTS_ON02"))
IP_SIZE, IP_JUMP_LIT = 0x2000, 0xFB8
BUP_TBL = (0x06005738, 0x06005978, 0x06005A84, 0x06005B9C, 0x06005D90, 0x06005E1C)
LITS = tuple((a, 0x06000354, "_hook_bup_tbl") for a in BUP_TBL) + (
    (0x06005618, 0x06000358, "_hook_bup_init_ptr"), (0x060049E4, 0x06006304, "_hook_pads"),
    (0x06004C30, 0x06000344, "_hook_mask_ptr"), (0x0601F0CC, 0x0601F124, "_hook_second"),
    (0x0604D3E8, 0x0604A8EC, "_hook_fresh"), (0x060506AC, 0x060B9800, "_hook_movie"),
    (0x0602F1F4, 0x060045BC, "_hook_dma"), (0x060047E4, 0x0600D1F8, "_hook_list"), (0x06004D50, 0x0600D1F8, "_hook_list"))
PICTURE, PICTURE_STOCK = 0x06004F24, bytes.fromhex("4f22d415c46e20088b00d414")
JUMP = bytes.fromhex("d001402b00090009")        # mov.l @(4,pc),r0; jmp @r0; nop; nop; .long
# The files are unpacked from two sectors at 0x06003000, not four at 0x06002000: Aether's code and the session's save are there
CODE = ((0x06006F12, "e204", "e202"), (0x06006F98, "2000", "1000"), (0x06006FC4, "06002000", "06003000"),
        (0x06010F44, "06002000", "06063500"), (0x06006D4E, "e504", "e502"), (0x06006D7C, "7003", "7001"),
        (0x06006D80, "4021", "0009"), (0x06006D8A, "e004", "e002"), (0x06006E14, "e004", "e002"), (0x06006E9E, "1800", "0800"))

ROOM = "EXTRA/16M"      # eight files, one after the other


class InRoom(Disc):
    """A disc whose new sectors take the place of a folder's files; the folder stays, empty."""

    def cut(self):
        recs = sorted(self.entries(ROOM), key=lambda r: r[2])
        self.last = self.end = recs[0][2]
        self.room_end = recs[-1][2] + sectors(recs[-1][3])
        if any(a[2] + sectors(a[3]) != b[2] for a, b in zip(recs, recs[1:])):
            raise SystemExit("%s's files do not follow one another" % ROOM)
        lba = self.dir(ROOM)[0]
        head = bytes(self.t1.user(lba))
        n = head[0] + head[head[0]]     # its first two records name the folder itself and the one above
        write_at(self.t1, lba, head[:n])
        write_at(self.t1, self.end, bytes((self.room_end - self.end) * USER))

    def append(self, data):
        lba, self.end = self.end, self.end + sectors(len(data))
        if self.end > self.room_end:
            raise SystemExit("the new files do not fit in %s's place" % ROOM)
        write_at(self.t1, lba, data or bytes(1))
        return lba

    def close(self):
        self.delta = self.moved = 0


def main():
    a = parse_args(HERE / "build" / "hook.bin", "SBNIGHT", "0NIGHTS first, the game's IP")
    disc = InRoom(a.cue)
    if md5(disc.t1.data) != T1_MD5:
        raise SystemExit("Track 01 is not the USA one (with 3D Control Pad) this patch was written for")
    disc.check_ecc(16)
    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    rec, exe = disc.file(GAME_FILE)
    if len(exe) != EXE_SIZE or len(hook) != sym["_hook_end"] - HOOK_BASE or sym["_hook_start"] != HOOK_BASE:
        raise SystemExit("0NIGHTS or the hook is not the size expected")
    patch_lits(exe, EXE_BASE, LITS, sym)
    onlinesave.poke(exe, [(at - EXE_BASE, bytes.fromhex(was), bytes.fromhex(new)) for at, was, new in CODE])
    at = PICTURE - EXE_BASE
    if exe[at:at + 12] != PICTURE_STOCK:
        raise SystemExit("%08X is not the stock code" % PICTURE)
    exe[at:at + 12] = JUMP + sym["_hook_picture"].to_bytes(4, "big")
    for at, retail, online in SAVES:
        onlinesave.rename(exe, at - EXE_BASE, retail, online)
    exe = exe.ljust(HOOK_BASE - EXE_BASE, b"\0") + hook
    sysip = disc.ip(IP_SIZE)
    if u32(sysip, IP_JUMP_LIT) != EXE_BASE or u32(sysip, IP_FIRST_READ) != EXE_BASE:
        raise SystemExit("the IP's first read or jump is not where this patch was written for")
    ip = bytearray(sysip)
    put32(ip, IP_JUMP_LIT, sym["_hook_boot"])
    stock = disc.names()
    disc.cut()
    disc.set_extent(rec, disc.append(exe), len(exe))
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
        assert check.names()[-len(stock):] == stock and check.file(GAME_FILE)[1] == exe, "verify failed (the root)"
    print_lits(GAME_FILE, LITS, sym)
    print("wrote        %s" % cue)
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
