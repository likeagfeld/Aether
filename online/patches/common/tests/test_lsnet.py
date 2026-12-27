#!/usr/bin/env python3
"""patches/common/lsnet.h, the hooks' shared transport, built for the host and fed what the helper's own encoders
(helper/sbhelper.py ls_down, ls_span, ls_rate, ls_reset, ls_pad_reset) send; its packets read back with LsUpParser.

  /usr/bin/python3 -m unittest -v test_lsnet      (from patches/common/tests; needs a host cc)"""

import importlib.util
import glob
import os
import random
import re
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("LSNET_REPO") or os.path.dirname(os.path.dirname(os.path.dirname(HERE)))   # prove_fail.py
_spec = importlib.util.spec_from_file_location("sbhelper", os.path.join(REPO, "helper", "sbhelper.py"))
sb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sb)

# (seats the build allows, bytes per pad): the hooks' builds; the 1-byte one sends LS_PAD_SYNC itself (Bomberman), the
# 4-byte one (Burning Rangers: the button word, then the stick's X and Y) too
BUILDS = ((10, 1), (2, 2), (4, 2), (6, 2), (7, 2), (2, 4))


GONE = 120                          # LS_LSR_GONE as the hooks set it (burning-rangers/hook.c)


class Hook:
    """One host build of lsnet.h; run() feeds it commands (see lsnet_host.c)."""
    _exe = {}

    def __init__(self, tmp, seats_max, width, drop=False, safe=False, read2=False, probe=False, gone=0,
                 wleave=False, stuck=False, table=False, movie=False, own=False):
        key = (tmp, seats_max, width, int(drop), int(safe), int(read2), int(probe), gone, int(wleave), int(stuck),
               int(table), int(movie), int(own))
        if key not in Hook._exe:
            exe = os.path.join(tmp, "lsnet-%d-%d-%d-%d-%d-%d-%d-%d-%d-%d-%d-%d" % key[1:])
            subprocess.check_call([shutil.which("cc"), "-std=c99", "-Wall", "-Wextra", "-Werror",
                                   "-DLS_SEATS=%d" % seats_max, "-DLS_PADW=%d" % width, "-o", exe] +
                                  ["-DLS_SENDS_SYNC"] * (width in (1, 4)) + ["-DLS_DROP_RESETS"] * drop +
                                  ["-DLS_PARTS", "-DLS_FREEZE"] * safe + ["-DLS_PARTS_AT"] * table + ["-DLS_READ2"] * read2 +
                                  ["-DLS_MOVIE"] * movie + (["-DLS_ABCS_PLAY", "-DLS_LEAVE_SET=1"] if own == 1 else ["-DLS_LEAVE_SET=2"] * bool(own)) +
                                  ["-DLS_LAG_PROBE", "-DLS_EARLY_WAIT", "-DLS_PARTS"] * probe +
                                  ["-DLS_LSR_GONE=%d" % gone] * (gone > 0) + ["-DLS_WAIT_LEAVE="] * wleave +
                                  ["-DLS_FREEZE" if stuck else "-DLS_NO_STUCK"] +
                                  [os.path.join(HERE, "lsnet_host.c")])
            Hook._exe[key] = exe
        self.exe, self.width = Hook._exe[key], width

    def run(self, seats, cmds):
        out = subprocess.run([self.exe], input="seats %d\n%s\n" % (seats, "\n".join(cmds)), stdout=subprocess.PIPE,
                             universal_newlines=True, check=True).stdout.split("\n")
        rows = [(int(l.split()[1]), bytes.fromhex(l.split()[2])) for l in out if l.startswith("B ")]
        self.asks = [int(l.split()[1]) for l in out if l.startswith("A ")]
        self.marks = [(int(l.split()[1]), sum(1 for x in out[:i] if x.startswith("B "))) for i, l in enumerate(out)
                      if l.startswith("M ")]
        self.left = [[int(x) for x in l.split()[1:]] for l in out if l.startswith("W ")]
        sent = [bytes.fromhex(l.split()[1]) for l in out if l.startswith("T ")]
        self.vbl = [(int(l.split()[1]), bytes.fromhex(l.split()[2])) for l in out if l.startswith("V ")]
        end = [int(x) for x in next(l for l in out if l.startswith("E ")).split()[1:]]
        return rows, sent, dict(zip(("rx_bad", "resets", "v2", "v3", "every", "seats", "in_wait", "after"), end))


def rx(data, chunk=16):
    """The bytes as the hook's reads take them, a 16-byte FIFO read at a time, each followed by the runs it let play."""
    return [c for i in range(0, len(data), chunk) for c in ("rx " + data[i:i + chunk].hex(), "take")]


def stream(rows, width, start=0):
    """Rows as the helper sends them: a bundle, or a span when a row repeats the one before."""
    seats = len(rows[0]) // width
    prev, out = bytes(seats * width), b""
    for f, row in enumerate(rows, start):
        out += sb.ls_pad_reset(sb.ls_span(f, 1) if row == prev and f else sb.ls_down(f, prev, row, width))
        prev = row
    return out


def random_rows(rng, seats, width, n):
    rows, row = [], bytearray(seats * width)
    for _ in range(n):
        for s in range(seats):
            if rng.random() < 0.3:
                row[s * width:(s + 1) * width] = rng.getrandbits(8 * width).to_bytes(width, "big")
        rows.append(bytes(row))
    return rows


