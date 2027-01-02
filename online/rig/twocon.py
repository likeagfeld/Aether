#!/usr/bin/env python3
"""Two consoles in one lockstep session, each its own Beetle process, field by field (lsharness.py's disc and hooks).

  RIG=<kit> python3 twocon.py GAME PLAIN.cue OUT [--runs N] [--cd-delay SEAT:MS[:RND[:SEED]]] [--hold] ...

Each console has its own helper side (LsRelay, LsFeed); every pad reaches the other --latency fields after it went up,
so both see the same bundles, and a console that stops stepping stops the other, as on a call. Inputs are the game's
script by run (the same on both, whatever each console's timing) plus --press. What differs is chosen per seat:
--cd-delay (rig/cd-delay.patch), --jitter, --cache, --skew. Checks:
  * the hooks' own hash (the wire's 6 bits), compared by run as the host's helper does;
  * --hold: the game's state (lsharness LOGIC less NOISE) hashed at every held step, compared by run; the first
    difference writes both consoles' work RAM at that run (OUT/seatK/split*.bin) and its differing ranges;
  * no step for --stuck fields: where each CPU is (a core with the write watch), a screenshot and the RAM.
The two processes exchange once a field, so a run repeats exactly. The last line is a JSON summary."""

import argparse
import collections
import ctypes
import json
import multiprocessing as mp
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import lsharness as L  # noqa: E402
from games import astal, blast_chamber  # noqa: E402
import watchlog  # noqa: E402
sb = L.sb


def per_seat(v, seat, cast=str, default=None):
    """'x' for both seats, or 'SEAT:x[,SEAT:x]'."""
    if v is None:
        return default
    if ":" not in v:
        return cast(v)
    for p in v.split(","):
        s, x = p.split(":", 1)
        if int(s) == seat:
            return cast(x)
    return default


