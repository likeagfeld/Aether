#!/usr/bin/env python3
"""Build a copy of an online disc with the switchboard in place of AETHER/SB.BIN (or the old front end image).

  mkdisc.py SRC.cue OUTDIR [--dial '#123#' --wait '#023#'] [--direct '#127*0*0*1#' ...]
            [--name SATURN-IO] [--game-id HEX] [--image build/switchboard.bin] [--loader build/loader.bin]
            [--own-boot [--keep-retail]]
  mkdisc.py --room NEW.BIN DISC.cue OUTDIR     another room program in a finished disc (roomdisc.py)

Reads the disc's description (AETHER.DSC in the root, else the old XBMAP.BIN and GAMEINFO.BIN), appends the payload
(record inputs, library, game IP, launcher) to the switchboard, writes it over the image's extent in a new Track 01
with fresh EDC/ECC, and points a new cue at the untouched tracks (hard links where possible). Never writes to SRC.

--own-boot: the payload names the IP on the disc instead of carrying a copy, loads no library and boots our launcher
(never the disc's old one; with --keep-retail the disc's own old files stay in the tree, untouched and unreferenced); the
tree becomes own_tree's: XBAND/XBAND.BIN renamed AETHER/SB.BIN, AETHER.DSC in XBMAP.BIN's record and sector, and
GAMEINFO.BIN, and unless --keep-retail FLD_KNL.BIN, the library, the folder's other files and an emptied info
directory, gone from the tree and zeroed. The payload's game directory number is counted after that.

COVER.BIN: a zero-filled cover slot (COVER_SIZE), the last sectors of the image's old extent, named in the root
(appended, so no file id moves); the image's record still ends at the payload. The Card Manager fills it on a Lite
disc: AECV, width and height u16 BE, flags u16, 6 zero bytes, then RGB555 pixels; a Lite disc reads it from the CD.
"""

import argparse
import hashlib
import os
import re
import shutil
import struct
import sys
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))           # mkcue.py, a copy of saturn-io examples/netlink-dialtest/mkcue.py
from mkcue import mode1_sector  # noqa: E402

SECTOR = 2352
USER = 2048
PAYLOAD_FMT = ">4sIIHBB32s24s24s96s12sIII"
FILES_SIZE = 28             # --own-boot: "AOF1", the IP's, library's and launcher's lba and size (sb/main.c fd_files_t)
COVER_SIZE = 53248          # 26 sectors: a 16-byte header and 160x160 (or 128x200) RGB555, the menu's ART.PAK hero


class Track:
    def __init__(self, path):
        self.path = path
        self.data = bytearray(Path(path).read_bytes())

    def user(self, lba):
        o = lba * SECTOR + 16
        return bytes(self.data[o:o + USER])

    def extent(self, lba, size):
        out = bytearray()
        n = lba
        while len(out) < size:
            out += self.user(n)
            n += 1
        return bytes(out[:size])

    def write_user(self, lba, user):
        assert len(user) == USER
        self.data[lba * SECTOR:(lba + 1) * SECTOR] = mode1_sector(lba, user)


