#!/usr/bin/env python3
"""Build a copy of Blast Chamber (USA) laid out as an online disc, with the lockstep hook.

  mkbc.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBBLAST] [--lib DIR] [--plain]

mkfm.py's layout on the retail Track 01: a new root, appended, holds `0` = LOADER.BIN
(the IP's first read and its jsr literal now 0x00280000), BC/, BCINFO/{GAMEINFO.BIN, XBLIBNET.BIN}, BCIP.BIN (the game's IP, 0x2000 bytes,
the hook in its tail and its jsr to the game through hook_boot), FLD_KNL.BIN, XBAND/{XBAND.BIN, DRAMDB.BIN, XBAND.DAT},
XBMAP.BIN, then the game's own records as they were (their extents and subdirectories untouched); the old root's
sector is BC/ (1STPROG.BIN first: FLD_KNL loads the game directory's first file). 1STPROG.BIN and 2NDPROG.BIN have
their literals pointed at the hook. mkdisc.py --mailbox 06003FFC then puts the switchboard in XBAND.BIN.
--plain keeps the stock boot (the system IP is BCIP.BIN and runs the game itself): a disc for single-console probes.
Never writes to SRC.
"""

import argparse
import hashlib
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "tools"))
sys.path.insert(0, str(HERE.parent / "bomberman"))
sys.path.insert(0, str(HERE.parent / "guardian-heroes"))
from mkdisc import SECTOR, USER, Track, find, link_or_copy, mode1_sector, parse_cue, records  # noqa: E402
from mkbomb import rewrite_file, symbols  # noqa: E402
from mkgh import LIB, LIB_MD5, dir_record, iso_key, path_table  # noqa: E402

