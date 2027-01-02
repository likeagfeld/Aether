"""A disc for both modems has a match id of its own: the helper has to know it as it knows the same game's disc before it. With another pad width in
START the hook takes no session, and the game starts as from the shop."""
import re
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
            old = mkonline.MODEM_IDS.get(code) or mkonline.MATCH_IDS.get(code)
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


# Main stacks that begin near the module: how far down they came in play over the emulated adapter, with a visit in it and V-BLANK-OUT's work in that
# (write logs)
STACK = {"nights": 0x06001BA8, "guardian-heroes": 0x06001A84, "die-hard": 0x06001CB0, "sonic-r": 0x06001B30, "duke-nukem-3d": 0x06006158}
DEEPER = 100    # bytes: V-BLANK-IN in the middle of a status read and V-BLANK-OUT in the deepest part of a visit, at once: 68 by reading
# Main stacks that begin elsewhere (the value at the first visit, emulated). FAR: a reserve, not a measured depth
STARTS = {"battle-garegga": 0x06005C28, "cho-aniki": 0x06010000, "cotton-boomerang": 0x06043068, "decathlete": 0x06005910, "dodonpachi": 0x0602FFA8,
          "fighting-vipers": 0x060FFC00, "megamix": 0x060FFC00, "virtua-fighter-2": 0x060FFC00, "fire-pro-s": 0x060FFC00, "guardian-force": 0x06012BD4,
          "keriotosse": 0x0600BC20, "legend-of-oasis": 0x060F7D34, "manx-tt": 0x0601209C, "radiant-silvergun": 0x06015C7C,
          "three-dirty-dwarves": 0x06004000, "virtual-on": 0x06100000, "warcraft-ii": 0x060653C0, "winter-heat": 0x06012834, "bomberman": 0x060BCBC0,
          "sega-rally": 0x0604FD5C,
          # the lowest word written, over a whole play
          "street-fighter-alpha": 0x06008724, "blast-chamber": 0x060FF84C, "death-tank": 0x0605A3F0, "astal": 0x06001AC8}
FAR = 0x1000
# Nobody has measured these yet: a name leaves the list for one of the two above, never without a play
UNKNOWN = {"burning-rangers", "street-racer", "virtua-racing", "puzzle-fighter", "sexy-parodius", "salamander", "batsugun",
           "elevator-action", "daytona", "puyo-puyo-sun", "puzzle-bobble-3", "shadows-of-the-tusk", "virtua-fighter-remix", "worldwide-soccer-98"}
# The second processor's stacks: the lowest word written, over a whole play. Where a piece ends near one it takes no interrupt, or what one needs is in it
SECOND = {"astal": (0x06000EC4,), "battle-garegga": (0x06001DC8,), "blast-chamber": (0x06001CEC,), "burning-rangers": (0x06000FB0,),
          "cho-aniki": (0x06000FB0,), "cotton-boomerang": (0x06001D30,), "death-tank": (0x06000FF4,), "die-hard": (0x06000DC8,),
          "dodonpachi": (0x06000FF0, 0x06001DFC), "duke-nukem-3d": (0x06000E10,), "fighting-vipers": (0x06000F68,), "fire-pro-s": (0x06000E30,),
          "guardian-force": (0x06000FF8, 0x06001D30), "guardian-heroes": (0x06000F88,), "keriotosse": (0x06000FF8, 0x06001DDC),
          "manx-tt": (0x06000FF8,), "megamix": (0x06000F5C,), "nights": (0x06000FF4,), "radiant-silvergun": (0x06001DDC,),
          "sonic-r": (0x06000FF8, 0x060016B0), "street-fighter-alpha": (0x06000FA0,), "three-dirty-dwarves": (0x06000FB4,),
          "virtua-fighter-2": (0x06000F70,), "virtual-on": (0x06000F9C,), "winter-heat": (0x06001DDC,)}


def pieces(name):
    g = adapterfile.GAMES[name]
    return [(lo, hi) for lo, hi, _ in g.pieces] or [(g.base, g.end)]


