#!/usr/bin/env python3
"""The room's Per player delay (edge v2, no stall raise) and the host's live method switch from its page.
/usr/bin/python3 -m unittest -v test_delay_live"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import per_player_sim as pp  # noqa: E402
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

    def test_a_seat_gets_what_its_own_path_asks_up_to_20_whatever_the_others_ask(self):
        e = self.seats()
        self.assertEqual(e.evaluate(0.5, 0, [self.b(8), self.b(15)], [4, 4]), [(0, 8), (1, 15)])
        e = self.seats()
        self.assertEqual(e.evaluate(0.5, 0, [self.b(8), self.b(45)], [4, 4]), [(0, 8), (1, 20)])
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
        f = types.SimpleNamespace(fifo=sb.SendRoom(2, 1), trips=sb.RoundTrips(), loading=idle_loading, step_t=10.0 - step_ago, fps=17.0, rate=17.0,
                                  lead_samples=collections.deque([(9.9, 4.2)]),
                                  fifo_samples=collections.deque([(9.9, 4.2)]))
        f.trips.samples.append((9.9, 4.2))
        p = types.SimpleNamespace(rtt_samples=collections.deque([(9.9, 4.2)]))
        e = types.SimpleNamespace(seat=0, nsrc=1, horizon=0, budget=None, delay_at=lambda h, s: 6, gone=lambda s: False,
                                  watching=lambda s: False)
        ed = sb.EdgeDelay()
        pp = sb.PerPlayer(types.SimpleNamespace(L=None, edge=e, feed=f, host=False, edge_v2=False))
        pp.path_delay, pp.peers = ed, lambda: [p]
        pp.measure(10.0)
        return ed, f

    def test_samples_taken_while_loading_or_idle_are_dropped(self):
        for loading, ago in ((True, 0.1), (False, 1.5)):
            ed, f = self.measure(loading, ago)
            self.assertEqual([len(d) for d in ed.legs.values()], [0, 0, 0, 0])
            self.assertEqual(len(f.trips.samples), 0)                         # still drained
        ed, f = self.measure(False, 0.1)
        self.assertEqual([len(d) for d in ed.legs.values()], [1, 1, 1, 1])


class Session:
    """Two consoles on one steady path (pad in to bundle back: PATH s each) under the host's own HostDelay.adapt and each
    seat's own LsFeed rate and ask. Run n steps a run's time after the last, or when its bundle is back (a wait)."""
    PATH = 0.150

    def __init__(self, delay=6):
        self.t = 1000.0
        clock = lambda: self.t
        ls = sb.Lockstep(types.SimpleNamespace(clock=clock))
        ls.sid, ls.delay, ls.src, ls.srcs, ls.seats, ls.t_first = 1, delay, 0, ["A", "B"], 2, self.t
        ls.relay = sb.LsRelay(2, delay, clock)
        ls.relay.consoles = {0, 1}
        ls.relay.lined_up = True
        self.ls, self.feeds = ls, [sb.LsFeed(s, 2, delay, clock, 2) for s in (0, 1)]
        for f in self.feeds:
            f.queue = sb.LS_QUEUE2
        ls.feed = self.feeds[0]
        self.times, self.waits, self.log = [], 0, []      # log: (t, step rate, delay in runs, in s)

    def delay(self):
        return self.ls.relay.delay + self.ls.relay.shift

    def play(self, rate, secs):
        """The game steps `rate` times a second for `secs`."""
        import bisect
        r, end = self.ls.relay, self.t + secs
        while self.t < end:
            n, d = len(self.times), self.delay()
            back = self.times[n - d] + self.PATH if n >= d else self.t
            t = self.times[-1] + 1.0 / rate if self.times else self.t
            wait = back > t + 1e-9
            self.t = max(t, back)
            self.times.append(self.t)
            held = bisect.bisect_right(self.times, self.t - self.PATH + 1e-9) - 1 + d - n + 1 if not wait else 0
            self.waits += wait
            for f in self.feeds:
                if wait:
                    f.rate_slow, f.trips.ask, f.trips.waits, f.trips.wait_run = True, self.PATH, f.trips.waits + 1, n
                    f.trips.need = f.trips.need or 1                # (the host counts the ask's time, not this)
                else:
                    f._lead(n, min(held, 30), self.t, True)
                if self.t - f.fps_mark[0] >= 1.0:       # as LsFeed.feed does on each run
                    f.fps, f.fps_mark = (n - f.fps_mark[1]) / (self.t - f.fps_mark[0]), (self.t, n)
                    f._rate_in()
            r.next = r.pnext = n + 1
            self.ls.host_delay.links_of = {1: self.feeds[1].link()}
            self.ls.host_delay.adapt()
            if r.repeat or r.lower:                     # every console makes the change at this frame
                r.shift, r.repeat, r.lower, r.changed = r.shift + r.repeat - r.lower, 0, 0, r.next
            self.log.append((self.t, rate, self.delay(), self.delay() / float(rate)))

    def since(self, t0, t1=None):
        return [x for x in self.log if t0 <= x[0] and (t1 is None or x[0] < t1)]


class FasterScreen(unittest.TestCase):
    """Adaptive's host raises the delay at a rate jump at once: while a load is on, or in the new screen's first runs."""

    def game(self, shape, **kw):
        return pp.Sim(shape=shape, adaptive=True, apart=(0.0, 0.0, 0.0, 0.0), **kw).play()

    def runs(self, s, a, b):
        """The delays held from run a to run b of the host's console."""
        c = s.cons[0]
        t0, t1 = c.stepped[a], c.stepped[b]
        before = [d[0] for t, d in s.delays if t <= t0]
        return before[-1:] + [d[0] for t, d in s.delays if t0 < t <= t1]

    def test_the_delay_for_a_faster_screen_is_there_when_its_load_ends(self):
        s = self.game([("run", 600, 30.0), ("load", 2.0), ("run", 900, 60.0)])
        slow, fast = self.runs(s, 500, 580)[-1], self.runs(s, 602, 610)[0]
        self.assertGreaterEqual(fast, 2 * slow - 2)
        self.assertEqual(sum(1 for c in s.cons for w in c.waits if 605 < w[2] < 900), 0)
        self.assertTrue(s.same()[1])

    def test_a_faster_screen_with_no_load_before_it_is_seen_in_its_first_runs(self):
        s = self.game([("run", 600, 30.0), ("run", 900, 60.0)])
        slow, fast = self.runs(s, 500, 580)[-1], self.runs(s, 620, 640)[-1]
        self.assertGreaterEqual(fast, 2 * slow - 2)
        self.assertTrue(s.same()[1])

    def test_a_game_that_stays_slow_gets_its_delay_back_and_no_second_guess(self):
        s = self.game([("run", 600, 30.0), ("load", 2.0), ("run", 300, 30.0), ("load", 2.0), ("run", 300, 30.0)])
        was = self.runs(s, 500, 580)[-1]
        self.assertGreater(max(self.runs(s, 599, 602)), was)
        self.assertLessEqual(max(self.runs(s, 660, 890)), was + 1)
        self.assertLessEqual(max(self.runs(s, 890, 1190)), was + 1)      # the next load: nothing raised
        self.assertTrue(s.same()[1])

    def test_after_a_wrong_guess_a_faster_screen_is_still_seen(self):
        s = self.game([("run", 600, 30.0), ("load", 2.0), ("run", 300, 30.0), ("load", 2.0), ("run", 600, 60.0)])
        slow = self.runs(s, 700, 890)[-1]
        self.assertGreaterEqual(self.runs(s, 922, 940)[-1], 2 * slow - 2)

    def test_a_game_that_says_its_speed_is_not_guessed_at(self):
        p = sb.RunPace()
        for k in range(40):
            p.ran(100.0 + k / 30.0)
        self.assertEqual((p.fast(101.31, 30.0, 30.0), p.fast(102.0, 30.0, 30.0), p.fast(102.0, 30.0, None)), (30.0, 30.0, 60.0))

    def lending(self, ask=0.150):
        """A host at 30 runs a second and 6 runs, its console in a load: what the faster screen needs is lent."""
        s = Session(6)
        ls, r = s.ls, s.ls.relay
        ls.feed = types.SimpleNamespace(rate=30.0, fps=30.0, cap=None, link=s.feeds[0].link)
        ls.src, ls.host_delay.lent, ls.host_delay.host_pace = None, None, sb.RunPace()
        ls.host_delay.links_of = {k: dict(self.link(1, 1), ask=ask) for k in (0, 1)}
        for k in range(40):
            s.t += 1 / 30.0
            ls.host_delay.host_pace.ran(s.t)
        ls.host_delay.adapt()
        self.made(r)
        s.t += 0.5
        ls.host_delay.adapt()
        self.assertEqual(r.delay_now(), 12)
        self.made(r)
        return s, ls, r

    def link(self, need, waits):
        return dict(queue=sb.LS_QUEUE2, need=need, waits=waits, wait_run=0, held=None, held_from=0)

    def made(self, r):
        r.shift, r.repeat, r.lower = r.shift + r.repeat - r.lower, 0, 0

    def test_what_was_lent_is_kept_when_the_rate_follows_and_not_doubled(self):
        s, ls, r = self.lending()
        ls.feed.rate = 60.0
        ls.host_delay.adapt()
        self.assertEqual((r.delay_now(), ls.host_delay.lent), (12, None))

    def test_a_change_of_method_keeps_the_delay_and_ends_the_loan(self):
        s, ls, r = self.lending()
        ls.host_delay.live = dict(mode=sb.DM_FIXED, n=10)
        ls.host_delay.adapt()
        self.made(r)
        ls.host_delay.live = dict(mode=sb.DM_ADAPTIVE, n=None)
        for _ in range(3):
            s.t += 0.02
            ls.host_delay.adapt()
        self.assertIsNotNone(ls.host_delay.delay_time)

    def test_a_wait_while_lent_still_counts_once_it_is_given_back(self):
        s, ls, r = self.lending()
        ls.host_delay.links_of[1] = dict(self.link(1, 2), ask=0.250)
        ls.host_delay.adapt()
        self.assertEqual(r.delay_now(), 12)
        for k in range(40):
            s.t += 1 / 30.0
            ls.host_delay.host_pace.ran(s.t)
        ls.host_delay.adapt()
        self.assertEqual((r.delay_now(), ls.host_delay.lent), (9, None))           # 250 + 50 ms at 30 a second


