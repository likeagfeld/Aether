#!/usr/bin/env python3
"""Build Death Tank Zwei (DUKE/BONUS.BIN on Duke Nukem 3D (USA)) as its own online disc, with the lockstep hook.

  mkdt.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBTANK] [--plain] [--no-hook]

A new, small Track 01 (ISO9660) holds only Death Tank: root `0` = LOADER.BIN (the IP's first read and its jsr
literal 0xE28 now 0x00280000), FLD_KNL.BIN, TANKIP.BIN (Duke's IP, 0x2000 bytes, first read 0x06004000, the hook in
its tail and its jsr through hook_boot), XBMAP.BIN, TANKINFO/{GAMEINFO.BIN, XBLIBNET.BIN}, XBAND/{XBAND.BIN,
DRAMDB.BIN, XBAND.DAT} and TANK/{BONUS.BIN, BONUS.DAT, BONUS2.DAT} (BONUS.BIN first: FLD_KNL loads the game
directory's first file; the game's GFS reads the boot directory). Duke and its unlock are not on the disc; the audio
tracks stay (a round starts only once track 21 plays). mkdisc.py --mailbox 06003FFC then puts the switchboard in
XBAND.BIN. --plain: the system IP is TANKIP.BIN and the root holds the game's three files (a stock-like boot for
one-console probes); --no-hook: TANKIP.BIN enters the game directly. Never writes to SRC.
"""

import argparse
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
import front  # noqa: E402
import onlinesave  # noqa: E402
from disclayout import (IP_FIRST_READ, LOADER_ADDR, SECTOR, USER, Disc, boot_info, both, dir_record,  # noqa: E402
                        finish, iso_key, md5, pack_dir, patch_lits, path_tables, print_lits, put32, symbols, u32,
                        write_at)

IP_BASE = 0x06002000
IP_SIZE = 0x2000
MAILBOX = 0x06003FF8
HOOK_BASE = 0x06002E40
GAME_BASE = 0x06004000
IP_JUMP_LIT = 0xE28               # the IP's code ends `jmp` through this literal (the first read's address)
IP_SIZE_FIELD = 0xE0
GAME_DIR, INFO_DIR, IP_FILE = "TANK", "TANKINFO", "TANKIP.BIN"
GAME_ID = 0x0044540A
TITLE = "DEATH TANK ZWEI"
FILES_MD5 = {"BONUS.BIN": "bc10816032c43dc65f393bfa45c6ceac", "BONUS.DAT": "8f3948a1a539fdbd2c5274d1cf8bbd5b",
             "BONUS2.DAT": "d86b64d8cfb783999026cec13b994146"}
DUKEIP_MD5 = "eb188d9c33d31116fe7d2fcf57c9530b"
GAME_FILES = ("BONUS.BIN", "BONUS.DAT", "BONUS2.DAT")
SAVE_NAME, RETAIL_SAVE = b"DEATHTNK_ON", b"_DEATHTANK_"   # mkdisc.py --save DEATHTNK_ON:060FE000:C80
SAVE_NAME_AT = 0x06018AC0         # the one name string: the save writer's and the boot's Read and Delete
LITS = (                          # (literal, stock value, hook symbol)
    (0x06004368, 0x06004020, "_hook_vbo"),           # the vblank-out's call of the pad read
    (0x06004174, 0x06026910, "_hook_getper"),        # the pad read's SBL per-get
    (0x0600C6F4, 0x06018DFC, "_hook_title"),         # main's call of the title, after the boot's loads
    (0x060191B4, 0x060175F8, "_hook_title_cd"),      # the title's CD status read
    (0x06018BA0, 0x06000354, "_hook_bup_tbl"),       # the BIOS backup RAM table, in the save module
    (0x06018D10, 0x06000354, "_hook_bup_tbl"),
    (0x06018D04, 0x06000358, "_hook_bup_init_ptr"),  # BUP_Init
    (0x06018DA0, 0x06000358, "_hook_bup_init_ptr"),
)
WAIT = 0x06025DD0                 # the frame wait: its first 12 bytes become mov.l @(4,pc),r0; jmp @r0; nop; nop; .long
WAIT_STOCK = bytes.fromhex("2fe6d10961122118" "8d0a6ef3")


