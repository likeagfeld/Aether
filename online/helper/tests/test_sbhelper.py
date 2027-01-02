#!/usr/bin/env python3
"""sbhelper unit and socket tests, with fault injection.  /usr/bin/python3 -m unittest -v (from helper/tests)
SBHELPER_UNDER_TEST / SBFRAME_UNDER_TEST run them against other copies (prove_fail.py)."""

import importlib.util
import os
import random
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

import test_dte
from wrongrate import rate_change

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
SB = os.path.join(REPO, "sb")                                   # the switchboard's code
SUT = os.environ.get("SBHELPER_UNDER_TEST") or os.path.join(REPO, "helper", "sbhelper.py")
_spec = importlib.util.spec_from_file_location("sbhelper", SUT)
sb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sb)

GAME = 0xA007FED9


def hello_body(ver=1, caps=3, game=GAME, title=b"DIE HARD ARCADE"):
    return bytes([ver]) + struct.pack(">II", caps, game) + bytes([len(title)]) + title


def lenstr(s):
    return bytes([len(s)]) + s


def stuffed_crc(raw):
    """A frame with a deliberately wrong CRC, stuffed correctly."""
    c = sb.crc16(raw) ^ 0x0101
    out = bytearray([0xA5])
    for b in raw + bytes([c >> 8, c & 0xFF]):
        out += bytes([0x7D, b ^ 0x20]) if b in (0xA5, 0x7D, 0x2B) else bytes([b])
    return bytes(out)


class Framing(unittest.TestCase):
    def test_crc_vector(self):
        self.assertEqual(sb.crc16(b"123456789"), 0x29B1)

    def test_roundtrip_and_stuffing(self):
        rnd = random.Random(7)
        for _ in range(300):
            body = bytes(rnd.choice([0xA5, 0x7D, 0x2B, 0x00, rnd.randrange(256)]) for _ in range(rnd.randrange(0, 127)))
            t, s = rnd.randrange(256), rnd.randrange(256)
            f = sb.encode(t, s, body)
            self.assertEqual(f[0], 0xA5)
            self.assertNotIn(0xA5, f[1:])
            self.assertNotIn(0x2B, f)
            self.assertEqual(sb.Decoder().feed(f), [(t, s, body)])

    def test_too_long(self):
        with self.assertRaises(ValueError):
            sb.encode(1, 1, bytes(127))

    def test_byte_at_a_time(self):
        d = sb.Decoder()
        f = sb.encode(0x10, 9, lenstr(b"A+B"))
        got = []
        for b in f:
            got += d.feed(bytes([b]))
        self.assertEqual(got, [(0x10, 9, lenstr(b"A+B"))])

    def test_bad_crc_dropped_next_frame_kept(self):
        d = sb.Decoder()
        raw = bytes([4, 0x12, 5, 0xAA, 0xBB])
        out = d.feed(stuffed_crc(raw) + sb.encode(0x12, 6))
        self.assertEqual(out, [(0x12, 6, b"")])
        self.assertEqual(d.stats["bad_crc"], 1)

    def test_every_single_bit_flip_rejected(self):
        f = sb.encode(0x01, 3, hello_body())
        for i in range(1, len(f)):
            for bit in range(8):
                g = bytearray(f)
                g[i] ^= 1 << bit
                self.assertEqual(sb.Decoder().feed(bytes(g)), [], "flip byte %d bit %d accepted" % (i, bit))

    def test_short_frame_cut_by_next_sync(self):
        d = sb.Decoder()
        f = sb.encode(0x11, 1, struct.pack(">I", GAME) + lenstr(b"X"))
        out = d.feed(f[:5] + sb.encode(0x12, 2))
        self.assertEqual(out, [(0x12, 2, b"")])
        self.assertEqual(d.stats["aborted"], 1)

    def test_truncated_at_end_then_resync(self):
        d = sb.Decoder()
        self.assertEqual(d.feed(sb.encode(0x12, 1)[:-1]), [])
        self.assertEqual(d.feed(sb.encode(0x12, 2)), [(0x12, 2, b"")])

    def test_bad_length(self):
        for ln in (0, 1, 129, 200):
            d = sb.Decoder()
            self.assertEqual(d.feed(bytes([0xA5, ln]) + b"\x01\x02\x03" + sb.encode(0x12, 4)), [(0x12, 4, b"")])
            self.assertEqual(d.stats["bad_len"], 1)

    def test_garbage_between_frames(self):
        rnd = random.Random(3)
        frames = [sb.encode(0x12, i) for i in range(20)]
        stream = b"".join(bytes(rnd.choice([b for b in range(256) if b != 0xA5]) for _ in range(rnd.randrange(40))) + f
                          for f in frames)
        self.assertEqual([s for _, s, _ in sb.Decoder().feed(stream)], list(range(20)))

    def test_random_garbage_never_crashes(self):
        rnd = random.Random(11)
        d = sb.Decoder()
        for _ in range(200):
            d.feed(bytes(rnd.randrange(256) for _ in range(rnd.randrange(64))))
        self.assertEqual(d.feed(sb.encode(0x12, 77)), [(0x12, 77, b"")])

    def test_plus_plus_plus_between_frames(self):
        d = sb.Decoder()
        out = d.feed(sb.encode(0x12, 1) + b"+++" + sb.encode(0x12, 2) + b"+++ATH0\r")
        self.assertEqual([s for _, s, _ in out], [1, 2])
        self.assertEqual(d.stats["escapes"], 2)

    def test_raw_plus_inside_frame_cuts_it(self):
        d = sb.Decoder()
        f = sb.encode(0x10, 1, lenstr(b"ABC"))
        self.assertEqual(d.feed(f[:4] + b"+++" + f[4:]), [])
        self.assertEqual(d.stats["aborted"], 1)
        self.assertEqual(d.stats["escapes"], 1)

    def test_bad_escape_cuts_frame(self):
        d = sb.Decoder()
        d.feed(bytes([0xA5, 0x7D, 0x41]))
        self.assertEqual(d.stats["aborted"], 1)
        d = sb.Decoder()
        self.assertEqual(d.feed(bytes([0xA5, 0x7D, 0x41, 2, 0x12, 1]) + sb.encode(0x12, 3)), [(0x12, 3, b"")])
        self.assertEqual(d.stats["aborted"], 1)

    def test_reattach_sync_run(self):
        self.assertEqual(sb.Decoder().feed(b"\xA5" * 8 + sb.encode(0x01, 1, hello_body())),
                         [(0x01, 1, hello_body())])