class DelayAsTime(unittest.TestCase):
    """The room's delay is a time: it is that time in runs at the game's step rate, whatever the screen's rate."""
    SETTLE_S = 5.0          # after a change of step rate the delay is the path's again within this long
    OVER_S = 0.100          # ... and no more than this over the path: the 50 ms margin and a run at 20 a second

    def test_a_session_that_changes_rate_holds_the_paths_time_at_each(self):
        s = Session()
        marks = []
        for rate, secs in ((60, 40), (30, 40), (20, 40), (30, 20), (60, 20)):
            marks.append((s.t, rate, s.waits))
            s.play(rate, secs)
            rows = s.since(marks[-1][0] + self.SETTLE_S)
            self.assertGreaterEqual(min(x[3] for x in rows), s.PATH - 1e-9, "under the path at %d/s" % rate)
            self.assertLessEqual(max(x[3] for x in rows), s.PATH + self.OVER_S, "over the path at %d/s" % rate)
        for (t0, rate, w0), (t1, rate1, w1) in zip(marks, marks[1:]):
            if rate1 < rate:            # onto a slower screen: the conversion costs no wait
                self.assertEqual([x for x in s.since(t1, t1 + 40) if x[3] < s.PATH - 1e-9], [])
        self.assertLessEqual(s.waits, 30)

    def test_a_20_a_second_game_does_not_keep_the_60_a_second_start(self):
        s = Session(6)
        s.play(20, 12)
        self.assertEqual(s.log[0][2], 6)
        rows = s.since(s.log[0][0] + 10.0)
        self.assertGreaterEqual(min(x[3] for x in rows), s.PATH - 1e-9)
        self.assertLessEqual(max(x[3] for x in rows), s.PATH + self.OVER_S)     # 6 runs are 300 ms
        self.assertLessEqual(s.waits, 6)

    def test_the_step_rate_is_the_runs_a_second_within_15_to_60_and_follows_two_seconds_that_agree(self):
        self.assertEqual([sb.ls_step_rate(x) for x in (0, 75.0, 59.9, 52.7, 34.3, 31.0, 28.5, 23.0, 20.4, 17.0, 5.0)],
                         [60, 60, 60, 52.7, 34.3, 30, 30, 23, 20, 17, 15])
        self.assertEqual([sb.ls_runs(sb.LS_LOWER_S, x) for x in (60, 30, 20, 17)], [300, 150, 100, 85])
        self.assertEqual((sb.ls_runs(sb.LS_LOWER_S, 60), sb.ls_runs(sb.LS_FLOOR_S, 60), sb.ls_runs(sb.LS_LOOP_S, 60)),
                         (sb.LS_LOWER_RUNS, sb.LS_FLOOR_RUNS, sb.LS_LOOP_RUNS))
        f = sb.LsFeed(0, 2, 6, lambda: 0.0, 2)
        f.fps = 30.0
        f._rate_in()
        self.assertEqual(f.rate, 60)                    # one second (a load reads slow once)
        f._rate_in()
        self.assertEqual(f.rate, 30)
        f.fps, f.rate_slow = 20.0, True                 # our Saturn waited or paused in it: no slower rate from that
        f._rate_in()
        f.rate_slow = True
        f._rate_in()
        self.assertEqual(f.rate, 30)
        f.fps = 45.0                                    # a faster one is taken as it read ...
        f._rate_in()
        f._rate_in()
        self.assertEqual(f.rate, 45)
        f.rate, f.rate_seen, f.fps = 30.0, None, 45.0   # a faster screen's first second is part the slower one's:
        f._rate_in()
        f.fps = 60.0                                    # its second second is enough
        f._rate_in()
        self.assertEqual(f.rate, 60)
        f.rate, f.fps, f.rate_slow = 30.0, 45.0, True   # ... and with waits in it (they read low) as the next one up
        f._rate_in()
        f.rate_slow = True
        f._rate_in()
        self.assertEqual(f.rate, 60)

    def test_a_rate_held_does_not_follow_seconds_that_wobble_about_it(self):
        f = sb.LsFeed(0, 2, 6, lambda: 0.0, 2)
        for fps in (17.0, 17.0):
            f.fps = fps
            f._rate_in()
        self.assertEqual(f.rate, 17)
        for fps in (16.0, 18.0, 16.2, 18.4, 17.5, 19.0):    # each change of rate is a change of delay on every console
            f.fps = fps
            f._rate_in()
            self.assertEqual(f.rate, 17, fps)
        for fps in (24.0, 24.5):
            f.fps = fps
            f._rate_in()
        self.assertEqual(f.rate, 24.5)

    def test_a_load_between_runs_marks_its_second_slow(self):
        t = [0.0]
        f = sb.LsFeed(0, 2, 6, lambda: t[0], 2)
        for run, at in ((0, 0.0), (1, 0.033), (2, 0.066)):
            t[0] = at
            f.feed(sb.ls_up(run, 0, 0, 2))
        self.assertFalse(f.rate_slow)
        t[0] = 0.4                                      # a load: no run for a third of a second
        f.feed(sb.ls_up(3, 0, 0, 2))
        self.assertTrue(f.rate_slow)

    def test_the_host_counts_an_ask_that_is_a_time_at_its_own_rate(self):
        ls, r = self.host(30.0, 6)
        ls.src = None
        lk = dict(self.link(12, 1), ask=0.134)          # 12: the console's own count, taken on a 60 a second screen
        self.assertEqual((ls.host_delay._need(lk), ls.host_delay._need(lk, False)), (6, 5))     # (134 + 50) ms and 134 ms at 30 a second
        ls.feed.rate = 60.0
        self.assertEqual((ls.host_delay._need(lk), ls.host_delay._need(lk, False)), (12, 9))
        ls.feed.rate = 20.0
        self.assertEqual((ls.host_delay._need(lk), ls.host_delay._need(lk, False)), (4, 3))
        self.assertEqual(ls.host_delay._need(self.link(12, 1)), 12)                  # no time: its count

    def test_onto_a_faster_screen_the_delay_is_no_more_than_the_asks_there(self):
        ls, r = self.host(30.0, 11)                     # 11 runs: raised while the 60 a second screen still read 30
        ls.src = None
        ls.host_delay.links_of = {0: dict(self.link(12, 1), ask=0.134), 1: dict(self.link(12, 1), ask=0.120)}
        ls.host_delay.adapt()
        ls.feed.rate = 60.0
        ls.host_delay.adapt()
        self.assertEqual(r.delay_now(), 12)             # not 22

    def host(self, rate, delay):
        s = Session(delay)
        s.ls.feed = types.SimpleNamespace(rate=rate, fps=rate, link=s.feeds[0].link)
        return s.ls, s.ls.relay

    def link(self, need=0, waits=0, wait_run=0, held=None, held_from=0):
        return dict(queue=sb.LS_QUEUE2, need=need, waits=waits, wait_run=wait_run, held=held, held_from=held_from)

    def test_the_lowering_and_floor_windows_are_times_not_runs(self):
        ls, r = self.host(20.0, 6)
        ls.src = None
        ls.host_delay.delay_time = (20.0, 6, 0.3)
        ls.host_delay.links_of = {0: self.link(6, 1, held=5, held_from=100), 1: self.link(6, 1, held=5, held_from=100)}
        r.next = r.pnext = sb.ls_runs(sb.LS_FLOOR_S, 20.0) - 1
        ls.host_delay.adapt()
        self.assertEqual(r.delay_now(), 6)              # 30 s since the waits the asks were measured on: not yet
        r.next = r.pnext = sb.ls_runs(sb.LS_FLOOR_S, 20.0) + sb.ls_runs(sb.LS_LOWER_S, 20.0) + 1
        self.assertLess(r.next, sb.LS_FLOOR_RUNS)       # 35 s at 20 a second, not the 90 s that 1,800 runs are
        ls.host_delay.adapt()
        self.assertEqual(r.delay_now(), 6 - (5 - 1 - sb.LS_LOWER_SPARE))

    def test_a_frozen_fixed_delay_keeps_its_time_and_a_typed_fixed_n_its_runs(self):
        ls, r = self.host(60.0, 12)
        ls.src = None
        ls.host_delay.mode = lambda: sb.DM_FIXED
        ls.host_delay.dmode, ls.host_delay.fixed = sb.DM_FIXED, 12
        ls.host_delay.links_of = {0: self.link(), 1: self.link()}
        ls.host_delay.adapt()
        ls.feed.rate = 30.0
        ls.host_delay.adapt()
        self.assertEqual((r.delay_now(), ls.host_delay.fixed), (6, 6))
        ls.feed.rate = 60.0
        ls.host_delay.adapt()
        self.assertEqual((r.delay_now(), ls.host_delay.fixed), (12, 12))
        ls.host_delay.live = dict(mode=sb.DM_FIXED, n=7)           # the host typed 7 frames: 7 at any rate
        ls.host_delay.adapt()
        ls.feed.rate = 30.0
        ls.host_delay.adapt()
        self.assertEqual(r.delay_now(), 7)
        ls.host_delay.live = dict(mode=sb.DM_ADAPTIVE, n=None)     # Adaptive again: 7 runs at 30 a second are its time
        ls.host_delay.mode = lambda: sb.DM_ADAPTIVE
        ls.host_delay.adapt()
        ls.feed.rate = 60.0
        ls.host_delay.adapt()
        self.assertEqual(r.delay_now(), 14)