class Stack(unittest.TestCase):
    def test_every_game_is_in_one_list(self):
        self.assertEqual(sorted([*STACK, *STARTS, *UNKNOWN]), sorted(adapterfile.GAMES))

    def test_the_module_lies_below_the_main_stack(self):
        """Guardian Heroes: 36 bytes were left between the module's end and the lowest word written"""
        for name, low in STACK.items():
            with self.subTest(name):
                self.assertLessEqual(max(hi for lo, hi in pieces(name) if lo < low), low - DEEPER)

    def test_no_piece_lies_under_a_stack_that_begins_elsewhere(self):
        for name, start in STARTS.items():
            with self.subTest(name):
                self.assertEqual([p for p in pieces(name) if p[0] < start and p[1] > start - FAR], [])

    def over(self, name):
        return [p for p in pieces(name) for low in SECOND[name] if p[0] < low < p[1]]

    def test_no_piece_lies_in_the_second_processors_stack(self):
        for name in SECOND:
            with self.subTest(name):
                self.assertEqual(self.over(name), [])
        g = adapterfile.GAMES["burning-rangers"]
        with self.subTest("a piece up to 06000FC0"), unittest.mock.patch.dict(adapterfile.GAMES, {"burning-rangers": g._replace(
                pieces=((0x06000D58, 0x06000FC0, ()),))}):
            self.assertEqual(len(self.over("burning-rangers")), 1)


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

    def test_a_wait_that_reads_the_module_all_the_time_is_idle_in_it_too(self):
        """DoDonPachi: V-BLANK-IN met its wait inside the module's status read in 2 of 3 fields and counted it as work; the packets left in the
        picture instead, 40 lines of the step's own time each, and 3,300 steps took 159 fields more"""
        g = adapterfile.GAMES["dodonpachi"]
        self.assertLessEqual(g.idle, g.base)
        self.assertGreaterEqual(g.idle + g.span, g.end)

    def test_a_steps_exchange_is_over_before_v_blank_in(self):
        """Burning Rangers: its V-BLANK-IN routine asks for the pads at once and takes the port for it. 35 lines: 16 bytes each way, emulated."""
        text = (TOOLS.parent / "patches/common/p2mod/p2mod.c").read_text("utf-8")
        last = int(re.search(r"^#define LS_P2_STEP_LAST (\d+)$", text, re.M).group(1))
        self.assertLess(last + 35 * 5 // 4, 224)
        self.assertIn("(c || LS_P2_LINE() < LS_P2_STEP_LAST)", text)
        g = adapterfile.GAMES["burning-rangers"]
        self.assertEqual((g.chunk, g.step), (16, 7))
        self.assertEqual([c[0] for c in g.code], ["hook_wait"] * 2)

    def test_a_packets_exchange_is_over_before_v_blank_out(self):
        """Three Dirty Dwarves asks for its frame change in V-BLANK-OUT, line 262. Behind a full frame its packet, at line 258, had a second
        exchange at once: it kept the interrupt out to line 18, and the picture came a field late. 23 lines: 8 bytes each way, emulated."""
        g = adapterfile.GAMES["three-dirty-dwarves"]
        self.assertEqual(g.chunk, 8)
        self.assertTrue(g.clear)
        self.assertLessEqual(g.clear + 23 * 5 // 4, 262)
        self.assertIn("-DLS_P2_CLEAR=%d" % g.clear, adapterfile.flags("three-dirty-dwarves"))
        self.assertEqual([n for n in adapterfile.GAMES if "LS_P2_CLEAR" in adapterfile.flags(n)], ["three-dirty-dwarves"])

    def test_no_read_before_a_frame_change_asked_for_in_v_blank_out(self):
        """Keriotosse asks for the frame change in its V-BLANK-OUT routine, behind the hook's read of the modem. Over the adapter the read took it
        past the VDP1's look: 1,788 of 1,872 frames came a field late. The call of ls_rx goes there, the rest of ls_vbl_core stays. Three Dirty
        Dwarves was like it, over the modem too: its hook reads behind the game's routine now.
        Found by the source: a hook.c that chains V-BLANK-OUT by name and calls ls_vbl_read2 in ls_vbl_core.
        Not found: Batsugun, whose hook_vblank calls ls_rx itself before the game's routine (not measured), and WarCraft II, which takes its vector
        as it runs (its frame change is asked for in V-blank, 19 lines before)"""
        reads = re.compile(r"void ls_vbl_core\(void\)\s*\{[^}]*ls_vbl_read2\(\)")
        names = [n for n in adapterfile.GAMES for s in [(adapterfile.PATCHES / n / "hook.c")] if s.is_file() for t in [s.read_text(encoding="utf-8")]
                 if "ls_vbl_chain(LS_VEC_VBLANK_OUT)" in t and reads.search(t)]
        self.assertEqual(names, ["keriotosse"])
        for name in names:
            with self.subTest(name):
                self.assertIn(("ls_vbl_core", 0x30, "D108410B", "00090009"), adapterfile.GAMES[name].code)


if __name__ == "__main__":
    unittest.main()
