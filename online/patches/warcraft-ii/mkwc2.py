#!/usr/bin/env python3
"""mkwc2.py: the WarCraft II 2P online disc from the retail disc, WarCraft II - The Dark Saga (USA) as Redump has it
(Track 01 md5 634edb3622c00b75f55bbcf8d377420e). No classic build is needed or taken.

  mkwc2.py RETAIL.cue OUTDIR [--hook build/hook.bin] [--name SBWC2]   (mkonline.py SBWC2 runs it, then mkdisc.py)

No retail file is written: the game's code changes (LikeAGFeld's port: the game's own network mode on his glue, with
link.c in place of the old network library) are put in RAM by the hook (sites.h). The layout: our loader as root `0`,
WC2IP.BIN, HOOK.BIN, the slots front.blobs gives (mkdisc.py's own_tree turns them into AETHER/SB.BIN and AETHER.DSC),
and WC2/ (the game directory: the retail root's own sectors and records, 1.BIN first, DATA/ through its own "..",
every retail file at its retail LBA; 1.BIN's hard-coded DATA file id, 7, still names DATA). HOOK.BIN is the hook
image (build/hook.bin to _image_end). WC2IP.BIN is the retail IP (0x1000 bytes) grown to 0x2000 with hook_boot
(.text2) at 0x06003000, the AIP's jump literal (IP+0xE28) on hook_boot and HOOK.BIN's LBA, size and CRC-32 in .text2's
last 12 bytes (wc2_hookfile); the front end's mailbox at 0x06003FF8/FC. The boot IP (sectors 0-15): the retail header
with area JTUBKAEL and a jump to our loader (every region boots). mkdisc.py then puts the switchboard in place
(--mailbox 06003FFC). New sectors go after the last retail file, with a fresh postgap. Every changed sector gets fresh
EDC/ECC; the audio track is linked or copied. Never writes to the source."""

import argparse
import hashlib
import struct
import sys
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "tools"))
sys.path.insert(0, str(HERE.parent / "guardian-heroes"))
sys.path.insert(0, str(HERE.parent / "common"))
import mkdisc  # noqa: E402
from mkdisc import SECTOR, USER, Track, link_or_copy, mode1_sector, parse_cue, records  # noqa: E402
from mkgh import dir_record, iso_key, path_table  # noqa: E402
import front  # noqa: E402

RETAIL_MD5 = "634edb3622c00b75f55bbcf8d377420e"     # Redump WarCraft II - The Dark Saga (USA), Track 01
EXE_MD5 = "af588710fba103857dd3feb0d800135d"        # its /1.BIN (1,032,192 bytes)
BIN2_MD5 = "851852b0829cf0e2343dc394eac31aa0"       # its /2.BIN (1,048,576 bytes)
RETAIL_IP_MD5 = "6e77fab907ad0fa01a082b9f2d56e69d"  # its system IP, sectors 0-15
EXE, EXE_SIZE = 0x06004000, 1032192
HOOK_BASE, HOOK_MAX = 0x002D0100, 0x002FF000
IP_BASE, IP_SIZE, IP_FILE = 0x06002000, 0x1000, 0x2000
IP_FIRST_READ, IP_JUMP_LIT = 0xF0, 0xE28            # the header's first read; the AIP's jump literal
AIP_JUMP = bytes.fromhex("d1010009412b0009")         # mov.l (0xE28),r1; nop; jmp @r1; nop
TEXT2 = 0x06003000                                  # hook_boot's home in WC2IP.BIN
MAILBOX = 0x06003FFC                                # START's seed; the session seed at MAILBOX - 4 (boot.c)
LOADER_ADDR = 0x00280000
POSTGAP = 150
GAME_DIR, INFO_DIR, IP_NAME = "WC2", "GAMEINFO", "WC2IP.BIN"
HOOK_NAME = "HOOK.BIN"
MAP_NAME, INFO_NAME, LIB_SLOT = front.OLD[7], front.OLD[6], "LIB.BIN"   # the layout's description slots, an empty
                                                                        # library slot (mkdisc.py own_tree drops it)
GAME_ID = 0x00574332                                # "WC2"
TITLE = b"WARCRAFT II"
DATA_FID = 7                                        # 1.BIN 0x0604B1F0: GFS_LoadDir(7): DATA in the game directory
# Sega's eight area code blocks, JTUBKAEL, as the user's classic ports' boot IPs carry them (U is the retail one)
AREAS = bytes.fromhex(
    "a00e0009466f72204a4150414e2e202020202020202020202020202020202020"
    "a00e0009466f722054414957414e20616e64205048494c4950494e45532e2020"
    "a00e0009466f722055534120616e642043414e4144412e202020202020202020"
    "a00e0009466f72204252415a494c2e2020202020202020202020202020202020"
    "a00e0009466f72204b4f5245412e202020202020202020202020202020202020"
    "a00e0009466f7220415349412050414c20617265612e20202020202020202020"
    "a00e0009466f72204555524f50452e2020202020202020202020202020202020"
    "a00e0009466f72204c4154494e20414d45524943412e20202020202020202020")