class Logic(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "netlink_player.txt")
        self.h = sb.Helper(self.path)
        self.call = self.h.new_call()

    def tearDown(self):
        shutil.rmtree(self.dir)

    def ask(self, t, seq, body=b"", call=None):
        r = self.h.handle(call or self.call, t, seq, body)
        if r is None:
            return None
        out = sb.Decoder().feed(r)
        self.assertEqual(len(out), 1)
        return out[0]

    def welcome(self, seq=1, call=None):
        t, s, body = self.ask(sb.T_HELLO, seq, hello_body(), call)
        self.assertEqual((t, s), (sb.T_WELCOME, seq))
        ver, caps, n = body[0], struct.unpack(">I", body[1:5])[0], body[5]
        name = body[6:6 + n].decode()
        self.assertEqual(len(body), 6 + n + 4)
        return ver, caps, name

    def test_hello_welcome_without_name(self):
        self.assertEqual(self.welcome(), (sb.VERSION, sb.CAPS & ~(sb.CAP_PEERS | sb.CAP_PLAY | sb.CAP_ROOM_STATUS | sb.CAP_DISC_REPORT | sb.CAP_PLAYER_GAMES), ""))
        self.assertEqual((self.h.game, self.h.title), (GAME, "DIE HARD ARCADE"))

    def test_seq_echoed(self):
        self.welcome(seq=200)
        self.assertEqual(self.ask(sb.T_POLL, 33)[:2], (sb.T_STATE, 33))

    def test_old_saturn_refused(self):
        self.assertEqual(self.ask(sb.T_HELLO, 1, hello_body(ver=0)), (sb.T_ERROR, 1, bytes([sb.E_VERSION, sb.VERSION])))
        self.assertEqual(self.ask(sb.T_POLL, 2)[2][0], sb.E_NEED_HELLO)

    def test_short_hello(self):
        self.assertEqual(self.ask(sb.T_HELLO, 1, b"\x01\x00")[2][0], sb.E_BAD_BODY)
        self.assertEqual(self.ask(sb.T_HELLO, 1, hello_body()[:-3])[2][0], sb.E_BAD_BODY)

    def test_requests_need_hello(self):
        for t in (sb.T_SET_NAME, sb.T_MY_GAME, sb.T_POLL, sb.T_BYE):
            self.assertEqual(self.ask(t, 5, lenstr(b"BOB"))[2][0], sb.E_NEED_HELLO)
        self.assertFalse(os.path.exists(self.path))

    def test_set_name_persists_and_survives_a_new_helper(self):
        self.welcome()
        self.assertEqual(self.ask(sb.T_SET_NAME, 2, lenstr(b"RYAN")), (sb.T_OK, 2, b"\x00\x00"))
        with open(self.path) as f:
            self.assertEqual(f.read(), "RYAN\n")
        self.assertEqual(self.welcome(seq=3)[2], "RYAN")
        h2 = sb.Helper(self.path)       # helper restarted: a power-cycled host
        self.h = h2
        self.assertEqual(self.welcome(seq=4, call=h2.new_call())[2], "RYAN")

    def test_name_rules(self):
        self.welcome()
        for good in (b"ATH0", b"A", b"AB CD.!?_-09", b"Z"):
            self.assertEqual(self.ask(sb.T_SET_NAME, 1, lenstr(good))[0], sb.T_OK, good)
        for bad in (b"", b"   ", b"lower", b"ABCDEFGHIJKLM", b"A+B", b"A\x00", b"\xff"):
            self.assertEqual(self.ask(sb.T_SET_NAME, 1, lenstr(bad))[2][0], sb.E_BAD_NAME, bad)
        self.assertEqual(self.ask(sb.T_SET_NAME, 1, b"\x05AB")[2][0], sb.E_BAD_NAME)    # length past the body
        with open(self.path) as f:
            self.assertEqual(f.read(), "Z\n")

    def test_store_failure_reported(self):
        self.h = sb.Helper(os.path.join(self.dir, "missing", "p.txt"))
        self.welcome(call=self.call)
        self.assertEqual(self.ask(sb.T_SET_NAME, 1, lenstr(b"BOB"))[2][0], sb.E_STORE)

    def test_daemon_written_file_is_read(self):
        with open(self.path, "w") as f:
            f.write("  mister one \n")
        self.assertEqual(self.welcome()[2], "MISTER ONE")
        with open(self.path, "w") as f:
            f.write("bad*name\n")
        self.assertEqual(self.welcome()[2], "")

    def test_my_game(self):
        self.welcome()
        body = struct.pack(">I", 0x299ABC16) + lenstr(b"LAST BRONX")
        self.assertEqual(self.ask(sb.T_MY_GAME, 7, body)[0], sb.T_OK)
        self.assertEqual((self.h.game, self.h.title), (0x299ABC16, "LAST BRONX"))
        self.assertEqual(self.ask(sb.T_MY_GAME, 8, b"\x00\x01")[2][0], sb.E_BAD_BODY)

    def test_poll_state_has_no_peers(self):
        self.welcome()
        self.assertEqual(self.ask(sb.T_POLL, 9), (sb.T_STATE, 9, b"\x00\x00"))

    def test_unknown_types_ignored(self):
        self.welcome()
        for t in (0x00, 0x1B, 0x23, 0x39, 0x7E, 0xFF):
            self.assertIsNone(self.h.handle(self.call, t, 1, b""))


