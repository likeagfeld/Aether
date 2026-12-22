#!/usr/bin/env python3
"""The room's Per player delay (edge v2, no stall raise) and the host's live method switch from its page.
/usr/bin/python3 -m unittest -v test_delay_live"""

import json
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import delay_trace  # noqa: E402
import test_web  # noqa: E402
import trace_92fc9ed5  # noqa: E402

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


class Session:
    """Two consoles on one steady path (pad in to bundle back: PATH s each) under the host's own _adapt_delay and each
    seat's own LsFeed rate and ask. Run n steps a run's time after the last, or when its bundle is back (a wait)."""
    PATH = 0.150

    def __init__(self, delay=6):
        self.t = 1000.0
        clock = lambda: self.t
        ls = sb.Lockstep.__new__(sb.Lockstep)
        ls.L, ls.sid, ls.delay, ls.src, ls.srcs, ls.seats = types.SimpleNamespace(clock=clock), 1, delay, 0, ["A", "B"], 2
        ls.relay = sb.LsRelay(2, delay, clock)
        ls.relay.consoles = {0, 1}
        ls.relay.lined_up = True
        ls.links_of, ls.asked, ls.lowered = {}, {}, None
        ls.lower_after, ls.backoff = 0.0, sb.LS_LOWER_BACKOFF_S[0]
        ls.rcfg, ls.cfg = None, None
        ls.dmode, ls.fixed, ls.t_first = sb.DM_ADAPTIVE, None, self.t
        ls.game_fixed, ls.game_capped = None, False
        ls.stats, ls.stall_hist, ls.paced, ls.need_hist, ls.last_hist = {}, {}, None, {}, {}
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
                    f.rate_slow, f.ask, f.waits, f.wait_run = True, self.PATH, f.waits + 1, n
                    f.need = f.need or 1                # (the host counts the ask's time, not this)
                else:
                    f._lead(n, min(held, 30), self.t, True)
                if self.t - f.fps_mark[0] >= 1.0:       # as LsFeed.feed does on each run
                    f.fps, f.fps_mark = (n - f.fps_mark[1]) / (self.t - f.fps_mark[0]), (self.t, n)
                    f._rate_in()
            r.next = r.pnext = n + 1
            self.ls.links_of = {1: self.feeds[1].link()}
            self.ls._adapt_delay()
            if r.repeat or r.lower:                     # every console makes the change at this frame
                r.shift, r.repeat, r.lower, r.changed = r.shift + r.repeat - r.lower, 0, 0, r.next
            self.log.append((self.t, rate, self.delay(), self.delay() / float(rate)))

    def since(self, t0, t1=None):
        return [x for x in self.log if t0 <= x[0] and (t1 is None or x[0] < t1)]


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
        self.assertEqual((ls._need(lk), ls._need(lk, False)), (6, 5))     # (134 + 50) ms and 134 ms at 30 a second
        ls.feed.rate = 60.0
        self.assertEqual((ls._need(lk), ls._need(lk, False)), (12, 9))
        ls.feed.rate = 20.0
        self.assertEqual((ls._need(lk), ls._need(lk, False)), (4, 3))
        self.assertEqual(ls._need(self.link(12, 1)), 12)                  # no time: its count

    def test_onto_a_faster_screen_the_delay_is_no_more_than_the_asks_there(self):
        ls, r = self.host(30.0, 11)                     # 11 runs: raised while the 60 a second screen still read 30
        ls.src = None
        ls.links_of = {0: dict(self.link(12, 1), ask=0.134), 1: dict(self.link(12, 1), ask=0.120)}
        ls._adapt_delay()
        ls.feed.rate = 60.0
        ls._adapt_delay()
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
        ls.delay_time = (20.0, 6, 0.3)
        ls.links_of = {0: self.link(6, 1, held=5, held_from=100), 1: self.link(6, 1, held=5, held_from=100)}
        r.next = r.pnext = sb.ls_runs(sb.LS_FLOOR_S, 20.0) - 1
        ls._adapt_delay()
        self.assertEqual(r.delay_now(), 6)              # 30 s since the waits the asks were measured on: not yet
        r.next = r.pnext = sb.ls_runs(sb.LS_FLOOR_S, 20.0) + sb.ls_runs(sb.LS_LOWER_S, 20.0) + 1
        self.assertLess(r.next, sb.LS_FLOOR_RUNS)       # 35 s at 20 a second, not the 90 s that 1,800 runs are
        ls._adapt_delay()
        self.assertEqual(r.delay_now(), 6 - (5 - 1 - sb.LS_LOWER_SPARE))

    def test_a_frozen_fixed_delay_keeps_its_time_and_a_typed_fixed_n_its_runs(self):
        ls, r = self.host(60.0, 12)
        ls.src = None
        ls.delay_mode = lambda: sb.DM_FIXED
        ls.dmode, ls.fixed = sb.DM_FIXED, 12
        ls.links_of = {0: self.link(), 1: self.link()}
        ls._adapt_delay()
        ls.feed.rate = 30.0
        ls._adapt_delay()
        self.assertEqual((r.delay_now(), ls.fixed), (6, 6))
        ls.feed.rate = 60.0
        ls._adapt_delay()
        self.assertEqual((r.delay_now(), ls.fixed), (12, 12))
        ls.live = dict(mode=sb.DM_FIXED, n=7)           # the host typed 7 frames: 7 at any rate
        ls._adapt_delay()
        ls.feed.rate = 30.0
        ls._adapt_delay()
        self.assertEqual(r.delay_now(), 7)
        ls.live = dict(mode=sb.DM_ADAPTIVE, n=None)     # Adaptive again: 7 runs at 30 a second are its time
        ls.delay_mode = lambda: sb.DM_ADAPTIVE
        ls._adapt_delay()
        ls.feed.rate = 60.0
        ls._adapt_delay()
        self.assertEqual(r.delay_now(), 14)