class Transport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("cc"):
            raise unittest.SkipTest("no host cc")
        cls.tmp = tempfile.mkdtemp()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def hook(self, seats_max, width, drop=False):
        return Hook(self.tmp, seats_max, width, drop)

    def test_bundles_for_2_4_6_7_and_10_seats_come_out_as_sent(self):
        rng = random.Random(1)
        for seats_max, width in BUILDS:
            for seats in sorted({2, seats_max} | ({9, 10} if seats_max == 10 else set())):
                with self.subTest(seats=seats, build=(seats_max, width)):
                    rows = random_rows(rng, seats, width, 200)
                    data = stream(rows, width)
                    got, _, st = self.hook(seats_max, width).run(seats, rx(data))
                    self.assertEqual(got, list(enumerate(rows)))
                    self.assertEqual(st["rx_bad"], 0)
                    want = [r for _, r in sb.LsDownParser(seats, width).feed(data)]
                    self.assertEqual([r for _, r in got], want)     # the helper's model of the receiver agrees

    def test_past_8_seats_the_second_mask_byte_carries_seats_9_and_10(self):
        prev, row = bytes(10), bytes(8) + b"\x11\x22"
        data = sb.ls_down(0, prev, row, 1)
        self.assertEqual(data[2:4], b"\x00\x03")
        got, _, st = self.hook(10, 1).run(10, rx(data))
        self.assertEqual(got, [(0, row)])

    def test_a_mask_bit_past_the_room_is_refused(self):
        for seats_max, width, seats, bad_seat in ((7, 2, 4, 5), (10, 1, 9, 9), (2, 2, 1, 1)):
            with self.subTest(seats=seats, bad=bad_seat):
                prev = bytes((bad_seat + 1) * width)
                row = bytes(bad_seat * width) + b"\x01" * width
                bad = sb.ls_down(0, prev, row, width)      # a mask for bad_seat + 1 seats, sent to a smaller room
                good = sb.ls_down(0, bytes(seats * width), bytes(seats * width - 1) + b"\x05", width)
                got, _, st = self.hook(seats_max, width).run(seats, rx(bad + good))
                self.assertEqual(st["rx_bad"], 1)
                self.assertEqual(got, [(0, bytes(seats * width - 1) + b"\x05")])

    def test_spans_repeat_the_last_bundle_and_a_span_of_0_is_v2(self):
        row = b"\x12\x34\x56\x78"
        data = sb.ls_down(0, bytes(4), row, 2) + sb.ls_span(1, 5) + sb.ls_span(6, 0)
        got, _, st = self.hook(2, 2).run(2, rx(data))
        self.assertEqual(got, [(f, row) for f in range(6)])
        self.assertEqual((st["v2"], st["v3"]), (1, 0))

    def test_a_rate_is_v3_and_every_run_only_at_1(self):
        for runs, every in ((1, 1), (sb.LS_UPK, 0)):
            _, _, st = self.hook(7, 2).run(3, rx(sb.ls_rate(0, runs)))
            self.assertEqual((st["v2"], st["v3"], st["every"]), (1, 1, every))

    def test_reset_marker_resets_once(self):
        _, _, st = self.hook(4, 2).run(4, rx(sb.ls_reset()))
        self.assertEqual(st["resets"], 1)
        _, _, st = self.hook(4, 2).run(4, rx(sb.ls_reset()[:3] + b"\x00"))
        self.assertEqual(st["resets"], 0)

    def test_a_skipped_packet_ending_A9_and_its_padding_do_not_cost_the_next_bundle(self):
        """The hook skips a packet (not its frame) whose check byte is A9."""
        for seats_max, width, seats in ((7, 2, 7), (10, 1, 10), (2, 2, 2)):
            with self.subTest(seats=seats):
                pad = next(p for p in range(1 << (8 * width))
                           if sb.ls_down(5, bytes(seats * width), p.to_bytes(width, "big") + bytes((seats - 1) * width),
                                         width)[-1] == sb.LS_RESET)
                skipped = sb.ls_pad_reset(sb.ls_down(5, bytes(seats * width),
                                                     pad.to_bytes(width, "big") + bytes((seats - 1) * width), width))
                self.assertEqual(skipped[-2:], b"\xa9\x00")
                row = b"\x01" * (seats * width)
                data = skipped + sb.ls_down(0, bytes(seats * width), row, width)
                got, _, st = self.hook(seats_max, width).run(seats, rx(data))
                self.assertEqual((got, st["resets"]), ([(0, row)], 0))

    def fields(self, data, per_field, reads, fifo=16):
        """The commands for a 14400 line handing the hook per_field bytes a field, read `reads` times a field (the
        second, -DLS_READ2's ls_read2(), half a field before the step's): more than `fifo` bytes since the last read
        overrun the FIFO (the rest of them are lost), and the step plays every run whose bundle is in."""
        cmds, i, f = [], 0, 0
        while i < len(data):
            for k in range(reads):
                n = per_field // reads
                got, i = data[i:i + n], i + n
                kind = "r2" if k < reads - 1 else "rx"
                cmds.append(("ov " + got[:fifo].hex()) if len(got) > fifo else ("%s %s" % (kind, got.hex())))
            cmds += ["take", "mark %d" % f]
            f += 1
        return cmds

    def test_with_two_reads_every_runs_bundle_is_played_at_the_same_run_as_with_one(self):
        """#20 B1 point 5 (R11 15:13Z): the second read only fills the queue sooner; a run's bundle is played at the
        same step either way, so it adds no frame of lag."""
        rng = random.Random(7)
        for seats_max, width in BUILDS:
            with self.subTest(build=(seats_max, width)):
                rows = random_rows(rng, seats_max, width, 300)
                data = stream(rows, width)
                one = Hook(self.tmp, seats_max, width)
                two = Hook(self.tmp, seats_max, width, read2=True)
                got1, _, st1 = one.run(seats_max, self.fields(data, 16, 1))
                got2, _, st2 = two.run(seats_max, self.fields(data, 16, 2))
                self.assertEqual(got2, got1)
                self.assertEqual(got1, list(enumerate(rows)))
                self.assertEqual(two.marks, one.marks)      # each run in the same field
                self.assertEqual((st1["rx_bad"], st2["rx_bad"]), (0, 0))

    def test_24_bytes_a_field_overrun_one_read_and_not_two(self):
        """A 14400 line hands the hook 24 bytes a field: read once, the 16-byte FIFO overruns (the helper's window
        holds it to 16 in 1.5 fields); read twice, 12 at a time, never."""
        rng = random.Random(8)
        rows = random_rows(rng, 10, 1, 400)
        data = stream(rows, 1)
        got1, _, st1 = Hook(self.tmp, 10, 1).run(10, self.fields(data, 24, 1))
        got2, _, st2 = Hook(self.tmp, 10, 1, read2=True).run(10, self.fields(data, 24, 2))
        self.assertGreater(st1["rx_bad"] + len(rows) - len(got1), 0)
        self.assertEqual((got2, st2["rx_bad"]), (list(enumerate(rows)), 0))

    def test_the_second_read_never_runs_inside_the_main_contexts_read(self):
        """ls_read2() from an interrupt that lands inside ls_rx() reads nothing (the parser is the main context's
        then); the next read takes the bytes."""
        data = sb.ls_down(0, bytes(2), b"", 1)
        h = Hook(self.tmp, 2, 1, read2=True)
        got, _, st = h.run(2, ["busy " + data.hex(), "take", "mark 0", "read", "take", "mark 1"])
        self.assertEqual(got, [(0, b"")])
        self.assertEqual(h.marks, [(0, 0), (1, 1)])         # nothing read in the busy call; the next read takes it

    def test_a_bundle_over_16_bytes_across_two_reads_at_every_split(self):
        prev, row = bytes(14), bytes(range(1, 15))     # seven changed two-byte pads: 19 bytes
        data = sb.ls_down(0, prev, row, 2) + sb.ls_span(1, 1)
        self.assertGreater(len(data), 16)
        for cut in range(1, len(data)):
            with self.subTest(cut=cut):
                got, _, st = self.hook(7, 2).run(7, ["rx " + data[:cut].hex(), "rx " + data[cut:].hex(), "take"])
                self.assertEqual(got, [(0, row), (1, row)])

    def test_a_packet_across_an_overrun_is_dropped_even_when_its_check_collides(self):
        """The overrun cuts a bundle after a pad's first byte; the next span's A7 and frame byte would read as that pad's
        low byte and a matching check."""
        z = bytes(14)
        x = next(x for x in range(256) if sb.ls_chk(bytes([3, 0x40, x, 0xA7])) == 4)
        row = z[:12] + bytes([x, 0])
        cut = sb.ls_down(3, z, row, 2)
        fifo = sb.ls_down(0, z, z, 2) + sb.ls_span(1, 1) + sb.ls_span(2, 1) + cut[:4]
        self.assertEqual(len(fifo), 16)                 # an overrun means a full FIFO: the bytes lost came after these
        after = sb.ls_span(4, 1)
        got, _, st = self.hook(7, 2).run(7, ["ov " + fifo.hex(), "rx " + after.hex(), "take"])
        self.assertEqual((got, st["rx_bad"]), ([], 1))   # the FIFO's bytes went with the gap: the helper goes back
        got, _, st = self.hook(7, 2).run(7, ["ov " + fifo.hex(), "rx " + after.hex(), "take",
                                             "rx " + (fifo[:12] + cut + after).hex(), "take"])
        self.assertEqual(got, [(0, z), (1, z), (2, z), (3, row), (4, row)])

    def test_a_bad_check_is_counted_and_the_resent_bundle_taken(self):
        good = sb.ls_down(0, bytes(4), b"\x00\x10\x00\x20", 2)
        bad = good[:-1] + bytes([good[-1] ^ 1])
        got, _, st = self.hook(2, 2).run(2, rx(bad + good))
        self.assertEqual((got, st["rx_bad"]), ([(0, b"\x00\x10\x00\x20")], 1))

    def test_packets_up_read_back_as_sent(self):
        for width, (v2, v3) in ((1, (0, 0)), (1, (1, 1)), (2, (0, 0)), (2, (1, 0)), (2, (1, 1)), (4, (0, 0)),
                                (4, (1, 1))):
            with self.subTest(width=width, v=(v2, v3)):
                pad = {1: 0xC3, 2: 0xBEE8, 4: 0xBEE85A81}[width]
                _, sent, _ = self.hook({1: 10, 2: 7, 4: 2}[width], width).run(2, ["v %d %d 0" % (v2, v3),
                                                                               "up %x c0" % pad])
                p = sb.LsUpParser(width)
                self.assertEqual(p.feed(sent[0]), [(0, pad, 0xC0, (sb.LS_LEAD_NONE | sb.LS_LEAD_RESET) if v3 else None)])
                self.assertEqual((p.bad, sent[0][0]), (0, (sb.LS_UPSYNC3, sb.LS_UPSYNC2, sb.SYNC)[(not v3) + (not v2)]))

    def test_v2_sends_a_changed_pad_and_an_unchanged_one_every_upk_runs(self):
        cmds = ["rx " + (sb.ls_down(0, bytes(4), bytes(4), 2) + sb.ls_span(1, 30)).hex(), "v 1 1 0"]
        pads = [0x1000] * 7 + [0x2000] * 7
        _, sent, _ = self.hook(2, 2).run(2, cmds + ["pad %x" % p for p in pads])
        runs = [p[0][0] for p in (sb.LsUpParser(2).feed(s) for s in sent)]
        self.assertEqual(runs, [0, 5, 7, 10])                 # run 0, every LS_UPK, the change at run 7
        _, sent, _ = self.hook(2, 2).run(2, cmds[:1] + ["v 1 1 1"] + ["pad %x" % p for p in pads])
        self.assertEqual(len(sent), len(pads))                # a rate of 1: every run

    def test_a_stick_that_moves_is_a_changed_pad(self):
        cmds = ["rx " + (sb.ls_down(0, bytes(8), bytes(8), 4) + sb.ls_span(1, 30)).hex(), "v 1 1 0"]
        pads = [0x10008081] * 3 + [0x10008481] * 3 + [0x10008485]
        _, sent, _ = self.hook(2, 4).run(2, cmds + ["pad %x" % p for p in pads])
        got = [p[0][:2] for p in (sb.LsUpParser(4).feed(s) for s in sent)]
        self.assertEqual(got, [(0, 0x10008081), (3, 0x10008481), (5, 0x10008481), (6, 0x10008485)])

    def test_a_four_byte_pad_cut_by_an_overrun_does_not_shift_the_next_bundle(self):
        """Two of a pad's four bytes read, then an overrun: the next bundle's pads start at their first byte."""
        row = bytes.fromhex("12345681a0b0c0d1")
        data = sb.ls_down(0, bytes(8), row, 4)
        got, _, st = self.hook(2, 4).run(2, ["rx " + data[:5].hex(), "ov 00", "rx 00", "rx " + data.hex(), "take"])
        self.assertEqual((got, st["rx_bad"]), ([(0, row)], 1))

    def test_all_four_buttons_in_a_pad_go_up_without_start_and_say_nothing(self):
        """One step's pad is no leave: the helper would take it as final while the console plays on. No game is shown
        all four either (many reset on them)."""
        cases = {1: ((0x0F, 0x07), (0xCF, 0xC7), (0x07, 0x07), (0x0E, 0x0E), (0, 0), (0xFF, 0xFF)),  # FF: a sync pad
                 2: ((0x0F00, 0x0700), (0xCFF8, 0xC7F8), (0x0700, 0x0700), (0x0E00, 0x0E00), (0xF0F8, 0xF0F8)),
                 4: ((0x0F000000, 0x07000000), (0xCFF8FC81, 0xC7F8FC81), (0x07000F00, 0x07000F00),
                     (0x0E00FFFF, 0x0E00FFFF), (0x00000F0F, 0x00000F0F), (0xFFFFFFFF, 0xFFFFFFFF))}
        for width, pads in cases.items():
            for pad, up in pads:
                with self.subTest(width=width, pad=hex(pad)):
                    _, sent, _ = self.hook(10 if width == 1 else 2, width).run(2, ["v 1 1 0", "pad %x" % pad])
                    (got,) = sb.LsUpParser(width).feed(sent[0])
                    self.assertEqual((got[1], got[3] & sb.LS_LEAD_LEAVE), (up, 0))

    def test_a_hook_with_its_own_leave_buttons_shows_the_game_all_four(self):
        for pad in (0x0F00, 0x8F08, 0x0870, 0x0F70):
            _, sent, _ = Hook(self.tmp, 2, 2, own=True).run(2, ["v 1 1 0", "pad %x" % pad])
            (got,) = sb.LsUpParser(2).feed(sent[0])
            self.assertEqual((got[1], got[3] & sb.LS_LEAD_LEAVE), (pad, 0))

    def test_leaving_is_said_from_the_hold_on_whatever_the_pad(self):
        for width in (1, 2, 4):
            for held, pad, says in ((0, 0, 0), (1, 0xF << 8 * width - 8, 0), (2, 0xF << 8 * width - 8, 1), (2, 0, 1), (9, 0, 1)):
                with self.subTest(width=width, held=held, pad=hex(pad)):
                    _, sent, _ = self.hook(10 if width == 1 else 2, width).run(2, ["v 1 1 0", "held %d" % held,
                                                                                   "up %x 0" % pad])
                    (got,) = sb.LsUpParser(width).feed(sent[0])
                    self.assertEqual(bool(got[3] & sb.LS_LEAD_LEAVE), bool(says))

    def test_the_console_resets_only_once_a_packet_has_said_so(self):
        """A held pass or an unchanged pad sends nothing for up to 30 fields, and some hooks watch at the vblank."""
        for width in (1, 2, 4):
            go = lambda *cmds: self.hook(10 if width == 1 else 2, width).run(2, ["v 1 1 0", "watch 1 0"] + list(cmds))
            leads = lambda sent: [bool(l & sb.LS_LEAD_LEAVE) for _, _, _, l in sb.LsUpParser(width).feed(b"".join(sent))]
            for held in (1, 0):             # held on, or let go once it is settled
                with self.subTest(width=width, held=held):
                    settle = ["watch 2 1", "watch 40 %d" % held]
                    self.assertEqual(go(*settle)[2]["resets"], 0)
                    _, sent, st = go(*settle, "up 0 0", "watch 3 %d" % held)      # 3 calls: the FIFO empties
                    for n in range(4):          # wherever the count is when it goes up
                        self.assertEqual(go(settle[0], "watch %d %d" % (n, held), "up 0 0", "watch 3 %d" % held)[2]["resets"], 0)
                    self.assertEqual((leads(sent), st["resets"]), ([True], 0))
                    self.assertEqual(go(*settle, "up 0 0", "watch 7 %d" % held)[2]["resets"] > 0, True)
                    self.assertEqual(go(*(settle[:1] + ["up 0 0", "watch 1 %d" % held] * 7))[2]["resets"] > 0, True)
                    self.assertEqual(go("watch 2 1", "watch 66 %d" % held)[2]["resets"], 0)
                    self.assertEqual(go("watch 2 1", "watch 67 %d" % held)[2]["resets"] > 0, True)     # nothing can go up

    def test_a_call_lost_in_a_wait_ends_the_session_and_with_ls_drop_resets_resets_the_console(self):
        """The carrier lost while the hook waits for a bundle: S.seats 0 (the hook plays on as the stock disc); with
        LS_DROP_RESETS (Bomberman's build) SMPC SYSRES first, as on the helper's RESET. A bundle already in is taken
        before the carrier is looked at."""
        first = "rx " + sb.ls_down(0, bytes(10), bytes(10), 1).hex()
        for drop, resets in ((False, 0), (True, 1)):
            with self.subTest(drop=drop):
                _, _, st = self.hook(10, 1, drop).run(10, [first, "take", "dcd 0", "wait"])
                self.assertEqual((st["resets"], st["seats"]), (resets, 0))
                _, _, st = self.hook(10, 1, drop).run(10, [first, "dcd 0", "wait"])
                self.assertEqual((st["resets"], st["seats"]), (0, 10))

    def test_a_uart_that_reads_ff_never_hangs_a_read_and_ends_a_wait_as_a_lost_call(self):
        """LS_LSR_GONE: every register reads 0xFF from now on (no modem answers). Arming, a step and a packet up
        return, and a wait ends the session; with LS_DROP_RESETS it resets the console."""
        for drop, resets in ((False, 0), (True, 1)):
            with self.subTest(drop=drop):
                h = Hook(self.tmp, 10, 1, drop, gone=GONE)
                _, _, st = h.run(10, ["lsr ff 0", "arm", "read", "up 0 0", "wait"])
                self.assertEqual((st["resets"], st["seats"]), (resets, 0))

    def glitch(self, n, at):
        """N reads of 0xFF, from the first read or (4 times) from the AT-th one, inside the wait; then the bundle."""
        first = sb.ls_down(0, bytes(10), bytes(10), 1).hex()
        cmds = ["lsr ff %d %d" % (n, at), "dcdseq 1111 " + first, "wait"] if at else \
            ["lsr ff %d" % n, "rx " + first, "wait"]
        rows, _, st = Hook(self.tmp, 10, 1, gone=GONE).run(10, cmds + ["take"] * (n < GONE))
        return len(rows), st["resets"], st["seats"], st["rx_bad"]

    def test_a_short_glitch_of_ff_costs_nothing(self):
        """Up to 119 in a row, then the modem answers: the bundle is taken, every seat kept; a good read between two
        glitches starts the count again. In a wait a read is about 4 us: 8 of them would be a 30 us glitch."""
        for n in (7, 8, 60, 119):
            for at in (0, 4):
                with self.subTest(n=n, at=at):
                    self.assertEqual(self.glitch(n, at), (1, 0, 10, 0))

    def test_120_reads_of_ff_in_a_wait_are_a_lost_call(self):
        self.assertEqual(self.glitch(GONE, 4)[2], 0)

    def test_an_overrun_that_never_clears_ends_its_drain(self):
        """LSR stuck at 0x63 (data and overrun, never 0xFF): one read and an arm return; the overruns are counted."""
        _, _, st = Hook(self.tmp, 10, 1, gone=GONE).run(10, ["lsr 63 0", "arm", "read"])
        self.assertEqual((st["rx_bad"], st["seats"]), (1, 10))

    VALUES = "06034964 00000001 06034962 EA00FF01"

    def stuck(self, *cmds):
        """The bytes ls_stuck sent, [(field, bytes)]; ten seats, run 1 played."""
        h = Hook(self.tmp, 10, 1, gone=GONE, stuck=True)
        h.run(10, ["rx " + sb.ls_down(0, bytes(10), bytes(10), 1).hex(), "take"] + list(cmds))
        return h.vbl

    def reports(self, vbl):
        """[(field of its first byte, values)] of every whole report, as the helper reads them."""
        r, out, at = sb.StuckReport(), [], None
        for f, b in vbl:
            at = f if not r.buf else at
            self.assertTrue(r.take(b), (f, b))
            out += [(at, v) for v in r.seen]
            r.seen = []
        return out

    def test_a_stopped_main_loop_is_reported_after_15_s_six_times_then_once_a_minute(self):
        vbl = self.stuck("stuck 16000 " + self.VALUES)
        got = self.reports(vbl)
        self.assertEqual(set(v for _, v in got), {(1, 0x06034964, 1, 0x06034962, 0xEA00FF01)})
        at = [f for f, _ in got]
        self.assertEqual(at[0], 901)          # the first of them saw the run move
        self.assertEqual([b - a for a, b in zip(at, at[1:])], [600 + 54] * 5 + [3600 + 54] * 3)
        self.assertLessEqual(max(len(b) for _, b in vbl), 16)

    def test_a_report_stops_where_it_is_once_the_main_loop_runs(self):
        down = "rx " + sb.ls_down(1, bytes(10), bytes(10), 1).hex()
        for cut in (1, 5, 30, 53):
            vbl = self.stuck("stuck %d " % (901 + cut) + self.VALUES, down, "take", "stuck 899 " + self.VALUES)
            self.assertEqual((sum(len(b) for _, b in vbl), self.reports(vbl)), (cut, []), cut)

    def test_nothing_is_reported_in_a_wait_or_from_inside_a_send_or_before_a_session(self):
        self.assertEqual(self.stuck("sending 1", "stuck 5000 " + self.VALUES), [])
        self.assertEqual(self.stuck("waited 2", "stuck 5000 " + self.VALUES), [])
        h = Hook(self.tmp, 10, 1, gone=GONE, stuck=True)
        h.run(0, ["stuck 5000 " + self.VALUES])
        self.assertEqual(h.vbl, [])

    def test_a_send_inside_a_report_ends_it(self):
        vbl = self.stuck("stuck 921 " + self.VALUES, "sending 1", "stuck 1 " + self.VALUES, "sending 0",
                         "stuck 899 " + self.VALUES)
        self.assertEqual(sum(len(b) for _, b in vbl), 20)

    def test_a_uart_with_no_room_or_none_at_all_is_not_written_or_waited_on(self):
        self.assertEqual(self.stuck("lsr 0 0", "stuck 5000 " + self.VALUES), [])

    def test_every_byte_of_a_send_is_under_the_sending_mark(self):
        self.assertEqual(self.stuck("up 1 0", "up 2 0", "marked"), [(0, b"\0")])

    def test_a_send_leaves_the_sending_mark_clear(self):
        self.assertEqual(self.reports(self.stuck("up 1 0", "stuck 1000 " + self.VALUES))[0][0], 901)

    def test_with_ls_drop_resets_the_carrier_must_read_low_twice_in_a_row_before_the_reset(self):
        """A carrier low on one read, then the bundle: Bomberman's build plays on (no reset, every seat kept), also
        with two lows that are not in a row; low on two reads in a row: the reset. Without LS_DROP_RESETS the one low
        read ends the session as before."""
        first = "rx " + sb.ls_down(0, bytes(10), bytes(10), 1).hex()
        second = sb.ls_down(1, bytes(10), bytes(10), 1).hex()
        for drop, dcd, want in ((True, "0", (0, 10, 1)), (True, "010", (0, 10, 1)), (True, "00", (1, 0, 0)),
                                (True, "1100", (1, 0, 0)), (False, "0", (0, 0, 0))):
            with self.subTest(drop=drop, dcd=dcd):
                rows, _, st = self.hook(10, 1, drop).run(10, [first, "take", "dcdseq %s %s" % (dcd, second),
                                                              "wait", "take"])
                self.assertEqual((st["resets"], st["seats"], len(rows) - 1), want)