BOOT_AIP = bytes.fromhex("d001402b0009000900280000")    # mov.l @(L,pc),r0; jmp @r0; nop; nop; L: .long LOADER


def u32(b, o):
    return struct.unpack_from(">I", b, o)[0]


def put32(b, o, v):
    struct.pack_into(">I", b, o, v)


def symbols(path):
    out = {}
    for line in Path(path).read_text().splitlines():
        p = line.split()
        if len(p) == 3:
            out[p[2]] = int(p[0], 16)
    return out


def check_source(md5):
    """Only the vanilla Redump Track 01: never RC2 or any other build."""
    if md5 != RETAIL_MD5:
        raise SystemExit("Track 01 md5 %s is not WarCraft II - The Dark Saga (USA)'s Redump Track 01 %s" % (
            md5, RETAIL_MD5))


def split_hook(hook, sym):
    """build/hook.bin (the image, then .text2) -> (image, .text2)."""
    n2 = sym["_text2_end"] - sym["_text2"]
    tail = hook[:len(hook) - n2]
    if n2 <= 0 or len(tail) > sym["_image_end"] - sym["_hook_start"] or len(hook) <= n2:
        raise SystemExit("hook.bin does not match its hook.sym (.text2 %d bytes, image %d)" % (
            n2, sym["_image_end"] - sym["_hook_start"]))
    return tail, hook[len(hook) - n2:]


def hook_file(tail, sym):
    """HOOK.BIN: the hook image, padded to _image_end, as hook_boot reads it to 0x002D0100."""
    if sym["_hook_start"] != HOOK_BASE or sym["_hook_end"] > HOOK_MAX or sym["_XB_LIB_BASE"] != HOOK_BASE + 0x100:
        raise SystemExit("hook.bin is not linked for %08X..%08X" % (HOOK_BASE, HOOK_MAX))
    n = sym["_image_end"] - HOOK_BASE
    if len(tail) > n:
        raise SystemExit("hook image longer than its link map")
    return tail + bytes(n - len(tail))


def wc2_ip(ip, text2, sym, hook_lba, hook_size, hook_crc):
    """The retail IP (0x1000 bytes) grown to the 0x2000 our launcher copies to 0x06002000: hook_boot at 0x06003000,
    the AIP's jump literal on hook_boot, HOOK.BIN's LBA, size and CRC-32 in wc2_hookfile (.text2's last 12 bytes), the
    mailbox words zero."""
    if hashlib.md5(ip).hexdigest() != RETAIL_IP_MD5:
        raise SystemExit("not the Redump image's system IP")
    k = bytearray(ip[:IP_SIZE]) + bytearray(IP_FILE - IP_SIZE)
    if u32(k, IP_FIRST_READ) != EXE or u32(k, IP_JUMP_LIT) != EXE or k[0xE20:0xE28] != AIP_JUMP:
        raise SystemExit("IP first read / AIP jump are not the retail ones (%08X)" % EXE)
    lits = [o for o in range(0x100, IP_SIZE, 4) if u32(k, o) == EXE]
    if lits != [IP_JUMP_LIT] or any(k[IP_JUMP_LIT + 4:]):
        raise SystemExit("the IP names %08X at %s, not at %X alone, or its tail is not empty" % (
            EXE, [hex(x) for x in lits], IP_JUMP_LIT))
    if sym["_text2"] != TEXT2 or not TEXT2 <= sym["_hook_boot"] < sym["_text2_end"] <= MAILBOX - 4 or \
            len(text2) != sym["_text2_end"] - TEXT2:
        raise SystemExit("hook .text2 is not linked for %08X..%08X" % (TEXT2, MAILBOX - 4))
    d = sym["_wc2_hookfile"] - IP_BASE
    if sym["_wc2_hookfile"] + 12 != sym["_text2_end"] or any(text2[d - (TEXT2 - IP_BASE):]):
        raise SystemExit("wc2_hookfile is not .text2's last 12 bytes, zero in the build")
    k[TEXT2 - IP_BASE:TEXT2 - IP_BASE + len(text2)] = text2
    struct.pack_into(">III", k, d, hook_lba, hook_size, hook_crc)
    put32(k, IP_JUMP_LIT, sym["_hook_boot"])
    return bytes(k)