class Console(L.Harness):
    def __init__(self, a, seat, out, pipe):
        super().__init__(a.game, a.cue, out, a.delay, per_seat(a.jitter, seat, float, 0.0), a.window, a.rare,
                         a.seed + seat, per_seat(a.cache, seat, str, "full"), a.seats, bdir=a.bdir)
        self.as_seat, self.pipe, self.latency = seat, pipe, a.latency
        self.relay.consoles = {0, 1}
        self.feed.place = seat
        self.shows = [tuple(int(x) for x in p.split(":")) for p in a.shows or [] if int(p.split(":")[0]) == seat]
        self.hashlog = {}               # frame -> this console's wire hash
        self.out_msgs, self.inbox = [], collections.deque()
        self.peer_hash, self.peer_logic = {}, {}
        self.trace_at = [int(x, 16) for x in a.trace.split(",")] if a.trace else []
        self.ftrace_at = [(int(x.split(":")[0], 16), int(x.split(":")[1])) for x in a.trace_fields.split(",")] \
            if a.trace_fields else []
        self.ftrace = []                # [field, run, values] whenever a --trace-fields value changed
        self.trace = {}                 # run -> the --trace words, at its held step or the first field it is seen
        self.press = [tuple(int(x, 0) for x in p.split(",")) for p in a.press or []]     # SEAT,RUN,RUNS,PAD
        self.keep = collections.deque(maxlen=48)    # (run, work RAM) of the last held steps
        self.logic_of, self.split = {}, None
        self.help = a.ast_stage, a.ast_life
        self.silences, self.next_at = [], L.RX_NEXT[self.width]
        self.keeps = [(int(p[0]), int(p[1]), int(p[2], 16), int(p[3], 0), p[4:] and (int(p[4], 16), int(p[5], 16)))
                      for p in (p.split(":") for p in a.keep or [])]
        self.adds = [(int(p[0]), int(p[1], 16), int(p[2], 0)) for p in (p.split(":") for p in a.add or [])
                     if len(p) < 4 or int(p[3]) == seat]
        self.fifo, self.line, self.dropped, self.drop_runs = a.fifo, collections.deque(), 0, []
        # --line: a modem line of that round trip, split over the two ways in whole fields (the odd one up)
        n = int(round((a.line or 0) / 1000.0 / sb.LS_FIELD_S))
        self.half, self.half_up = n // 2, n - n // 2
        self.up_q, self.down_q, self.rtts, self.rtt_seen = collections.deque(), collections.deque(), [], 0
        self.lose, self.lost = [int(r) for s, r in (p.split(":") for p in a.lose or []) if int(s) == seat], []
        self.ends, self.sync_at = [], []
        self.hold = a.hold
        self.hold_from = a.hold_from
        self.dumps = set(int(x) for x in a.dump.split(",")) if a.dump else ()

    def pad_at(self, run):
        for s, at, n, v in self.press:
            if s == self.as_seat and at <= run < at + n:
                return v
        if any(at <= run < at + n + 40 for s, at, n, v in self.press):
            return 0                    # nobody else presses anything round a press
        return SCRIPT(run, self.as_seat)

    def send(self, out):
        """--fifo: the line hands the UART 24 bytes a field and its FIFO holds 16: a byte past them is lost, as on
        hardware when the hook does not read in time. Off: the harness's 127-byte ring."""
        if self.half:
            self.down_q.append((self.fields + self.half, out))
            out = b""
            while self.down_q and self.down_q[0][0] <= self.fields:
                out += self.down_q.popleft()[1]
        if out and self.lose and self.state()["run"] >= self.lose[0]:
            self.lost.append((self.lose.pop(0), len(out)))
            return
        if not self.fifo:
            return super().send(out)
        self.down_bytes += len(out)
        self.line.extend(out)

    def fifo_in(self):
        rh, rt = self.s.peek(L.MB, 2)
        for _ in range(min(24, len(self.line))):
            b = self.line.popleft()
            if ((rh - rt) & 0x7F) >= 16:
                self.dropped += 1
                self.drop_runs.append(self.state()["run"])
                continue
            self.s.poke(L.MB + 0x10 + rh, bytes([b]))
            rh = (rh + 1) & 0x7F
        self.s.poke(L.MB, bytes([rh]))

    def pump(self):
        st = self.state()
        if not self.armed:
            if not (self.seeded and st["armed"] == 1 and st["seats"] == self.seats and
                    (self.g.get("late_arm") or not self.u32(self.g["mailbox"] + 4))):
                return st
        self.armed = True
        head = self.s.peek(L.MB + 2, 1)[0]
        data = b""
        while self.tx != head:
            data += self.s.peek(L.MB + 0x90 + self.tx, 1)
            self.tx = (self.tx + 1) & 0x3F
        self.up_bytes += len(data)
        if self.half_up:
            self.up_q.append((self.fields + self.half_up, data))
            data = b""
            while self.up_q and self.up_q[0][0] <= self.fields:
                data += self.up_q.popleft()[1]
        while self.shows and st["run"] >= self.shows[0][1]:
            self.feed.place = self.shows.pop(0)[2]
            self.feed.place = self.feed.place if self.feed.place in range(self.seats) else None
        sync = sb.LS_SYNC[self.width]
        for frame, pad in self.feed.feed(data):
            if pad != sync:
                pad = self.pad_at(frame - self.feed.delay) | pad & {"strt": 1, "ast": 7, "duke": 0x7FFFF, "manx": 0x3FFFF, "vrac": 0xFFFF, "rsg": 7, "br": 7 << 16, "sexy": 7, "sala": 7, "elev": 7, "xvsf": 7, "mvsf": 7}.get(self.game, 0)
                # ast, rsg, br: the hook's own answers to the others; duke: the rest of the game's own packet
            else:
                self.syncs = getattr(self, "syncs", 0) + 1
                self.sync_at.append(frame)
            self.relay.put(self.as_seat, frame, pad)
            self.out_msgs.append(("pad", frame, pad))
            for s in range(2, self.seats):          # nobody's console: the script's alone, alike on both
                self.relay.put(s, frame, SCRIPT(frame - self.feed.delay, s))
        for frame, h in self.feed.hashes:
            self.hashlog[frame] = h
            self.relay.parts = self.relay.parts or self.feed.parts
            self.relay.put_hash(self.as_seat, frame, h)
            self.out_msgs.append(("hash", frame, h))
        self.feed.hashes = []
        f = self.feed
        if f.trips.waits != self.rtt_seen:
            self.rtt_seen = f.trips.waits
            self.rtts.append([self.fields, f.trips.wait_run, round(f.trips.samples[-1][1] * 1000), round(f.trips.rtt * 1000),
                              round(f.trips.ask * 1000) if f.trips.ask is not None else None, f.trips.need, round(f.fps, 1)])
        for f in self.relay.emit():
            self.feed.add(f, self.relay.bundles[f])
            if self.relay.bundles[f] == sync.to_bytes(self.width, "big") * self.seats:
                self.ends.append(f)
            if self.game == "bc":
                blast_chamber.bc_seen(f, self.relay.bundles[f])
        if self.jitter and self.rng.random() < self.jitter:
            return st
        self.send(self.feed.out())
        if self.fifo:
            self.fifo_in()
        return st

    def exchange(self):
        """Once a field: ours to the other console, its to us (applied --latency fields later)."""
        self.pipe.send(self.out_msgs)
        self.out_msgs = []
        self.inbox.append((self.fields + self.latency, self.pipe.recv()))
        while self.inbox and self.inbox[0][0] <= self.fields:
            for kind, k, v in self.inbox.popleft()[1]:
                if kind == "pad":
                    self.relay.put(1 - self.as_seat, k, v)
                elif kind == "hash":
                    self.peer_hash[k] = v
                    self.relay.put_hash(1 - self.as_seat, k, v)
                elif kind == "logic":
                    self.peer_logic[k] = v
                    self.check(k)
                elif kind == "stop":
                    self.peer_stop = True

    def check(self, run):
        if self.split is None and run in self.logic_of and run in self.peer_logic and \
                self.logic_of[run] != self.peer_logic[run]:
            self.split = run
            for r, ram in self.keep:
                if r in (run - 1, run):
                    (self.s.out / ("split%06d.bin" % r)).write_bytes(ram)
            print("seat %d: state differs at run %d" % (self.as_seat, run), flush=True)

    def traced(self, run):
        if self.trace_at and run not in self.trace:
            self.trace[run] = [self.fields] + [self.u32(x) for x in self.trace_at]

    def silence(self, run, n):
        """What each side holds while a console takes no step: the helper's sending state and the hook's own."""
        f, now = self.feed, self.feed.clock()
        rh, rt = self.s.peek(L.MB, 2)
        self.silences.append(dict(
            field=self.fields, run=run, quiet=n, hook_next=self.u32(self.S + self.next_at), unread=(rh - rt) & 0x7F,
            line=len(self.line), have=f.have, sent=f.sent, window=f.run + f.queue, loading=f.loading,
            stalled=f.stalled, since_step=f.fifo.since_step, tail=len(f.tail), room=f.room(now), fps=round(f.fps, 1),
            every=f.every, pads=self.relay.next))

    def hold_step(self):
        if not self.armed or not (self.hold or self.adds):
            return
        run = self.state()["run"]
        if run < self.hold_from and not any(r - 3 <= run <= r for r, _, _ in self.adds):
            if self.s.peek(L.MB + 0x151, 1) == b"\x01":        # held for an --add, not held yet for good
                self.s.poke(L.MB + 0x151, b"\x00")
                self.s.poke(L.MB + 0x150, b"\x00")
            return
        if self.s.peek(L.MB + 0x151, 1) != b"\x01":
            self.s.poke(L.MB + 0x151, b"\x01")
            return
        if self.s.peek(L.MB + 0x150, 1) != b"\x01":
            return
        for r, x, n in self.adds:
            if r == run:                    # at the held step, so at the same instruction on both consoles
                self.s.poke(x, ((self.u32(x) + n) & 0xFFFFFFFF).to_bytes(4, "big"))
        self.adds = [p for p in self.adds if p[0] > run]
        for lo, hi, x, v, on in self.keeps:
            if lo <= run < hi and (not on or self.u32(on[0]) == on[1]):
                self.s.poke(x, v.to_bytes(2, "big"))
        if self.game == "ast":
            astal.ast_help(self, *self.help)
        if not self.hold:
            if not self.adds:
                self.s.poke(L.MB + 0x151, b"\x00")
            self.s.poke(L.MB + 0x150, b"\x00")
            return
        self.logic_of[run] = h = self.logic_hash()
        if run in self.dumps:
            (self.s.out / ("held%06d.bin" % run)).write_bytes(L.C_ram(self.s))
        self.traced(run)
        self.keep.append((run, L.C_ram(self.s)))
        self.out_msgs.append(("logic", run, h))
        self.check(run)
        self.s.poke(L.MB + 0x150, b"\x00")

    def field(self, pads=None, save=None):
        if not self.seeded:
            self.seed(save)
        elif self.late_save:
            if self.u32(self.g["mailbox"]):
                self.s.poke(L.SAVE_ADDR, self.late_save)
            else:
                self.late_save = None
        self.hold_step()
        st = self.pump()
        self.exchange()
        if self.ftrace_at and self.seeded:
            v = [int.from_bytes(self.s.peek(x, n), "big") for x, n in self.ftrace_at]
            if not self.ftrace or self.ftrace[-1][2:] != v:
                self.ftrace.append([self.fields, st["run"]] + v)
        self.s.run(1, pads)
        self.fields += 1
        return st

    def where(self):
        """PC and PR of both CPUs over 40 fields."""
        c = self.s.core
        if not hasattr(c, "watch_pc"):
            return None
        c.watch_pc.restype = ctypes.c_uint32
        seen = collections.Counter()
        for _ in range(40):
            self.s.run(1)
            seen["m %08X/%08X s %08X" % (c.watch_pc(0, 0), c.watch_pc(0, 1), c.watch_pc(1, 0))] += 1
        return seen.most_common(8)