def fold(v):
    v ^= v >> 16
    v ^= v >> 8
    return (v ^ v >> 6) & 0x3F


class Safeguards(unittest.TestCase):
    """LS_PARTS: the check at run & 3 == 0 is part (run >> 2) & 3 and a wait's packets say so; LS_FREEZE: ls_waiting()
    holds inside ls_wait only."""

    @classmethod
    def setUpClass(cls):
        if not shutil.which("cc"):
            raise unittest.SkipTest("no host cc")
        cls.tmp = tempfile.mkdtemp()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    PARTS = (None, 0x02, 0x12345678, 0x13)

    def checks(self, safe, table=False):
        h = Hook(self.tmp, 2, 2, safe=safe and not table, table=table)
        rows = [bytes(4)] * 17
        cmds = ["part %d %x" % (p, v) for p, v in enumerate(self.PARTS) if v is not None] * (safe or table)
        data = stream(rows, 2)
        cmds += ["v 1 1 1"] + ["rx " + data[i:i + 16].hex() for i in range(0, len(data), 16)] + ["pad 0000"] * 17
        _, sent, _ = h.run(2, cmds)
        p = sb.LsUpParser(2)
        return dict((run, info & 0x3F) for run, _, info, _ in p.feed(b"".join(sent))
                    if info & sb.LS_VALID and run % 4 == 0)

    def test_the_check_comes_in_parts_by_run(self):
        self.assertEqual(self.checks(True), {0: 0x2A, 4: 0x02, 8: fold(0x12345678), 12: 0x13, 16: 0x2A})
        self.assertEqual(self.checks(False), dict((r, 0x2A) for r in range(0, 17, 4)))

    def test_a_table_names_the_parts(self):
        """LS_PARTS_AT: parts 1-3 are the longs the hook's table points at; an empty entry (2 here) is always 0."""
        self.assertEqual(self.checks(False, table=True), {0: 0x2A, 4: 0x02, 8: 0, 12: 0x13, 16: 0x2A})

    def waits(self, safe):
        h = Hook(self.tmp, 2, 2, safe=safe)
        bundle = sb.ls_down(0, bytes(4), bytes(4), 2)
        _, sent, _ = h.run(2, ["v 1 1 0", "dcd 0", "wait", "dcd 1", "rx " + bundle.hex(), "wait"])
        return [info for _, _, info, _ in sb.LsUpParser(2).feed(b"".join(sent))]

    def test_a_waits_packets_say_parts_only_with_ls_parts(self):
        """The first wait sees the carrier lost; the second has its bundle in (a v2 hook then says the wait ended)."""
        self.assertEqual(self.waits(True), [sb.LS_STALL | sb.LS_CAP_PARTS] * 2 + [sb.LS_CAP_PARTS])
        self.assertEqual(self.waits(False), [sb.LS_STALL] * 2 + [0])

    def test_a_waits_packets_say_read2_only_once_a_second_read_has_run(self):
        """LS_READ2 with its interrupt never run (a vector the game left masked) keeps the helper's full window."""
        h = Hook(self.tmp, 2, 2, read2=True)
        b0, b1 = sb.ls_down(0, bytes(4), bytes(4), 2), sb.ls_down(1, bytes(4), bytes(4), 2)
        _, sent, _ = h.run(2, ["v 1 1 0", "rx " + b0.hex(), "wait", "take", "r2 " + b1.hex(), "wait"])
        infos = [info for _, _, info, _ in sb.LsUpParser(2).feed(b"".join(sent))]
        self.assertEqual(infos, [sb.LS_STALL, 0, sb.LS_STALL | sb.LS_CAP_READ2, sb.LS_CAP_READ2])

    def test_ls_waiting_holds_inside_the_wait_only(self):
        h = Hook(self.tmp, 2, 2, safe=True)
        _, _, end = h.run(2, ["v 1 1 0", "dcd 0", "wait"])
        self.assertEqual((end["in_wait"], end["after"]), (1, 0))
        _, _, end = h.run(2, ["v 1 1 0", "dcdseq 1110 00", "wait"])
        self.assertEqual((end["in_wait"], end["after"]), (4, 0))

    def test_a_hold_keeps_its_run_says_waiting_and_leaves_the_uart_alone(self):
        """ls_hold (a watcher's step released before its own load is done): done() asked until it says yes, waiting
        said at every ask and not after, no UART access, and the run's bundle is still the next one played."""
        h = Hook(self.tmp, 2, 2, safe=True)
        rows = [bytes([0xFF] * 4), bytes([0x12, 0x34, 0, 0])]
        for n in (1, 5):
            with self.subTest(asks=n):
                out = subprocess.run([h.exe], input="seats 2\nv 1 1 0\n%s\nhold %d\ntake\n" % (
                    "\n".join(rx(stream(rows, 2))[::2]), n), stdout=subprocess.PIPE, universal_newlines=True,
                    check=True).stdout.split("\n")
                hold = [int(x) for x in next(l for l in out if l.startswith("H ")).split()[1:]]
                self.assertEqual(hold, [n, n, 0, 0, 2])
                self.assertEqual([l for l in out if l.startswith("B ")], ["B 0 ffffffff", "B 1 12340000"])
                self.assertEqual(next(l for l in out if l.startswith("E ")).split()[-1], "0")