def system_ip(ip):
    """Sectors 0-15, as the user's classic ports' boot IPs: the retail header with area JTUBKAEL, IP size 0x1000 and
    first read 0x00280000, the retail security code, Sega's eight area codes, a jump to our loader (root `0`)."""
    if hashlib.md5(ip).hexdigest() != RETAIL_IP_MD5 or ip[0xE00:0xE20] != AREAS[0x40:0x60]:
        raise SystemExit("not the Redump image's system IP (area code USA)")
    s = bytearray(0x8000)
    s[0:0xE00] = ip[0:0xE00]
    s[0x40:0x50] = b"JTUBKAEL".ljust(16)
    put32(s, 0xE0, 0x1000)
    put32(s, IP_FIRST_READ, LOADER_ADDR)
    s[0xE00:0xF00] = AREAS
    s[0xF00:0xF00 + len(BOOT_AIP)] = BOOT_AIP
    return bytes(s)


def _root(t1):
    pvd = t1.user(16)
    return struct.unpack("<I", pvd[158:162])[0], struct.unpack("<I", pvd[166:170])[0]


def listing(cue):
    """{path: (lba, size, index in its directory)} of every file and directory under a cue's Track 01 root."""
    cue = Path(cue).resolve()
    t1 = Track(cue.parent / parse_cue(cue)[0])
    out = {}

    def walk(lba, size, path):
        for r in records(t1, lba, size):
            if r[1] in (".", ".."):
                continue
            out[path + r[1]] = (r[2], r[3], r[0])
            if r[4]:
                walk(r[2], r[3], path + r[1] + "/")
    walk(*_root(t1), "")
    return out


def rec(t1, path):
    d = _root(t1)
    parts = path.split("/")
    for p in parts[:-1]:
        r = mkdisc.find(t1, d[0], d[1], p)
        d = r[2], r[3]
    return mkdisc.find(t1, d[0], d[1], parts[-1])


