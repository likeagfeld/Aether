#!/usr/bin/env python3
"""hwdrive.py, the hardware session's driver, on simulated consoles (sim.py: real helpers, rooms and lockstep on the
helper tests' simulated internet): rooms, starts, presses through the helper's own remote pad, leaves, the loop, its
timeouts and its stops.  python3 -m unittest -v test_hwdrive  (from online/rig/hw/tests)"""

import json
import os
import socket
import tempfile
import threading
import unittest

import sim
import hwdrive as hd

sb = sim.sb
BM, GH = sim.test_switch.BM, sim.test_switch.GH
START, A, RIGHT = sb.PAD_BITS["START"], sb.PAD_BITS["A"], sb.PAD_BITS["RIGHT"]


class SimHelper:
    """hwdrive's view of one helper, on the simulation: the page's state and actions (the real Companion) and the ctl
    commands (the real Lockstep.ctl_pad, as DebugRemote.command calls it in a lockstep game)."""

    def __init__(self, t, name):
        self.t, self.name, self.calls, self.down, self.off = t, name, [], False, False
        self.at_menu = False
        self.active_answer = None
        self.l = next(l for l in t.all if l.name == name)

    def state(self):
        if self.down:
            raise OSError("no helper")
        return self.t.comp[self.name].state()[0]

    def do(self, req):
        self.calls.append(("do", dict(req)))
        return self.t.comp[self.name].act(dict(req))

    def ctl(self, words):
        c, ls = self.t.cons[self.name], self.l.ls
        if words[0] == "status":
            if self.at_menu:            # the game is over for this Saturn and its menu answers again
                return "ok status\ncall: 1 up, control mode\nwhere: menu AETHER"
            if self.off:                # the Saturn is not switched on yet: no call on the helper's line
                return "ok status\ncall: none\nwhere: no call"
            where = {"menu": "menu AETHER", "disc": "disc 00000001 X", "game": "game 00000001 X (lockstep)"}.get(
                c.state, "no call")
            return "ok status\ncall: x\nwhere: %s" % where
        self.calls.append(("ctl", list(words)))
        if words[0] == "active":        # the host's turn-taking setting: the helper takes it with no call up too
            return self.active_answer or "ok active player %s: for the games this helper hosts" % words[1]
        if c.state != "game":
            return "error: no call: the Saturn is not on this helper's line"
        if words[0] == "menu":
            return ls.ctl_pad(sb.PAD_ABCS, sb.PAD_COMBO_FIELDS, "menu: A+B+C+START %d" % sb.PAD_COMBO_FIELDS)
        return ls.ctl_pad(sb.parse_pad(words[1]), int(words[2]), "pad %s %s" % (words[1], words[2]))


def plan(games, **kw):
    p = {"peer": None, "first_host": True,
         "defaults": {"play_s": 8, "after_guest_s": 4, "guest_leaves": True, "starts": 1},
         "limits": {"total_s": 3600, "join_s": 60, "start_s": 60, "return_s": 60, "fails_in_row": 3, "helper_s": 20},
         "games": games}
    p.update(kw)
    return p


class Loop(sim.Sim):
    def drivers(self, games, tables=None, fps=20.0, **kw):
        a, b = self.pair(fps=fps)
        self.h = {n: SimHelper(self, n) for n in ("ALFA", "BRAVO")}
        self.rec = {"ALFA": [], "BRAVO": []}
        out = []
        for n, peer, first in (("ALFA", "BRAVO", True), ("BRAVO", "ALFA", False)):
            p = plan(games, peer=peer, first_host=first, **kw)
            out.append(hd.Driver(self.h[n], p, self.rec[n].append, clock=lambda: self.clock.t,
                                 wall=lambda: 1.7e9 + self.clock.t, tables=tables or {}))
        self.da, self.db = out
        return out

    def go(self, secs, until=None):
        return self.spin(secs, tickers=(self.da.tick, self.db.tick), until=until)

    def results(self, name, ev="start"):
        return [r for r in self.rec[name] if r["ev"] == ev]

    def all_out(self, name):
        return [row for _, row in sb.LsDownParser(2).feed(bytes(self.cons[name].log))]


class OneGame(Loop):
    def test_a_room_a_start_a_guest_leave_a_host_end_and_both_back_at_the_menu(self):
        self.drivers([{"id": "%08X" % BM, "title": "Saturn Bomberman"}], passes=1)
        self.assertTrue(self.go(200, until=lambda: self.da.phase == "done" and self.db.phase == "done"),
                        (self.da.phase, self.db.phase, self.rec))
        ha, gb = self.results("ALFA"), self.results("BRAVO")
        self.assertEqual([(r["role"], r["ok"], r["title"]) for r in ha], [("host", True, "Saturn Bomberman")])
        self.assertEqual([(r["role"], r["ok"]) for r in gb], [("guest", True)])
        self.assertEqual(ha[0]["sid"], gb[0]["sid"])
        self.assertRegex(ha[0]["sid"], "^[0-9a-f]{8}$")
        self.assertGreater(ha[0]["runs"], 150)                  # 8 + 4 s at 20 runs/s
        self.assertGreater(ha[0]["runs"], gb[0]["runs"])        # the host played on after the guest's leave
        self.assertGreater(ha[0]["launch_s"], 2.5)              # the console's load is in it
        self.assertGreater(ha[0]["return_s"], 3.5)
        self.assertEqual((self.cons["ALFA"].state, self.cons["BRAVO"].state), ("menu", "menu"))
        self.assertEqual((self.cons["ALFA"].resets, self.cons["BRAVO"].resets), (1, 1))

    def test_the_guests_leave_is_the_helpers_menu_command_and_the_hosts_end_is_the_pages_action(self):
        self.drivers([{"id": "%08X" % BM}], passes=1)
        self.go(200, until=lambda: self.da.phase == "done" and self.db.phase == "done")
        self.assertEqual([w for k, w in self.h["BRAVO"].calls if k == "ctl"], [["menu"]])
        self.assertEqual([w for k, w in self.h["ALFA"].calls if k == "ctl"], [])
        self.assertIn("end", [r["op"] for k, r in self.h["ALFA"].calls if k == "do"])
        self.assertNotIn("end", [r["op"] for k, r in self.h["BRAVO"].calls if k == "do"])

    def test_no_guest_leave_when_the_plan_says_so(self):
        self.drivers([{"id": "%08X" % BM, "guest_leaves": False}], passes=1)
        self.go(200, until=lambda: self.da.phase == "done" and self.db.phase == "done")
        self.assertEqual([w for k, w in self.h["BRAVO"].calls if k == "ctl"], [])
        self.assertTrue(self.results("BRAVO")[0]["ok"])
        self.assertEqual(self.cons["BRAVO"].state, "menu")


