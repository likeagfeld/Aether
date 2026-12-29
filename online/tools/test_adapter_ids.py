"""A disc for both modems has a match id of its own: the helper has to know it as it knows the same game's disc before it. With another pad width in
START the hook takes no session, and the game starts as from the shop."""
import sys
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path[:0] = [str(TOOLS), str(TOOLS.parent / "helper")]
import mkonline  # noqa: E402
import sbhelper  # noqa: E402


class AdapterIds(unittest.TestCase):
    def test_the_helper_knows_each_as_the_disc_before(self):
        for code, new in mkonline.ADAPTER_IDS.items():
            old = mkonline.MATCH_IDS.get(code)
            if old:
                with self.subTest(code):
                    self.assertEqual(sbhelper.game_seats("", int(new, 16))[1:], sbhelper.game_seats("", int(old, 16))[1:])


if __name__ == "__main__":
    unittest.main()
