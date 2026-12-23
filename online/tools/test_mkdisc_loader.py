"""online/tools/test_mkdisc_loader.py -- mkdisc.py --loader puts our loader in root file `0` and leaves no old bytes."""
import os
import struct
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mkdisc  # noqa: E402
from mkcue import mode1_sector  # noqa: E402

USER = 2048
OLD = bytes((i * 7 + 1) & 0xFF or 1 for i in range(3 * USER - 100))      # 3 sectors, none of them zero
NEW = b"\xdf\x01\xd0\x02" + bytes(range(256)) * 3                       # under a sector


def rec(name, lba, size, is_dir=False):
    n = 33 + len(name) + (len(name) + 1) % 2
    r = bytearray(n)
    r[0] = n
    r[2:10] = struct.pack("<I", lba) + struct.pack(">I", lba)
    r[10:18] = struct.pack("<I", size) + struct.pack(">I", size)
    r[25] = 2 if is_dir else 0
    r[32] = len(name)
    r[33:33 + len(name)] = name
    return bytes(r)


def track(first_read=0x00280000, first=b"0;1", shared=False):
    """IP (first read at 0xF0), PVD 16, root 20: `first` (LBA 22, 3 sectors), XBAND/ (21) holding XBAND.BIN (26), and
    OTHER.BIN at 25, or at 24 inside the old extent when shared."""
    user = [bytearray(USER) for _ in range(30)]
    user[0][:16] = b"SEGA SEGASATURN "
    struct.pack_into(">I", user[0], 0xF0, first_read)
    pvd = user[16]
    pvd[0], pvd[1:6], pvd[6] = 1, b"CD001", 1
    pvd[156:156 + 34] = rec(b"\x00", 20, USER, True)
    user[17][0], user[17][1:6] = 255, b"CD001"
    user[20][:] = (rec(b"\x00", 20, USER, True) + rec(b"\x01", 20, USER, True) + rec(first, 22, len(OLD)) +
                   rec(b"OTHER.BIN;1", 24 if shared else 25, USER) + rec(b"XBAND", 21, USER, True)).ljust(USER, b"\0")
    user[21][:] = (rec(b"\x00", 21, USER, True) + rec(b"\x01", 20, USER, True) +
                   rec(b"XBAND.BIN;1", 26, USER)).ljust(USER, b"\0")
    for k in range(3):
        user[22 + k][:] = OLD[k * USER:(k + 1) * USER].ljust(USER, b"\0")
    user[25][:] = b"O" * USER
    user[26][:] = b"X" * USER
    return bytearray(b"".join(mode1_sector(i, bytes(u)) for i, u in enumerate(user)))


class Loader(unittest.TestCase):
    def put(self, t1):
        t = mkdisc.Track.__new__(mkdisc.Track)
        t.path, t.data = None, t1
        mkdisc.put_loader(t, NEW)
        return t

    def test_file_0_is_the_loader_and_its_record_says_so(self):
        t = self.put(track())
        pvd = t.user(16)
        root = struct.unpack("<I", pvd[158:162])[0], struct.unpack("<I", pvd[166:170])[0]
        r = mkdisc.find(t, *root, "0")
        self.assertEqual((r[2], r[3]), (22, len(NEW)))
        self.assertEqual(t.extent(22, r[3]), NEW)
        raw = t.user(20)[r[6]:]
        self.assertEqual(struct.unpack(">I", raw[14:18])[0], len(NEW))        # both byte orders

    def test_none_of_the_old_bytes_are_left(self):
        t = self.put(track())
        self.assertEqual(t.user(22)[len(NEW):], bytes(USER - len(NEW)))
        self.assertEqual(t.user(23) + t.user(24), bytes(2 * USER))

    def test_every_other_sector_is_untouched(self):
        before = track()
        t = self.put(track())
        for lba in range(30):
            if lba not in (20, 22, 23, 24):
                self.assertEqual(t.data[lba * 2352:(lba + 1) * 2352], before[lba * 2352:(lba + 1) * 2352], lba)

    def test_a_sector_another_file_names_is_kept(self):
        t = self.put(track(shared=True))
        self.assertEqual(t.user(23), bytes(USER))
        self.assertEqual(t.user(24), OLD[2 * USER:].ljust(USER, b"\0"))

    def test_an_ip_that_does_not_read_0_at_0x00280000_is_refused(self):
        with self.assertRaises(SystemExit):
            self.put(track(first_read=0x06010000))

    def test_a_root_whose_first_file_is_not_0_is_refused(self):
        with self.assertRaises(SystemExit):
            self.put(track(first=b"A.BIN;1"))

    def test_a_loader_bigger_than_the_old_extent_is_refused(self):
        t = mkdisc.Track.__new__(mkdisc.Track)
        t.path, t.data = None, track()
        with self.assertRaises(SystemExit):
            mkdisc.put_loader(t, bytes(4 * USER))

    def slot(self, sectors, taken=(), named=None):
        """`0` of one sector at 27 with the volume's empty sectors after it; taken: (lba) sectors that hold data; named: the
        empty sector another file has."""
        t1 = track()
        t = mkdisc.Track.__new__(mkdisc.Track)
        t.path, t.data = None, t1 + b"".join(mode1_sector(30 + k, bytes(USER)) for k in range(3))
        root = bytearray(t.user(20))
        r = mkdisc.find(t, 20, USER, "0")
        root[r[6] + 2:r[6] + 18] = struct.pack("<I", 27) + struct.pack(">I", 27) + struct.pack("<I", 900) + struct.pack(">I", 900)
        t.write_user(20, bytes(root))
        if named:
            root = bytearray(t.user(20))
            r = mkdisc.find(t, 20, USER, "OTHER.BIN")
            root[r[6] + 2:r[6] + 10] = struct.pack("<I", named) + struct.pack(">I", named)
            t.write_user(20, bytes(root))
        for lba in taken:
            t.write_user(lba, b"Z" * USER)
        new = bytes(range(1, 256)) * 40
        mkdisc.put_loader(t, new[:sectors * USER - 5])
        return t, mkdisc.find(t, 20, USER, "0"), new[:sectors * USER - 5]

    def test_a_later_loader_takes_the_empty_sectors_kept_for_it(self):
        for n in (1, 2, 4):
            t, r, new = self.slot(n)
            self.assertEqual((r[2], r[3]), (27, len(new)))
            self.assertEqual(t.extent(27, 4 * USER), new + bytes(4 * USER - len(new)))
        with self.assertRaises(SystemExit) as e:
            self.slot(5)
        self.assertIn("bigger than 0's 4 sectors", str(e.exception))

    def test_a_sector_with_data_or_another_files_is_not_the_loaders(self):
        for kw in (dict(taken=(29,)), dict(named=29)):
            self.slot(2, **kw)
            with self.assertRaises(SystemExit):
                self.slot(3, **kw)


if __name__ == "__main__":
    unittest.main()