class Presses(Loop):
    def test_a_tables_presses_are_played_by_every_console_on_their_seat_at_their_runs(self):
        t = hd.Table.from_dict({"play_from": 90, "play_buttons": ["RIGHT"], "seats": {"1": [[40, "START", 4], [70, "A", 6]],
                                                             "2": [[90, "RIGHT", 10]]}})
        self.drivers([{"id": "%08X" % BM, "table": "bm", "play_s": 10}], tables={"bm": t}, passes=1)
        self.go(200, until=lambda: self.da.phase == "done" and self.db.phase == "done")
        sent = {n: [r for r in self.rec[n] if r["ev"] == "press"] for n in self.rec}
        self.assertEqual([(r["buttons"], r["fields"]) for r in sent["ALFA"]], [("START", 4), ("A", 6)])
        self.assertEqual([(r["buttons"], r["fields"]) for r in sent["BRAVO"]], [("RIGHT", 10)])
        rows_a, rows_b = self.all_out("ALFA"), self.all_out("BRAVO")
        n = min(len(rows_a), len(rows_b))
        self.assertGreater(n, 120)
        self.assertEqual(rows_a[:n], rows_b[:n])                # both consoles were sent the same pads
        d = 6
        for who, seat, bit in ((sent["ALFA"][0], 0, START), (sent["ALFA"][1], 0, A), (sent["BRAVO"][0], 1, RIGHT)):
            first, last = who["first"], who["last"]
            self.assertLessEqual(abs(first - who["run"]), 8, who)       # on time, within the driver's tick
            for r in range(max(0, first - 3), last + 4):
                held = first <= r <= last
                self.assertEqual(bool(rows_a[r + d][seat] & bit), held, (who, r))
                self.assertEqual(rows_a[r + d][1 - seat] & bit, 0, (who, r))

    def test_start_is_never_sent_once_play_has_begun_whatever_the_table_holds(self):
        t = hd.Table.from_dict({"play_from": 90, "seats": {"1": [[40, "START", 4]], "2": []}})
        t.seats[1].append(hd.Row(120, "START", START, 3))       # forced past the table's own check
        t.seats[1].append(hd.Row(140, "A", A, 3))
        self.drivers([{"id": "%08X" % BM, "table": "bm", "play_s": 10}], tables={"bm": t}, passes=1)
        self.go(200, until=lambda: self.da.phase == "done" and self.db.phase == "done")
        self.assertEqual([w for k, w in self.h["ALFA"].calls if k == "ctl"], [["pad", "START", "4"], ["pad", "A", "3"]])
        self.assertEqual([r["why"] for r in self.rec["ALFA"] if r["ev"] == "press_refused"],
                         ["START at run 120: play began at run 90"])
        rows = self.all_out("ALFA")
        self.assertFalse(any(row[0] & START for row in rows[90 + 6:]))

    def test_on_a_console_at_full_speed_start_ends_before_play_begins(self):
        """60 runs a second: the driver's run number is up to a tick old when its press lands."""
        t = hd.Table.from_dict({"play_from": 400, "seats": {"1": [[400 - hd.START_GAP - 4, "START", 4]], "2": []}})
        self.drivers([{"id": "%08X" % BM, "table": "bm", "play_s": 10}], tables={"bm": t}, passes=1, fps=60.0)
        self.go(200, until=lambda: self.da.phase == "done" and self.db.phase == "done")
        sent = [r for r in self.rec["ALFA"] if r["ev"] == "press"]
        self.assertEqual([r["buttons"] for r in sent], ["START"])
        self.assertLess(sent[0]["last"], 400)
        rows = self.all_out("ALFA")
        self.assertTrue(any(row[0] & START for row in rows[:400 + 6]))
        self.assertFalse(any(row[0] & START for row in rows[400 + 6:]))
        self.assertEqual(self.da.phase, "done")

    def test_a_start_the_driver_is_late_for_is_refused_before_it_could_land_in_play(self):
        t = hd.Table.from_dict({"play_from": 400, "seats": {"1": [[400 - hd.START_GAP - 4, "START", 4]], "2": []}})
        self.drivers([{"id": "%08X" % BM, "table": "bm", "play_s": 10}], tables={"bm": t}, passes=1, fps=60.0)
        self.go(60, until=lambda: self.da.phase == "host_play")
        self.h["ALFA"].down = True                              # the helper's page does not answer for half a second
        self.go(60, until=lambda: self.cons["ALFA"].run >= 400 - hd.START_GAP + 10)
        self.h["ALFA"].down = False
        self.go(200, until=lambda: self.da.phase == "done" and self.db.phase == "done")
        self.assertEqual([w for k, w in self.h["ALFA"].calls if k == "ctl"], [])
        why = [r["why"] for r in self.rec["ALFA"] if r["ev"] == "press_refused"]
        self.assertEqual(len(why), 1)
        self.assertIn("START", why[0])
        self.assertFalse(any(row[0] & START for row in self.all_out("ALFA")))

    def test_a_start_the_helper_says_landed_in_play_stops_the_driver_with_no_further_press(self):
        t = hd.Table.from_dict({"play_from": 90, "play_buttons": ["A"],
                                "seats": {"1": [[40, "START", 4], [150, "A", 3]], "2": []}})
        self.drivers([{"id": "%08X" % BM, "table": "bm", "play_s": 10}], tables={"bm": t}, passes=1)
        real = self.h["ALFA"].ctl

        def late(words):
            ans = real(words)
            return "ok pad START 4: our seat 1, runs 95-98" if words[:2] == ["pad", "START"] else ans
        self.h["ALFA"].ctl = late
        self.go(60, until=lambda: self.da.phase == "stopped")
        self.assertEqual(self.da.phase, "stopped")
        self.assertIn("START", self.results("ALFA", "stopped")[0]["why"])
        self.assertIn("run 98", self.results("ALFA", "stopped")[0]["why"])
        n = len(self.h["ALFA"].calls)
        self.go(20)
        self.assertEqual(len(self.h["ALFA"].calls), n)

    def test_a_press_whose_runs_have_passed_is_not_sent_late(self):
        t = hd.Table.from_dict({"play_from": 0, "play_buttons": ["A"], "seats": {"1": [[40, "A", 3]], "2": []}})
        self.drivers([{"id": "%08X" % BM, "table": "bm", "play_s": 10}], tables={"bm": t}, passes=1)
        self.go(30, until=lambda: self.da.phase == "host_play")
        self.h["ALFA"].down = True
        self.go(5)                                              # 100 runs with no helper to ask
        self.h["ALFA"].down = False
        self.go(200, until=lambda: self.da.phase == "done" and self.db.phase == "done")
        self.assertEqual([w for k, w in self.h["ALFA"].calls if k == "ctl"], [])
        self.assertEqual(len([r for r in self.rec["ALFA"] if r["ev"] == "press_missed"]), 1)


class Tables(unittest.TestCase):
    def bad(self, d, text):
        with self.assertRaises(ValueError) as e:
            hd.Table.from_dict(d)
        self.assertIn(text, str(e.exception))

    def test_start_in_play_is_refused(self):
        self.bad({"play_from": 100, "seats": {"1": [[100, "START", 2]]}}, "START")
        self.bad({"play_from": 100, "seats": {"1": [[98, "A+START", 3]]}}, "START")
        self.bad({"play_from": 100, "seats": {"1": [[96, "START", 4]]}}, "START")      # ends at play's first run
        self.bad({"play_from": 100, "seats": {"1": [[100 - hd.START_GAP - 3, "START", 4]]}}, "START")
        hd.Table.from_dict({"play_from": 100, "seats": {"1": [[100 - hd.START_GAP - 4, "START", 4]]}})
        self.assertGreaterEqual(hd.START_GAP - hd.START_SLIP, 20)      # a press a little late is still sent
        self.assertGreaterEqual(hd.START_SLIP, 20)                     # more than a tick at 60 runs a second

    def test_start_needs_play_from(self):
        self.bad({"seats": {"1": [[40, "START", 2]]}}, "play_from")
        hd.Table.from_dict({"seats": {"1": [[40, "A", 2]]}})

    def test_the_leave_combo_is_refused_everywhere(self):
        self.bad({"play_from": 100, "seats": {"1": [[40, "A+B+C+START", 2]]}}, "leave")
        self.bad({"play_from": 100, "seats": {"1": [[40, "0x000F", 2]]}}, "leave")

    def test_overlap_order_and_bad_values_are_refused(self):
        self.bad({"seats": {"1": [[40, "A", 5], [44, "B", 2]]}}, "overlap")
        self.bad({"seats": {"1": [[40, "A", 0]]}}, "fields")
        self.bad({"seats": {"1": [[40, "A", 256]]}}, "fields")
        self.bad({"seats": {"1": [[-1, "A", 2]]}}, "run")
        self.bad({"seats": {"1": [[29, "A", 2]]}}, "first press")
        self.bad({"seats": {"1": [[40, "TURBO", 2]]}}, "button")
        self.bad({"seats": {"0": [[40, "A", 2]]}}, "seat")
        self.bad({"seats": {"1": [[40, "A", 2]]}, "typo": 1}, "typo")

    def test_a_table_ends_by_itself(self):
        t = hd.Table.from_dict({"play_from": 90, "seats": {"1": [[35, "START", 2], [50, "A", 10]], "2": [[70, "B", 5]]}})
        self.assertEqual(t.end, 75)

    def test_every_button_name_is_the_helpers(self):
        self.assertEqual(set(hd.BUTTONS), set(sb.PAD_BITS))
        self.assertEqual(hd.BUTTONS, dict(sb.PAD_BITS))
        self.assertEqual(hd.LEAVE, sb.PAD_ABCS)

    def test_a_table_file_round_trip(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "x.json")
        with open(p, "w") as f:
            json.dump({"play_from": 190, "seats": {"1": [[35, "START", 20]]}}, f)
        self.assertEqual(hd.Table.load(p).seats[1][0].buttons, "START")


class Passes(Loop):
    def test_two_games_then_the_other_console_hosts_them_and_both_finish(self):
        self.drivers([{"id": "%08X" % BM, "title": "Saturn Bomberman"}, {"id": "%08X" % GH, "title": "Guardian Heroes"}])
        self.assertTrue(self.go(900, until=lambda: self.da.phase == "done" and self.db.phase == "done"),
                        (self.da.phase, self.db.phase))
        ra, rb = self.results("ALFA"), self.results("BRAVO")
        self.assertEqual([(r["role"], r["title"], r["ok"]) for r in ra],
                         [("host", "Saturn Bomberman", True), ("host", "Guardian Heroes", True),
                          ("guest", "Saturn Bomberman", True), ("guest", "Guardian Heroes", True)])
        self.assertEqual([(r["role"], r["title"], r["ok"]) for r in rb],
                         [("guest", "Saturn Bomberman", True), ("guest", "Guardian Heroes", True),
                          ("host", "Saturn Bomberman", True), ("host", "Guardian Heroes", True)])
        self.assertEqual([r["sid"] for r in ra], [r["sid"] for r in rb])
        self.assertEqual(len(set(r["sid"] for r in ra)), 4)
        self.assertEqual(self.rec["ALFA"][-1]["ev"], "done")
        self.assertIsNone(self.h["ALFA"].state()["room"])
        self.assertIsNone(self.h["BRAVO"].state()["room"])

    def test_each_console_hosts_its_own_list_in_both_modes_and_a_failed_start_does_not_stop_the_loop(self):
        a, b = self.pair()
        self.h = {n: SimHelper(self, n) for n in ("ALFA", "BRAVO")}
        self.rec = {"ALFA": [], "BRAVO": []}
        lists = {"ALFA": [{"id": "%08X" % BM, "title": "one (Per player)", "mode": "edge"},
                          {"id": "%08X" % BM, "title": "one (Adaptive)", "mode": "adaptive"}],
                 "BRAVO": [{"id": "%08X" % GH, "title": "two (Per player)", "mode": "edge"},
                           {"id": "%08X" % GH, "title": "two (Adaptive)", "mode": "adaptive"}]}
        out = []
        for n, peer, first in (("ALFA", "BRAVO", True), ("BRAVO", "ALFA", False)):
            p = plan(lists[n], peer=peer, first_host=first, passes=2)
            p["limits"]["fails_in_row"] = 99
            out.append(hd.Driver(self.h[n], p, self.rec[n].append, clock=lambda: self.clock.t,
                                 wall=lambda: 1.7e9 + self.clock.t, tables={}))
        self.da, self.db = out
        self.assertTrue(self.go(1500, until=lambda: self.da.phase == "done" and self.db.phase == "done"),
                        (self.da.phase, self.db.phase))
        host = lambda n: [(r["title"], r["ok"], r["mode_ran"]) for r in self.results(n) if r["role"] == "host"]
        self.assertEqual(host("ALFA"), [("one (Per player)", True, "edge"), ("one (Adaptive)", True, "adaptive")])
        self.assertEqual(host("BRAVO"), [("two (Per player)", True, "edge"), ("two (Adaptive)", True, "adaptive")])
        self.assertEqual([(r["ok"], r["why"]) for r in self.results("ALFA") if r["role"] == "guest"],
                         [(True, None)] * 2)

    def test_a_gate_game_starts_as_often_as_the_plan_says(self):
        self.drivers([{"id": "%08X" % BM, "starts": 3, "play_s": 3, "after_guest_s": 2}], passes=1)
        self.go(900, until=lambda: self.da.phase == "done" and self.db.phase == "done")
        self.assertEqual([(r["start"], r["ok"]) for r in self.results("ALFA")], [(1, True), (2, True), (3, True)])
        self.assertEqual(len(set(r["sid"] for r in self.results("ALFA"))), 3)


