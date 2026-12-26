"""online/tools/test_images.py -- every disc is made from a dump players have (vanilla_md5.json), mkonline.py refuses another,
and no offered feed row demands one (that test and the list's form are likeagfeld's)."""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mkonline  # noqa: E402


class Images(unittest.TestCase):
    def test_every_games_image_is_a_real_dump(self):
        own = {n: g for n, g in mkonline.GAMES.items() if g.patch}
        self.assertGreater(len(own), 20)
        self.assertEqual([n for n, g in own.items() if not mkonline.known_image(g.md5)], [])

    def test_a_changed_copy_is_refused_before_anything_is_read(self):
        opened = "cc19a4caafe2b731c9036bcf974ee6b0"        # Sega Rally with its area opened to JTUBKAEL
        self.assertFalse(mkonline.known_image(opened))
        games = dict(mkonline.GAMES, SBRALJ=mkonline.GAMES["SBRALJ"]._replace(md5=opened))
        with mock.patch.object(mkonline, "GAMES", games), self.assertRaises(SystemExit) as stop:
            mkonline.make("SBRALJ", "no such.cue", "nowhere")
        self.assertIn("Redump", str(stop.exception))

    def test_the_two_lists_share_no_md5_and_every_md5_is_one(self):
        doc = json.loads((HERE / "vanilla_md5.json").read_text(encoding="utf-8"))
        self.assertEqual(set(doc["vanilla"]) & set(doc["not_vanilla"]), set())
        for m in list(doc["vanilla"]) + list(doc["not_vanilla"]):
            self.assertRegex(m, r"^[0-9a-f]{32}$")

    def test_every_offered_row_demands_a_listed_vanilla_track_01(self):
        doc, wrong = json.loads((HERE / "vanilla_md5.json").read_text(encoding="utf-8")), []
        for r in json.loads((HERE.parent / "aether" / "games.json").read_text(encoding="utf-8"))["games"]:
            m, = [t["md5"].lower() for t in r["source"]["tracks"] if t["track"] == 1]
            if r.get("aether_ready") is True and m not in doc["vanilla"]:
                wrong.append("%s: %s (%s)" % (r["display_name"], m, doc["not_vanilla"].get(m, "in neither list")))
        self.assertEqual(wrong, [])


if __name__ == "__main__":
    unittest.main()