HELD, IDLE = "02f0ff", "02ffff"         # a digital pad's three OREGs: A+B+C+Start down, nothing down


class WaitLeave(unittest.TestCase):
    """LS_WAIT_LEAVE: a wait with interrupts masked reads A+B+C+Start itself (a modelled SMPC, 20 passes a field)."""
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def wait(self, held="f1" + HELD + "f0", idle="f1" + IDLE + "f0", down=(0, 9999), end=600, game=0, own=0):
        h = Hook(self.tmp, 2, 2, wleave=True, own=own)
        row = b"\x12\x34\x56\x78"
        cmds = ["held 0", "wleave %s %s %d %d %d %d %s" % (held, idle, *down, end, game, sb.ls_down(0, bytes(4), row, 2).hex()), "take"]
        rows, _, e = h.run(2, cmds)
        return h.left[0], rows, e

    def test_the_combo_held_while_the_partner_is_gone_leaves(self):
        for name, (left, asks, over, _), in ((n, self.wait(down=d)[0]) for n, d in (("from the start", (0, 9999)),
                                                                                    ("from vblank 200", (200, 9999)))):
            self.assertTrue(left, name)
            self.assertLessEqual(left, 340 if name == "from the start" else 480, name)
            self.assertEqual(over, 0, name)

    def test_x_y_z_start_leaves_there_too_where_it_is_the_leave_and_after_as_long_a_hold(self):
        xyz = "f1" + "02f78f" + "f0"
        left = self.wait(held=xyz, own=2)[0][0]
        self.assertTrue(153 <= left <= 165, left)       # asked from vblank 60, 30 fields held, 67 with nothing sent
        self.assertEqual(self.wait(own=2)[0][0], 0)                             # A+B+C+Start
        self.assertEqual(self.wait(held="f1" + "02ff8f" + "f0", own=2)[0][0], 0)        # no Start
        self.assertEqual(self.wait(held="f1" + "02f79f" + "f0", own=2)[0][0], 0)        # no X
        self.assertEqual(self.wait(held=xyz, down=(100, 124), own=2)[0][0], 0)
        self.assertEqual(self.wait(held=xyz)[0][0], 0)

    def test_a_short_wait_never_touches_the_smpc(self):
        (left, asks, _, cleared), rows, _ = self.wait(end=50)
        self.assertEqual((left, asks, cleared, len(rows)), (0, 0, 0, 1))

    def test_short_waits_do_not_add_up(self):
        h, row = Hook(self.tmp, 2, 2, wleave=True), b"\x12\x34\x56\x78"
        cmds = []
        for r in range(3):
            cmds += ["wleave f1%sf0 f1%sf0 0 9999 40 0 %s" % (HELD, IDLE, sb.ls_down(r, row if r else bytes(4), row, 2).hex()), "take"]
        rows, _, _ = h.run(2, cmds)
        self.assertEqual((len(rows), [x[:2] for x in h.left]), (3, [[0, 0]] * 3))

    def test_no_leave_without_the_whole_combo_or_a_pad(self):
        for name, oreg in (("idle", "f1" + IDLE + "f0"), ("no C", "f1" + "02f2ff" + "f0"), ("no B", "f1" + "02f1ff" + "f0"), ("no pads", "f0f0"),
                           ("no pads, an old combo behind", "f0" * 8), ("a mouse", "f1" + "e3f0f0f0" + "f0"),
                           ("the partner's port", "f0f1" + HELD), ("an empty multitap", "16" + "ff" * 6 + "f0")):
            (left, asks, _, _), rows, e = self.wait(held=oreg)
            self.assertEqual((left, e["resets"], e["seats"], len(rows)), (0, 0, 2, 1), name)
            self.assertGreater(asks, 50, name)

    def test_one_reading_of_the_combo_is_no_leave(self):
        self.assertEqual(self.wait(down=(100, 104))[0][0], 0)

    def test_the_first_pad_of_a_multitap_leaves(self):
        self.assertTrue(self.wait(held="16" + "ffff" + HELD + "ff" * 3 + "f0")[0][0])

    def test_a_command_of_the_games_own_is_never_written_over(self):
        (left, _, over, _), _, _ = self.wait(game=90)
        self.assertEqual(over, 0)
        self.assertGreater(left, 90)

    def test_our_answers_interrupt_is_taken_back_and_the_games_own_kept(self):
        self.assertEqual(self.wait(held="f1" + IDLE + "f0")[0][3], 1)
        self.assertEqual(self.wait(held="f1" + IDLE + "f0", game=-1)[0][3], 0)