class Failures(Loop):
    def test_a_start_that_never_arms_is_logged_and_the_loop_goes_on(self):
        self.drivers([{"id": "%08X" % BM, "title": "one"}, {"id": "%08X" % GH, "title": "two"}], passes=1)
        self.cons["BRAVO"].no_load = True
        self.go(400, until=lambda: bool(self.results("ALFA")))
        r = self.results("ALFA")[0]
        self.assertEqual((r["ok"], r["title"], r["sid"]), (False, "one", None))
        self.assertIn("never armed", r["why"])
        self.cons["BRAVO"].no_load = False
        self.assertTrue(self.go(600, until=lambda: self.da.phase == "done" and self.db.phase == "done"),
                        (self.da.phase, self.db.phase, self.rec["ALFA"][-5:]))
        self.assertEqual([(r["title"], r["ok"]) for r in self.results("ALFA")], [("one", False), ("two", True)])

    def test_three_failures_in_a_row_stop_the_driver_and_it_sends_nothing_more(self):
        self.drivers([{"id": "%08X" % BM, "starts": 6}], passes=1)
        self.cons["BRAVO"].no_load = True
        self.go(1500, until=lambda: self.da.phase == "stopped")
        self.assertEqual(self.da.phase, "stopped")
        self.assertEqual(len(self.results("ALFA")), 3)
        self.assertIn("3 failures in a row", self.rec["ALFA"][-1]["why"])
        n = len(self.h["ALFA"].calls)
        self.go(120)
        self.assertEqual(len(self.h["ALFA"].calls), n)

    def test_a_failed_gate_stops_the_loop_at_once(self):
        self.drivers([{"id": "%08X" % BM, "starts": 5, "stop_on_fail": True}, {"id": "%08X" % GH}], passes=1)
        self.cons["BRAVO"].no_load = True
        self.go(600, until=lambda: self.da.phase == "stopped")
        self.assertEqual(len(self.results("ALFA")), 1)
        self.assertIn("gate", self.rec["ALFA"][-1]["why"])

    def test_a_console_that_never_comes_back_is_a_failed_return(self):
        self.drivers([{"id": "%08X" % BM}], passes=1)
        self.cons["BRAVO"].dead = True
        self.go(400, until=lambda: bool(self.results("ALFA")))
        r = self.results("ALFA")[0]
        self.assertFalse(r["ok"])
        self.assertIn("no return", r["why"])
        self.assertIn("BRAVO", r["why"])
        g = self.results("BRAVO")[0]
        self.assertFalse(g["ok"])
        self.assertIn("no return", g["why"])

    def test_a_game_that_stands_still_is_ended_by_the_host_and_failed_with_its_run_and_no_press_is_sent(self):
        self.drivers([{"id": "%08X" % BM, "play_s": 120, "guest_leaves": False}], passes=1)
        self.go(60, until=lambda: self.da.phase == "host_play" and self.db.phase == "guest_play")
        self.go(3)
        self.cons["ALFA"].fps = self.cons["BRAVO"].fps = 0.0    # both consoles freeze
        at = self.cons["ALFA"].run
        t = self.clock.t
        self.go(300, until=lambda: bool(self.results("ALFA")) and bool(self.results("BRAVO")))
        self.assertLess(self.clock.t - t, 50)                   # ended at 30 s still, long before its 120 s of play
        self.assertIn("end", [r["op"] for k, r in self.h["ALFA"].calls if k == "do"])
        for n in ("ALFA", "BRAVO"):
            r = self.results(n)[0]
            self.assertFalse(r["ok"], n)
            self.assertIn("stood still 30 s at run %d" % at, r["why"])
            self.assertEqual([w for k, w in self.h[n].calls if k == "ctl"], [])

    def test_a_game_that_ends_under_the_host_is_logged_with_its_run(self):
        self.drivers([{"id": "%08X" % BM, "play_s": 60, "guest_leaves": False}], passes=1)
        self.go(60, until=lambda: self.da.phase == "host_play")
        self.go(3)
        self.h["ALFA"].l.ls.end("the test ends it")             # the helper ends the session (a lost call, a desync stop)
        self.go(300, until=lambda: bool(self.results("ALFA")))
        r = self.results("ALFA")[0]
        self.assertFalse(r["ok"])
        self.assertIn("ended early at run", r["why"])

    def test_a_disc_one_console_lacks_is_skipped_with_its_name(self):
        self.drivers([{"id": "0BADF00D", "title": "nowhere"}, {"id": "%08X" % BM, "title": "one"}], passes=1)
        self.go(600, until=lambda: self.da.phase == "done" and self.db.phase == "done")
        self.assertEqual([(r["title"], r["ok"]) for r in self.results("ALFA")], [("nowhere", False), ("one", True)])
        self.assertIn("disc", self.results("ALFA")[0]["why"])


class RefusedStart(Loop):
    def test_a_per_player_start_the_room_refuses_for_an_old_helper_is_recorded_as_refused_not_as_a_failure(self):
        self.drivers([{"id": "%08X" % BM, "title": "pp", "mode": "edge", "starts": 4}, {"id": "%08X" % GH}], passes=1)
        real = self.h["ALFA"].do

        def do(req):
            if req["op"] == "start" and self.da.game()["title"] == "pp":
                return 409, {"ok": False, "error": "BRAVO's helper is too old for Per player: update it, or pick "
                                                   "another delay choice"}
            return real(req)
        self.h["ALFA"].do = do
        self.assertTrue(self.go(900, until=lambda: self.da.phase == "done" and self.db.phase == "done"))
        rs = self.results("ALFA")
        self.assertEqual([(r["title"], r["ok"], bool(r.get("refused"))) for r in rs],
                         [("pp", False, True), (rs[1]["title"], True, False)])      # asked once, not four times
        self.assertEqual(self.da.fails, 0)


class SlowStarts(Loop):
    """A game with a shared save loads for a long time before GO; at 60 s the room asks its host: the answer is Wait."""

    def test_the_host_answers_wait_and_a_start_that_takes_150_s_is_a_good_start(self):
        self.drivers([{"id": "%08X" % BM}], passes=1,
                     limits={"total_s": 3600, "join_s": 60, "start_s": 240, "return_s": 60, "fails_in_row": 3,
                             "helper_s": 20})
        self.cons["BRAVO"].no_load = True
        self.go(200, until=lambda: self.da.phase == "host_arming")
        self.go(150)
        self.assertEqual(self.da.phase, "host_arming")
        waits = [x for k, x in self.h["ALFA"].calls if k == "do" and x == {"op": "decide", "what": "wait"}]
        self.assertGreaterEqual(len(waits), 2)                  # asked at 60 s and again at 120 s
        self.assertEqual([x for k, x in self.h["ALFA"].calls if k == "do" and x.get("what") in ("cancel", "go")], [])
        self.cons["BRAVO"].no_load = False
        self.assertTrue(self.go(400, until=lambda: self.da.phase == "done" and self.db.phase == "done"))
        r = self.results("ALFA")[0]
        self.assertTrue(r["ok"], r)
        self.assertGreaterEqual(r["launch_s"], 150)
        self.assertGreaterEqual(r["waits"], 2)


class TurnTaking(Loop):
    def test_the_host_sets_the_active_player_before_each_start_that_names_it(self):
        self.drivers([{"id": "%08X" % BM, "active": "on"}, {"id": "%08X" % BM, "title": "off", "active": "off"},
                      {"id": "%08X" % GH}], passes=1)
        self.go(900, until=lambda: self.da.phase == "done" and self.db.phase == "done")
        seq = [(k, x[1] if k == "ctl" else x["op"]) for k, x in self.h["ALFA"].calls
               if (k == "ctl" and x[0] == "active") or (k == "do" and x["op"] == "start")]
        self.assertEqual(seq, [("ctl", "on"), ("do", "start"), ("ctl", "off"), ("do", "start"), ("do", "start")])
        self.assertEqual([r.get("active") for r in self.results("ALFA")], ["on", "off", None])
        self.assertEqual([c for c in self.h["BRAVO"].calls if c[0] == "ctl" and c[1][0] == "active"], [])

    def test_a_helper_that_refuses_the_setting_fails_the_start_without_starting(self):
        self.drivers([{"id": "%08X" % BM, "active": "off"}], passes=1)
        self.h["ALFA"].active_answer = "error: unknown command 'active'"
        self.go(300, until=lambda: self.da.phase == "done" and self.db.phase == "done")
        r = self.results("ALFA")[0]
        self.assertFalse(r["ok"])
        self.assertIn("active player", r["why"])
        self.assertEqual([x for k, x in self.h["ALFA"].calls if k == "do" and x["op"] == "start"], [])

    def test_a_plan_with_another_word_is_refused(self):
        with self.assertRaises(ValueError):
            hd.check_plan(plan([{"id": "%08X" % BM, "active": "yes"}], peer="B"), {})


