#!/usr/bin/env python3
"""The room's Per player delay (edge v2, no stall raise) and the host's live method switch from its page.
/usr/bin/python3 -m unittest -v test_delay_live"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_web  # noqa: E402

sb = test_web.sb
BM = test_web.BM
BM_DELAY = test_web.BM_DELAY


def render_health(health):
    """The page's own renderHealth() run by node on the health the helper served."""
    page = sb.COMPANION_HTML
    js = page[page.index("<script>") + 8:page.rindex("</script>")]
    stub = ("const document = {getElementById: () => ({addEventListener() {}}), addEventListener() {}};\n"
            "const window = {scrollTo() {}}; const fetch = () => new Promise(() => {});\n")
    d = tempfile.mkdtemp()
    try:
        f = os.path.join(d, "page.js")
        with open(f, "w", encoding="utf-8") as fh:
            fh.write(stub + js + "\nprocess.stdout.write(renderHealth(%s, {age: 1}));\n" % json.dumps(health))
        return subprocess.check_output([test_web.NODE, f], timeout=30).decode("utf-8")
    finally:
        shutil.rmtree(d)


class EdgeV2(unittest.TestCase):
    """EdgeSeats' v2 rule (pure): ask cap, lower median, raise at once, a lowering a field after a hold."""

    def seats(self, n=2):
        return sb.EdgeSeats(n, 0.0, v2=sb.EDGE_V2)

    def b(self, fields):
        return (fields - 0.5) * sb.EDGE_FIELD_S - 0.001

    def test_first_evaluation_comes_at_half_a_second_then_every_second(self):
        e = self.seats()
        self.assertEqual(e.evaluate(0.4, 0, [self.b(9), self.b(9)], [4, 4]), [])
        self.assertEqual(e.evaluate(0.5, 0, [self.b(9), self.b(9)], [4, 4]), [(0, 9), (1, 9)])
        self.assertEqual(e.evaluate(1.0, 0, [self.b(12), self.b(12)], [9, 9]), [])
        self.assertEqual(e.evaluate(1.5, 0, [self.b(12), self.b(12)], [9, 9]), [(0, 12), (1, 12)])
        v1 = sb.EdgeSeats(2, 0.0)
        self.assertEqual(v1.evaluate(0.5, 0, [self.b(9), self.b(9)], [4, 4]), [])     # v1: still a minute

    def test_asks_are_capped_at_20_and_at_the_lower_median_plus_two(self):
        e = self.seats()
        self.assertEqual(e.evaluate(0.5, 0, [self.b(8), self.b(45)], [4, 4]), [(0, 8), (1, 10)])
        e = self.seats(3)
        self.assertEqual(e.evaluate(0.5, 0, [self.b(30), self.b(40), self.b(50)], [4, 4, 4]),
                         [(0, 20), (1, 20), (2, 20)])

    def test_a_lowering_waits_for_the_ask_to_sit_two_under_for_the_hold(self):
        e = self.seats(1)
        self.assertEqual(e.evaluate(0.5, 0, [self.b(13)], [14]), [])        # one under: kept
        t = 1.5
        self.assertEqual(e.evaluate(t, 0, [self.b(11)], [14]), [])          # two under: the hold starts
        hold = sb.EDGE_V2["edge_hold"]
        self.assertEqual(e.evaluate(t + hold - 1, 0, [self.b(11)], [14]), [])
        self.assertEqual(e.evaluate(t + hold, 0, [self.b(11)], [14]), [(0, 13)])
        self.assertEqual(e.evaluate(t + hold + 1, 0, [self.b(30)], [13]), [(0, 20)])   # a raise at once


