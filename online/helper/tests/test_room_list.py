#!/usr/bin/env python3
"""The list of room programs: the feed's, the helper's generated copy of it (online/tools/mkrooms.py), and when one may
be retired.  /usr/bin/python3 -m unittest -v test_room_list"""

import copy
import hashlib
import importlib.util
import json
import os
import shutil
import tempfile
import unittest
import zlib

import test_lobby

sb, REPO = test_lobby.sb, test_lobby.REPO
_spec = importlib.util.spec_from_file_location("mkrooms", os.environ.get("MKROOMS_UNDER_TEST") or
                                               os.path.join(REPO, "tools", "mkrooms.py"))
mk = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mk)
OLD_FILE, NEW_FILE = b"room program 1.1", b"room program 1.2"
OLD, NEW = ("%08X" % (zlib.crc32(b) & 0xFFFFFFFF) for b in (OLD_FILE, NEW_FILE))
NEXT = "33333333"


class Committed(unittest.TestCase):
    def test_the_helpers_table_is_the_feeds(self):
        self.assertEqual(mk.problems(helper=test_lobby.SUT), [])

    def test_every_offered_game_has_its_newest_disc_and_the_one_before(self):
        with open(os.path.join(REPO, "aether", "games.json"), encoding="utf-8") as f:
            ids = sorted(int(e["match_id"], 16) for e in json.load(f)["games"] if e["aether_ready"])
        self.assertEqual(sorted(sb.ROOM_PROGRAMS), ids)
        for game, rows in sb.ROOM_PROGRAMS.items():
            self.assertIn([r[3] for r in rows], (["newest"], ["retired", "newest"]), "%08X" % game)    # one: its first with this id
            self.assertEqual(len({r[0] for r in rows}), 1)                              # the same game data
        self.assertEqual(len({r[-1][2] for r in sb.ROOM_PROGRAMS.values()}), 1)         # one newest room program for all