def read_files(cue, paths):
    """The named files of a cue's Track 01 (test_wc2.py reads the source and the built disc with it)."""
    cue = Path(cue).resolve()
    t1 = Track(cue.parent / parse_cue(cue)[0])
    return {p: t1.extent(*rec(t1, p)[2:4]) for p in paths}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cue", help="the retail disc's .cue (Redump)")
    ap.add_argument("outdir")
    ap.add_argument("--hook", default=str(HERE / "build" / "hook.bin"), help="the hook (hook.sym beside it)")
    front.args(ap)
    ap.add_argument("--name", default="SBWC2")
    a = ap.parse_args()

    src = Path(a.cue).resolve()
    files = parse_cue(src)
    t1 = Track(src.parent / files[0])
    check_source(hashlib.md5(t1.data).hexdigest())
    root_lba, root_size = _root(t1)
    recs = list(records(t1, root_lba, root_size))
    date = bytes(t1.user(root_lba)[18:25])
    erec = next(r for r in recs if r[1] == "1.BIN")
    if erec[0] != 2:
        raise SystemExit("1.BIN is not the root's first record: our launcher loads the game directory's first file")
    e0 = t1.extent(*erec[2:4])
    if hashlib.md5(e0).hexdigest() != EXE_MD5 or len(e0) != EXE_SIZE:
        raise SystemExit("1.BIN is not the retail one")
    b2 = t1.extent(*next(r for r in recs if r[1] == "2.BIN")[2:4])
    if hashlib.md5(b2).hexdigest() != BIN2_MD5 or any(b2[0xD0000:]):
        raise SystemExit("2.BIN is not the retail one (or holds data past the hook's load cap)")
    if next(r for r in recs if r[0] == DATA_FID)[1] != "DATA":
        raise SystemExit("record %d of the root is not DATA (1.BIN's GFS_LoadDir(%d))" % (DATA_FID, DATA_FID))
    if mode1_sector(erec[2], t1.user(erec[2])) != bytes(t1.data[erec[2] * SECTOR:(erec[2] + 1) * SECTOR]):
        raise SystemExit("EDC/ECC rebuild does not reproduce the original sector; refusing")
    subdirs = [r for r in recs if r[4] and r[1] not in (".", "..")]
    for r in subdirs:                       # their ".." names the retail root, which becomes WC2/ in place
        parent = next(x for x in records(t1, r[2], r[3]) if x[1] == "..")
        if parent[2:4] != (root_lba, root_size) or any(x[4] for x in records(t1, r[2], r[3]) if x[0] > 1):
            raise SystemExit("%s is not one level below the root" % r[1])

    hook = Path(a.hook).read_bytes()
    sym = symbols(Path(a.hook).with_suffix(".sym"))
    tail, text2 = split_hook(hook, sym)
    hf = hook_file(tail, sym)
    sysip = b"".join(t1.user(n) for n in range(16))
    boot = system_ip(sysip)

    blobs = front.blobs(a)                  # our loader and the switchboard image's slot (own_tree takes it from here)
    xbmap = bytearray(68)
    xbmap[0:4] = blobs[MAP_NAME][0:4]
    for k, s in enumerate((GAME_DIR, INFO_DIR, INFO_NAME)):
        xbmap[4 + 16 * k:4 + 16 * k + len(s)] = s.encode()
    info = bytearray(blobs[INFO_NAME])
    info[0:4] = struct.pack(">I", GAME_ID)
    info[8:72] = TITLE.ljust(64, b"\x00")
    info[0x48:0xC8] = bytes(0x80)
    for off, s in ((0xC8, IP_NAME), (0xD8, LIB_SLOT), (0xE8, LIB_SLOT)):
        info[off:off + 16] = s.encode().ljust(16, b"\x00")

    every = [r for d in [(root_lba, root_size)] + [(r[2], r[3]) for r in subdirs]
             for r in records(t1, *d) if r[1] not in (".", "..") and not r[4]]
    last = max(r[2] + max(1, -(-r[3] // USER)) for r in every)
    old_end = len(t1.data) // SECTOR
    if any(any(t1.user(n)) for n in range(last, old_end)):
        raise SystemExit("sectors after the last file are not empty")
    nxt = [last]
    content = {}

    def alloc(nbytes):
        lba = nxt[0]
        nxt[0] += max(1, -(-nbytes // USER))
        return lba

    def put(data):
        lba = alloc(len(data))
        content[lba] = data
        return lba

    root_new = alloc(USER)
    info_dir = alloc(USER)
    xb_dir = alloc(USER)
    hook_lba = put(hf)
    kip = wc2_ip(sysip, text2, sym, hook_lba, len(hf), zlib.crc32(hf))
    files_root = [("0", blobs[front.OLD[0]]), (IP_NAME, kip), (MAP_NAME, bytes(xbmap))]
    files_info = [(INFO_NAME, bytes(info)), (LIB_SLOT, bytes(1))]
    files_xb = [(mkdisc.IMAGE, blobs[front.OLD[3]])]
    where = {}
    for name, data in files_root + files_info + files_xb:
        where[name] = (put(data), len(data))
    where[HOOK_NAME] = (hook_lba, len(hf))

    def pack(self_lba, size, parent_lba, parent_size, raws):
        """Directory records in sectors (none straddles a boundary), `.` and `..` first."""
        out = bytearray()
        for r in [dir_record("\x00", self_lba, size, True, date), dir_record("\x01", parent_lba, parent_size, True, date)] + raws:
            if len(out) % USER + len(r) > USER:
                out += bytes(-len(out) % USER)
            out += r
        if len(out) > size:
            raise SystemExit("directory needs %d bytes, has %d" % (len(out), size))
        return bytes(out) + bytes(size - len(out))

    # WC2/: the retail root's records, unchanged and in order, in its own sectors; the game reads them by its boot
    # directory (the switchboard's dir_fid), DATA/ through its own ".." (the retail root's LBA).
    game = []
    for r in recs:
        if r[1] in (".", ".."):
            continue
        sec = t1.user(r[5])
        game.append(bytes(sec[r[6]:r[6] + sec[r[6]]]))
    content_game = pack(root_lba, root_size, root_new, USER, game)
    raws = {n: dir_record(n, where[n][0], where[n][1], False, date) for n in [f for f, _ in files_root] + [HOOK_NAME]}
    raws[GAME_DIR] = dir_record(GAME_DIR, root_lba, root_size, True, date)
    raws[INFO_DIR] = dir_record(INFO_DIR, info_dir, USER, True, date)
    raws[mkdisc.FRONT] = dir_record(mkdisc.FRONT, xb_dir, USER, True, date)
    content[root_new] = pack(root_new, USER, root_new, USER, [raws[n] for n in sorted(raws, key=iso_key)])
    content[info_dir] = pack(info_dir, USER, root_new, USER,
                             [dir_record(n, where[n][0], where[n][1], False, date) for n, _ in files_info])
    content[xb_dir] = pack(xb_dir, USER, root_new, USER,
                           [dir_record(n, where[n][0], where[n][1], False, date) for n, _ in files_xb])

    # Path tables: the root, its three directories (in name order), then WC2's DATA (parent WC2).
    pvd = bytearray(t1.user(16))
    dirs = sorted([(GAME_DIR, root_lba), (INFO_DIR, info_dir), (mkdisc.FRONT, xb_dir)])
    game_no = 2 + [n for n, _ in dirs].index(GAME_DIR)
    entries = [("\x00", root_new, 1)] + [(n, lba, 1) for n, lba in dirs] + \
        [(r[1], r[2], game_no) for r in sorted(subdirs, key=lambda r: r[1])]
    ptl, ptm = path_table(entries, False), path_table(entries, True)
    lpt, mpt = struct.unpack("<I", pvd[140:144])[0], struct.unpack(">I", pvd[148:152])[0]
    if len(ptl) > USER or struct.unpack("<I", pvd[132:136])[0] > USER or any(pvd[144:148]) or any(pvd[152:156]):
        raise SystemExit("path table does not fit one sector, or the disc has optional path tables")

    end = nxt[0]
    t1.data = bytearray(t1.data[:last * SECTOR]) + bytearray((end + POSTGAP - last) * SECTOR)
    for n in range(16):
        t1.write_user(n, boot[n * USER:(n + 1) * USER])
    for k in range(root_size // USER):
        t1.write_user(root_lba + k, content_game[k * USER:(k + 1) * USER])
    for lba, blob in content.items():
        padded = blob + bytes(-len(blob) % USER)
        for k in range(len(padded) // USER):
            t1.write_user(lba + k, padded[k * USER:(k + 1) * USER])
    for n in range(end, end + POSTGAP):
        t1.write_user(n, bytes(USER))
    t1.write_user(lpt, ptl + bytes(USER - len(ptl)))
    t1.write_user(mpt, ptm + bytes(USER - len(ptm)))
    pvd[132:140] = struct.pack("<I", len(ptl)) + struct.pack(">I", len(ptl))
    pvd[156:156 + 34] = dir_record("\x00", root_new, USER, True, date)
    space = struct.unpack("<I", pvd[80:84])[0] + (end + POSTGAP - old_end)
    pvd[80:88] = struct.pack("<I", space) + struct.pack(">I", space)
    t1.write_user(16, bytes(pvd))

    out = Path(a.outdir)
    out.mkdir(parents=True, exist_ok=True)
    t1_name = "%s (Track 01).bin" % a.name
    (out / t1_name).write_bytes(t1.data)
    for f in files[1:]:
        if not (out / f).exists():
            link_or_copy(src.parent / f, out / f)
    with open(str(out / (a.name + ".cue")), "w", newline="\n") as f:
        f.write(src.read_text().replace('"%s"' % files[0], '"%s"' % t1_name, 1))

    front.finish(a, out / t1_name)
    check = Track(out / t1_name)
    croot = _root(check)
    first = next(r for r in records(check, *croot) if r[1] not in (".", ".."))
    assert first[1] == "0" and check.extent(*first[2:4]) == blobs[front.OLD[0]], "verify failed (our loader first)"
    gd = mkdisc.find(check, *croot, GAME_DIR)
    grecs = [r for r in records(check, gd[2], gd[3])]
    assert grecs[2][1] == "1.BIN" and grecs[2][2:4] == erec[2:4] and check.extent(*grecs[2][2:4]) == e0, \
        "verify failed (WC2/1.BIN is not the retail file at its LBA)"
    assert grecs[DATA_FID][1] == "DATA", "verify failed (WC2's record %d is not DATA)" % DATA_FID
    assert check.extent(*mkdisc.find(check, *croot, IP_NAME)[2:4]) == kip, "verify failed (WC2IP.BIN)"
    hrec = mkdisc.find(check, *croot, HOOK_NAME)
    assert hrec[2] == hook_lba and check.extent(*hrec[2:4]) == hf, "verify failed (HOOK.BIN)"
    print("WC2IP.BIN    hook_boot %d bytes at %08X, AIP jump %08X -> %08X" % (len(text2), TEXT2, EXE, sym["_hook_boot"]))
    print("HOOK.BIN     hook image %d bytes (to %08X at %08X), lba %d, crc32 %08X" % (
        len(hf), sym["_image_end"], HOOK_BASE, hook_lba, zlib.crc32(hf)))
    print("WC2/         the retail root's records, every retail file unchanged at its LBA")
    print("layout       root at %d, %d new sectors from %d, track %d -> %d sectors" % (
        root_new, end - last, last, old_end, end + POSTGAP))
    print("wrote        %s" % (out / (a.name + ".cue")))
    print("track01      md5 %s" % hashlib.md5(t1.data).hexdigest())


if __name__ == "__main__":
    main()