class Socket(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "netlink_player.txt")
        self.srv = sb.Server(sb.Helper(self.path), "127.0.0.1", 0)
        self.stop = False
        self.t = threading.Thread(target=self.loop, daemon=True)
        self.t.start()

    def loop(self):
        while not self.stop:
            self.srv.step(0.05)

    def tearDown(self):
        self.stop = True
        self.t.join()
        self.srv.close()
        shutil.rmtree(self.dir)

    def connect(self):
        s = socket.create_connection(self.srv.saturn.addr, timeout=2)
        return s, sb.Decoder()

    def recv_frame(self, s, d):
        while True:
            out = d.feed(s.recv(4096))
            if out:
                return out[0]

    def test_session_over_tcp_with_noise(self):
        s, d = self.connect()
        s.sendall(b"\r\nCONNECT 28800\r\n" + b"\xA5" * 8 + bytes([0x7D, 0x41]) + sb.encode(0x01, 1, hello_body()))
        self.assertEqual(self.recv_frame(s, d)[:2], (sb.T_WELCOME, 1))
        s.sendall(stuffed_crc(bytes([5, 0x10, 2, 3]) + b"BAD") + sb.encode(0x10, 3, lenstr(b"ATH0")))
        self.assertEqual(self.recv_frame(s, d), (sb.T_OK, 3, b"\x00\x00"))
        s.sendall(b"+++")
        time.sleep(0.1)
        s.sendall(b"ATH0\r")
        s.close()
        s, d = self.connect()            # the Saturn redials: same helper, name kept
        s.sendall(sb.encode(0x01, 1, hello_body()))
        t, _, body = self.recv_frame(s, d)
        self.assertEqual(body[6:6 + body[5]], b"ATH0")
        s.close()

    def test_bye_ends_the_call(self):
        s, d = self.connect()
        s.sendall(sb.encode(0x01, 1, hello_body()))
        self.assertEqual(self.recv_frame(s, d)[0], sb.T_WELCOME)
        s.sendall(sb.encode(sb.T_BYE, 2, b"\x00"))
        self.assertEqual(self.recv_frame(s, d)[:2], (sb.T_OK, 2))
        s.sendall(b"+++")                           # its hang-up follows; the call takes it, then ends it
        t0 = time.monotonic()
        s.settimeout(sb.BYE_LINGER_S + 2)
        self.assertEqual(s.recv(10), b"")
        self.assertGreater(time.monotonic() - t0, sb.BYE_LINGER_S - 1)
        s.close()

    def test_silence_after_loading_ends_the_call(self):
        s, d = self.connect()
        s.sendall(sb.encode(0x01, 1, hello_body(ver=5)))
        self.assertEqual(self.recv_frame(s, d)[0], sb.T_WELCOME)
        s.sendall(sb.encode(sb.T_LOADING, 2, struct.pack(">IB", GAME, 0)))
        self.assertEqual(self.recv_frame(s, d)[:2], (sb.T_OK, 2))
        t = time.monotonic()
        s.settimeout(sb.LOADING_DROP_S + 2)
        self.assertEqual(s.recv(10), b"")
        self.assertGreaterEqual(time.monotonic() - t, sb.LOADING_DROP_S - 0.1)
        s.close()

    def test_new_call_replaces_old(self):
        a, _ = self.connect()
        b, d = self.connect()
        b.sendall(sb.encode(0x01, 1, hello_body()))
        self.assertEqual(self.recv_frame(b, d)[0], sb.T_WELCOME)
        a.settimeout(2)
        self.assertEqual(a.recv(10), b"")          # old call closed by the helper
        a.close()
        b.close()