class EdgeRate(unittest.TestCase):
    """Per player counts its delay in runs at the measured run rate, and a path taken while loading is no path."""

    def test_a_budget_is_fewer_runs_at_17_runs_a_second(self):
        b = 0.4
        full = sb.EdgeDelay.fields(b, sb.edge_run_s(60.0))
        slow = sb.EdgeDelay.fields(b, sb.edge_run_s(17.0))
        self.assertEqual(sb.edge_run_s(0.0), sb.EDGE_FIELD_S)
        self.assertEqual(sb.edge_run_s(5.0), 1 / sb.EDGE_RUN_FPS_MIN)     # the floor
        self.assertEqual(sb.edge_run_s(17.0), 1 / 17.0)
        self.assertEqual(full, 25)
        self.assertEqual(slow, 8)
        self.assertEqual(sb.EdgeDelay.fields(0.28, sb.edge_run_s(17.0)), 6)
        self.assertEqual(sb.EdgeDelay.fields(b, sb.edge_run_s(30.0)), 13)
        self.assertAlmostEqual(sb.edge_run_s(60.0) / sb.edge_run_s(17.0), 17 / 59.825 * 1.0, places=2)

    def test_the_host_asks_in_runs_at_the_rate(self):
        e = sb.EdgeSeats(1, 0.0, v2=sb.EDGE_V2)
        self.assertEqual(e.evaluate(0.5, 0, [0.4], [4], sb.edge_run_s(60.0)), [(0, 20)])
        e = sb.EdgeSeats(1, 0.0, v2=sb.EDGE_V2)
        self.assertEqual(e.evaluate(0.5, 0, [0.4], [4], sb.edge_run_s(20.0)), [(0, 9)])

    def test_a_loading_spike_does_not_raise_the_delay(self):
        e = sb.EdgeSeats(1, 0.0, v2=sb.EDGE_V2)
        self.assertEqual(e.evaluate(0.5, 0, [4.2], [6], None, True), [])
        self.assertEqual(e.evaluate(1.5, 0, [4.2], [6]), [(0, 20)])        # the same sample once playing

    def measure(self, idle_loading, step_ago):
        import collections
        import types
        f = types.SimpleNamespace(read2=False, loading=idle_loading, step_t=10.0 - step_ago, fps=17.0,
                                  rtt_samples=collections.deque([(9.9, 4.2)]), lead_samples=collections.deque([(9.9, 4.2)]),
                                  fifo_samples=collections.deque([(9.9, 4.2)]))
        p = types.SimpleNamespace(rtt_samples=collections.deque([(9.9, 4.2)]))
        e = types.SimpleNamespace(seat=0, nsrc=1, horizon=0, budget=None, delay_at=lambda h, s: 6)
        ed = sb.EdgeDelay()
        me = types.SimpleNamespace(edge=e, edge_delay=ed, feed=f, edge_budget_t=0.0, host=False,
                                   _edge_peers=lambda: [p])
        sb.Lockstep._edge_measure(me, 10.0)
        return ed, f

    def test_samples_taken_while_loading_or_idle_are_dropped(self):
        for loading, ago in ((True, 0.1), (False, 1.5)):
            ed, f = self.measure(loading, ago)
            self.assertEqual([len(d) for d in ed.legs.values()], [0, 0, 0, 0])
            self.assertEqual(len(f.rtt_samples), 0)                         # still drained
        ed, f = self.measure(False, 0.1)
        self.assertEqual([len(d) for d in ed.legs.values()], [1, 1, 1, 1])


class Live(test_web.Page):
    """Full helpers on the simulated internet, three consoles in a Bomberman room driven from the host's page."""

    def room(self, names, mode=None):
        ls, ws = self.pages(*names)
        self.out = {}
        for l in ls:
            l.ls = sb.Lockstep(l)
            buf = self.out[l.name] = bytearray()
            l.ls.deliver = (lambda b: lambda data: b.extend(data) or True)(buf)
        a, wa = ls[0], ws[0]
        self.do(wa, op="create")
        self.do(wa, op="game", game="%08x" % BM)
        self.advance(2.5)
        rid = self.get(ws[1])["rooms"][0]["id"]
        for l, w in zip(ls[1:], ws[1:]):
            self.do(w, op="join", room=rid)
            self.advance(0.5)
        self.until(lambda: len(a.rooms.room().members) == len(ls), 5, "joined")
        if mode:
            self.assertEqual(self.do(wa, op="delay", mode=mode)[0], 200)
        return ls, ws

    def start(self, ls, ws):
        self.assertEqual(self.do(ws[0], op="start")[0], 200)
        for l in ls:
            l.set_local(game=BM, where=sb.W_SWITCHBOARD, title="SATURN BOMBERMAN")
        self.advance(2.0)
        for l in ls:
            self.assertTrue(l.ls.go(BM), l.name)
        self.on, self.run = ls, 0

    runs = test_web.LiveSwaps.runs
    bundles = test_web.LiveSwaps.bundles

    def same(self, ls, seats, at_least=60):
        rows = [self.bundles(l, seats) for l in ls]
        n = min(len(x) for x in rows)
        self.assertGreaterEqual(n, at_least)
        for l, x in zip(ls[1:], rows[1:]):
            self.assertEqual(x[:n], rows[0][:n], l.name)


