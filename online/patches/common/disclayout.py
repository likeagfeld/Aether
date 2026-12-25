"""What the games' mk*.py share: read a retail Track 01, check and edit its files, lay it out as an online disc, write
it beside the untouched audio tracks and check what was written. A mk*.py keeps its game's facts and edits.

The layout (cut, append what the game adds, lay_out): new sectors after the last retail file, a fresh postgap after
them, every retail file at its own sectors. A new root holds our boot files (front.py) and the game's folder, which is
the retail root in its own sectors; records of audio files past Track 01 move by as much as it grows."""

import argparse
import hashlib
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "tools"))
sys.path.insert(0, str(HERE))
import front  # noqa: E402
from mkdisc import (SECTOR, USER, Track, find, iso_key, link_or_copy, mode1_sector, parse_cue, path_tables,  # noqa: E402
                    raw_records, records, root_of)

LOADER_ADDR = 0x00280000
IP_FIRST_READ = 0xF0
POSTGAP = 150
# Sega's eight area code blocks, JTUBKAEL, as classic ports' boot IPs carry them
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


def u32(b, off):
    return struct.unpack_from(">I", b, off)[0]


def put32(b, off, v):
    struct.pack_into(">I", b, off, v)


def both(v):
    """An ISO 9660 both-endian 32-bit field."""
    return struct.pack("<I", v) + struct.pack(">I", v)


def parse_args(hook, name, plain, argv=None):
    """A patch step's command line; hook: its default hook.bin, name: the output's, plain: what --plain makes."""
    ap = argparse.ArgumentParser()
    ap.add_argument("cue")
    ap.add_argument("outdir")
    ap.add_argument("--hook", default=str(hook))
    ap.add_argument("--name", default=name)
    front.args(ap)
    ap.add_argument("--plain", action="store_true", help=plain)
    return ap.parse_args(argv)


def md5(data):
    return hashlib.md5(data).hexdigest()