def lay_out(disc, tip, game, blobs):
    """A disc of its own from sector 18 on, none of the retail files kept: the path tables, a one-sector root (LOADER.BIN
    finds XBAND/ only in the root's first sector), the folders, then the files; the game's alone in the root with no
    blobs (--plain)."""
    t1, date = disc.t1, disc.date
    t1.data, disc.end = t1.data[:18 * SECTOR], 18
    lpt, mpt, root = disc.append(b""), disc.append(b""), disc.append(b"")

    def files(named):
        return {n: dir_record(n, disc.append(d), len(d), False, date) for n, d in named}
    if blobs:
        folders = {n: disc.append(b"") for n in (GAME_DIR, INFO_DIR, "XBAND")}
        xbmap, info = boot_info(blobs, GAME_DIR, INFO_DIR, IP_FILE, GAME_ID, TITLE)
        ours = files([("0", blobs["LOADER.BIN"]), (IP_FILE, tip), ("XBMAP.BIN", xbmap)])
        # own_tree drops these four: one empty sector for all keeps the game's files where they were with a 1-sector `0`
        spare = disc.append(b"")
        drop = {n: dir_record(n, spare, 1, False, date) for n in ("FLD_KNL.BIN", "XBLIBNET.BIN", "DRAMDB.BIN", "XBAND.DAT")}
        ours["FLD_KNL.BIN"] = drop["FLD_KNL.BIN"]
        holds = {INFO_DIR: dict(files([("GAMEINFO.BIN", info)]), **{"XBLIBNET.BIN": drop["XBLIBNET.BIN"]}),
                 "XBAND": dict({"DRAMDB.BIN": drop["DRAMDB.BIN"]}, **files([("XBAND.BIN", blobs["XBAND.BIN"])]),
                               **{"XBAND.DAT": drop["XBAND.DAT"]}),
                 GAME_DIR: files([(n, game[n]) for n in GAME_FILES])}
        for n, lba in folders.items():
            ours[n] = dir_record(n, lba, USER, True, date)
            write_at(t1, lba, pack_dir(lba, USER, root, USER, list(holds[n].values()), date))
        raws = [ours["0"]] + [ours[n] for n in sorted((n for n in ours if n != "0"), key=iso_key)]
    else:
        raws = list(files([(n, game[n]) for n in GAME_FILES]).values())
    write_at(t1, root, pack_dir(root, USER, root, USER, raws, date))
    disc.root = root, USER
    disc.close()
    pvd = bytearray(t1.user(16))
    pvd[132:156] = both(USER) + struct.pack("<II", lpt, 0) + struct.pack(">II", mpt, 0)
    pvd[156:190] = dir_record("\x00", root, USER, True, date)
    t1.write_user(16, bytes(pvd))
    path_tables(t1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cue")
    ap.add_argument("outdir")
    ap.add_argument("--hook", default=str(HERE / "build" / "hook.bin"))
    ap.add_argument("--name", default="SBTANK")
    front.args(ap)
    ap.add_argument("--plain", action="store_true", help="the game boots from the system IP, no XBAND layout")
    ap.add_argument("--no-hook", action="store_true", help="the IP enters the game directly (no hook)")
    a = ap.parse_args()

    disc = Disc(a.cue)
    game = {}
    for n in GAME_FILES:
        game[n] = disc.file(n, "DUKE")[1]
        if md5(game[n]) != FILES_MD5[n]:
            raise SystemExit("DUKE/%s is not the Duke Nukem 3D (USA) V1.018 one this patch was written for" % n)
    dukeip = disc.file("DUKEIP.BIN")[1]
    if md5(dukeip) != DUKEIP_MD5:
        raise SystemExit("DUKEIP.BIN is not the one this patch was written for")
    disc.check_ecc(16)

    tip = dukeip + bytes(IP_SIZE - len(dukeip))
    if u32(tip, IP_FIRST_READ) != 0x0600A300 or u32(tip, IP_JUMP_LIT) != 0x0600A300:
        raise SystemExit("DUKEIP.BIN's first read / jmp literal are not the ones this patch was written for")
    put32(tip, IP_FIRST_READ, GAME_BASE)
    put32(tip, IP_JUMP_LIT, GAME_BASE)
    put32(tip, IP_SIZE_FIELD, IP_SIZE)
    bonus = game["BONUS.BIN"]
    onlinesave.rename(bonus, SAVE_NAME_AT - GAME_BASE, RETAIL_SAVE, SAVE_NAME)
    hook = sym = None
    if not a.no_hook:
        hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
        if sym["_hook_boot"] < HOOK_BASE or sym["_hook_end"] > MAILBOX or sym["_bss_end"] > IP_BASE + 0xC00:
            raise SystemExit("hook does not sit in the IP tail (%08X-%08X)" % (HOOK_BASE, sym["_hook_end"]))
        tip[HOOK_BASE - IP_BASE:HOOK_BASE - IP_BASE + len(hook)] = hook
        put32(tip, IP_JUMP_LIT, sym["_hook_boot"])
        patch_lits(bonus, GAME_BASE, LITS, sym, "BONUS.BIN literal %08X does not hold %08X")
        off = WAIT - GAME_BASE
        if bytes(bonus[off:off + 12]) != WAIT_STOCK:
            raise SystemExit("the frame wait at %08X is not the stock one" % WAIT)
        bonus[off:off + 12] = bytes.fromhex("d001402b00090009") + struct.pack(">I", sym["_hook_wait"])
    sysip = disc.ip(16 * USER)
    if a.plain:
        sysip[:IP_SIZE] = tip
    else:
        put32(sysip, IP_FIRST_READ, LOADER_ADDR)
        put32(sysip, IP_JUMP_LIT, LOADER_ADDR)
    disc.write_ip(sysip)

    blobs = None if a.plain else front.blobs(a)
    lay_out(disc, tip, game, blobs)
    cue = disc.write(a.outdir, a.name)
    if a.plain:
        check = Disc(cue)
        assert check.file(check.first())[1] == bonus, "verify failed (BONUS.BIN first)"
    else:
        finish(a, cue, blobs, IP_FILE, tip, GAME_DIR, "BONUS.BIN")
    if hook:
        print("TANKIP.BIN   hook %d bytes at %08X (to %08X), mailbox %08X, jmp %08X -> %08X" % (
            len(hook), HOOK_BASE, sym["_hook_end"], MAILBOX, GAME_BASE, sym["_hook_boot"]))
        print_lits("BONUS.BIN", LITS, sym)
        print("BONUS.BIN    frame wait %08X -> %08X" % (WAIT, sym["_hook_wait"]))
    print("save         %s (retail %s)" % (SAVE_NAME.decode(), RETAIL_SAVE.decode()))
    print("layout       %s, %d sectors" % ("plain" if a.plain else "online", disc.sectors()))
    print("wrote        %s" % cue)
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
