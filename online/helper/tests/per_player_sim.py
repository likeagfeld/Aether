#!/usr/bin/env python3
"""Per player (or, adaptive=True, Adaptive) over whole games, in one process and simulated time: each console a hook that steps, waits, taps and
loads, each on its own modem line, each with a real helper session (Lockstep, LsFeed, EdgeSession); helper datagrams
take their time, and some are lost. test_per_player.py asserts on it; run alone it prints the table:

  SBHELPER_UNDER_TEST=OTHER/sbhelper.py /usr/bin/python3 per_player_sim.py [--adaptive] [CASE ...]"""

import collections
import heapq
import random
import struct
import sys
import types

import test_e2e

sb = test_e2e.sb
A = 0x0400                      # a pad's A (R L D U St A C B first)
UP_S = 1 / 1440.0               # a byte on a 14400 line


def wh(menu=20, event=60, loads=(4.7, 3.0, 6.0), rate=30.0):
    """Winter Heat's shape: a menu at 60 runs/s, a load, an event at 30, a load, results at 60, a load, an event."""
    return [("run", int(menu * 60), 60.0), ("load", loads[0]), ("run", int(event * rate), rate), ("load", loads[1]),
            ("run", 600, 60.0), ("load", loads[2]), ("run", int(event * rate), rate)]


def pieces():
    """A long menu, a load in three pieces with a few slow runs between them (few samples in 20 s), an event."""
    return [("run", 4800, 60.0), ("load", 6.0), ("run", 40, 20.0), ("load", 6.0), ("run", 60, 15.0), ("load", 3.0),
            ("run", 900, 30.0)]


def between(mean, spread, secs=90, seed=1, dips=0.0):
    """A game at a steady speed no screen has: each second its own runs/s about the mean, some (dips) at half of it."""
    rng, out = random.Random(seed), []
    for _ in range(secs):
        v = max(12.0, rng.gauss(mean, spread) * (0.5 if rng.random() < dips else 1.0))
        out.append(("run", int(round(v)), v))
    return out


