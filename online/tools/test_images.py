"""online/tools/test_images.py -- every disc is made from a dump players have (images.json), and mkonline.py refuses another."""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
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


if __name__ == "__main__":
    unittest.main()