class MovieAsk(unittest.TestCase):
    """LS_MOVIE's ls_ask: a movie's pad poll asks for its run's bundle and never waits for it."""
    setUpClass, tearDownClass = (Transport.__dict__[k] for k in ("setUpClass", "tearDownClass"))

    def ask(self, cmds, width=2, v="v 1 1 0"):
        """(the answers, the info of every packet that went up)"""
        h = Hook(self.tmp, 2, width, movie=True)
        _, sent, _ = h.run(2, [v] + cmds)
        self.sent = sb.LsUpParser(width).feed(b"".join(sent))
        return h.asks, [info for _, _, info, _ in self.sent]

    def bundle(self, run, width=2):
        return "rx " + (sb.ls_down(run, bytes(2 * width), bytes(2 * width), width) if not run else
                        sb.ls_span(run, 1)).hex()

    def test_it_stalls_at_once_and_every_half_second(self):
        for first in (0, 1, 7, 100):
            with self.subTest(first=first):
                asks, infos = self.ask(["pad 0000"] + ["ask %d" % (first + n) for n in range(95)])
                self.assertEqual((asks, infos[1:]), ([0] * 95, [sb.LS_STALL] * 4))
                self.assertTrue(infos[0] & sb.LS_VALID)

    def test_the_bundle_ends_an_ask_with_one_packet_and_only_then(self):
        asks, infos = self.ask(["pad 0000", "ask 5", "ask 6", self.bundle(0), "ask 7", "take", "pad 0000",
                                self.bundle(1), "ask 8", "take"])
        self.assertEqual(asks, [0, 0, 1, 1])
        self.assertEqual(infos[1:3], [sb.LS_STALL, 0])
        self.assertEqual([fr for fr, _, _, _ in self.sent], [0, 0, 0, 1])   # run 1's was there: its pad, no more
        self.assertEqual(self.ask(["pad 0000", "ask 5", self.bundle(0), "ask 6"], v="v 0 0 0")[1][1:], [sb.LS_STALL])

    def test_an_ask_left_open_by_a_movies_end_is_not_the_next_runs(self):
        asks, infos = self.ask(["pad 0000", "ask 5", self.bundle(0), "take", self.bundle(1), "ask 6", "take", "pad 0000",
                                "ask 7"])
        self.assertEqual(asks, [0, 1, 0])
        self.assertEqual([i for i in infos if not i & sb.LS_VALID], [sb.LS_STALL, sb.LS_STALL])


