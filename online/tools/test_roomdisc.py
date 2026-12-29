"""online/tools/test_roomdisc.py -- mkdisc.py --room on a small made-up disc: the disc it writes is the one mkdisc.py
builds with the new program, a cover stays, body_md5 and room_id tell what they should, and every refusal says why and
writes nothing."""
import hashlib
import json
import os
import struct
import subprocess
import sys
import unittest
import zlib
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mkdisc  # noqa: E402
import mkrooms  # noqa: E402
import roomdisc  # noqa: E402
import test_mkdisc_ownboot as fixture  # noqa: E402
from mkcue import mode1_sector  # noqa: E402

USER, SECTOR = mkdisc.USER, mkdisc.SECTOR


def program(n, fill):
    """A made-up bare room program of n bytes: what check_program looks for, then fill."""
    b = bytearray([fill]) * n
    b[0:0x30] = bytes(0x2C) + struct.pack(">I", roomdisc.BSS)
    b[0x40:0x44], b[0x51:0x55], b[0x60:0x64], b[0x70:0x78] = b"FDP5", b"FDP4", b"AOF1", b"ADBLKRD1"
    return bytes(b)


A, B = program(5000, 0x41), program(9002, 0x42)         # B is two sectors longer, and no multiple of 4
OLD = B.replace(b"ADBLKRD1", b"BBBBBBBB")            # a room program from before the blocks
ID = 0x12345678                         # not the discs' own: block() puts that in
FILL = b"FDP3BODYAOF1" * 33             # every word a search could take for its own


def block(mark, fill=FILL, length=None, match_id=None):
    """One block of the game's data; match_id None: the disc's, put in by Room.blocks."""
    return mark, match_id, 16 + len(fill) if length is None else length, fill


TWO = (block(b"P2A1"), block(b"ZZZ9", bytes(range(200)) * 40))      # the second is of a kind nobody knows, and longer than 6,144



def in_pieces():
    """What a P2A2 block holds (a module in four pieces, three patches of one kind and one of the other), without its first 16 bytes."""
    out = struct.pack(">4I", 4, 3, 1, 0)
    for i, n in enumerate((1200, 960, 4, 812)):
        out += struct.pack(">2I", 0x06001010 + 0x1000 * i, n) + bytes((k * 7 + i) & 255 for k in range(n))
    for i in range(4):
        out += struct.pack(">I", 0x06003000 + 64 * i) + bytes(range(i, i + 24))
    return out