class KeepLine(unittest.TestCase):
    """--keep-line: after LOADING the call waits for the booted disc's reattach instead of the quiet hang-up."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.t = 1000.0
        self.srv = sb.Server(sb.Helper(os.path.join(self.dir, "p.txt")), "127.0.0.1", 0, clock=lambda: self.t)
        self.srv.saturn.line.keep_s = 60.0

    def tearDown(self):
        self.srv.close()
        shutil.rmtree(self.dir)

    def step(self, n=3):
        for _ in range(n):
            self.srv.step(0.02)

    def frame(self, s, d):
        s.setblocking(False)
        for _ in range(100):
            self.srv.step(0.02)
            try:
                data = s.recv(4096)
            except BlockingIOError:
                continue
            out = d.feed(data)
            if out:
                return out[0]
        self.fail("no frame")

    def loading(self):
        s = socket.create_connection(self.srv.saturn.addr, timeout=2)
        d = sb.Decoder()
        s.sendall(sb.encode(0x01, 1, hello_body(ver=5)))
        self.assertEqual(self.frame(s, d)[0], sb.T_WELCOME)
        s.sendall(sb.encode(sb.T_LOADING, 2, struct.pack(">IB", GAME, 0)))
        self.assertEqual(self.frame(s, d)[:2], (sb.T_OK, 2))
        return s, d

    def advance(self, secs):
        self.t += secs
        self.step()

    def test_the_disc_reattaches_on_the_kept_call(self):
        s, d = self.loading()
        with self.assertLogs(sb.log, "INFO") as logs:
            self.advance(sb.LOADING_DROP_S + 1)
            self.advance(20)
            self.assertIsNotNone(self.srv.saturn.conn, "hung up during the wait")
            s.sendall(b"\xA5" * 8 + sb.encode(0x01, 1, hello_body(ver=5)))      # the booted disc, carrier still up
            self.assertEqual(self.frame(s, d)[0], sb.T_WELCOME)
        text = "\n".join(logs.output)
        self.assertIn("keep-line: waiting for reattach", text)
        self.assertIn("keep-line: reattached after 24.0 s", text)
        self.advance(120)                   # back in control mode: no LOADING bound left to hang up on
        self.assertIsNotNone(self.srv.saturn.conn)
        s.close()

    def test_no_reattach_hangs_up_at_the_bound(self):
        s, d = self.loading()
        with self.assertLogs(sb.log, "INFO") as logs:
            self.advance(sb.LOADING_DROP_S + 1)
            self.advance(50)
            self.assertIsNotNone(self.srv.saturn.conn)
            self.advance(10)
            self.assertIsNone(self.srv.saturn.conn)
        self.assertIn("keep-line: no reattach after 64.0 s: hanging up", "\n".join(logs.output))
        s.settimeout(2)
        self.assertEqual(s.recv(10), b"")
        s.close()

    def test_off_by_default(self):
        self.assertEqual(sb.Server(sb.Helper(os.path.join(self.dir, "q.txt")), "127.0.0.1", 0).saturn.line.keep_s, 0.0)

    def test_an_igr_diag_line_is_logged_between_frames_and_split_across_reads(self):
        head = b"IGR1 060003C0 FFFFFFA5 00004F22 D6FD7BE3 00000100"
        line = head + b" %02X\r\n" % (sum(head) & 0xFF)
        s = socket.create_connection(self.srv.saturn.addr, timeout=2)
        d = sb.Decoder()
        with self.assertLogs(sb.log, "INFO") as logs:
            s.sendall(sb.encode(0x01, 1, hello_body(ver=5)) + line[:20])
            self.assertEqual(self.frame(s, d)[0], sb.T_WELCOME)
            s.sendall(line[20:] + sb.encode(sb.T_LOADING, 2, struct.pack(">IB", GAME, 0)))
            self.assertEqual(self.frame(s, d)[:2], (sb.T_OK, 2))
        self.assertIn("call 1: IGR diag: start front=aether execdmp=060003C0 (guard) stub sum=FFFFFFA5 (sealed) "
                      "first=00004F22 last=D6FD7BE3 -> kept", "\n".join(logs.output))
        s.close()
        self.assertEqual(sb.build_parser().parse_args([]).keep_line, 0.0)
        self.srv.saturn.line.keep_s = 0.0
        s, _ = self.loading()
        self.advance(sb.LOADING_DROP_S + 0.1)
        self.assertIsNone(self.srv.saturn.conn)
        s.close()


class KeepReturn(unittest.TestCase):
    """--keep-line: a disc's way back to its menu (BYE_KEEP) and a game's reset keep the call for the menu's HELLO."""
    setUp, tearDown, step, frame, advance = KeepLine.setUp, KeepLine.tearDown, KeepLine.step, KeepLine.frame, \
        KeepLine.advance

    def hello(self, s, d, seq=1):
        s.sendall(b"\xA5" * 8 + sb.encode(0x01, seq, hello_body(ver=5)))
        f = self.frame(s, d)
        self.assertEqual(f[0], sb.T_WELCOME)
        return struct.unpack(">I", f[2][1:5])[0]

    def bye(self, keep=True):
        s = socket.create_connection(self.srv.saturn.addr, timeout=2)
        d = sb.Decoder()
        self.assertTrue(self.hello(s, d) & sb.CAP_KEEP_LINE)
        s.sendall(sb.encode(sb.T_BYE, 2, bytes([sb.BYE_KEEP if keep else 0])))
        self.assertEqual(self.frame(s, d)[:2], (sb.T_OK, 2))
        return s, d

    def reset(self):
        """A lockstep call whose game reset our Saturn (the RESET went out LS_QUIET_S ago): the server's drop."""
        s = socket.create_connection(self.srv.saturn.addr, timeout=2)
        d = sb.Decoder()
        self.hello(s, d)
        c = self.srv.saturn.conn
        c.update(mode="lockstep", ls_dec=sb.Decoder(), reset_t=self.t)
        self.t += sb.LS_QUIET_S + 0.1
        self.srv.saturn._drop_line("our Saturn was reset: its line is free for its next call")
        return s, d

    def test_the_menu_reattaches_after_bye_keep(self):
        with self.assertLogs(sb.log, "INFO") as logs:
            s, d = self.bye()
            self.advance(6)
            self.assertIsNotNone(self.srv.saturn.conn, "hung up on BYE_KEEP")
            self.hello(s, d, 3)
        text = "\n".join(logs.output)
        self.assertIn("keep-line: return (BYE: the Saturn hangs up)", text)
        self.assertIn("keep-line: return: reattached after 6.0 s (HELLO)", text)
        self.advance(120)
        self.assertIsNotNone(self.srv.saturn.conn)
        s.close()

    def test_no_menu_after_bye_keep_hangs_up_at_the_bound(self):
        s, d = self.bye()
        with self.assertLogs(sb.log, "INFO") as logs:
            self.advance(55)
            self.assertIsNotNone(self.srv.saturn.conn)
            self.advance(10)
            self.assertIsNone(self.srv.saturn.conn)
        self.assertIn("keep-line: return: no reattach after 65.0 s: hanging up", "\n".join(logs.output))
        s.settimeout(2)
        self.assertEqual(s.recv(10), b"")
        s.close()

    def test_the_menu_reattaches_after_a_games_reset(self):
        with self.assertLogs(sb.log, "INFO") as logs:
            s, d = self.reset()
            self.advance(5)
            self.assertEqual(self.srv.saturn.conn["mode"], "control")
            self.hello(s, d, 3)
        text = "\n".join(logs.output)
        self.assertIn("keep-line: return (our Saturn was reset", text)
        self.assertIn("keep-line: return: reattached after 5.", text)
        s.close()

    def test_no_menu_after_a_games_reset_hangs_up_at_the_bound(self):
        s, d = self.reset()
        self.advance(55)
        self.assertIsNotNone(self.srv.saturn.conn)
        self.advance(10)
        self.assertIsNone(self.srv.saturn.conn)
        s.close()

    def test_off_by_default(self):
        self.srv.saturn.line.keep_s = 0.0
        with self.assertLogs(sb.log, "INFO") as logs:
            s = socket.create_connection(self.srv.saturn.addr, timeout=2)
            d = sb.Decoder()
            self.assertFalse(self.hello(s, d) & sb.CAP_KEEP_LINE)
            s.sendall(sb.encode(sb.T_BYE, 2, bytes([sb.BYE_KEEP])))       # a disc that sent it anyway: the call ends
            self.assertEqual(self.frame(s, d)[:2], (sb.T_OK, 2))
            self.step()
            self.assertIsNone(self.srv.saturn.conn)
            s.close()
            s, d = self.reset()
            self.assertIsNone(self.srv.saturn.conn)
            s.close()
        self.assertNotIn("keep-line", "\n".join(logs.output))

    def test_plain_bye_still_hangs_up(self):
        s, d = self.bye(keep=False)
        self.step()
        self.assertIsNone(self.srv.saturn.conn)
        s.close()

    def test_a_hang_up_during_the_wait_says_when_the_last_byte_came(self):
        with self.assertLogs(sb.log, "INFO") as logs:
            s, d = self.bye()
            self.t += 1.5
            s.sendall(b"+++")
            self.step()
            self.advance(1.5)
            s.close()
            self.step()
        self.assertIsNone(self.srv.saturn.conn)
        self.assertIn("keep-line: return: the call ended 3.0 s after the return, before a reattach (hung up; last "
                      "byte from the Saturn 1.5 s after the return)", "\n".join(logs.output))

    def test_a_hang_up_with_no_byte_during_the_wait_says_so(self):
        with self.assertLogs(sb.log, "INFO") as logs:
            s, d = self.bye()
            self.advance(2)
            s.close()
            self.step()
        self.assertIsNone(self.srv.saturn.conn)
        text = "\n".join(logs.output)
        self.assertIn("keep-line: return: the call ended 2.0 s after the return, before a reattach (hung up; no byte "
                      "from the Saturn since the return)", text)
        self.assertNotIn("keep-line bytes", text)


