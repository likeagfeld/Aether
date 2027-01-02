#!/usr/bin/env python3
"""One console's lockstep session in Beetle, in process: a --plain disc built with the HARNESS=1 hook (a RAM mailbox at
0x06002800 in place of the UART), the helper's own host relay and feed (helper/sbhelper.py) in place of the call. What
is a game's own (its hook's places, scripted presses, the memory compared) is in games/, a file each. Seat 1 is this
console (Beetle pad 1, scripted); the other seats are bots (Death Tank: --seats, 2-7).

  RIG=<kit> $RIG/.venv/bin/python lsharness.py GAME PLAIN.cue OUT [--delay 6] [--runs 3000] [--jitter 0.2]
                                                                  [--window 2] [--rare] [--save FILE]

--jitter: the fraction of fields the Saturn is sent nothing; --window: the helper's queue for it (a small one makes it
wait). --rare: the helper never asks for a pad every run (a slow line). --save: a SAV1 shared save (sav1()) put in
place before the hook boots; --bup: this console's internal backup RAM at power on (bup_image()), and OUT/bup-after.bin
at the end. Prints a JSON summary line last; "pad_bad" counts runs whose pad as the helper rebuilt it
differs from the pad the hook took (the hook logs it, HARNESS only).
"""

import argparse
import ctypes
import json
import random
import re
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SWB = HERE.parent
sys.path.insert(0, str(SWB / "helper"))
sys.path.insert(0, str(SWB / "patches" / "bomberman"))
import sbhelper as sb  # noqa: E402
from games import DYN_NOISE, GAMES, HELD_FIX, LOGIC, SCRIPTED_ONLY, SCRIPTS  # noqa: E402
from games import astal, blast_chamber as bc, burning_rangers as br  # noqa: E402
from games import radiant_silvergun as rsg, street_fighter_alpha as sfa  # noqa: E402
from games.common import dh_pad, DIRS, mash_bits, mash_local  # noqa: E402

MB = 0x06002800             # hook.c HARNESS: rx head, rx tail, tx head; rx ring +0x10, tx ring +0x90, pad log +0xD0,
                            # hold flags +0x150
RX_NEXT = {2: 32, 4: 36}    # lsnet.h's S.rx_next, by pad width
# --plant stub: 0x152 longs at 0x06002800 summing to OM_IGR_SEAL 0xFFFFFFA5, and at 0x060003C0 a guard that sums them as
# menu/launcher/igrguard.c does, stores the sum at 0x060003FC and "STUB" (sealed: the stub's path) or "SRES" (its SYSRES
# fallback) at 0x060003F8, then spins
IGR_HOME = b"".join(struct.pack(">I", (0x49470000 + i * 0x01010101) & 0xFFFFFFFF) for i in range(0x151))
IGR_HOME += struct.pack(">I", (0xFFFFFFA5 - sum(struct.unpack(">337I", IGR_HOME))) & 0xFFFFFFFF)


def igr_seal(img):
    """menu/launcher/igrcheck.c om_igr_seal: the image's last long makes its 0x152 longs sum to 0xFFFFFFA5."""
    w = list(struct.unpack(">338I", img[:0x548]))
    w[-1] = (0xFFFFFFA5 - sum(w[:-1])) & 0xFFFFFFFF
    return struct.pack(">338I", *w)


IGR_CHECK = bytes.fromhex("d108930de000621643108ffc302cd1061101d20688a58900d2052122affe000901520009"
                          "06002800060003f85354554253524553")   # no PC-relative load in a delay slot (Beetle reads the wrong word)
IGR_WATCH = (0x06002800, 0x06002D48)
IGR_GUARD_PAD = b"GRD!" * 14            # the guard's bytes past IGR_CHECK, to its marks (0x060003F8)
HOME_AFTER = 30                         # fields run after the guard is entered (--home)


class Uart(ctypes.Structure):
    """The core's 16550 at 0x25895001 (rig/beetle-uart.patch): rx is the line to the Saturn, tx from it."""
    _fields_ = [("rxh", ctypes.c_uint32), ("rxt", ctypes.c_uint32), ("txh", ctypes.c_uint32), ("on", ctypes.c_uint32),
                ("rx", ctypes.c_uint8 * 4096), ("tx", ctypes.c_uint8 * 4096)]


class Home:
    """--home: the planted stub home and guard compared with RAM after every field; the write watch names who wrote
    (each writer's first and last field). After the guard is entered the console runs HOME_AFTER fields more: the real
    stub runs from the home, so a second CPU still writing there then is a failure too."""

    def __init__(self, h):
        c = h.s.core
        c.watch_log.restype = ctypes.c_void_p
        c.watch_count.restype = ctypes.c_uint32
        self.h, self.planted, self.first_break, self.breaks, self.who = h, False, None, 0, {}
        self.left, self.after, self.after_broken = None, 0, 0

    def plant(self):
        s = self.h.s
        s.poke(0x060003C0, (IGR_CHECK + IGR_GUARD_PAD)[:0x38] + bytes(8))
        self.guard = s.peek(0x060003C0, 0x38)
        self.planted = True
        self.arm()

    def arm(self):
        self.h.s.core.watch_set(ctypes.c_uint32(IGR_WATCH[0]), ctypes.c_uint32(IGR_WATCH[1]))

    def tick(self):
        if not self.planted:
            return
        h, c = self.h, self.h.s.core
        run = h.state()["run"] if h.armed else -1
        n = c.watch_count()
        if n:
            raw = ctypes.string_at(c.watch_log(), n * 28)
            for i in range(n):
                pc, pr, wa, _, cpu, sz, _ = struct.unpack_from("<7I", raw, i * 28)
                k = (cpu, pc, pr if pc >> 24 not in (0xDA, 0x5C) else 0)    # a DMA's PR is its source: one entry
                w = self.who.setdefault(k, dict(run=run, field=h.fields, n=0, lo=wa, hi=wa, src=pr))
                w["n"] += 1
                w["last"] = h.fields
                w["lo"], w["hi"] = min(w["lo"], wa), max(w["hi"], wa + sz - 1)
            self.arm()
        if self.left:
            self.after += 1
            self.after_broken += h.s.peek(IGR_WATCH[0], len(IGR_HOME)) != IGR_HOME
            return
        if h.s.peek(IGR_WATCH[0], len(IGR_HOME)) != IGR_HOME:
            self.breaks += 1
            if self.first_break is None:
                self.first_break = dict(run=run, field=h.fields)
                print("home broken at run %d field %d" % (run, h.fields), flush=True)
        if h.s.peek(0x060003F8, 4) in (b"STUB", b"SRES"):
            self.left = dict(run=run, field=h.fields)

    def report(self):
        s = self.h.s
        mark = s.peek(0x060003F8, 4)
        w = struct.unpack(">338I", s.peek(IGR_WATCH[0], 0x548))
        return dict(planted=self.planted, mark=mark.decode() if mark in (b"STUB", b"SRES") else None,
                    sum="%08X" % (sum(w) & 0xFFFFFFFF), intact=s.peek(IGR_WATCH[0], 0x548) == IGR_HOME,
                    guard_ok=self.planted and s.peek(0x060003C0, 0x38) == self.guard,
                    cell_ok=s.peek(0x0600026C, 4) == bytes.fromhex("060003c0"), first_break=self.first_break,
                    broken_fields=self.breaks, left_run=self.left and self.left["run"],
                    left_field=self.left and self.left["field"], after=self.after, after_broken=self.after_broken,
                    writers=[dict(cpu=k[0], pc="%08X" % k[1], pr="%08X" % v["src"], run=v["run"], field=v["field"], n=v["n"],
                                  last=v["last"], lo="%08X" % v["lo"], hi="%08X" % v["hi"])
                             for k, v in sorted(self.who.items(), key=lambda x: x[1]["field"])])


CANARY = None                   # --canary LO:HI: laid at seed() (the IP with the hook in RAM), read back at the end


def canary_pattern(lo, hi):
    return b"".join(struct.pack(">I", ((a * 0x9E3779B1) ^ 0x5AC3) & 0xFFFFFFFF) for a in range(lo, hi, 4))


PLANT = None                    # --plant lite|guard: what sits at 0x060003C0 before the hook boots (the three launches)
LITE_STUB = bytes.fromhex("d10c411ee603c463c8018bfcc461c8208901e040c001c463c8018ffce001c063"
                          "e00dc01fe340432843108bfd46108bea000b000920100000")    # sb/igrkeep.c igr_lite_stub, 56 B