IP_BASE = 0x06002000
IP_SIZE = 0x2000                  # BCIP.BIN; the retail header says 0x1800 (the IP's code ends at 0x060033FB)
IP_SIZE_FIELD = 0xE0
IP_FIRST_READ = 0xF0
IP_JSR_LIT = 0xFE0                # the IP's last jsr, to the game's entry
IP_MD5 = "c765bda2f58f19c36fd4dd377de490ed"
HOOK_BASE = 0x06003480            # after the IP's own variables (to 0x0600345F)
TEXT2_BASE = 0x06002D50           # .text2's home, the IP's dead code: it rides past 1STPROG.BIN's 340704 bytes
BSS_MAX = 0x06002800              # Aether's in-game-reset stub (to 0x06002D47)
MAILBOX = 0x06003FF8
GAME_ENTRY = 0x060101D8
GAME_BASE = 0x06004000
SECOND_BASE = 0x00200100          # 2NDPROG.BIN, loaded by the game's boot
LOADER_ADDR = 0x00280000
POSTGAP = 150
GAME_DIR, INFO_DIR, IP_NAME = "BC", "BCINFO", "BCIP.BIN"
GAME_ID = 0x00424301
GFS_DIR_MAX = 40                  # the game's root directory table (0x06058118 -> 0x060649C0): records it sees
TITLE = "BLAST CHAMBER"
FILES_MD5 = {"1STPROG.BIN": "4e4ba360019e017f29ee4bc3ba801e21", "2NDPROG.BIN": "ed0cbea6218f38306854118f0aff82ba"}
LITS = (                          # (file, literal, stock value, hook symbol)
    ("1STPROG.BIN", 0x06014C64, 0x0600D88A, "_hook_synch"),     # the match frame's slSynch
    ("2NDPROG.BIN", 0x0020EFB8, 0x0600D88A, "_hook_synch"),     # the menu frame wrapper's slSynch
    ("1STPROG.BIN", 0x06012250, 0x06012258, "_hook_vbl"),       # slIntFunction's callback
    ("1STPROG.BIN", 0x06014C80, 0x060122AC, "_hook_limit_play"),  # the match frame wait
    ("2NDPROG.BIN", 0x0020AE18, 0x0020AC2C, "_hook_limit_menu"),  # the menus' frame wait
    ("2NDPROG.BIN", 0x0020AB0C, 0x0020A87C, "_hook_poll_a"),    # movies 0-2's pad poll
    ("2NDPROG.BIN", 0x0020AB1C, 0x0020A7E0, "_hook_poll_b"),    # movies 3-9's pad poll
    ("2NDPROG.BIN", 0x0020AB34, 0x06035814, "_hook_movie"),     # the movie dispatcher's call of the movie program
    ("2NDPROG.BIN", 0x00217AD0, 0x06040D0A, "_hook_vwait"),     # the score screens' frame loops
    ("2NDPROG.BIN", 0x00217C40, 0x06040D0A, "_hook_vwait"),
    ("1STPROG.BIN", 0x060231E0, 0x06025856, "_hook_pause_pad"),  # the pause menu's loops' pad read
    ("2NDPROG.BIN", 0x002105B0, 0x0020B0A4, "_hook_release"),   # the frameless wait for every button up
    ("2NDPROG.BIN", 0x002113F4, 0x0020B0A4, "_hook_release"),
    ("2NDPROG.BIN", 0x0021362C, 0x0020B0A4, "_hook_release"),
    ("2NDPROG.BIN", 0x00218708, 0x0020B0A4, "_hook_release"),
    ("1STPROG.BIN", 0x06011BAC, 0x06000358, "_hook_bup_init_ptr"),  # BUP_Init
    ("1STPROG.BIN", 0x0601937C, 0x0600026C, "_hook_reset_ptr"),  # every player's A+B+C+Start; the quit flag
    ("1STPROG.BIN", 0x060122A0, 0x0600026C, "_hook_reset_ptr"),  # the vblank callback's lid check
    ("2NDPROG.BIN", 0x0020A920, 0x0600026C, "_hook_reset_ptr"),  # the menus' A+B+C+Start
    ("2NDPROG.BIN", 0x00210088, 0x0600026C, "_hook_reset_ptr"),
) + tuple((("1STPROG.BIN" if lit >= GAME_BASE else "2NDPROG.BIN"), lit, 0x0600026C, "_hook_reset_ptr") for lit in (
    # the game's other exits through SYS_EXECDMP: load and file errors, the menus' quit entries, A+B+C+Start's save
    0x060302C8, 0x06035AD4, 0x06035B6C, 0x06035D2C, 0x0603D530, 0x0603D910, 0x0603E928,
    0x00206884, 0x002150AC, 0x00215184, 0x002152D4, 0x002153CC, 0x002154FC)) + tuple(("1STPROG.BIN", lit, 0x06000354, "_hook_bup_tbl") for lit in (   # the BIOS backup RAM table
    0x06010884, 0x060109F8, 0x06010AC4, 0x06010B0C, 0x060118E4, 0x060119E4, 0x06011A5C, 0x06011ACC))
BASES = {"1STPROG.BIN": GAME_BASE, "2NDPROG.BIN": SECOND_BASE}
SAVE_NAME, RETAIL_SAVE = b"BLASTCH_ON", b"BLASTCHAMBR"    # mkdisc.py --save BLASTCH_ON:060FE000:390
SAVE_NAME_AT = 0x06054278         # the one name string: every Read, Write and Dir copies it


def write_out(t1, src_cue, files, out, t1_name, name):
    (out / t1_name).write_bytes(t1.data)
    for f in files[1:]:
        if not (out / f).exists():
            link_or_copy(src_cue.parent / f, out / f)
    (out / ("%s.cue" % name)).write_text(src_cue.read_text().replace('"%s"' % files[0], '"%s"' % t1_name, 1))
    print("wrote        %s" % (out / ("%s.cue" % name)))


def pack(self_lba, size, parent_lba, parent_size, recs_raw, date):
    out = bytearray()
    for r in [dir_record("\x00", self_lba, size, True, date), dir_record("\x01", parent_lba, parent_size, True, date)] + \
            recs_raw:
        if len(out) % USER + len(r) > USER:
            out += bytes(-len(out) % USER)
        out += r
    if len(out) > size:
        raise SystemExit("directory needs %d bytes, has %d" % (len(out), size))
    return bytes(out) + bytes(size - len(out))