class NeverAtTheMenu(Loop):
    """With DEBUG.INI the menu takes the helper's remote pad too: a press of ours must never be sent unless the
    helper says, at that moment, that our Saturn is in a game."""

    def test_no_press_and_no_leave_is_sent_when_the_helper_says_our_saturn_is_at_the_menu(self):
        t = hd.Table.from_dict({"play_from": 400, "seats": {"1": [[60, "START", 4], [90, "A", 6]],
                                                              "2": [[70, "A", 4]]}})
        self.drivers([{"id": "%08X" % BM, "table": "bm", "play_s": 12}], tables={"bm": t}, passes=1)
        self.go(60, until=lambda: self.da.phase == "host_play" and self.db.phase == "guest_play")
        self.h["ALFA"].at_menu = self.h["BRAVO"].at_menu = True
        self.go(40)
        for n in ("ALFA", "BRAVO"):
            self.assertEqual([c for c in self.h[n].calls if c[0] == "ctl"], [], n)
            self.assertEqual(self.results(n, "press"), [])
        self.assertTrue(all("not in a game" in r["why"] for r in self.results("ALFA", "press_refused")))
        self.assertEqual(len(self.results("ALFA", "press_refused")), 2)
        self.assertEqual(len(self.results("BRAVO", "leave_refused")), 1)


class TableSafety(Loop):
    """What a table may press once play begins, and a start whose load took another time than the table expects."""

    def test_a_row_in_play_with_a_button_the_table_does_not_list_for_play_is_refused_when_the_table_is_read(self):
        ok = {"play_from": 200, "play_buttons": ["A", "LEFT", "RIGHT"],
              "seats": {"1": [[40, "START", 4], [100, "C", 4], [260, "A+LEFT", 4]]}}
        hd.Table.from_dict(ok)
        for row in ([260, "C", 4], [260, "A+B", 4], [196, "C", 8], [300, "X", 2]):
            with self.assertRaises(ValueError, msg=row):
                hd.Table.from_dict(dict(ok, seats={"1": [[40, "START", 4], row]}))
        with self.assertRaises(ValueError):
            hd.Table.from_dict(dict(ok, play_buttons=["A", "START"]))
        with self.assertRaises(ValueError):                 # a press in play needs the list
            hd.Table.from_dict({"play_from": 200, "seats": {"1": [[260, "A", 4]]}})

    def test_a_start_whose_load_took_longer_than_the_table_expects_gets_no_press_at_all(self):
        t = hd.Table.from_dict({"play_from": 200, "play_buttons": ["A"], "launch_s": [0, 1],
                                "seats": {"1": [[40, "START", 4], [260, "A", 4]], "2": [[60, "A", 4]]}})
        self.drivers([{"id": "%08X" % BM, "table": "bm", "play_s": 10}], tables={"bm": t}, passes=1)
        self.assertTrue(self.go(300, until=lambda: self.da.phase == "done" and self.db.phase == "done"))
        for n in ("ALFA", "BRAVO"):
            self.assertEqual([c for c in self.h[n].calls if c[0] == "ctl" and c[1][0] == "pad"], [], n)
            r = self.results(n)[0]
            self.assertIn("table skipped: timing", r["table_skipped"])
            self.assertTrue(r["ok"], r)

    def test_a_start_inside_the_tables_window_plays_its_rows(self):
        t = hd.Table.from_dict({"play_from": 200, "play_buttons": ["A"], "launch_s": [0, 60],
                                "seats": {"1": [[40, "START", 4], [260, "A", 4]]}})
        self.drivers([{"id": "%08X" % BM, "table": "bm", "play_s": 10}], tables={"bm": t}, passes=1)
        self.assertTrue(self.go(300, until=lambda: self.da.phase == "done" and self.db.phase == "done"))
        self.assertEqual(len(self.results("ALFA", "press")), 2)
        self.assertNotIn("table_skipped", self.results("ALFA")[0])


class GuestOfAnotherList(Loop):
    def test_a_guest_presses_its_seats_rows_in_a_game_only_the_other_console_hosts(self):
        a, b = self.pair()
        self.h = {n: SimHelper(self, n) for n in ("ALFA", "BRAVO")}
        self.rec = {"ALFA": [], "BRAVO": []}
        t = hd.Table.from_dict({"play_from": 200, "play_buttons": ["A"], "seats": {"1": [[40, "A", 4]],
                                                                                 "2": [[60, "B", 4]]}})
        out = []
        for n, peer, first, games in (("ALFA", "BRAVO", True, [{"id": "%08X" % BM, "table": "bm"}]),
                                      ("BRAVO", "ALFA", False, [{"id": "%08X" % GH}])):
            p = plan(games, peer=peer, first_host=first, passes=1, tables={"%08x" % BM: "bm"})
            out.append(hd.Driver(self.h[n], p, self.rec[n].append, clock=lambda: self.clock.t,
                                 wall=lambda: 1.7e9 + self.clock.t, tables={"bm": t}))
        self.da, self.db = out
        self.assertTrue(self.go(600, until=lambda: self.da.phase == "done" and self.db.phase == "done"))
        self.assertEqual([(r["buttons"], r["run"]) for r in self.results("BRAVO", "press")], [("B", 60)])
        self.assertEqual([(r["buttons"], r["run"]) for r in self.results("ALFA", "press")], [("A", 40)])


class HoldsThatLand(unittest.TestCase):
    """A table read from a file: a press that must land is held 20 runs or more, or is in the table twice."""

    def strict(self, rows, **kw):
        return hd.Table.from_dict(dict({"play_from": 2000, "play_buttons": ["A"], "seats": {"1": rows}}, **kw),
                                  "t", strict=True)

    def test_a_start_is_held_20_runs_or_more(self):
        self.strict([[40, "START", 20]])
        with self.assertRaises(ValueError) as e:
            self.strict([[40, "START", 4]])
        self.assertIn("held 4 runs: a press that must land is held 20 or more", str(e.exception))

    def test_another_short_press_is_in_the_table_twice_close_together_or_held_long(self):
        self.strict([[40, "A", 20]])
        self.strict([[40, "A", 4], [60, "A", 4], [80, "A", 4]])
        for rows in ([[40, "A", 4]], [[40, "A", 4], [60, "B", 4]], [[40, "A", 4], [400, "A", 4]]):
            with self.assertRaises(ValueError, msg=rows):
                self.strict(rows)

    def test_a_single_press_that_is_not_start_may_be_held_12_runs_which_the_drivers_look_cannot_step_over(self):
        self.strict([[40, "DOWN", 12]])                 # it is sent from 8 runs early: a window of 20 runs, a look every 15
        with self.assertRaises(ValueError):
            self.strict([[40, "DOWN", 11]])
        with self.assertRaises(ValueError):
            self.strict([[40, "START", 12]])

    def test_a_row_in_play_need_not_land_so_a_short_single_one_is_taken_there(self):
        self.strict([[40, "START", 20], [2400, "A", 4]], play_from=2000)
        with self.assertRaises(ValueError):
            self.strict([[40, "START", 20], [1500, "A", 4]], play_from=2000)

    def test_a_table_file_is_read_with_that_rule_and_the_shipped_ones_pass(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "x.json")
        with open(p, "w") as f:
            json.dump({"play_from": 500, "seats": {"1": [[40, "START", 4]]}}, f)
        with self.assertRaises(ValueError):
            hd.Table.load(p)


class JoinStart(Loop):
    """A game where the idle second seat joins a running game with START: one row of its own kind, once."""

    T = {"play_from": 110, "play_buttons": ["A"], "join": {"seat": 2, "run": 300},
         "seats": {"1": [[40, "START", 20], [120, "A", 20]], "2": [[340, "A", 20]]}}

    def test_the_join_is_one_start_of_that_seat_held_20_runs_and_every_other_start_in_play_is_still_refused(self):
        t = hd.Table.from_dict(self.T, "t", strict=True)
        self.assertEqual([(r.run, r.buttons, r.fields) for r in t.seats[2]], [(300, "START", 20), (340, "A", 20)])
        for bad in (dict(self.T, seats={"1": [[40, "START", 20], [200, "START", 20]], "2": []}),
                    dict(self.T, join={"seat": 2, "run": 60}),              # before play: an ordinary menu row
                    dict(self.T, join={"seat": 1, "run": 300}),             # the seat that started the game
                    dict(self.T, join={"seat": 2, "run": 330}),             # into its own next row
                    dict(self.T, join=[{"seat": 2, "run": 300}, {"seat": 2, "run": 500}])):
            with self.assertRaises(ValueError, msg=bad.get("join")):
                hd.Table.from_dict(bad, "t", strict=True)

    def test_the_join_is_pressed_in_play_once_and_does_not_stop_the_driver(self):
        t = hd.Table.from_dict(self.T, "t")
        self.drivers([{"id": "%08X" % BM, "table": "bm", "play_s": 12}], tables={"bm": t}, passes=1)
        self.assertTrue(self.go(300, until=lambda: self.da.phase == "done" and self.db.phase == "done"))
        self.assertEqual([(r["buttons"], r["run"]) for r in self.results("BRAVO", "press")], [("START", 300), ("A", 340)])
        self.assertEqual(self.results("BRAVO", "press")[0]["join"], True)
        self.assertEqual(self.results("BRAVO", "press_refused"), [])
        self.assertEqual((self.da.phase, self.db.phase), ("done", "done"))
        self.assertTrue(self.results("BRAVO")[0]["ok"])