def records(track, lba, size):
    """Directory records in on-disc order: (index, name, lba, size, is_dir, sector, offset)."""
    raw = track.extent(lba, size)
    i = idx = 0
    while i < len(raw):
        n = raw[i]
        if n == 0:
            i = (i // USER + 1) * USER
            continue
        e = raw[i:i + n]
        name = e[33:33 + e[32]]
        name = {b"\x00": ".", b"\x01": ".."}.get(name, name.decode("ascii", "replace").split(";")[0])
        yield (idx, name, struct.unpack("<I", e[2:6])[0], struct.unpack("<I", e[10:14])[0],
               bool(e[25] & 2), lba + i // USER, i % USER)
        idx += 1
        i += n


def find(track, dlba, dsize, name):
    for r in records(track, dlba, dsize):
        if r[1].upper() == name.upper():
            return r
    raise SystemExit("not found on disc: %s" % name)


# Library data only Sega's own front end reads; the switchboard replaces it, so a disc built from retail need not carry it.
UNREAD = ("XBAND/XBAND.DAT", "XBAND/DRAMDB.BIN")
UNREAD_DIRS = ("XBAND/THEME",)


def _user(t, lba):
    return bytes(t[lba * SECTOR + 16:lba * SECTOR + 16 + USER])


def iso_extents(t):
    """({path: (lba, size)} of every file, {every sector the volume uses}) of a Track 01's bytes."""
    pvd = _user(t, 16)
    if pvd[1:6] != b"CD001":
        raise SystemExit("Track 01 is not ISO 9660")
    used = set(range(16))
    lba = 16
    while lba < len(t) // SECTOR:
        used.add(lba)
        if _user(t, lba)[0] == 255:
            break
        lba += 1
    pt_size = struct.unpack_from("<I", pvd, 132)[0]
    for at, fmt in ((140, "<I"), (144, "<I"), (148, ">I"), (152, ">I")):
        p = struct.unpack_from(fmt, pvd, at)[0]
        if p:
            used.update(range(p, p + -(-pt_size // USER)))
    files = {}

    def walk(lba, size, path, depth):
        if depth > 16:
            return
        used.update(range(lba, lba + -(-size // USER)))
        raw = b"".join(_user(t, lba + k) for k in range(-(-size // USER)))[:size]
        i = 0
        while i < len(raw):
            n = raw[i]
            if n == 0:
                i = (i // USER + 1) * USER
                continue
            e = raw[i:i + n]
            i += n
            name = e[33:33 + e[32]]
            if name in (b"\x00", b"\x01") or n < 34:
                continue
            name = name.decode("latin-1").split(";")[0].upper()
            el, es = struct.unpack_from("<I", e, 2)[0], struct.unpack_from("<I", e, 10)[0]
            if e[25] & 2:
                walk(el, es, path + name + "/", depth + 1)
            else:
                files[path + name] = (el, es)
                used.update(range(el, el + -(-es // USER)))

    walk(struct.unpack_from("<I", pvd, 158)[0], struct.unpack_from("<I", pvd, 166)[0], "", 0)
    return files, used


def unread_sectors(t):
    """{lba: what} of the sectors nothing on a switchboard disc reads: UNREAD's files and the old XBAND.BIN contents
    left past its record, never a sector another file also names (mkbomb.py moves H2HLIBUS.BIN into a THEME file)."""
    files, used = iso_extents(t)
    out, other = {}, set()
    for path, (lba, size) in files.items():
        mine = range(lba, lba + -(-size // USER))
        if path in UNREAD or any(path.startswith(d) for d in UNREAD_DIRS):
            out.update((k, path) for k in mine)
        else:
            other.update(mine)
    for k in other:
        out.pop(k, None)
    if image_path(files):
        lba, size = files[image_path(files)]
        k = lba + -(-size // USER)
        while k < len(t) // SECTOR and k not in used:
            out.setdefault(k, "(past the image)")
            k += 1
    return out


def cover_at(blob_len, extent):
    """COVER.BIN's offset in the image's extent: its last COVER_SIZE bytes; SystemExit when the payload reaches them."""
    at = extent // USER * USER - COVER_SIZE
    if -(-blob_len // USER) * USER > at:
        raise SystemExit("the image's extent (%d bytes) has no room for COVER.BIN after the switchboard (%d bytes)"
                         % (extent, blob_len))
    return at


def cover_clashes(files, lba):
    """The files (iso_extents) other than the image with a sector in COVER.BIN's slot at lba; a .CDA record names an
    audio track, not data here."""
    n = COVER_SIZE // USER
    return sorted(p for p, (fl, fs) in files.items() if p != image_path(files) and not p.endswith(".CDA")
                  and fl < lba + n and fl + max(1, -(-fs // USER)) > lba)


def append_record(track, dlba, dsize, name, lba, size, like):
    """Appends a file record to directory (dlba, dsize)'s last sector, dated as the record like (raw bytes)."""
    n = name.encode("ascii")
    rec = bytearray(33 + len(n) + (len(n) + 1) % 2)
    rec[0] = len(rec)
    rec[2:10] = struct.pack("<I", lba) + struct.pack(">I", lba)
    rec[10:18] = struct.pack("<I", size) + struct.pack(">I", size)
    rec[18:25] = like[18:25]
    rec[28:32] = b"\x01\x00\x00\x01"
    rec[32] = len(n)
    rec[33:33 + len(n)] = n
    last = dlba + -(-dsize // USER) - 1
    sec = bytearray(track.user(last))
    i = 0
    while i < USER and sec[i]:
        i += sec[i]
    if i + len(rec) > USER:
        raise SystemExit("the directory at %d has no room for %s" % (dlba, name))
    sec[i:i + len(rec)] = rec
    track.write_user(last, bytes(sec))


LOADER_ADDR = 0x00280000      # the IP's first read: root file `0`
LOADER_SLOT = 4 * USER        # the sectors a layout keeps for it, whatever its record says


def put_loader(track, loader):
    """Our loader (build/loader.bin) as root file `0`, the rest of the old file's sectors zeroed unless another file
    names them; SystemExit unless the IP reads `0` to LOADER_ADDR and `0` is the root's first file. Room: the old
    file's sectors, and the empty ones after them that nothing names, up to LOADER_SLOT."""
    if struct.unpack(">I", track.user(0)[0xF0:0xF4])[0] != LOADER_ADDR:
        raise SystemExit("the IP's first read is not %08X: no loader to replace" % LOADER_ADDR)
    pvd = track.user(16)
    root = struct.unpack("<I", pvd[158:162])[0], struct.unpack("<I", pvd[166:170])[0]
    first = next(r for r in records(track, *root) if r[1] not in (".", ".."))
    if first[1] != "0" or first[4]:
        raise SystemExit("the root's first file is %s, not 0" % first[1])
    _, _, lba, size, _, rsec, roff = first
    n, used = -(-size // USER), iso_extents(track.data)[1]
    while n < LOADER_SLOT // USER and lba + n not in used and (lba + n) * SECTOR < len(track.data) and \
            not any(track.user(lba + n)):
        n += 1
    if len(loader) > n * USER:
        raise SystemExit("the loader (%d bytes) is bigger than 0's %d sectors" % (len(loader), n))
    others = set()
    for path, (fl, fs) in iso_extents(track.data)[0].items():
        if path != "0":
            others.update(range(fl, fl + -(-fs // USER)))
    body = loader + bytes(n * USER - len(loader))
    for k in range(n):
        if k * USER < len(loader) or lba + k not in others:
            track.write_user(lba + k, body[k * USER:(k + 1) * USER])
    sec = bytearray(track.user(rsec))
    sec[roff + 10:roff + 18] = struct.pack("<I", len(loader)) + struct.pack(">I", len(loader))
    track.write_user(rsec, bytes(sec))


def cstr(b):
    return b.split(b"\x00", 1)[0].decode("ascii")


DESC_NAME = "AETHER.DSC"
DESC_MAGIC = "AETHER DISC 1"
DESC_KEYS = ("title", "id", "game", "info", "ip", "track", "lib", "launcher")   # lib in info/, launcher in the root


def desc_text(d):
    """AETHER.DSC's bytes: the magic line, then `key value` lines; "-" is no info directory / library / our launcher."""
    val = dict(d, id="%08X" % d["id"], track=str(d["track"]), info=d["info"] or "-", lib=d["lib"] or "-",
               launcher=d["launcher"] or "-")
    return ("\n".join([DESC_MAGIC] + ["%s %s" % (k, val[k]) for k in DESC_KEYS]) + "\n").encode("ascii")


def desc_parse(raw):
    lines = raw.decode("ascii").splitlines()
    if not lines or lines[0] != DESC_MAGIC:
        raise SystemExit("%s does not start %r" % (DESC_NAME, DESC_MAGIC))
    d = dict(ln.split(" ", 1) for ln in lines[1:] if ln)
    if sorted(d) != sorted(DESC_KEYS):
        raise SystemExit("%s has %s, not %s" % (DESC_NAME, sorted(d), list(DESC_KEYS)))
    d["id"], d["track"] = int(d["id"], 16), int(d["track"])
    d["info"], d["lib"], d["launcher"] = (None if d[k] == "-" else d[k] for k in ("info", "lib", "launcher"))
    return d


def disc_desc(track, root):
    """(description, its source bytes for the match id, the old files it came from): AETHER.DSC, or else the old
    XBMAP.BIN and the GAMEINFO.BIN it names (the fallback for discs laid out before the description)."""
    names = {r[1].upper(): r for r in records(track, *root)}
    if DESC_NAME in names:
        raw = track.extent(*names[DESC_NAME][2:4])
        return desc_parse(raw), raw, []
    xbmap = track.extent(*find(track, *root, "XBMAP.BIN")[2:4])
    game_dir, info_dir, info_file = (cstr(xbmap[4 + 16 * k:20 + 16 * k]) for k in range(3))
    info_rec = find(track, *root, info_dir)
    gameinfo = track.extent(*find(track, info_rec[2], info_rec[3], info_file)[2:4])
    assert len(gameinfo) == 288, "GAMEINFO must be 288 bytes"
    d = dict(title=cstr(gameinfo[8:72]), id=struct.unpack(">I", gameinfo[0:4])[0], game=game_dir, info=info_dir,
             ip=cstr(gameinfo[0xC8:0xD8]), track=xbmap[52], lib=cstr(gameinfo[0xD8:0xE8]), launcher="FLD_KNL.BIN")
    return d, gameinfo, [("", "XBMAP.BIN"), (info_dir, info_file)]


def root_of(track):
    pvd = track.user(16)
    return struct.unpack("<I", pvd[158:162])[0], struct.unpack("<I", pvd[166:170])[0]


FRONT, IMAGE = "AETHER", "SB.BIN"           # the switchboard image's folder and file on a disc we lay out
OLD_FRONT, OLD_IMAGE = "XBAND", "XBAND.BIN"     # the old names, read when the new ones are not there


def front_image(track, root=None):
    """(folder record, image record): AETHER/SB.BIN, else XBAND/XBAND.BIN; SystemExit if neither is on the disc."""
    names = {r[1].upper(): r for r in records(track, *(root or root_of(track))) if r[4]}
    for d in (FRONT, OLD_FRONT):
        imgs = {r[1].upper(): r for r in records(track, *names[d][2:4]) if not r[4]} if d in names else {}
        for f in (IMAGE, OLD_IMAGE):
            if f in imgs:
                return names[d], imgs[f]
    raise SystemExit("no %s/%s or %s/%s on the disc" % (FRONT, IMAGE, OLD_FRONT, OLD_IMAGE))


def image_path(files):
    """The image's path in iso_extents' files, or None."""
    return next((p for p in (FRONT + "/" + IMAGE, OLD_FRONT + "/" + OLD_IMAGE) if p in files), None)


def raw_records(track, dlba, dsize):
    """(record, its raw bytes) of directory (dlba, dsize) in on-disc order."""
    for r in records(track, dlba, dsize):
        sec = track.user(r[5])
        yield r, bytes(sec[r[6]:r[6] + sec[r[6]]])


def renamed(raw, name, size=None):
    """raw (a directory record) named name (with ;1 for a file), its system use bytes kept; size: a new data length."""
    n, old = name.encode("ascii"), raw[32]
    new = bytearray(raw[:33]) + n + bytes((len(n) + 1) % 2) + raw[33 + old + (old + 1) % 2:]
    new[0], new[32] = len(new), len(n)
    if size is not None:
        new[10:18] = struct.pack("<I", size) + struct.pack(">I", size)
    return bytes(new)


def write_dir(track, dlba, dsize, raws):
    """Packs raws ("." and ".." first) into the directory's own sectors, none across a sector boundary."""
    out = bytearray()
    for rr in raws:
        if len(out) % USER + len(rr) > USER:
            out += bytes(-len(out) % USER)
        out += rr
    n = -(-dsize // USER)
    if len(out) > n * USER:
        raise SystemExit("the directory at %d has no room for its records" % dlba)
    out += bytes(n * USER - len(out))
    for k in range(n):
        track.write_user(dlba + k, bytes(out[k * USER:(k + 1) * USER]))


def path_tables(track):
    """Rewrites the PVD's path tables (and their size) from the directory tree."""
    pvd = bytearray(track.user(16))
    order, parent = [("\x00", root_of(track)[0], 1)], {root_of(track)[0]: 1}
    level = [root_of(track)]
    while level:
        nxt = []
        for dlba, dsize in level:
            subs = sorted(((r[1], r[2], r[3]) for r in records(track, dlba, dsize) if r[4] and r[1] not in (".", "..")),
                          key=lambda d: iso_key(d[0]))
            for name, lba, size in subs:
                order.append((name, lba, parent[dlba]))
                parent[lba] = len(order)
                nxt.append((lba, size))
        level = nxt
    for at, big in ((140, False), (144, False), (148, True), (152, True)):
        lba = struct.unpack_from(">I" if big else "<I", pvd, at)[0]
        if not lba:
            continue
        tab = b"".join(bytes([len(n.encode()), 0]) + struct.pack(">I" if big else "<I", lb) +
                       struct.pack(">H" if big else "<H", par) + n.encode() + bytes(len(n.encode()) & 1)
                       for n, lb, par in order)
        old = struct.unpack_from("<I", pvd, 132)[0]
        if -(-len(tab) // USER) > -(-old // USER):
            raise SystemExit("the path table grows past its sectors")
        tab += bytes(-len(tab) % USER)
        for k in range(len(tab) // USER):
            track.write_user(lba + k, tab[k * USER:(k + 1) * USER])
    size = sum(8 + len(n.encode()) + (len(n.encode()) & 1) for n, _, _ in order)
    pvd[132:140] = struct.pack("<I", size) + struct.pack(">I", size)
    track.write_user(16, bytes(pvd))


def iso_key(name):
    base, _, ext = name.partition(".")
    return base.encode().ljust(32, b" "), ext.encode().ljust(32, b" ")


def own_tree(track, desc, old_desc, keep):
    """The tree of an --own-boot disc, in place, idempotent: the front-end folder and image renamed AETHER/SB.BIN, the
    old map's record and sector AETHER.DSC, and gone from the tree (their sectors zeroed unless another file names them):
    the old game-info file, and unless keep the launcher, the library, the folder's other files and an info directory
    left empty. Rewrites the path tables; returns the description AETHER.DSC now holds."""
    root = root_of(track)
    fdir, img = front_image(track, root)
    front = fdir[1].upper()
    info = (desc["info"] or "").upper()
    files, _ = iso_extents(track.data)
    drop = set()
    if old_desc:
        drop.add("%s/%s" % (old_desc[1][0].upper(), old_desc[1][1].upper()))
    if not keep:
        drop |= {p for p in [desc["launcher"] and desc["launcher"].upper(),
                             desc["lib"] and info and "%s/%s" % (info, desc["lib"].upper())] if p}
        drop |= {p for p in files if p.startswith(front + "/") and p != front + "/" + img[1].upper()}
    drop_dirs = {k for k in (r[1].upper() for r in records(track, *fdir[2:4]) if r[4] and r[1] not in (".", ".."))
                 if not keep}
    if info and info != front and not any(p.startswith(info + "/") and p not in drop for p in files):
        drop_dirs.add(info)
    gone = set()
    for p in drop:
        if p in files:
            lb, sz = files[p]
            gone.update(range(lb, lb + -(-sz // USER)))
    for r in records(track, *root):
        if r[4] and r[1].upper() == info and info in drop_dirs:
            gone.update(range(r[2], r[2] + -(-r[3] // USER)))
    for r in records(track, *fdir[2:4]):
        if r[4] and r[1].upper() in drop_dirs and r[1] not in (".", ".."):
            gone.update(range(r[2], r[2] + -(-r[3] // USER)))
    under = tuple(d + "/" for d in drop_dirs if d == info) + tuple(front + "/" + d + "/" for d in drop_dirs)
    others = set()
    for p, (lb, sz) in files.items():
        if p not in drop and not p.startswith(under):
            others.update(range(lb, lb + -(-sz // USER)))
    for k in sorted(gone - others):
        track.write_user(k, bytes(USER))

    final = dict(desc, info=desc["info"] if info and info not in drop_dirs else None,
                 lib=None, launcher=None)     # no library is loaded; the launcher is always ours
    if final["info"] and info == front:
        final["info"] = FRONT
    body = desc_text(final)
    if len(body) > USER:
        raise SystemExit("%s is %d bytes, more than a sector" % (DESC_NAME, len(body)))
    old_map = old_desc[0][1].upper() if old_desc else DESC_NAME
    raws = []
    for r, raw in raw_records(track, *root):
        name = r[1].upper()
        if name == old_map and not r[4]:
            for k in range(r[2], r[2] + max(1, -(-r[3] // USER))):
                track.write_user(k, bytes(USER))
            track.write_user(r[2], body + bytes(USER - len(body)))
            raw = renamed(raw, DESC_NAME + ";1", len(body))
        elif (not r[4] and name in drop) or (r[4] and name == info and info in drop_dirs):
            continue
        elif r[4] and name == front:
            raw = renamed(raw, FRONT)
        raws.append(raw)
    write_dir(track, *root, raws)
    fdir, img = front_image(track, root)
    raws = []
    for r, raw in raw_records(track, *fdir[2:4]):
        name = front + "/" + r[1].upper()
        if r[1] in (".", ".."):
            pass
        elif name in drop or (r[4] and r[1].upper() in drop_dirs):
            continue
        elif r[2:4] == img[2:4] and not r[4]:
            raw = renamed(raw, IMAGE + ";1")
        raws.append(raw)
    write_dir(track, *fdir[2:4], raws)
    if final["info"] and info != front:
        irec = find(track, *root, info)
        write_dir(track, *irec[2:4], [raw for r, raw in raw_records(track, *irec[2:4])
                                       if "%s/%s" % (info, r[1].upper()) not in drop])
    path_tables(track)
    return final


def parse_cue(cue):
    files = re.findall(r'FILE\s+"([^"]+)"', Path(cue).read_text())
    if not files:
        raise SystemExit("no FILE lines in %s" % cue)
    return files


def link_or_copy(src, dst):
    """A read-only file is copied: a link would be read-only too, and in the way when the disc is built again."""
    try:
        if not os.stat(src).st_mode & 0o200:
            raise OSError
        os.link(src, dst)
    except OSError:
        shutil.copyfile(src, dst)


def cue_sheet(cue):
    """(lines before the first FILE, files): each file {name, tracks}, each track {no, mode, size, idx, other}."""
    head, files = [], []
    for line in Path(cue).read_text(errors="replace").splitlines():
        w = line.strip()
        if not w:
            continue
        m = re.match(r'FILE\s+"([^"]+)"', w) or re.match(r"FILE\s+(\S+)", w)
        if m:
            files.append(dict(name=m.group(1), tracks=[]))
            continue
        if not files:
            head.append(w)
            continue
        m = re.match(r"TRACK\s+(\d+)\s+(\S+)", w)
        if m:
            mode = m.group(2).upper()
            files[-1]["tracks"].append(dict(no=int(m.group(1)), mode=mode, idx=[], other=[],
                                            size=2048 if mode in ("MODE1/2048", "MODE2/2048") else SECTOR))
            continue
        if not files[-1]["tracks"]:
            raise SystemExit("%s: %r before the file's first TRACK" % (cue, w))
        m = re.match(r"INDEX\s+(\d+)\s+(\d+):(\d+):(\d+)", w)
        if m:
            mm, ss, ff = (int(x) for x in m.groups()[1:])
            files[-1]["tracks"][-1]["idx"].append((int(m.group(1)), (mm * 60 + ss) * 75 + ff))
        else:
            files[-1]["tracks"][-1]["other"].append(w)
    if not files or not files[0]["tracks"]:
        raise SystemExit("no FILE/TRACK lines in %s" % cue)
    return head, files


def _cuts(cue, f):
    """[(track, first byte, end byte)] of each track in file f, cut the way Redump's per-track files cut a disc."""
    size = (Path(cue).parent / f["name"]).stat().st_size
    out = []
    for k, t in enumerate(f["tracks"]):
        if not t["idx"]:
            raise SystemExit("%s: track %d has no INDEX" % (cue, t["no"]))
        start = t["idx"][0][1] * t["size"]
        end = f["tracks"][k + 1]["idx"][0][1] * t["size"] if k + 1 < len(f["tracks"]) and f["tracks"][k + 1]["idx"] \
            else size
        if not 0 <= start < end <= size:
            raise SystemExit("%s: track %d's INDEX lines do not fit %s" % (cue, t["no"], f["name"]))
        out.append((t, start, end))
    if out[0][1]:
        raise SystemExit("%s: %s has %d bytes before track %d's first INDEX" % (cue, f["name"], out[0][1],
                                                                                 out[0][0]["no"]))
    return out


def track01(cue):
    """(path, first byte, length) of Track 01's bytes, the same as Redump's (Track 01).bin."""
    _, files = cue_sheet(cue)
    t, start, end = _cuts(cue, files[0])[0]
    return Path(cue).parent / files[0]["name"], start, end - start


def track01_md5(cue):
    path, start, n = track01(cue)
    h = hashlib.md5()
    with open(str(path), "rb") as f:
        f.seek(start)
        while n:
            b = f.read(min(n, 1 << 20))
            if not b:
                raise SystemExit("%s: ends inside Track 01" % path)
            h.update(b)
            n -= len(b)
    return h.hexdigest()


def needs_split(cue):
    """True for a cue with a FILE holding more than one track (one .bin for the whole disc)."""
    return any(len(f["tracks"]) > 1 for f in cue_sheet(cue)[1])


def split_cue(cue, outdir):
    """Write cue's disc to outdir as Redump lays it out (one .bin per track); returns the new cue."""
    head, files = cue_sheet(cue)
    parts = [p for f in files for p in ((f, t, a, b) for t, a, b in _cuts(cue, f))]
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    stem = Path(cue).stem
    width = 2 if len(parts) >= 10 else 1
    lines = list(head)
    for f, t, a, b in parts:
        name = "%s (Track %0*d).bin" % (stem, width, t["no"])
        src, dst = Path(cue).parent / f["name"], out / name
        if a == 0 and b == src.stat().st_size:
            link_or_copy(src, dst)
        else:
            with open(str(src), "rb") as i, open(str(dst), "wb") as o:
                i.seek(a)
                n = b - a
                while n:
                    chunk = i.read(min(n, 1 << 20))
                    if not chunk:
                        raise SystemExit("%s: ends inside track %d" % (src, t["no"]))
                    o.write(chunk)
                    n -= len(chunk)
        base = a // t["size"]
        lines += ['FILE "%s" BINARY' % name, "  TRACK %02d %s" % (t["no"], t["mode"])]
        lines += ["    " + o for o in t["other"]]
        lines += ["    INDEX %02d %02d:%02d:%02d" % (i, (s - base) // 4500, (s - base) // 75 % 60, (s - base) % 75)
                  for i, s in t["idx"]]
    new = out / Path(cue).name
    with open(str(new), "w", newline="\r\n") as f:
        f.write("\n".join(lines) + "\n")
    return new


def payload_extra(blob, end):
    """Bytes of a payload past PAYLOAD_FMT (which ends at end): FDP3 the mailbox, FDP4 then save_tail, FDP5 with its
    default; None if it runs past the blob (helper/sbhelper.py's payload_extra is the same)."""
    magic = blob[end - struct.calcsize(PAYLOAD_FMT):][:4]
    if magic == b"FDP5":
        if end + 24 > len(blob):
            return None
        return 24 + -(-struct.unpack(">H", blob[end + 22:end + 24])[0] // 4) * 4
    return {b"FDP2": 0, b"FDP3": 4, b"FDP4": 24}.get(magic)

def bup_dir(name, comment, data, language=0, date=0):
    """An SBL BupDir (name 12, comment 11, language, date, datasize, blocksize, pad) for data, as bupraw.c reads one."""
    return (name.encode("ascii")[:11].ljust(12, b"\0") + comment.encode("ascii")[:10].ljust(11, b"\0") +
            struct.pack(">BIIHH", language, date, len(data), 0, 0))


def save_tail(spec, default=None):
    """The payload's save block after the mailbox: NAME 12, ADDR u32, MAX u16, the default's length u16, then the
    default (a BupDir and data, FDP5) padded to 4."""
    name, addr, smax = spec.split(":")
    name, addr, smax = name.encode("ascii"), int(addr, 16), int(smax, 16)
    if not 0 < len(name) <= 11:
        raise SystemExit("save name must be 1-11 characters: %r" % name)
    default = default or b""
    if default:
        if not 36 <= len(default) <= 36 + smax:
            raise SystemExit("the save's default is %d bytes: a 36-byte BupDir and at most %d data bytes" % (len(default), smax))
        if default[:12] != name.ljust(12, b"\0"):
            raise SystemExit("the save's default is named %r, not %r" % (default[:11].rstrip(b"\0"), name))
        if struct.unpack(">I", default[28:32])[0] != len(default) - 36:
            raise SystemExit("the save's default BupDir gives a data size other than its own")
    return name.ljust(12, b"\0") + struct.pack(">IHH", addr, smax, len(default)) + default + b"\0" * (-len(default) % 4)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cue")
    ap.add_argument("outdir")
    ap.add_argument("--dial", help="matchmaking dial number (default: the old image's #1nn#)")
    ap.add_argument("--wait", help="matchmaking wait number (default: #0nn# for that route)")
    ap.add_argument("--direct", action="append", default=[], help="extra dial numbers (C, X, Y, Z)")
    ap.add_argument("--name", default="SATURN-IO")
    ap.add_argument("--title", help="the title players see and the helper matches on (at most 24 characters; default: "
                    "GAMEINFO's)")
    ap.add_argument("--game-id", help="hex ID that SIOF and AT*NLG= carry (default: CRC32 of the game's files)")
    ap.add_argument("--image", default=str(HERE.parent / "sb" / "build" / "switchboard.bin"))
    ap.add_argument("--mailbox", help="hex address where a lockstep launch leaves START's seed for the game's hook "
                                      "(default 06005FFC; the session seed goes in the word before it)")
    ap.add_argument("--zero-unread", action="store_true", help="zero the sectors nothing reads (unread_sectors): for a "
                                                                  "disc laid out from retail with lib/'s files")
    ap.add_argument("--save", help="NAME:ADDR:MAX (hex): a lockstep session shares the host's backup RAM save NAME; "
                                   "the switchboard leaves it at ADDR for the game's hook, at most MAX data bytes "
                                   "(needs --mailbox)")
    ap.add_argument("--loader", help="FILE (sb/build/loader.bin): our loader as root file `0`, in place of the old one")
    ap.add_argument("--own-boot", action="store_true", help="the payload names the disc's files; our launcher, no "
                    "library, AETHER.DSC (see above)")
    ap.add_argument("--keep-retail", action="store_true", help="--own-boot keeps the disc's own old files, untouched and "
                    "unreferenced (no library is loaded, the launcher is ours)")
    ap.add_argument("--save-default", help="FILE: a BupDir (36 bytes) and data the host shares when it has no save "
                                           "NAME (bup_dir() makes one; needs --save)")
    ap.add_argument("--adapter", metavar="HOOK.BIN", help="the game's built hook: the disc also gets what its room program needs "
                    "to start it on the WiFi adapter (adapterfile.py)")
    ap.add_argument("--room", metavar="NEW.BIN", help="put this room program in a finished online disc, no other option "
                    "(roomdisc.py: exit code 3 when it is there already)")
    a = ap.parse_args()
    if a.room:
        if any(v != ap.get_default(k) for k, v in vars(a).items() if k not in ("cue", "outdir", "room")):
            ap.error("--room takes no other option")
        import roomdisc
        sys.exit(roomdisc.update(a.room, a.cue, a.outdir))
    if len(a.direct) > 4:
        raise SystemExit("at most four --direct numbers")
    if len(a.direct) > 3 and a.own_boot and a.mailbox:
        raise SystemExit("at most three --direct numbers on a lockstep disc: the fourth's place holds its build id")

    src_cue = Path(a.cue).resolve()
    files = parse_cue(src_cue)
    t1 = Track(src_cue.parent / files[0])

    pvd = t1.user(16)
    assert pvd[1:6] == b"CD001", "track 1 is not ISO9660"
    root_lba, root_size = struct.unpack("<I", pvd[158:162])[0], struct.unpack("<I", pvd[166:170])[0]

    desc, desc_src, old_desc = disc_desc(t1, (root_lba, root_size))
    game_dir, info_dir, track_no, game_id, title = desc["game"], desc["info"], desc["track"], desc["id"], desc["title"]
    if a.title is not None:
        if not 0 < len(a.title) <= 24 or not all(" " <= c <= "~" for c in a.title):
            raise SystemExit("--title is 1-24 printable ASCII characters: %r" % a.title)
        title = a.title
    ip_name, lib_name, fld_name = desc["ip"], desc["lib"], desc["launcher"]

    info_rec = find(t1, root_lba, root_size, info_dir) if info_dir else None
    lib_rec = find(t1, info_rec[2], info_rec[3], lib_name) if lib_name and info_rec else None
    ip_rec = find(t1, root_lba, root_size, ip_name)
    fld_rec = find(t1, root_lba, root_size, fld_name) if fld_name else None
    lib = t1.extent(*lib_rec[2:4]) if lib_rec else b""
    ip = t1.extent(*ip_rec[2:4])
    fld = t1.extent(*fld_rec[2:4]) if fld_rec else b""
    if not a.own_boot and not (lib_rec and fld_rec):
        raise SystemExit("%s names no library or launcher: only --own-boot builds it" % DESC_NAME)
    game_rec = find(t1, root_lba, root_size, game_dir)
    first = next(r for r in records(t1, game_rec[2], game_rec[3]) if not r[4])
    if a.own_boot and [r for r in records(t1, game_rec[2], game_rec[3])][2][1] != first[1]:
        raise SystemExit("%s's record 2 is not its first file: the launcher loads record 2" % game_dir)
    # GAMEINFO's ID is shared between titles (H7 and H9 both say 00010004), so match on the files.
    match_id = int(a.game_id, 16) if a.game_id else zlib.crc32(desc_src + ip + lib + t1.extent(*first[2:4]))
    if not 0 < match_id <= 0xFFFFFFFF:
        raise SystemExit("game ID must be 1..FFFFFFFF")

    if a.keep_retail and not a.own_boot:
        raise SystemExit("--keep-retail needs --own-boot")
    if a.own_boot:
        desc = own_tree(t1, desc, old_desc, a.keep_retail)
    dir_fid = find(t1, root_lba, root_size, game_dir)[0]
    xb_dir, xb = front_image(t1, (root_lba, root_size))
    _, _, xb_lba, xb_size, _, xb_rec_sector, xb_rec_off = xb
    if not (a.dial and a.wait):
        # A disc dials #1nn# and waits on #0nn#; the patched front end holds only the dial string.
        routes = set(re.findall(rb"#1([0-9]{2})#\x00", t1.extent(xb_lba, xb_size)))
        if len(routes) != 1:
            raise SystemExit("the image's route not found (%r); pass --dial and --wait" % routes)
        nn = routes.pop().decode()
        a.dial, a.wait = a.dial or "#1%s#" % nn, a.wait or "#0%s#" % nn

    def pad4(b):
        return b + b"\x00" * (-len(b) % 4)

    def field(s, n):
        b = s.encode("ascii")
        if len(b) >= n:
            raise SystemExit("too long: %r" % s)
        return b

    direct = [field(d, 24) for d in a.direct] + [b""] * (4 - len(a.direct))
    if a.save and not a.mailbox:
        raise SystemExit("--save needs --mailbox")
    if a.save_default and not a.save:
        raise SystemExit("--save-default needs --save")
    default = Path(a.save_default).read_bytes() if a.save_default else None
    ad = None
    if a.adapter:
        if not (a.own_boot and a.mailbox):
            raise SystemExit("--adapter is for a lockstep disc on our own boot chain")
        import adapterfile
        hf = next((r for r in records(t1, root_lba, root_size) if r[1] == "HOOK.BIN"), None)
        ad = adapterfile.Adapter(a.adapter, ip, (hf[2], t1.extent(*hf[2:4])) if hf else None,
                                 t1.extent(*first[2:4]))
    extra = []                          # the game's hook file for the adapter: the sectors its patch step left free behind HOOK.BIN
    if ad and ad.hookfile:
        at, n = hf[2] + -(-hf[3] // USER), -(-len(ad.hookfile) // USER)
        if (at + n) * SECTOR > len(t1.data) or not iso_extents(t1.data)[1].isdisjoint(range(at, at + n)) or any(t1.extent(at, n * USER)):
            raise SystemExit("no room for the adapter's hook file behind HOOK.BIN: its patch step needs --adapter too")
        extra = [(adapterfile.HOOKFILE, at, ad.hookfile)]
    block = ad.block(match_id, extra[0][1] if extra else 0) if ad else b""     # what the room program needs for the WiFi adapter (roomdisc.py's blocks)
    payload = struct.pack(PAYLOAD_FMT, b"FDP5" if default is not None else b"FDP4" if a.save else b"FDP3" if a.mailbox else b"FDP2",
                          game_id, match_id, dir_fid, track_no,
                          len(a.direct), title.encode("ascii")[:31], field(a.dial, 24), field(a.wait, 24),
                          b"".join(d.ljust(24, b"\x00") for d in direct),
                          field(a.name.upper(), 13)[:12], *((len(block), 0, FILES_SIZE) if a.own_boot else
                                                           (len(lib), len(ip), len(fld))))
    if a.mailbox:
        payload += struct.pack(">I", int(a.mailbox, 16))
    if a.save:
        payload += save_tail(a.save, default)
    image = Path(a.image).read_bytes()
    if block and adapterfile.READER not in image:
        raise SystemExit("--adapter needs a room program built with P2LINK=1")
    if a.own_boot:
        disc_files = b"AOF1" + struct.pack(">6I", ip_rec[2], len(ip), 0, 0, 0, 0)    # no library; our launcher
        blob = pad4(image) + payload + block + disc_files
    else:
        blob = pad4(image) + payload + pad4(lib) + pad4(ip) + pad4(fld)
    cover = cover_at(len(blob), -(-xb_size // USER) * USER)
    clash = cover_clashes(iso_extents(t1.data)[0], xb_lba + cover // USER)
    if clash:
        raise SystemExit("COVER.BIN's sectors are also %s's" % ", ".join(clash))

    # Sanity check of the sector writer against an untouched sector of the original.
    o = xb_lba * SECTOR
    if mode1_sector(xb_lba, t1.user(xb_lba)) != bytes(t1.data[o:o + SECTOR]):
        raise SystemExit("EDC/ECC rebuild does not reproduce the original sector; refusing")

    padded = blob + b"\x00" * (-len(blob) % USER)
    for k in range(len(padded) // USER):
        t1.write_user(xb_lba + k, padded[k * USER:(k + 1) * USER])
    for k in range(COVER_SIZE // USER):
        t1.write_user(xb_lba + cover // USER + k, bytes(USER))

    # Directory record: data length (both-endian) = switchboard size.
    sec = bytearray(t1.user(xb_rec_sector))
    sec[xb_rec_off + 10:xb_rec_off + 18] = struct.pack("<I", len(blob)) + struct.pack(">I", len(blob))
    t1.write_user(xb_rec_sector, bytes(sec))
    append_record(t1, root_lba, root_size, "COVER.BIN;1", xb_lba + cover // USER, COVER_SIZE,
                  sec[xb_rec_off:xb_rec_off + 33])

    for n, lba, data in extra:
        for k in range(-(-len(data) // USER)):
            t1.write_user(lba + k, data[k * USER:(k + 1) * USER].ljust(USER, b"\0"))
        append_record(t1, root_lba, root_size, n + ";1", lba, len(data), sec[xb_rec_off:xb_rec_off + 33])

    if a.loader:
        put_loader(t1, Path(a.loader).read_bytes())

    zeroed = 0
    if a.zero_unread or a.own_boot:
        for lba, what in sorted(unread_sectors(t1.data).items()):
            if (a.zero_unread or what == "(past the image)") and any(t1.user(lba)):
                t1.write_user(lba, bytes(USER))
                zeroed += 1

    body = None
    if a.own_boot and a.mailbox:        # after the last write outside the image: the ids are of the disc as it leaves
        import roomdisc
        body = roomdisc.write_ids(t1)
        blob = t1.extent(xb_lba, len(blob))

    out = Path(a.outdir)
    out.mkdir(parents=True, exist_ok=True)
    stem = src_cue.stem + " SWITCHBOARD"
    t1_name = stem + " (Track 01).bin"
    (out / t1_name).write_bytes(t1.data)
    cue_text = src_cue.read_text().replace('"%s"' % files[0], '"%s"' % t1_name, 1)
    for f in files[1:]:
        dst = out / f
        if not dst.exists():
            link_or_copy(src_cue.parent / f, dst)
    with open(str(out / (stem + ".cue")), "w", newline="\n") as f:     # LF on Windows too: same bytes everywhere
        f.write(cue_text)

    check = Track(out / t1_name)
    got = front_image(check)[1]
    assert got[3] == len(blob) and check.extent(got[2], got[3]) == blob, "verify failed"
    assert not body or (roomdisc.read_stamp(check) and roomdisc.check_disc(check) == (body, True)), "verify failed (build id)"
    cv = find(check, root_lba, root_size, "COVER.BIN")
    assert cv[2:4] == (xb_lba + cover // USER, COVER_SIZE) and not any(check.extent(*cv[2:4])), "verify failed (COVER.BIN)"
    for n, lba, data in extra:
        got = find(check, root_lba, root_size, n)
        assert got[2:4] == (lba, len(data)) and check.extent(*got[2:4]) == data, "verify failed (%s)" % n
        print("adapter  %s %d B at lba %d" % (n, len(data), lba))
    print("game     %s (id %08X), dir %s fid %d, track %d" % (title, game_id, game_dir, dir_fid, track_no))
    print("route    dial %s, wait %s" % (a.dial, a.wait))
    print("match id %08X (first game file %s)" % (match_id, first[1]))
    if a.mailbox:
        print("mailbox  %08X" % int(a.mailbox, 16))
    if a.save:
        print("save     %s%s" % (a.save, ", default %d B" % len(default) if default is not None else ""))
    if a.loader:
        lr = next(r for r in records(check, root_lba, root_size) if r[1] not in (".", ".."))
        assert check.extent(*lr[2:4]) == Path(a.loader).read_bytes(), "verify failed (loader)"
        print("loader   %s (%d bytes) as 0" % (a.loader, lr[3]))
    if a.own_boot:
        kept = "our launcher, no library%s" % (", the disc's old files kept unreferenced" if a.keep_retail else "")
        print("boot     own: %s, IP %s %d B at lba %d, %s" % (kept, ip_name, len(ip), ip_rec[2], DESC_NAME))
    else:
        print("files    %s %d B, %s %d B, %s %d B" % (lib_name, len(lib), ip_name, len(ip), fld_name, len(fld)))
    print("image    %s/%s lba %d: %d -> %d bytes (COVER.BIN at lba %d)" % (xb_dir[1], xb[1], xb_lba, xb_size, len(blob),
                                                                       xb_lba + cover // USER))
    if a.zero_unread or a.own_boot:
        print("zeroed   %d sectors nothing reads" % zeroed)
    if body:
        print("body     md5 %s, in the game's data and with the disc's ids in sector 16" % body)
    print("wrote    %s" % (out / (stem + ".cue")))
    print("track01  md5 %s" % hashlib.md5(t1.data).hexdigest())


if __name__ == "__main__":
    main()
