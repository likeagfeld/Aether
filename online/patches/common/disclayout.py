"""What the games' mk*.py share: read a retail Track 01, check and edit its files, lay it out as an online disc, write
it beside the untouched audio tracks and check what was written. A mk*.py keeps its game's facts and edits.

The layout: new sectors after the last retail file, a fresh postgap after them, every retail file at its own sectors.
A new root holds our boot files (front.py) and the game's folder, which is the retail root in its own sectors; records
of audio files past Track 01 move by as much as it grows."""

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


def u32(b, off):
    return struct.unpack_from(">I", b, off)[0]


def put32(b, off, v):
    struct.pack_into(">I", b, off, v)


def both(v):
    """An ISO 9660 both-endian 32-bit field."""
    return struct.pack("<I", v) + struct.pack(">I", v)


def parse_args(hook, name, plain):
    """A patch step's command line; hook: its default hook.bin, name: the output's, plain: what --plain makes."""
    ap = argparse.ArgumentParser()
    ap.add_argument("cue")
    ap.add_argument("outdir")
    ap.add_argument("--hook", default=str(hook))
    ap.add_argument("--name", default=name)
    front.args(ap)
    ap.add_argument("--plain", action="store_true", help=plain)
    return ap.parse_args()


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
        """(lba, size) of a folder in the root; the root itself for None."""
        return find(self.t1, *self.root, name)[2:4] if name else self.root

    def record(self, name, folder=None):
        return find(self.t1, *self.dir(folder), name)

    def file(self, name, folder=None):
        """(the file's directory record, its bytes)."""
        rec = self.record(name, folder)
        return rec, bytearray(self.t1.extent(*rec[2:4]))

    def names(self, folder=None):
        return [r[1] for r in records(self.t1, *self.dir(folder)) if r[1] not in (".", "..")]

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
        if any(r[4] for r in records(self.t1, *self.root) if r[1] not in (".", "..")):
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

    def lay_out(self, blobs, game_dir, info_dir, ip_file, ip, game_id, title, stock_in_root=None,
                game_dir_size=None, new_tables=False):
        """The online-disc layout, in place. blobs: front.blobs; ip: the game's IP with the hook, as the file ip_file.
        stock_in_root: the retail records are listed in the new root as well, "first" (after `0`) or "last" (after our
        entries), and it takes as many sectors as the retail root and ours need. game_dir_size: the game folder's size
        when it is not the retail root's. new_tables: the path tables go in new sectors, before the root, instead of
        over the retail ones. Sets root, last, end, delta (the sectors Track 01 grows by) and moved."""
        t1, date, old_end = self.t1, self.date, self.old_end
        stock_lba, stock_size = self.root
        last = 0
        for d in self.tree():
            for r in records(t1, *d):
                if r[2] < old_end:
                    last = max(last, r[2] + sectors(r[3]))
        if any(any(t1.user(n)) for n in range(last, old_end)):
            raise SystemExit("Track 01 has data after its last file" if new_tables else
                             "sectors after the last file are not empty")
        nxt = last
        content = {}

        def alloc(nbytes):
            nonlocal nxt
            nxt += sectors(nbytes)
            return nxt - sectors(nbytes)

        def put_files(names):
            """The files' directory records, each file's data in the next free sectors."""
            raws = {}
            for n, data in names:
                lba = alloc(len(data))
                content[lba] = data
                raws[n] = dir_record(n, lba, len(data), False, date)
            return raws

        root_size = USER if stock_in_root is None else -(-(stock_size + 8 * 48) // USER) * USER
        tables = (alloc(USER), alloc(USER)) if new_tables else None
        root_new, info_lba, front_lba = alloc(root_size), alloc(USER), alloc(USER)
        xbmap, info = boot_info(blobs, game_dir, info_dir, ip_file, game_id, title)
        ours = put_files([("0", blobs["LOADER.BIN"]), ("FLD_KNL.BIN", blobs["FLD_KNL.BIN"]), (ip_file, bytes(ip)),
                          ("XBMAP.BIN", xbmap)])
        in_info = put_files([("GAMEINFO.BIN", info), ("XBLIBNET.BIN", blobs["XBLIBUS.BIN"])])
        in_front = put_files([(n, blobs[n]) for n in ("DRAMDB.BIN", "XBAND.BIN", "XBAND.DAT")])
        end = nxt
        delta = end + POSTGAP - old_end

        moved = 0
        for lba, size in list(self.tree()):
            for r in records(t1, lba, size):
                if not r[4] and r[2] >= old_end:
                    sec = bytearray(t1.user(r[5]))
                    sec[r[6] + 2:r[6] + 10] = both(r[2] + delta)
                    t1.write_user(r[5], bytes(sec))
                    moved += 1
        stock = [raw for r, raw in raw_records(t1, *self.root) if r[1] not in (".", "..")]

        game_size = game_dir_size or stock_size
        ours.update({n: dir_record(n, lba, size, True, date) for n, lba, size in (
            (game_dir, stock_lba, game_size), (info_dir, info_lba, USER), ("XBAND", front_lba, USER))})
        rest = [ours[n] for n in sorted((n for n in ours if n != "0"), key=iso_key)]
        root_raws = [ours["0"]] + {None: rest, "first": stock + rest, "last": rest + stock}[stock_in_root]
        content[root_new] = pack_dir(root_new, root_size, root_new, root_size, root_raws, date)
        content[info_lba] = pack_dir(info_lba, USER, root_new, root_size, list(in_info.values()), date)
        content[front_lba] = pack_dir(front_lba, USER, root_new, root_size, list(in_front.values()), date)
        game = pack_dir(stock_lba, game_size, root_new, root_size, stock, date)
        content[stock_lba] = game + bytes(max(0, stock_size - game_size))

        t1.data = bytearray(t1.data[:last * SECTOR]) + bytearray((end + POSTGAP - last) * SECTOR)
        for lba, data in content.items():
            write_at(t1, lba, data)
        write_at(t1, end, bytes(POSTGAP * USER))
        pvd = bytearray(t1.user(16))
        pvd[80:88] = both(struct.unpack_from("<I", pvd, 80)[0] + delta)
        pvd[156:190] = dir_record("\x00", root_new, root_size, True, date)
        if new_tables:
            pvd[132:156] = both(USER) + struct.pack("<II", tables[0], 0) + struct.pack(">II", tables[1], 0)
        t1.write_user(16, bytes(pvd))
        try:
            fits = struct.unpack_from("<I", pvd, 132)[0] <= USER and not path_tables(t1)
        except SystemExit:
            fits = False
        if not fits:
            raise SystemExit("path table does not fit one sector")
        self.root, self.last, self.end, self.delta, self.moved = (root_new, root_size), last, end, delta, moved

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
        cue.write_text(self.cue.read_text().replace('"%s"' % self.files[0], '"%s"' % t1_name, 1))
        return cue


def finish(a, cue, blobs, ip_file, ip, game_dir, game_file):
    """front.finish on the written disc (cue), then the checks every online layout must pass; the disc read back."""
    front.finish(a, cue.parent / parse_cue(cue)[0])
    check = Disc(cue)
    assert check.first() == "0" and check.file("0")[1] == blobs["LOADER.BIN"], "verify failed (LOADER first)"
    assert check.first(game_dir) == game_file, "verify failed (%s/%s first)" % (game_dir, game_file)
    assert check.file(ip_file)[1] == ip, "verify failed (%s)" % ip_file
    return check
