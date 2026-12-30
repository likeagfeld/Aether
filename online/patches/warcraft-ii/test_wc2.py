#!/usr/bin/env python3
"""link.c's pure logic against the helper's own code (helper/sbhelper.py), the boot path, the RAM sites, mkwc2.py and
the built disc's layout.

  /usr/bin/python3 -m unittest -v test_wc2        (from patches/warcraft-ii; needs a host cc)
  WC2_CUE="Redump.cue" WC2_DISC="OUT/AetherOnlineGames/WarCraft II (Aether)/WarCraft II (Aether).cue" /usr/bin/python3 -m unittest -v test_wc2
  /usr/bin/python3 prove_fail.py                   (every mutation of the logic must fail a case)

host_test.c is built from run.h, chan.h and ../common/lsnet.h with the host cc and driven line by line. Codec cases
feed it the helper's encoders; the session cases run two consoles (the C logic, as link.c runs it) through the
helper's real LsRelay and LsFeed on one virtual clock and check every pair the data exchange call returns on both consoles:
master's and slave's packet k - LIB_Q (before that, both sides' packet 0: the old library's prefill, kept), whole, in order, the
same on both. Faults: up packets lost on the line (the helper plays the run as the run before), a delay raised and
lowered (bundles repeated, pad frames left out), down bytes lost (the helper goes back). The layout cases read the
built disc (skipped without WC2_CUE, the Redump cue, and WC2_DISC, the disc mkonline.py made)."""

import hashlib
import importlib.util
import os
import re
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = Path(os.environ.get("WC2_REPO") or HERE.parent.parent)
sys.path.insert(0, str(REPO / "tools"))
import mkdisc  # noqa: E402
_spec = importlib.util.spec_from_file_location("sbhelper", str(REPO / "helper" / "sbhelper.py"))
sb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sb)

SRC = ("host_test.c", "run.h", "chan.h")
W = sb.LS_TRANSPORT
Q = 8                   # link.c LIB_Q
GONE = 30               # link.c GONE_RUNS
FIELD = 1 / 60.0


class Host:
    """host_test.c built with the host cc in a scratch copy of SRC (a mutant: one replacement in one file) and run."""

    def __init__(self, mutant=None):
        self.top = tempfile.mkdtemp(prefix="wc2ht_")
        self.dir = os.path.join(self.top, "wc2")
        os.mkdir(self.dir)
        for f in SRC:
            shutil.copy(HERE / f, self.dir)
        shutil.copytree(HERE.parent / "common", os.path.join(self.top, "common"))
        if mutant:
            f, a, b = mutant
            p = Path(self.dir) / f
            s = p.read_text()
            assert s.count(a) == 1, (f, a)
            p.write_text(s.replace(a, b))
        exe = os.path.join(self.dir, "ht")
        cc = subprocess.run([shutil.which("cc"), "-O1", "-Wall", "-Wextra", "-Wno-unused-parameter", "-o", exe,
                             os.path.join(self.dir, "host_test.c")], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            universal_newlines=True)
        if cc.returncode:
            raise RuntimeError("host_test.c does not build:\n" + cc.stdout)
        self.p = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, universal_newlines=True,
                                  bufsize=1)

    def __call__(self, line):
        self.p.stdin.write(line + "\n")
        self.p.stdin.flush()
        out = self.p.stdout.readline()
        if not out:
            raise RuntimeError("host_test ended at: " + line)
        return out.rstrip("\n")

    def close(self):
        try:
            self.p.stdin.close()
            self.p.wait(30)
        except Exception:
            self.p.kill()
        shutil.rmtree(self.top, ignore_errors=True)


def h(b):
    return bytes(b).hex()


def kv(line):
    p = line.split()
    return dict((p[i], int(p[i + 1])) for i in range(0, len(p) - 1, 2))


