#!/usr/bin/env python3
"""Build a copy of Burning Rangers (USA) with the lockstep hook, laid out as an online disc.

  mkbr.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBBR] [--lib DIR] [--plain]
  mkbr.py SRC.cue OUTDIR --probe [--smooth] [--name BRPROBE]

The hook: BRIP.BIN is the retail IP at 0x2000 bytes with hook_boot in its tail and its last jsr (IP+0xF78) through
hook_boot; 0.BIN carries the resident hook past its own 429216 bytes, so it is moved to new sectors after the last file
(its record keeps its place, first in the directory). hook_boot moves the hook to its home and applies Bo Bayles'
words and the hook's own, each checked against retail first (hook.c).
The online-disc layout (mkbc.py's, as mkfm.py's): a new root, appended, holds `0` = LOADER.BIN (the IP's first read and
its jsr literal now 0x00280000), the game's records as they were, BR/ (the old root: 0.BIN first, FLD_KNL loads it),
BRINFO/{GAMEINFO.BIN, XBLIBNET.BIN}, BRIP.BIN, FLD_KNL.BIN, XBAND/{XBAND.BIN, DRAMDB.BIN, XBAND.DAT}, XBMAP.BIN.
--plain keeps the stock boot (the system IP is BRIP.BIN): single-console probes and the rig only.
--probe: Bo's words written into 0.BIN, no hook (the camera probe's discs, gate 1).
CAUTION.DA points into the CD-DA track; it moves with it. Never writes to SRC.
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
sys.path.insert(0, str(HERE.parent / "blast-chamber"))
from mkdisc import SECTOR, USER, Track, find, link_or_copy, parse_cue, records  # noqa: E402

GAME_BASE = 0x06004000
GAME_FILE = "0.BIN"
GAME_SIZE = 429216
GAME_MD5 = "7f7021fb11e0d5e6a7cc13f1f7101f07"
SRC_T1_MD5 = "5342ca09437538bcbabf224df5a856d4"     # the Redump DAT's Track 1
IP_BASE = 0x06002000
IP_SIZE = 0x2000                  # BRIP.BIN; the retail header says 0x1800
IP_SIZE_FIELD = 0xE0
IP_FIRST_READ = 0xF0
IP_JSR_LIT = 0xF78                # the IP's last jsr (IP+0xF48, jsr @r3), to the game's entry
BOOT_BASE = 0x06003800            # hook_boot: past the IP's 0x1800 bytes
MAILBOX = 0x06003FF8
HOME = 0x060D0000                 # the resident hook (hook.ld, NOTES.md Code space)
LOADER_ADDR = 0x00280000
POSTGAP = 150
GAME_DIR, INFO_DIR, IP_NAME = "BR", "BRINFO", "BRIP.BIN"
GAME_ID = 0x00425201
TITLE = "BURNING RANGERS"
CDDA_NAME = "CAUTION.DA"
SAVE_NAME, RETAIL_SAVE = b"BRANGERS_ON", b"B_RANGERS__"    # mkonline.py --save BRANGERS_ON:060FE000:740
SAVE_NAME_AT = 0x060560EC         # the one name string (4 literals, all in 0.BIN's save routines; none in the overlays)

# Bo Bayles' co-op patch (32bits.substack.com/p/burning-rangers-co-op-mod): (address, stock, new). hook.c's bo[] holds
# the same words (test_br checks they agree).
COOP = (
    (0x06004166, 0x0200, 0x0202),   # default debug word: PLAYER-2
    (0x06029B54, 0xE003, 0xE000),   # the partner's control mode: player, not AI
    (0x0601C8EA, 0x880E, 0x8803),   # round advance: training (03) -> Mission 1 (00), M2 outro (0E) -> 0A
    (0x0601C8EC, 0x8B06, 0x8B01),
    (0x0601C8EE, 0xC41F, 0xE000),
    (0x0601C8F0, 0x8804, 0xC015),
    (0x0601C8F2, 0x8B03, 0x880E),
    (0x0601C8F4, 0xE000, 0x8B02),
    (0x0601C8F6, 0xC000, 0xE00A),
    (0x0601C8F8, 0x000B, 0xC015),
    (0x0601D170, 0x0003, 0x0303),   # P2's character per mission
    (0x0601D172, 0x00FC, 0x03FC),
    (0x0601D174, 0xFC00, 0xFCFF),
    (0x0601D178, 0x0000, 0xFFFF),
    (0x0601D17A, 0x0200, 0x0202),
    (0x0601D17C, 0x0000, 0x0200),
    (0x0601D17E, 0xFC00, 0xFCFF),
    (0x0601D180, 0x0000, 0xFFFF),
    (0x0601D182, 0xFD00, 0xFFFF),
    (0x0603B018, 0xC41F, 0xE004),   # Mission 1 cutscene: BGM-mode branch (P2 keeps control)
    (0x0601F998, 0xC41F, 0xE004),   # Mission 2 cutscene
    (0x060162E8, 0x0B40, 0x0641),   # Mission 3 door teleport
    (0x060162EC, 0x02C0, 0x02BA),
    (0x060162F0, 0x0700, 0x08A0),
    (0x0601DE9C, 0xC02D, 0x0009),   # Mission 4 NPC logic
    (0x060166FE, 0x400B, 0x0009),
    (0x0601E5BC, 0xC531, 0xC530),   # teleport to P1 on P2's A held, not pressed
)
# Bo's smooth camera (32bits.substack.com/p/nights-camera-action; privateye tested it)
SMOOTH = (
    (0x06024A4A, 0xC443, 0xE001),
    (0x06024BC8, 0xC45C, 0xE002),
    (0x06024BD4, 0x6030, 0xE003),
    (0x06024C82, 0xC52E, 0xC45C),
    (0x06024C84, 0xC804, 0xC810),
    (0x06024CB0, 0x2000, 0x4000),
    (0x06024C90, 0xE000, 0xC000),
)
# Not Bo's: with the smooth camera on, Up/Down set the controller's pitch target (0xE000/0x2000); always 0
NO_TILT = (
    (0x06024C52, 0x9001, 0xE000),   # Up: mov.w 0xE000 -> mov #0
    (0x06024C60, 0x9015, 0xE000),   # Down: mov.w 0x2000 -> mov #0
)
# Not Bo's: a map vertex nearer than 32 units of view depth (or behind the camera) was invalid and every face holding it
# was dropped, with no near clipping: the black floor and wall pieces near the camera. The two vertex transforms with
# the 32-bit matrix (the map's cells: master and the slave's draw jobs) take the clamp depth for it instead (a halfword of 0.BIN read by mov.w: (shll16, cmp/ge, bf) -> (cmp/ge, bt, mov)), and its
# model draw gives a vertex at or under that depth every clip bit (15) in place of the fog test (GBR+0x304, always set
# equal to the far plane GBR+0x308), so a face of such vertices only is still rejected. Not the 16-bit-matrix pair
# (0x06013C0C, 0x060146E4: models): clamped there, a model face near the camera covered the whole screen (rig, 2026-12-18)
NEAR = (
    # master, 32-bit matrix (0x06013C78; model draw 0x06013EC0)
    (0x06013CBA, 0xE520, 0x95FF),
    (0x06013CE8, 0x4528, 0x3653),
    (0x06013CEA, 0x3653, 0x0E8F),
    (0x06013CEC, 0x0E8F, 0x8900),
    (0x06013CEE, 0x8B09, 0x6653),
    (0x06013F34, 0xC6C1, 0x9082),
    (0x06013F38, 0x3103, 0x3013),
    # slave draw job, 32-bit (0x06014750; 0x0601480A)
    (0x06014790, 0xE520, 0x95CF),
    (0x060147BE, 0x4528, 0x3653),
    (0x060147C0, 0x3653, 0x0E8F),
    (0x060147C2, 0x0E8F, 0x8900),
    (0x060147C4, 0x8B0C, 0x6653),
    (0x0601489C, 0xC6C1, 0x9049),
    (0x060148A0, 0x3103, 0x3013),
)


def apply(blob, table):
    out = bytearray(blob)
    for addr, stock, new in table:
        o = addr - GAME_BASE
        got = struct.unpack_from(">H", out, o)[0]
        if got != stock:
            raise SystemExit("%s: %08X holds %04X, expected %04X" % (GAME_FILE, addr, got, stock))
        struct.pack_into(">H", out, o, new)
    return bytes(out)


def symbols(path):
    out = {}
    for line in Path(path).read_text().splitlines():
        w = line.split()
        if len(w) == 3:
            out[w[2]] = int(w[0], 16)
    return out


def walk(t1, lba, size, limit):
    """The sector after the last file of the data track (records past it, CAUTION.DA, point into the CD-DA)."""
    end = 0
    for r in records(t1, lba, size):
        if r[1] in (".", ".."):
            continue
        if r[4]:
            end = max(end, r[2] + 1, walk(t1, r[2], r[3], limit))
        elif r[2] < limit:
            end = max(end, r[2] + max(1, -(-r[3] // USER)))
    return end


def set_extent(t1, rec, lba, size):
    sec = bytearray(t1.user(rec[5]))
    o = rec[6]
    sec[o + 2:o + 10] = struct.pack("<I", lba) + struct.pack(">I", lba)
    sec[o + 10:o + 18] = struct.pack("<I", size) + struct.pack(">I", size)
    t1.write_user(rec[5], bytes(sec))


def write_out(t1, src_cue, files, out, t1_name, name):
    (out / t1_name).write_bytes(t1.data)
    for f in files[1:]:
        if not (out / f).exists():
            link_or_copy(src_cue.parent / f, out / f)
    (out / ("%s.cue" % name)).write_text(src_cue.read_text().replace('"%s"' % files[0], '"%s"' % t1_name, 1))
    print("wrote        %s" % (out / ("%s.cue" % name)))


def probe(a, src_cue, files, t1, root):
    rec = find(t1, *root, GAME_FILE)
    blob = apply(t1.extent(*rec[2:4]), COOP + (SMOOTH + NO_TILT if a.smooth else ()))
    padded = blob + bytes(-len(blob) % USER)
    for k in range(len(padded) // USER):
        user = bytearray(t1.user(rec[2] + k))
        n = min(USER, len(blob) - k * USER)
        user[:n] = padded[k * USER:k * USER + n]
        t1.write_user(rec[2] + k, bytes(user))
    out = Path(a.outdir)
    out.mkdir(parents=True, exist_ok=True)
    write_out(t1, src_cue, files, out, "%s (Track 1).bin" % a.name, a.name)
    print("patched %d words; track 1 md5 %s" % (len(COOP) + (len(SMOOTH + NO_TILT) if a.smooth else 0),
                                                  hashlib.md5(t1.data).hexdigest()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cue")
    ap.add_argument("outdir")
    ap.add_argument("--hook", default=str(HERE / "build" / "hook.bin"))
    ap.add_argument("--name")
    ap.add_argument("--lib", help="the boot library directory (LOADER.BIN, FLD_KNL.BIN, ...)")
    ap.add_argument("--plain", action="store_true", help="stock boot with the hook, no online-disc layout")
    ap.add_argument("--probe", action="store_true", help="Bo's words in 0.BIN, no hook")
    ap.add_argument("--smooth", action="store_true", help="--probe: also Bo's smooth camera, no Up/Down tilt")
    a = ap.parse_args()
    a.name = a.name or ("BRPROBE" if a.probe else "SBBR")

    src_cue = Path(a.cue).resolve()
    files = parse_cue(src_cue)
    t1 = Track(src_cue.parent / files[0])
    if hashlib.md5(t1.data).hexdigest() != SRC_T1_MD5:
        raise SystemExit("Track 1 is not the Redump USA disc")
    pvd = bytearray(t1.user(16))
    root_lba, root_size = struct.unpack("<I", pvd[158:162])[0], struct.unpack("<I", pvd[166:170])[0]
    root = (root_lba, root_size)
    game = find(t1, *root, GAME_FILE)
    blob = t1.extent(*game[2:4])
    if hashlib.md5(blob).hexdigest() != GAME_MD5:
        raise SystemExit("%s is not the retail one" % GAME_FILE)
    if a.probe:
        return probe(a, src_cue, files, t1, root)

    sysip = bytearray(b"".join(t1.user(n) for n in range(IP_SIZE // USER)))
    if struct.unpack(">I", sysip[IP_FIRST_READ:IP_FIRST_READ + 4])[0] != GAME_BASE or \
            struct.unpack(">I", sysip[IP_JSR_LIT:IP_JSR_LIT + 4])[0] != GAME_BASE:
        raise SystemExit("IP first read / jsr literal are not the retail ones")
    if any(sysip[BOOT_BASE - IP_BASE:]):
        raise SystemExit("IP tail is not empty")
    hook = Path(a.hook).read_bytes()
    sym = symbols(Path(a.hook).with_suffix(".sym"))
    if sym["_hook_boot"] < BOOT_BASE or sym["_hook_end"] > MAILBOX or sym["_text2"] != HOME:
        raise SystemExit("hook.bin is not laid out for BRIP.BIN's tail and its home")
    tail, body = hook[:sym["_hook_end"] - BOOT_BASE], hook[sym["_hook_end"] - BOOT_BASE:]
    if sym["_body_lma"] != sym["_hook_end"] or len(body) != sym["_body_lma_end"] - sym["_body_lma"] or             sym["_body_start"] != HOME:
        raise SystemExit("hook.bin is not hook_boot then the resident hook's sections (hook.ld)")
    brip = bytearray(sysip)
    brip[BOOT_BASE - IP_BASE:BOOT_BASE - IP_BASE + len(tail)] = tail
    brip[IP_JSR_LIT:IP_JSR_LIT + 4] = struct.pack(">I", sym["_hook_boot"])
    brip[IP_SIZE_FIELD:IP_SIZE_FIELD + 4] = struct.pack(">I", IP_SIZE)
    if a.plain:
        sysip[:] = brip
    else:                           # the BIOS loads LOADER.BIN, and the IP's own jsr enters it (not the game)
        for off in (IP_FIRST_READ, IP_JSR_LIT):
            sysip[off:off + 4] = struct.pack(">I", LOADER_ADDR)
    for n in range(IP_SIZE // USER):
        t1.write_user(n, bytes(sysip[n * USER:(n + 1) * USER]))

    old_end = len(t1.data) // SECTOR
    last = walk(t1, root_lba, root_size, old_end)
    if any(any(t1.user(n)) for n in range(last, old_end)):
        raise SystemExit("sectors after the last file are not empty")
    cdda = find(t1, *root, CDDA_NAME)
    if cdda[2] != old_end + 150:
        raise SystemExit("%s does not start at the CD-DA track" % CDDA_NAME)
    nxt = [last]
    content = {}

    def alloc(nbytes):
        lba = nxt[0]
        nxt[0] += max(1, -(-nbytes // USER))
        return lba

    sys.path.insert(0, str(HERE.parent / "common"))
    import onlinesave
    blob = bytearray(blob)
    onlinesave.rename(blob, SAVE_NAME_AT - GAME_BASE, RETAIL_SAVE, SAVE_NAME)    # the online disc's own save
    game_new = bytes(blob) + body
    glba = alloc(len(game_new))
    content[glba] = game_new
    set_extent(t1, game, glba, len(game_new))

    if not a.plain:
        import mkbc
        from mkgh import LIB_MD5, dir_record, iso_key, path_table
        if not a.lib:
            raise SystemExit("the online-disc layout needs --lib (the boot library; --plain for a probe disc)")
        lib = Path(a.lib)
        blobs = {}
        for f in ("LOADER.BIN", "FLD_KNL.BIN", "XBLIBUS.BIN", "XBAND.BIN", "DRAMDB.BIN", "XBAND.DAT",
                  "GAMEINFO.BIN", "XBMAP.BIN"):
            blobs[f] = (lib / f).read_bytes()
            if f in LIB_MD5 and hashlib.md5(blobs[f]).hexdigest() != LIB_MD5[f]:
                raise SystemExit("%s is not the boot %s this was tested with" % (lib / f, f))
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
        date = bytes(t1.user(root_lba)[18:25])
        files_root = [("0", blobs["LOADER.BIN"]), ("FLD_KNL.BIN", blobs["FLD_KNL.BIN"]), (IP_NAME, bytes(brip)),
                      ("XBMAP.BIN", bytes(xbmap))]
        files_info = [("GAMEINFO.BIN", bytes(info)), ("XBLIBNET.BIN", blobs["XBLIBUS.BIN"])]
        files_xb = [("DRAMDB.BIN", blobs["DRAMDB.BIN"]), ("XBAND.BIN", blobs["XBAND.BIN"]),
                    ("XBAND.DAT", blobs["XBAND.DAT"])]
        stock_raw = []
        for r in records(t1, root_lba, root_size):
            if r[1] not in (".", ".."):
                sec = t1.user(r[5])
                stock_raw.append((r[1], bytes(sec[r[6]:r[6] + sec[r[6]]]), r[2], r[4]))
        if stock_raw[0][0] != GAME_FILE:
            raise SystemExit("%s is not the root's first file" % GAME_FILE)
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
        # The BIOS boots the root's first file (`0`); LOADER.BIN finds XBAND/ only in the root's first sector,
        # so ours follow `0`; then the game's records (its file system takes 540, NOTES.md).
        order = ["0"] + sorted((n for n in raw if n != "0"), key=iso_key)
        root_bytes = new_secs * USER
        content[root_new] = mkbc.pack(root_new, root_bytes, root_new, root_bytes,
                                      [raw[n] for n in order] + [x[1] for x in stock_raw], date)
        if not 0 <= content[root_new].find(b"\x05XBAND") < USER:
            raise SystemExit("XBAND/ is not in the root's first sector")
        content[info_dir] = mkbc.pack(info_dir, USER, root_new, root_bytes,
                                      [dir_record(n, where[n][0], where[n][1], False, date) for n, _ in files_info],
                                      date)
        content[xb_dir] = mkbc.pack(xb_dir, USER, root_new, root_bytes,
                                    [dir_record(n, where[n][0], where[n][1], False, date) for n, _ in files_xb], date)
        game_dir = mkbc.pack(root_lba, root_size, root_new, root_bytes, [x[1] for x in stock_raw], date)
        entries = mkbc.new_path_table(t1, pvd, root_new, [(GAME_DIR, root_lba), (INFO_DIR, info_dir),
                                                          ("XBAND", xb_dir)])
        ptl, ptm = path_table(entries, False), path_table(entries, True)
        if len(ptl) > USER:
            raise SystemExit("path table does not fit one sector")

    end = nxt[0]
    t1.data = bytearray(t1.data[:last * SECTOR]) + bytes((end + POSTGAP - last) * SECTOR)
    for lba, blob_ in content.items():
        padded = blob_ + bytes(-len(blob_) % USER)
        for k in range(len(padded) // USER):
            t1.write_user(lba + k, padded[k * USER:(k + 1) * USER])
    for n in range(end, end + POSTGAP):
        t1.write_user(n, bytes(USER))
    grow = end + POSTGAP - old_end
    if not a.plain:
        for k in range(len(game_dir) // USER):
            t1.write_user(root_lba + k, game_dir[k * USER:(k + 1) * USER])
        lpt, mpt = struct.unpack("<I", pvd[140:144])[0], struct.unpack(">I", pvd[148:152])[0]
        t1.write_user(lpt, ptl + bytes(USER - len(ptl)))
        t1.write_user(mpt, ptm + bytes(USER - len(ptm)))
        pvd[132:140] = struct.pack("<I", len(ptl)) + struct.pack(">I", len(ptl))
        pvd[156:156 + 34] = dir_record("\x00", root_new, root_bytes, True, date)
    space = struct.unpack("<I", pvd[80:84])[0] + grow
    pvd[80:88] = struct.pack("<I", space) + struct.pack(">I", space)
    t1.write_user(16, bytes(pvd))
    p = t1.user(16)
    croot = struct.unpack("<I", p[158:162])[0], struct.unpack("<I", p[166:170])[0]
    for d in ([croot] if a.plain else [croot, (root_lba, root_size)]):
        rec = find(t1, *d, CDDA_NAME)
        set_extent(t1, rec, rec[2] + grow, rec[3])
    gd = croot if a.plain else find(t1, *croot, GAME_DIR)[2:4]
    if a.plain:
        g = find(t1, *croot, GAME_FILE)
    else:
        g = find(t1, *gd, GAME_FILE)
        if next(r for r in records(t1, *gd) if r[1] not in (".", ".."))[1] != GAME_FILE:
            raise SystemExit("verify failed (%s first in %s/)" % (GAME_FILE, GAME_DIR))
        first = next(r for r in records(t1, *croot) if r[1] not in (".", ".."))
        if first[1] != "0" or t1.extent(*first[2:4]) != blobs["LOADER.BIN"]:
            raise SystemExit("verify failed (LOADER first)")
        if t1.extent(*find(t1, *croot, IP_NAME)[2:4]) != bytes(brip):
            raise SystemExit("verify failed (%s)" % IP_NAME)
    if t1.extent(*g[2:4]) != game_new:
        raise SystemExit("verify failed (%s)" % GAME_FILE)

    out = Path(a.outdir)
    out.mkdir(parents=True, exist_ok=True)
    t1_name = "%s (Track 01).bin" % a.name
    write_out(t1, src_cue, files, out, t1_name, a.name)
    print("%-12s hook_boot %d bytes at %08X, jsr -> %08X; mailbox %08X" % (IP_NAME, len(tail), BOOT_BASE,
                                                                         sym["_hook_boot"], MAILBOX))
    print("%-12s %d + %d bytes (the hook for %08X) at sector %d" % (GAME_FILE, GAME_SIZE, len(body), HOME, glba))
    print("layout       %s, track %d -> %d sectors, %s +%d" % ("plain" if a.plain else "XBAND", old_end,
                                                              end + POSTGAP, CDDA_NAME, grow))
    print("track01      md5 %s" % hashlib.md5(t1.data).hexdigest())


if __name__ == "__main__":
    main()