class Tool(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.feed = {"format": 1, "room_programs": [], "games": [
            {"disc": "SBONE", "match_id": "AAAA0001",
             "rooms": [self.row(OLD, "fine", 1), self.row(NEW, "newest", 2)]},
            {"disc": "SBTWO", "match_id": "AAAA0002", "rooms": [self.row(NEW, "newest", 3)]},
            {"disc": "SBOLD", "match_id": "AAAA0003"}]}
        for pid, v, data in ((OLD, "1.1", OLD_FILE), (NEW, "1.2", NEW_FILE)):
            self.program(pid, v, data)
        self.helper = os.path.join(self.dir, "sbhelper.py")
        with open(self.helper, "w") as f:
            f.write("A = 1\nROOM_PROGRAMS = {}\nB = 2\n")

    @staticmethod
    def row(pid, state, n, game="v0.9"):
        return {"id": pid, "game": game, "data": "D000000%d" % n, "build": "B000000%d" % n, "body": "%032x" % n,
                "state": state}

    def program(self, pid, version, data):
        with open(os.path.join(self.dir, pid + ".bin"), "wb") as f:
            f.write(data)
        self.feed["room_programs"].append({"id": pid, "version": version, "file": pid + ".bin",
                                           "sha256": hashlib.sha256(data).hexdigest()})

    def bad(self):
        return "\n".join(mk.feed_problems(self.feed, self.dir))

    def table(self):
        with open(self.helper) as f:
            text = f.read()
        ns = {}
        exec(text, ns)
        self.assertEqual((ns["A"], ns["B"]), (1, 2))            # nothing else in the file moved
        return ns["ROOM_PROGRAMS"]

    def test_write_makes_the_table_again_and_again_and_empty(self):
        for _ in range(2):
            mk.write(self.feed, self.helper, self.dir)
            self.assertEqual(mk.problems(self.feed, self.helper, self.dir), [])
            self.assertEqual(self.table(), {
                0xAAAA0001: ((0xD0000001, 0xB0000001, int(OLD, 16), "fine", "v0.9", "1.1"),
                             (0xD0000002, 0xB0000002, int(NEW, 16), "newest", "v0.9", "1.2")),
                0xAAAA0002: ((0xD0000003, 0xB0000003, int(NEW, 16), "newest", "v0.9", "1.2"),)})
        for e in self.feed["games"]:
            e.pop("rooms", None)
        self.assertIn("run mkrooms.py write", mk.problems(self.feed, self.helper, self.dir)[0])
        mk.write(self.feed, self.helper, self.dir)
        self.assertEqual(self.table(), {})

    def test_a_table_typed_by_hand_is_found(self):
        mk.write(self.feed, self.helper, self.dir)
        with open(self.helper) as f:
            text = f.read()
        with open(self.helper, "w") as f:
            f.write(text.replace("0xB0000002", "0xB0000009"))
        self.assertTrue(mk.problems(self.feed, self.helper, self.dir))

    def test_retiring_the_newest_makes_the_one_before_it_newest_again(self):
        self.feed["games"].pop(1)
        mk.retire(self.feed, NEW, folder=self.dir)
        self.assertEqual([r["state"] for r in self.feed["games"][0]["rooms"]], ["newest", "retired"])

    def test_retiring_an_older_one_leaves_the_newest(self):
        mk.retire(self.feed, OLD, folder=self.dir)
        self.assertEqual([r["state"] for r in self.feed["games"][0]["rooms"]], ["retired", "newest"])

    def test_the_only_one_a_game_has_cannot_be_retired_and_no_game_changes(self):
        was = copy.deepcopy(self.feed)
        with self.assertRaises(mk.ListError):
            mk.retire(self.feed, NEW, folder=self.dir)          # SBTWO has no other
        self.assertEqual(self.feed, was)
        mk.retire(self.feed, NEW, ["SBONE"], self.dir)
        self.assertEqual(self.feed["games"][1], was["games"][1])

    def test_the_one_that_would_be_newest_must_be_in_the_feed(self):
        self.feed["games"].pop(1)
        was = copy.deepcopy(self.feed)
        os.remove(os.path.join(self.dir, OLD + ".bin"))
        with self.assertRaises(mk.ListError):
            mk.retire(self.feed, NEW, folder=self.dir)
        self.assertEqual(self.feed, was)
        with self.assertRaises(mk.ListError):
            mk.retire(self.feed, NEXT, folder=self.dir)         # nobody has it

    def test_the_feeds_mistakes_are_named_and_nothing_is_written(self):
        rows = self.feed["games"][0]["rooms"]
        for change, says in ((lambda: rows[0].update(state="newest"), "2 room programs are newest"),
                             (lambda: rows[1].update(state="fine"), "0 room programs are newest"),
                             (lambda: rows[1].update(id=NEXT), "not in the feed"),
                             (lambda: rows[0].update(build="0" * 8), "a bad row"),
                             (lambda: rows[0].update(game='v"'), "a bad row"),
                             (lambda: rows[0].pop("body"), "a bad row"),
                             (lambda: rows[0].update(body="AB" * 16), "a bad row"),
                             (lambda: rows[0].update(data="D0000002", build="B0000002"), "the same disc"),
                             (lambda: self.feed["room_programs"][1].update(sha256="0" * 64), "not the file")):
            was = copy.deepcopy(self.feed)
            change()
            self.assertIn(says, self.bad())
            with self.assertRaises(mk.ListError):
                mk.write(self.feed, self.helper, self.dir)
            self.feed.clear()
            self.feed.update(was)
            rows = self.feed["games"][0]["rooms"]
        self.assertEqual(self.table(), {})

    def test_a_program_whose_crc_is_not_its_id_is_named(self):
        self.program(NEXT, "1.3", b"room program 1.3")          # its sha256 is right
        self.assertEqual(self.bad(), "room program %s: %s.bin has the id %08X" % (
            NEXT, NEXT, zlib.crc32(b"room program 1.3") & 0xFFFFFFFF))
        with self.assertRaises(mk.ListError):
            mk.write(self.feed, self.helper, self.dir)

    def test_the_id_is_of_the_file_zero_filled_to_four_bytes_as_on_a_disc(self):
        self.program("%08X" % (zlib.crc32(b"room program 1.10\0\0\0") & 0xFFFFFFFF), "1.10", b"room program 1.10")
        self.assertEqual(self.bad(), "")


if __name__ == "__main__":
    unittest.main()