class SaidRate(unittest.TestCase):
    """The most a hook says its game steps at (LS_TURN) caps the measured rate and never stands for it."""

    def event(self, rate, said, waits):
        """40 s of a 60 runs/s menu, then 60 s at `rate`, said as `said` (None: no such hook); waits: one in every
        second. (the session, when the event began)"""
        s = Session()
        f = s.feeds[0]
        f.use_said, f.said = said is not None, 60.0
        for g in s.feeds if waits else ():
            g._rate_in = (lambda g, take: lambda: (setattr(g, "rate_slow", True), take()))(g, g._rate_in)
        s.play(60, 40)
        f.said, t0 = said, s.t
        s.play(rate, 60)
        return s, t0

    def test_a_game_at_or_under_the_rate_said_gets_the_delay_it_gets_unsaid_and_sooner(self):
        for waits in (False, True):
            for rate in (13, 17, 20, 30, 45, 60):
                plain, t0 = self.event(rate, None, waits)
                for said in (30.0, 60.0):
                    if rate > said:
                        continue
                    with self.subTest(rate=rate, said=said, waits=waits):
                        s, t1 = self.event(rate, said, waits)
                        worst = lambda x, t, a, b: max(row[2] for row in x.since(t + max(a, 0.1), t + b))    # noqa: E731
                        if said == 60.0:
                            self.assertEqual([x[2] for x in s.log], [x[2] for x in plain.log])
                            continue
                        self.assertLessEqual(worst(s, t1, 0, 3), worst(plain, t0, 0, 3))
                        self.assertLessEqual(worst(s, t1, 0, 60), 6 if rate == 30 else 5)
                        self.assertEqual(s.feeds[0].rate, min(said, plain.feeds[0].rate))
                        self.assertLessEqual(abs(s.log[-1][2] - plain.log[-1][2]), rate == 30)      # one run, 33 ms

    def test_a_raise_in_an_events_first_second_counts_at_the_rate_said(self):
        s, t0 = self.event(30, 30.0, False)                             # (the second before read 60)
        self.assertLessEqual(max(x[3] for x in s.since(t0, t0 + 3)), 0.2 + 1e-9)


