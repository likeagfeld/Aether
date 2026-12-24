"""online/tools/test_feedcheck.py -- feedcheck.py, the release check: every disc with rows has its newest build added.
A game rebuilt with mkaether.py make keeps its rows; until mkrooms.py add runs for the new disc, the check fails."""
import hashlib
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import feedcheck  # noqa: E402
import mkrooms  # noqa: E402
import roomdisc  # noqa: E402
import test_roomdisc as fixture  # noqa: E402

A, B = fixture.A, fixture.B


class Committed(unittest.TestCase):
    def test_the_feed_in_the_tree_has_every_newest_build_added(self):
        feed = json.loads(Path(feedcheck.FEED).read_text(encoding="utf-8"))
        self.assertEqual(feedcheck.problems(feed), [])


class Check(fixture.Room):
    def setUp(self):
        super().setUp()
        self.feed = {"room_programs": [], "games": [{"disc": "SBONE", "match_id": None, "version": "v0.9", "target": {}},
                                                    {"disc": "SBOLD", "match_id": "AAAA0003", "version": "v0.2",
                                                     "target": {"track01_md5": "0" * 32}}]}
        for v, p in (("1.1", A), ("1.2", B)):
            (self.tmp / (v + ".bin")).write_bytes(p)
            self.feed["room_programs"].append({"id": "%08X" % roomdisc.program_id(p), "version": v, "file": v + ".bin",
                                               "sha256": hashlib.sha256(p).hexdigest()})

    def made(self, cue, version):
        """What mkaether.py make leaves for this disc: a new target and version, the rows carried over."""
        t = self.track(cue)
        self.feed["games"][0].update(match_id="%08X" % roomdisc.parse_stamp(roomdisc.read_stamp(t)).match_id,
                                     version=version, target={"track01_md5": hashlib.md5(t.data).hexdigest()})

    def add(self, cue):
        mkrooms.add(self.feed, "SBONE", str(cue), str(self.tmp))

    def both(self, cue):
        return feedcheck.problems(self.feed), feedcheck.disc_problems(self.feed, {"SBONE": cue})

    def test_a_game_with_no_rows_and_a_game_whose_disc_was_added_pass(self):
        cue = self.make(A, name="a")
        self.made(cue, "v0.9")
        self.assertEqual(self.both(cue), ([], []))                  # no rows yet: nothing to hold it to
        self.add(cue)
        self.assertEqual(self.both(cue), ([], []))

    def test_a_rebuilt_game_whose_add_was_forgotten_fails_with_and_without_its_disc(self):
        old = self.make(A, name="a")
        self.made(old, "v0.9")
        self.add(old)
        new = self.make(B, name="b")
        self.made(new, "v0.10")                                     # make ran, add did not
        free, disc = self.both(new)
        self.assertEqual(len(free), 1)
        self.assertIn("SBONE: its newest row is the disc of v0.9, its entry makes v0.10", free[0])
        self.assertEqual(len(disc), 1)
        self.assertIn("SBONE: its newest row is not this disc", disc[0])
        self.add(new)
        self.assertEqual(self.both(new), ([], []))
        self.assertEqual([r["state"] for r in self.feed["games"][0]["rooms"]], ["fine", "newest"])

    def test_the_disc_in_the_folder_must_be_the_one_the_entry_makes(self):
        old = self.make(A, name="a")
        self.made(old, "v0.9")
        self.add(old)
        other = self.make(B, name="b")                              # a disc the feed does not make
        self.assertEqual(feedcheck.problems(self.feed), [])
        bad = feedcheck.disc_problems(self.feed, {"SBONE": other})
        self.assertEqual(len(bad), 1)
        self.assertIn("is not the disc its entry makes", bad[0])
        self.assertEqual(feedcheck.disc_problems(self.feed, {"SBONE": self.tmp / "none.cue"}), [])     # not there: not read

    def test_a_row_made_newest_by_hand_fails(self):
        old = self.make(A, name="a")
        self.made(old, "v0.9")
        self.add(old)
        new = self.make(B, name="b")
        self.made(new, "v0.10")
        self.add(new)
        rows = self.feed["games"][0]["rooms"]
        rows[0]["state"], rows[1]["state"] = "newest", "fine"
        self.assertIn("v0.9", feedcheck.problems(self.feed)[0])
        self.assertIn("not this disc", feedcheck.disc_problems(self.feed, {"SBONE": new})[0])
        rows[0]["state"] = "fine"
        self.assertIn("0 rows are newest", feedcheck.problems(self.feed)[0])


if __name__ == "__main__":
    unittest.main()