class MoreMembers(Loop):
    """A start that needs members who are not our two consoles: the host waits for them and never starts short."""

    def extra(self, names, peer_seat=2):
        """ALFA's page shows these extra members seated after ours (the simulation itself has two consoles)."""
        real = self.h["ALFA"].state
        self.others = list(names)

        def state():
            st = real()
            room = st.get("room")
            if room and room.get("i_host"):
                seats = [dict(x) for x in room.get("seats", ()) if x.get("name")]
                for x in seats:
                    if x["name"] == "BRAVO":
                        x["seat"] = peer_seat
                seats += [{"name": n, "status": "In the room", "seat": 3 + i} for i, n in enumerate(self.others)]
                st = dict(st, room=dict(room, seats=seats + [{"seat": 8}]))
            return st
        self.h["ALFA"].state = state

    def starts(self):
        return [x for k, x in self.h["ALFA"].calls if k == "do" and x["op"] == "start"]

    def test_the_host_waits_for_the_third_member_and_starts_when_it_is_seated(self):
        self.drivers([{"id": "%08X" % BM, "members": 3}], passes=1)
        self.extra([])
        self.go(40)                 # (longer, and the simulated guest goes idle: a real test card never does)
        self.assertEqual(self.starts(), [])
        w = self.results("ALFA", "waiting_for_members")
        self.assertEqual((len(w), w[0]["have"], w[0]["want"]), (1, ["ALFA", "BRAVO"], 3))
        self.others.append("GUEST3")
        self.assertTrue(self.go(300, until=lambda: self.da.phase == "done" and self.db.phase == "done"))
        self.assertEqual(len(self.starts()), 1)
        self.assertEqual(self.results("ALFA")[0]["members"], ["ALFA", "BRAVO", "GUEST3"])

    def test_it_never_starts_short_after_the_limit_the_start_is_given_up_with_the_members_named(self):
        self.drivers([{"id": "%08X" % BM, "members": 4}], passes=1,
                     limits={"total_s": 3600, "join_s": 60, "start_s": 60, "return_s": 60, "fails_in_row": 99,
                             "helper_s": 20, "members_s": 100})
        self.extra(["GUEST3"])
        self.go(400, until=lambda: self.da.phase == "done")
        self.assertEqual(self.starts(), [])
        r = self.results("ALFA")[0]
        self.assertFalse(r["ok"])
        self.assertIn("3 of 4 members in the room after 100 s (ALFA, BRAVO, GUEST3)", r["why"])

    def test_with_more_members_our_guest_must_hold_seat_2_or_nothing_starts(self):
        self.drivers([{"id": "%08X" % BM, "members": 3}], passes=1,
                     limits={"total_s": 3600, "join_s": 60, "start_s": 60, "return_s": 60, "fails_in_row": 99,
                             "helper_s": 20, "members_s": 100})
        self.extra(["GUEST3"], peer_seat=5)
        self.go(400, until=lambda: self.da.phase == "done")
        self.assertEqual(self.starts(), [])
        self.assertIn("BRAVO is in seat 5, not seat 2", self.results("ALFA")[0]["why"])


class Watcher(Loop):
    """A start our second console only watches: the host takes it out of its seat before the start and seats it
    again before the next start that needs it."""

    def seat_calls(self):
        return [(x["player"], x["seat"]) for k, x in self.h["ALFA"].calls if k == "do" and x["op"] == "seat"]

    def test_the_host_unseats_the_peer_for_a_watched_start_and_seats_it_again_for_the_next(self):
        games = [{"id": "%08X" % BM, "title": "watched", "peer_watches": True},
                 {"id": "%08X" % BM, "title": "seated"}]
        self.drivers(games, passes=1)
        self.assertTrue(self.go(600, until=lambda: self.da.phase == "done" and self.db.phase == "done"),
                        (self.da.phase, self.db.phase, self.rec))
        bravo = self.h["BRAVO"].l.hid.hex()
        self.assertEqual(self.seat_calls(), [(bravo, None), (bravo, 2)])
        ha, gb = self.results("ALFA"), self.results("BRAVO")
        self.assertEqual([(r["title"], r["ok"], r.get("peer_watched")) for r in ha],
                         [("watched", True, True), ("seated", True, None)])
        self.assertEqual(ha[0]["members"], ["ALFA"])            # one seat filled: only the host plays
        self.assertEqual([(r["ok"], r["seat"]) for r in gb], [(True, None), (True, 2)])
        self.assertGreater(gb[0]["runs"], 100)                  # the watcher's console ran the game too
        self.assertEqual((self.cons["ALFA"].state, self.cons["BRAVO"].state), ("menu", "menu"))

    def test_a_watcher_presses_nothing_even_with_a_table_for_its_seat(self):
        t = hd.Table.from_dict({"seats": {"1": [[40, "A", 4]], "2": [[40, "RIGHT", 4]]}}, "t")
        self.drivers([{"id": "%08X" % BM, "peer_watches": True, "table": "t"}], passes=1, tables={"t": t})
        self.assertTrue(self.go(300, until=lambda: self.da.phase == "done" and self.db.phase == "done"))
        self.assertEqual(self.results("BRAVO", "press"), [])
        self.assertEqual([r["buttons"] for r in self.results("ALFA", "press")], ["A"])

    def test_a_seat_the_room_does_not_give_fails_the_start_without_starting(self):
        self.drivers([{"id": "%08X" % BM, "peer_watches": True}], passes=1)
        real = self.h["ALFA"].do
        self.h["ALFA"].do = lambda req: (409, {"ok": False, "error": "no"}) if req["op"] == "seat" else real(req)
        self.go(300, until=lambda: self.da.phase == "done")
        r = self.results("ALFA")[0]
        self.assertFalse(r["ok"])
        self.assertIn("BRAVO could not be moved out of its seat to watch: no", r["why"])
        self.assertEqual([x for k, x in self.h["ALFA"].calls if k == "do" and x["op"] == "start"], [])

    def test_the_plan_check_takes_a_watched_start_only_between_our_two_consoles(self):
        ok = {"id": "%08X" % BM, "peer_watches": True}
        hd.check_plan(plan([ok], peer="B"), {})
        for bad in (dict(ok, peer_watches="yes"), dict(ok, members=3)):
            with self.assertRaises(ValueError):
                hd.check_plan(plan([bad], peer="B"), {})


class PeerGames(Loop):
    """Each console hosts its own list; a guest takes a start's times and table from the HOST's entries (peer_games)."""

    def test_a_guest_stays_as_long_as_the_hosts_entry_says_not_its_own_default(self):
        long = [{"id": "%08X" % BM, "title": "long", "play_s": 30}]
        a, b = self.pair()
        self.h = {n: SimHelper(self, n) for n in ("ALFA", "BRAVO")}
        self.rec = {"ALFA": [], "BRAVO": []}
        pa = plan(long, peer="BRAVO", first_host=True, passes=1)
        pb = plan([{"id": "%08X" % GH, "title": "its own"}], peer="ALFA", first_host=False, passes=1, peer_games=long)
        self.da = hd.Driver(self.h["ALFA"], pa, self.rec["ALFA"].append, clock=lambda: self.clock.t,
                            wall=lambda: 1.7e9 + self.clock.t)
        self.db = hd.Driver(self.h["BRAVO"], pb, self.rec["BRAVO"].append, clock=lambda: self.clock.t,
                            wall=lambda: 1.7e9 + self.clock.t)
        self.assertTrue(self.go(300, until=lambda: self.da.phase == "done"))
        self.go(20)
        g = self.results("BRAVO")[0]
        self.assertEqual((g["title"], g["ok"]), ("long", True))
        self.assertGreater(g["runs"], 30 * 20 - 40)             # it left at the host's 30 s, not at the default 8 s

    def test_a_guest_counts_an_entry_once_for_each_of_its_starts(self):
        theirs = [{"id": "%08X" % BM, "title": "gate", "starts": 3}, {"id": "%08X" % BM, "title": "played", "play_s": 30}]
        self.pair()
        d = hd.Driver(SimHelper(self, "BRAVO"), plan([{"id": "%08X" % GH}], peer="ALFA", peer_games=theirs),
                      lambda r: None, clock=lambda: 0.0, wall=lambda: 0.0)
        gid = "%08x" % BM
        self.assertEqual([d.entry_for(gid, n)["title"] for n in range(6)],
                         ["gate", "gate", "gate", "played", "played", "played"])

    def test_peer_games_are_checked_like_games_and_a_game_may_not_be_in_both_lists(self):
        g = [{"id": "%08X" % BM}]
        hd.check_plan(plan(g, peer="B", peer_games=[{"id": "%08X" % GH, "play_s": 30}]), {})
        for bad in ([{"id": "%08X" % GH, "nonsense": 1}], [{"id": "%08X" % BM}], "x"):
            with self.assertRaises(ValueError):
                hd.check_plan(plan(g, peer="B", peer_games=bad), {})


class SameGameTwice(Loop):
    def test_a_guest_takes_the_entries_of_one_game_in_order_start_by_start(self):
        games = [{"id": "%08X" % BM, "title": "first", "play_s": 8, "guest_leaves": True},
                 {"id": "%08X" % BM, "title": "second", "play_s": 8, "guest_leaves": False}]
        self.drivers(games, passes=1)
        self.assertTrue(self.go(600, until=lambda: self.da.phase == "done" and self.db.phase == "done"))
        self.assertEqual([r["title"] for r in self.results("BRAVO")], ["first", "second"])
        self.assertEqual(len([c for c in self.h["BRAVO"].calls if c == ("ctl", ["menu"])]), 1)


