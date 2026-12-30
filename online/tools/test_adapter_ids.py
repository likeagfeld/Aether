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


# The line at which 95 of 100 visits had begun, in play over the emulated adapter (visits logs): the games whose V-BLANK-IN visit is over early
BEGUN = {"cho-aniki": 242, "manx-tt": 243, "nights": 240, "street-fighter-alpha": 226, "guardian-heroes": 238, "sonic-r": 239, "three-dirty-dwarves": 228,
         "virtua-racing": 229, "puzzle-fighter": 227, "street-racer": 257, "puyo-puyo-sun": 249, "puzzle-bobble-3": 253}
WHOLE, LAST_BYTE, SLOWER = 39, 2, 4     # lines: a frame of 8 bytes each way takes up to 2,428 us; the line is looked at before each byte; an adapter 10 % slower


class Limits(unittest.TestCase):
    def test_a_visit_has_the_time_for_a_whole_frame(self):
        """Puzzle Bobble 3: begun at line 252 and over at line 24, 464 of 1,048 visits were cut, the ring filled and 500 steps took 653 fields"""
        for name, at in BEGUN.items():
            with self.subTest(name):
                self.assertLessEqual(at + WHOLE + SLOWER - LAST_BYTE - 263, adapterfile.GAMES[name].until)


if __name__ == "__main__":
    unittest.main()
