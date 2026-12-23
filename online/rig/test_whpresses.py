#!/usr/bin/env python3
"""whpresses.py on a stand-in game whose answers are known.   /usr/bin/python3 -m unittest -v test_whpresses"""

import json
import sys
import tempfile
import types
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import whpresses as wp  # noqa: E402

LOGIC, NOISE = ((0x1000, 0x1040),), ((0x1030, 0x1040),)         # the pads as the game keeps them, at 0x1030


class Game:
    """Two seats, a run a field: a heat, then events of turns 1 2 1 2, 300 runs each. reads(event, who, into, seat, pad,
    left): whether that pad does something there."""
    TURNS = [(500, 800, 0, (0, 1))] + [(1000 * e + 300 * k, 1000 * e + 300 * k + 300, e, (k % 2,))
                                       for e in (1, 2) for k in range(3)]
    noise = 0

    def __init__(self, reads):
        self.reads, self.run, self.fields, self.ram = reads, 0, 0, bytearray(0x40)
        self.local = self.bot = None
        self.pads, self.held, self.hold_at = {}, {}, set()
        self.s = types.SimpleNamespace(peek=self.peek)
        Game.noise += 1
        self.ram[0x20] = Game.noise if self.odd else 0

    odd = False

    def at(self, run):
        return next(((e, who, run - a, b - run) for a, b, e, who in self.TURNS if a <= run < b), None)

    def peek(self, addr, n):
        t = self.at(self.run)
        if addr == wp.STATE:
            return b"\0\1" if self.run > 400 else b"\0\0"
        if addr == wp.STEP:
            return b"\0\x0a" if t else b"\0\x0e"
        if addr == wp.TURN:
            return bytes(t is not None and k in t[1] for k in range(4))
        return bytes(self.ram[addr - 0x1000:addr - 0x1000 + n])

    def state(self):
        return dict(run=self.run)

    def field(self, pads):
        for s in (0, 1):
            self.pads[s, self.run + wp.DELAY] = self.bot(self.run + wp.DELAY, 1) if s else self.local(self.run)
            pad = self.pads.get((s, self.run), 0) & ~self.pads.get((s, self.run - 1), 0)      # a press, not a hold
            self.ram[0x30 + s] = pad >> 8
            t = self.at(self.run)
            if pad and (t is None or s in t[1]):        # what a press always does
                if t is None or t[2] >= 50:
                    self.ram[s] = (self.ram[s] + (pad >> 8) + 1) & 0xFF
            if pad and t and self.reads(t[0], t[1], t[2], s, pad, t[3]):
                self.ram[8] = (self.ram[8] + 1) & 0xFF
        if self.run in self.hold_at and self.run not in self.held:
            self.held[self.run] = self.logic_hash()
        self.run += 1
        self.fields += 1


class Presses(unittest.TestCase):
    def study(self, reads, odd=False):
        make = lambda: type("G", (Game,), {"odd": odd})(reads)          # noqa: E731
        base = lambda run, seat: 0 if run < 400 else 0x0400 if run % 2 else 0      # noqa: E731
        return wp.study(make, 2, 3, base, lambda h, name: "plus00" in name, LOGIC, NOISE, lambda m: None)

    def test_a_game_that_reads_only_its_skier(self):
        out = self.study(lambda *a: False)
        self.assertTrue(out["control"].endswith("points repeat"), out["control"])
        self.assertEqual({k: v[0] for k, v in out["answers"].items()},
                         {"%s %d" % (m, e): "does nothing" for m in wp.MODES for e in (1, 2)})
        self.assertEqual([t[1] for t in out["turns"]], [(0, 1)] + [(0,), (1,), (0,)] * 2)
        self.assertEqual(sorted({s[2] for s in out["shots"]}), list(wp.SHOTS))

    def test_each_kind_of_press_is_told_from_the_others_and_event_from_event(self):
        for reads, want in ((lambda e, who, into, s, pad, left: e == 1 and s not in who and 60 < into and left > 30, "waiting 1"),
                            (lambda e, who, into, s, pad, left: e == 2 and s in who and into < 10, "early 2"),
                            (lambda e, who, into, s, pad, left: e == 1 and s not in who and left < 10, "over 1")):
            out = self.study(reads)
            got = [k for k, v in out["answers"].items() if v[0] == "matters"]
            self.assertEqual(got, [want], out["answers"])
            self.assertIn("00001008-00001008", out["answers"][want][1])
            self.assertEqual(len(out["answers"]), 6)            # the events after it are told all the same

    def test_a_game_that_does_not_repeat_answers_nothing(self):
        out = self.study(lambda *a: False, odd=True)
        self.assertIn("nothing below can be told", out["control"])
        self.assertEqual(out["answers"], {})
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "presses.json").write_text(json.dumps(out))
            v = wp.verdict(d)
            self.assertEqual({x[0] for x in v}, {"NOT SEEN"})
            self.assertEqual(wp.verdict(Path(d) / "none")[0][0], "NOT SEEN")

    def test_the_answers_as_text_and_as_checks(self):
        out = self.study(lambda e, who, into, s, pad, left: e == 1 and s not in who and 60 < into and left > 30)
        text = wp.table_text(out)
        self.assertIn("ski jumping", text[2])
        self.assertIn("a waiting player's buttons in the turn matters", text[2])
        self.assertIn("shots not black", text[2])
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "presses.json").write_text(json.dumps(out))
            v = wp.verdict(d)
        self.assertEqual({x[0] for x in v}, {"PASS"}, v)
        self.assertTrue([x for x in v if x[1] == "ski jumping: waiting" and x[2].startswith("matters")])


if __name__ == "__main__":
    unittest.main()