class AbsentMember(Loop):
    def test_one_failed_start_for_an_absent_member_then_a_long_wait_not_a_failure_every_few_minutes(self):
        self.drivers([{"id": "%08X" % BM, "title": "one"}, {"id": "%08X" % GH, "title": "two"}], passes=1,
                     limits={"total_s": 9000, "join_s": 60, "start_s": 60, "return_s": 60, "fails_in_row": 99,
                             "helper_s": 20, "absent_s": 1000})
        self.go(30, until=lambda: self.da.phase == "host_wait")
        self.h["BRAVO"].off = True                      # the guest's Saturn is not on the line: it never joins
        self.go(700)
        fails = [r for r in self.results("ALFA") if not r["ok"]]
        self.assertEqual(len(fails), 1, [r["why"] for r in fails])      # not one every 60 s
        self.assertIn("is not in the room", fails[0]["why"])
        absent = self.results("ALFA", "member_absent")
        self.assertEqual(len(absent), 1)
        self.assertIn("BRAVO", absent[0]["who"])
        self.go(450)                                    # past absent_s: only then the next start is given up
        self.assertEqual(len([r for r in self.results("ALFA") if not r["ok"]]), 2)

    def test_a_game_that_stands_at_its_first_runs_is_recorded_as_never_begun(self):
        self.drivers([{"id": "%08X" % BM, "play_s": 60}], passes=1,
                     limits={"total_s": 3600, "join_s": 60, "start_s": 60, "return_s": 60, "fails_in_row": 3,
                             "helper_s": 20, "still_s": 10})
        self.go(60, until=lambda: self.da.phase == "host_play")
        for c in self.cons.values():
            c.fps = 0                                   # no console sends a run
        self.go(120, until=lambda: bool(self.results("ALFA")))
        r = self.results("ALFA")[0]
        self.assertFalse(r["ok"])
        self.assertIn("the game never began", r["why"])


class GuestTiming(Loop):
    def test_a_guest_times_each_load_from_that_games_own_start_so_its_second_table_is_not_skipped(self):
        t = hd.Table.from_dict({"play_from": 200, "play_buttons": ["A"], "launch_s": [0, 30],
                                "seats": {"1": [[40, "A", 20]], "2": [[60, "B", 20]]}})
        self.drivers([{"id": "%08X" % BM, "table": "bm", "play_s": 40}, {"id": "%08X" % BM, "table": "bm", "play_s": 40},
                      {"id": "%08X" % BM, "table": "bm", "play_s": 40}], tables={"bm": t}, passes=1)
        self.assertTrue(self.go(900, until=lambda: self.da.phase == "done" and self.db.phase == "done"))
        self.assertEqual([r.get("table_skipped") for r in self.results("BRAVO")], [None] * 3)
        self.assertEqual(len(self.results("BRAVO", "press")), 3)
        self.assertEqual(len(self.results("ALFA", "press")), 3)


class SecondConsoleLate(Loop):
    """The first start must not race the second console's boot: its helper's page answers before its Saturn is on the
    line, and a member whose Saturn has not said which discs it has makes the room say "not every console has"."""

    def lists_late(self, secs):
        """ALFA's room state says BRAVO lacks every disc until `secs` on the clock."""
        real, t0 = self.h["ALFA"].state, self.clock.t

        def state():
            st = real()
            if st.get("room") and self.clock.t - t0 < secs:
                st = dict(st, room=dict(st["room"], games=[dict(g, all=False, without=["BRAVO"])
                                                           for g in st["room"].get("games", ())]))
            return st
        self.h["ALFA"].state = state

    def test_the_guest_does_not_join_before_its_own_saturn_is_on_the_line(self):
        self.drivers([{"id": "%08X" % BM, "stop_on_fail": True}], passes=1)
        self.h["BRAVO"].off = True
        self.go(40)
        self.assertEqual([x for k, x in self.h["BRAVO"].calls if k == "do"], [])
        self.assertEqual(self.results("ALFA"), [])
        self.h["BRAVO"].off = False
        self.assertTrue(self.go(300, until=lambda: self.da.phase == "done" and self.db.phase == "done"))
        self.assertEqual([r["ok"] for r in self.results("ALFA")], [True])

    def test_the_gate_waits_for_a_member_whose_disc_list_is_not_in_yet_and_then_starts(self):
        self.drivers([{"id": "%08X" % BM, "stop_on_fail": True}], passes=1)
        self.lists_late(45)
        self.assertTrue(self.go(300, until=lambda: self.da.phase == "done" and self.db.phase == "done"),
                        (self.da.phase, self.rec["ALFA"][-3:]))
        self.assertEqual([(r["ok"], r["why"]) for r in self.results("ALFA")], [(True, None)])
        self.assertEqual(len([x for k, x in self.h["ALFA"].calls if k == "do" and x["op"] == "start"]), 1)
        self.assertEqual(len(self.results("ALFA", "waiting_for_discs")), 1)

    def test_a_disc_still_missing_after_the_limit_fails_the_gate_and_names_the_member(self):
        self.drivers([{"id": "%08X" % BM, "stop_on_fail": True}], passes=1)
        self.lists_late(10 ** 6)
        self.go(200, until=lambda: self.da.phase == "stopped")
        self.assertEqual(self.da.phase, "stopped")
        self.assertIn("not every console has this disc after 60 s (without it: BRAVO)", self.rec["ALFA"][-1]["why"])
        self.assertEqual([x for k, x in self.h["ALFA"].calls if k == "do" and x["op"] == "start"], [])


class ConsolesOff(Loop):
    def test_drivers_armed_long_before_the_consoles_are_on_wait_without_a_failure_and_then_run(self):
        self.drivers([{"id": "%08X" % BM}], passes=1)
        self.h["ALFA"].off = self.h["BRAVO"].off = True
        self.go(400)                    # more than three join limits (60 s each)
        self.assertEqual((self.da.phase, self.db.phase), ("lobby", "lobby"))
        acts = [r for n in self.rec for r in self.rec[n] if r["ev"] in ("wait_failed", "stopped", "do")]
        self.assertEqual(acts, [])
        self.h["ALFA"].off = self.h["BRAVO"].off = False
        self.assertTrue(self.go(300, until=lambda: self.da.phase == "done" and self.db.phase == "done"),
                        (self.da.phase, self.db.phase, self.rec["BRAVO"][-5:]))
        self.assertEqual([r["ok"] for r in self.results("ALFA")], [True])
        self.assertEqual(self.results("BRAVO", "wait_failed"), [])

    def test_a_guest_whose_saturn_is_on_still_fails_the_wait_when_no_room_comes(self):
        self.drivers([{"id": "%08X" % BM}], passes=1)
        self.h["ALFA"].off = True       # the host's Saturn never comes on: no room
        self.go(100)
        self.assertEqual(len(self.results("BRAVO", "wait_failed")), 1)


class Stops(Loop):
    def test_a_stop_file_stops_both_without_a_press_and_the_game_goes_on(self):
        d = tempfile.mkdtemp()
        stop = os.path.join(d, "stop")
        self.drivers([{"id": "%08X" % BM, "play_s": 60}], passes=1, stop_file=stop)
        self.go(60, until=lambda: self.da.phase == "host_play" and self.db.phase == "guest_play")
        self.go(2)
        na, nb = len(self.h["ALFA"].calls), len(self.h["BRAVO"].calls)
        open(stop, "w").close()
        self.go(40)
        self.assertEqual((self.da.phase, self.db.phase), ("stopped", "stopped"))
        self.assertEqual((len(self.h["ALFA"].calls), len(self.h["BRAVO"].calls)), (na, nb))
        self.assertEqual((self.cons["ALFA"].state, self.cons["BRAVO"].state), ("game", "game"))
        self.assertIn("stop file", self.rec["ALFA"][-1]["why"])

    def test_the_time_limit_stops_it(self):
        self.drivers([{"id": "%08X" % BM, "play_s": 60}], passes=1,
                     limits={"total_s": 30, "join_s": 20, "start_s": 20, "return_s": 20, "fails_in_row": 3,
                             "helper_s": 20})
        self.go(80)
        self.assertEqual(self.da.phase, "stopped")
        self.assertIn("time limit", self.rec["ALFA"][-1]["why"])

    def test_a_helper_that_stops_answering_stops_the_driver(self):
        self.drivers([{"id": "%08X" % BM, "play_s": 60}], passes=1)
        self.go(60, until=lambda: self.da.phase == "host_play")
        self.h["ALFA"].down = True
        self.go(40)
        self.assertEqual(self.da.phase, "stopped")
        self.assertIn("helper", self.rec["ALFA"][-1]["why"])


class Looks(Loop):
    """A game with a table is held in play long enough for a look at the TVs: look_s seconds past play_from."""

    def test_play_is_held_for_the_look_past_play_from_and_the_record_says_when_it_was_reached(self):
        t = hd.Table.from_dict({"play_from": 300, "seats": {"1": [[40, "A", 4]], "2": [[60, "B", 4]]}})
        self.drivers([{"id": "%08X" % BM, "table": "bm", "play_s": 16, "after_guest_s": 0, "look_s": 20}],
                     tables={"bm": t}, passes=1)
        self.go(300, until=lambda: self.da.phase == "done" and self.db.phase == "done")
        for n in ("ALFA", "BRAVO"):
            r = self.results(n)[0]
            self.assertTrue(r["ok"], r)
            self.assertTrue(300 <= r["play_run"] <= 310, r["play_run"])
            self.assertGreaterEqual(r["runs"], 300 + 20 * 20 - 10)      # 20 runs a second here: 20 s past play_from
        self.assertEqual([r["ev"] for r in self.rec["ALFA"] if r["ev"] == "play"], ["play"])

    def test_a_script_that_never_gets_to_play_from_ends_at_its_time_and_fails_as_such(self):
        t = hd.Table.from_dict({"play_from": 5000, "seats": {"1": [[40, "A", 4]], "2": []}})
        self.drivers([{"id": "%08X" % BM, "table": "bm", "play_s": 8, "after_guest_s": 2, "look_s": 20}],
                     tables={"bm": t}, passes=1)
        self.go(300, until=lambda: self.da.phase == "done" and self.db.phase == "done")
        r = self.results("ALFA")[0]
        self.assertFalse(r["ok"])
        self.assertIsNone(r["play_run"])
        self.assertIn("play_from (run 5000) was not reached", r["why"])

    def test_a_game_without_a_table_has_no_look_and_no_play_run(self):
        self.drivers([{"id": "%08X" % BM, "play_s": 5}], passes=1)
        self.go(300, until=lambda: self.da.phase == "done" and self.db.phase == "done")
        r = self.results("ALFA")[0]
        self.assertTrue(r["ok"])
        self.assertIsNone(r["play_run"])


