"""online/tools/test_update_discs.py -- update_discs.py on small made-up discs: kept, room program swapped, rebuilt, failed."""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mkdisc  # noqa: E402
import mkonline  # noqa: E402
import pins  # noqa: E402
import roomdisc  # noqa: E402
import test_roomdisc as made  # noqa: E402
import update_discs as ud  # noqa: E402

A, B, DISC = made.A, made.B, "SBDEC"


def files(folder):
    return {p.name: p.read_bytes() for p in folder.iterdir()}


class Folder(made.Room):
    def setUp(self):
        super().setUp()
        self.folder = self.tmp / "discs"
        self.folder.mkdir()
        self.place = mkonline.disc_cue(self.folder, DISC)
        self.built = []

    def disc(self, prog, name, *args):
        """A made-up disc under DISC's own names, in a folder of its own."""
        cue = self.make(prog, *args, name=name)
        stem = self.tmp / ("as-" + name) / self.place.parent.name
        cue.parent.rename(self.tmp / ("x-" + name))
        stem.parent.mkdir()
        (self.tmp / ("x-" + name)).rename(stem)
        mkonline.rename_disc(stem / cue.name, stem.name)
        return stem / self.place.name

    def put(self, cue):
        cue.parent.rename(self.place.parent)

    def wants(self, cue):
        i, data = pins.disc_ids(cue.parent / mkdisc.parse_cue(cue)[0])
        return {DISC: {"id": i, "data": data}}

    def run_it(self, wants, program, new=None, **kw):
        def build(disc, retail, work):
            self.built.append(disc)
            self.assertTrue(self.place.is_file() or not self.had)      # the old one is still there while the new is made
            if new is None:
                raise SystemExit("it does not build")
            to = work / "out" / new.parent.name
            to.parent.mkdir()
            new.parent.rename(to)
            return to / new.name, ""
        self.had = self.place.is_file()
        with mock.patch.object(ud, "fetch", lambda d, images, to: to / "x.cue"):
            got = ud.update(self.folder, [DISC], wants, program, {}, make=build, say=lambda s: None, **kw)
        self.assertEqual([p.name for p in self.folder.iterdir() if p.name[0] == "."], [])
        return got[DISC][0]


class Update(Folder):
    def test_a_right_disc_is_kept(self):
        cue = self.disc(A, "a")
        wants = self.wants(cue)
        self.put(cue)
        before = {p: p.stat().st_mtime_ns for p in self.place.parent.iterdir()}
        self.assertEqual(self.run_it(wants, A), "kept")
        self.assertEqual({p: p.stat().st_mtime_ns for p in self.place.parent.iterdir()}, before)

    def test_only_the_room_program_is_swapped_in_place(self):
        old, new = self.disc(A, "a"), self.disc(B, "b")
        wants, want = self.wants(old), files(new.parent)
        self.assertEqual(wants, self.wants(new))
        self.put(old)
        self.assertEqual(self.run_it(wants, B, dry=True), "swapped")
        self.assertEqual(roomdisc.room_id(ud.track_of(self.place)), roomdisc.program_id(A))
        self.assertEqual(self.run_it(wants, B), "swapped")
        self.assertEqual((files(self.place.parent), self.built), (want, []))
        self.assertEqual(self.run_it(wants, B), "kept")

    def test_a_changed_game_part_is_built_and_takes_the_folder(self):
        old, new = self.disc(A, "a"), self.disc(A, "b", "--save", "SAVENAME_ON:002FC000:40")
        wants, want = self.wants(new), files(self.disc(B, "c", "--save", "SAVENAME_ON:002FC000:40").parent)
        self.assertNotEqual(wants, self.wants(old))
        self.put(old)
        (self.place.parent / "left over").write_bytes(b"x")
        self.assertEqual(self.run_it(wants, B, new), "rebuilt")                     # and the wanted room program goes in
        self.assertEqual((files(self.place.parent), self.built), (want, [DISC]))

    def test_a_missing_or_damaged_disc_is_built(self):
        wants = self.wants(self.disc(A, "a"))
        self.assertEqual(self.run_it(wants, A, self.disc(A, "b")), "rebuilt")
        next(self.place.parent.glob("*(Track 2).bin")).unlink()
        self.assertEqual(self.run_it(wants, A, self.disc(A, "c")), "rebuilt")
        track = ud.track_of(self.place)
        track.write_user(5, b"damaged".ljust(2048, b"\0"))
        track.path.write_bytes(track.data)
        self.assertEqual(self.run_it(wants, A, self.disc(A, "d")), "rebuilt")

    def test_a_failure_leaves_the_old_disc(self):
        old, other = self.disc(A, "a"), self.disc(A, "b", "--save", "SAVENAME_ON:002FC000:40")
        wants, third = self.wants(other), self.disc(A, "c", "--save", "OTHERNAMEON:002FC000:40")
        self.put(old)
        before = files(self.place.parent)
        self.assertEqual(self.run_it(wants, A), "failed")                           # no build
        self.assertEqual(self.run_it(wants, A, third), "failed")                    # a build pins.json does not name
        self.assertEqual(files(self.place.parent), before)

    def test_a_run_cut_off_between_the_two_renames_gives_the_old_disc_back(self):
        cue = self.disc(A, "a")
        wants = self.wants(cue)
        cue.parent.rename(self.folder / ("." + self.place.parent.name + ".old"))
        self.assertEqual(self.run_it(wants, A), "kept")

    def test_the_program_is_the_feeds_newest(self):
        self.assertEqual(ud.newest_program().parent.name, "rooms")
        roomdisc.check_program(ud.newest_program().read_bytes())


if __name__ == "__main__":
    unittest.main()
