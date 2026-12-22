#!/usr/bin/env python3
"""A session's step rate, second by second, replayed as its Saturn's own packets into a real LsFeed under the host's
own _adapt_delay. A trace is a text file, a second a line: runs/s, share of runs waited on (0-1, may be left out),
seconds of pause before it (likewise); # starts a comment.
/usr/bin/python3 delay_trace.py [--helper sbhelper.py] [--delay 6] [--net 0.10] trace.txt"""

import argparse
import collections
import heapq
import importlib.util
import os
import random
import types

HERE = os.path.dirname(os.path.abspath(__file__))


def load_helper(path):
    spec = importlib.util.spec_from_file_location("sbhelper_traced", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def read_trace(path):
    rows = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            v = [float(x) for x in line.split("#")[0].replace(",", " ").split()]
            if v:
                rows.append(tuple(v + [0.0] * (3 - len(v))))
    return rows


class Console:
    """One Saturn at the end of a modem (MODEM s there and back), the host net s away and back (and up to JITTER more).
    It waits for a bundle that is late on that path, and on a share of its runs for another console's late pad."""
    MODEM, JITTER = 0.100, 0.020

    def __init__(self, sb, delay=6, net=0.100, seed=1):
        self.sb, self.t, self.net, self.rnd = sb, 1000.0, net, random.Random(seed)
        ls = self.ls = sb.Lockstep.__new__(sb.Lockstep)
        clock = lambda: self.t
        ls.L, ls.sid, ls.delay, ls.src = types.SimpleNamespace(clock=clock), 1, delay, 0
        ls.srcs, ls.seats = ["A", "B"], 2
        r = self.r = ls.relay = sb.LsRelay(2, delay, clock)
        r.consoles, r.lined_up = {0, 1}, True
        ls.links_of, ls.asked, ls.lowered, ls.rcfg, ls.cfg = {}, {}, None, None, None
        ls.lower_after, ls.backoff = 0.0, sb.LS_LOWER_BACKOFF_S[0]
        ls.dmode, ls.fixed, ls.t_first, ls.game_fixed, ls.game_capped = sb.DM_ADAPTIVE, None, self.t, None, False
        ls.stats, ls.stall_hist, ls.paced, ls.need_hist, ls.last_hist = {}, {}, None, {}, {}
        f = self.f = ls.feed = sb.LsFeed(0, 2, delay, clock, 2)
        f.queue = sb.LS_QUEUE2
        self.run, self.frame, self.waits, self.share, self.lates = 0, 0, 0, 0.0, set()
        self.events, self.eseq = [], 0
        self.seconds = []               # each trace second: (t, runs/s played, rate held, delay, waits so far)
        self.changes = []               # (t, delay before, after, rate held)
        self.rates = []                 # (t, rate held before, after)
        self.last_add = 0.0
        for _ in range(delay):
            self._bundle(None)

    def delay(self):
        return self.r.delay + self.r.shift

    def driven(self):
        """The delay changes a change of step rate made."""
        at = set(t for t, _, _ in self.rates)
        return [c for c in self.changes if c[0] in at]

    def _at(self, t, frame, pframe):
        self.eseq += 1
        self.last_add = max(self.last_add, t)
        heapq.heappush(self.events, (self.last_add, self.eseq, frame, pframe, t))

    def _bundle(self, pad):
        f, self.frame = self.frame, self.frame + 1
        back = self.net + self.rnd.random() * self.JITTER if pad is not None else 0.0
        if pad is not None and self.rnd.random() < self.share:
            self.lates.add(f)           # another console's pad for it comes late: it is held until that run
        self._at(self.t + back, f, None if pad is None else pad + self.f.delay)

    def _host(self, pad):
        """The host has this pad: the delay may move, then the bundles that play it are made."""
        r, before = self.r, self.delay()
        r.next, r.pnext = self.frame, max(self.frame - before, 0) + r.delay
        self.ls.links_of = {1: self.f.link()}
        self.ls._adapt_delay()
        n, cut = r.repeat, r.lower
        r.shift, r.repeat, r.lower = r.shift + n - cut, 0, 0
        if n or cut:
            r.changed = r.next
            self.changes.append((self.t, before, self.delay(), self.f.rate))
        while self.frame < pad + self.delay():
            self._bundle(pad)
        if self.frame == pad + self.delay():
            self._bundle(pad)

    def _until(self, t):
        """The helper's side up to t: bundles come in and go out within its FIFO window."""
        while self.t < t:
            nxt = min(t, self.t + 0.004)
            while self.events and self.events[0][0] <= nxt and self.events[0][2] not in self.lates:
                at, _, frame, pframe, due = heapq.heappop(self.events)
                self.t = max(self.t, at)
                self.f.add(frame, bytes(4), pframe, max(0.0, self.t - due))
            self.t = nxt
            self.f.out()

    def _here(self, run):
        at = self.f.sent_at.get(run)
        return at is not None and at + self.MODEM <= self.t + 1e-9

    def _up(self, info=0, lead=None):
        sb = self.sb
        lead = sb.LS_LEAD_NONE if lead is None else min(lead, 30)
        self.f.feed(sb.ls_up(self.run, 0, info, 2, v2=True, lead=lead | sb.LS_LEAD_EVERY))

    def step(self, rate):
        """One run: its pad up, its wait if its bundle is not here, then 1 / rate s of the game."""
        n = self.run
        held = sum(self._here(k) for k in range(n, n + 32))
        was = self.f.rate
        self._up(lead=held)
        if self.f.rate != was:
            self.rates.append((self.t, was, self.f.rate))
        self._host(n)
        if not held:
            self.waits += 1
            self.f.aux["stalls"] += 1
            self._up(self.sb.LS_STALL, 0)
            give_up = self.t + 5.0
            while not self._here(n) and self.t < give_up:
                self._until(self.t + 0.002)
            self._up()
        end = self.t + 1.0 / rate
        if n + 1 in self.lates:         # it is here 10 to 40 ms after that run begins
            self._until(max(self.t, end + self.rnd.uniform(0.010, 0.040) - self.MODEM))
            self.lates.discard(n + 1)
        self._until(end)
        self.run += 1

    def play(self, rows):
        """rows: (runs/s, share of runs waited on, seconds of pause before it), a second each (on one clock: a run over a
        second's end is the next one's)."""
        end = self.t
        for row in rows:
            rate, self.share, pause = (tuple(row) + (0.0, 0.0))[:3]
            if pause:
                self._until(self.t + pause)
            end += pause + 1.0
            while self.t < end - 1e-9:
                self.step(rate)
            self.seconds.append((self.t, rate, self.f.rate, self.delay(), self.waits))
        return self


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("trace")
    p.add_argument("--helper", default=os.path.join(os.path.dirname(HERE), "sbhelper.py"))
    p.add_argument("--delay", type=int, default=6)
    p.add_argument("--net", type=float, default=0.100)
    a = p.parse_args()
    c = Console(load_helper(a.helper), a.delay, a.net).play(read_trace(a.trace))
    for k, (_, rate, held, delay, waits) in enumerate(c.seconds):
        print("%4d s  %5.1f runs/s  held %5.1f  delay %2d  waits %d" % (k + 1, rate, held, delay, waits))
    print("%d delay changes, %d of them by a change of step rate (%d of those), %d of %d runs waited" %
          (len(c.changes), len(c.driven()), len(c.rates), c.waits, c.run))


if __name__ == "__main__":
    main()