class Modes(Loop):
    """The room's input delay mode: a game's "mode" is set by the host through the page before its start."""

    def edge_lines(self, name):
        return self.h[name].l.ls

    def test_adaptive_then_per_player_back_to_back_each_runs_in_the_mode_asked(self):
        self.drivers([{"id": "%08X" % BM, "title": "Saturn Bomberman", "mode": "adaptive"},
                      {"id": "%08X" % BM, "title": "Saturn Bomberman", "mode": "edge"}], passes=1)
        seen = []
        real = self.da.result

        def result(why=None):
            ls = self.h["ALFA"].l.ls
            seen.append(ls.edge is not None if ls.sid is not None else None)
            return real(why)
        self.da.result = result
        self.assertTrue(self.go(600, until=lambda: self.da.phase == "done" and self.db.phase == "done"))
        ra = self.results("ALFA")
        self.assertEqual([(r["ok"], r["mode"], r["mode_ran"]) for r in ra],
                         [(True, "adaptive", "adaptive"), (True, "edge", "edge")])
        ops = [(r["op"], r.get("mode")) for k, r in self.h["ALFA"].calls if k == "do" and r["op"] in ("delay", "start")]
        self.assertEqual(ops, [("delay", "adaptive"), ("start", None), ("delay", "edge"), ("start", None),
                               ("delay", "adaptive")])     # the room is not left in Per player for who comes next
        self.assertEqual([(r["mode"], r["mode_ran"]) for r in self.results("BRAVO")], [(None, None)] * 2)

    def test_a_game_with_no_mode_leaves_the_rooms_mode_alone(self):
        self.drivers([{"id": "%08X" % BM}], passes=1)
        self.go(300, until=lambda: self.da.phase == "done" and self.db.phase == "done")
        self.assertEqual([r for k, r in self.h["ALFA"].calls if k == "do" and r["op"] == "delay"], [])
        self.assertIsNone(self.results("ALFA")[0]["mode"])

    def test_per_player_asked_and_not_run_fails_the_start(self):
        self.drivers([{"id": "%08X" % BM, "mode": "edge"}], passes=1)
        real = self.h["ALFA"].state

        def state():                    # the helper bundled as the host instead (an empty seat, a member off the disc)
            st = real()
            if st.get("health") and st["health"].get("method"):
                st["health"]["method"]["mode"] = "adaptive"
            return st
        self.h["ALFA"].state = state
        self.go(300, until=lambda: self.da.phase == "done" and self.db.phase == "done")
        r = self.results("ALFA")[0]
        self.assertFalse(r["ok"])
        self.assertIn("asked for edge and the game ran adaptive", r["why"])

    def test_a_mode_the_room_refuses_fails_the_start_without_starting(self):
        self.drivers([{"id": "%08X" % BM, "mode": "edge"}], passes=1)
        real = self.h["ALFA"].do

        def do(req):
            if req["op"] == "delay":
                self.h["ALFA"].calls.append(("do", dict(req)))
                return 409, {"ok": False, "error": "Not now."}
            return real(req)
        self.h["ALFA"].do = do
        self.go(300, until=lambda: self.da.phase == "done" and self.db.phase == "done")
        r = self.results("ALFA")[0]
        self.assertFalse(r["ok"])
        self.assertIn("did not take the mode", r["why"])
        self.assertEqual([x for k, x in self.h["ALFA"].calls if k == "do" and x["op"] == "start"], [])


class FixedN(Loop):
    """A start's "fixed_n": the host asks the page for Fixed N once the game runs (the page's method action takes
    it only while the host's game plays), once, and the room goes back to Adaptive after the start."""

    def methods(self, name):
        return [r for k, r in self.h[name].calls if k == "do" and r["op"] == "method"]

    def test_fixed_n_is_asked_once_past_run_120_and_the_room_is_adaptive_again_afterwards(self):
        self.drivers([{"id": "%08X" % BM, "mode": "adaptive", "fixed_n": 9, "play_s": 12, "guest_leaves": False}],
                     passes=1)
        seen = []
        real = self.h["ALFA"].do

        def do(req):
            if req["op"] == "end":
                seen.extend((w["mode"], w["n"]) for w in self.h["ALFA"].l.ls.switches)
            return real(req)
        self.h["ALFA"].do = do
        self.assertTrue(self.go(300, until=lambda: self.da.phase == "done" and self.db.phase == "done"))
        self.assertEqual(self.methods("ALFA"), [{"op": "method", "mode": "fixed", "n": 9}])
        self.assertEqual(self.methods("BRAVO"), [])
        r = self.results("ALFA")[0]
        self.assertTrue(r["ok"], r)
        self.assertEqual((r["fixed"]["n"], r["fixed"]["ok"], r["fixed"]["error"]), (9, True, None))
        self.assertGreaterEqual(r["fixed"]["run"], hd.FIXED_RUN)
        self.assertLess(r["fixed"]["run"], hd.FIXED_RUN + 30)
        self.assertEqual(r["fixed"]["method"]["n"], 9)          # the helper's own answer: what it now plays
        self.assertEqual(seen, [("fixed", 9)])                  # ... and its lockstep host switched once, to it
        ops = [(x["op"], x.get("mode")) for k, x in self.h["ALFA"].calls if k == "do" and
               x["op"] in ("delay", "start", "method", "end")]
        self.assertEqual(ops, [("delay", "adaptive"), ("start", None), ("method", "fixed"), ("end", None),
                               ("delay", "adaptive")])
        self.assertNotIn("fixed", self.results("BRAVO")[0])

    def test_with_a_table_fixed_n_waits_for_play_from(self):
        t = hd.Table.from_dict({"play_from": 200, "seats": {"1": [[40, "A", 20]], "2": [[40, "A", 20]]}})
        self.drivers([{"id": "%08X" % BM, "mode": "adaptive", "fixed_n": 11, "table": "bm", "play_s": 14,
                       "look_s": 0, "guest_leaves": False}], tables={"bm": t}, passes=1)
        self.go(300, until=lambda: self.da.phase == "done" and self.db.phase == "done")
        r = self.results("ALFA")[0]
        self.assertGreaterEqual(r["fixed"]["run"], 200)
        self.assertEqual(len(self.methods("ALFA")), 1)

    def test_a_refused_fixed_n_is_asked_once_and_fails_the_row(self):
        self.drivers([{"id": "%08X" % BM, "mode": "adaptive", "fixed_n": 10, "play_s": 12}], passes=1)
        real = self.h["ALFA"].do

        def do(req):
            if req["op"] == "method":
                self.h["ALFA"].calls.append(("do", dict(req)))
                return 409, {"ok": False, "error": "This game keeps its own delay."}
            return real(req)
        self.h["ALFA"].do = do
        self.go(300, until=lambda: self.da.phase == "done" and self.db.phase == "done")
        r = self.results("ALFA")[0]
        self.assertEqual(len(self.methods("ALFA")), 1)
        self.assertFalse(r["ok"])
        self.assertIn("Fixed 10 was refused: This game keeps its own delay.", r["why"])
        self.assertEqual((r["fixed"]["ok"], r["fixed"]["error"]), (False, "This game keeps its own delay."))

    def test_fixed_n_is_checked_in_the_plan(self):
        ok = plan([{"id": "0BADF00D", "mode": "adaptive", "fixed_n": 9}], peer="B")
        hd.check_plan(ok, {})
        for g, text in (({"mode": "edge", "fixed_n": 9}, "Per player"), ({"fixed_n": 9}, "adaptive"),
                        ({"mode": "adaptive", "fixed_n": 1}, "fixed_n"), ({"mode": "adaptive", "fixed_n": 31}, "fixed_n"),
                        ({"mode": "adaptive", "fixed_n": True}, "fixed_n"), ({"mode": "adaptive", "fixed_n": "9"}, "fixed_n")):
            with self.assertRaises(ValueError) as e:
                hd.check_plan(plan([dict({"id": "0BADF00D"}, **g)], peer="B"), {})
            self.assertIn(text, str(e.exception))


class RunTrace(Loop):
    def test_every_look_at_a_running_game_writes_the_run_with_its_time_on_both_consoles(self):
        tr = {"ALFA": [], "BRAVO": []}
        self.drivers([{"id": "%08X" % BM, "play_s": 6}], passes=1)
        self.da.trace, self.db.trace = tr["ALFA"].append, tr["BRAVO"].append
        self.go(200, until=lambda: self.da.phase == "done" and self.db.phase == "done")
        for n in tr:
            rows = tr[n]
            self.assertGreater(len(rows), 20, n)
            self.assertEqual(set(r["k"] for r in rows), {"run"})
            self.assertEqual(set(r["sid"] for r in rows), {self.results(n)[0]["sid"]})
            self.assertEqual([r["run"] for r in rows], sorted(r["run"] for r in rows))
            self.assertEqual([r["t"] for r in rows], sorted(r["t"] for r in rows))
            self.assertGreater(rows[-1]["run"], rows[0]["run"] + 50)
            self.assertEqual(set(rows[0]) - {"k", "t", "run", "sid", "d"}, set())

    def test_no_trace_is_no_error(self):
        self.drivers([{"id": "%08X" % BM, "play_s": 4}], passes=1)
        self.assertTrue(self.go(200, until=lambda: self.da.phase == "done" and self.db.phase == "done"))


