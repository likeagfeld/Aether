#!/usr/bin/env python3
"""Build a copy of Burning Rangers (USA) with the lockstep hook, laid out as an online disc.

  mkbr.py SRC.cue OUTDIR [--hook build/hook.bin] [--name SBBR] [--plain]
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
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
sys.path.insert(0, str(HERE.parent / "guardian-heroes"))
sys.path.insert(0, str(HERE.parent / "blast-chamber"))
import front  # noqa: E402
import onlinesave  # noqa: E402
from disclayout import (IP_FIRST_READ, LOADER_ADDR, USER, Disc, both, boot_info, dir_record, finish, iso_key,  # noqa: E402
                        link_or_copy, md5, pack_dir, put32, put_hook, raw_records, sectors, symbols,
                        u32, write_at)

GAME_BASE = 0x06004000
GAME_FILE = "0.BIN"
GAME_SIZE = 429216
GAME_MD5 = "7f7021fb11e0d5e6a7cc13f1f7101f07"
SRC_T1_MD5 = "5342ca09437538bcbabf224df5a856d4"     # the Redump DAT's Track 1
IP_BASE = 0x06002000
IP_SIZE = 0x2000                  # BRIP.BIN; the retail header says 0x1800
IP_SIZE_FIELD = 0xE0
IP_JSR_LIT = 0xF78                # the IP's last jsr (IP+0xF48, jsr @r3), to the game's entry
BOOT_BASE = 0x06003800            # hook_boot: past the IP's 0x1800 bytes
MAILBOX = 0x06003FF8
HOME = 0x060D0800                 # the resident hook (hook.ld, NOTES.md Code space)
GAME_DIR, INFO_DIR, IP_NAME = "BR", "BRINFO", "BRIP.BIN"
GAME_ID = 0x00425201
TITLE = "BURNING RANGERS"
CDDA_NAME = "CAUTION.DA"
SAVE_NAME, RETAIL_SAVE = b"BRANGERS_ON", b"B_RANGERS__"    # mkonline.py --save BRANGERS_ON:060FE000:740
SAVE_NAME_AT = 0x060560EC         # the one name string (4 literals, all in 0.BIN's save routines; none in the overlays)
# The routine that empties a save slot, rewritten in its own 30 bytes: it empties it and stores 0x05000100 at +0x1F4: all missions
# done (5, as the staff roll does), +0x1F6 the sub-game open (1, as the mail that brings it does)
FRESH_SLOT = ((0x06007F76 - 0x06004000, bytes.fromhex("6643973ce400654375032640357276012640760126408ff77601000b0009"),
               bytes.fromhex("e500903c70fc045688008bfbe505452875014518e07d4008000b04560009")),)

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


def probe(a, disc):
    rec, blob = disc.file(GAME_FILE)
    blob = apply(blob, COOP + (SMOOTH + NO_TILT if a.smooth else ()))
    write_at(disc.t1, rec[2], blob + disc.t1.extent(rec[2], len(blob) + -len(blob) % USER)[len(blob):])
    out = Path(a.outdir)
    out.mkdir(parents=True, exist_ok=True)
    t1_name = "%s (Track 1).bin" % a.name
    (out / t1_name).write_bytes(disc.t1.data)
    for f in disc.files[1:]:
        if not (out / f).exists():
            link_or_copy(disc.cue.parent / f, out / f)
    (out / ("%s.cue" % a.name)).write_text(disc.cue.read_text().replace('"%s"' % disc.files[0], '"%s"' % t1_name, 1))
    print("wrote        %s" % (out / ("%s.cue" % a.name)))
    print("patched %d words; track 1 md5 %s" % (len(COOP) + (len(SMOOTH + NO_TILT) if a.smooth else 0),
                                                  md5(disc.t1.data)))


def lay_out(disc, blobs, brip):
    """The online layout, after cut(). Not disclayout's: the root's size is counted from its records, and the path
    tables keep the retail folders beside ours."""
    from mkbc import new_path_table
    from mkgh import path_table
    t1, date, retail = disc.t1, disc.date, disc.root
    pvd = bytearray(t1.user(16))
    lpt, mpt = struct.unpack_from("<I", pvd, 140)[0], struct.unpack_from(">I", pvd, 148)[0]
    entries = new_path_table(t1, pvd, 0, [(GAME_DIR, retail[0]), (INFO_DIR, 0), ("XBAND", 1)])
    stock = sum(len(raw) for _, raw in raw_records(t1, *retail)) - 2 * 34
    size = sectors(stock + 34 * 2 + 50 * 10) * USER
    root = disc.append(bytes(size)), size
    info_dir, xb_dir = disc.append(bytes(1)), disc.append(bytes(1))

    def files(named):
        return {n: dir_record(n, disc.append(d), len(d), False, date) for n, d in named}
    xbmap, info = boot_info(blobs, GAME_DIR, INFO_DIR, IP_NAME, GAME_ID, TITLE)
    raw = files([("0", blobs["LOADER.BIN"]), ("FLD_KNL.BIN", blobs["FLD_KNL.BIN"]), (IP_NAME, brip), ("XBMAP.BIN", xbmap)])
    in_info = files([("GAMEINFO.BIN", info), ("XBLIBNET.BIN", blobs["XBLIBUS.BIN"])])
    in_xb = files([(n, blobs[n]) for n in ("DRAMDB.BIN", "XBAND.BIN", "XBAND.DAT")])
    disc.close()
    raw[GAME_DIR] = dir_record(GAME_DIR, *retail, True, date)
    raw[INFO_DIR] = dir_record(INFO_DIR, info_dir, USER, True, date)
    raw["XBAND"] = dir_record("XBAND", xb_dir, USER, True, date)
    # The BIOS boots the root's first file (`0`); LOADER.BIN finds XBAND/ only in the root's first sector,
    # so ours follow `0`; then the game's records (its file system takes 540, NOTES.md).
    ours = [raw["0"]] + [raw[n] for n in sorted((n for n in raw if n != "0"), key=iso_key)]
    stock = [r for _, r in raw_records(t1, *retail)][2:]
    new_root = pack_dir(*root, *root, ours + stock, date)
    if not 0 <= new_root.find(b"\x05XBAND") < USER:
        raise SystemExit("XBAND/ is not in the root's first sector")
    write_at(t1, root[0], new_root)
    write_at(t1, info_dir, pack_dir(info_dir, USER, *root, list(in_info.values()), date))
    write_at(t1, xb_dir, pack_dir(xb_dir, USER, *root, list(in_xb.values()), date))
    write_at(t1, retail[0], pack_dir(*retail, *root, stock, date))
    lbas = {"\x00": root[0], INFO_DIR: info_dir, "XBAND": xb_dir}
    entries = [(n, lbas.get(n, lba), parent) for n, lba, parent in entries]
    ptl = path_table(entries, False)
    if len(ptl) > USER:
        raise SystemExit("path table does not fit one sector")
    write_at(t1, lpt, ptl)
    write_at(t1, mpt, path_table(entries, True))
    pvd = bytearray(t1.user(16))
    pvd[132:140] = both(len(ptl))
    pvd[156:190] = dir_record("\x00", *root, True, date)
    t1.write_user(16, bytes(pvd))
    disc.root = root


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cue")
    ap.add_argument("outdir")
    ap.add_argument("--hook", default=str(HERE / "build" / "hook.bin"))
    ap.add_argument("--name")
    front.args(ap)
    ap.add_argument("--plain", action="store_true", help="stock boot with the hook, no online-disc layout")
    ap.add_argument("--probe", action="store_true", help="Bo's words in 0.BIN, no hook")
    ap.add_argument("--smooth", action="store_true", help="--probe: also Bo's smooth camera, no Up/Down tilt")
    a = ap.parse_args()
    a.name = a.name or ("BRPROBE" if a.probe else "SBBR")

    disc = Disc(a.cue)
    if md5(disc.t1.data) != SRC_T1_MD5:
        raise SystemExit("Track 1 is not the Redump USA disc")
    game, blob = disc.file(GAME_FILE)
    if md5(blob) != GAME_MD5:
        raise SystemExit("%s is not the retail one" % GAME_FILE)
    if a.probe:
        return probe(a, disc)

    sysip = disc.ip(IP_SIZE)
    if u32(sysip, IP_FIRST_READ) != GAME_BASE or u32(sysip, IP_JSR_LIT) != GAME_BASE:
        raise SystemExit("IP first read / jsr literal are not the retail ones")
    hook, sym = Path(a.hook).read_bytes(), symbols(Path(a.hook).with_suffix(".sym"))
    if sym["_hook_boot"] < BOOT_BASE or sym["_hook_end"] > MAILBOX or sym["_text2"] != HOME:
        raise SystemExit("hook.bin is not laid out for BRIP.BIN's tail and its home")
    tail, body = hook[:sym["_hook_end"] - BOOT_BASE], hook[sym["_hook_end"] - BOOT_BASE:]
    if sym["_body_lma"] != sym["_hook_end"] or len(body) != sym["_body_lma_end"] - sym["_body_lma"] or \
            sym["_body_start"] != HOME:
        raise SystemExit("hook.bin is not hook_boot then the resident hook's sections (hook.ld)")
    brip = bytearray(sysip)
    put_hook(brip, BOOT_BASE - IP_BASE, tail)
    put32(brip, IP_JSR_LIT, sym["_hook_boot"])
    put32(brip, IP_SIZE_FIELD, IP_SIZE)
    if a.plain:
        sysip = brip
    else:                           # the BIOS loads LOADER.BIN, and the IP's own jsr enters it (not the game)
        put32(sysip, IP_FIRST_READ, LOADER_ADDR)
        put32(sysip, IP_JSR_LIT, LOADER_ADDR)
    disc.write_ip(sysip)

    disc.cut()
    if disc.record(CDDA_NAME)[2] != disc.old_end + 150:
        raise SystemExit("%s does not start at the CD-DA track" % CDDA_NAME)
    if disc.first() != GAME_FILE:
        raise SystemExit("%s is not the root's first file" % GAME_FILE)
    onlinesave.rename(blob, SAVE_NAME_AT - GAME_BASE, RETAIL_SAVE, SAVE_NAME)    # the online disc's own save
    onlinesave.poke(blob, FRESH_SLOT)
    game_new = blob + body
    glba = disc.append(game_new)
    disc.set_extent(game, glba, len(game_new))
    if a.plain:
        disc.close()
    else:
        blobs = front.blobs(a)
        lay_out(disc, blobs, brip)
    cue = disc.write(a.outdir, a.name)
    print("wrote        %s" % cue)
    check = Disc(cue) if a.plain else finish(a, cue, blobs, IP_NAME, brip, GAME_DIR, GAME_FILE)
    assert check.file(GAME_FILE, None if a.plain else GAME_DIR)[1] == game_new, "verify failed (%s)" % GAME_FILE
    print("%-12s hook_boot %d bytes at %08X, jsr -> %08X; mailbox %08X" % (IP_NAME, len(tail), BOOT_BASE,
                                                                         sym["_hook_boot"], MAILBOX))
    print("%-12s %d + %d bytes (the hook for %08X) at sector %d" % (GAME_FILE, GAME_SIZE, len(body), HOME, glba))
    print("layout       %s, track %d -> %d sectors, %s +%d" % ("plain" if a.plain else "XBAND", disc.old_end,
                                                              disc.sectors(), CDDA_NAME, disc.delta))
    print("track01      md5 %s" % md5(disc.t1.data))


if __name__ == "__main__":
    main()
