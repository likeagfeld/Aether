LP_KEYS = {"right": 0x80, "left": 0x40, "down": 0x20, "up": 0x10, "start": 0x08, "a": 0x04, "c": 0x02, "b": 0x01}
LP_PRESETS = {      # runs from lockstep's start: seat 1's way into the menu (RUN, or RUN:KEY; START by default), then the presses
    "wh": dict(start="60", first=400, n=200, gap=60, hold=3, keys="down/up", seats="1"),
    # Bomberman: START, GAME MODE, down to BATTLE GAME, A: the presses move BOMBER STADIUM's Which Mode? cursor
    "bomb": dict(start="1300/1500:a/1700:down/1730:a", first=2400, n=200, gap=60, hold=3, keys="down/up", seats="1"),
}


class LagProbe:
    """--lag-probe GAME[,key=value...]: a fixed scenario of presses at set runs (the same on every helper), each put in
    its seat's pad by that seat's helper, and each console's reaction run from its probe hook (LS_CAP_PROBE). Per press,
    R-F in runs on our console: "own" if our seat pressed, else "peer"."""

    def __init__(self, spec, width):
        game, _, rest = spec.partition(",")
        if game not in LP_PRESETS:
            raise ValueError("--lag-probe: one of %s" % ", ".join(sorted(LP_PRESETS)))
        o: Dict[str, Any] = dict(LP_PRESETS[game])
        for kv in filter(None, rest.split(",")):
            k, _, v = kv.partition("=")
            if k not in o:
                raise ValueError("--lag-probe: no setting %s (%s)" % (k, ", ".join(sorted(o))))
            o[k] = v if isinstance(o[k], str) else int(v)
        self.game, self.o, self.width = game, o, width
        shift = {2: 8, 4: 24}.get(width, 0)     # the keys are the pad's first byte
        keys = [LP_KEYS[k] << shift for k in o["keys"].split("/")]
        seats = [int(c) - 1 for c in o["seats"]]
        self.starts = [(int(r), LP_KEYS[k or "start"] << shift)
                       for r, _, k in (x.partition(":") for x in o["start"].split("/") if x)]
        self.presses = []               # (F: the run it is pressed at, seat, bits)
        t = o["first"]
        for i in range(o["n"]):
            self.presses.append((t, seats[i % len(seats)], keys[i % len(keys)]))
            t += o["gap"] + (i * 7) % 17    # the press walks through the phases of anything periodic
        self.end_run = t
        self.R = [None] * len(self.presses)
        self.done = [False] * len(self.presses)
        self.mark0 = self.mark1 = None  # (time, run, stalls) at the first press and at the scenario's end
        self.reported = False
        self.extra = []                 # changes past the first in a press's window: runs after its press

    def bits(self, run, seat):
        """What the scenario holds on this seat's pad at this run."""
        v = 0
        for s, b in self.starts if seat == 0 else ():
            if s <= run < s + self.o["hold"]:
                v |= b
        for F, s, b in self.presses:
            if F > run:
                break
            if s == seat and run < F + self.o["hold"]:
                v |= b
        return v

    def _window(self, k):
        return self.presses[k][0], self.presses[k + 1][0] if k + 1 < len(self.presses) else self.end_run

    def update(self, feed, seat, now):
        """Take our console's new probe runs; log each press as it resolves. True once the scenario is done."""
        while feed.probe_runs:
            at = feed.probe_runs.popleft()
            for k in range(len(self.presses)):
                lo, hi = self._window(k)
                if lo < at <= hi:
                    if self.R[k] is not None:
                        self.extra.append(max(at, self.R[k]) - lo)
                    self.R[k] = at if self.R[k] is None else min(at, self.R[k])
                    break
        if self.mark0 is None and feed.run >= self.presses[0][0]:
            self.mark0 = (now, feed.run, feed.aux["stalls"])
        for k, (F, s, _) in enumerate(self.presses):
            if self.done[k]:
                continue
            _, hi = self._window(k)
            if self.R[k] is None and feed.run <= hi + 64:
                break
            self.done[k] = True
            log.info("lag probe: press %d by seat %d at run %d: %s", k, s + 1, F,
                     "no reaction" if self.R[k] is None else "run %d, R-F %d (%s)" % (
                         self.R[k], self.R[k] - F, "own" if s == seat else "peer"))
        if self.mark1 is None and feed.run >= self.end_run:
            self.mark1 = (now, feed.run, feed.aux["stalls"])
        return all(self.done) and self.mark1 is not None

    def summary(self, seat):
        def stats(v):
            v = sorted(v)
            if not v:
                return None
            at = lambda q: v[min(len(v) - 1, max(0, -(-len(v) * q // 100) - 1))]     # noqa: E731
            return dict(n=len(v), median=at(50), p90=at(90), p99=at(99), min=v[0], max=v[-1],
                        hist=dict((str(x), v.count(x)) for x in sorted(set(v))))
        out = dict(game=self.game, settings=self.o, presses=len(self.presses), resolved=sum(self.done),
                   unmoved=sum(1 for k, d in enumerate(self.done) if d and self.R[k] is None),
                   extra=dict((str(x), self.extra.count(x)) for x in sorted(set(self.extra))))
        for who, test in (("own", lambda s: s == seat), ("peer", lambda s: s != seat)):
            out[who] = stats([self.R[k] - F for k, (F, s, _) in enumerate(self.presses)
                              if self.R[k] is not None and test(s)])
        m1 = self.mark1
        if self.mark0 and m1 and m1[0] > self.mark0[0]:
            mins = (m1[0] - self.mark0[0]) / 60.0
            out.update(pauses=m1[2] - self.mark0[2], minutes=round(mins, 3),
                       pauses_per_min=round((m1[2] - self.mark0[2]) / mins, 2),
                       runs_per_s=round((m1[1] - self.mark0[1]) / (mins * 60), 2))
        return out

    def text(self, seat):
        d = self.summary(seat)
        one = lambda x: "none" if not x else "n %d median %d p90 %d p99 %d" % (     # noqa: E731
            x["n"], x["median"], x["p90"], x["p99"])
        return "lag probe %s: R-F runs own %s; peer %s; no reaction %d of %d; pauses/min %s" % (
            d["game"], one(d["own"]), one(d["peer"]), d["unmoved"], d["resolved"], d.get("pauses_per_min", "unknown"))