class Fed:
    """A real LsFeed fed its Saturn's own packets on a clock, under the host's own HostDelay.adapt (both consoles' links
    are this feed's)."""

    def __init__(self, delay=6):
        self.s = Session(delay)
        self.ls, self.r = self.s.ls, self.s.ls.relay
        self.f = self.ls.feed = sb.LsFeed(0, 2, delay, lambda: self.s.t, 2)
        self.f.queue = sb.LS_QUEUE2
        self.run, self.delays, self.rates, self.fps = 0, [], [], []

    def play(self, rate, runs, held=9):
        """`runs` runs at `rate` a second; held: the bundles the hook holds at each step (a number, or run -> one)."""
        for _ in range(runs):
            self.s.t += 1.0 / rate
            h = held(self.run) if callable(held) else held
            self.f.feed(sb.ls_up(self.run, 0, 0, 2, v2=True, lead=h))
            self.run += 1
            self.r.next = self.r.pnext = self.run
            self.ls.host_delay.links_of = {1: self.f.link()}
            self.ls.host_delay.adapt()
            if self.r.repeat or self.r.lower:
                self.r.shift, self.r.repeat, self.r.lower = self.r.shift + self.r.repeat - self.r.lower, 0, 0
                self.r.changed = self.r.next
            self.delays.append(self.s.delay())
            self.rates.append(self.f.rate)
            self.fps.append(self.f.fps)

    def pause(self, secs):
        self.s.t += secs


