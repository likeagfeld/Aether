#!/usr/bin/env python3
"""whpresses.py on a stand-in game whose answers are known.   /usr/bin/python3 -m unittest -v test_whpresses"""

import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from games.winter_heat import wh_bits  # noqa: E402
import whpresses as wp  # noqa: E402

LOGIC, NOISE = ((0x1000, 0x1040),), ((0x1030, 0x1040),)         # the pads as the game keeps them, at 0x1030


class Game:
    """Two seats, a run a field: a character select every seat must confirm, a heat, then events of turns 1 2 1 2, 300 runs each. reads(event, who, into, seat, pad,
    left): whether that pad does something there."""
    TURNS = [(500, 800, 0, (0, 1))] + [(1000 * e + 300 * k, 1000 * e + 300 * k + 300, e, (k % 2,))
                                       for e in (1, 2) for k in range(3)]
    noise = 0
    fault = None        # "menus": the select never ends; "attract": demos for ever; "load": no step from the first event on
    clock = [0.0]       # the study's clock, `dt` a field
    dt = 1 / 150.0

    def __init__(self, reads):
        self.reads, self.run, self.fields, self.ram = reads, 0, 0, bytearray(0x40)
        self.t, self.picked = 0, set()      # the game's own time: it stands at 450 until both have picked
        self.local = self.bot = None
        self.pads, self.held, self.hold_at = {}, {}, set()
        self.s = types.SimpleNamespace(peek=self.peek)
        Game.noise += 1
        self.ram[0x20] = Game.noise if self.odd else 0

    odd = False

    def at(self, run):
        return next(((e, who, run - a, b - run) for a, b, e, who in self.TURNS if a <= run < b), None)

    def peek(self, addr, n):
        t = self.at(self.t)
        if self.fault == "attract" and addr in (wp.STATE, wp.STEP):
            return bytes([0, self.run // 900 % 2 if addr == wp.STATE else self.run // 100 % 9])
        if addr == wp.STATE:
            return b"\0\1" if self.t > 400 else b"\0\0"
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
            t = self.at(self.t)
            if pad and self.run > 420:
                self.picked.add(s)
            if pad and (t is None or s in t[1]):        # what a press always does
                if t is None or t[2] >= 50:
                    self.ram[s] = (self.ram[s] + (pad >> 8) + 1) & 0xFF
            if pad and t and self.reads(t[0], t[1], t[2], s, pad, t[3]):
                self.ram[8] = (self.ram[8] + 1) & 0xFF
        if self.run in self.hold_at and self.run not in self.held:
            self.held[self.run] = self.logic_hash()
        self.clock[0] += self.dt
        self.fields += 1
        if self.fault == "load" and self.t >= 600:
            return
        self.run += 1
        self.t += self.t < 450 or len(self.picked) == 2 and self.fault != "menus"


class Presses(unittest.TestCase):
    def study(self, reads, odd=False, **game):
        make = lambda meter: type("G", (Game,), dict(game, odd=odd))(reads)        # noqa: E731
        self.said, self.shots, self.saved = [], [], []
        Game.clock[0] = 0.0
        return wp.study(make, 2, 3, wh_bits, lambda h, name: (self.shots.append(name), "plus00" in name)[1], LOGIC, NOISE,
                        self.said.append, lambda: Game.clock[0], lambda out: self.saved.append(json.dumps(out)))

    def stopped(self, why, **game):
        out = self.study(lambda *a: False, **game)
        self.assertIn(why, out["stopped"])
        self.assertIn("stopped.png", self.shots)
        self.assertIn("STOPPED", self.said[-2])
        self.assertRegex(out["stopped"], r"\(run \d+, state \d step \w\w turn of .*, event \d\)$")
        self.assertEqual(json.loads(self.saved[-1])["stopped"], out["stopped"])
        self.assertIn("STOPPED", wp.table_text(out)[0])
        return out

    def test_menus_that_are_never_left_stop_it(self):
        self.stopped("first pass: no event in", fault="menus")
        self.assertLessEqual(Game.clock[0], wp.FIRST_S + 1)

    def test_an_attract_loop_stops_it(self):
        self.stopped("first pass: no event in", fault="attract")

    def test_a_load_that_never_ends_stops_it(self):
        self.stopped("no step for 3601 fields", fault="load")

    def test_a_slow_mac_stops_it_at_the_first_event_s_time_and_a_slower_event_at_its_own(self):
        out = self.stopped("no event in 301 s", dt=1.0)
        self.assertIsNone(out["control"])
        with mock.patch.object(wp, "EVENT_S", 60.0):                    # (its events are shorter than the game's)
            self.stopped("not over, or no other after it", dt=0.4)

    def test_the_whole_study_has_its_limit_and_keeps_what_it_found(self):
        out = self.stopped("the whole study's limit, 40 min", dt=0.16)
        self.assertTrue(out["turns"])
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "presses.json").write_text(self.saved[-1])
            v = wp.verdict(d)
        self.assertEqual(v[0][:2], ("NOT SEEN", "it ran to the end"))

    def test_it_says_where_the_game_is_every_10_s(self):
        self.study(lambda *a: False)
        lines = [m for m in self.said if "fields/s" in m]
        self.assertGreater(len(lines), 3)
        self.assertRegex(lines[0], r"^first pass: 150 fields/s, 150 runs/s, run \d+, state 1 step 0A turn of \w+, event \d$")
        self.assertLess(abs(len(lines) - Game.clock[0] / 10), 8)

    def test_a_seat_that_never_picks_its_skier_is_the_stop_of_2026_12_23(self):
        play = wp.Pass.play
        wp.Pass.play = lambda p, seat, frame: 0 if seat and frame > 400 and p.now[1] != 0x0A else play(p, seat, frame)
        try:
            self.stopped("first pass: no event in")
        finally:
            wp.Pass.play = play
        self.assertIsNone(self.study(lambda *a: False)["stopped"])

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