class Fed:
    """A real LsFeed fed its Saturn's own packets on a clock, under the host's own _adapt_delay (both consoles' links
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
            self.ls.links_of = {1: self.f.link()}
            self.ls._adapt_delay()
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
        self.assertEqual((set(g.delays), g.f.rate, g.f.spare()[0]), ({6}, 60.0, 2))
        g.pause(3.0)                                    # a second later, a real pause: no run for 3 s
        g.play(60, 100)
        self.assertLess(min(g.fps[600:]), 20.0)         # the second across the pause did read slow (raw runs/s)
        self.assertEqual(set(g.rates), {60.0})
        self.assertEqual(g.f.spare()[0], 2)             # run 540 is 2.7 s of runs ago: still inside the 5 s
        self.assertEqual(set(g.delays), {6})            # (at the raw rate: 6 -> 2 here, on 1.25 s of runs)

    def test_a_second_that_held_a_wait_does_not_lower_the_rate(self):
        g = Fed(6)
        g.play(60, 300, 2)
        for k in range(3):                              # three seconds at 40 runs a second, each with a wait in it
            g.f.feed(sb.ls_up(g.run - 1, 0, sb.LS_STALL, 2, v2=True, lead=2))
            g.play(40, 40, 2)
        self.assertEqual(set(g.rates), {60.0})


def clumped(rates, seed):
    """Rows for delay_trace: waits come in clumps, 30% of runs over all, so some seconds have none."""
    rnd, waits, w = random.Random(seed), [], 0.0
    while len(waits) < len(rates):
        w = 0.0 if w else 0.75
        waits += [w] * (rnd.randint(1, 3) if w else rnd.randint(2, 4))
    return list(zip(rates, waits))


def drift(seed, secs=250):
    """15 to 20 runs a second by scene: each holds 3 to 12 s, its seconds within 0.7 of it."""
    rnd, out = random.Random(seed), []
    while len(out) < secs:
        v = rnd.uniform(15, 20)
        out += [min(max(v + rnd.uniform(-0.7, 0.7), 15.0), 20.0) for _ in range(rnd.randint(3, 12))]
    return out[:secs]


class Drift(unittest.TestCase):
    """A game whose step rate drifts with its scenes: real packets into LsFeed, the host's own delay (delay_trace)."""

    def play(self, rows, seed=1, delay=6, net=0.100):
        return delay_trace.Console(sb, delay, net, seed).play(rows)

    def settled(self, rate, waits=0.0, secs=25):
        """At `rate` for a while, off the 60 a second a session starts at; the index of the next second."""
        return self.play([(rate, 0.0)] * 5 + [(rate, waits)] * (secs - 5))

    def moved(self, c, rows):
        """(seconds from now to the first change of rate held, the rate) as these rows play, or None."""
        t, n = c.t, len(c.rates)
        c.play(rows)
        return None if len(c.rates) == n else (c.rates[n][0] - t, c.rates[n][2])

    def test_a_drift_between_15_and_20_with_waits_makes_few_delay_changes(self):
        for seed in range(4):
            for name, rows in (("clumps", clumped(drift(seed), seed)), ("spread", [(x, 0.3) for x in drift(seed)])):
                c = self.play(rows, seed)
                self.assertGreater(c.waits, 0.2 * c.run)
                self.assertLessEqual(len(c.changes), 5, (seed, name, c.changes))
                self.assertLessEqual(c.seconds[-1][2], 20.0, (seed, name))      # not left at the start's 60

    def test_a_slow_sine_and_a_random_walk_between_15_and_20(self):
        rnd, v, walk = random.Random(3), 17.5, []
        for _ in range(250):
            v = min(max(v + rnd.uniform(-0.8, 0.8), 15.0), 20.0)
            walk.append(v)
        sine = [17.5 + 2.5 * math.sin(2 * math.pi * k / 120.0) for k in range(250)]
        for name, rates, most in (("sine", sine, 7), ("walk", walk, 5)):
            c = self.play(clumped(rates, 5), 5)
            self.assertLessEqual(len(c.changes), most, (name, c.changes))
            for (t0, _, _), (t1, _, _) in zip(c.rates, c.rates[1:]):
                self.assertGreater(t1 - t0, 9.9, name)

    def test_60_to_30_to_17_to_60_is_followed_in_about_two_seconds(self):
        for waits in (0.0, 0.05):
            c = self.play([(60, waits)] * 15)
            for rate, w in ((30, 0.0), (17, 0.0), (60, waits)):
                t, to = self.moved(c, [(rate, w)] * 15)
                self.assertLessEqual(t, 3.4, rate)
                self.assertAlmostEqual(to, rate, delta=0.01)

    def test_a_lasting_small_change_is_followed_in_10_to_12_s_to_its_mean_either_way_waits_or_not(self):
        for a, b in ((20, 15), (15, 20), (17, 21.5), (30, 24)):
            for waits, most in ((0.0, 12.3), (0.3, 12.3), (0.6, 20.0)):
                c = self.settled(a, waits)
                self.assertAlmostEqual(c.f.rate, a, delta=0.35)
                t, to = self.moved(c, [(b, waits)] * 20)
                self.assertTrue(9.5 < t < most, (a, b, waits, t))
                self.assertAlmostEqual(to, b, delta=0.4, msg=str((a, b, waits)))

    def test_a_small_change_that_goes_back_within_10_s_moves_nothing(self):
        c = self.settled(20)
        self.assertIsNone(self.moved(c, ([(15.5, 0.2)] * 8 + [(19.5, 0.2)] * 2) * 6))

    def test_a_rate_at_each_boundary(self):
        near, big = 1 - sb.LS_RATE_NEAR, sb.LS_RATE_BIG
        for a, b, took in ((20, 20 * near + 0.05, None), (20, 20 * near - 0.05, 10), (15, 15 / near - 0.05, None),
                           (15, 15 / near + 0.05, 10), (15, 15 * big - 0.05, 10), (15, 15 * big + 0.05, 2),
                           (26.5, 26.5 / big + 0.05, 10), (26.5, 26.5 / big - 0.05, 2), (20, 14.0, 10)):
            c = self.settled(a)
            self.assertAlmostEqual(c.f.rate, a, delta=0.01)
            got = self.moved(c, [(b, 0.0)] * 14)
            if took is None:
                self.assertIsNone(got, (a, b))
            else:
                self.assertTrue((1.0 if took == 2 else 9.5) < got[0] < took + 2.3, (a, b, got))
        for b in (20 * near, 15 / near, 15 * big, 20 * (1 + sb.LS_RATE_SNAP), 20 * (1 - sb.LS_RATE_SNAP)):
            c = self.play(clumped([b] * 250, 2))        # sitting on one, waits or not
            self.assertLessEqual(len(c.rates), 2, (b, c.rates))
            self.assertLessEqual(len(c.changes), 5, (b, c.changes))

    def test_pauses_and_waits_never_lower_the_rate_however_long_they_go_on(self):
        c = self.play([(60, 0.0)] * 5)
        c.play([(60, 0.1, 0.3), (60, 0.0, 1.5), (60, 0.4), (60, 0.0, 3.0)] * 10)
        self.assertEqual((c.rates, c.f.rate), ([], 60.0))
        c = self.play([(60, 0.0)] * 5 + [(60, 0.0, 0.5)] * 30)     # half a second lost in each: 40 a second read
        self.assertEqual((c.rates, c.f.rate), ([], 60.0))
        c = self.settled(20)
        c.play([(20, 0.5), (20, 0.2, 0.4)] * 15 + [(20, 1.0)] * 15)
        self.assertGreaterEqual(c.f.rate, 19.6)
        self.assertEqual(len(c.rates), 1)

    def test_a_60_screen_with_a_wait_every_second_still_gives_way_to_a_slower_game(self):
        c = self.play([(60, 0.0)] * 5)
        t, to = self.moved(c, [(17, 0.3)] * 20)
        self.assertLess(t, 13.0)
        self.assertAlmostEqual(to, 17, delta=1.5)

    def test_session_92fc9ed5(self):
        rows = trace_92fc9ed5.seconds()
        logged = [t for t, _, _ in trace_92fc9ed5.conversions()]
        self.assertEqual(len(logged), 13)
        for seed in range(6):
            c = self.play([(20, 0.0)] * 4, seed, 4, 0.030)
            t0, n = c.t, len(c.rates)
            c.play(rows)
            self.assertLessEqual(len(c.rates) - n, 5, (seed, c.rates))
            self.assertLessEqual(len(c.driven()), 4, (seed, c.changes))
            for t in (117.2, 185.9):    # 15:13:45 and 15:14:53: 4 -> 3 there, and put back by the waits after
                self.assertGreaterEqual(min(s[3] for s in c.seconds if t - 4 < s[0] - t0 < t + 12), 4, (seed, t))

    def test_an_ask_in_a_second_a_little_faster_is_sized_at_the_rate_held(self):
        t = [0.0]
        f = sb.LsFeed(0, 2, 6, lambda: t[0], 2)
        for held, fps, clean, up in ((15.0, 19.0, 0, 0.0), (15.0, 19.0, 12, 0.0), (20.0, 23.0, 12, 0.0),
                                     (20.0, 24.0, 0, 30.0), (30.0, 32.0, 0, 0.0), (30.0, 34.0, 0, 60.0), (30.0, 45.0, 0, 60.0),
                                     (17.0, 24.0, 12, 30.0), (60.0, 60.0, 0, 0.0)):
            f.rate, f.rate_seen, f.rate_off, f.fps, f.rate_slow = held, None, [], fps, True
            f.clean_runs, f.clean_s = clean, clean / fps
            f._rate_in()
            self.assertEqual((f.rate, f.rate_next), (held, up), (held, fps, clean))
        ls, r = self.host(15.0, 4, 4 / 15.0)            # ... and the host does not raise 4 to 5 for it (20 a second)
        ls.feed.fps, ls.feed.rate_next = 19.0, 0.0
        ls.links_of = {s: dict(DelayAsTime().link(4, 1), ask=0.190) for s in (0, 1)}
        ls._adapt_delay()
        self.assertEqual(r.delay_now(), 4)

    def host(self, rate, delay, secs):
        d = DelayAsTime()
        ls, r = d.host(rate, delay)
        ls.src, ls.delay_time = None, (rate, delay, secs)
        ls.links_of = {0: d.link(), 1: d.link()}
        return ls, r

    def test_a_change_of_rate_that_keeps_the_count_keeps_the_evidence_and_the_time(self):
        ls, r = self.host(20.0, 4, 0.2)
        r.next = 500
        hist = ls.need_hist = {0: sb.collections.deque([(450, 4, 3)]), 1: sb.collections.deque()}
        want = {s: list(h) for s, h in hist.items()}
        ls.lowered, r.changed = (480, 1), 480
        for rate in (17.0, 15.5, 19.0, 15.1, 18.0, 16.0) * 20:
            ls.feed.rate = rate
            ls._hold_time(30, [0, 1], ls.links_of)
            self.assertEqual((r.delay_now(), r.changed, ls.lowered), (4, 480, (480, 1)))
            self.assertEqual({s: list(h) for s, h in ls.need_hist.items()}, want)
        self.assertAlmostEqual(ls.delay_time[2], 0.2)
        ls.feed.rate = 60.0
        ls._hold_time(30, [0, 1], ls.links_of)          # 200 ms still, not 4 runs of the last rate
        self.assertEqual((r.delay_now(), ls.lowered, dict(ls.need_hist)), (12, None, {}))

    def test_the_least_delay_on_a_slow_screen_is_no_more_time_on_a_fast_one(self):
        ls, r = self.host(30.0, 2, 2 / 30.0)            # 67 ms: 2 runs at 30, and 2, the least, at 15
        for rate, n in ((15.0, 2), (30.0, 2), (15.0, 2), (60.0, 4)):
            ls.feed.rate = rate
            ls._hold_time(30, [0, 1], ls.links_of)
            self.assertEqual(r.delay_now(), n, rate)

    def test_a_trace_file_is_read_a_second_a_line(self):
        with tempfile.NamedTemporaryFile("w", suffix=".txt") as fh:
            fh.write("# runs/s waited pause\n17.2 0.31\n15,0,3\n\n20\n")
            fh.flush()
            self.assertEqual(delay_trace.read_trace(fh.name), [(17.2, 0.31, 0.0), (15.0, 0.0, 3.0), (20.0, 0.0, 0.0)])