class Pause(unittest.TestCase):
    """A load or a stall reads as a slow second. The rate every window and the delay are counted at must not follow
    it: at the raw runs/s each window shrinks for about a second after a pause, and what it then forgets is gone."""

    def test_a_pause_does_not_let_a_60_a_second_game_lower_its_delay_on_a_second_of_evidence(self):
        g = Fed(6)
        g.play(60, 600, lambda n: 2 if n % 200 == 0 or n == 540 else 9)   # run 540: one step held only 2 bundles
        self.assertEqual((set(g.delays), g.f.rate, g.f.holds.spare(g.f.rate)[0]), ({6}, 60.0, 2))
        g.pause(3.0)                                    # a second later, a real pause: no run for 3 s
        g.play(60, 100)
        self.assertLess(min(g.fps[600:]), 20.0)         # the second across the pause did read slow (raw runs/s)
        self.assertEqual(set(g.rates), {60.0})
        self.assertEqual(g.f.holds.spare(g.f.rate)[0], 2)             # run 540 is 2.7 s of runs ago: still inside the 5 s
        self.assertEqual(set(g.delays), {6})            # (at the raw rate: 6 -> 2 here, on 1.25 s of runs)

    def test_a_second_that_held_a_wait_does_not_lower_the_rate(self):
        g = Fed(6)
        g.play(60, 300, 2)
        for k in range(3):                              # three seconds at 40 runs a second, each with a wait in it
            g.f.feed(sb.ls_up(g.run - 1, 0, sb.LS_STALL, 2, v2=True, lead=2))
            g.play(40, 40, 2)
        self.assertEqual(set(g.rates), {60.0})