class LagProbe(unittest.TestCase):
    """PROBE=1 with LS_EARLY_WAIT (Bomberman): the probe's age must go up even when every run waits in its pad read."""

    @classmethod
    def setUpClass(cls):
        if not shutil.which("cc"):
            raise unittest.SkipTest("no host cc")
        cls.tmp = tempfile.mkdtemp()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_every_run_waited_in_the_pad_read_still_reports_the_probe(self):
        cmds, prev = ["v 1 1 0"], bytes(2)
        for r in range(24):
            row = bytes(2)
            cmds += ["probe 1" if r == 3 else "probe 0" if r == 0 else "",
                     "rx " + sb.ls_down(r, prev, row, 1).hex(), "wait", "pad 00"]
            prev = row
        _, sent, _ = Hook(self.tmp, 10, 1, probe=True).run(2, cmds)
        got = [(fr8, info) for fr8, _, info, _ in sb.LsUpParser(1).feed(b"".join(sent))]
        ages = [(fr8, info & 0x3F) for fr8, info in got if info & sb.LS_VALID and fr8 % 8 == 6]
        self.assertTrue(any(info & sb.LS_CAP_PROBE for _, info in got))
        self.assertEqual(ages, [(6, 3), (14, 11), (22, 19)])

class TransportSlot(unittest.TestCase):
    """LS_PADW LS_TRANSPORT (WarCraft II's library): a 12-byte slot of the game's own bytes per seat, never a pad. The
    helper never sends a seat its own slot (it stays as it was), so a 2-seat bundle is one FIFO window; a watcher gets
    both. The leave is the hook's LS_LEAVE_OF, no hash goes up, and up packets (17 bytes) queue for the FIFO."""
    W = 12
    setUpClass, tearDownClass, hook = (Transport.__dict__[k] for k in ("setUpClass", "tearDownClass", "hook"))

    def slot(self, k, seat=0):
        return bytes([0x0F | (k << 4 & 0xF0), 0xFF, 0xF0 | seat, k & 0xFF, 0x0F, 0xE0 | k & 0x1F, 0x41, 1, 2, 3,
                      k & 0xFF, 0xFF ^ seat])

    def test_bundles_come_out_as_sent_for_a_seat_and_a_watcher(self):
        rng = random.Random(7)
        for own in (0, 1, None):
            with self.subTest(own=own):
                rows = random_rows(rng, 2, self.W, 200)
                if own is not None:
                    rows = [r[:own * self.W] + bytes(self.W) + r[(own + 1) * self.W:] for r in rows]
                data = stream(rows, self.W)
                got, _, st = self.hook(2, self.W).run(2, rx(data))
                self.assertEqual((got, st["rx_bad"]), (list(enumerate(rows)), 0))
                self.assertEqual([r for _, r in got], [r for _, r in sb.LsDownParser(2, self.W).feed(data)])
                if own is not None:
                    self.assertLessEqual(max(len(sb.ls_down(f, a, b, self.W)) for f, (a, b) in
                                             enumerate(zip([bytes(24)] + rows, rows))), 16)

    def test_a_slot_cut_by_an_overrun_does_not_shift_the_next_bundle(self):
        """Half a slot read, then an overrun: the next bundle's slots start at their first byte."""
        row = self.slot(3) + self.slot(4, 1)
        data = sb.ls_down(0, bytes(24), row, self.W)
        got, _, st = self.hook(2, self.W).run(2, ["rx " + data[:9].hex(), "ov 00", "rx 00", "rx " + data.hex(), "take"])
        self.assertEqual((got, st["rx_bad"]), ([(0, row)], 1))

    def test_up_packets_read_back_and_the_17th_byte_waits_for_the_next_window(self):
        for v2, v3 in ((0, 0), (1, 0), (1, 1)):
            with self.subTest(v=(v2, v3)):
                slot = self.slot(9)
                _, sent, _ = self.hook(2, self.W).run(2, ["v %d %d 0" % (v2, v3), "up %s c0" % slot.hex(), "tx"])
                pkt = b"".join(sent)
                self.assertEqual(len(pkt), 17 if v3 else 16)
                self.assertEqual(len(sent[0]), 16)              # one FIFO window, then the rest
                (got,) = sb.LsUpParser(self.W).feed(pkt)
                self.assertEqual(got, (0, int.from_bytes(slot, "big"), 0xC0,
                                       (sb.LS_LEAD_NONE | sb.LS_LEAD_RESET) if v3 else None))

    def test_the_leave_is_the_hooks_own_and_never_the_slots_bytes(self):
        for leave in (0, 1):
            with self.subTest(leave=leave):
                _, sent, _ = self.hook(2, self.W).run(2, ["v 1 1 0", "leave %d" % leave,
                                                          "up %s 0" % (bytes([0x0F, 0x0F]) * 6).hex(), "tx"])
                (got,) = sb.LsUpParser(self.W).feed(b"".join(sent))
                self.assertEqual(bool(got[3] & sb.LS_LEAD_LEAVE), bool(leave))

    def test_no_hash_goes_up_and_an_unchanged_slot_only_every_upk_runs(self):
        a, b = self.slot(1), self.slot(1)[:10] + bytes([0x77, 0x01])     # b differs from a in its last word
        cmds = ["rx " + (sb.ls_down(0, bytes(24), bytes(24), self.W) + sb.ls_span(1, 30)).hex(), "v 1 0 0"]
        _, sent, _ = self.hook(2, self.W).run(2, cmds + ["pad %s" % s.hex() for s in [a] * 7 + [b] * 7])
        pkts = sb.LsUpParser(self.W).feed(b"".join(sent))
        self.assertEqual([p[0] for p in pkts], [0, 5, 7, 10])
        self.assertEqual([p[2] & sb.LS_VALID for p in pkts], [0, sb.LS_VALID, sb.LS_VALID, sb.LS_VALID])
        self.assertEqual([p[1] for p in pkts], [int.from_bytes(x, "big") for x in (a, a, b, b)])