class Carried(unittest.TestCase):
    """The loop window (LS_LOOP_S), LEAD's window as the rate is now, and a rate that is not 60, 30 or 20."""

    def test_a_17_runs_a_second_game_is_counted_at_17(self):
        g = Fed(6)
        g.play(17, 17 * 4, 2)
        self.assertAlmostEqual(g.f.rate, 17.0, places=3)
        lk = dict(g.f.link(), need=9, ask=0.240)
        self.assertEqual(g.ls._need(lk), 5)             # (240 + 50) ms at 17 a second; 6 at 20
        self.assertEqual(g.delays[-1], 2)               # the 100 ms start: 2 runs
        self.assertEqual(sb.ls_runs(sb.LS_FLOOR_S, g.ls._step_rate()), 510)

    def test_the_ask_is_a_quantile_of_the_last_10_s_of_loops_at_the_step_rate(self):
        t = [100.0]
        f = sb.LsFeed(0, 2, 6, lambda: t[0], 2)
        f.rate = 30.0
        for k in range(600):                            # 20 s of runs: a slow spell, then 10 s of a quick loop
            f.loops.append(0.5 if k < 600 - sb.ls_runs(sb.LS_LOOP_S, 30.0) else 0.05)
        f.sent_at[5], f.waiting = t[0], 5
        t[0] += 0.1
        f._waited(t[0])
        self.assertAlmostEqual(f.loop, 0.05 + f.rtt)

    def test_a_slower_screen_shortens_leads_window_at_once(self):
        t = [0.0]
        f = sb.LsFeed(0, 2, 6, lambda: t[0], 2)
        f.fps_mark = (1e9, 0)                           # no measured second moves the rate here
        for r in range(400):                            # a 60 a second menu: a 300-run window
            f.feed(sb.ls_up(r, 0, 0, 2, v2=True, lead=3 if r == 150 else 9))
        self.assertEqual(f.spare(), (3, 99))
        f.rate = 30.0                                   # the event: the last 5 s are the last 150 runs
        self.assertEqual(f.spare(), (9, 399 - 150))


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