STAT_A = "cpu  1000 0 500 8000 100 0 50 0 0 0\ncpu0 250 0 125 2000 25 0 12 0 0 0\nintr 5\n"
STAT_B = "cpu  1300 0 600 8500 150 0 50 0 0 0\ncpu0 300 0 150 2100 30 0 12 0 0 0\n"
PID_STAT = "812 (python3 (x) y) S 1 812 812 0 -1 4194560 5000 0 0 0 %d %d 0 0 20 0 3 0 100 1 2 3\n"


class Load(unittest.TestCase):
    def test_the_machines_busy_share_is_the_change_between_two_readings_of_proc_stat(self):
        a, b = hd.parse_stat(STAT_A), hd.parse_stat(STAT_B)
        self.assertEqual(a, (1550, 9650))               # busy = all but idle and iowait
        self.assertEqual(b, (1950, 10600))
        self.assertAlmostEqual(hd.busy_pct(a, b), 100.0 * 400 / 950, places=3)
        self.assertIsNone(hd.busy_pct(a, a))
        self.assertIsNone(hd.parse_stat("nothing here\n"))

    def test_a_process_time_is_read_past_a_name_with_spaces_and_brackets(self):
        self.assertEqual(hd.parse_pid_stat(PID_STAT % (700, 300)), 1000)
        self.assertIsNone(hd.parse_pid_stat("garbage"))

    def test_the_helper_is_the_process_whose_command_line_names_sbhelper_py_in_our_folder(self):
        with tempfile.TemporaryDirectory() as d:
            for pid, cmd in (("7", b"python3\0/home/pi/aether-sbhelper/sbhelper.py\0--port\0001"),
                             ("12", b"python3\0/home/pi/aether-sbhelper/hwtest/sbhelper.py\0--debug-remote"),
                             ("13", b"python3\0/home/pi/aether-sbhelper/hwtest/hwdrive.py\0--plan"),
                             ("self", b"x"), ("14", b"")):
                os.makedirs(os.path.join(d, pid))
                with open(os.path.join(d, pid, "cmdline"), "wb") as f:
                    f.write(cmd)
            self.assertEqual(hd.find_helper(d, "/home/pi/aether-sbhelper/hwtest"), 12)
            self.assertEqual(hd.find_helper(d, "/home/pi/aether-sbhelper"), 7)
            self.assertEqual(hd.find_helper(d, "/nowhere"), 12)         # else the one with the remote pad
            self.assertIsNone(hd.find_helper(os.path.join(d, "none"), "/x"))

    def test_a_sample_every_five_seconds_with_the_helpers_share_of_one_core_and_the_temperature(self):
        with tempfile.TemporaryDirectory() as d:
            proc, therm = os.path.join(d, "proc"), os.path.join(d, "temp")
            os.makedirs(os.path.join(proc, "12"))
            with open(os.path.join(proc, "12", "cmdline"), "wb") as f:
                f.write(b"python3\0/h/hwtest/sbhelper.py")

            def put(stat, ticks):
                with open(os.path.join(proc, "stat"), "w") as f:
                    f.write(stat)
                with open(os.path.join(proc, "12", "stat"), "w") as f:
                    f.write(PID_STAT % (ticks, 0))
            with open(therm, "w") as f:
                f.write("51540\n")
            now, out = [100.0], []
            s = hd.LoadSampler(out.append, "/h/hwtest", clock=lambda: now[0], wall=lambda: 1.7e9 + now[0], proc=proc,
                               thermal=therm, hz=100, throttled=lambda: "0x50000")
            put(STAT_A, 1000)
            s.tick()
            self.assertEqual(out, [])                   # the first reading has nothing to be compared with
            now[0] += 2.0
            s.tick()
            self.assertEqual(out, [])                   # not yet
            put(STAT_B, 1400)
            now[0] += 3.0
            s.tick()
            self.assertEqual(len(out), 1)
            r = out[0]
            self.assertEqual((r["k"], r["pid"], r["temp_c"], r["throttled"]), ("cpu", 12, 51.5, "0x50000"))
            self.assertAlmostEqual(r["busy"], 42.1, places=1)
            self.assertAlmostEqual(r["helper"], 80.0, places=1)         # 400 ticks of 100 a second in 5 s
            self.assertAlmostEqual(r["t"], 1.7e9 + 105.0, places=2)
            os.remove(os.path.join(proc, "12", "stat"))                 # the helper was restarted: no share, no error
            now[0] += 5.0
            s.tick()
            self.assertIsNone(out[1]["helper"])

    def test_a_machine_without_proc_gives_no_line_and_no_error(self):
        out = []
        now = [0.0]
        s = hd.LoadSampler(out.append, "/x", clock=lambda: now[0], proc=os.path.join(tempfile.gettempdir(), "no-proc-here"),
                           thermal="/nope", throttled=None)
        for _ in range(3):
            s.tick()
            now[0] += 6.0
        self.assertEqual(out, [])


class ShippedTables(unittest.TestCase):
    def test_every_table_in_the_tables_folder_loads_under_the_rules(self):
        folder = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tables")
        names = sorted(n for n in os.listdir(folder) if n.endswith(".json"))
        self.assertIn("bomberman.json", names)
        for n in names:
            t = hd.Table.load(os.path.join(folder, n))
            for rows in t.seats.values():
                for r in rows:
                    if r.bits & START:
                        self.assertLessEqual(r.run + r.fields + hd.START_GAP, t.play_from, (n, r))


class Plans(unittest.TestCase):
    def test_a_plan_is_checked_before_anything_runs(self):
        ok = plan([{"id": "0BADF00D"}], peer="B")
        hd.check_plan(ok, {})
        for change, text in (({"peer": ""}, "peer"), ({"games": []}, "games"), ({"games": [{"id": "xyz"}]}, "id"),
                             ({"games": [{"id": "0BADF00D", "table": "none"}]}, "table"),
                             ({"games": [{"id": "0BADF00D", "play_s": 0}]}, "play_s"),
                             ({"games": [{"id": "0BADF00D", "mode": "turbo"}]}, "mode"),
                             ({"games": [{"id": "0BADF00D", "pley_s": 5}]}, "pley_s"),
                             ({"limits": {"total_s": 10}}, "limits")):
            p = dict(ok)
            p.update(change)
            with self.assertRaises(ValueError) as e:
                hd.check_plan(p, {})
            self.assertIn(text, str(e.exception))


class Wire(unittest.TestCase):
    """The real clients: the page over HTTP and the ctl socket."""

    def test_the_page_client_reads_the_state_and_posts_an_action_with_the_pages_header(self):
        import http.server
        seen = []

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                body = b'{"v":"1","live":{},"state":{"room":null,"me":{"name":"X"}}}'
                self.send_response(200 if self.path == "/api/state" else 404)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                n = int(self.headers["Content-Length"])
                seen.append((self.path, self.headers.get("X-Switchboard"), self.headers.get("Content-Type"),
                             json.loads(self.rfile.read(n).decode())))
                bad = seen[-1][3].get("op") == "start"
                body = json.dumps({"ok": not bad, "error": "No."} if bad else {"ok": True, "arg": 3}).encode()
                self.send_response(409 if bad else 200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            h = hd.RealHelper("http://127.0.0.1:%d" % srv.server_address[1], "/nonexistent")
            self.assertEqual(h.state(), {"room": None, "me": {"name": "X"}})
            self.assertEqual(h.do({"op": "create"}), (200, {"ok": True, "arg": 3}))
            self.assertEqual(h.do({"op": "start"}), (409, {"ok": False, "error": "No."}))
            self.assertEqual(seen[0], ("/api/do", "1", "application/json", {"op": "create"}))
        finally:
            srv.shutdown()
            srv.server_close()

    @unittest.skipUnless(hasattr(socket, "AF_UNIX"), "no unix sockets here")
    def test_the_ctl_client_sends_one_line_and_reads_the_answer(self):
        d = tempfile.mkdtemp()
        path = os.path.join(d, "ctl.sock")
        srv = socket.socket(socket.AF_UNIX)
        srv.bind(path)
        srv.listen(1)
        got = []

        def serve():
            for _ in range(2):
                c, _ = srv.accept()
                got.append(c.recv(200))
                c.sendall(b"ok status\nwhere: menu AETHER\n" if b"status" in got[-1] else b"ok pad A 6: our seat 1, runs 41-46\n")
                c.close()

        th = threading.Thread(target=serve, daemon=True)
        th.start()
        h = hd.RealHelper("http://127.0.0.1:1", path)
        self.assertEqual(h.ctl(["pad", "A", "6"]), "ok pad A 6: our seat 1, runs 41-46")
        self.assertEqual(hd.where_of(h.ctl(["status"])), "menu")
        self.assertEqual(got[0], b"pad A 6\n")
        th.join(2)
        srv.close()

    def test_where_is_read_from_the_status_answer(self):
        for text, want in (("ok status\ncall: none\nwhere: no call", "none"),
                           ("ok status\nwhere: menu AETHER", "menu"),
                           ("ok status\nwhere: game 3C247F6C SATURN BOMBERMAN (lockstep)", "game"),
                           ("ok status\nwhere: loading a disc (LOADING sent)", "loading"),
                           ("ok status\nwhere: disc 3C247F6C SATURN BOMBERMAN", "disc"),
                           ("ok status\nwhere: call up, no HELLO yet", "none"),
                           ("error: no helper with --debug-remote answers", "unknown")):
            self.assertEqual(hd.where_of(text), want, text)

    def test_the_runs_a_pad_answer_names(self):
        self.assertEqual(hd.runs_of("ok pad A 6: our seat 1, runs 41-46"), (41, 46))
        self.assertIsNone(hd.runs_of("error: no lockstep game running for our Saturn"))


if __name__ == "__main__":
    unittest.main()