class LeaveReturn(unittest.TestCase):
    """A game left with A+B+C+Start whose hook reset the console itself, over a real call: the session ends without a
    RESET and the call is kept for the menu; a console that was only loading is still heard, and reset once released."""
    KEEP = 60.0
    LEAD = sb.LS_LEAD_RESET | sb.LS_LEAD_NONE

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.t = 1000.0
        clock = lambda: self.t      # noqa: E731
        links = sb.Links(port=0, host="127.0.0.1", clock=clock, lobby=False)
        links.ls = sb.Lockstep(links)
        self.links = links
        self.srv = sb.Server(sb.Helper(os.path.join(self.dir, "p.txt"), links, clock=clock), "127.0.0.1", 0, clock=clock)
        self.srv.saturn.line.keep_s = self.KEEP
        self.s = socket.create_connection(self.srv.saturn.addr, timeout=2)
        self.s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)    # Nagle holds a packet 40 ms; the clock is ours
        self.d = sb.Decoder()
        KeepReturn.hello(self, self.s, self.d)
        links.ls._begin(0x1234, GAME, 1, 2, 0, links.hid, 2, ["P"])
        self.assertTrue(links.ls.boot.go(GAME))
        self.srv.saturn.conn.update(mode="lockstep", ls_dec=sb.Decoder())
        self.got = b""
        for r in range(20):
            self.up(r)
            self.advance(0.05)

    def tearDown(self):
        self.s.close()
        self.srv.close()
        shutil.rmtree(self.dir)

    frame = KeepLine.frame

    def advance(self, secs, dt=0.25):
        end = self.t + secs
        while self.t < end - 1e-6:
            self.t = min(end, self.t + dt)
            for _ in range(2):
                self.srv.step(0.002)
            self.s.setblocking(False)
            try:
                self.got += self.s.recv(4096)
            except (BlockingIOError, OSError):
                pass

    def up(self, r, leave=False, stall=0):
        self.s.sendall(sb.ls_up(r, 0x0F00 if leave else 0, stall, 2, v2=True,
                                lead=self.LEAD | (sb.LS_LEAD_LEAVE if leave else 0)))

    def resets(self):
        return self.got.count(sb.ls_reset())

    def test_the_call_is_kept_and_a_menu_back_34_s_later_reattaches(self):
        with self.assertLogs(sb.log, "INFO") as logs:
            self.up(20, leave=True)
            self.advance(3.0)
            self.assertIsNone(self.links.ls.sid)
            self.assertEqual(self.srv.saturn.conn["mode"], "control")          # its 60 s run from here
            self.advance(34.4 - 3.0)
            KeepReturn.hello(self, self.s, self.d, 3)
        self.assertIn("reattached after 3", "\n".join(logs.output))
        self.assertEqual(self.resets(), 0)
        self.advance(120)
        self.assertIsNotNone(self.srv.saturn.conn)
        self.assertEqual(self.resets(), 0)

    def test_a_disc_reset_in_its_game_is_sent_back_to_its_menu_on_the_kept_call(self):
        self.srv.helper.loads.menu_disc = [GAME, sb.RESET_LOADS]              # Aether launched it
        self.srv.saturn.line.keep_s = 240.0
        self.up(18)                                                     # an old run: its hook keeps alive
        self.advance(sb.LS_QUIET_WAIT_S + 1)
        self.assertEqual(self.srv.saturn.conn["mode"], "control")
        self.advance(sb.RESET_REDIAL_S + 20)
        KeepReturn.hello(self, self.s, self.d, 3)
        self.s.sendall(sb.encode(sb.T_POLL, 4, b"\0\0"))
        t, _, body = self.frame(self.s, self.d)
        self.assertEqual((t, body[:5]), (sb.T_LOAD, struct.pack(">IB", sb.LOBBY_PICK, sb.LOAD_RETURN)))

    def test_a_load_released_is_reset_on_the_kept_call_and_its_60_s_start_there(self):
        self.up(20, leave=True)
        self.advance(9.6)
        self.assertEqual((self.srv.saturn.conn["mode"], self.resets()), ("control", 0))
        self.up(21)
        self.advance(0.5)
        self.assertEqual(self.resets(), 3)
        self.advance(self.KEEP - 2)
        self.assertIsNotNone(self.srv.saturn.conn)
        KeepReturn.hello(self, self.s, self.d, 3)
        self.advance(5)
        self.assertEqual(self.resets(), 3)

    def test_a_load_still_held_is_not_reset_on_the_kept_call(self):
        self.up(20, leave=True)
        self.advance(9.6)
        for _ in range(4):
            self.up(21, leave=True, stall=sb.LS_STALL)
            self.advance(0.5)
        self.assertEqual(self.resets(), 0)
        self.up(21)
        self.advance(0.5)
        self.assertEqual(self.resets(), 3)

    def test_a_menu_back_on_the_call_ends_the_watch(self):
        self.up(20, leave=True)
        self.advance(5.0)
        KeepReturn.hello(self, self.s, self.d, 3)
        with self.assertLogs(sb.log, "INFO") as logs:
            sb.log.info("back")
            self.up(21)                                                 # stray bytes: the menu is never sent a RESET
            self.advance(3.0)
        self.assertEqual(self.resets(), 0)
        self.assertNotIn("resets the console", "\n".join(logs.output))

    def alive(self):
        """Its hook keeps alive (Saturn Bomberman's): an old run, as in a load. Silent LS_QUIET_S is then a reset."""
        self.s.sendall(sb.ls_up(18, 0, 0, 2, v2=True, lead=self.LEAD))
        self.advance(0.05)
        self.assertTrue(self.links.ls.feed.keepalive)

    def test_a_keepalive_hook_that_pressed_and_went_quiet_keeps_its_call_and_gets_no_reset(self):
        self.alive()
        self.up(20, leave=True)
        self.advance(sb.LS_LEAVE_GONE_S - 0.25)                         # the quiet end's 1.5 s, not the leave's 2 s
        self.assertIsNone(self.links.ls.sid)
        self.advance(3.0)
        self.assertEqual((self.srv.saturn.conn["mode"], self.resets()), ("control", 0))
        self.advance(6.0)
        self.up(21)                                                     # it was only loading, and its buttons are up
        self.advance(0.5)
        self.assertEqual(self.resets(), 3)

    def test_a_keepalive_hook_that_pressed_and_went_quiet_is_not_hung_up_on_while_the_combo_may_be_held(self):
        """Without --keep-line the quiet end hung up at once, on which a waiting hook resets its console."""
        self.srv.saturn.line.keep_s = 0.0
        self.alive()
        self.up(20, leave=True)
        self.advance(sb.LS_LEAVE_HOLD_S - 0.5)
        self.assertIsNone(self.links.ls.sid)
        self.assertIsNotNone(self.srv.saturn.conn)
        self.assertEqual(self.resets(), 0)
        self.advance(1.0)
        self.assertIsNone(self.srv.saturn.conn)                                # its line is free for its redial

    def test_a_keepalive_hook_that_went_quiet_without_the_leave_bit_is_reset_and_hung_up_on_as_before(self):
        self.srv.saturn.line.keep_s = 0.0
        self.alive()
        self.up(20)
        self.advance(sb.LS_QUIET_S + 0.25)
        self.assertIsNone(self.links.ls.sid)
        self.assertEqual(self.resets(), 3)
        self.assertIsNotNone(self.srv.saturn.conn)                             # the RESET has LS_QUIET_S to go out
        self.advance(sb.LS_QUIET_S + 0.5)
        self.assertIsNone(self.srv.saturn.conn)

    def test_without_keep_line_the_call_is_not_dropped_while_the_combo_may_be_held(self):
        """A dropped call makes a waiting hook reset its console: not before today's bound."""
        self.srv.saturn.line.keep_s = 0.0
        self.up(20, leave=True)
        self.advance(sb.LS_LEAVE_HOLD_S - 0.5)
        self.assertIsNone(self.links.ls.sid)
        self.assertIsNotNone(self.srv.saturn.conn)
        self.advance(1.0)
        self.assertIsNone(self.srv.saturn.conn)                                # its line is free for its redial