class Carried(unittest.TestCase):
    """The loop window (LS_LOOP_S), LEAD's window as the rate is now, and a rate that is not 60, 30 or 20."""

    def test_a_17_runs_a_second_game_is_counted_at_17(self):
        g = Fed(6)
        g.play(17, 17 * 4, 2)
        self.assertAlmostEqual(g.f.rate, 17.0, places=3)
        lk = dict(g.f.link(), need=9, ask=0.240)
        self.assertEqual(g.ls.host_delay._need(lk), 5)             # (240 + 50) ms at 17 a second; 6 at 20
        self.assertEqual(g.delays[-1], 2)               # the 100 ms start: 2 runs
        self.assertEqual(sb.ls_runs(sb.LS_FLOOR_S, g.ls.host_delay.step_rate()), 510)

    def test_the_ask_is_a_quantile_of_the_last_10_s_of_loops_at_the_step_rate(self):
        t = [100.0]
        f = sb.LsFeed(0, 2, 6, lambda: t[0], 2)
        f.rate = 30.0
        for k in range(600):                            # 20 s of runs: a slow spell, then 10 s of a quick loop
            f.trips.loops.append(0.5 if k < 600 - sb.ls_runs(sb.LS_LOOP_S, 30.0) else 0.05)
        f.sent_at[5], f.waiting = t[0], 5
        t[0] += 0.1
        f._waited(t[0])
        self.assertAlmostEqual(f.trips.loop, 0.05 + f.trips.rtt)

    def test_a_slower_screen_shortens_leads_window_at_once(self):
        t = [0.0]
        f = sb.LsFeed(0, 2, 6, lambda: t[0], 2)
        f.fps_mark = (1e9, 0)                           # no measured second moves the rate here
        for r in range(400):                            # a 60 a second menu: a 300-run window
            f.feed(sb.ls_up(r, 0, 0, 2, v2=True, lead=3 if r == 150 else 9))
        self.assertEqual(f.holds.spare(f.rate), (3, 99))
        f.rate = 30.0                                   # the event: the last 5 s are the last 150 runs
        self.assertEqual(f.holds.spare(f.rate), (9, 399 - 150))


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
            self.assertTrue(l.ls.boot.go(BM), l.name)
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
            self.assertEqual(l.rooms.screen._room_tail()[-1], sb.DM_EDGE, l.name)        # what its Saturn's ROOM reads
        self.assertEqual(self.get(ws[0])["room"]["delay_mode"], "edge")
        ls[1].line.said_bps = 28800                   # B's modem alone is on a faster serial line
        self.start(ls, ws)
        up = [l.ls.per_player.path_delay.up_s for l in ls]
        self.assertEqual((up[1] * 2, up[2]), (up[0], up[0]))
        for l in ls:
            self.assertIsNotNone(l.ls.edge, l.name)
            self.assertTrue(l.ls.edge_v2, l.name)
            self.assertEqual(l.ls.per_player.path_delay.window, sb.EDGE_V2["edge_window"], l.name)
            self.assertIsNotNone(l.ls.per_player.own, l.name)
            l.ls.per_player.own = None                                                # the schedule's delay alone, below
        self.assertEqual(a.ls.per_player.seat_delays.v2, sb.EDGE_V2)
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
            l.ls.per_player.own = None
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
            self.assertEqual(l.ls.per_player.path_delay.window, sb.EDGE_WINDOW_S, l.name)
        self.assertIsNone(ls[0].ls.per_player.seat_delays.v2)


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
        self.assertEqual((a.ls.host_delay.mode(), a.ls.relay.delay + a.ls.relay.shift), (sb.DM_FIXED, 10))
        self.assertEqual(self.do(wa, op="delay", mode="breaks")[0], 200)     # the room's mode again: it plays
        self.assertEqual(a.ls.host_delay.mode(), sb.DM_BREAKS)
        self.assertEqual(a.rooms.set_delay_mode(sb.DM_EDGE), (0, sb.DM_EDGE))    # a Saturn's ROOM_DO: as the page's
        self.runs(20)
        self.assertEqual((a.rooms.room().dmode, a.ls.host_delay.mode()), (sb.DM_EDGE, sb.DM_BREAKS))
        self.assertIsNone(a.ls.edge)
        self.same(ls, 2)


if __name__ == "__main__":
    unittest.main()