SAVE_ADDR = 0x06003A58


class Harness:
    def __init__(self, game, cue, out, delay, jitter=0.0, window=None, rare=False, seed=1, cache="full", seats=2,
                 bdir=None, uart=False, home=False):
        from beetle import Saturn       # the kit's venv (PIL); the tests only call run()
        global MB, SAVE_ADDR
        self.g = GAMES[game]
        self.game = game
        MB, SAVE_ADDR = self.g.get("mb", 0x06002800), self.g.get("save", 0x06003A58)
        self.seats = seats
        self.s = Saturn(cue, out, pads=1, cache=cache, cart=self.g.get("cart", "None"))
        bdir = Path(bdir) if bdir else SWB / "patches" / self.g["dir"] / "build-harness"
        sym = dict((l.split()[2], int(l.split()[0], 16)) for l in (bdir / "hook.sym").read_text().splitlines()
                   if len(l.split()) == 3)
        MB = sym.get(MB, MB)
        self.mb = MB
        self.hook = (bdir / "hook.bin").read_bytes()
        self.S = sym["_S"]
        self.uart = None
        if uart:                        # the release hook: the core's UART in the mailbox's place
            self.s.core.watch_uart.restype = ctypes.c_void_p
            self.uart = Uart.from_address(self.s.core.watch_uart())
            self.uart.on = 1
        self.home = Home(self) if home else None
        self.fields = self.leave_at = 0
        self.sub = 0.0                  # seconds into the field: the helper's pump wakes within it (pump)
        self.ring_max = 0               # the most bytes the rx ring held for the hook
        self.width = self.g.get("width", 2)        # bytes per pad (lsnet LS_PADW)
        self.relay = sb.LsRelay(seats, delay, clock=lambda: 0.0, width=self.width)
        self.relay.consoles = {0}
        self.feed = sb.LsFeed(0, seats, delay, clock=lambda: self.fields * sb.LS_FIELD_S + self.sub, width=self.width)
        if window:
            self.feed.queue = self.feed.queue_v2 = window
        if rare:
            self.feed.trips.want_every = lambda: False
        self.jitter, self.rng = jitter, random.Random(seed)
        self.tx = 0
        self.bot_next = 0
        self.local = None               # by run: seat 1's pad in place of the console's own (an A/B needs equal input)
        self.bot = SCRIPTS[game][1] if game in SCRIPTS else (lambda f, seat=1: 0x8000 if (f >> 7) & 1 else 0)
        if game == "gh":                # its lockstep starts at the intro movie: seat 2 skips it
            self.bot = lambda f, seat=1: 0x0800 if 100 <= f < 104 else 0x8000 if (f >> 7) & 1 else 0
        if game == "ast":
            astal.AST.update(h=self, t0=None, b0=None, still=0, cam=None)
        self.seeded = False
        self.armed = False
        self.taken = {}             # run -> the pad the hook took (its log)
        self.rebuilt = {}           # run -> the pad the helper rebuilt from the packets
        self.last_run = 0
        self.up = sb.LsUpParser(self.width)
        self.up_bytes = self.down_bytes = 0     # the line's bytes each way (up: the hook's, down: the helper's)
        self.stick_up = self.stick_match = 0    # runs whose up pad had a stick; ... equal to the script's (by run)
        self.stick_runs = []
        self.stall_run, self.wait_ends = None, 0     # wait_ends: a packet for the run just waited on, without STALL
        self.snap = None                # every run's work RAM hashed while the hook holds
        self.dump_at = set()            # runs whose whole work RAM is written beside the screenshots
        self.logic = None               # [logic_hash() at each held step], with --logic
        self.hold_at, self.held = set(), {}
        self.late_save = None           # a save the plain boot's BIOS first-read call would clear: kept until hook_boot
        self.mortal = False             # HELD_FIX's lives hold off: game over and continue
        self.as_seat = 0                # the seat this console's pad plays (--as-seat)
        self.br_voice, self.br_voice_at = 1, -10000     # Burning Rangers: the console's voice bits, its line's start
        self.br_own_end = self.br_own_pos = None        # ... and when this console's own line ended / passed its point
        self.watch = None
        self.hold_waits = []            # --hold-wait: [run, fields, line], the next first
        self.held_for, self.gate, self.gating = 0, None, False
        self.checks = {}                # run: the check the hook sent for it
        self.hold_log = []              # per hold done: [run, fields, line, the field its wait began, ... ended]
        self.pool = {}                  # br: pool_note

    def watched(self, specs):
        """--fwatch / --runlog: each ADDR:N ([ADDR]:N through the long at ADDR) as hex, "?" outside Work RAM."""
        out = []
        for w in specs:
            ad, n = w.split(":")
            at = self.u32(int(ad[1:-1], 16)) if ad[0] == "[" else int(ad, 16)
            out.append(self.s.peek(at, int(n)).hex() if 0x00200000 <= at < 0x06100000 else "?")
        return out

    def u32(self, a):
        return int.from_bytes(self.s.peek(a, 4), "big")

    def state(self):
        b = self.s.peek(self.S, 6)
        return dict(run=int.from_bytes(b[0:4], "big"), seats=b[4], armed=b[5])

    def seed(self, save=None):
        """Once the IP (with the hook) is in RAM and before the hook reads it: START's seed for two seats."""
        if self.seeded or self.s.peek(self.g["hook_base"], 16) != self.hook[:16]:
            return
        mb = self.g["mailbox"]
        self.s.poke(mb, (0x1234567).to_bytes(4, "big") + sb.ls_start_seed(self.seats, self.width).to_bytes(4, "big"))
        if save:
            self.s.poke(SAVE_ADDR, save)
            self.late_save = save if self.g.get("late_save") else None
        if PLANT == "lite":             # sb/igrkeep.c igr_lite_mark: no Aether guard, the switchboard's mark and stub
            self.s.poke(0x060003C0, struct.pack(">II", 0x4C495445, 0xB3B6ABBA) + LITE_STUB)
        elif PLANT == "guard":          # an Aether guard stand-in: SYS_EXECDMP's cell at it; it marks GUAR and stops
            self.s.poke(0x060003C0, bytes.fromhex("d103d0042102affe0009000900000000") +
                        struct.pack(">II", 0x060003F8, 0x47554152))
            self.s.poke(0x0600026C, struct.pack(">I", 0x060003C0))
        elif PLANT == "stub":           # Aether's sealed stub home (menu/launcher/igr.h) and a guard that checks the seal as
            self.s.poke(0x06002800, IGR_HOME)   # igrguard.c does; it marks STUB (sealed) or SRES (its SYSRES fallback)
            self.s.poke(0x060003C0, IGR_CHECK)
            self.s.poke(0x0600026C, struct.pack(">I", 0x060003C0))
            if self.home:
                self.home.plant()
            print("stub planted at field %d" % self.fields, flush=True)
        if CANARY:                      # --canary: an address pattern from here to the end (canary_pattern)
            self.s.poke(CANARY[0], canary_pattern(*CANARY))
            print("canary laid at field %d" % self.fields, flush=True)
        self.s.poke(MB, bytes(0x152))
        if not self.uart:
            self.s.poke(MB, bytes(0x152))
            self.s.poke(MB + 0x160, b"\0")       # --bup-slow's count
        if self.game == "wh" and not self.uart:
            self.s.poke(MB + 0x1F0, bytes(4))     # hook.c: the phase test's late-step spin (rig/whphase.py)
        self.seeded = True

    def pump(self):
        st = self.state()
        if not self.armed:              # Megamix's S is IP code until hook_boot zeroes it
            if not (self.seeded and st["armed"] == 1 and st["seats"] == self.seats and
                    (self.g.get("late_arm") or not self.u32(self.g["mailbox"] + 4))):
                return st
        self.armed = True
        log = self.s.peek(MB + 0xD0, 128) if not self.uart else b""
        for r in () if self.uart else range(max(self.last_run, st["run"] - 63), st["run"] + 1):     # the log holds 64 runs
            k = (r & 63) * 2
            self.taken[r] = int.from_bytes(log[k:k + 2], "big")
        self.last_run = max(self.last_run, st["run"] - 1)
        head = self.s.peek(MB + 2, 1)[0] if not self.uart else self.tx
        data = b""
        if self.uart:
            while self.tx != self.uart.txh:
                data += bytes([self.uart.tx[self.tx & 4095]])
                self.tx = head = (self.tx + 1) & 0xFFFFFFFF
        while self.tx != head:
            data += self.s.peek(MB + 0x90 + self.tx, 1)
            self.tx = (self.tx + 1) & 0x3F
        self.up_bytes += len(data)
        for fr8, _, info, _ in self.up.feed(data):
            if info & sb.LS_VALID and not info & sb.LS_STALL:
                r = st["run"] - (st["run"] - fr8 & 0xFF)
                self.checks.setdefault(r, info & 0x3F)
            if info & sb.LS_STALL:
                self.stall_run = fr8
            elif fr8 == self.stall_run:
                self.wait_ends += 1
                self.stall_run = None
        sync, absent = sb.LS_SYNC[self.width], sb.LS_ABSENT[self.width]
        sh = 16 if self.width == 4 else 0           # the button word's place in a pad
        for frame, pad in self.feed.feed(data):
            self.rebuilt[frame - self.feed.delay] = pad
            me = self.as_seat
            probe = self.game == "br" and frame - self.feed.delay < br.BR_PROBE     # the console's own probe goes up
            voice = pad & 7 if self.game in ("ast", "sexy", "sala", "elev") and pad < absent else 0     # ast_gate.h's answers: kept under a script
            if self.game == "br" and pad < absent and not probe:
                voice = pad >> sh & 7               # the hook's voice bits ride the spare bits: kept under a script
                if sh and pad & 0xFFFF:             # the console's own stick went up (its 3D pad, analog)
                    self.stick_up += 1
                    if len(self.stick_runs) < 12:   # which runs, and the pads the script gives both seats there
                        r = frame - self.feed.delay
                        self.stick_runs.append(["%d" % r, "%08x" % pad] + ["%08x" % br.br_wide(r, k) for k in (0, 1)])
                    self.stick_match += (pad & 0xFFFF) == br.br_stick(frame - self.feed.delay, me)
                if (voice ^ self.br_voice) & 2:
                    self.br_voice_at = frame        # a new line: the bot (a slower partner) ends it BR_VOICE_RUNS on
                    self.br_own_end = self.br_own_pos = None
                if voice & 1 and self.br_own_end is None:
                    self.br_own_end = frame
                if voice & 4 and self.br_own_pos is None:
                    self.br_own_pos = frame
                self.br_voice = voice
            self.relay.put(me, frame, self.local(frame - self.feed.delay) | voice << sh if self.local and pad != sync
                           and not probe else pad)
            while self.bot_next <= frame:
                for seat in (s for s in range(self.seats) if s != me):
                    if self.game == "br" and br.BR_MOVIE_END:
                        k = getattr(self, "br_movie_k", 0)
                        if pad == sync:
                            self.br_synced = True
                        elif getattr(self, "br_synced", False):
                            self.br_synced = False          # this console has left its movie: the next one's end
                            self.br_movie_k = k = k + 1
                        if k < len(br.BR_MOVIE_END) and self.bot_next >= br.BR_MOVIE_END[k]:
                            self.relay.put(seat, self.bot_next, sync)       # the partner's movie is over
                            continue
                        if k >= len(br.BR_MOVIE_END) and pad == sync and self.bot_next == frame:
                            self.relay.put(seat, frame, sync)       # past the listed ends: it ends with this one's
                            continue
                    elif self.game in ("bc", "br") and pad == sync and self.bot_next == frame:
                        self.relay.put(seat, frame, sync)       # Blast Chamber, Burning Rangers: their movies end
                        continue                                # with this one's
                    at = self.bot_next - (self.feed.delay if self.game == "br" else 0)   # br: by run, as the local
                    v = self.bot(at) if seat == 1 and self.seats == 2 else self.bot(at, seat)
                    if self.game == "br" and at >= br.BR_PROBE:
                        v |= (self.br_voice & 2 | (1 if br.br_bot_past(self.bot_next, self.br_voice_at + br.BR_VOICE_RUNS,
                                                                    self.br_own_end) else 0) |                             (4 if br.br_bot_past(self.bot_next, self.br_voice_at + br.BR_VOICE_RUNS // 2, self.br_own_pos) else 0)) << sh
                    self.relay.put(seat, self.bot_next, v)
                self.bot_next += 1
        for f in self.relay.emit():
            self.feed.add(f, self.relay.bundles[f])
            if self.game == "bc":
                bc.bc_seen(f, self.relay.bundles[f])
            if br.BR_TRACE and br.BR_TRACE[0] <= f < br.BR_TRACE[1]:     # --br-trace LO:HI: each bundle in that window
                print("bundle %d %s" % (f, self.relay.bundles[f]), flush=True)
        if self.jitter and self.rng.random() < self.jitter or self.holding(st):
            return st
        f = self.feed
        self.send(f.out())
        # the helper's pump also wakes within the field when its FIFO window frees (next_due, wake_in): those bytes
        # are in the ring before the field runs
        while f.v2 and f.sent < f.have and not self.s.peek(MB + 4, 1)[0]:
            w = f.fifo.wake_in(f.clock())
            if self.sub + w >= sb.LS_FIELD_S:
                break
            self.sub += w
            self.send(f.out())
        self.sub = 0.0
        return st

    def holding(self, st):
        """--hold-wait: from the listed run on nothing is sent until the hook has waited N fields, then the next bytes
        reach it only as the beam comes to the line (the hook's beam_gate). True: send nothing."""
        if self.gating:
            if self.s.peek(MB + 4, 1)[0]:
                return True
            self.gating, self.hold_log[-1][4] = False, self.fields
        if not self.hold_waits or st["run"] < self.hold_waits[0][0]:
            return False
        if int.from_bytes(self.s.peek(self.S + RX_NEXT[self.width], 4), "big") > st["run"]:
            return True                 # it still has bundles to play
        n, line = self.hold_waits[0][1:]
        if self.held_for == 0:
            self.hold_log.append([st["run"], n, line, self.fields, None])
        self.held_for += 1
        if self.held_for <= n:
            return True
        self.hold_waits.pop(0)
        self.held_for, self.gate, self.gating = 0, line, True
        return False

    def send(self, out):
        self.down_bytes += len(out)
        if self.uart:
            assert self.uart.rxh - self.uart.rxt + len(out) < 128, "the hook left %d bytes unread" % (self.uart.rxh - self.uart.rxt)
            for b in out:
                self.uart.rx[self.uart.rxh & 4095] = b
                self.uart.rxh += 1
            self.ring_max = max(self.ring_max, self.uart.rxh - self.uart.rxt)
            return
        rh, rt = self.s.peek(MB, 2)
        room = (rt - rh - 1) & 0x7F
        assert len(out) <= room, "rx ring full"
        for b in out:
            self.s.poke(MB + 0x10 + rh, bytes([b]))
            rh = (rh + 1) & 0x7F
        if self.gate is not None:       # the whole frame's bytes: out() again only once they are taken
            self.s.poke(MB + 4, bytes([1, rh]) + self.gate.to_bytes(2, "big"))
            self.gate = None
            return
        self.s.poke(MB, bytes([rh]))
        self.ring_max = max(self.ring_max, (rh - rt) & 0x7F)

    def logic_hash(self):
        """The game's state at a held step: its LOGIC ranges of work RAM, its NOISE bytes zeroed. Beetle holds work RAM
        as byte-swapped 16-bit words: the hash takes it in the guest's order, so an odd noise bound masks its byte."""
        import hashlib
        raw = C_ram(self.s)
        ram = bytearray(len(raw))
        ram[0::2], ram[1::2] = raw[1::2], raw[0::2]
        h = hashlib.blake2b(digest_size=8)
        logic, noise = LOGIC[self.game]
        if self.game in DYN_NOISE:
            def at(x):
                return 0x100000 + x - 0x06000000 if x >= 0x06000000 else x - 0x00200000
            noise = tuple(noise) + tuple(DYN_NOISE[self.game](lambda x, n: bytes(ram[at(x):at(x) + n])))
        for lo, hi in logic:
            base = 0x100000 - 0x06000000 if lo >= 0x06000000 else -0x00200000
            b = bytearray(ram[lo + base:hi + base])
            for nlo, nhi in noise:
                if nlo < hi and nhi > lo:
                    b[max(nlo, lo) - lo:min(nhi, hi) - lo] = bytes(min(nhi, hi) - max(nlo, lo))
            h.update(b)
        return h.hexdigest()

    def snapshot(self):
        """HARNESS hooks that hold each step (MB+0x150) until released: hash work RAM in 4 KB pieces, per run."""
        import hashlib
        if not self.armed or self.s.peek(MB + 0x151, 1) != b"\x01":
            if self.armed and self.snap:
                self.s.poke(MB + 0x151, b"\x01")
            return
        if self.s.peek(MB + 0x150, 1) != b"\x01":
            return
        run = self.state()["run"]
        if self.logic is not None:
            self.logic.append(self.logic_hash())
            self.logic_at.append(run)
            if self.game in HELD_FIX and not self.mortal:
                HELD_FIX[self.game](self)
            if self.snap is True:
                if run in self.dump_at:
                    (self.s.out / ("ram%06d.bin" % run)).write_bytes(C_ram(self.s))
                self.s.poke(MB + 0x150, b"\x00")
                return
        ram = C_ram(self.s)
        out = bytearray(run.to_bytes(4, "big"))
        for k in range(0, len(ram), 0x1000):
            out += hashlib.blake2b(ram[k:k + 0x1000], digest_size=4).digest()
        self.snap.write(out)
        if run in self.dump_at:
            (self.s.out / ("ram%06d.bin" % run)).write_bytes(ram)
        self.s.poke(MB + 0x150, b"\x00")

    def hold_once(self):
        """--hold-at: hold the hook at those runs only (an unheld session otherwise) and hash the game's state there."""
        if not self.armed or not self.hold_at:
            return
        run = self.state()["run"]
        if self.s.peek(MB + 0x150, 1) == b"\x01":
            self.held[run] = self.logic_hash() if self.game in LOGIC else None
            if run in self.dump_at:
                (self.s.out / ("ram%06d.bin" % run)).write_bytes(C_ram(self.s))
            self.s.poke(MB + 0x151, b"\x00")
            self.s.poke(MB + 0x150, b"\x00")
        elif run in self.hold_at and run not in self.held:
            self.s.poke(MB + 0x151, b"\x01")

    def field(self, pads=None, save=None):
        if not self.seeded:
            self.seed(save)
        elif self.late_save:            # hook_boot takes the mailbox's seed: the switchboard's save is in place by then
            if self.u32(self.g["mailbox"]):
                self.s.poke(SAVE_ADDR, self.late_save)
            else:
                self.late_save = None
        self.hold_once()
        if self.snap:
            self.snapshot()
        st = self.pump()
        self.s.run(1, pads)
        self.fields += 1
        if self.hold_log and self.fields - self.hold_log[-1][3] <= self.hold_log[-1][1] + 8:
            self.s.shot("hold%05d-%02d.png" % (self.hold_log[-1][0], self.fields - self.hold_log[-1][3] - 1))
        if self.game == "br" and self.armed:
            pool_note(self.pool, st["run"], self.u32(MB + 0x178))
            self.s.poke(MB + 0x178, bytes(4))
        if self.home:
            self.home.tick()
        return st


def flashes(out, run):
    """--hold-wait's shots of one wait: [[shot, first line, last line]] of each picture shown for one field only,
    between two that are the same: a stopped console repeats its picture."""
    from PIL import Image, ImageChops
    im = [Image.open(f).convert("RGB") for f in sorted(Path(out).glob("hold%05d-*.png" % run))]
    got = []
    for k in range(1, len(im) - 1):
        if im[k - 1].size == im[k].size == im[k + 1].size and im[k - 1].tobytes() == im[k + 1].tobytes():
            box = ImageChops.difference(im[k - 1], im[k]).getbbox()
            if box:
                got.append([k, box[1], box[3] - 1])
    return got


def cd_delay(s, spec):
    """MS[:RND[:SEED]]: every CD seek of this console takes MS ms longer, and a pseudo-random part up to RND ms (the
    kit's core built with rig/cd-delay.patch). Its loads, movies and music then end later than another console's."""
    v = [int(x) for x in spec.split(":")] + [0, 1]
    if not hasattr(s.core, "cd_delay_set"):
        raise SystemExit("--cd-delay: the kit's core has no cd_delay_set (rig/cd-delay.patch)")
    s.core.cd_delay_set(ctypes.c_uint32(v[0]), ctypes.c_uint32(v[1]), ctypes.c_uint32(v[2] if len(v) > 4 else 1))


POOL_HOLDS = 1022                   # Burning Rangers: the map polygons its pool holds, 810 + 212 (hook.c POOL_CAP, POOL_MORE)


def pool_note(p, run, wanted):
    """Keep in p what a field's fills of the map's polygon pool wanted at most (the HARNESS hook's count, refused ones too)."""
    if not wanted:
        return
    p["fields"] = p.get("fields", 0) + 1
    if wanted > p.get("most", 0):
        p.update(most=wanted, at=run)
    p.setdefault("refused", 0)
    p.setdefault("in", 0)
    if wanted > POOL_HOLDS:
        p["refused"] += wanted - POOL_HOLDS
        p["in"] += 1


def pool_line(p):
    if not p:
        return "map polygon pool: not counted (no map drawn, or a hook without the HARNESS count)"
    return ("map polygon pool: at most %d of %d entries wanted, at run %d; refused %d entries in %d fields of %d" %
            (p["most"], POOL_HOLDS, p["at"], p["refused"], p["in"], p["fields"]))


def C_ram(s):
    """Work RAM low then high, as the emulator holds them (byte-swapped pairs: equal either way)."""
    import ctypes
    return ctypes.string_at(s.ram, 0x200000)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("game", choices=sorted(GAMES))
    ap.add_argument("cue")
    ap.add_argument("out")
    ap.add_argument("--delay", type=int, default=6)
    ap.add_argument("--runs", type=int, default=3000)
    ap.add_argument("--jitter", type=float, default=0.0)
    ap.add_argument("--window", type=int)
    ap.add_argument("--rare", action="store_true")
    ap.add_argument("--save", help="a shared save image (SAV1 header + BupDir + data) for the hook's save address")
    ap.add_argument("--bup", help="this console's internal backup RAM (32 KB) at power on; OUT/bup-after.bin at the end")
    ap.add_argument("--offline", type=int, help="no session: the disc boots as with no modem, for this many fields")
    ap.add_argument("--peek", action="append", default=[], help="ADDR:N, printed at the end")
    ap.add_argument("--shots", type=int, default=0, help="a screenshot every N runs")
    ap.add_argument("--snap", help="write every run's work RAM hashes here (HARNESS hooks that hold, e.g. dh)")
    ap.add_argument("--logic", action="store_true", help="each held step's DH_LOGIC hash, in the summary")
    ap.add_argument("--dump-at", type=int, action="append", default=[], help="with --snap, --logic or --hold-at: work RAM at this run")
    ap.add_argument("--state-at", type=int, action="append", default=[], help="Beetle's savestate at this run (stateRUN.state)")
    ap.add_argument("--scripted", action="store_true", help="seat 1 plays the script by run, not the console's pad")
    ap.add_argument("--idle", action="store_true", help="no seat presses anything (not even a game's script)")
    ap.add_argument("--boot-every", type=int, default=120, help="fields between boot presses (each console's own boot)")
    ap.add_argument("--seed", type=int, default=1, help="the jitter's random seed")
    ap.add_argument("--stuck", type=int, default=3600, help="stop (stuck.png, stuck.bin) after this many fields with no "
                    "step; 0: never")
    ap.add_argument("--cache", default="full", help="Beetle's CPU cache emulation (full, data_only, fast): CPU timing")
    ap.add_argument("--cd-delay", help="MS[:RND[:SEED]]: this console's every CD seek takes that much longer (cd_delay)")
    ap.add_argument("--reset-at", type=int, help="at this run the helper sends LS_RESET: the console must boot again")
    ap.add_argument("--seats", type=int, default=2, help="the session's seats (Death Tank: 2-7)")
    ap.add_argument("--abcs-at", type=int, help="seat 2 holds START A C B for 240 frames from this one (a soft reset)")
    ap.add_argument("--abcs-pad", type=lambda v: int(v, 16), default=0x0F00, help="... or this pad (hex) instead")
    ap.add_argument("--local-abcs-at", type=int, help="seat 1 (this console) holds START A B C for 30 runs from this run")
    ap.add_argument("--trap", action="store_true", help="with --abcs-at: SYS_EXECDMP becomes a stub that stores PR at "
                    "0x06002A10 and spins (which call sends the console to the BIOS)")
    ap.add_argument("--rsg-arcade", action="store_true", help="Radiant Silvergun's script plays ARCADE mode")
    ap.add_argument("--rsg-attract", help="SKIP,SYNC,END: Radiant Silvergun's script first idles into the attract "
                    "movie; seat 2 (a console) skips it at SKIP and is SYNC from SYNC to END")
    ap.add_argument("--rsg-stage", type=int, help="... or Saturn mode from Stage Select after this many RIGHTs")
    ap.add_argument("--sfa-backup", action="store_true", help="Street Fighter Alpha's script takes the mode select's "
                    "BACKUP row and saves (SFA_BACKUP), not VERSUS MODE")
    ap.add_argument("--mortal", action="store_true", help="no HELD_FIX (Radiant Silvergun's lives hold): a game over")
    ap.add_argument("--hold-at", type=int, action="append", default=[], help="hash the game's state held at this run "
                    "only (HARNESS hooks that hold), in the summary's held")
    ap.add_argument("--as-seat", type=int, default=0, help="the seat this console plays (Burning Rangers: 0 or 1)")
    ap.add_argument("--watch", type=lambda v: int(v, 16), help="ADDR: print the run whenever this byte changes")
    ap.add_argument("--watch-n", type=int, default=1, help="--watch: this many bytes from ADDR")
    ap.add_argument("--watch-write", help="LO:HI (hex): every SH-2 store into [LO, HI) with its PC, from RUN_FROM on "
                    "(a Beetle core built with patches/burning-rangers/probe/beetle-watch.patch), to OUT/watch.json")
    ap.add_argument("--watch-read", help="LO:HI (hex): every SH-2 data load from [LO, HI) (a core with the read watch, "
                    "probe/beetle-watch.patch), grouped per run by CPU, PC and PR, to OUT/rwatch.json")
    ap.add_argument("--rwatch-from", type=int, default=0, help="the first run the read watch logs")
    ap.add_argument("--watch-from", type=int, default=0, help="the first run the write watch logs (-1: from power on, the boot's stores as run -1)")
    ap.add_argument("--bdir", help="the HARNESS build the disc's hook came from (default: the game's build-harness)")
    ap.add_argument("--br-teleport", help="SEAT,RUN: Burning Rangers' script holds L+R for that seat from RUN")
    ap.add_argument("--gaps", type=int, help="print every stretch of N fields or more with no step (a load): its run and fields")
    ap.add_argument("--bup-slow", help="RUN:N: at RUN a HARNESS hook with lssave.h's LS_SAVE_RIG writes its file to this "
                    "console's backup RAM once, N spins (some 0.7 field each) inside the call first")
    ap.add_argument("--press", help="RUN:AFTER:HOLD: this console holds START A B C for HOLD fields, from the first field at "
                    "or past RUN that is AFTER fields past the last step (AFTER 0: in play; more: inside a load). With "
                    "--plant guard: prints LEFT with the field and run the guard was entered at, or NOT LEFT after "
                    "900 more fields")
    ap.add_argument("--fwatch", action="append", default=[], help="ADDR:N (hex:dec): those bytes printed at every field "
                    "with no step and through a --press ([ADDR]:N: the long at ADDR is the address)")
    ap.add_argument("--runlog", action="append", default=[], help="ADDR:N, as --fwatch: those bytes at every new run, in "
                    "OUT/runlog.txt (two builds under the same script compare run by run)")
    ap.add_argument("--plant", choices=("lite", "guard", "stub"), help="0x060003C0 before the hook boots: the Lite mark and "
                    "stub (booted without Aether) or an Aether guard stand-in (SYS_EXECDMP's cell at it)")
    ap.add_argument("--br-zone", action="store_true", help="Burning Rangers: each run's scene, both players' y, the map "
                    "draw's zone GBR+0x26 and its table 0x06034C8E, MODE SELECT's cap/cursor/row, to OUT/zone.json")
    ap.add_argument("--stub-image", help="with --plant stub: Aether's stub image (launcher.elf's .igrstub, 1,352 B), "
                    "sealed as arming seals it, in place of the pattern")
    ap.add_argument("--canary", help="LO:HI (hex): an address pattern laid there with START's seed, the changed 256-byte "
                    "blocks in the summary")
    ap.add_argument("--canary-late", action="store_true", help="... laid again once the session starts, for RAM hook_boot zeroes")
    ap.add_argument("--ast-play", choices=astal.AST_PLAYS, default="all", help="Astal's script in a stage")
    ap.add_argument("--br-press", help="SEAT,RUN,HEX[;...]: Burning Rangers' script: that wire pad for 2 runs at RUN")
    ap.add_argument("--br-analog", help="SEAT[,SEAT]: Burning Rangers: that seat plays a 3D pad in analog mode, its "
                    "script's D-pad steps on the stick (this console's seat: Beetle's 3D pad)")
    ap.add_argument("--br-pos", type=int, help="N: every N runs print the line's bytes each way, the bundles ahead and "
                    "both rangers' positions")
    ap.add_argument("--br-quiet", help="LO:HI[,...]: Burning Rangers' script presses nothing for both seats in those runs")
    ap.add_argument("--br-menu", type=int, help="Burning Rangers' script: the run its title Starts stop (default 510)")
    ap.add_argument("--br-trace", help="LO:HI: print each bundle of frames LO-HI (Burning Rangers' A/B debugging)")
    ap.add_argument("--br-movie-end", help="RUN[,RUN...]: Burning Rangers: the bot's movie (each in turn) is over from "
                    "that run (SYNC until this console has left it)")
    ap.add_argument("--br-start", help="SEAT,RUN[;SEAT,RUN...]: Burning Rangers' script presses Start for that seat at RUN")
    ap.add_argument("--br-rounds", help="RUN:ROUND,...: Burning Rangers' round advance at those runs")
    ap.add_argument("--br-poke", help="RUN[-RUN]:ADDR:HEX,...: bytes written at those held runs (ADDR: hex, P1/P2 or [ADDR], +OFF/-OFF)")
    ap.add_argument("--br-hurt", help="RUN:SEAT,...: the hook's test hit on that seat's ranger (HARNESS)")
    ap.add_argument("--uart", action="store_true", help="the release hook (--bdir its build/), its line the core's UART "
                    "(a kit core with rig/beetle-uart.patch), not a HARNESS mailbox; no --snap, --logic or --hold-at")
    ap.add_argument("--mash", action="store_true", help="both seats by mash_bits, not the game's own script")
    ap.add_argument("--home", action="store_true", help="--plant stub, and whether the stub's home still holds it each "
                    "field and at the leave, with every writer (rig/returncheck.py judges it)")
    ap.add_argument("--hold-wait", action="append", default=[], help="RUN:N:LINE: from that run on the first wait takes N "
                    "fields more and ends as the beam reaches LINE (511: a vblank's last), with a shot of each field to "
                    "OUT/holdRUN-K.png (HARNESS hooks with beam_gate)")
    a = ap.parse_args()
    if a.home:
        a.plant = "stub"
    if a.uart:
        assert a.bdir, "--uart needs --bdir (the release build)"
    h = Harness(a.game, a.cue, a.out, a.delay, a.jitter, a.window, a.rare, a.seed, a.cache, a.seats, bdir=a.bdir,
                uart=a.uart, home=a.home)
    if a.cd_delay:
        cd_delay(h.s, a.cd_delay)
    if a.mash:
        SCRIPTS[a.game] = (mash_local, mash_bits)
        h.bot = mash_bits
    if a.abcs_at is not None:
        bot = h.bot
        h.bot = lambda f, seat=1: a.abcs_pad if seat == 1 and a.abcs_at <= f < a.abcs_at + 240 else bot(f, seat)
    if a.scripted:
        local, bot = {**SCRIPTS, **SCRIPTED_ONLY}[a.game]
        h.local = (lambda r: br.br_wide(r, br.BR_SEAT)) if a.game == "br" else lambda r: dh_pad(local(r))
        if a.game in SCRIPTED_ONLY:
            h.bot = bot
    if a.idle:
        h.bot = lambda f, seat=1: 0
    h.dump_at = set(a.dump_at)
    if a.snap:
        h.snap = open(a.snap, "wb")
    h.hold_at = set(a.hold_at)
    h.hold_waits = sorted([int(x) for x in w.split(":")] for w in a.hold_wait)
    h.mortal = a.mortal
    global PLANT
    br.BR_ANALOG = tuple(int(x) for x in a.br_analog.split(",")) if a.br_analog else ()
    br.BR_QUIET = tuple(tuple(int(v) for v in x.split(":")) for x in a.br_quiet.split(",")) if a.br_quiet else ()
    br.BR_PRESS = tuple((int(x.split(",")[0]), int(x.split(",")[1]), int(x.split(",")[2], 16))
                     for x in a.br_press.split(";")) if a.br_press else ()
    br.BR_MENU = a.br_menu if a.br_menu is not None else br.BR_MENU
    br.BR_TRACE = tuple(int(x) for x in a.br_trace.split(":")) if a.br_trace else None
    PLANT = a.plant
    if a.stub_image:
        global IGR_HOME
        IGR_HOME = igr_seal(Path(a.stub_image).read_bytes())
    if a.canary:
        global CANARY
        CANARY = tuple(int(x, 16) for x in a.canary.split(":"))
    br.BR_MOVIE_END = tuple(int(x) for x in a.br_movie_end.split(",")) if a.br_movie_end else ()
    h.as_seat = br.BR_SEAT = a.as_seat
    if a.game == "br" and br.BR_SEAT in br.BR_ANALOG:
        from beetle import PAD_3D
        h.s.set_device(0, PAD_3D)       # this console's seat plays a 3D pad (analog at power on)
    h.relay.consoles = {a.as_seat}
    if br.BR_MOVIE_END:                    # the partner is a console (not a bench seat the helper syncs with this one)
        h.relay.consoles = {0, 1}
    h.watch = a.watch
    for x in (a.br_poke.split(",") if a.br_poke else []):
        r, ad, v = x.split(":")
        lo, hi = (int(n) for n in r.split("-")) if "-" in r else (int(r), int(r))
        for k in range(lo, hi + 1):     # LO-HI: every run in that span
            br.BR_POKES.setdefault(k, []).append((ad, bytes.fromhex(v)))
    for x in (a.br_hurt.split(",") if a.br_hurt else []):
        br.BR_HURT[int(x.split(":")[0])] = int(x.split(":")[1])
    if a.br_rounds:
        br.BR_ROUNDS.update((int(x.split(":")[0]), int(x.split(":")[1], 16)) for x in a.br_rounds.split(","))
    if a.br_teleport:
        br.BR_TELEPORT = tuple(tuple(int(x) for x in t.split(",")) for t in a.br_teleport.split(";"))
    if a.br_start:
        br.BR_START = tuple(tuple(int(x) for x in t.split(",")) for t in a.br_start.split(";"))
    astal.AST["play"] = a.ast_play
    sfa.SFA_SCRIPT = sfa.SFA_BACKUP if a.sfa_backup else sfa.SFA_MENU
    rsg.RSG_MENU = rsg.RSG_ARC_MENU if a.rsg_arcade else rsg.rsg_stage_menu(a.rsg_stage) if a.rsg_stage else None
    if a.rsg_attract:
        rsg.RSG_ATTRACT = tuple(int(x) for x in a.rsg_attract.split(","))
        h.relay.consoles = {0, 1}
        LOGIC["rsg"] = (rsg.RSG_LOGIC, rsg.RSG_NOISE + rsg.RSG_MOVIE_NOISE)
    if a.logic:
        h.logic, h.logic_at = [], []
        h.snap = h.snap or True
    save = Path(a.save).read_bytes() if a.save else None
    if a.bup:
        h.s.set_bup(Path(a.bup).read_bytes())
    if a.offline:
        for k in range(a.offline):
            h.s.run(1, {0: ["start"]} if k % 240 < 4 else None)
        (Path(a.out) / "bup-after.bin").write_bytes(h.s.bup())
        print(json.dumps(dict(("peek_" + p.split(":")[0].lower(), h.s.peek(int(p.split(":")[0], 16),
                                                                         int(p.split(":")[1])).hex()) for p in a.peek)))
        return
    k = 0
    bootlog = []
    if a.watch_write and a.watch_from < 0:      # --watch-from -1: the console's own boot too (run -1, its field)
        wlo, whi = (int(x, 16) for x in a.watch_write.split(":"))
        h.s.core.watch_log.restype = ctypes.c_void_p
        h.s.core.watch_count.restype = ctypes.c_uint32
        h.s.core.watch_set(ctypes.c_uint32(wlo), ctypes.c_uint32(whi))
    while not h.armed:                          # each console's own boot: GH's save prompt (A) and movie (Start)
        boot = h.g["boot"]
        btn = boot[(k // a.boot_every) % len(boot)] if boot and a.boot_every and k % a.boot_every < 4 else None
        h.field({0: [btn]} if btn else None, save)
        if a.watch_write and a.watch_from < 0:
            n = h.s.core.watch_count()
            raw = ctypes.string_at(h.s.core.watch_log(), n * 28) if n else b""
            for i in range(n):
                pc, pr, wa, wv, cpu, sz, fr = struct.unpack_from("<7I", raw, i * 28)
                bootlog.append(dict(run=-1, field=k, pc="%08X" % pc, pr="%08X" % pr, a="%08X" % wa, v="%X" % wv,
                                    cpu=cpu, sz=sz))
            h.s.core.watch_set(ctypes.c_uint32(wlo), ctypes.c_uint32(whi))
        k += 1
        if k > 20000:
            h.s.shot("never_armed.png")
            (h.s.out / "never_armed.bin").write_bytes(C_ram(h.s))
            if hasattr(h.s.core, "watch_pc"):     # the write-watch core: where each CPU is, sampled over 60 fields
                import collections
                h.s.core.watch_pc.restype = ctypes.c_uint32
                seen = collections.Counter()
                for _ in range(60):
                    h.s.run(1)
                    seen[tuple("%08X" % h.s.core.watch_pc(c, w) for c in (0, 1) for w in (0, 1))] += 1
                print("PC/PR master, slave:", seen.most_common(6), flush=True)
            raise SystemExit("never armed (scene %02X, round %02X)%s" % (
                h.s.peek(0x060FFC00, 1)[0], h.s.peek(0x060FFC14, 1)[0],
                " (is the disc's hook build-harness's? the rig reads the hook's S from it: --bdir for another build)"))
    armed_at = h.fields
    if CANARY and a.canary_late:
        h.s.poke(CANARY[0], canary_pattern(*CANARY))
    shot_at = None
    wlog = bootlog
    rlog = {}
    zlog = []
    if a.watch_write:
        wlo, whi = (int(x, 16) for x in a.watch_write.split(":"))
        h.s.core.watch_log.restype = ctypes.c_void_p
        h.s.core.watch_count.restype = ctypes.c_uint32
        h.s.core.watch_set(ctypes.c_uint32(0), ctypes.c_uint32(0))
    print("armed at field %d" % armed_at, flush=True)
    while h.state()["run"] < (a.reset_at or a.runs) or h.home and not h.home.left and a.local_abcs_at is not None and \
            h.fields - armed_at <= a.runs * 8:
        st = h.state()
        if a.trap and st["run"] >= a.abcs_at - 20 and not getattr(h, "trapped", False):
            h.s.poke(0x06002A00, bytes.fromhex("012ad0022012affe00090009") + (0x06002A10).to_bytes(4, "big") + bytes(4))
            h.s.poke(0x0600026C, (0x06002A00).to_bytes(4, "big"))
            h.trapped = True
        watch = a.abcs_at if a.abcs_at is not None else a.local_abcs_at
        if watch is not None and not 0 <= st["run"] - h.last_run < 1000:     # S was reset or reloaded
            print("the run went from %d to %d: the console restarted" % (h.last_run, st["run"]), flush=True)
            h.s.shot("restarted.png")
            break
        if a.bup_slow:                      # lssave.h ls_save_rig: one write of its file, N spins inside the call
            sl = [int(x) for x in a.bup_slow.split(":")]
            if not getattr(h, "slow", None) and st["run"] >= sl[0]:
                h.slow = h.fields
                h.s.poke(MB + 0x160, bytes([sl[1]]))
                h.slow_at = [h.fields, None]
                print("slow write: asked at field %d, run %d" % (h.fields, st["run"]), flush=True)
            elif getattr(h, "slow", None) and h.slow > 0 and h.s.peek(MB + 0x160, 1) == b"\0":
                print("slow write: over by field %d (%d fields), run %d" % (h.fields, h.fields - h.slow, st["run"]),
                      flush=True)
                h.slow_at[1] = h.fields
                h.slow = -1
        pr = [int(x) for x in a.press.split(":")] if a.press else None
        gap = h.fields - getattr(h, "step_at", h.fields)
        press = getattr(h, "press", None)
        if pr and not press and st["run"] >= pr[0] and gap >= pr[1] and (pr[1] or gap == 0):
            press = h.press = [h.fields, h.fields + pr[2], st["run"]]
            print("press: START A B C from field %d for %d fields, run %d, %d fields after the last step" % (
                h.fields, pr[2], st["run"], gap), flush=True)
        if press and h.fields == press[1]:
            print("press: let go at field %d, run %d (%d steps since it began)" % (h.fields, st["run"], st["run"] - press[2]),
                  flush=True)
        if a.fwatch and (gap >= 2 or press and h.fields <= press[1] + 4):
            print("f %d run %d gap %d: %s" % (h.fields, st["run"], gap, " ".join(h.watched(a.fwatch))), flush=True)
        if press and h.s.peek(0x060003F8, 4) in (b"GUAR", b"STUB", b"SRES"):
            print("LEFT: the guard was entered by field %d (%d fields after the press began), run %d, %d steps after it "
                  "began; %s" % (h.fields, h.fields - press[0], st["run"], st["run"] - press[2],
                                 "in the press" if h.fields <= press[1] + 1 else "AFTER the press was let go"), flush=True)
            h.left = h.fields
            break
        if press and h.fields > press[1] + 900:
            print("NOT LEFT: 900 fields after the press was let go, run %d" % st["run"], flush=True)
            break
        if press and press[0] <= h.fields < press[1]:
            h.field({0: ["start", "a", "b", "c"]})
        elif a.idle:
            h.field(None)
        elif a.game == "br" and a.local_abcs_at is not None and a.local_abcs_at <= st["run"] < a.local_abcs_at + 30:
            h.field({0: ["start", "a", "b", "c"]})      # this console's player leaves (A+B+C+Start), any scene
        elif a.home and a.local_abcs_at is not None and st["run"] >= a.local_abcs_at:
            if not h.feed.leaving:                      # ... held until the guard is entered, whatever the game's script
                h.leave_at = h.fields
            if h.fields - h.leave_at < 120:
                h.field({0: ["start", "a", "b", "c"]})
            else:                                       # no vblank watch (Megamix): let go, and the helper's RESET
                if h.fields - h.leave_at == 121:
                    h.send(sb.ls_reset())
                    print("the helper's RESET at run %d" % st["run"], flush=True)
                h.field(None)
        elif a.game in SCRIPTS:
            btn = SCRIPTS[a.game][0](st["run"])
            if a.game == "br" and br.BR_SEAT in br.BR_ANALOG:
                h.s.sticks[0] = br.br_dir_stick(br.br_script(st["run"], br.BR_SEAT)[1])
            h.field({0: btn} if btn else None)
        elif a.local_abcs_at is not None and a.local_abcs_at <= st["run"] < a.local_abcs_at + 30:
            h.field({0: ["start", "a", "b", "c"]})
        else:
            d = DIRS[(st["run"] // 16) % len(DIRS)] if st["run"] % 400 < 300 else None     # then 100 runs idle
            h.field({0: [d]} if d else None)
        if h.home and h.home.left:
            print("left at run %d" % st["run"], flush=True)
            for _ in range(HOME_AFTER):         # the guard spins; nothing is sent
                h.s.run(1)
                h.fields += 1
                h.home.tick()
            break
        if a.br_zone:                   # the map draw's zone (GBR+0x26) and each player's height, once a run
            o1, o2 = h.u32(0x060FB064), h.u32(0x060FB068)
            y = [h.u32(o + 0x34) if 0x06000000 <= o < 0x06100000 else None for o in (o1, o2)]
            menu, n = None, h.u32(0x060FFFA8)      # MODE SELECT's task (PRGTTL 0x06079F80): its cap, cursor, row drawn
            for _ in range(64 if h.s.peek(0x060FFC00, 1)[0] == 1 else 0):
                if not 0x06000000 <= n < 0x06100000:
                    break
                if h.u32(n + 12) == 0x06079F80:
                    menu = h.s.peek(n + 16, 3).hex()
                    break
                n = h.u32(n)
            zlog.append((st["run"], h.s.peek(0x060FFC00, 1)[0], y[0], y[1], o1 == o2, h.s.peek(0x060FFC26, 1)[0],
                         h.s.peek(0x06034C8E, 10).hex(), menu))
        if a.br_pos and st["run"] % a.br_pos == 0 and st["run"] != getattr(h, "pos_run", None):
            h.pos_run = st["run"]
            pos = []
            for o in (0x060FB064, 0x060FB068):
                ob = h.u32(o)
                pos.append([int.from_bytes(h.s.peek(ob + k, 4), "big", signed=True) >> 16 for k in (0x30, 0x34, 0x38)]
                           if 0x06000000 <= ob < 0x06100000 else None)
            print(json.dumps(dict(pos=st["run"], field=h.fields, scene=h.s.peek(0x060FFC00, 1)[0], up=h.up_bytes,
                                  down=h.down_bytes, ahead=h.feed.have - st["run"], waits=h.feed.trips.waits,
                                  wait_ends=h.wait_ends, p1=pos[0], p2=pos[1],
                                  pads=["%08x" % br.br_wide(st["run"], k) for k in (0, 1)])), flush=True)
        if a.watch_write:
            n = h.s.core.watch_count()
            if n:
                raw = ctypes.string_at(h.s.core.watch_log(), n * 28)
                for i in range(n):
                    pc, pr, wa, wv, cpu, sz, fr = struct.unpack_from("<7I", raw, i * 28)
                    wlog.append(dict(run=st["run"], pc="%08X" % pc, pr="%08X" % pr, a="%08X" % wa, v="%X" % wv, cpu=cpu, sz=sz))
                h.s.core.watch_set(ctypes.c_uint32(wlo if st["run"] >= a.watch_from else 0), ctypes.c_uint32(whi if st["run"] >= a.watch_from else 0))
            elif st["run"] >= a.watch_from:
                h.s.core.watch_set(ctypes.c_uint32(wlo), ctypes.c_uint32(whi))
        if a.watch_read:
            rlo, rhi = (int(x, 16) for x in a.watch_read.split(":"))
            h.s.core.watch_rlog.restype = ctypes.c_void_p
            h.s.core.watch_rcount.restype = ctypes.c_uint32
            n = h.s.core.watch_rcount()
            raw = ctypes.string_at(h.s.core.watch_rlog(), n * 28) if n else b""
            for i in range(n):
                pc, pr, ra, _, cpu, sz, _ = struct.unpack_from("<7I", raw, i * 28)
                g = rlog.setdefault((st["run"], cpu, pc, pr), [0, ra, ra])
                g[0] += 1
                g[1], g[2] = min(g[1], ra), max(g[2], ra)
            on = st["run"] >= a.rwatch_from
            h.s.core.watch_rset(ctypes.c_uint32(rlo if on else 0), ctypes.c_uint32(rhi if on else 0))
        if h.watch is not None:
            v = bytes(h.s.peek(h.watch, a.watch_n)).hex().upper()
            if v != getattr(h, "watch_v", None):
                h.watch_v = v
                print("watch run %d field %d: %s" % (st["run"], h.fields, v), flush=True)
                h.s.shot("watch%06d_%s.png" % (st["run"], v))
        if st["run"] in a.state_at and st["run"] not in getattr(h, "states", set()):
            h.states = getattr(h, "states", set()) | {st["run"]}
            h.s.save("state%06d.state" % st["run"])
        if a.shots and st["run"] and st["run"] % a.shots == 0 and st["run"] != shot_at:
            shot_at = st["run"]
            h.s.shot("run%06d.png" % st["run"])
        if h.fields - armed_at > a.runs * 8:
            break
        if st["run"] != getattr(h, "step_run", None):
            if a.gaps and getattr(h, "step_run", None) is not None and h.fields - h.step_at >= a.gaps:
                print("gap: %d fields with no step, fields %d-%d, after run %d" % (h.fields - h.step_at, h.step_at, h.fields,
                                                                                 h.step_run), flush=True)
            h.step_run, h.step_at = st["run"], h.fields
            if a.runlog:
                h.rl = getattr(h, "rl", None) or open(h.s.out / "runlog.txt", "w")
                h.rl.write("%d %s\n" % (st["run"], " ".join(h.watched(a.runlog))))
                h.rl.flush()
        elif a.stuck and h.fields - h.step_at > a.stuck:      # the game stopped stepping (a hang or a wait loop)
            print("stuck: no step for %d fields from run %d" % (a.stuck, st["run"]), flush=True)
            h.s.shot("stuck.png")
            (h.s.out / "stuck.bin").write_bytes(C_ram(h.s))
            h.s.save("stuck.state")
            break
        if watch is not None and st["run"] > watch:              # the held pad stopped the steps: say so, stop
            if st["run"] != getattr(h, "last_seen", None):
                h.last_seen, h.seen_at = st["run"], h.fields
            elif h.fields - h.seen_at > 600:
                print("no step for 600 fields from run %d" % st["run"], flush=True)
                break
    reset = None
    if a.reset_at:
        at = h.state()["run"]
        rh = h.s.peek(MB, 1)[0]
        for b in sb.ls_reset():
            h.s.poke(MB + 0x10 + rh, bytes([b]))
            rh = (rh + 1) & 0x7F
        h.s.poke(MB, bytes([rh]))
        h.s.shot("before_reset.png")
        for k in range(1200):           # the hook's run count starts again only if the console booted again
            h.s.run(1, None)
            if h.state()["run"] < at // 2:
                reset = dict(at_run=at, fields=k + 1)
                break
        h.s.run(240, None)
        h.s.shot("after_reset.png")
        print(json.dumps(dict(reset=reset)), flush=True)
        return
    st = h.state()
    h.s.shot("end.png")
    (Path(a.out) / "bup-after.bin").write_bytes(h.s.bup())
    runs = [r for r in sorted(h.rebuilt) if r in h.taken and r < st["run"] - 2]
    bad = [r for r in runs if h.rebuilt[r] >> (16 if h.width == 4 else 0) != h.taken[r]]    # the log: the button word
    f = h.feed
    out = dict(st, fields=h.fields - armed_at, packets=f.packets, up_bad=f.parser.bad, v2=f.v2, v3=f.v3,
               every=f.every, spare=f.holds.spare(f.rate), rtt=f.trips.rtt, waits=f.trips.waits, queue=f.queue, aux=f.aux, naks=f.naks,
               bundles=f.have, wait_ends=h.wait_ends, pads_checked=len(runs), pad_bad=len(bad), first_bad=bad[:3],
               changed=sum(1 for r in runs if r and h.taken.get(r - 1) is not None and h.taken[r] != h.taken[r - 1]),
               leaving=getattr(f, "leaving", None), ring_max=h.ring_max, up_bytes=h.up_bytes,
               down_bytes=h.down_bytes, stick_up=h.stick_up, stick_match=h.stick_match, stick_runs=h.stick_runs)
    (Path(a.out) / "checks.json").write_text(json.dumps(sorted(h.checks.items())))
    out["digest"] = f.digest.hexdigest()[:16]
    if a.hold_wait:
        out["holds"] = [x + [flashes(h.s.out, x[0])] for x in h.hold_log]
    if h.home:
        out["home"] = h.home.report()
    if h.logic is not None:
        out.update(logic=h.logic, logic_at=h.logic_at, logic_runs=len(h.logic))
    if h.held:
        out.update(held=dict((str(k), v) for k, v in sorted(h.held.items())))
    if a.press:                         # [its first field, the field it was let go], the field the guard was entered
        out.update(press=getattr(h, "press", None) and h.press[:2], left=getattr(h, "left", None))
    if a.bup_slow:                      # [the field the write was asked, the first field it was seen over]
        out.update(slow=getattr(h, "slow_at", None))
    for p in a.peek:
        ad, n = p.split(":")
        out["peek_" + ad.lower()] = h.s.peek(int(ad, 16), int(n)).hex()
    if CANARY:                          # 256-byte blocks whose canary changed, as spans
        lo, hi = CANARY
        got, want = h.s.peek(lo, hi - lo), canary_pattern(lo, hi)
        bad = [lo + k for k in range(0, hi - lo, 256) if got[k:k + 256] != want[k:k + 256]]
        spans = []
        for b in bad:
            if spans and spans[-1][1] == b:
                spans[-1][1] = b + 256
            else:
                spans.append([b, b + 256])
        out["canary_changed"] = ["%08X-%08X" % (x, y - 1) for x, y in spans]
        out["canary_blocks"] = "%d of %d" % (len(bad), (hi - lo) // 256)
    if a.br_zone:
        (h.s.out / "zone.json").write_text(json.dumps(zlog))
    if a.watch_write:
        (h.s.out / "watch.json").write_text(json.dumps(wlog))
    if a.watch_read:
        (h.s.out / "rwatch.json").write_text(json.dumps([dict(run=k[0], cpu=k[1], pc="%08X" % k[2], pr="%08X" % k[3],
                                                             n=v[0], lo="%08X" % v[1], hi="%08X" % v[2])
                                                        for k, v in sorted(rlog.items())]))
    if a.game == "br":
        out["pool"] = h.pool
        print(pool_line(h.pool), flush=True)
    print(json.dumps(out), flush=True)


def sav1(save, own=False):
    """The session's save as the switchboard leaves it (launch.c): SAV1, data length, own, then the BupDir and data
    (save: b"" for a host with none)."""
    return b"SAV1" + struct.pack(">HH", max(len(save) - 36, 0), int(own)) + save


def bup_image(files):
    """A formatted 32 KB internal backup RAM holding files [(BupDir + data)], laid out as the BIOS keeps them
    (bupraw.c): a first block with the BupDir and a block list, the data running on through the listed blocks."""
    img = bytearray(b"BackUpRam Format" * 4 + bytes(32768 - 64))
    nxt = 2
    for f in files:
        d, data = f[:36], f[36:]
        n = 1
        while 30 + 60 * (n - 1) < 2 * (n - 1) + 2 + len(data):
            n += 1
        blocks = list(range(nxt, nxt + n))
        nxt += n
        stream = b"".join(struct.pack(">H", b) for b in blocks[1:]) + b"\0\0" + data
        a = blocks[0] * 64
        img[a:a + 34] = b"\x80\0\0\0" + d[:11] + d[23:24] + d[12:22] + d[24:32]
        img[a + 34:a + 64] = stream[:30].ljust(30, b"\0")
        for k, b in enumerate(blocks[1:]):
            img[b * 64 + 4:b * 64 + 64] = stream[30 + 60 * k:90 + 60 * k].ljust(60, b"\0")
    return bytes(img)


def bup_file(img, name):
    """The data of file name in a 32 KB internal backup RAM image (bup_image's layout, which the BIOS writes), or None."""
    for b in range(2, 512):
        a = b * 64
        if not img[a] & 0x80 or img[a + 4:a + 15].rstrip(b"\0") != name:
            continue
        size = struct.unpack(">I", img[a + 30:a + 34])[0]
        stream, blocks, used, i = bytearray(img[a + 34:a + 64]), [], 0, 0
        while True:
            while len(stream) < i + (size if blocks and not blocks[-1] else 2):
                if used >= len(blocks) or not 2 <= blocks[used] < 512:
                    return None
                stream += img[blocks[used] * 64 + 4:blocks[used] * 64 + 64]
                used += 1
            if blocks and not blocks[-1]:
                return bytes(stream[i:i + size])
            blocks.append(stream[i] << 8 | stream[i + 1])
            i += 2
    return None


def plain_disc(game, cue, out):
    """A --plain disc of the stock image with the HARNESS=1 hook (build-harness/), for this harness."""
    import subprocess
    g = GAMES[game]
    mk = SWB / "patches" / g["dir"] / g.get("mk", "mkgh.py" if game == "gh" else "mkfm.py")
    subprocess.run(["/usr/bin/python3", "-I", str(mk), cue, out, "--name", "LSH", "--plain",
                    "--hook", str(SWB / "patches" / g["dir"] / "build-harness" / "hook.bin")],
                   check=True, stdout=subprocess.DEVNULL)
    return str(Path(out) / "LSH.cue")


def run(game, cue, *extra, out=None):
    """One harness process (its own Beetle): the summary dict (OUT: its screenshots and bup-after.bin)."""
    import subprocess
    import tempfile
    sys.path.insert(0, str(HERE))
    from kit import kit
    out = out or tempfile.mkdtemp(prefix="lsh-%s-" % game)
    r = subprocess.run([str(kit() / ".venv" / "bin" / "python"), str(HERE / "lsharness.py"), game, cue, out] +
                       [str(x) for x in extra], capture_output=True, text=True, timeout=3600)
    last = [l for l in r.stdout.splitlines() if l.startswith("{")]
    if not last:
        raise AssertionError("harness failed: %s" % (r.stdout[-2000:] + r.stderr[-2000:]))
    return json.loads(last[-1])


if __name__ == "__main__":
    main()