class PerPlayer(Live):
    def test_per_player_plays_edge_v2_on_every_helper_with_no_sync_flag_and_saturns_read_it(self):
        ls, ws = self.room(("A", "B", "C"), mode="edge")
        a = ls[0]
        for l in ls:
            self.assertEqual(l.sync, "host", l.name)
            self.until(lambda: l.rooms.room().dmode == sb.DM_EDGE, 5, "every copy of the room says Per player")
            self.assertEqual(l.rooms.room_tail()[-1], sb.DM_EDGE, l.name)        # what its Saturn's ROOM reads
        self.assertEqual(self.get(ws[0])["room"]["delay_mode"], "edge")
        self.start(ls, ws)
        for l in ls:
            self.assertIsNotNone(l.ls.edge, l.name)
            self.assertTrue(l.ls.edge_v2, l.name)
            self.assertEqual(l.ls.edge_delay.window, sb.EDGE_V2["edge_window"], l.name)
        self.assertEqual(a.ls.edge_seats.v2, sb.EDGE_V2)
        self.runs(120)
        self.same(ls, 3)
        for f in range(BM_DELAY, 60):
            self.assertEqual(list(self.bundles(a, 3)[f]), [sb.ls_pad(test_web.pad_of(s)(f - BM_DELAY))
                                                           for s in range(3)], "frame %d" % f)
        st, rep = self.do(ws[0], op="method", mode="fixed", n=12)                # not while Per player plays
        self.assertEqual(st, 409, rep)
        self.assertEqual(self.get(ws[0])["health"]["method"]["mode"], "edge")

    def test_a_seat_starts_the_next_per_player_game_at_its_last_path_on_every_console(self):
        ls, ws = self.room(("A", "B"), mode="edge")
        a, b = ls
        a.edge_paths[b.hid] = (self.clock(), (14 - 0.5) * sb.EDGE_FIELD_S - 0.001)
        self.start(ls, ws)
        for l in ls:
            self.assertIsNotNone(l.ls.edge, l.name)
        self.runs(120)
        self.assertEqual([a.ls.edge.delay_at(0, s) for s in range(2)], [BM_DELAY, 14])
        self.same(ls, 2)
        rows = self.bundles(b, 2)
        for f in range(20, 60):
            self.assertEqual(list(rows[f]), [sb.ls_pad(test_web.pad_of(0)(f - BM_DELAY)),
                                             sb.ls_pad(test_web.pad_of(1)(f - 14))], "frame %d" % f)

    def test_sync_edge_alone_still_plays_the_old_estimator(self):
        ls, ws = self.room(("A", "B"))
        for l in ls:
            l.sync = "edge"
            l._info_all()
        self.advance(1.0)
        self.start(ls, ws)
        for l in ls:
            self.assertIsNotNone(l.ls.edge, l.name)
            self.assertFalse(l.ls.edge_v2, l.name)
            self.assertEqual(l.ls.edge_delay.window, sb.EDGE_WINDOW_S, l.name)
        self.assertIsNone(ls[0].ls.edge_seats.v2)


class Switch(Live):
    def test_the_host_switches_adaptive_and_fixed_while_playing_at_one_frame_everywhere_logged(self):
        ls, ws = self.room(("A", "B", "C"))
        a, wa, wb = ls[0], ws[0], ws[1]
        self.start(ls, ws)
        self.runs(40)
        st, rep = self.do(wa, op="method", mode="fixed", n=12)
        self.assertEqual(st, 200, rep)
        self.runs(40)
        self.assertEqual(a.ls.relay.delay + a.ls.relay.shift, 12)
        self.until(lambda: ls[1].rooms.room().dmode == sb.DM_FIXED, 5, "the room shows Fixed")
        self.assertEqual(self.do(wb, op="method", mode="adaptive")[0], 403)      # a guest cannot
        self.assertEqual(self.do(wa, op="method", mode="fixed", n=99)[0], 400)
        self.assertEqual(self.do(wa, op="method", mode="breaks")[0], 400)
        with self.assertLogs(sb.log, "INFO") as logs:
            st, rep = self.do(wa, op="method", mode="adaptive")
        self.assertEqual(st, 200, rep)
        self.assertTrue(any("method adaptive from frame" in m for m in logs.output), logs.output)
        self.runs(40)
        m = self.get(wa)["health"]["method"]
        self.assertEqual([(x["mode"], x["n"]) for x in m["switches"]], [("fixed", 12), ("adaptive", None)])
        self.assertTrue(all(x["when"] and x["frame"] > 0 for x in m["switches"]))
        self.assertEqual(m["mode"], "adaptive")
        self.same(ls, 3, 100)
        if test_web.NODE:
            html = render_health(self.get(wa)["health"])
            self.assertIn("Method: <b>Adaptive</b>", html)
            self.assertIn("Fixed 12</button>", html)
            self.assertIn("edge&quot;}'>Per player</button>", test_web.render_room(self.get(wa)))

    def test_picking_per_player_mid_game_leaves_the_running_game_on_its_method(self):
        ls, ws = self.room(("A", "B"))
        a, wa = ls[0], ws[0]
        self.start(ls, ws)
        self.runs(20)
        self.assertEqual(self.do(wa, op="method", mode="fixed", n=10)[0], 200)
        self.runs(20)
        self.assertEqual(self.do(wa, op="delay", mode="edge")[0], 200)
        self.runs(40)
        self.assertEqual(a.rooms.room().dmode, sb.DM_EDGE)
        self.assertEqual((a.ls.delay_mode(), a.ls.relay.delay + a.ls.relay.shift), (sb.DM_FIXED, 10))
        self.assertEqual(self.do(wa, op="delay", mode="breaks")[0], 200)     # the room's mode again: it plays
        self.assertEqual(a.ls.delay_mode(), sb.DM_BREAKS)
        self.assertEqual(a.rooms.set_delay_mode(sb.DM_EDGE), (0, sb.DM_EDGE))    # a Saturn's ROOM_DO: as the page's
        self.runs(20)
        self.assertEqual((a.rooms.room().dmode, a.ls.delay_mode()), (sb.DM_EDGE, sb.DM_BREAKS))
        self.assertIsNone(a.ls.edge)
        self.same(ls, 2)


if __name__ == "__main__":
    unittest.main()