def marker_hello(seq=1, caps=3):
    return b"\xA5" * 8 + sb.encode(0x01, seq, hello_body(ver=5, caps=caps))


class WrongRate(unittest.TestCase):
    """A re-attach try at the wrong UART divisor: what the call's modem passes on is noise to the helper."""

    def test_the_model_is_the_identity_at_the_same_rate(self):
        data = bytes(range(256))
        self.assertEqual(rate_change(data, 8, 8), data)
        self.assertEqual(rate_change(data, 4, 4), data)
        self.assertNotEqual(rate_change(data, 4, 8), data)

    def test_garbage_from_the_wrong_rate_then_a_valid_hello_is_accepted(self):
        pluses = 0
        for title in (b"DIE HARD ARCADE", b"LINK TEST", b"SATURN ONLINE", b"BOMBERMAN", b"GUARDIAN HEROES"):
            for caps, seq in ((3, 1), (0x0002E0FF, 2), (0x7FFFF, 3)):
                body = hello_body(ver=5, caps=caps, title=title)
                hello = b"\xA5" * 8 + sb.encode(0x01, seq, body)
                for tx, rx in ((4, 8), (8, 4)):
                    for lead in range(1, 40):
                        junk = rate_change(hello * 4, tx, rx, lead)
                        self.assertTrue(junk)
                        self.assertNotIn(0xA5, junk)            # so no frame starts inside it
                        pluses += junk.count(b"+")
                        d = sb.Decoder()
                        self.assertEqual(d.feed(junk + hello), [(0x01, seq, body)])
                        self.assertEqual(d.stats["escapes"], 0, (title, caps, tx, rx, lead))
        self.assertGreater(pluses, 0)                           # the sweep reaches the decoder's plus counting

    def test_a_wrong_rate_try_cut_short_by_the_right_one(self):
        hello = marker_hello()
        for tx, rx in ((4, 8), (8, 4)):
            junk = rate_change(hello * 4, tx, rx)
            for cut in range(1, len(junk), 7):
                self.assertEqual(sb.Decoder().feed(junk[:cut] + hello), [(0x01, 1, hello_body(ver=5))], (tx, rx, cut))

    def test_a_wrong_rate_try_never_holds_the_modems_escape(self):
        for title in (b"DIE HARD ARCADE", b"LINK TEST", b"SATURN ONLINE", b"BOMBERMAN"):
            hello = b"\xA5" * 8 + sb.encode(0x01, 1, hello_body(ver=5, caps=0x0002E0FF, title=title))
            for tx, rx in ((4, 8), (8, 4)):
                for lead in range(1, 40):
                    self.assertNotIn(b"+++", rate_change(hello * 4, tx, rx, lead), (title, tx, rx, lead))


class KeepLineWrongRate(unittest.TestCase):
    """--keep-line: a disc whose first re-attach try is at the wrong divisor re-attaches on its second."""
    setUp, tearDown, step, frame, advance, loading = KeepLine.setUp, KeepLine.tearDown, KeepLine.step, \
        KeepLine.frame, KeepLine.advance, KeepLine.loading

    def test_a_wrong_rate_try_then_the_right_one_reattaches_once(self):
        for tx, rx in ((4, 8), (8, 4)):
            s, d = self.loading()
            with self.assertLogs(sb.log, "INFO") as logs:
                self.advance(sb.LOADING_DROP_S + 1)
                s.sendall(rate_change(marker_hello() * 4, tx, rx))
                self.advance(3)
                self.assertIsNotNone(self.srv.saturn.conn)
                s.sendall(marker_hello())
                self.assertEqual(self.frame(s, d)[0], sb.T_WELCOME)
            text = "\n".join(logs.output)
            self.assertEqual(text.count("keep-line: reattached after"), 1, (tx, rx))
            s.close()
            self.srv.close()
            self.setUp()


class KeepReturnWrongRate(unittest.TestCase):
    """--keep-line: the menu's or the disc's re-attach after BYE_KEEP or a game's reset, its first try at the wrong
    divisor."""
    setUp, tearDown, step, frame, advance = KeepLine.setUp, KeepLine.tearDown, KeepLine.step, KeepLine.frame, \
        KeepLine.advance
    hello, bye, reset = KeepReturn.hello, KeepReturn.bye, KeepReturn.reset

    def check(self, start, why):
        with self.assertLogs(sb.log, "INFO") as logs:
            s, d = start()
            self.advance(3)
            s.sendall(rate_change(marker_hello(3) * 4, 4, 8))
            self.advance(3)
            self.assertIsNotNone(self.srv.saturn.conn)
            self.hello(s, d, 3)
        text = "\n".join(logs.output)
        self.assertIn(why, text)
        self.assertEqual(text.count("reattached after"), 1)
        self.assertNotIn("relay", text)
        s.close()

    def test_the_menu_reattaches_after_bye_keep_and_a_wrong_rate_try(self):
        self.check(self.bye, "keep-line: return: reattached after 6.0 s (HELLO)")

    def test_the_menu_reattaches_after_a_games_reset_and_a_wrong_rate_try(self):
        self.check(self.reset, "keep-line: return: reattached after 6.")