def new_path_table(t1, pvd, root_new, added):
    """The stock path table's directories (their extents untouched), the new root first and the added directories
    beside the stock top level; parents renumbered, every level in ISO order (parent, then name)."""
    raw = t1.user(struct.unpack("<I", pvd[140:144])[0])[:struct.unpack("<I", pvd[132:136])[0]]
    old, i = [], 0
    while i < len(raw):
        n = raw[i]
        lba, parent = struct.unpack("<IH", raw[i + 2:i + 8])
        old.append((raw[i + 8:i + 8 + n].decode(), lba, parent))
        i += 8 + n + (n & 1)
    level = {1: 0}
    for k, (_, _, parent) in enumerate(old[1:], 2):
        level[k] = level[parent] + 1
    by_lba = {lba: k for k, (_, lba, _) in enumerate(old, 1)}
    out, num = [("\x00", root_new, 1)], {1: 1}
    rows = [(1, name, lba, None) for name, lba in added] + \
        [(level[k], name, lba, parent) for k, (name, lba, parent) in enumerate(old, 1) if k > 1]
    for depth in range(1, max(r[0] for r in rows) + 1):
        here = [(num[p] if p else 1, name, lba) for d, name, lba, p in rows if d == depth]
        for parent, name, lba in sorted(here, key=lambda e: (e[0], e[1])):
            out.append((name, lba, parent))
            if lba in by_lba:
                num[by_lba[lba]] = len(out)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cue")
    ap.add_argument("outdir")
    ap.add_argument("--hook", default=str(HERE / "build" / "hook.bin"))
    ap.add_argument("--name", default="SBBLAST")
    ap.add_argument("--lib", default=str(LIB), help="directory of the boot files (LOADER.BIN, FLD_KNL.BIN, ...)")
    ap.add_argument("--plain", action="store_true", help="stock boot with the hook, no online-disc layout")
    a = ap.parse_args()

    src_cue = Path(a.cue).resolve()
    files = parse_cue(src_cue)
    t1 = Track(src_cue.parent / files[0])
    pvd = bytearray(t1.user(16))
    root_lba, root_size = struct.unpack("<I", pvd[158:162])[0], struct.unpack("<I", pvd[166:170])[0]
    date = bytes(t1.user(root_lba)[18:25])
    recs = [r for r in records(t1, root_lba, root_size) if r[1] not in (".", "..")]
    if recs[0][1] != "1STPROG.BIN":
        raise SystemExit("1STPROG.BIN is not the root's first file")
    if mode1_sector(recs[0][2], t1.user(recs[0][2])) != bytes(t1.data[recs[0][2] * SECTOR:(recs[0][2] + 1) * SECTOR]):
        raise SystemExit("EDC/ECC rebuild does not reproduce the original sector; refusing")

    sysip = bytearray(b"".join(t1.user(n) for n in range(IP_SIZE // USER)))
    if hashlib.md5(b"".join(t1.user(n) for n in range(16))).hexdigest() != IP_MD5:
        raise SystemExit("the IP is not the T-13003H V1.000 one this patch was written for")
    if struct.unpack(">I", sysip[IP_FIRST_READ:IP_FIRST_READ + 4])[0] != GAME_BASE or \
            struct.unpack(">I", sysip[IP_JSR_LIT:IP_JSR_LIT + 4])[0] != GAME_ENTRY:
        raise SystemExit("IP first read / jsr literal are not the retail ones")
    if any(sysip[HOOK_BASE - IP_BASE:]):
        raise SystemExit("IP tail is not empty")
    hook = Path(a.hook).read_bytes()
    sym = symbols(Path(a.hook).with_suffix(".sym"))
    if sym["_hook_synch"] != HOOK_BASE or sym["_hook_end"] > MAILBOX or sym["_bss_end"] > BSS_MAX or \
            sym["_text2"] != TEXT2_BASE:
        raise SystemExit("hook does not sit in the IP tail (%08X-%08X)" % (HOOK_BASE, sym["_hook_end"]))
    tail, text2 = hook[:sym["_hook_end"] - HOOK_BASE], hook[sym["_hook_end"] - HOOK_BASE:]
    if len(text2) != sym["_text2_end"] - sym["_text2"]:
        raise SystemExit("hook.bin is not the tail then .text2")
    bcip = bytearray(sysip)
    bcip[HOOK_BASE - IP_BASE:HOOK_BASE - IP_BASE + len(tail)] = tail
    bcip[IP_JSR_LIT:IP_JSR_LIT + 4] = struct.pack(">I", sym["_hook_boot"])
    bcip[IP_SIZE_FIELD:IP_SIZE_FIELD + 4] = struct.pack(">I", IP_SIZE)
    if a.plain:
        sysip[:] = bcip
    else:                           # the BIOS loads LOADER.BIN, and the IP's own jsr enters it (not the game)
        for off in (IP_FIRST_READ, IP_JSR_LIT):
            sysip[off:off + 4] = struct.pack(">I", LOADER_ADDR)
    for n in range(IP_SIZE // USER):
        t1.write_user(n, bytes(sysip[n * USER:(n + 1) * USER]))

    progs = {}
    for name in BASES:
        rec = find(t1, root_lba, root_size, name)
        progs[name] = (rec, bytearray(t1.extent(*rec[2:4])))
        if hashlib.md5(progs[name][1]).hexdigest() != FILES_MD5[name]:
            raise SystemExit("%s is not the V1.000 one this patch was written for" % name)
    for name, lit, old, target in LITS:
        data = progs[name][1]
        off = lit - BASES[name]
        if struct.unpack(">I", data[off:off + 4])[0] != old:
            raise SystemExit("%s literal %08X is not %08X" % (name, lit, old))
        data[off:off + 4] = struct.pack(">I", sym[target])
    sys.path.insert(0, str(HERE.parent / "common"))
    import onlinesave
    onlinesave.rename(progs["1STPROG.BIN"][1], SAVE_NAME_AT - GAME_BASE, RETAIL_SAVE, SAVE_NAME)
    progs["1STPROG.BIN"][1].extend(text2)
    for name, (rec, data) in progs.items():
        rewrite_file(t1, rec, bytes(data))

    out = Path(a.outdir)
    out.mkdir(parents=True, exist_ok=True)
    t1_name = "%s (Track 01).bin" % a.name
    if a.plain:
        write_out(t1, src_cue, files, out, t1_name, a.name)
        print("plain        hook %d + %d bytes at %08X / %08X, jsr -> %08X" % (len(tail), len(text2), HOOK_BASE,
                                                                             TEXT2_BASE, sym["_hook_boot"]))
        print("track01      md5 %s" % hashlib.md5(t1.data).hexdigest())
        return

    lib = Path(a.lib)
    blobs = {}
    for f in ("LOADER.BIN", "FLD_KNL.BIN", "XBLIBUS.BIN", "XBAND.BIN", "DRAMDB.BIN", "XBAND.DAT", "GAMEINFO.BIN",
              "XBMAP.BIN"):
        blobs[f] = (lib / f).read_bytes()
        if f in LIB_MD5 and hashlib.md5(blobs[f]).hexdigest() != LIB_MD5[f]:
            raise SystemExit("%s is not the boot file %s this was tested with" % (lib / f, f))
    xbmap = bytearray(68)
    xbmap[0:4] = blobs["XBMAP.BIN"][0:4]
    for k, s in enumerate((GAME_DIR, INFO_DIR, "GAMEINFO.BIN")):
        xbmap[4 + 16 * k:4 + 16 * k + len(s)] = s.encode()
    info = bytearray(blobs["GAMEINFO.BIN"])
    info[0:4] = struct.pack(">I", GAME_ID)
    info[8:72] = TITLE.encode().ljust(64, b"\x00")
    info[0x48:0xC8] = bytes(0x80)
    for off, s in ((0xC8, IP_NAME), (0xD8, "XBLIBNET.BIN"), (0xE8, "XBLIBNET.BIN")):
        info[off:off + 16] = s.encode().ljust(16, b"\x00")

    def walk_end(lba, size):
        end = 0
        for r in records(t1, lba, size):
            if r[1] in (".", ".."):
                continue
            end = max(end, r[2] + max(1, -(-r[3] // USER)))
            if r[4]:
                end = max(end, walk_end(r[2], r[3]))
        return end

    last = walk_end(root_lba, root_size)
    old_end = len(t1.data) // SECTOR
    if any(any(t1.user(n)) for n in range(last, old_end)):
        raise SystemExit("sectors after the last file are not empty")
    nxt = [last]
    content = {}

    def alloc(nbytes):
        lba = nxt[0]
        nxt[0] += max(1, -(-nbytes // USER))
        return lba

    files_root = [("0", blobs["LOADER.BIN"]), ("FLD_KNL.BIN", blobs["FLD_KNL.BIN"]), (IP_NAME, bytes(bcip)),
                  ("XBMAP.BIN", bytes(xbmap))]
    files_info = [("GAMEINFO.BIN", bytes(info)), ("XBLIBNET.BIN", blobs["XBLIBUS.BIN"])]
    files_xb = [("DRAMDB.BIN", blobs["DRAMDB.BIN"]), ("XBAND.BIN", blobs["XBAND.BIN"]), ("XBAND.DAT", blobs["XBAND.DAT"])]
    stock_raw = []
    for r in records(t1, root_lba, root_size):
        if r[1] not in (".", ".."):
            sec = t1.user(r[5])
            stock_raw.append((r[1], bytes(sec[r[6]:r[6] + sec[r[6]]]), r[2], r[4]))
    new_secs = -(-(sum(len(x[1]) for x in stock_raw) + 34 * 2 + 50 * 10) // USER)
    root_new = alloc(new_secs * USER)
    info_dir = alloc(USER)
    xb_dir = alloc(USER)
    where = {}
    for name, data in files_root + files_info + files_xb:
        lba = alloc(len(data))
        content[lba] = data
        where[name] = (lba, len(data))
    raw = {n: dir_record(n, where[n][0], where[n][1], False, date) for n, _ in files_root}
    raw[GAME_DIR] = dir_record(GAME_DIR, root_lba, root_size, True, date)
    raw[INFO_DIR] = dir_record(INFO_DIR, info_dir, USER, True, date)
    raw["XBAND"] = dir_record("XBAND", xb_dir, USER, True, date)
    # LOADER.BIN finds XBAND/ only in the root's first sector: the new entries come first, after `0`.
    # The game's GFS keeps the root's first GFS_DIR_MAX records ('.' and '..' included): `0` (the BIOS boots the
    # root's first file), then every game record, then ours, then the ISO text files the game never opens.
    # LOADER.BIN finds XBAND/ only in the root's first sector.
    game_recs = [x[1] for x in stock_raw if not x[0].endswith(".TXT")]
    text_recs = [x[1] for x in stock_raw if x[0].endswith(".TXT")]
    if 3 + len(game_recs) > GFS_DIR_MAX:
        raise SystemExit("the game's records do not fit GFS's %d-record root" % GFS_DIR_MAX)
    order = ["0"] + sorted((n for n in raw if n != "0"), key=iso_key)
    root_bytes = new_secs * USER
    content[root_new] = pack(root_new, root_bytes, root_new, root_bytes,
                             [raw["0"]] + game_recs + [raw[n] for n in order[1:]] + text_recs, date)
    if not 0 <= content[root_new].find(b"\x05XBAND") < USER:
        raise SystemExit("XBAND/ is not in the root's first sector")
    content[info_dir] = pack(info_dir, USER, root_new, root_bytes,
                             [dir_record(n, where[n][0], where[n][1], False, date) for n, _ in files_info], date)
    content[xb_dir] = pack(xb_dir, USER, root_new, root_bytes,
                           [dir_record(n, where[n][0], where[n][1], False, date) for n, _ in files_xb], date)
    game_dir = pack(root_lba, root_size, root_new, root_bytes, [x[1] for x in stock_raw], date)

    entries = new_path_table(t1, pvd, root_new, [(GAME_DIR, root_lba), (INFO_DIR, info_dir), ("XBAND", xb_dir)])
    ptl, ptm = path_table(entries, False), path_table(entries, True)
    lpt, mpt = struct.unpack("<I", pvd[140:144])[0], struct.unpack(">I", pvd[148:152])[0]
    if len(ptl) > USER:
        raise SystemExit("path table does not fit one sector")

    end = nxt[0]
    t1.data = bytearray(t1.data[:last * SECTOR]) + bytes((end + POSTGAP - last) * SECTOR)
    for k in range(len(game_dir) // USER):
        t1.write_user(root_lba + k, game_dir[k * USER:(k + 1) * USER])
    for lba, blob in content.items():
        padded = blob + bytes(-len(blob) % USER)
        for k in range(len(padded) // USER):
            t1.write_user(lba + k, padded[k * USER:(k + 1) * USER])
    for n in range(end, end + POSTGAP):
        t1.write_user(n, bytes(USER))
    t1.write_user(lpt, ptl + bytes(USER - len(ptl)))
    t1.write_user(mpt, ptm + bytes(USER - len(ptm)))
    pvd[132:140] = struct.pack("<I", len(ptl)) + struct.pack(">I", len(ptl))
    pvd[156:156 + 34] = dir_record("\x00", root_new, root_bytes, True, date)
    space = struct.unpack("<I", pvd[80:84])[0] + (end + POSTGAP - old_end)
    pvd[80:88] = struct.pack("<I", space) + struct.pack(">I", space)
    t1.write_user(16, bytes(pvd))

    write_out(t1, src_cue, files, out, t1_name, a.name)
    check = Track(out / t1_name)
    p = check.user(16)
    croot = struct.unpack("<I", p[158:162])[0], struct.unpack("<I", p[166:170])[0]
    first = next(r for r in records(check, *croot) if r[1] not in (".", ".."))
    assert first[1] == "0" and check.extent(*first[2:4]) == blobs["LOADER.BIN"], "verify failed (LOADER first)"
    gd = find(check, *croot, GAME_DIR)
    assert next(r for r in records(check, gd[2], gd[3]) if r[1] not in (".", ".."))[1] == "1STPROG.BIN"
    for name, (rec, data) in progs.items():
        assert check.extent(*find(check, *croot, name)[2:4]) == bytes(data), "verify failed (%s)" % name
    assert check.extent(*find(check, *croot, IP_NAME)[2:4]) == bytes(bcip), "verify failed (%s)" % IP_NAME
    print("%-12s hook %d bytes at %08X (to %08X), mailbox %08X, jsr %08X -> %08X" % (
        IP_NAME, len(tail), HOOK_BASE, sym["_hook_end"], MAILBOX, GAME_ENTRY, sym["_hook_boot"]))
    print("1STPROG.BIN  .text2 %d bytes past the game, for %08X" % (len(text2), TEXT2_BASE))
    for name, lit, old, target in LITS:
        print("%-12s literal %08X: %08X -> %08X (%s)" % (name, lit, old, sym[target], target[1:]))
    print("layout       root at %d (%d sectors), %d new sectors from %d, track %d -> %d sectors" % (
        root_new, new_secs, end - last, last, old_end, end + POSTGAP))
    print("track01      md5 %s" % hashlib.md5(t1.data).hexdigest())


if __name__ == "__main__":
    main()
