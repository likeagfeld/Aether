"""A disc for both modems has a match id of its own: the helper has to know it as it knows the same game's disc before it. With another pad width in
START the hook takes no session, and the game starts as from the shop."""
import sys
import unittest
import unittest.mock
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path[:0] = [str(TOOLS), str(TOOLS.parent / "helper")]
import adapterfile  # noqa: E402
import mkonline  # noqa: E402
import sbhelper  # noqa: E402


class AdapterIds(unittest.TestCase):
    def test_the_helper_knows_each_as_the_disc_before(self):
        for code, new in mkonline.ADAPTER_IDS.items():
            old = mkonline.MATCH_IDS.get(code)
            if old:
                with self.subTest(code):
                    self.assertEqual(sbhelper.game_seats("", int(new, 16))[1:], sbhelper.game_seats("", int(old, 16))[1:])


class Places(unittest.TestCase):
    def test_no_piece_reaches_into_the_second_processors_stack(self):
        """Guardian Heroes: its picture unpacker pushed two addresses at 06000F88, over the last two words of the module, and both consoles stopped"""
        for name, g in adapterfile.GAMES.items():
            with self.subTest(name):
                adapterfile.script(name)
        g = adapterfile.GAMES["guardian-heroes"]
        with self.subTest("a piece up to 06000F90"), unittest.mock.patch.dict(adapterfile.GAMES, {"guardian-heroes": g._replace(
                pieces=(g.pieces[0], (0x06000D58, 0x06000F90, ("p2_off",))))}), self.assertRaises(SystemExit):
            adapterfile.script("guardian-heroes")


if __name__ == "__main__":
    unittest.main()