class Console:
    """One console: run r sends its pad, then plays bundle r, waiting for it. In a load it neither sends nor reads."""

    def __init__(self, sim, s, line, fast, pads, apart):
        self.sim, self.s, self.line, self.fast, self.pads, self.apart = sim, s, line, fast, pads, apart
        self.hook, self.inbox = sb.LsDownParser(sim.seats, sim.width), []
        self.run, self.due, self.held = 0, sim.t0, 31
        self.waiting = None             # since when it waits for bundle `run`
        self.up_free = self.down_free = 0.0     # a line's bytes go out one after another ...
        self.up_in = self.down_in = 0.0         # ... and come in that way
        self.waits, self.waited, self.stepped, self.played = [], 0.0, [], []
        self.load_until, self.loads = 0.0, []
        marks, r = [], 0
        for seg in sim.shape:
            if seg[0] == "load":
                self.loads.append((r, seg[1]))
            else:
                marks.append((r, seg[2]))
                r += seg[1]
        self.marks, self.end = marks, r

    def rate(self, r):
        return [x for a, x in self.marks if a <= r][-1] * self.fast

    def send(self, info, pad=None):
        lead = (31 if self.held > 30 else self.held) | sb.LS_LEAD_EVERY
        data = sb.ls_up(self.run, self.pads(self.run) if pad is None else pad, info, self.sim.width, lead=lead)
        self.held = 31
        t = self.up_free = max(self.up_free, self.sim.t) + len(data) * UP_S
        self.up_in = max(self.up_in, t + self.line(self.sim.t))
        self.sim.at(self.up_in, self.sim.up, self.s, data)

    def tick(self, t):
        if t < self.load_until or self.run >= self.end:
            return
        for d in self.inbox:
            self.played += [row for _, row in self.hook.feed(d)]
        self.inbox.clear()
        if self.waiting is None:
            if t < self.due:
                return
            if self.loads and self.loads[0][0] <= self.run:
                self.load_until = t + self.loads.pop(0)[1] + self.apart
                self.due = self.load_until
                self.sim.loads.append((self.s, t, self.load_until))
                return
            self.held = max(0, min(self.hook.next - self.run, 30)) or 31
            half = sb.LS_TURN_HALF * (self.rate(self.run) < 40) if self.sim.says and self.run % 4 == 2 else 0
            self.send(sb.LS_VALID | (half if self.run % 4 else self.run // 4 & 0x3F))
            if self.hook.next <= self.run:
                self.waiting = self.say = t
                self.send(sb.LS_STALL | sb.LS_CAP_TURN * self.sim.says)
                return
        elif self.hook.next <= self.run:
            if t - self.say >= 0.5:
                self.say = t
                self.send(sb.LS_STALL | sb.LS_CAP_TURN * self.sim.says)
            return
        else:
            self.waits.append((self.waiting, t - self.waiting, self.run))
            self.waited += t - self.waiting
            self.waiting, self.due = None, t
            self.send(0)
        self.stepped.append(t)
        self.due = max(self.due, t - 0.02) + 1.0 / self.rate(self.run)
        self.run += 1


class Sim:
    def __init__(self, n=2, shape=None, line=0.055, loss=0.0, net=0.020, fast=(), pads=None, apart=(0.0, 0.3, 0.6, 0.9),
                 seed=1, delay=6, jitter=0.012, hook=None, adaptive=False,
                 says=False, watch=0, far=None, cut=None, old=(), game=1, width=2):
        self.game, self.width = game, width
        self.adaptive, self.says = adaptive, says       # says: the hook tells its game's step rate (LS_CAP_TURN)
        self.cut = cut or (lambda t, a, b: False)       # is the link between helpers a and b broken at t?
        self.old = old                  # helpers that take no passed-on pads
        self.seats, self.far = n - watch, far or {}     # the last `watch` watch; far: a helper's own way out, s more
        self.n, self.shape, self.t, self.t0 = n, shape or wh(), 1000.0, 1000.5
        self.loss, self.net, self.rng = loss, net, random.Random(seed)
        self.rng2 = random.Random(seed + 1000003)
        self.pframe = {}                # Adaptive: frame -> the pad frame it plays (the relay forgets old ones)
        self.q, self.k, self.loads, self.delays, self.asks = [], 0, [], [], []
        one = line if callable(line) else lambda t, s: line
        jit = [random.Random(seed * 100 + s) for s in range(n)]

        def modem(s):
            return lambda t: one(t, s) + jit[s].random() * jitter
        pads = pads or (lambda s: lambda r: A if (r + 7 * s) % 90 < 4 else 0)
        self.cons = [Console(self, s, modem(s), fast[s] if s < len(fast) else 1.0, pads(s), apart[s]) for s in range(n)]
        self.ls = [self._helper(s, delay) for s in range(n)]
        self.hook = hook                # hook(sim, t): a test's own hand, each tick

    def at(self, t, fn, *x):
        self.k += 1
        heapq.heappush(self.q, (t, self.k, fn, x))

    def _helper(self, s, delay):
        hids = [bytes([i + 1]) * 8 for i in range(self.n)]
        L = types.SimpleNamespace(clock=lambda: self.t, hid=hids[s], my_save=None, lag_probe=None, line=sb.SaturnLine(),
                                  active_player=True, edge_paths={}, sync="edge", silence_log=False, debug_remote=False, local={},
                                  view=types.SimpleNamespace(title_for=lambda g: "WINTER HEAT"),
                                  household=types.SimpleNamespace(paths=lambda: ""), want=0, save_t=0.0)
        L.rooms = types.SimpleNamespace(room=lambda: None, name_of=lambda h: "P%d" % h[0], game_news=lambda *a: None)
        L.set_local = lambda **k: None
        L.peers = {h: types.SimpleNamespace(hid=h, sess=True, name="P%d" % h[0], state="linked", members=None,
                                            xflags=0 if h[0] - 1 in self.old else sb.X_VIA, label=lambda h=h: "P%d" % h[0],
                                            rtt_samples=collections.deque())
                   for h in hids if h != hids[s]}
        last = {}                       # a second copy's luck is its own: it moves no other datagram's

        def send(dtype, body, p):
            key = self.t, dtype, bytes(body)
            rng, last[p.hid] = self.rng2 if last.get(p.hid) == key else self.rng, key
            if rng.random() >= self.loss:
                self.at(self.t + self.net + self.far.get(s, 0) + self.far.get(p.hid[0] - 1, 0) + rng.random() * 0.004, self.dgram, p.hid[0] - 1, s, dtype, bytes(body))
        L._send = send
        ls = sb.Lockstep(L)
        ls.rcfg = dict(sid=77, dmode=sb.DM_ADAPTIVE if self.adaptive else sb.DM_EDGE, plays=hids[:self.seats], watchers=hids[self.seats:], game=self.game, lshost=hids[0], pad=self.width, delay=delay, t=0)
        ls._begin(77, self.game, self.seats, delay, s, hids[0], self.width, hids, edge=not self.adaptive,
                  nsrc=None if self.adaptive else self.n)
        if s == 0:
            ls.recv = {h: i for i, h in enumerate(hids) if i}
        ls.boot.pending, ls.active = None, True
        ls.feed.trips.fast = True
        ls.deliver = lambda data, c=self.cons[s]: self.down(c, bytes(data))
        return ls

    def down(self, c, data):
        t = c.down_free = max(c.down_free, self.t) + len(data) * UP_S
        c.down_in = max(c.down_in, t + c.line(self.t))
        self.at(c.down_in, c.inbox.append, data)
        return True

    def up(self, s, data):
        self.ls[s].from_saturn(data)
        self.woken(s)

    def woken(self, s):
        """The rest of the main loop's pass a packet woke: links.tick() follows every handler."""
        if self.ls[s].edge is not None:
            self.ls[s].per_player.tick(self.t)
        elif self.adaptive:
            self.ls[s].bundles.flush()

    def dgram(self, to, frm, dtype, body):
        ls = self.ls[to]
        if self.cut(self.t, *sorted((to, frm))):
            return
        if dtype in (sb.D_LS_EDGE, sb.D_LS_IN, sb.D_LS_BUNDLE):
            ls.on_datagram(dtype, ls.L.peers[bytes([frm + 1]) * 8], body)
            self.woken(to)

    def tick(self):
        for s, ls in enumerate(self.ls):
            if not self.adaptive:
                ls.per_player.tick(self.t)
            elif s:                     # Lockstep.tick's timers
                if self.t >= ls.next_send:
                    ls.seat_pads.send()
            else:
                if self.t >= ls.next_send:
                    ls.next_send = self.t + sb.LS_RESEND_S
                    for hid in ls.recv:
                        ls.bundles.send(hid, ls.bundles.have.get(hid, 0))
                ls.host_delay.adapt()
                ls.bundles.emit()
            ls.pump()
        if self.hook:
            self.hook(self, self.t)
        h = self.ls[0]
        if self.adaptive:
            self.pframe.update((f, p) for f, p in list(h.relay.pframes.items())[-32:] if p is not None)
        d = [h.relay.delay_now()] * self.n if self.adaptive else \
            [h.edge.last_delay(s) if hasattr(h.edge, "last_delay") else h.edge.delay_at(h.edge.horizon, s)
             for s in range(self.n)]            # as decided: a drop lands one run at a time
        if not self.delays or self.delays[-1][1] != d:
            self.delays.append((self.t, d))
        self.at(self.t + 0.01, self.tick)

    def lost(self, a, b):
        """Nothing for LOSS_S on the link between two helpers: neither names the other any more."""
        return all(self.cut(self.t - x, a, b) for x in range(int(sb.LOSS_S) + 1))

    def echo(self):
        for s, ls in enumerate(self.ls):        # INFO's round trip, one a second
            for p in ls.L.peers.values():
                p.members = {bytes([i + 1]) * 8 for i in range(self.n)
                             if i != p.hid[0] - 1 and not self.lost(*sorted((i, p.hid[0] - 1)))}
                if self.cut(self.t, *sorted((s, p.hid[0] - 1))):
                    continue
                far = self.far.get(s, 0) + self.far.get(p.hid[0] - 1, 0)
                p.rtt_samples.append((self.t, 2 * (self.net + far) + self.rng.random() * 0.008))
        self.at(self.t + 1.0, self.echo)

    def step(self):
        for c in self.cons:
            c.tick(self.t)
        self.at(self.t + 1 / 240.0, self.step)

    def play(self, limit=400.0):
        self.at(self.t, self.step)
        self.at(self.t, self.tick)
        self.at(self.t, self.echo)
        while self.q and any(c.run < c.end for c in self.cons) and self.t < self.t0 + limit:
            self.t, _, fn, x = heapq.heappop(self.q)
            fn(*x)
        return self

    # -- what came of it
    def busiest(self, s, secs=30.0, after=15.0):
        """The most changes of seat s's delay in any secs, past the first `after`."""
        t = [b[0] for a, b in zip(self.delays, self.delays[1:]) if a[1][s] != b[1][s] and b[0] > self.t0 + after]
        return max([sum(1 for x in t if a <= x < a + secs) for a in t] or [0])

    def same(self):
        k = min(len(c.played) for c in self.cons)
        return k, all(c.played[:k] == self.cons[0].played[:k] for c in self.cons)

    def delay_of(self, s, frame):
        """Seat s's delay at a frame, in runs and as time on its own console."""
        c, h = self.cons[s], self.ls[0]
        r = self.pframe.get(frame, 0) - h.delay if self.adaptive else h.edge.sample(frame, s)
        return frame - r, c.stepped[frame] - c.stepped[r] if r >= 0 else None

    def parts(self):
        """[(first run, last run, runs/s)] of the shape."""
        c = self.cons[0]
        return [(a, (c.marks[i + 1][0] if i + 1 < len(c.marks) else c.end) - 1, x) for i, (a, x) in enumerate(c.marks)]

    def table(self):
        """Per part and seat: the mean and most delay (ms), its waits past the part's first second, the time to settle."""
        out = []
        for a, b, rate in self.parts():
            for s, c in enumerate(self.cons):
                b1 = min(b, len(c.stepped) - 1)
                x = [(c.stepped[f], d, 1000 * t) for f in range(a + 40, b1, 3) for d, t in [self.delay_of(s, f)]
                     if t is not None]
                if len(x) < 20:         # a piece between two loads
                    continue
                last = sorted(d for _, d, _ in x[-20:])[10]
                off = [t for t, d, _ in x if abs(d - last) > 1]
                w = [q for q in c.waits if a <= q[2] <= b and q[0] > c.stepped[a] + 1.0]
                out.append(dict(part="%d-%d at %.0f/s" % (a, b, rate), seat=s + 1, mean=sum(q[2] for q in x) / len(x),
                                most=max(q[2] for q in x), end=last, waits=len(w), waited=sum(q[1] for q in w),
                                settle=(off[-1] - x[0][0]) if off else 0.0))
        return out


def worse_after_load(sim_line=0.055, bad=0.130, at_run_time=None):
    """A line whose one-way time goes to `bad` for good 1 s into the second load."""
    return lambda t, s: bad if s == 1 and t >= at_run_time else sim_line


CASES = collections.OrderedDict([
    ("30 ms, 2", dict(line=0.030)), ("55 ms, 2", dict(line=0.055)), ("90 ms, 2", dict(line=0.090)),
    ("30 ms, 4", dict(line=0.030, n=4)), ("55 ms, 4", dict(line=0.055, n=4)), ("90 ms, 4", dict(line=0.090, n=4)),
    ("55 ms, seat 2's line 130 ms from the 1st load on", dict(line=worse_after_load(at_run_time=1023.0))),
    ("55 ms, 2% lost", dict(loss=0.02)),
    ("55 ms, a load in pieces", dict(shape=pieces())),
    ("55 ms, seat 2 runs 2% fast", dict(fast=(1.0, 1.02))),
])


def main(names):
    adaptive = "--adaptive" in names
    names = [x for x in names if x != "--adaptive"]
    for name, kw in CASES.items():
        if names and not any(x in name for x in names):
            continue
        s = Sim(adaptive=adaptive, **kw).play()
        k, ok = s.same()
        print("%s: %d frames, %s; waits %s" % (name, k, "the same on every console" if ok else "SPLIT", ", ".join(
            "%d (%.1f s)" % (len(c.waits), c.waited) for c in s.cons)))
        for r in s.table():
            print("   %-22s seat %d: delay %3.0f ms, most %3.0f, ends at %2d runs; settled in %4.1f s; waits %d, %.2f s" % (
                r["part"], r["seat"], r["mean"], r["most"], r["end"], r["settle"], r["waits"], r["waited"]))
        sys.stdout.flush()


if __name__ == "__main__":
    main(sys.argv[1:])