def glue_pkt(c, k, rnd):
    """A packet as the glue builds it: tag (its exchange count), pad_a, pad_b, kind 0x40-0x6F, info, check. Most are
    the game's idle stream slices (kind NET, 8 bytes of 0x00 padding), in stretches of 40, as in a quiet
    stretch of play; the rest random."""
    if (k // 40) % 2:
        return struct.pack(">HHHBBI", k & 0xFFFF, 0, 0, 0x60, rnd.getrandbits(8), 0)
    return struct.pack(">HHHBBI", k & 0xFFFF, rnd.getrandbits(16), rnd.getrandbits(16), rnd.choice((0x60, 0x61, 0x42,
                       0x43, 0x48, 0x4F, 0x53, 0x41, 0x6A)), rnd.getrandbits(8), rnd.getrandbits(32))


# ---------------------------------------------------------------------------------------------------- codec ---

def case_bundles(H):
    """The helper's bundles for console 0 (own slot left out, as LsFeed.out sends them), spans, a rate and a reset."""
    rnd = random.Random(3)
    H("init 0")
    prev = bytes(2 * W)
    for f in range(40):
        cur = bytes(W) + bytes(rnd.getrandbits(8) for _ in range(W)) if f % 3 else prev
        assert len(sb.ls_down(f, prev, cur, W)) <= 16      # one frame of the WiFi adapter's: tools/adapterfile.py full
        H("setrun 0 %d" % f)
        H("rx 0 " + h(sb.ls_down(f, prev, cur, W)))
        assert H("row 0 %d" % f) == "%s %s" % (h(cur[:W]), h(cur[W:])), f
        prev = cur
    st = kv(H("state 0"))
    assert (st["rx_next"], st["rx_bad"]) == (40, 0), st
    H("rx 0 " + h(sb.ls_span(40, 0)))
    H("rx 0 " + h(sb.ls_rate(40, 1)))
    st = kv(H("state 0"))
    assert (st["v2"], st["v3"], st["every"]) == (1, 1, 1), st
    bad = bytearray(sb.ls_down(40, prev, bytes(W) + bytes([7] * W), W))
    bad[-1] ^= 0x55
    H("rx 0 " + h(bad))
    assert kv(H("state 0"))["rx_bad"] == 1
    H("rx 0 " + h(sb.ls_pad_reset(sb.ls_reset())))
    assert kv(H("state 0"))["reset"] == 1


def case_packets(H):
    """Our up packets parse with the helper's own parser at LS_TRANSPORT: A5, then A6 after a span of 0, then A4 with
    LEAD (it takes RESET) after a rate; the slot is the channel's."""
    H("init 1")
    up, out = sb.LsUpParser(W), []
    for r in range(3):
        H("rx 1 " + h(sb.ls_down(r, bytes(2 * W), bytes(2 * W), W)))
    pkt = H("begin 1 0").split()[0]
    out += up.feed(bytes.fromhex(pkt))
    assert out and out[-1][0] == 0 and out[-1][3] is None and pkt[:2] == "a5", (pkt, out)
    assert out[-1][2] == 0, out         # run % 4 == 0: no hash (the helper's compare would see false desyncs)
    H("end 1 0")
    H("rx 1 " + h(sb.ls_span(3, 0)))
    pkt = H("begin 1 0").split()[0]
    assert pkt[:2] == "a6", pkt
    H("end 1 0")
    H("rx 1 " + h(sb.ls_rate(3, 1)))
    pkt = H("begin 1 0").split()[0]
    got = up.feed(bytes.fromhex(pkt))
    assert pkt[:2] == "a4" and len(bytes.fromhex(pkt)) == 17 and got[0][3] & sb.LS_LEAD_RESET, (pkt, got)
    slot = got[0][1].to_bytes(W, "big")
    assert slot[5] == 0x7E and slot[0] == 2 and got[0][2] & sb.LS_VALID and got[0][0] == 2, (slot.hex(), got)
    assert up.bad == 0


def case_seat(H):
    """The seat comes from the runs played: only the other console's slot changes in ours; a watcher sees both."""
    for c, other in ((0, 1), (1, 0)):
        H("init %d" % c)
        prev = bytes(2 * W)
        for f in range(9):
            cur = bytearray(2 * W)
            cur[other * W:other * W + W] = bytes([f + 1] + [0] * 4 + [0x7E] + [0] * 6)
            H("rx %d %s" % (c, h(sb.ls_down(f, prev, bytes(cur), W))))
            H("end %d %d" % (c, other))
            prev = bytes(cur)
            assert kv(H("state %d" % c))["seat"] == (2 if f < 7 else c), (c, f)
    H("init 0")
    prev = bytes(2 * W)
    for f in range(3):
        cur = bytes([f + 1] * (2 * W))
        H("rx 0 " + h(sb.ls_down(f, prev, cur, W)))
        H("end 0 1")
        prev = cur
    assert kv(H("state 0"))["seat"] == 3


# ------------------------------------------------------------------------------------------------- channel ---

def slot_of(pkt, ack, nak=0):
    return pkt[1:2] + pkt[2:6] + bytes([pkt[6] | (0x80 if nak else 0), pkt[7]]) + pkt[8:12] + bytes([ack & 0xFF])


def case_channel(H):
    """In order only: a repeat is dropped, one ahead sets NAK until the missing one comes; an ack moves on; a NAK
    sends again from the ack; a silent loss is sent again after twice the longest ack; the pair is master's first."""
    rnd = random.Random(5)
    H("init 0")
    P = [glue_pkt(1, k, rnd) for k in range(6)]
    run = 100
    H("peer 0 %d %s" % (run, h(slot_of(P[0], 0))))
    H("peer 0 %d %s" % (run, h(slot_of(P[0], 0))))           # a repeat
    H("peer 0 %d %s" % (run, h(slot_of(P[2], 0))))           # 1 missing
    st = kv(H("chan 0"))
    assert (st["exp"], st["dups"], st["gaps"], st["nak"]) == (1, 1, 1, 1), st
    assert H("slot 0 %d" % run)[10:12] == "fe"                # hello with NAK: kind 7E | 80
    H("peer 0 %d %s" % (run, h(slot_of(P[1], 0))))
    H("peer 0 %d %s" % (run, h(slot_of(P[2], 0))))
    st = kv(H("chan 0"))
    assert (st["exp"], st["nak"]) == (3, 0), st
    mine = [glue_pkt(0, k, rnd) for k in range(6)]
    for p in mine:
        H("put 0 " + h(p))
    sent = [bytes.fromhex(H("slot 0 %d" % (run + 1 + k))) for k in range(6)]
    assert [s[0] for s in sent] == list(range(6)) and sent[0][11] == 3 and sent[0][1:5] == mine[0][2:6], sent[0]
    assert H("pair 0 1 1") == "%s %s" % (h(mine[1]), h(P[1])) and H("pair 0 2 0") == "%s %s" % (h(P[2]), h(mine[2]))
    H("peer 0 %d %s" % (run + 9, h(slot_of(P[3], 4, nak=1))))     # acks 0-3, then a NAK: back to 4
    st = kv(H("chan 0"))
    assert (st["acked"], st["next_tx"], st["rewinds"]) == (4, 4, 1), st
    assert bytes.fromhex(H("slot 0 %d" % (run + 10)))[0] == 4
    lat = kv(H("chan 0"))["lat"]
    for r in range(run + 11, run + 11 + 2 * lat + 12):            # nothing more: a silent go-back to 5
        H("slot 0 %d" % r)
    st = kv(H("chan 0"))
    assert st["rewinds"] == 2 and st["acked"] == 4, st


# ------------------------------------------------------------------------------------------------- session ---

class Session:
    """Two consoles (the C logic as link.c runs it) and the helper's relay and feeds, on one virtual clock."""

    def __init__(self, H, n, seed=1, delay=6, drop_up=(), delays=(), drop_down=(), line=0.03, every=2, leave=None,
                 combo=None):
        self.H, self.n, self.rnd = H, n, random.Random(seed)
        self.t = 1000.0
        clock = lambda: self.t
        self.relay = sb.LsRelay(2, delay, clock, width=W)
        self.feeds = [sb.LsFeed(c, 2, delay, clock, width=W) for c in range(2)]
        self.up = [[] for _ in range(2)]        # (arrival time, bytes) towards the helper
        self.down = [[] for _ in range(2)]      # (arrival time, bytes) towards the Saturn
        self.drop_up, self.delays, self.drop_down = set(drop_up), dict(delays), set(drop_down)
        self.line, self.every = line, every
        self.pkts = [[glue_pkt(c, k, self.rnd) for k in range(n)] for c in range(2)]
        self.pairs = [{}, {}]
        self.ups = [0, 0]
        self.downs = [0, 0]
        self.done = [False, False]
        self.seat = [None, None]
        self.leave = leave                      # (console, exchange): it stops there and the host gives up on its seat
        self.combo = combo                      # (console, exchange): its player holds A+B+C+Start there
        self.idle = [0, 0]
        self.k = [0, 0]
        self.gone = [None, None]                # the exchange at which a console saw the other leave (GONE_RUNS)
        self.flagged = [None, None]             # the exchange at which a console's player left
        for c in range(2):
            H("init %d" % c)
        self.gens = [self.console(c) for c in range(2)]

    def send(self, c, line):
        p = line.split()
        hexs = p[0] if len(p) == 2 else ""
        if not hexs:
            return
        self.ups[c] += 1
        if self.ups[c] in self.drop_up:
            return                              # lost on the way up
        self.up[c].append((self.t + self.line, bytes.fromhex(hexs)))

    def rx(self, c):
        """The bytes that arrived; whether this run's bundle is here (None: nothing arrived)."""
        if not self.down[c] or self.down[c][0][0] > self.t:
            return None
        due = [d for d in self.down[c] if d[0] <= self.t]
        self.down[c] = self.down[c][len(due):]
        return self.H("rx %d %s" % (c, h(b"".join(d[1] for d in due)))) == "ok 1"

    def run_once(self, c, peer):
        H = self.H
        have = self.rx(c)
        self.send(c, H("begin %d 0" % c))
        if not (have or (have is None and H("have %d" % c) == "1")):
            self.send(c, H("stall %d 1" % c))
            t0 = self.t
            while True:
                yield
                if self.rx(c):
                    self.send(c, H("came %d" % c))
                    break
                if self.t - t0 >= 30 * FIELD:
                    t0 = self.t
                    self.send(c, H("stall %d 0" % c))
        H("end %d %d" % (c, peer))
        if self.seat[c] is not None:            # link.c run_once: GONE_RUNS idle slots in a row: this console leaves
            self.idle[c] = self.idle[c] + 1 if H("idle %d %d" % (c, peer)) == "1" else 0
            if self.idle[c] >= GONE and self.gone[c] is None:
                self.gone[c] = self.k[c]
                H("flag %d" % c)

    def console(self, c):
        H = self.H
        while True:                             # the library's init call: the seat
            st = kv(H("state %d" % c))
            if st["seat"] != 2:
                break
            yield from self.run_once(c, 0)
        assert st["seat"] in (0, 1), st
        self.seat[c] = st["seat"]
        peer = st["seat"] ^ 1
        for k in range(self.n):                 # the data exchange call, one every `every` fields at most
            self.k[c] = k
            t_next = self.t + self.every * FIELD
            if self.leave and self.leave[0] == c and k == self.leave[1]:
                self.relay.dead.add(c)          # "it plays on as an idle pad" (sbhelper seat_left)
                self.done[c] = True
                while True:
                    yield
            if self.combo and self.combo[0] == c and k == self.combo[1]:
                self.flagged[c] = k
                H("flag %d" % c)
            while H("room %d" % c) != "1":
                yield from self.run_once(c, peer)
            H("put %d %s" % (c, h(self.pkts[c][k])))
            yield from self.run_once(c, peer)
            want = max(0, k - Q)                # link.c x_exchange: before Q, the pair of exchange 0
            while H("ready %d %d" % (c, want)) != "1":
                yield from self.run_once(c, peer)
            self.pairs[c][k] = H("pair %d %d %d" % (c, want, int(self.seat[c] == 0)))
            while self.t < t_next:
                yield
        self.done[c] = True
        while True:                             # the glue goes on calling; nothing more is checked
            yield

    def helper(self):
        for c in range(2):
            due = [d for d in self.up[c] if d[0] <= self.t]
            self.up[c] = [d for d in self.up[c] if d[0] > self.t]
            for _, data in due:
                for fr, pad in self.feeds[c].feed(data):
                    self.relay.put(c, fr, pad)
            if self.feeds[c].leaving and (self.gone[c] is not None or self.flagged[c] is not None):
                self.done[c] = True             # the helper ends its game and resets it (sbhelper our_player_left)
        for fr in [fr for fr in self.delays if fr <= self.relay.next]:
            self.relay.add_delay(self.delays.pop(fr))
        for fr in self.relay.emit():
            for f in self.feeds:
                f.add(fr, self.relay.bundles[fr])
        for c in range(2):
            data = self.feeds[c].out()
            if data:
                self.downs[c] += 1
                if self.downs[c] in self.drop_down:
                    data = data[:1] + data[2:]  # a byte lost (an overrun)
                self.down[c].append((self.t + self.line, data))

    def play(self, limit_s):
        end = self.t + limit_s
        while self.t < end and not all(self.done):
            self.t += 0.002
            self.helper()
            for g in self.gens:
                next(g)
        return self.t - (end - limit_s)

    def check(self):
        master = self.seat.index(0)
        slave = master ^ 1
        assert all(self.done) and self.gone == [None, None], ("not done", self.gone, [len(p) for p in self.pairs],
                                                              self.H("chan 0"), self.H("chan 1"))
        for c in range(2):
            for k in range(self.n):
                j = max(0, k - Q)               # the prefill: copies of each side's first packet
                want = "%s %s" % (h(self.pkts[master][j]), h(self.pkts[slave][j]))
                assert self.pairs[c][k] == want, (c, k, self.pairs[c][k], want)


def case_clean(H):
    """A clean line: 600 exchanges (past a tag's low byte twice), every pair right on both, near the glue's pace."""
    s = Session(H, 320)
    took = s.play(120)
    s.check()
    assert sorted(s.seat) == [0, 1]
    assert took < 320 * 2 * FIELD * 1.3, took
    st = [kv(H("chan %d" % c)) for c in range(2)]
    assert all(x["rewinds"] == 0 and x["gaps"] == 0 for x in st), st
    return took


def case_up_lost(H):
    """Up packets lost: the helper plays each such run as the run before; the gap is asked for again and filled."""
    s = Session(H, 300, seed=2, drop_up=(40, 41, 97, 150, 151, 152, 300, 455))
    s.play(200)
    s.check()
    st = [kv(H("chan %d" % c)) for c in range(2)]
    assert sum(x["rewinds"] for x in st) >= 2 and sum(x["gaps"] for x in st) >= 2, st


def case_delay(H):
    """The host raises the delay (bundles repeated: every slot twice) and lowers it (pad frames left out)."""
    s = Session(H, 300, seed=3, delays={120: 4, 200: 3, 280: -5})
    s.play(200)
    s.check()
    assert sum(kv(H("chan %d" % c))["dups"] for c in range(2)) > 0


def case_peer_gone(H):
    """The other console stops and the host plays its seat as an idle pad: within GONE runs this one sees it left and
    leaves too (LEAD 0x80: its helper ends the game and resets it); until then every pair was right."""
    s = Session(H, 200, seed=6, leave=(1, 100))
    s.play(120)
    assert s.gone[0] is not None and 100 <= s.gone[0] <= 100 + Q + 2, s.gone
    assert s.feeds[0].leaving, "the survivor never said it leaves"
    master = s.seat.index(0)
    for k in range(s.gone[0]):
        j = max(0, k - Q)
        assert s.pairs[0][k] == "%s %s" % (h(s.pkts[master][j]), h(s.pkts[master ^ 1][j])), k


def case_combo(H):
    """A+B+C+Start on one console (either seat): from the next packet that goes up it says LEAD 0x80 and its helper
    idles its slot; the other console sees the idle slot and leaves too within GONE runs. Before it, no leave and every
    pair right on both."""
    for who in (0, 1):
        s = Session(H, 160, seed=9 + who, combo=(who, 90))
        s.play(120)
        other = who ^ 1
        assert s.flagged[who] == 90 and s.feeds[who].leaving, (who, s.flagged)
        assert s.gone[other] is not None and 90 <= s.gone[other] <= 90 + Q + 4 and s.feeds[other].leaving, s.gone
        master = s.seat.index(0)
        for c in range(2):
            for k in range(80):
                j = max(0, k - Q)
                assert s.pairs[c][k] == "%s %s" % (h(s.pkts[master][j]), h(s.pkts[master ^ 1][j])), (who, c, k)


def case_leave(H):
    """After the glue's own quit (the session close, both consoles past its END barrier; link.c leave()) every packet says
    LEAD 0x80 and the runs the helper still bundles are stepped through, so the host's stop frame is reached at once.
    A session without a press or a close has no leave."""
    s = Session(H, 40, seed=8)
    s.play(60)
    s.check()
    assert not any(f.leaving for f in s.feeds), "a leave before the close"
    for c in range(2):
        st = kv(H("state %d" % c))
        assert st["leave"] == 0, st
        pkt = H("leave %d 1" % c).split()[0]                # the close: says it at once
        st2 = kv(H("state %d" % c))
        assert st2["leave"] == 1 and st2["run"] == st["rx_next"], (st, st2)    # every held bundle stepped through
        (got,) = sb.LsUpParser(W).feed(bytes.fromhex(pkt))
        assert got[0] == st2["run"] & 0xFF and got[3] & sb.LS_LEAD_LEAVE and got[3] & sb.LS_LEAD_RESET, got
        s.feeds[c].feed(bytes.fromhex(pkt))
        assert s.feeds[c].leaving, c                        # the helper's own feed takes it as our player leaving
        assert H("leave %d 0" % c) == " .", "nothing new: no packet"
        (got,) = sb.LsUpParser(W).feed(bytes.fromhex(H("leave %d 1" % c).split()[0]))     # said again (30 fields)
        assert got[0] == st2["run"] & 0xFF and got[3] & sb.LS_LEAD_LEAVE, got
        H("rx %d %s" % (c, h(sb.ls_down(st2["run"], bytes(2 * W), bytes(2 * W), W))))
        pkt = H("leave %d 0" % c).split()[0]                # a bundle came: the next run, still leaving
        (got,) = sb.LsUpParser(W).feed(bytes.fromhex(pkt))
        assert got[0] == (st2["run"] + 1) & 0xFF and got[3] & sb.LS_LEAD_LEAVE, got
        assert kv(H("state %d" % c))["run"] == st2["run"] + 1
    assert sb.LS_LEAD_LEAVE == 0x80


def lib_leave_paths(src):
    """link.c: A+B+C+Start on the game's port-1 pad (active high, 0x0F00) and the other console gone both start a
    leave; after the close the hang-up call goes to leave(), which bounds its wait for the helper's RESET (the call gone,
    or LEAVE_FIELDS), as the VBL task bounds any leave. Returns what is missing."""
    def body(head):
        return src.split(head, 1)[-1].split("\n}\n", 1)[0]
    run, hang, lv, vbl = (body(x) for x in ("static void __attribute__((noinline)) run_once(void)",
                                            "static u32 x_hangup(void)",
                                            "static void __attribute__((noreturn)) leave(void)",
                                            "static u32 x_vbl(void)"))
    need = {"run_once: the combo": "if ((REG16(WC2_PAD) & LS_LEAVE) == LS_LEAVE) {" in run,
            "run_once: the other gone": "if (t_gone >= GONE_RUNS)\n        leave_start();" in run,
            "the pad": "#define WC2_PAD      0x060FCFBCUL" in src,
            "LEAD": "#define LS_LEAVE_OF(pad) t_leave" in src,
            "x_hangup: if (t_closed) leave();": "if (t_closed)\n        leave();" in hang,
            "leave: run_leave": "run_leave(again)" in lv, "leave: the call gone": "ls_rd(LS_MSR) & 0x80" in lv,
            "leave: bounded": "LEAVE_FIELDS" in lv, "leave: rx (RESET)": "ls_rx();" in lv,
            "vbl: bounded": "if (t_leave && t_fields - t_leave_at >= LEAVE_FIELDS)\n        ls_sysres();" in vbl}
    return [k for k, v in need.items() if not v]


class Leave(unittest.TestCase):
    def test_the_combo_the_other_gone_and_the_close_all_leave(self):
        src = (HERE / "link.c").read_text()
        self.assertEqual(lib_leave_paths(src), [])
        for old, new, miss in (("if (t_closed)\n        leave();", "if (t_closed)\n        ls_sysres();",
                                "x_hangup: if (t_closed) leave();"),
                               ("if (t_gone >= GONE_RUNS)\n        leave_start();",
                                "if (t_gone >= GONE_RUNS)\n        ls_sysres();", "run_once: the other gone"),
                               ("& LS_LEAVE) == LS_LEAVE)", "& 0x0700) == 0x0700)", "run_once: the combo")):
            bad = src.replace(old, new, 1)
            self.assertNotEqual(bad, src)
            self.assertEqual(lib_leave_paths(bad), [miss])     # the check can fail


def case_down_lost(H):
    """Down bytes lost: the hook's STALL makes the helper go back; bundles come again, some twice."""
    s = Session(H, 280, seed=4, drop_down=(30, 31, 160, 400))
    s.play(200)
    s.check()
    assert sum(f.naks for f in s.feeds) > 0, [f.naks for f in s.feeds]     # the helper went back


CASES = (case_bundles, case_packets, case_seat, case_channel, case_leave, case_combo, case_peer_gone, case_clean,
         case_up_lost, case_delay, case_down_lost)


def run_cases(H, first=False):
    failed = []
    for case in CASES:
        try:
            case(H)
        except Exception as e:          # noqa: BLE001
            failed.append((case.__name__, repr(e)[:300]))
            if first:
                break
    return failed


@unittest.skipUnless(shutil.which("cc"), "no host cc")
class Logic(unittest.TestCase):
    def test_cases(self):
        H = Host()
        try:
            failed = run_cases(H)
        finally:
            H.close()
        self.assertEqual(failed, [])


# ----------------------------------------------------------------------------------------- disc and boot ---

BUILD = HERE / "build"
CUE, DISC = os.environ.get("WC2_CUE"), os.environ.get("WC2_DISC")
RETAIL_MD5 = "634edb3622c00b75f55bbcf8d377420e"
RC2_MD5 = "5c03a0c3748e338d2cadc5173dd3dbe6"           # the classic build: never an input


def mkwc2():
    sys.path.insert(0, str(HERE))
    import mkwc2 as m
    return m


def syms():
    return mkwc2().symbols(BUILD / "hook.sym")


def body(src, head):
    return src.split(head, 1)[1].split("\n}\n", 1)[0]


def site_tables(src=None):
    """sites.h: {table: (file, base, [(address, retail word, new: a symbol name or an int)])}."""
    src = src or (HERE / "sites.h").read_text()
    out = {}
    for m in re.finditer(r"/\* @table (\w+) (\S+) (0x[0-9A-Fa-f]+) \*/(.*?)/\* @end \*/", src, re.S):
        rows = [(int(a, 16), int(o, 16), int(v, 16) if v.startswith("0x") else v)
                for a, o, v in re.findall(r"TS\((0x[0-9A-Fa-f]+), (0x[0-9A-Fa-f]+), (\w+)\)", m.group(4))]
        out[m.group(1)] = (m.group(2), int(m.group(3), 16), rows)
    return out


def fake_ip():
    """A retail-shaped system IP: the header, the USA area block, the AIP and its literal, zero tail (16 sectors)."""
    m = mkwc2()
    ip = bytearray(0x8000)
    ip[0:16] = b"SEGA SEGASATURN "
    ip[0x40] = ord("U")
    struct.pack_into(">II", ip, 0xE0, 0x1000, 0)
    struct.pack_into(">I", ip, 0xF0, m.EXE)
    ip[0x100:0x110] = b"\x11" * 16                      # the security code
    ip[0xE00:0xE20] = m.AREAS[0x40:0x60]
    ip[0xE20:0xE28] = m.AIP_JUMP
    struct.pack_into(">I", ip, 0xE28, m.EXE)
    return bytes(ip)


def fake_sym(m, image=0x9000, n2=0x300):
    return {"_hook_start": m.HOOK_BASE, "_XB_LIB_BASE": m.HOOK_BASE + 0x100, "_image_end": m.HOOK_BASE + image,
            "_hook_end": m.HOOK_BASE + image + 0x8000, "_text2": m.TEXT2, "_hook_boot": m.TEXT2 + 0x200,
            "_text2_end": m.TEXT2 + n2, "_wc2_hookfile": m.TEXT2 + n2 - 12}


class Retail(unittest.TestCase):
    """mkwc2.py makes the disc from the vanilla Redump Track 01 only, never from RC2 or another build."""

    def test_only_the_redump_track01(self):
        m = mkwc2()
        self.assertEqual(m.RETAIL_MD5, RETAIL_MD5)
        m.check_source(RETAIL_MD5)
        for other in (RC2_MD5, "0" * 32):
            with self.assertRaises(SystemExit):
                m.check_source(other)
        src = (HERE / "mkwc2.py").read_text()
        for gone in ("--force", "--rc2", "RC2_"):
            self.assertNotIn(gone, src, gone)

    def test_the_hook_is_its_own_file(self):
        m = mkwc2()
        sym = fake_sym(m)
        tail = bytes(range(1, 0xF1)) * 0x40
        self.assertEqual(m.hook_file(tail, sym), tail + bytes(0x9000 - len(tail)))
        for bad in (dict(sym, _hook_start=0x002D0000), dict(sym, _hook_end=0x002FF004),
                    dict(sym, _XB_LIB_BASE=0x002D0400)):
            with self.assertRaises(SystemExit):
                m.hook_file(tail, bad)
        with self.assertRaises(SystemExit):                     # longer than its link map
            m.hook_file(tail + bytes(0x9000), sym)

    def test_wc2ip_is_the_retail_ip_with_hook_boot(self):
        m = mkwc2()
        ip = fake_ip()
        m.RETAIL_IP_MD5 = hashlib.md5(ip).hexdigest()           # the fake stands in for the Redump IP here
        sym = fake_sym(m)
        t2 = b"\x00\x09" * 0x17A + bytes(12)
        k = m.wc2_ip(ip, t2, sym, 262400, 0x9000, 0x89ABCDEF)
        self.assertEqual(len(k), 0x2000)
        self.assertEqual(m.u32(k, 0xE28), sym["_hook_boot"])
        o = m.TEXT2 - 0x06002000
        self.assertEqual(o, 0x1000)
        d = sym["_wc2_hookfile"] - 0x06002000
        self.assertEqual(k[o:d], t2[:d - o])
        self.assertEqual(struct.unpack(">III", k[d:d + 12]), (262400, 0x9000, 0x89ABCDEF))
        self.assertEqual(k[0x1FF8:], bytes(8))                  # the mailbox: the front end writes it
        diff = [i for i in range(0x1000) if k[i] != ip[i]]
        self.assertTrue(diff and set(diff) <= {0xE28, 0xE29, 0xE2A, 0xE2B}, diff)   # the retail IP but the AIP's literal
        with self.assertRaises(SystemExit):                     # the descriptor's home is not zero in the build
            m.wc2_ip(ip, t2[:-1] + b"\x01", sym, 1, 1, 1)
        for at, v in ((0xE28, 0x06004004), (0xF0, 0x06008000), (0x800, m.EXE)):   # the AIP, first read, a 2nd
            bad = bytearray(ip)
            struct.pack_into(">I", bad, at, v)
            m.RETAIL_IP_MD5 = hashlib.md5(bad).hexdigest()
            with self.assertRaises(SystemExit):
                m.wc2_ip(bytes(bad), t2, sym, 1, 1, 1)
        m.RETAIL_IP_MD5 = hashlib.md5(ip).hexdigest()
        with self.assertRaises(SystemExit):                     # .text2 linked elsewhere
            m.wc2_ip(ip, t2, dict(sym, _text2=m.TEXT2 + 0x100), 1, 1, 1)
        long2 = bytes(0xFFC)                                    # .text2 up to 0x06003FFC: on the mailbox
        with self.assertRaises(SystemExit):
            m.wc2_ip(ip, long2, dict(sym, _text2_end=0x06003FFC, _wc2_hookfile=0x06003FF0), 1, 1, 1)
        m.wc2_ip(ip, long2[:-4], dict(sym, _text2_end=0x06003FF8, _wc2_hookfile=0x06003FEC), 1, 1, 1)    # the last fit
        with self.assertRaises(SystemExit):                     # not the Redump IP
            m.wc2_ip(ip[:0x1FF] + b"\x01" + ip[0x200:], t2, sym, 1, 1, 1)

    def test_system_ip_boots_every_region_into_the_loader(self):
        m = mkwc2()
        ip = fake_ip()
        m.RETAIL_IP_MD5 = hashlib.md5(ip).hexdigest()
        s = m.system_ip(ip)
        self.assertEqual(len(s), 0x8000)
        self.assertEqual(s[0x40:0x50], b"JTUBKAEL".ljust(16))
        self.assertEqual((m.u32(s, 0xE0), m.u32(s, 0xF0)), (0x1000, 0x00280000))
        self.assertEqual(s[0x100:0xE00], ip[0x100:0xE00])
        areas = [s[0xE00 + 0x20 * k:0xE20 + 0x20 * k] for k in range(8)]
        self.assertTrue(all(a[:8] == b"\xa0\x0e\x00\x09For " for a in areas))
        self.assertEqual(areas[2], ip[0xE00:0xE20])             # U, as the retail disc has it
        self.assertEqual(s[0xF00:0xF0C], bytes.fromhex("d001402b0009000900280000"))
        self.assertEqual(s[0xF0C:], bytes(0x8000 - 0xF0C))
        hdr = [i for i in range(0x100) if s[i] != ip[i]]
        self.assertTrue(all(0x40 <= i < 0x50 or 0xF0 <= i < 0xF4 for i in hdr), hdr)
        bad = bytearray(ip)
        bad[0xE08:0xE0B] = b"JAP"
        m.RETAIL_IP_MD5 = hashlib.md5(bad).hexdigest()
        with self.assertRaises(SystemExit):
            m.system_ip(bytes(bad))

    def test_hook_split(self):
        m = mkwc2()
        sym = fake_sym(m, 0x100, 0x40)
        tail, t2 = m.split_hook(bytes(0xF0) + b"\x01" * 0x40, sym)
        self.assertEqual((len(tail), t2), (0xF0, b"\x01" * 0x40))
        with self.assertRaises(SystemExit):
            m.split_hook(bytes(0x200), sym)

    @unittest.skipUnless(CUE, "needs WC2_CUE (the Redump cue)")
    def test_the_retail_cue(self):
        m = mkwc2()
        self.assertEqual(mkdisc.track01_md5(CUE), RETAIL_MD5)
        f = m.read_files(CUE, ["1.BIN", "2.BIN"])
        self.assertEqual(hashlib.md5(f["1.BIN"]).hexdigest(), m.EXE_MD5)
        self.assertEqual(hashlib.md5(f["2.BIN"]).hexdigest(), m.BIN2_MD5)
        self.assertEqual(f["2.BIN"][0xB0720:], bytes(len(f["2.BIN"]) - 0xB0720))    # all zero past the cap and more
        r = m.listing(CUE)
        self.assertEqual(r["1.BIN"][2], 2)                      # the root's first file: our launcher loads it
        self.assertEqual(r["DATA"][2], m.DATA_FID)              # 1.BIN's GFS_LoadDir(7)


class Sites(unittest.TestCase):
    """sites.h: LikeAGFeld's 38 game words of 1.BIN and 10 of 2.BIN (RC2's list; his FID1 word is not needed: the game
    directory keeps the retail root's records, so DATA stays file id 7) and the two that cap 2.BIN's load and put
    2.BIN's words in. Every word's retail value is the retail file's; every new value a symbol of the built hook."""

    def test_the_tables(self):
        t = site_tables()
        self.assertEqual(sorted(t), ["wc2_sites_1bin", "wc2_sites_2bin"])
        f1, b1, one = t["wc2_sites_1bin"]
        f2, b2, two = t["wc2_sites_2bin"]
        self.assertEqual((f1, b1, len(one), f2, b2, len(two)), ("1.BIN", 0x06004000, 40, "2.BIN", 0x00200000, 10))
        self.assertEqual(one[-2:], [(0x0604B27C, 0x06041EBC, "wc2_bin2_open"),
                                    (0x0604B298, 0x06041EA0, "wc2_bin2_close")])
        self.assertNotIn(0x0604B1F0, [a for a, _, _ in one])    # FID1: not on this disc
        self.assertEqual([v for _, _, v in one if isinstance(v, int)], [0x060EAD05])
        for a, o, v in one + two:
            self.assertEqual(a % 4, 0, hex(a))
        self.assertEqual(len({a for a, _, _ in one + two}), 50)
        sys.path.insert(0, str(REPO / "tools"))
        import oldnet
        got = [(f, b, a) for g, f, b, a, w in oldnet.ram_sites() if g == "warcraft-ii"]
        self.assertEqual(len(got), 50)
        self.assertTrue(all(b == (0x06004000 if f == "1.BIN" else 0x00200000) for f, b, _ in got))

    @unittest.skipUnless((BUILD / "hook.sym").exists(), "needs build/ (build.sh)")
    def test_every_new_word_is_a_hook_symbol(self):
        sym = syms()
        for _, _, rows in site_tables().values():
            for a, o, v in rows:
                if isinstance(v, str):
                    self.assertIn("_" + v, sym, v)
                    self.assertTrue(0x002D0100 <= sym["_" + v] < sym["_image_end"], v)

    @unittest.skipUnless(CUE, "needs WC2_CUE (the Redump cue)")
    def test_every_retail_word_is_the_retail_files(self):
        m = mkwc2()
        f = m.read_files(CUE, ["1.BIN", "2.BIN"])
        for name, (fn, base, rows) in site_tables().items():
            for a, o, _ in rows:
                self.assertEqual(struct.unpack_from(">I", f[fn], a - base)[0], o, "%s %08X" % (name, a))


class Boot(unittest.TestCase):
    """hook_boot: the retail AIP jumps to it in place of 1.BIN (our launcher loaded the retail 1.BIN); it takes the
    mailbox, zeroes low RAM, reads HOOK.BIN and checks its CRC, puts 1.BIN's words in RAM and enters 1.BIN. The 2.BIN
    load is capped at 0xD0000 bytes on its open; its words go in on its close."""

    def test_order(self):
        src = (HERE / "boot.c").read_text()
        b = body(src, "void T2 hook_boot(void)")
        at = [b.find(x) for x in ("MAILBOX_IP[0]", "*p = 0;", "cdb_read(", "cdb_crc32(", "EXECDMP_VEC();",
                                  "link_mailbox[1] = seed;", "g_apply()", "g_exe();")]
        self.assertTrue(all(a >= 0 for a in at) and at == sorted(at), at)
        self.assertIn('#include "cdboot.h"', src)
        o = body(src, "u32 wc2_bin2_open(u32 a0, u32 a1, u32 a2, u32 a3)")
        self.assertTrue(0 <= o.find("r = g_fopen(") < o.find("BIN2_LEFT = BIN2_CAP;"), o)
        self.assertIn("#define BIN2_CAP      0xD0000UL", src)
        self.assertIn("#define BIN2_LEFT     (*(volatile u32 *)0x060D3188UL)", src)
        c = body(src, "u32 wc2_bin2_close(u32 a0, u32 a1, u32 a2, u32 a3)")
        self.assertTrue(0 <= c.find("r = g_fclose(") < c.find("wc2_apply(wc2_sites_2bin"), c)
        for f in (o, c):
            self.assertTrue(f.lstrip("{\n ").startswith("u32 r;\n    WC2_MAC_SAVE;") and
                            "WC2_MAC_RESTORE;\n    return r;" in f, f[:80])
        a = body(src, "static u32 wc2_apply(const struct wc2_site *t, u32 n)")
        self.assertTrue(0 <= a.find("!= t[i].orig") < a.find("= t[i].val"), a)    # every word checked, then written

    def test_the_zeroed_low_ram_never_holds_the_launch_stack(self):
        """hook_boot zeroes low RAM on the stack the AIP was entered with: our launcher's (launch.c enter_ip sets r15 to
        0x06002000 before the IP's code; measured on the rig: hook_boot's frame at 0x06001FE4, SP 0x06002000 at entry).
        Its frame and calls stay below that in high RAM, never inside the zeroed range."""
        src = (HERE / "boot.c").read_text()
        lo = int(re.search(r"#define LWRAM_LO\s+(0x[0-9A-Fa-f]+)", src).group(1), 16)
        hi = int(re.search(r"#define LWRAM_HI\s+(0x[0-9A-Fa-f]+)", src).group(1), 16)
        enter = (REPO / "sb" / "launch.c").read_text().split("enter_ip(void)", 1)[1].split("\n}\n", 1)[0]
        self.assertIn('"mov.l  1f, r15', enter)
        sp = int(re.search(r'"1: \.long (0x[0-9A-Fa-f]+)', enter).group(1), 16)
        self.assertEqual((lo, hi, sp), (0x00200000, 0x00300000, 0x06002000))
        self.assertFalse(lo <= sp - 0x400 < hi or lo < sp <= hi, hex(sp))    # 1 KB below the SP: hook_boot's depth

    @unittest.skipUnless((BUILD / "hook.lst").exists(), "needs build/ (build.sh)")
    def test_built(self):
        sym = syms()
        self.assertEqual((sym["_text2"], sym["_hook_start"], sym["_XB_LIB_BASE"], sym["_lib_fixed"]),
                         (0x06003000, 0x002D0100, 0x002D0200, 0x002D0400))
        self.assertLessEqual(sym["_text2_end"], 0x06003FF8)
        self.assertTrue(sym["_text2"] <= sym["_hook_boot"] < sym["_text2_end"])
        self.assertLessEqual(sym["_lib_end"], 0x002D2600)
        self.assertLessEqual(sym["_image_end"], sym["_hook_end"])
        self.assertLessEqual(sym["_hook_end"], 0x002FF000)
        for s in ("_cdb_read", "_cdb_crc32", "_cdb_cmd", "_cdb_wait", "_cdf_line", "_wc2_hookfile"):     # what runs before the image
            self.assertTrue(sym["_text2"] <= sym[s] < sym["_text2_end"], s)
        self.assertEqual(sym["_wc2_hookfile"] + 12, sym["_text2_end"])
        for s in ("_xb_exchange", "_xb_get_info", "_xb_vbl_task", "_xb_init_net"):          # link.c's span
            self.assertTrue(sym["_XB_LIB_BASE"] <= sym[s] < sym["_lib_end"], s)
        self.assertTrue(0x002D2600 <= sym["_xb_frontend_names"] < sym["__xbp_data_end"])    # the span sum skips it
        self.assertEqual([ln for ln in (BUILD / "hook.sym").read_text().splitlines() if " U " in ln], [])


class Online(unittest.TestCase):
    def test_the_entry(self):
        src = (REPO / "tools" / "mkonline.py").read_text()
        e = src.split('"SBWC2": Game(', 1)[1].split("\n}", 1)[0].split("\n    # ", 1)[0]
        self.assertIn('"%s"' % RETAIL_MD5, e)
        self.assertIn('("warcraft-ii/mkwc2.py", "wc2", [])', e)
        self.assertIn('"--mailbox", "06003FFC"', e)
        self.assertTrue(e.rstrip().endswith("None),"), e[-40:])
        for gone in ("rc2", "RC2", "classic build"):
            self.assertNotIn(gone, e, gone)
        self.assertNotIn("rc2", src.lower())
        sys.path.insert(0, str(REPO / "tools"))
        import mkonline
        self.assertTrue(mkonline.GAMES["SBWC2"].retail)
        self.assertEqual(mkonline.patch_args("SBWC2"), ["--loader", mkonline.LOADER])


def touches_mac(asm):
    """Lines of the compiler's own assembly that multiply or touch MACH/MACL (a disassembly would also decode literal
    pools as instructions). The glue keeps MACL across calls into link.c."""
    ops = ("mul.", "muls.", "mulu.", "dmuls.", "dmulu.", "mac.")
    return [ln.strip() for ln in asm.splitlines()
            if ln[:1] in (" ", "\t") and (ln.strip().startswith(ops) or "mach" in ln or "macl" in ln)]


@unittest.skipUnless((BUILD / "link.s").exists(), "needs build/ (build.sh)")
class NoMultiply(unittest.TestCase):
    def test_link_never_touches_mach_or_macl(self):
        self.assertEqual(touches_mac((BUILD / "link.s").read_text()), [])
        self.assertEqual(touches_mac("\tmul.l\tr1,r2\n\tsts\tmacl,r0\n"), ["mul.l\tr1,r2", "sts\tmacl,r0"])  # can fail


BANNED = re.compile(r"xband|catapult|\bdts\b|nov96|h2h|xblib|\bxos\b|\bjoe\b|/rally", re.I)


def old_names(root):
    hits = []
    for p in sorted(root.rglob("*")):
        if p.is_file() and not {"build", "__pycache__"} & set(p.parts) and p.name != "test_wc2.py":
            for i, ln in enumerate(p.read_text(errors="replace").splitlines(), 1):
                if BANNED.search(ln):
                    hits.append("%s:%d" % (p.relative_to(root), i))
    return hits


class Names(unittest.TestCase):
    """Nothing here names the old network code or its kit (repository rule)."""

    def test_no_old_names(self):
        self.assertEqual(old_names(HERE), [])
        self.assertTrue(BANNED.search("the XBAND OS") and BANNED.search("XBLIBNET") and not BANNED.search("dtsx"))


@unittest.skipUnless(DISC and CUE and (BUILD / "hook.sym").exists(),
                     "needs WC2_CUE (the Redump cue), WC2_DISC (the SBWC2 cue mkonline.py made) and build/")
class Layout(unittest.TestCase):
    """The built disc against the retail one: no retail file written."""

    @classmethod
    def setUpClass(cls):
        cls.m = mkwc2()
        cls.sym = syms()
        cls.retail = cls.m.listing(CUE)
        cls.built = cls.m.listing(DISC)

    def test_every_retail_file_in_wc2_at_its_lba(self):
        r, b = self.retail, self.built
        self.assertEqual(sorted(n for n in b if n.startswith("WC2/")), sorted("WC2/" + n for n in r))
        for n in r:
            self.assertEqual(b["WC2/" + n], r[n], n)            # LBA, size and record number
        self.assertEqual((b["WC2/1.BIN"][2], b["WC2/DATA"][2]), (2, 7))

    def test_no_retail_file_written(self):
        names = [n for n in self.retail if n != "DATA"]
        r = self.m.read_files(CUE, names)
        b = self.m.read_files(DISC, ["WC2/" + n for n in names])
        for n in names:
            self.assertEqual(hashlib.md5(b["WC2/" + n]).digest(), hashlib.md5(r[n]).digest(), n)
        self.assertIn("1.BIN", names)
        self.assertIn("2.BIN", names)

    def test_ip_boot_ip_and_hook(self):
        m = self.m
        f = m.read_files(DISC, ["WC2IP.BIN", m.HOOK_NAME, "0"])
        tail, t2 = m.split_hook((BUILD / "hook.bin").read_bytes(), self.sym)
        hf = m.hook_file(tail, self.sym)
        self.assertEqual(f[m.HOOK_NAME], hf)
        t1 = mkdisc.Track(Path(CUE).parent / mkdisc.parse_cue(CUE)[0])
        ip = b"".join(t1.user(n) for n in range(16))
        self.assertEqual(f["WC2IP.BIN"], m.wc2_ip(ip, t2, self.sym, self.built[m.HOOK_NAME][0], len(hf),
                                                  zlib.crc32(hf)))
        d = mkdisc.Track(Path(DISC).parent / mkdisc.parse_cue(DISC)[0])
        self.assertEqual(b"".join(d.user(n) for n in range(16)), m.system_ip(ip))
        self.assertEqual(f["0"], (REPO / "sb" / "build" / "loader.bin").read_bytes())
        root = [n for n in self.built if "/" not in n]
        self.assertEqual(sorted(root), sorted(["0", "AETHER", "AETHER.DSC", "COVER.BIN", "HOOK.BIN", "WC2IP.BIN",
                                               "WC2"]))

    def test_audio_track_untouched(self):
        r, b = mkdisc.parse_cue(CUE), mkdisc.parse_cue(DISC)
        self.assertEqual(len(r), len(b))
        for x, y in zip(r[1:], b[1:]):
            self.assertEqual(hashlib.md5(Path(CUE).parent.joinpath(x).read_bytes()).digest(),
                             hashlib.md5(Path(DISC).parent.joinpath(y).read_bytes()).digest())


if __name__ == "__main__":
    unittest.main()