class DteLines(unittest.TestCase):
    def line(self, head):
        return head + b" %02X\r\n" % (sum(head) & 0xFF)

    def test_the_lines_are_logged_split_and_noisy(self):
        stream = (b"junk\xa5\x06" + self.line(b"SBDTE 4 L 1 0") + bytes(range(200)) +
                  self.line(b"SBATI SEGA NetLink Adapter MP1.00") + self.line(b"SBATI ") + self.line(b"SBDTE 8 D 0 90"))
        dd, got = sb.DteDiag(), []
        for i in range(len(stream)):
            got += dd.feed(stream[i:i + 1])
        self.assertEqual(got, ["serial line: 28800 (the UART's latch), try 1", "modem: 'SEGA NetLink Adapter MP1.00'",
                               "modem: ''", "serial line: 14400 (default), dialled here after 90 fields"])
        self.assertEqual(dd.bps, 14400)

    def test_a_changed_byte_or_another_speed_is_dropped(self):
        a = bytearray(self.line(b"SBDTE 8 D 2 0"))
        a[6] = ord("4")
        dd = sb.DteDiag()
        self.assertEqual(dd.feed(bytes(a)) + dd.feed(self.line(b"SBDTE 0 D 2 0")), [])
        self.assertEqual(dd.bps, 0)

    def test_the_lines_are_noise_to_the_frame_parser(self):
        for ln in (self.line(b"SBDTE 4 L 1 12"), self.line(b"SBATI SEGA NetLink Adapter MP1.00")):
            d = sb.Decoder()
            self.assertEqual(d.feed(ln + sb.encode(0x12, 4)), [(0x12, 4, b"")])
            self.assertEqual(d.stats["escapes"], 0)

    def test_the_line_the_disc_writes_is_the_one_read_here(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = subprocess.run([test_dte.build(tmp), "call", "4", "8", "1"], stdout=subprocess.PIPE, check=True).stdout
        self.assertEqual(sb.DteDiag().feed(out.splitlines()[-1] + b"\r\n"),
                         ["serial line: 14400 (the UART's latch), try 2"])

    def test_the_call_keeps_what_its_saturn_said_and_the_next_starts_unknown(self):
        k = KeepLine("setUp")
        k.setUp()
        try:
            links = k.srv.links = k.srv.saturn.links = mock.MagicMock(**{"relay.patch": None})
            k.srv.saturn.line.said_bps = 9
            s = socket.create_connection(k.srv.saturn.addr, timeout=2)
            with self.assertLogs(sb.log, "INFO") as logs:
                k.srv.saturn._accept()
                self.assertEqual(k.srv.saturn.line.said_bps, 0)
                s.sendall(self.line(b"SBDTE 4 A 0 200"))
                k.srv.saturn._read()
            self.assertEqual(k.srv.saturn.line.said_bps, 28800)
            self.assertIn("call 1: serial line: 28800 (the modem's ATI0), dialled here after 200 fields",
                          "\n".join(logs.output))
            s.close()
        finally:
            k.srv.links = k.srv.saturn.links = None
            k.tearDown()


class KeepLineBytes(unittest.TestCase):
    """--debug-keep-line-bytes: every byte from our Saturn during a keep-line wait, in hex, and a summary at its end."""
    step, frame, advance, loading = KeepLine.step, KeepLine.frame, KeepLine.advance, KeepLine.loading
    hello, bye = KeepReturn.hello, KeepReturn.bye

    def setUp(self):
        KeepLine.setUp(self)
        self.srv.saturn.keep_line_bytes = True

    def tearDown(self):
        KeepLine.tearDown(self)

    def send_at(self, secs, data, s):
        self.t += secs
        s.sendall(data)
        self.step()

    def test_bytes_after_a_return_are_logged_in_hex_with_a_summary(self):
        with self.assertLogs(sb.log, "INFO") as logs:
            s, d = self.bye()
            self.send_at(1.2, b"\xA5" * 8 + b"\x01\x02", s)
            self.send_at(0.5, b"+++", s)
            self.advance(1.0)
            s.close()
            self.step()
        text = "\n".join(logs.output)
        self.assertIn("keep-line bytes: return: +1.20 s: 10 bytes: A5 A5 A5 A5 A5 A5 A5 A5 01 02", text)
        self.assertIn("keep-line bytes: return: +1.70 s: 3 bytes: 2B 2B 2B", text)
        self.assertIn("keep-line bytes: return: wait over (hung up): 13 bytes, first +1.20 s, last +1.70 s, "
                      "an A5 A5 run seen", text)
        self.assertIn("(hung up; last byte from the Saturn 1.7 s after the return; 13 bytes during the wait)", text)

    def test_bytes_within_100_ms_share_a_line_and_a_line_shows_64(self):
        with self.assertLogs(sb.log, "INFO") as logs:
            s, d = self.bye()
            self.send_at(1.0, bytes(range(50)), s)
            self.send_at(0.05, bytes(range(50, 100)), s)
            self.advance(1.0)
            s.close()
            self.step()
        text = "\n".join(logs.output)
        shown = " ".join("%02X" % b for b in range(64))
        self.assertIn("keep-line bytes: return: +1.00 s: 100 bytes: %s ... (+36)" % shown, text)
        self.assertIn("100 bytes, first +1.00 s, last +1.05 s, no A5 A5 run", text)

    def test_a_pending_line_is_logged_once_its_100_ms_are_up(self):
        with self.assertLogs(sb.log, "INFO") as logs:
            s, d = self.bye()
            self.send_at(1.0, b"\x41", s)
            self.advance(0.2)
            self.assertIn("keep-line bytes: return: +1.00 s: 1 bytes: 41", "\n".join(logs.output))
            s.close()
            self.step()

    def test_the_hex_shown_per_wait_is_capped(self):
        with self.assertLogs(sb.log, "INFO") as logs:
            s, d = self.bye()
            for _ in range(sb.KEEP_BYTES_MAX // 64 + 10):
                self.send_at(0.2, b"\x55" * 64, s)
            s.close()
            self.step()
        text = "\n".join(logs.output)
        lines = [l for l in logs.output if ": 64 bytes: 55" in l]
        self.assertEqual(len(lines), sb.KEEP_BYTES_MAX // 64)
        self.assertIn("keep-line bytes: return: %d bytes shown: the rest of this wait is counted, not shown"
                      % sb.KEEP_BYTES_MAX, text)
        self.assertIn("%d bytes, first" % (sb.KEEP_BYTES_MAX + 640), text)
        self.assertIn("... 640 more bytes not shown", text)

    def test_the_wait_after_loading_ends_at_the_reattach(self):
        s, d = self.loading()
        with self.assertLogs(sb.log, "INFO") as logs:
            self.advance(sb.LOADING_DROP_S + 1)
            self.t += 1.0
            hello = b"\xA5" * 8 + sb.encode(0x01, 1, hello_body(ver=5))
            s.sendall(hello)
            self.assertEqual(self.frame(s, d)[0], sb.T_WELCOME)
        text = "\n".join(logs.output)
        self.assertIn("keep-line bytes: +%.2f s: %d bytes: A5 A5 A5" % (sb.LOADING_DROP_S + 2, len(hello)), text)
        self.assertIn("keep-line bytes: wait over (reattached): %d bytes, first +%.2f s" %
                      (len(hello), sb.LOADING_DROP_S + 2), text)
        self.assertIn("an A5 A5 run seen", text)
        self.assertNotIn("kb", self.srv.saturn.conn)
        s.close()

    def test_no_byte_until_the_bound_says_none(self):
        s, d = self.bye()
        with self.assertLogs(sb.log, "INFO") as logs:
            self.advance(65)
        self.assertIsNone(self.srv.saturn.conn)
        self.assertIn("keep-line bytes: return: wait over (no reattach): no bytes from the Saturn",
                      "\n".join(logs.output))
        s.close()

    def test_off_by_default_and_nothing_kept(self):
        other = sb.Server(sb.Helper(os.path.join(self.dir, "q.txt")), "127.0.0.1", 0)
        self.assertFalse(other.saturn.keep_line_bytes)
        other.close()
        self.assertFalse(sb.build_parser().parse_args([]).debug_keep_line_bytes)
        self.assertTrue(sb.build_parser().parse_args(["--debug-keep-line-bytes"]).debug_keep_line_bytes)
        os.environ["SBHELPER_DEBUG_KEEP_LINE_BYTES"] = "1"
        try:
            self.assertTrue(sb.build_parser().parse_args([]).debug_keep_line_bytes)
        finally:
            del os.environ["SBHELPER_DEBUG_KEEP_LINE_BYTES"]
        self.srv.saturn.keep_line_bytes = False
        with self.assertLogs(sb.log, "INFO") as logs:
            s, d = self.bye()
            self.send_at(1.0, b"\xA5" * 8, s)
            self.assertNotIn("kb", self.srv.saturn.conn)
            s.close()
            self.step()
        self.assertNotIn("keep-line bytes", "\n".join(logs.output))

    def test_bytes_outside_a_wait_are_not_logged(self):
        with self.assertLogs(sb.log, "INFO") as logs:
            s = socket.create_connection(self.srv.saturn.addr, timeout=2)
            d = sb.Decoder()
            self.hello(s, d)
            s.sendall(b"\x41\x42")
            self.step()
            s.close()
            self.step()
        self.assertNotIn("keep-line bytes", "\n".join(logs.output))


class Process(unittest.TestCase):
    def test_launch_contract_env(self):
        d = tempfile.mkdtemp()
        try:
            with socket.socket() as probe:
                probe.bind(("127.0.0.1", 0))
                port = probe.getsockname()[1]
            pf = os.path.join(d, "netlink_player.txt")
            env = dict(os.environ, SBHELPER_HOST="127.0.0.1", SBHELPER_PORT=str(port), SBHELPER_PLAYER_FILE=pf,
                       SBHELPER_NETLINK=d, SBHELPER_UDP_PORT="0")
            p = subprocess.Popen([sys.executable, SUT], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            try:
                for _ in range(50):
                    try:
                        s = socket.create_connection(("127.0.0.1", port), timeout=2)
                        break
                    except OSError:
                        time.sleep(0.1)
                dec = sb.Decoder()
                s.sendall(sb.encode(0x01, 1, hello_body()) + sb.encode(0x10, 2, lenstr(b"PROC")))
                got = []
                while len(got) < 2:
                    got += dec.feed(s.recv(4096))
                self.assertEqual([g[0] for g in got], [sb.T_WELCOME, sb.T_OK])
                s.close()
                with open(pf) as f:
                    self.assertEqual(f.read(), "PROC\n")
            finally:
                p.terminate()
                out = p.communicate(timeout=5)[0].decode()
            self.assertIn("listening on 127.0.0.1:%d" % port, out)
            self.assertIn("HELLO ver 1 caps 00000003 game A007FED9", out)
            self.assertIn("SET_NAME 'PROC' stored", out)
        finally:
            shutil.rmtree(d)

    def test_matchmaker_falls_back_when_netlink_py_cannot_import(self):
        d = tempfile.mkdtemp()
        try:
            with open(os.path.join(d, "netlink.py"), "w") as f:
                f.write("import requests_absent_here\n")
            sys.modules.pop("netlink", None)
            mm = sb.default_matchmaker(d)
            self.assertIsInstance(mm, sb.HttpMatchmaker)
            self.assertEqual(mm.url, "https://saturn.dreampipe.net/match_service.php")
            self.assertTrue(mm.UA.startswith("Mozilla/5.0"))
        finally:
            sys.path[:] = [p for p in sys.path if not p.startswith(d)]
            sys.modules.pop("netlink", None)
            shutil.rmtree(d)


class CrossCheckC(unittest.TestCase):
    """sbframe.c (the Saturn's framing) against this file's, built for the host."""

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp()
        cls.exe = os.path.join(cls.dir, "cframe")
        cc = shutil.which("cc")
        if not cc:
            raise unittest.SkipTest("no host cc")
        subprocess.check_call([cc, "-std=c99", "-Wall", "-Werror", "-I", SB, "-o", cls.exe,
                               os.path.join(HERE, "cframe_main.c"),
                               os.environ.get("SBFRAME_UNDER_TEST") or os.path.join(SB, "sbframe.c")])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir)

    def test_encode_matches(self):
        rnd = random.Random(5)
        for _ in range(60):
            body = bytes(rnd.choice([0xA5, 0x7D, 0x2B, rnd.randrange(256)]) for _ in range(rnd.randrange(0, 127)))
            t, s = rnd.randrange(256), rnd.randrange(256)
            out = subprocess.check_output([self.exe, "enc", str(t), str(s), body.hex()]).decode().strip()
            self.assertEqual(out, sb.encode(t, s, body).hex())

    def c_decode(self, stream):
        out = subprocess.run([self.exe, "dec"], input=bytes(stream).hex().encode(), stdout=subprocess.PIPE,
                             check=True).stdout.decode().split("\n")
        frames = [tuple(l.split(" ")) for l in out if l and not l.startswith("bad")]
        return frames, int([l for l in out if l.startswith("bad")][0].split()[1])

    def test_drop_counts_match(self):
        f = sb.encode(0x12, 1, b"\x7d\xa5")
        cases = [(bytes([0xA5, 0x7D, 0x41]), 1), (bytes([0xA5, 0x01]), 1), (bytes([0xA5, 0x81]), 1),
                 (f[:4] + b"+", 1), (f[:3] + f, 1), (stuffed_crc(bytes([2, 0x12, 1])), 1), (f, 0), (b"+++" + f, 0)]
        for stream, want in cases:
            d = sb.Decoder()
            d.feed(stream)
            py = d.stats["aborted"] + d.stats["bad_crc"] + d.stats["bad_len"]
            self.assertEqual((py, self.c_decode(stream)[1]), (want, want), stream.hex())

    def test_decode_matches_under_faults(self):
        rnd = random.Random(9)
        stream = bytearray()
        for i in range(80):
            f = bytearray(sb.encode(rnd.randrange(256), i, bytes(rnd.randrange(256) for _ in range(rnd.randrange(40)))))
            fault = rnd.randrange(6)
            if fault == 1:
                f[rnd.randrange(1, len(f))] ^= 1 << rnd.randrange(8)
            elif fault == 2:
                f = f[:rnd.randrange(1, len(f))]
            elif fault == 3:
                f = bytearray(b"+++") + f
            elif fault == 4:
                f = bytearray(rnd.randrange(256) for _ in range(rnd.randrange(20))) + f
            stream += f
        py = sb.Decoder().feed(bytes(stream))
        out = subprocess.run([self.exe, "dec"], input=stream.hex().encode(), stdout=subprocess.PIPE,
                             check=True).stdout.decode().split("\n")
        c = [tuple(l.split(" ")) for l in out if l and not l.startswith("bad")]
        self.assertGreater(len(py), 40)
        self.assertEqual(c, [(str(t), str(s), b.hex()) for t, s, b in py])


if __name__ == "__main__":
    unittest.main()