PIECES = block(b"P2A2", in_pieces())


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
        r = subprocess.run([sys.executable, "-I", self.MKDISC, "--room", str(self.tmp / "new.bin"), str(cue),
                            str(self.out), *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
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

    def no_stamp(self, cue):
        return self.change(cue, lambda t: t.write_user(16, t.user(16)[:1024] + bytes(64) + t.user(16)[1088:]))

    def blocks(self, cue, *blocks, size=None):
        """The disc with these blocks (block()) before AOF1, their length (size: another) in the payload and its ids of the
        disc as it is then."""
        def put(t):
            r = roomdisc.read_room(t)
            own = struct.unpack_from(">I", r.data, 8)[0]
            body = b"".join(m + struct.pack(">3I", own if i is None else i, n, 0x11223344) + f for m, i, n, f in blocks)
            d = bytearray(r.data[:-28] + body + r.data[-28:])
            struct.pack_into(">I", d, roomdisc.HEAD - 12, len(body) if size is None else size)
            blob = r.program + bytes(d)
            for k in range(-(-len(blob) // USER)):
                t.write_user(r.lba + k, blob[k * USER:(k + 1) * USER].ljust(USER, b"\0"))
            t.write_user(r.rec_sector, roomdisc._size_field(t.user(r.rec_sector), r.rec_off, len(blob)))
            try:
                roomdisc.write_ids(t)
            except SystemExit:
                pass                    # a disc nobody reads
        return self.change(self.no_id(cue), put)

    def no_id(self, cue):
        """The disc as an older mkdisc.py built it: the field all zeros, and no stamp."""
        self.no_stamp(cue)

        def blank(t):
            r = roomdisc.read_room(t)
            blob = bytearray(r.program + r.data)
            blob[len(r.program) + 168:len(r.program) + 192] = bytes(24)
            for n in range(-(-len(blob) // USER)):
                t.write_user(r.lba + n, bytes(blob[n * USER:(n + 1) * USER]).ljust(USER, b"\0"))
        return self.change(cue, blank)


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


class Blocks(Room):
    """Blocks in the game's data: kept as they are, whatever they are."""
    def test_the_update_gives_the_disc_built_with_the_new_program(self):
        a, b = (self.blocks(self.make(p, name=n), *TWO) for p, n in ((A, "a"), (B, "b")))
        data = roomdisc.read_room(self.track(a)).data
        self.assertEqual(roomdisc.blocks(data), [b"P2A1", b"ZZZ9"])
        for new, src, want in ((B, a, b), (A, b, a)):
            self.assertEqual(self.room(new, src)[::2], (0, ""))
            self.same_folder(self.out, want.parent)
            self.assertEqual(roomdisc.read_room(self.track(self.out / want.name)).data, data)

    def test_they_are_not_in_the_body_md5(self):
        a = self.make(A)
        body = roomdisc.body_md5(self.track(a))
        self.assertEqual(roomdisc.body_md5(self.track(self.blocks(a, *TWO))), body)

    def test_a_module_in_pieces_is_kept(self):
        a = self.blocks(self.make(A), PIECES)
        was = roomdisc.read_room(self.track(a)).data
        self.assertEqual(was.count(PIECES[3]), 1)
        code, out, err = self.room(B, a)
        self.assertEqual(code, 0, err)
        now = roomdisc.read_room(self.track(self.out / a.name))
        self.assertEqual((now.program, now.data), (B + bytes(-len(B) % 4), was))

    def test_a_disc_with_blocks_is_a_layout_of_its_own(self):
        import mkaether
        a = self.make(A)
        self.assertEqual(mkaether.disc_layout(bytes(self.track(a).data)), mkaether.OWN_BOOT)
        self.assertEqual(mkaether.disc_layout(bytes(self.track(self.blocks(a, *TWO)).data)), mkaether.FEED_COMPAT)

    def test_lengths_that_do_not_add_up(self):
        n = 16 + len(FILL)
        for i, (blocks, size) in enumerate((
                ((block(b"P2A1", length=n + 4),), None), ((block(b"P2A1", length=n - 4),), None), ((block(b"P2A1", length=12),), None),
                ((block(b"P2A1", length=0),), None), ((block(b"P2A1", length=n + 2),), None), ((block(b"P2A1", length=0xFFFFFFFC),), None),
                ((block(b"P2A1", length=0xFFFFFFFF),), None), ((*TWO[:1], block(b"ZZZ9", b"", 20)), None))):
            self.refused("made by a newer version", B, self.blocks(self.make(A, name="x%d" % i), *blocks, size=size))
        for i, size in enumerate((n - 4, n + 4, 0xFFFFFFFC, 0xFFFFFFFF, 0x80000000)):       # and the sum of them: no game data ends the file
            self.refused("the disc's own game data cannot be read", B, self.blocks(self.make(A, name="y%d" % i), TWO[0], size=size))

    def test_another_games_block(self):
        self.refused("is another game's", B, self.blocks(self.make(A), TWO[1], block(b"P2A1", match_id=ID)))

    def test_a_program_that_does_not_walk_them_is_not_put_on_their_disc(self):
        self.refused("this disc needs a newer room program", OLD, self.blocks(self.make(A, name="a"), TWO[1]))
        self.assertEqual(self.room(OLD, self.make(A, name="p"))[0], 0)          # a disc without any takes it as ever

    def test_a_program_that_just_fits(self):
        a = self.blocks(self.make(A), *TWO)
        r = roomdisc.read_room(self.track(a))
        self.assertEqual(self.room(program(r.area - len(r.data), 0x43), a)[0], 0)
        self.refused("too big for this disc", program(r.area - len(r.data) + 1, 0x43), a)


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
        volume = t.user(16)
        self.assertTrue(any(volume[1024:1088]))
        want[16 * SECTOR:17 * SECTOR] = mode1_sector(16, volume[:1024] + bytes(64) + volume[1088:])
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
        volume = 16 * SECTOR + 16
        for at, seen in ((1023, True), (1024, False), (1087, False), (1088, True)):
            a.data[volume + at] ^= 0x40
            self.assertEqual(roomdisc.body_md5(a) != body, seen, at)
            a.data[volume + at] ^= 0x40

    def test_data_md5_is_the_games_own_data(self):
        a, b, c = (self.track(self.make(p, "--title", t, name=n)) for p, t, n in ((A, "ONE", "a"), (B, "ONE", "b"),
                                                                                    (A, "TWO", "c")))
        self.assertEqual(roomdisc.data_md5(a), roomdisc.data_md5(b))
        self.assertNotEqual(roomdisc.data_md5(a), roomdisc.data_md5(c))
        self.assertEqual(roomdisc.body_md5(a), roomdisc.body_md5(c))        # why it is a sum of its own


class ListRow(Room):
    """mkrooms.py add: a finished disc's row in the feed, read from the disc."""
    def setUp(self):
        super().setUp()
        self.feed = {"room_programs": [], "games": [{"disc": "SBONE", "match_id": None, "version": "v0.9", "target": {}}]}
        for v, p in (("1.1", A), ("1.2", B)):
            (self.tmp / (v + ".bin")).write_bytes(p)
            self.feed["room_programs"].append({"id": "%08X" % roomdisc.program_id(p), "version": v, "file": v + ".bin",
                                               "sha256": hashlib.sha256(p).hexdigest()})

    def cut(self, cue):
        """What mkaether.py's new entry for this disc says of it."""
        t = self.track(cue)
        self.feed["games"][0].update(match_id="%08X" % roomdisc.parse_stamp(roomdisc.read_stamp(t)).match_id,
                                     target={"track01_md5": hashlib.md5(t.data).hexdigest()})
        return t

    def add(self, cue):
        mkrooms.add(self.feed, "SBONE", str(cue), str(self.tmp))

    def test_the_row_is_the_discs_own_ids_with_its_body_md5(self):
        want = []
        for prog, name in ((A, "a"), (B, "b")):
            cue = self.make(prog, name=name)
            t = self.cut(cue)
            r = roomdisc.read_room(t)
            self.add(cue)
            want = [dict(w, state="fine") for w in want] + [
                {"id": "%08X" % roomdisc.room_id(t), "game": "v0.9", "data": "%08X" % zlib.crc32(r.data),
                 "build": "%08X" % zlib.crc32(r.program + r.data), "body": roomdisc.body_md5(t), "state": "newest"}]
            self.assertEqual(self.feed["games"][0]["rooms"], want)
        self.assertEqual(want[0]["body"], want[1]["body"])          # another room program, the same body
        self.assertEqual(mkrooms.feed_problems(self.feed, str(self.tmp)), [])

    def test_the_command_writes_the_feed_and_the_helpers_table(self):
        cue = self.make(A)
        self.cut(cue)
        feed, helper = self.tmp / "games.json", self.tmp / "sbhelper.py"
        feed.write_text(json.dumps(self.feed))
        helper.write_text("ROOM_PROGRAMS = {}\n")
        with mock.patch.multiple(mkrooms, FEED=str(feed), HELPER=str(helper)):
            self.assertEqual(mkrooms.main(["add", "SBONE", str(cue)]), 0)
        row = json.loads(feed.read_text())["games"][0]["rooms"][0]
        self.assertEqual(row["body"], roomdisc.body_md5(self.track(cue)))
        self.assertIn('0x%s, "newest", "v0.9", "1.1"' % row["id"], helper.read_text())

    def test_a_new_room_program_is_published_with_no_edit_by_hand(self):
        """program, the game's new entry (mkaether.py), add: for the first and for the next room program."""
        del self.feed["room_programs"]
        folder = self.tmp / "aether"
        folder.mkdir()
        feed, helper = folder / "games.json", self.tmp / "sbhelper.py"
        feed.write_text(json.dumps(self.feed))
        helper.write_text("ROOM_PROGRAMS = {}\n")
        with mock.patch.multiple(mkrooms, FEED=str(feed), HELPER=str(helper)):
            for prog, version, name in ((A, "1.1", "a"), (B, "1.2", "b")):
                src = self.tmp / "switchboard-new.bin"
                src.write_bytes(prog)
                self.assertEqual(mkrooms.main(["program", version, str(src)]), 0)
                cue = self.make(prog, name=name)
                self.feed = json.loads(feed.read_text())
                self.cut(cue)
                feed.write_text(json.dumps(self.feed))
                self.assertEqual(mkrooms.main(["add", "SBONE", str(cue)]), 0)
            self.assertEqual(mkrooms.main(["check"]), 0)
        got = json.loads(feed.read_text())
        pid = "%08X" % roomdisc.program_id(B)
        self.assertEqual(got["room_programs"][1], {"id": pid, "version": "1.2", "file": "rooms/%s.bin" % pid,
                                                   "sha256": hashlib.sha256(B).hexdigest()})
        self.assertEqual((folder / "rooms" / (pid + ".bin")).read_bytes(), B)
        self.assertEqual([(r["id"] == pid, r["state"]) for r in got["games"][0]["rooms"]], [(False, "fine"), (True, "newest")])

    def test_a_program_that_is_there_or_is_none_adds_nothing(self):
        folder = self.tmp / "aether"
        folder.mkdir()
        self.feed["room_programs"] = []
        disc = self.tmp / "disc.bin"
        t = self.track(self.make(A))
        disc.write_bytes(roomdisc.read_room(t).program + roomdisc.read_room(t).data)
        (self.tmp / "junk.bin").write_bytes(b"junk" * 100)
        mkrooms.add_program(self.feed, "1.1", str(self.tmp / "1.1.bin"), str(folder))
        was, files = json.dumps(self.feed), sorted(folder.rglob("*"))
        for version, name, says in (("1.3", "1.1.bin", "already"), ("1.1", "1.2.bin", "already"), ("1.3", "junk.bin", "not a room program"),
                                    ("1.3", "disc.bin", "not a bare room program"), ('1"3', "1.2.bin", "version"),
                                    ("1.3", "none.bin", "none.bin")):
            with self.assertRaisesRegex(mkrooms.ListError, says):
                mkrooms.add_program(self.feed, version, str(self.tmp / name), str(folder))
        self.assertEqual((json.dumps(self.feed), sorted(folder.rglob("*"))), (was, files))

    def test_a_disc_that_is_not_the_entrys_or_not_as_built_adds_nothing(self):
        a, b = self.make(A, name="a"), self.make(B, name="b")
        self.cut(a)
        self.add(a)
        was = json.dumps(self.feed)
        for cue, says in ((a, "already"), (b, "not the disc")):
            with self.assertRaisesRegex(mkrooms.ListError, says):
                self.add(cue)
        self.assertEqual(json.dumps(self.feed), was)
        for n, spoil, says in (("c", self.no_stamp, "no ids"),
                               ("d", lambda c: self.change(c, lambda t: t.write_user(17, b"x" * USER)), "changed outside")):
            cue = self.make(B, name=n)
            self.cut(cue)
            spoil(cue)
            self.feed["games"][0]["target"]["track01_md5"] = hashlib.md5(self.track(cue).data).hexdigest()
            was = json.dumps(self.feed)
            with self.assertRaisesRegex(mkrooms.ListError, says):
                self.add(cue)
            self.assertEqual(json.dumps(self.feed), was)

    def test_a_program_the_feed_does_not_have_adds_nothing(self):
        cue = self.make(A)
        self.cut(cue)
        self.feed["room_programs"].pop(0)
        with self.assertRaisesRegex(mkrooms.ListError, "not in the feed"):
            self.add(cue)
        self.assertNotIn("rooms", self.feed["games"][0])


class BuildId(Room):
    def test_the_field_is_the_fourth_direct_slot_and_holds_the_body(self):
        t = self.track(self.make(A, "--direct", "#1#", "--direct", "#2#", "--direct", "#3#"))
        data = roomdisc.read_room(t).data
        v = struct.unpack(mkdisc.PAYLOAD_FMT, data[:roomdisc.HEAD])
        self.assertEqual((v[0], v[5], v[9][:72].replace(b"\0", b"")), (b"FDP3", 3, b"#1##2##3#"))
        self.assertEqual(v[9][72:], b"BODY" + bytes.fromhex(roomdisc.body_md5(t)) + bytes(4))
        self.assertEqual(roomdisc.build_id(data), roomdisc.body_md5(t))

    def test_the_payload_keeps_its_length_and_the_match_id(self):
        cue = self.make(A)
        self.assertEqual(len(roomdisc.read_room(self.track(cue)).data), roomdisc.HEAD + 4 + 28)
        self.assertEqual(fixture.sbhelper.read_disc(str(cue))[0],
                         zlib.crc32(fixture.gameinfo() + fixture.IP + fixture.LIB + fixture.GAME))

    def test_the_id_is_the_builds_not_the_programs(self):
        a, b = (self.track(self.make(p, name=n)) for p, n in ((A, "a"), (B, "b")))
        self.assertEqual(roomdisc.read_room(a).data, roomdisc.read_room(b).data)
        old, fixture.GAME = fixture.GAME, fixture.GAME[:-1] + b"?"
        try:
            c = self.track(self.make(A, "--game-id", roomdisc.read_room(a).data[8:12].hex(), name="c"))
        finally:
            fixture.GAME = old
        x, y = roomdisc.read_room(a).data, roomdisc.read_room(c).data
        self.assertEqual({n for n in range(len(x)) if x[n] != y[n]} - set(range(172, 188)), set())
        self.assertNotEqual(x[172:188], y[172:188])

    def test_the_id_is_of_the_disc_with_our_loader_in_it(self):
        """--loader writes outside the room area after the image: the id is taken after it."""
        plain = fixture.track01

        def with_0(described=False):
            data, at = plain(described)
            path = self.tmp / "with0.bin"
            path.write_bytes(data)
            t = mkdisc.Track(path)
            free = len(t.data) // SECTOR - 1
            raws = [raw for _, raw in mkdisc.raw_records(t, 18, USER)]
            t.write_user(free, b"OLD".ljust(USER, b"!"))
            t.write_user(0, bytes(0xF0) + struct.pack(">I", mkdisc.LOADER_ADDR) + bytes(USER - 0xF4))
            mkdisc.write_dir(t, 18, USER, raws[:2] + [fixture.rec("0;1", free, USER)] + raws[2:])
            return bytes(t.data), at
        loader = self.tmp / "loader.bin"
        loader.write_bytes(b"LOAD" * 100)
        fixture.track01 = with_0
        try:
            t = self.track(self.make(A, "--loader", str(loader)))
        finally:
            fixture.track01 = plain
        self.assertEqual(t.extent(*mkdisc.find(t, *mkdisc.root_of(t), "0")[2:4]), b"LOAD" * 100)
        self.assertEqual(roomdisc.build_id(roomdisc.read_room(t).data), roomdisc.body_md5(t))

    def test_a_fourth_direct_number_is_refused(self):
        self.make(A)
        four = [w for n in "1234" for w in ("--direct", "#%s#" % n)]
        r = subprocess.run([sys.executable, "-I", self.MKDISC, str(self.tmp / "src-T" / "T.cue"), str(self.tmp / "no"),
                            "--image", str(self.image), "--mailbox", "06003FFC", "--own-boot", *four],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn("at most three --direct numbers on a lockstep disc", r.stderr)
        self.assertFalse((self.tmp / "no").exists())

    def test_an_update_keeps_the_id_and_says_the_body_was_checked(self):
        a = self.make(A)
        data = roomdisc.read_room(self.track(a)).data
        code, out, err = self.room(B, a)
        self.assertEqual((code, err), (0, ""))
        self.assertIn(", as the disc was built\n", out)
        self.assertEqual(roomdisc.read_room(self.track(self.out / a.name)).data, data)

    def test_a_disc_changed_outside_the_room_program_is_refused(self):
        cue = self.make(A)
        lba = mkdisc.iso_extents(self.track(cue).data)[0]["GAME/0.BIN"][0]
        self.change(cue, lambda t: t.write_user(lba, b"?" + t.user(lba)[1:]))        # whole sectors, one other byte
        for prog in (B, A):                                                         # A: the same program, still refused
            self.refused("this disc was changed outside its room program", prog, cue)
        damaged = self.make(A, name="d")
        self.change(damaged, lambda t: t.data.__setitem__(lba * SECTOR + 2100, t.data[lba * SECTOR + 2100] ^ 1))
        self.refused("this disc was changed outside its room program", B, damaged)

    def test_a_disc_with_no_id_is_written_and_said_not_to_be_checked(self):
        a, b = self.no_id(self.make(A, name="a")), self.no_id(self.make(B, name="b"))
        lba = mkdisc.iso_extents(self.track(a).data)[0]["GAME/0.BIN"][0]
        for cue in (a, b):
            self.change(cue, lambda t: t.write_user(lba, b"?" + t.user(lba)[1:]))
        code, out, err = self.room(B, a)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("not checked: the disc has no build id", out)
        self.assertIn("none in sector 16, none written", out)
        self.same_folder(self.out, b.parent)


class Stamp(Room):
    def test_every_byte_from_the_disc_alone(self):
        """Read as the menu does, at its place in the file, against sums made here from the raw file."""
        dflt = self.tmp / "default.bin"
        dflt.write_bytes(mkdisc.bup_dir("SAVENAME_ON", "", b"data" * 5) + b"data" * 5)
        for k, extra in enumerate(((), ("--save", "SAVENAME_ON:002FC000:40"),
                                   ("--save", "SAVENAME_ON:002FC000:40", "--save-default", str(dflt)))):
            cue = self.make(B, "--game-id", "1234ABCD", *extra, name="s%d" % k)
            path = cue.parent / mkdisc.parse_cue(cue)[0]
            with open(str(path), "rb") as f:
                f.seek(38672)
                got = f.read(64)
            t = self.track(cue)
            folder, image = mkdisc.front_image(t)
            blob, program = t.extent(image[2], image[3]), B + b"\0\0"
            raw = bytearray(t.data)

            def put(lba, data):
                raw[lba * SECTOR:(lba + 1) * SECTOR] = mode1_sector(lba, bytes(data))
            for lba in range(image[2], mkdisc.find(t, *mkdisc.root_of(t), "COVER.BIN")[2] + 26):
                put(lba, bytes(USER))
            sec = bytearray(t.user(image[5]))
            sec[image[6] + 10:image[6] + 18] = bytes(8)
            put(image[5], sec)
            put(16, t.user(16)[:1024] + bytes(64) + t.user(16)[1088:])
            want = (b"AOID" + bytes((0, 1, 0, 60)) + bytes.fromhex("1234ABCD") +
                    struct.pack(">III", zlib.crc32(blob[len(program):]), zlib.crc32(blob), zlib.crc32(program)) +
                    hashlib.md5(raw).digest() + bytes(20))
            self.assertEqual(got, want + struct.pack(">I", zlib.crc32(want)))
            self.assertEqual(struct.unpack(">II", got[12:20]), fixture.sbhelper.read_disc_ids(str(cue))[2:])
            self.assertEqual(got[24:40], blob[len(program) + 172:len(program) + 188])   # the build id says the same
            self.assertEqual(t.data[16 * SECTOR:17 * SECTOR], mode1_sector(16, t.user(16)))

    def facts(self, cue):
        """(the two CRCs as sent, body md5, match id), each from the disc and not from its stamp."""
        got = fixture.sbhelper.read_disc_ids(str(cue))
        return got[2], got[3], roomdisc.body_md5(self.track(cue)), got[0]

    def stamped(self, cue):
        """The disc's Ids, checked against the disc and with sector 16's EDC/ECC right for its data."""
        t = self.track(cue)
        ids = roomdisc.parse_stamp(t.user(16)[1024:1088])
        first, whole, body, match = self.facts(cue)
        self.assertEqual(ids, (match, first, whole, roomdisc.room_id(t), body))
        self.assertEqual(t.data[16 * SECTOR:17 * SECTOR], mode1_sector(16, t.user(16)))
        return ids

    def test_nothing_the_stamp_says_depends_on_the_stamp(self):
        cue = self.make(A)
        before = self.facts(cue)
        for field in (bytes(64), b"\xff" * 64, bytes(range(64))):
            self.change(cue, lambda t: t.write_user(16, t.user(16)[:1024] + field + t.user(16)[1088:]))
            self.assertEqual(self.facts(cue), before)

    def test_another_program_changes_the_whole_crc_and_the_room_id_alone(self):
        a, b = self.make(A, name="a"), self.make(B, name="b")
        self.assertEqual(self.room(B, a)[0], 0)
        x, y = self.stamped(a), self.stamped(b)
        self.assertEqual(self.stamped(self.out / a.name), y)
        for n in ("match_id", "data_crc", "body_md5"):
            self.assertEqual(getattr(x, n), getattr(y, n), n)
        for n in ("whole_crc", "room_id"):
            self.assertNotEqual(getattr(x, n), getattr(y, n), n)

    def test_an_unreadable_stamp_is_unknown(self):
        good = roomdisc.read_stamp(self.track(self.make(A)))
        self.assertIsNotNone(roomdisc.parse_stamp(good))

        def summed(at, new):
            f = good[:at] + new + good[at + len(new):60]
            return f + struct.pack(">I", zlib.crc32(f))
        for why, field in (("no stamp", bytes(64)), ("another marker", summed(0, b"AOIE")),
                           ("version 0", summed(4, b"\0\0")), ("version 2", summed(4, b"\0\2")),
                           ("a shorter length", summed(6, b"\0\x38")), ("a longer length", summed(6, b"\0\x40")),
                           ("a bad CRC", good[:60] + bytes(4)), ("a match id of 0", summed(8, bytes(4))),
                           ("a first CRC of 0", summed(12, bytes(4))), ("a second CRC of 0", summed(16, bytes(4))),
                           ("cut short", good[:63]), ("nothing", b"")):
            self.assertIsNone(roomdisc.parse_stamp(field), why)
        for at in range(64):                            # any one bit
            self.assertIsNone(roomdisc.parse_stamp(good[:at] + bytes([good[at] ^ 4]) + good[at + 1:]), at)
        later = roomdisc.parse_stamp(summed(40, b"later"))
        self.assertEqual(later, roomdisc.parse_stamp(good))

    def test_a_crc_of_0_is_sent_as_1_but_room_id_stays_0(self):
        room = roomdisc.Room(0, 0, 0, 0, b"PROG", b"FDP3" + bytes(300))
        crc32, roomdisc.zlib = zlib.crc32, type("z", (), {"crc32": staticmethod(lambda b: 0)})
        try:
            field = roomdisc.make_stamp(room, "00" * 16)
        finally:
            roomdisc.zlib = zlib
        self.assertEqual(struct.unpack_from(">III", field, 12), (1, 1, 0))
        self.assertIs(zlib.crc32, crc32)

    def test_there_and_back_gives_the_first_disc(self):
        a = self.make(A)
        body = roomdisc.body_md5(self.track(a))
        self.assertEqual(self.room(B, a)[0], 0)
        there = self.out / a.name
        self.stamped(there)
        stamps = [roomdisc.read_stamp(self.track(c)) for c in (a, there)]
        self.assertEqual([s[24:40].hex() for s in stamps], [body] * 2)
        self.assertEqual([s[8:16] for s in stamps], [stamps[0][8:16]] * 2)             # the match id and game data CRC
        self.assertNotEqual(stamps[0][16:24], stamps[1][16:24])
        self.assertEqual(roomdisc.body_md5(self.track(there)), body)
        code, out, _ = self.room(A, there)
        self.assertEqual(code, 0)
        self.assertIn("written anew in sector 16", out)
        self.stamped(self.out / a.name)
        self.same_folder(self.out, a.parent)

    def test_a_stamp_that_is_not_the_discs_is_refused(self):
        """Every field of it, with its own checksum right, and one damaged; whole sectors each time."""
        fields = ((0, "tag"), (5, "version"), (7, "length"), (9, "match id"), (13, "game data CRC"), (17, "whole CRC"),
                  (21, "room program id"), (30, "body md5"), (45, "reserved bytes or checksum"))
        for sums in (True, False):
            for at, name in fields + (() if sums else ((61, "reserved bytes or checksum"),)):
                def edit(t):
                    f = bytearray(roomdisc.read_stamp(t))
                    f[at] ^= 1
                    if sums:
                        f[60:] = struct.pack(">I", zlib.crc32(bytes(f[:60])))
                    v = t.user(16)
                    t.write_user(16, v[:1024] + bytes(f) + v[1088:])
                cue = self.change(self.make(A, name="f%d%d" % (at, sums)), edit)
                self.refused("the ids in sector 16 are not this disc's (%s)" % name, B, cue)

    def test_a_program_changed_by_hand_is_refused(self):
        def edit(t):
            lba = roomdisc.read_room(t).lba
            t.write_user(lba, t.user(lba)[:200] + b"?" + t.user(lba)[201:])
        self.refused("not this disc's (whole CRC, room program id)", B, self.change(self.make(A), edit))

    def test_a_damaged_sector_16_is_refused(self):
        def flip(t):
            t.data[16 * SECTOR + 2100] ^= 1
        self.refused("sector 16 is damaged", B, self.change(self.make(A), flip))

    def test_a_disc_with_no_stamp_gets_none(self):
        a, b = (self.no_stamp(self.make(p, name=n)) for p, n in ((A, "a"), (B, "b")))
        code, out, _ = self.room(B, a)
        self.assertEqual(code, 0)
        self.assertIn("none in sector 16, none written", out)
        self.same_folder(self.out, b.parent)

    def test_a_place_that_is_not_empty_is_not_built_over(self):
        plain = fixture.track01

        def used(described=False):
            data, at = plain(described)
            path = self.tmp / "used.bin"
            path.write_bytes(data)
            t = mkdisc.Track(path)
            v = t.user(16)
            t.write_user(16, v[:1087] + b"x" + v[1088:])
            return bytes(t.data), at
        fixture.track01 = used
        try:
            with self.assertRaises(AssertionError) as e:
                self.make(A)
        finally:
            fixture.track01 = plain
        self.assertIn("sector 16 has data at bytes 1024-1087", str(e.exception))
        self.assertFalse((self.tmp / "out-T").exists())

    def test_the_old_layouts_get_neither(self):
        for k, args in enumerate(((), ("--mailbox", "06003FFC"))):
            t = self.track(Refusals.old(self, *args, name="old%d" % k))
            self.assertIsNone(roomdisc.read_stamp(t))
            self.assertNotIn(b"BODY", t.extent(*mkdisc.front_image(t)[1][2:4]))


class Refusals(Room):
    def old(self, *args, name="old"):
        """A disc mkdisc.py builds the old way: copies in the image, the old names, no AETHER.DSC."""
        self.image.write_bytes(A)
        src = self.tmp / ("src-" + name)
        src.mkdir()
        (src / "T.bin").write_bytes(fixture.track01()[0])
        (src / "T.cue").write_text('FILE "T.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n')
        r = subprocess.run([sys.executable, "-I", self.MKDISC, str(src / "T.cue"), str(self.tmp / name), "--image",
                            str(self.image), *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.assertEqual(r.returncode, 0, r.stdout)
        return self.tmp / name / "T SWITCHBOARD.cue"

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