class View(unittest.TestCase):
    """LS_VIEW: the seat a console shows, its own or the one a watcher's L (08) and R (80) went to."""
    L, R = "view 08", "view 80"

    def seats(self, *cmds, seats=4):
        with tempfile.TemporaryDirectory() as tmp:
            exe = os.path.join(tmp, "view")
            subprocess.check_call([shutil.which("cc"), "-std=c99", "-Wall", "-Wextra", "-Werror", "-DLS_SEATS=4", "-DLS_PADW=2",
                                   "-DLS_PLACE", "-DLS_VIEW", "-DLS_NO_STUCK", "-o", exe, os.path.join(HERE, "lsnet_host.c")])
            out = subprocess.run([exe], input="seats %d\n%s\n" % (seats, "\n".join(cmds)), stdout=subprocess.PIPE,
                                 universal_newlines=True, check=True).stdout
        return [int(l.split()[1]) for l in out.split("\n") if l.startswith("L ")]

    def place(self, seat, left=0):
        return "rx " + sb.ls_pad_reset(sb.ls_local(left, 0, seat)).hex()

    def test_a_watcher_goes_round_with_l_and_r_a_press_at_a_time(self):
        up = "view 00"
        self.assertEqual(self.seats(self.place(0xFF), self.R, self.R, up, self.R, up, self.R, up, self.R, up, self.L),
                         [1, 1, 1, 2, 2, 3, 3, 0, 0, 3])
        self.assertEqual(self.seats(self.place(0xFF), self.R, up, self.R, seats=2), [1, 1, 0])
        self.assertEqual(self.seats(self.place(0xFF), "view 88", "view 77"), [0, 0])

    def test_it_passes_the_seats_whose_player_left(self):
        up = "view 00"
        self.assertEqual(self.seats(self.place(0xFF, 0b0110), self.R, up, self.R, up, self.L), [3, 3, 0, 0, 3])
        self.assertEqual(self.seats(self.place(0xFF, 0b1111), self.R), [0])     # nobody left to go to: once round

    def test_a_player_sees_his_own_seat_whatever_he_presses(self):
        self.assertEqual(self.seats(self.place(2), "view 00", self.R, "view 00", self.L), [2, 2, 2, 2])
        self.assertEqual(self.seats(self.place(0xFF), self.R, self.place(3), "view 80", self.place(0xFF), "view 80", "view 00",
                                    self.R), [1, 3, 3, 3, 0])

    def test_nothing_moves_before_the_helper_has_named_the_seat(self):
        self.assertEqual(self.seats(self.R, "view 00", self.L), [0, 0, 0])