def sectors(nbytes):
    return max(1, -(-nbytes // USER))


def symbols(path):
    out = {}
    for line in Path(path).read_text().splitlines():
        w = line.split()
        if len(w) == 3:
            out[w[2]] = int(w[0], 16)
    return out


def split_hook(hook, sym):
    """build/hook.bin (hook.mk TEXT2) -> (.text+.data, .text2)."""
    n2 = sym["_text2_end"] - sym["_text2"]
    tail = hook[:len(hook) - n2]
    if n2 <= 0 or len(tail) > sym["_image_end"] - sym["_hook_start"] or len(hook) <= n2:
        raise SystemExit("hook.bin does not match its hook.sym (.text2 %d bytes, image %d)" % (
            n2, sym["_image_end"] - sym["_hook_start"]))
    return tail, hook[len(hook) - n2:]


def dir_record(name, lba, size, is_dir, date):
    ident = name.encode() if name in ("\x00", "\x01") else (name + ("" if is_dir else ";1")).encode()
    n = 33 + len(ident)
    n += n & 1
    rec = bytearray(n)
    rec[0] = n
    rec[2:10] = both(lba)
    rec[10:18] = both(size)
    rec[18:25] = date
    rec[25] = 2 if is_dir else 0
    rec[28:32] = struct.pack("<H", 1) + struct.pack(">H", 1)
    rec[32] = len(ident)
    rec[33:33 + len(ident)] = ident
    return bytes(rec)


def pack_dir(self_lba, size, parent_lba, parent_size, raws, date):
    """A directory's bytes: `.` and `..`, then raws; no record straddles a sector boundary."""
    out = bytearray()
    for r in [dir_record("\x00", self_lba, size, True, date), dir_record("\x01", parent_lba, parent_size, True, date)] + raws:
        if len(out) % USER + len(r) > USER:
            out += bytes(-len(out) % USER)
        out += r
    if len(out) > size:
        raise SystemExit("directory needs %d bytes, has %d" % (len(out), size))
    return bytes(out) + bytes(size - len(out))


def write_at(t1, lba, data):
    """data over the sectors from lba, the last one zero-filled, with fresh EDC/ECC."""
    data = bytes(data) + bytes(-len(data) % USER)
    for k in range(len(data) // USER):
        t1.write_user(lba + k, data[k * USER:(k + 1) * USER])


def rewrite_file(t1, rec, data):
    """Write data over a file's extent (must fit its sectors) and set its directory size."""
    _, _, lba, size, _, rsec, roff = rec
    if len(data) > -(-size // USER) * USER:
        raise SystemExit("%s: %d bytes do not fit the extent" % (rec[1], len(data)))
    write_at(t1, lba, data)
    sec = bytearray(t1.user(rsec))
    sec[roff + 10:roff + 18] = both(len(data))
    t1.write_user(rsec, bytes(sec))


def patch_lits(blob, base, lits, sym, error="literal at %08X is not %08X"):
    """lits: (address, stock value, hook symbol) each; every stock value is checked before any is written."""
    for addr, stock, _ in lits:
        if u32(blob, addr - base) != stock:
            raise SystemExit(error % (addr, stock))
    for addr, _, name in lits:
        put32(blob, addr - base, sym[name])


def print_lits(fname, lits, sym):
    for addr, stock, name in lits:
        print("%-12s literal %08X: %08X -> %08X (%s)" % (fname, addr, stock, sym[name], name[1:]))


def put_hook(ip, off, hook, empty_from=None):
    """The hook into the IP's tail, which must be empty from empty_from (default: the hook's own place) on."""
    if any(ip[off if empty_from is None else empty_from:]):
        raise SystemExit("IP tail is not empty")
    ip[off:off + len(hook)] = hook


def all_areas_ip(ip):
    """Sectors 0-15 from the retail ones: the header with area JTUBKAEL, IP size 0x1000 and first read our loader's, the
    retail security code, the eight area codes and a jump to our loader."""
    s = bytearray(0x8000)
    s[0:0xE00] = ip[0:0xE00]
    s[0x40:0x50] = b"JTUBKAEL".ljust(16)
    put32(s, 0xE0, 0x1000)
    put32(s, IP_FIRST_READ, LOADER_ADDR)
    s[0xE00:0xF00] = AREAS
    s[0xF00:0xF00 + len(BOOT_AIP)] = BOOT_AIP
    return bytes(s)


def boot_info(blobs, game_dir, info_dir, ip_file, game_id, title):
    """(XBMAP.BIN, GAMEINFO.BIN), which own_tree turns into AETHER.DSC."""
    xbmap = bytearray(68)
    xbmap[0:4] = blobs["XBMAP.BIN"][0:4]
    for k, s in enumerate((game_dir, info_dir, "GAMEINFO.BIN")):
        xbmap[4 + 16 * k:4 + 16 * k + len(s)] = s.encode()
    info = bytearray(blobs["GAMEINFO.BIN"])
    put32(info, 0, game_id)
    info[8:72] = title.encode().ljust(64, b"\x00")
    info[0x48:0xC8] = bytes(0x80)
    for off, s in ((0xC8, ip_file), (0xD8, "XBLIBNET.BIN"), (0xE8, "XBLIBNET.BIN")):
        info[off:off + 16] = s.encode().ljust(16, b"\x00")
    return bytes(xbmap), bytes(info)


class Disc:
    """A disc by its cue: Track 01 (t1, edited in place), its root directory and volume date."""

    def __init__(self, cue):
        self.cue = Path(cue).resolve()
        self.files = parse_cue(self.cue)
        self.t1 = Track(self.cue.parent / self.files[0])
        self.root = root_of(self.t1)
        self.date = bytes(self.t1.user(self.root[0])[18:25])
        self.old_end = self.sectors()

    def dir(self, name):
        """(lba, size) of a folder, by its path; the root for None."""
        d = self.root
        for part in name.split("/") if name else ():
            d = find(self.t1, *d, part)[2:4]
        return d

    def record(self, name, folder=None):
        """The directory record of a file or folder, name its path from folder (default: the root)."""
        path = "/".join(p for p in (folder, name) if p).rpartition("/")
        return find(self.t1, *self.dir(path[0]), path[2])

    def file(self, name, folder=None):
        """(the file's directory record, its bytes)."""
        rec = self.record(name, folder)
        return rec, bytearray(self.t1.extent(*rec[2:4]))

    def entries(self, folder=None):
        """The folder's records but `.` and `..`."""
        return [r for r in records(self.t1, *self.dir(folder)) if r[1] not in (".", "..")]

    def names(self, folder=None):
        return [r[1] for r in self.entries(folder)]

    def first(self, folder=None):
        return self.names(folder)[0]

    def tree(self, top=None):
        """Every directory's (lba, size), the root first."""
        top = top or self.root
        yield top
        for r in records(self.t1, *top):
            if r[4] and r[1] not in (".", ".."):
                yield from self.tree(r[2:4])

    def check_flat(self):
        if any(r[4] for r in self.entries()):
            raise SystemExit("the source root has directories; this layout expects the flat stock disc")

    def check_ecc(self, lba):
        if mode1_sector(lba, self.t1.user(lba)) != bytes(self.t1.data[lba * SECTOR:(lba + 1) * SECTOR]):
            raise SystemExit("EDC/ECC rebuild does not reproduce the original sector; refusing")

    def ip(self, size):
        """The system IP, sectors 0 on."""
        return bytearray(self.t1.extent(0, size))

    def write_ip(self, ip):
        write_at(self.t1, 0, ip)

    def sectors(self):
        return len(self.t1.data) // SECTOR

    def cut(self, full="sectors after the last file are not empty", runout=0):
        """Drops what follows the last retail file, which must be empty (full: the error if not), so that append()
        puts new sectors there. runout: sectors at the very end that may hold data, the drive's run-out blocks."""
        self.last = self.end = max(r[2] + sectors(r[3]) for d in self.tree() for r in records(self.t1, *d)
                                   if r[2] < self.old_end)
        if any(any(self.t1.user(n)) for n in range(self.last, self.old_end - runout)):
            raise SystemExit(full)
        self.t1.data = self.t1.data[:self.last * SECTOR]

    def append(self, data):
        """data in new sectors; the first one."""
        lba, self.end = self.end, self.end + sectors(len(data))
        self.t1.data += bytes((self.end - lba) * SECTOR)
        write_at(self.t1, lba, data or bytes(1))
        return lba

    def set_extent(self, rec, lba, size):
        """The place and size in a directory record, where it stands."""
        sec = bytearray(self.t1.user(rec[5]))
        sec[rec[6] + 2:rec[6] + 18] = both(lba) + both(size)
        self.t1.write_user(rec[5], bytes(sec))

    def close(self):
        """The postgap after the last append(), the volume's new size, and the records of audio past Track 01 moved
        (moved of them) by the sectors it grew (delta)."""
        self.delta = self.end + POSTGAP - self.old_end
        self.t1.data += bytes(POSTGAP * SECTOR)
        write_at(self.t1, self.end, bytes(POSTGAP * USER))
        past = [r for d in self.tree() for r in records(self.t1, *d) if not r[4] and r[2] >= self.old_end]
        for r in past:
            self.set_extent(r, r[2] + self.delta, r[3])
        self.moved = len(past)
        pvd = bytearray(self.t1.user(16))
        pvd[80:88] = both(struct.unpack_from("<I", pvd, 80)[0] + self.delta)
        self.t1.write_user(16, bytes(pvd))

    def lay_out(self, blobs, game_dir, info_dir, ip_file, ip, game_id, title, order=None, extra=(), new_tables=False,
                kept=()):
        """The online-disc layout, in place, after cut(). blobs: front.blobs; ip: the game's IP with the hook, as the
        file ip_file; extra: more files for the root, (name, data) each. The root is one sector: `0`, then our other
        entries. order(ours, stock) names its entries instead, given ours (sorted, without `0`) and the retail files,
        and it takes as many sectors as both need. new_tables: the path tables go in new sectors, before the root,
        instead of over the retail ones. kept: raw records of more retail folders for the root, by name."""
        t1, date = self.t1, self.date
        stock_lba, stock_size = self.root

        def files(named):
            return {n: dir_record(n, self.append(data), len(data), False, date) for n, data in named}

        size = -(-(stock_size + 8 * 48) // USER) * USER if order else USER
        tables = (self.append(bytes(1)), self.append(bytes(1))) if new_tables else None
        root = self.append(bytes(size)), size
        info_lba, front_lba = self.append(bytes(1)), self.append(bytes(1))
        xbmap, info = boot_info(blobs, game_dir, info_dir, ip_file, game_id, title)
        ours = files(list(extra) + [("0", blobs["LOADER.BIN"]), ("FLD_KNL.BIN", blobs["FLD_KNL.BIN"]), (ip_file, ip),
                                    ("XBMAP.BIN", xbmap)])
        in_info = files([("GAMEINFO.BIN", info), ("XBLIBNET.BIN", blobs["XBLIBUS.BIN"])])
        in_front = files([(n, blobs[n]) for n in ("DRAMDB.BIN", "XBAND.BIN", "XBAND.DAT")])
        self.close()

        stock = {r[1]: raw for r, raw in raw_records(t1, *self.root) if r[1] not in (".", "..")}
        for n, lba, nbytes in ((game_dir, stock_lba, stock_size), (info_dir, info_lba, USER), ("XBAND", front_lba, USER)):
            ours[n] = dir_record(n, lba, nbytes, True, date)
        ours.update(kept)
        names = sorted((n for n in ours if n != "0"), key=iso_key)
        names = order(names, list(stock)) if order else ["0"] + names
        listed = [ours.get(n) or stock[n] for n in names]
        for place, raws in ((root, [ours[game_dir], ours[info_dir], ours["XBAND"]]), ((info_lba, USER), in_info.values()),
                            ((front_lba, USER), in_front.values()), (self.root, stock.values())):
            write_at(t1, place[0], pack_dir(*place, *root, list(raws), date))

        pvd = bytearray(t1.user(16))
        pvd[156:190] = dir_record("\x00", *root, True, date)
        if new_tables:
            pvd[132:156] = both(USER) + struct.pack("<II", tables[0], 0) + struct.pack(">II", tables[1], 0)
        t1.write_user(16, bytes(pvd))
        try:
            fits = struct.unpack_from("<I", pvd, 132)[0] <= USER and not path_tables(t1)
        except SystemExit:
            fits = False
        if not fits:
            raise SystemExit("path table does not fit one sector")
        # after the path tables, which name a retail folder once, under the game's
        write_at(t1, root[0], pack_dir(*root, *root, listed, date))
        self.root = root

    def print_layout(self):
        print("layout       root at %d, %d new sectors from %d, track %d -> %d sectors" % (
            self.root[0], self.end - self.last, self.last, self.old_end, self.sectors()))

    def write(self, outdir, name):
        """Track 01 and the cue as name in outdir, the audio tracks beside them; the new cue's path."""
        out = Path(outdir)
        out.mkdir(parents=True, exist_ok=True)
        t1_name = "%s (Track 01).bin" % name
        (out / t1_name).write_bytes(self.t1.data)
        for f in self.files[1:]:
            if not (out / f).exists():
                link_or_copy(self.cue.parent / f, out / f)
        cue = out / ("%s.cue" % name)
        with open(str(cue), "w", newline="\n") as f:
            f.write(self.cue.read_text().replace('"%s"' % self.files[0], '"%s"' % t1_name, 1))
        return cue


def system_area(cue):
    """Sectors 0-15 of a cue's Track 01."""
    return bytes(Disc(cue).ip(16 * USER))


def listing(cue):
    """{path: (lba, size, index in its directory)} of every file and directory under a cue's Track 01 root."""
    disc, out = Disc(cue), {}

    def walk(folder):
        for r in disc.entries(folder):
            path = "/".join(p for p in (folder, r[1]) if p)
            out[path] = (r[2], r[3], r[0])
            if r[4]:
                walk(path)
    walk(None)
    return out


def read_files(cue, paths):
    """{path: bytes} of the named files of a cue's Track 01."""
    disc = Disc(cue)
    return {p: bytes(disc.file(p)[1]) for p in paths}


def finish(a, cue, blobs, ip_file, ip, game_dir, game_file):
    """front.finish on the written disc (cue), then the checks every online layout must pass; the disc read back."""
    front.finish(a, cue.parent / parse_cue(cue)[0])
    check = Disc(cue)
    assert check.first() == "0" and check.file("0")[1] == blobs["LOADER.BIN"], "verify failed (LOADER first)"
    assert check.first(game_dir) == game_file, "verify failed (%s/%s first)" % (game_dir, game_file)
    assert check.file(ip_file)[1] == ip, "verify failed (%s)" % ip_file
    return check