def console(a, seat, pipe, q):
    try:
        run_console(a, seat, pipe, q)
    except Exception as e:                      # the other console must not wait for ever
        q.put((seat, dict(error="%s: %s" % (type(e).__name__, e))))
        raise


def run_console(a, seat, pipe, q):
    global SCRIPT
    bind = None
    SCRIPT = {"bc": blast_chamber.bc_bits, "ast": astal.ast_bits}.get(a.game) or (lambda r, s: 0)
    astal.AST["play"] = a.ast_play
    if a.ast_skip:
        astal.AST["skip"] = tuple(tuple(int(v) for v in x.split(":")) for x in a.ast_skip.split(",") if x != "none")
    if a.script:
        ns = {}
        exec(Path(a.script).read_text(), ns)
        SCRIPT, bind = ns["bits"], ns.get("bind")
    out = Path(a.out) / ("seat%d" % seat)
    h = Console(a, seat, out, pipe)
    if bind:
        bind(h)                                 # a script that looks: h.u32(address) of its own console
    if a.cd_delay and per_seat(a.cd_delay, seat):
        L.cd_delay(h.s, per_seat(a.cd_delay, seat))
    skew = per_seat(a.skew, seat, int, 0)
    save = Path(a.save % seat if "%" in a.save else a.save).read_bytes() if a.save else None
    boot, k = h.g["boot"], 0
    dumps = set(int(x) for x in a.dump.split(",")) if a.dump else ()
    armed_at, last, at, stuck, shots = None, None, 0, None, set()
    marks, steps = {}, []
    wlo, whi = (int(x) for x in a.watch_runs.split(":"))
    watches = [(name, watchlog.Watch(spec, *watchlog.core_fns(h.s.core, kind)))
               for kind, spec, name in (("write", a.watch_write, "wlog.json"), ("read", a.watch_read, "rlog.json")) if spec]
    end = None
    while True:
        st = h.state() if h.armed else dict(run=-1)
        run = st["run"]
        if run != last:
            last, at = run, h.fields
            steps.append(h.fields)
            if not a.hold:
                h.traced(run)
            if run in dumps:
                (out / ("ram%06d.bin" % run)).write_bytes(L.C_ram(h.s))
            if run % a.mark == 0:
                marks[run] = h.fields
        if h.armed and run >= 0 and h.fields - at in (30, 120, 300) and len(h.silences) < 400:
            h.silence(run, h.fields - at)
        if h.armed and armed_at is None:
            armed_at = h.fields
            for pk in a.poke or []:
                at_, v = pk.split(":")
                h.s.poke(int(at_, 16), bytes.fromhex(v))
        if a.shots and run > a.shots_from and run % a.shots == 0 and run not in shots:
            shots.add(run)
            h.s.shot("run%06d.png" % run)
        done = run >= a.runs or h.fields > a.fields or (h.armed and h.fields - at > a.stuck) or \
            (h.split is not None and h.split + a.after < run)
        # both leave at one field, or the other's exchange would wait for ever
        if done and end is None:
            h.out_msgs.append(("stop", 0, 0))
            end = h.fields + h.latency
            stuck = h.armed and h.fields - at > a.stuck
        if getattr(h, "peer_stop", False) and (end is None or end > h.fields):
            end = h.fields              # also when this one was done too, at a later field
        if end is not None and h.fields >= end:
            break
        btn = None
        if not h.armed and boot and h.fields >= skew and k % a.boot_every < 4:
            btn = {0: [boot[(k // a.boot_every) % len(boot)]]}
        if h.fields >= skew:
            k += 1
        h.field(btn, save)
        for _, w in watches:
            w.field(run, h.fields, h.armed and wlo <= h.state()["run"] <= whi)
    for name, w in watches:
        (out / name).write_text(json.dumps(w.result()))
    pipe.send([("stop", 0, 0)])
    h.s.shot("end.png")
    if a.dump_end:
        (out / "end.bin").write_bytes(L.C_ram(h.s))
    r = dict(run=last, fields=h.fields, armed_at=armed_at, stuck_for=h.fields - at, stuck=bool(stuck),
             waits=h.feed.trips.waits, dropped=h.dropped, drop_runs=sorted(set(h.drop_runs))[:40], naks=h.feed.naks, syncs=getattr(h, "syncs", 0), seats=h.state()["seats"], split=h.split,
             held=len(h.logic_of), pads=h.relay.next, bundles=h.feed.have, marks=marks)
    r["up_bytes"] = h.up_bytes
    r.update(ends=h.ends[:20], sync_from=[f for f in h.sync_at if f - 1 not in h.sync_at][:20], lost=h.lost)
    if hasattr(h.s.core, "cd_seeks"):
        r["cd_seeks"] = h.s.core.cd_seeks()
    both = sorted(set(h.hashlog) & set(h.peer_hash))
    bad = [f for f in both if h.hashlog[f] != h.peer_hash[f]]
    if h.relay.parts:           # a hint may differ in a game that has not split (sbhelper LS_HINTS): not a desync
        bad = [f for f in bad if L.sb.LS_PARTS[f >> 2 & 3] not in L.sb.LS_HINTS]
    r.update(checks=len(both), desyncs=len(bad), first_desync=bad[0] if bad else None)
    if h.relay.parts:
        r["parts"] = h.relay.parts_text()
    if h.fields - at > 60:
        r["where"] = h.where()
        (out / "stuck.bin").write_bytes(L.C_ram(h.s))
    (out / "steps.json").write_text(json.dumps(steps))
    if h.silences:
        (out / "silences.json").write_text(json.dumps(h.silences))
    if h.rtts:
        (out / "rtt.json").write_text(json.dumps(h.rtts))
    if h.ftrace:
        (out / "ftrace.json").write_text(json.dumps(h.ftrace))
    if h.trace:
        (out / "trace.json").write_text(json.dumps(h.trace))
    q.put((seat, r))


def ranges(a, b, logic, noise):
    """Differing guest byte ranges of two work RAM images, inside LOGIC and outside NOISE."""
    def be(raw):
        r = bytearray(len(raw))
        r[0::2], r[1::2] = raw[1::2], raw[0::2]
        return r
    a, b, out = be(a), be(b), []
    for lo, hi in logic:
        base = 0x100000 - 0x06000000 if lo >= 0x06000000 else -0x00200000
        for x in range(lo, hi):
            if a[x + base] != b[x + base] and not any(p <= x < q for p, q in noise):
                if out and out[-1][1] >= x - 3:
                    out[-1][1] = x + 1
                else:
                    out.append([x, x + 1])
    return [("%08X-%08X" % (p, q - 1), a[(o := p + (0x100000 - 0x06000000 if p >= 0x06000000 else -0x00200000)):o + min(16, q - p)].hex(),
             b[o:o + min(16, q - p)].hex()) for p, q in out]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("game", choices=sorted(L.GAMES))
    ap.add_argument("cue")
    ap.add_argument("out")
    ap.add_argument("--runs", type=int, default=3000)
    ap.add_argument("--fields", type=int, default=40000, help="stop after this many fields")
    ap.add_argument("--delay", type=int, default=8)
    ap.add_argument("--latency", type=int, default=5, help="fields a pad takes to the other console")
    ap.add_argument("--jitter", default="0", help="X or SEAT:X[,SEAT:X]: the fraction of fields that seat is sent nothing")
    ap.add_argument("--cache", default="full", help="CPU cache emulation, or SEAT:MODE[,...] (CPU timing)")
    ap.add_argument("--cd-delay", help="SEAT:MS[:RND[:SEED]]: that console's every CD seek takes MS (and up to RND) ms longer")
    ap.add_argument("--fifo", action="store_true", help="the UART's 16-byte FIFO at the line's rate: unread bytes past "
                    "16 are lost (off: a 127-byte ring that never loses one)")
    ap.add_argument("--line", type=float, help="MS: each console's modem line, that round trip in whole fields; every wait "
                    "the helper timed goes to OUT/seatK/rtt.json (field, run, ms, held ms, ask ms, need in runs, runs/s)")
    ap.add_argument("--lose", action="append", help="SEAT:RUN: what that console is next sent from RUN on is lost on the way")
    ap.add_argument("--skew", help="SEAT:N: that console's boot presses start N fields later")
    ap.add_argument("--window", type=int)
    ap.add_argument("--seats", type=int, default=2, help="the session's seats: past 2 the script's, with no console")
    ap.add_argument("--rare", action="store_true")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--press", action="append", help="SEAT,RUN,RUNS,PAD: that wire pad for RUNS runs from RUN")
    ap.add_argument("--script", help="a Python file with bits(run, seat): both seats' pads by run")
    ap.add_argument("--ast-play", choices=astal.AST_PLAYS, default="all", help="Astal's script in a stage")
    ap.add_argument("--ast-stage", type=int, default=0, help="GAME START leads to that stage (1: 1-2), by the game's own choice")
    ap.add_argument("--ast-life", action="store_true", help="Astal's health is full at each held step, equally on both consoles")
    ap.add_argument("--ast-skip", help="SEAT:RUN[,...] or none: who presses START in Astal's opening movie, and when")
    ap.add_argument("--hold", action="store_true", help="hold every step, hash and compare the game's state")
    ap.add_argument("--shows", action="append", help="CONSOLE:RUN:SEAT: from that run on the console is told it plays that "
                    "seat (2: none, a watcher), as after a live swap (hooks with LS_PLACE)")
    ap.add_argument("--hold-from", type=int, default=0)
    ap.add_argument("--add", action="append", help="RUN:ADDR:N[:SEAT]: N added to that word at that run on both consoles (a match clock near its end), "
                         "or on SEAT alone (a planted split)")
    ap.add_argument("--keep", action="append", help="FROM:TO:ADDR:N[:AT:V]: that 16-bit word is N at every held step of those "
                                                   "runs (where the long at AT is V) on both consoles (lives); needs --hold")
    ap.add_argument("--after", type=int, default=0, help="runs to go on after the first difference")
    ap.add_argument("--stuck", type=int, default=1500)
    ap.add_argument("--shots", type=int, default=0)
    ap.add_argument("--shots-from", type=int, default=0, help="no picture up to that run")
    ap.add_argument("--mark", type=int, default=250)
    ap.add_argument("--boot-every", type=int, default=120)
    ap.add_argument("--save")
    ap.add_argument("--dump", help="RUN[,RUN]: both consoles' work RAM at the first field those runs are seen (held*.bin: at the "
                    "held step)")
    ap.add_argument("--dump-end", action="store_true", help="both consoles' work RAM at the end (end.bin), armed or not")
    ap.add_argument("--trace-fields", help="ADDR:BYTES[,...]: those values at each field they changed, to OUT/seatK/ftrace.json")
    ap.add_argument("--trace", help="ADDR[,ADDR]: those words by run, to OUT/seatK/trace.json (with the field)")
    ap.add_argument("--bdir")
    ap.add_argument("--poke", action="append", help="ADDR:HEX written once when the session arms (both consoles)")
    ap.add_argument("--watch-write", help="LO:HI[:CHUNK] (hex): the SH-2 stores into that range, to OUT/seatK/wlog.json "
                    "(watchlog.py; a core built with patches/burning-rangers/probe/beetle-watch.patch)")
    ap.add_argument("--watch-read", help="LO:HI[:CHUNK] (hex): the SH-2 loads from that range, to OUT/seatK/rlog.json")
    ap.add_argument("--watch-runs", default="0:999999", help="A:B: the runs the watches are on")
    a = ap.parse_args()
    ctx = mp.get_context("spawn")
    p0, p1 = ctx.Pipe()
    q = ctx.Queue()
    ps = [ctx.Process(target=console, args=(a, k, p, q)) for k, p in ((0, p0), (1, p1))]
    for p in ps:
        p.start()
    res = {}
    while len(res) < 2:
        try:
            k, r = q.get(timeout=5)
            res[k] = r
        except Exception:
            if not any(p.is_alive() for p in ps):
                break
            continue
        if "error" in r:
            break
    for p in ps:
        p.join(20)
        if p.is_alive():
            p.terminate()
    out = dict((str(k), v) for k, v in sorted(res.items()))
    sp = [r.get("split") for r in res.values()]
    if len(sp) == 2 and sp[0] is not None:
        f = ["%s/seat%d/split%06d.bin" % (a.out, k, sp[0]) for k in (0, 1)]
        if all(Path(x).exists() for x in f):
            logic, noise = L.LOGIC[a.game]
            if a.game in L.DYN_NOISE:
                raw = Path(f[0]).read_bytes()
                ram = bytearray(len(raw))
                ram[0::2], ram[1::2] = raw[1::2], raw[0::2]
                at = lambda x: 0x100000 + x - 0x06000000 if x >= 0x06000000 else x - 0x00200000
                noise = tuple(noise) + tuple(L.DYN_NOISE[a.game](lambda x, n: bytes(ram[at(x):at(x) + n])))
            out["diff"] = ranges(Path(f[0]).read_bytes(), Path(f[1]).read_bytes(), logic, noise)[:60]
    print(json.dumps(out), flush=True)


if __name__ == "__main__":
    main()