class Sysres(unittest.TestCase):
    """ls_sysres (sysres_host.c): with Aether's guard installed (0x0600026C = 0x060003C0) HIRQ DCHG is cleared and the
    console jumps to the guard; with no guard but the switchboard's Lite mark at the guard's home (#20) it calls the
    switchboard's SYSRES stub after the mark, so the disc boots again; otherwise, with LS_NO_GUARD, or when the stub
    returns (the reset did not take), the console stops on a solid colour."""

    SYSRES = ["w32 25f800ac 0003ffff", "w16 25e7fffe 021f", "w16 25f80020 0000", "w32 25f800f0 00000000",
              "w32 25f800f4 00000000", "w16 25f800ec 0000", "halt"]
    GUARD = ["r32 0600026c", "w16 25890008 ffdf", "jmp 060003c0"]
    LOOK = ["r32 060003c0"]                          # no Lite mark
    LITE = ["r32 060003c0"]
    REBOOT = ["jsr 060003c8"]                        # the switchboard's SYSRES stub; back here if it did not take

    @classmethod
    def setUpClass(cls):
        if not shutil.which("cc"):
            raise unittest.SkipTest("no host cc")
        cls.tmp = tempfile.mkdtemp()
        cls.exe = {}
        for flag in ("", "-DLS_NO_GUARD", "-DLS_IGR_DIAG", "-DLS_LEAVE_QUIET=3", "-DLS_LEAVE_SET=2"):
            exe = os.path.join(cls.tmp, "sysres" + flag)
            subprocess.check_call([shutil.which("cc"), "-std=gnu99", "-Wall", "-Wextra", "-Werror", "-o", exe] +
                                  [flag] * bool(flag) + [os.path.join(HERE, "sysres_host.c")])
            cls.exe[flag] = exe

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def lines(self, word, flag="", home="sealed"):
        out = subprocess.run([self.exe[flag], "%08x" % word, home], stdout=subprocess.PIPE, universal_newlines=True,
                             check=True, timeout=10).stdout
        return out.strip().split("\n")

    def diag(self, word, home="sealed"):
        """(the report's bytes, the accesses after it) of an LS_IGR_DIAG build."""
        out = self.lines(word, "-DLS_IGR_DIAG", home)
        self.assertEqual(out[:2], ["mask", "r32 0600026c"])
        tx = [l for l in out[2:] if l.startswith("tx ")]
        self.assertEqual(out[2:2 + len(tx)], tx)
        return bytes(int(l[3:], 16) for l in tx), out[2 + len(tx):]

    def test_the_guard_installed_clears_dchg_then_jumps_to_it(self):
        self.assertEqual(self.lines(0x060003C0), ["mask", "r32 0600026c", "w16 25890008 ffdf", "jmp 060003c0"])

    def test_no_guard_stops_on_a_colour(self):
        for word in (0x00001A40, 0, 0x060003C4, 0x060003BF, 0xFFFFFFFF):     # a BIOS SYS_EXECDMP, nothing, near misses
            self.assertEqual(self.lines(word), ["mask", "r32 0600026c"] + self.LOOK + self.SYSRES, hex(word))

    def test_lite_no_guard_resets_once_and_stops_only_if_the_reset_did_not_take(self):
        self.assertEqual(self.lines(0, "", "lite"), ["mask", "r32 0600026c"] + self.LITE + self.REBOOT + self.SYSRES)

    def test_another_word_at_the_guards_home_is_no_mark(self):
        self.assertEqual(self.lines(0, "", "lite-bad"), ["mask", "r32 0600026c"] + self.LITE + self.SYSRES)

    def test_lite_never_overrides_the_guard_or_ls_no_guard(self):
        self.assertEqual(self.lines(0x060003C0, "", "lite"), ["mask"] + self.GUARD)
        self.assertEqual(self.lines(0, "-DLS_NO_GUARD", "lite"), ["mask"] + self.SYSRES)

    def test_ls_no_guard_never_looks_and_stops(self):
        self.assertEqual(self.lines(0x060003C0, "-DLS_NO_GUARD"), ["mask"] + self.SYSRES)

    def test_igr_diag_reports_the_guard_and_the_stub_then_leaves_as_before(self):
        last = (0xFFFFFFA5 - sum(0x2F00 * i + 0x4F22 for i in range(0x151))) & 0xFFFFFFFF
        cases = ((0x060003C0, "sealed", "060003C0 (guard)", "FFFFFFA5 (sealed)", self.GUARD),
                 (0x060003C0, "broken", "060003C0 (guard)", "000000A5 (BROKEN)", self.GUARD),
                 (0x00001A40, "sealed", "00001A40 (NOT the guard)", "FFFFFFA5 (sealed)", self.SYSRES))
        for word, home, g, s, rest in cases:
            line, after = self.diag(word, home)
            self.assertEqual(after, ["r32 0600026c"] + self.LOOK + rest if rest is self.SYSRES else rest, (word, home))
            self.assertEqual(sb.IgrDiag().feed(line), ["IGR diag: leave execdmp=%s stub sum=%s first=00004F22 last=%08X"
                                                       % (g, s, last)], (word, home))
            self.assertFalse(set(line) & {0xA4, 0xA5, 0xA6, 0xA7, 0xA8, 0xA9, 0x7D, 0x2B}, line)
            self.assertEqual(sb.LsUpParser(2).feed(line), [])
            self.assertEqual(sb.Decoder().feed(line), [])

    SAY = 67                                # lsnet.h LS_LEAVE_LAST

    def leave(self, fields, *more, flag=""):
        out = subprocess.run([self.exe[flag], "060003c0", "sealed", fields] + list(more), stdout=subprocess.PIPE,
                             universal_newlines=True, check=True, timeout=10).stdout
        return out.strip().split("\n")

    def leaves_at(self, fields, flag=""):
        """The field its console resets at, or None."""
        out = self.leave(fields, flag=flag)
        if out[-1] != "jmp 060003c0":
            return None
        self.assertEqual(out[-4:-1], ["mask", "r32 0600026c", "w16 25890008 ffdf"])
        return int(out[-5].split()[1])

    def test_leave_watch_settles_on_the_second_field_held_and_resets_once_that_is_said(self):
        for after in ("1", "0"):                # held on, or let go; nothing is sent here, so at the latest
            self.assertEqual(self.leaves_at("01011" + after * 80), 4 + self.SAY)

    def test_leave_watch_with_a_longer_hold(self):
        long = "-DLS_LEAVE_SET=2"
        self.assertIsNone(self.leaves_at("0" + "1" * 29 + "0" * 60, long))
        self.assertIsNone(self.leaves_at("0" + ("1" * 29 + "0") * 4, long))
        self.assertEqual(self.leaves_at("0" + "1" * 30 + "0" * 80, long), 30 + self.SAY)

    @unittest.skipIf("LSNET_REPO" in os.environ, "prove_fail.py's copy has no hooks")
    def test_every_hook_says_a_leave_from_a_count_of_its_own(self):
        """Never from the pad it sends: some add up a step's presses, and no step alone is a leave."""
        hooks = [p for p in glob.glob(os.path.join(HERE, "..", "..", "*", "hook.c"))]
        self.assertGreater(len(hooks), 20)
        for p in hooks:
            with open(p) as f:
                self.assertRegex(f.read(), r"ls_leave_(?:watch|step)\(|ls_lv \+ 1|define LS_LEAVE_OF\(", p)

    def test_leave_watch_one_field_or_no_session_stays(self):
        self.assertFalse([l for l in self.leave("0101010" * 9) if not l.startswith("field")])
        self.assertFalse([l for l in self.leave("0" + "1" * 90, "off") if not l.startswith("field")])

    QUIET = "-DLS_LEAVE_QUIET=3"
    LEFT = ["mask", "r32 0600026c", "w16 25890008 ffdf", "jmp 060003c0"]

    def quiet(self, calls, *more):
        """The index of the call that settled the leave (None: none did), ls_leave_step s/S and ls_leave_field f/F in
        turn after one step let go; nothing is sent here, so its console resets SAY steps later."""
        out = self.leave("s" + calls + "s" * self.SAY, *more, flag=self.QUIET)
        if out[-len(self.LEFT):] != self.LEFT:
            self.assertFalse([l for l in out if not l.startswith("field")], out)
            return None
        return int(out[-len(self.LEFT) - 1].split()[1]) - self.SAY - 1

    def test_leave_field_watches_only_after_the_quiet_fields_with_no_step(self):
        self.assertEqual(self.quiet("FFFFFFF"), 4)          # 3 quiet fields, then two held in a row
        self.assertIsNone(self.quiet("FFFF"))
        self.assertIsNone(self.quiet("SFFFsFFFsFFFs"))      # steps every 4th field: the fields never count
        self.assertIsNone(self.quiet("FFFFfFfFfF"))         # never two in a row
        self.assertEqual(self.quiet("fffffFfFF"), 8)
        self.assertIsNone(self.quiet("FFFFFFFF", "off"))    # no session

    def test_no_field_leaves_while_a_backup_ram_call_holds_it_off(self):
        self.assertIsNone(self.quiet("FFFhFFFFFFFF"))       # the call began at field 3 and has not ended
        self.assertEqual(self.quiet("FFFhFFFFFuFF"), 11)    # ... it ended at 9: the two fields after it
        self.assertEqual(self.quiet("FFFFhFFFFuF"), 10)     # one field counted before the call: the first field after
        self.assertIsNone(self.quiet("FFFFhFFFFuf"))        # let go by then
        self.assertIsNone(self.quiet("hFFFFFFFFu"))

    def test_a_step_starts_the_quiet_fields_again_and_counts_as_before(self):
        self.assertEqual(self.quiet("FFFsFFFFF"), 8)        # the step at 3: fields 4-6 quiet, 7 and 8 held
        self.assertEqual(self.quiet("sSS"), 2)              # steps alone: the second held one, as ls_leave_watch
        self.assertEqual(self.quiet("SfS"), 2)              # a field between two steps is not a release
        self.assertEqual(self.quiet("SFFFF"), 4)            # held at the last step and on into a load: the first watched field
        self.assertIsNone(self.quiet("FFFFs"))              # one watched field, then a step with the pad let go

    def test_igr_diag_off_sends_nothing(self):
        for flag in ("", "-DLS_NO_GUARD"):
            self.assertFalse([l for l in self.lines(0x060003C0, flag) if l.startswith("tx ")], flag)


if __name__ == "__main__":
    unittest.main()
