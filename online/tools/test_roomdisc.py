"""online/tools/test_roomdisc.py -- mkdisc.py --room on a small made-up disc: the disc it writes is the one mkdisc.py
builds with the new program, a cover stays, body_md5 and room_id tell what they should, and every refusal says why and
writes nothing."""
import hashlib
import os
import struct
import subprocess
import sys
import unittest
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mkdisc  # noqa: E402
import roomdisc  # noqa: E402
import test_mkdisc_ownboot as fixture  # noqa: E402
from mkcue import mode1_sector  # noqa: E402

USER, SECTOR = mkdisc.USER, mkdisc.SECTOR


def program(n, fill):
    """A made-up bare room program of n bytes: what check_program looks for, then fill."""
    b = bytearray([fill]) * n
    b[0:0x30] = bytes(0x2C) + struct.pack(">I", roomdisc.BSS)
    b[0x40:0x44], b[0x51:0x55], b[0x60:0x64] = b"FDP5", b"FDP4", b"AOF1"
    return bytes(b)


A, B = program(5000, 0x41), program(9002, 0x42)         # B is two sectors longer, and no multiple of 4


class Room(fixture.Disc):
    def make(self, prog, *args, name="T", **kw):
        """mkdisc.py's own-boot disc with prog; its cue, an audio track and an out.desc beside it."""
        self.image.write_bytes(prog)
        self.build("--own-boot", *args, name=name, **kw)
        with open(str(self.cue), "a") as f:
            f.write('FILE "audio.bin" BINARY\n  TRACK 02 AUDIO\n    INDEX 01 00:00:00\n')
        (self.cue.parent / "audio.bin").write_bytes(b"AUDIO" * 1000)
        (self.cue.parent / "out.desc").write_bytes(b"DESC")
        return self.cue

    def track(self, cue):
        return mkdisc.Track(cue.parent / mkdisc.parse_cue(cue)[0])

    def room(self, prog, cue, *args):
        (self.tmp / "new.bin").write_bytes(prog)
        self.out = self.tmp / ("room%d" % len(list(self.tmp.iterdir())))
        r = subprocess.run([sys.executable, "-I", self.MKDISC, "--room", str(self.tmp / "new.bin"), str(cue), str(self.out),
                            *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        return r.returncode, r.stdout, r.stderr

    def refused(self, why, prog, cue):
        before = {p.name: p.read_bytes() for p in cue.parent.iterdir()}
        code, out, err = self.room(prog, cue)
        self.assertEqual((code, out), (1, ""), err)
        self.assertEqual(len(err.splitlines()), 1, err)
        self.assertIn(why, err)
        self.assertFalse(self.out.exists())
        self.assertEqual({p.name: p.read_bytes() for p in cue.parent.iterdir()}, before)

    def change(self, cue, edit):
        """edit(track), written back over the disc under test."""
        t = self.track(cue)
        edit(t)
        t.path.write_bytes(t.data)
        return cue

    def same_folder(self, a, b):
        self.assertEqual({p.name: p.read_bytes() for p in a.iterdir()}, {p.name: p.read_bytes() for p in b.iterdir()})


class Update(Room):
    def test_the_disc_is_the_one_built_with_the_new_program(self):
        for k, extra in enumerate(((), ("--save", "SAVENAME_ON:002FC000:40"))):
            a, b = (self.make(p, *extra, name="%s%d" % (n, k)) for p, n in ((A, "a"), (B, "b")))
            for new, src, want in ((B, a, b), (A, b, a)):
                before = {p.name: p.read_bytes() for p in src.parent.iterdir()}
                code, out, err = self.room(new, src)
                self.assertEqual((code, err), (0, ""), out)
                self.same_folder(self.out, want.parent)
                self.assertEqual({p.name: p.read_bytes() for p in src.parent.iterdir()}, before)
                self.assertIn("%08X" % roomdisc.program_id(new), out)

    def test_a_saves_default_goes_with_the_games_data(self):
        dflt = self.tmp / "default.bin"
        dflt.write_bytes(mkdisc.bup_dir("SAVENAME_ON", "", b"FDP3 data " * 3) + b"FDP3 data " * 3)
        a, b = (self.make(p, "--save", "SAVENAME_ON:002FC000:40", "--save-default", str(dflt), name=n)
                for p, n in ((A, "a"), (B, "b")))
        self.assertEqual(self.room(B, a)[0], 0)
        self.same_folder(self.out, b.parent)

    def test_a_cover_stays(self):
        def cover(t):
            c = mkdisc.find(t, *mkdisc.root_of(t), "COVER.BIN")
            for k in range(mkdisc.COVER_SIZE // USER):
                t.write_user(c[2] + k, (b"AECV" + bytes([k]) * USER)[:USER])
        a, b = (self.change(self.make(p, name=n), cover) for p, n in ((A, "a"), (B, "b")))
        self.assertEqual(self.room(B, a)[0], 0)
        self.same_folder(self.out, b.parent)

    def test_what_lies_past_the_program_is_zeroed(self):
        a, b = self.make(A, name="a"), self.make(B, name="b")
        self.change(a, lambda t: t.write_user(roomdisc.read_room(t).lba + 12, b"old" + bytes(USER - 3)))
        self.assertEqual(self.room(B, a)[0], 0)
        self.same_folder(self.out, b.parent)

    def test_the_same_program_writes_nothing(self):
        code, out, err = self.room(B, self.make(B))
        self.assertEqual((code, err), (roomdisc.SAME, ""))
        self.assertIn("already has this room program", out)
        self.assertFalse(self.out.exists())

    def test_a_program_that_just_fits(self):
        a = self.make(A)
        r = roomdisc.read_room(self.track(a))
        self.assertEqual(self.room(program(r.area - len(r.data), 0x43), a)[0], 0)
        self.refused("too big for this disc", program(r.area - len(r.data) + 1, 0x43), a)

    def test_no_other_option_with_room(self):
        code, _, err = self.room(B, self.make(A), "--mailbox", "06003FFC")
        self.assertEqual(code, 2)
        self.assertIn("--room takes no other option", err)


class Sums(Room):
    def test_room_id_is_the_crc_of_the_program_as_it_lies_on_the_disc(self):
        t = self.track(self.make(B))
        self.assertEqual(roomdisc.room_id(t), zlib.crc32(B + b"\0\0"))
        self.assertEqual(roomdisc.program_id(B), zlib.crc32(B + b"\0\0"))
        self.assertEqual(roomdisc.program_id(A), zlib.crc32(A))

    def test_body_md5_is_track_01_with_the_room_the_cover_and_the_size_as_zeros(self):
        t = self.track(self.make(A))
        got, r = roomdisc.body_md5(t), roomdisc.read_room(t)
        cover = mkdisc.find(t, *mkdisc.root_of(t), "COVER.BIN")[2]
        want = bytearray(t.data)
        for n in range(r.lba, cover + 26):
            want[n * SECTOR:(n + 1) * SECTOR] = mode1_sector(n, bytes(USER))
        folder = bytearray(t.user(r.rec_sector))
        self.assertEqual(struct.unpack_from("<I", folder, r.rec_off + 10)[0], len(r.program) + len(r.data))
        folder[r.rec_off + 10:r.rec_off + 18] = bytes(8)
        want[r.rec_sector * SECTOR:(r.rec_sector + 1) * SECTOR] = mode1_sector(r.rec_sector, bytes(folder))
        self.assertEqual(got, hashlib.md5(want).hexdigest())

    def test_body_md5_sees_every_other_sector_and_only_those(self):
        a, b = self.track(self.make(A, name="a")), self.track(self.make(B, name="b"))
        body, r = roomdisc.body_md5(a), roomdisc.read_room(a)
        self.assertEqual(roomdisc.body_md5(b), body)
        end = r.lba + r.area // USER + mkdisc.COVER_SIZE // USER
        for n in range(len(a.data) // SECTOR):
            at = n * SECTOR + (16 + 1900 if n != r.rec_sector else 16 + 20)     # there: the date of its "."
            a.data[at] ^= 0x40
            if r.lba <= n < end:
                if n >= r.lba + 4:              # past the program and the data, or in the cover
                    self.assertEqual(roomdisc.body_md5(a), body, n)
            else:
                self.assertNotEqual(roomdisc.body_md5(a), body, n)
            a.data[at] ^= 0x40

    def test_data_md5_is_the_games_own_data(self):
        a, b, c = (self.track(self.make(p, "--title", t, name=n)) for p, t, n in ((A, "ONE", "a"), (B, "ONE", "b"),
                                                                                    (A, "TWO", "c")))
        self.assertEqual(roomdisc.data_md5(a), roomdisc.data_md5(b))
        self.assertNotEqual(roomdisc.data_md5(a), roomdisc.data_md5(c))
        self.assertEqual(roomdisc.body_md5(a), roomdisc.body_md5(c))        # why it is a sum of its own


class Refusals(Room):
    def old(self, *args):
        """A disc mkdisc.py builds the old way: copies in the image, the old names, no AETHER.DSC."""
        self.image.write_bytes(A)
        src = self.tmp / "src-old"
        src.mkdir()
        (src / "T.bin").write_bytes(fixture.track01()[0])
        (src / "T.cue").write_text('FILE "T.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n')
        r = subprocess.run([sys.executable, "-I", self.MKDISC, str(src / "T.cue"), str(self.tmp / "old"), "--image",
                            str(self.image), *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.assertEqual(r.returncode, 0, r.stdout)
        return self.tmp / "old" / "T SWITCHBOARD.cue"

    def test_a_relay_disc(self):
        self.refused("a relay disc", B, self.old())

    def test_the_old_boot_chain(self):
        self.refused("on the old boot chain", B, self.old("--mailbox", "06003FFC"))

    def test_a_retail_disc(self):
        self.old()
        self.refused("not one of our online discs: no AETHER.DSC", B, self.tmp / "src-old" / "T.cue")

    def test_no_iso_at_all(self):
        cue = self.make(A)
        self.change(cue, lambda t: t.write_user(16, bytes(USER)))
        self.refused("not one of our online discs: Track 01 is not ISO 9660", B, cue)

    def test_no_place_for_a_cover(self):
        def rename(t):
            c = mkdisc.find(t, *mkdisc.root_of(t), "COVER.BIN")
            sec = bytearray(t.user(c[5]))
            sec[c[6] + 33:c[6] + 38] = b"XOVER"
            t.write_user(c[5], bytes(sec))
        self.refused("no COVER.BIN", B, self.change(self.make(A), rename))

    def test_another_file_in_the_area(self):
        def move(t):
            lba, f = roomdisc.read_room(t).lba, mkdisc.find(t, *mkdisc.root_of(t), "GAME")
            f = mkdisc.find(t, f[2], f[3], "0.BIN")
            sec = bytearray(t.user(f[5]))
            sec[f[6] + 2:f[6] + 10] = struct.pack("<I", lba + 9) + struct.pack(">I", lba + 9)
            t.write_user(f[5], bytes(sec))
        self.refused("GAME/0.BIN shares the room program's space", B, self.change(self.make(A), move))

    def data_edit(self, at, new):
        def edit(t):
            r = roomdisc.read_room(t)
            blob = bytearray(r.program + r.data)
            k = len(r.program) + (at if at >= 0 else len(r.data) + at)
            blob[k:k + len(new)] = new
            blob += bytes(-len(blob) % USER)
            for n in range(len(blob) // USER):
                t.write_user(r.lba + n, bytes(blob[n * USER:(n + 1) * USER]))
        return edit

    def test_game_data_that_does_not_parse(self):
        for k, (at, new) in enumerate(((0, b"FDP9"), (-28, b"AOF2"), (-24, b"\0\0\0\1"), (212, b"\0\0\0\x18"))):
            self.refused("the disc's own game data cannot be read", B,
                         self.change(self.make(A, name="d%d" % k), self.data_edit(at, new)))

    def test_game_data_that_is_not_at_the_end(self):
        def longer(t):
            r = roomdisc.read_room(t)
            t.write_user(r.rec_sector, roomdisc._size_field(t.user(r.rec_sector), r.rec_off, len(r.program + r.data) + 4))
        self.refused("the disc's own game data cannot be read", B, self.change(self.make(A), longer))

    def test_game_data_with_no_mailbox(self):
        def fdp2(t):
            r = roomdisc.read_room(t)
            data = b"FDP2" + r.data[4:roomdisc.HEAD] + r.data[roomdisc.HEAD + 4:]
            blob = r.program + data
            for n in range(-(-len(blob) // USER)):
                t.write_user(r.lba + n, blob[n * USER:(n + 1) * USER].ljust(USER, b"\0"))
            t.write_user(r.rec_sector, roomdisc._size_field(t.user(r.rec_sector), r.rec_off, len(blob)))
        self.refused("not a lockstep disc", B, self.change(self.make(A), fdp2))

    def test_files_that_are_not_a_room_program(self):
        cue = self.make(A)
        r = roomdisc.read_room(self.track(cue))
        self.refused("not a bare room program", B + bytes(2) + r.data, cue)
        for bad in (b"", b"SWITCHBOARD" * 100, B.replace(b"FDP5", b"FDP6"), B.replace(b"AOF1", b"AOF2"),
                    B[:0x2C] + struct.pack(">I", 0x060268F4) + B[0x30:]):          # the last: the lobby's bss
            self.refused("not a room program", bad, cue)

    def test_damaged_sectors_in_what_it_writes(self):
        a = self.make(A)
        r = roomdisc.read_room(self.track(a))
        for n in (r.lba, r.lba + r.area // USER - 1, r.rec_sector):
            def flip(t, n=n):
                t.data[n * SECTOR + 2100] ^= 1
            self.refused("sector %d is damaged" % n, B, self.change(a, flip))
            self.change(a, flip)
        self.assertEqual(self.room(B, a)[0], 0)

    def test_a_folder_that_has_the_disc_already(self):
        a = self.make(A)
        self.assertEqual(self.room(B, a)[0], 0)
        out, before = self.out, {p.name: p.read_bytes() for p in self.out.iterdir()}
        for d in (out, a.parent):
            kept = {p.name: p.read_bytes() for p in d.iterdir()}
            r = subprocess.run([sys.executable, "-I", self.MKDISC, "--room", str(self.tmp / "new.bin"), str(a), str(d)],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
            self.assertEqual(r.returncode, 1)
            self.assertIn("already exists; pick another OUTDIR", r.stderr)
            self.assertEqual({p.name: p.read_bytes() for p in d.iterdir()}, kept)
        self.assertEqual({p.name: p.read_bytes() for p in out.iterdir()}, before)

    def test_one_file_for_every_track(self):
        a = self.make(A)
        cue = a.with_name("one.cue")
        cue.write_text('FILE "%s" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n  TRACK 02 AUDIO\n'
                       '    INDEX 01 00:01:00\n' % mkdisc.parse_cue(a)[0])
        self.refused("split it first", B, cue)


if __name__ == "__main__":
    unittest.main()
