#!/usr/bin/env python3
"""What a linked helper (or a matchmaker row) sends must never hang or end this helper: room floods, bytes that are
not a phase, a tick that raises, a port no datagram can go to.  /usr/bin/python3 -m unittest -v test_hostile_peer"""

import contextlib
import logging
import os
import shutil
import signal
import tempfile
import types
import unittest

import test_rooms

sb = test_rooms.sb


@contextlib.contextmanager
def within(secs):
    """Fails the test, instead of hanging the suite, if the body runs longer."""
    def late(*_):
        raise AssertionError("still running after %.0f s" % secs)
    old = signal.signal(signal.SIGALRM, late)
    signal.setitimer(signal.ITIMER_REAL, secs)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old)


class Flood(test_rooms.Rooms):
    def room(self, host, rid, phase=sb.PH_IDLE, members=None, ver=1):
        now = self.clock()
        r = sb.Room(rid, host.hid, now)
        r.ver, r.phase = ver, phase
        r.members = [m.hid for m in (members or [host])]
        r.seats = [(h, 0) for h in r.members] + [None] * (sb.ROOM_SEATS_MAX - len(r.members))
        if phase == sb.PH_LOADING:
            r.stamp, r.playing = 1, True
            r.start = dict(stamp=1, sid=rid, game=test_rooms.DH, kind=sb.K_RELAY, delay=0, pad=0, lshost=host.hid,
                           plays=[host.hid], watchers=[], go=False)
        return sb.room_pack(r, now)

    def flood(self, x, v, n, **kw):
        for i in range(n):
            v.rooms.messages.on_room(v.peers[x.hid], self.room(x, 0x5000 + 2 * i + 1, **kw))

    def test_a_flood_of_rooms_never_hangs_the_room_list(self):
        v, x = self.group("V", "X")
        self.flood(x, v, 300)
        with within(5):
            rows = v.rooms.screen._rooms_rows()
        self.assertLessEqual(len(rows), sb.ROOMS_PER_HOST)
        self.assertLessEqual(len(v.rooms.by_id), sb.ROOMS_PER_HOST)

    def test_handles_are_never_handed_out_forever(self):
        v, x = self.group("V", "X")
        with within(5):
            hs = [v.rooms.screen.handle(rid) for rid in range(1, 400)]
        self.assertEqual(len(set(hs[:254])), 254)
        self.assertEqual(set(hs[254:]), {0})                                    # no handle left: not a room's

    def test_a_room_that_went_away_leaves_nothing_behind(self):
        v, x = self.group("V", "X")
        for k in range(3):
            self.flood(x, v, 100, phase=sb.PH_LOADING)
            with within(5):
                v.rooms.screen._rooms_rows()
            self.advance(sb.ROOM_LOST_S + 3)                                    # x never sends them again
        self.assertEqual((v.rooms.by_id, v.rooms.screen.handles, v.rooms.our_start.done), ({}, {}, {}))

    def test_a_closed_room_frees_its_handle(self):
        a, b = self.group("A", "B")
        a.rooms.create()
        self.until(lambda: self.room_of(b, a) is not None, 5, "B lists it")
        b.rooms.screen._rooms_rows()
        self.assertEqual(len(b.rooms.screen.handles), 1)
        a.rooms.leave()
        self.until(lambda: self.room_of(b, a) is None, 5, "closed")
        self.assertEqual((b.rooms.screen.handles, a.rooms.screen.handles), ({}, {}))

    def test_the_room_we_are_in_outlasts_its_hosts_flood(self):
        a, b = self.group("A", "B")
        a.rooms.create()
        self.advance(2.5)
        b.rooms.join(a.rooms.mine)
        self.until(lambda: b.rooms.mine == a.rooms.mine, 5, "B joined")
        self.flood(a, b, 300)
        self.assertIn(b.rooms.mine, b.rooms.by_id)
        self.assertLessEqual(len(b.rooms.by_id), sb.ROOMS_PER_HOST + 1)

    def test_a_byte_that_is_no_phase_drops_the_room(self):
        a, b = self.group("A", "B")
        a.rooms.create()
        self.advance(2.5)
        b.rooms.join(a.rooms.mine)
        self.until(lambda: b.rooms.mine == a.rooms.mine, 5, "B joined")
        for phase in (4, 9, 255):
            body = self.room(a, a.rooms.mine, phase=phase, members=[a, b], ver=a.rooms.room().ver + 9)
            self.assertIsNone(sb.room_unpack(body, self.clock()), phase)
            b.rooms.messages.on_room(b.peers[a.hid], body)
        self.assertEqual(b.rooms.room().phase, sb.PH_IDLE)
        self.assertEqual(b.rooms.screen.view()["room"]["phase"], "idle")               # what Web.tick builds every tick
        self.assertIsNotNone(sb.room_unpack(self.room(a, 1, phase=sb.PH_PLAYING), self.clock()))


class Ticks(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.t = 1000.0
        self.srv = sb.Server(sb.Helper(os.path.join(self.dir, "p.txt"), shelf=sb.GameShelf(folders=[])),
                             "127.0.0.1", 0, clock=lambda: self.t)
        self.addCleanup(self.srv.close)
        self.ran = []
        self.srv.links = types.SimpleNamespace(udp=None, wake_r=None, ls=None,
                                               relay=types.SimpleNamespace(patch=None), shutdown=lambda: None,
                                               close=lambda: None, next_due=lambda: None,
                                               tick=lambda: self.ran.append("links") or 1 // 0)
        self.srv.helper.tick = lambda: self.ran.append("helper") or [][1]
        self.srv.web = types.SimpleNamespace(tick=lambda: self.ran.append("web"), close=lambda: None,
                                             next_due=lambda: None)

    def test_a_tick_that_raises_still_raises_where_nobody_asked_otherwise(self):
        with self.assertRaises(ZeroDivisionError):                              # what every other test relies on
            self.srv.step(0)

    def test_the_running_helper_logs_it_now_and_then_and_runs_on(self):
        self.srv.keep_running = True
        with self.assertLogs("sbhelper", logging.ERROR) as logs:
            for _ in range(50):
                self.srv.step(0)
        self.assertEqual(self.ran, ["links", "helper", "web"] * 50)             # the ticks after it still run
        self.assertEqual(len(logs.records), 2)                                  # one per tick that fails, not 100
        self.assertIn("ZeroDivisionError", logs.output[0])                      # with its traceback
        self.t += sb.TICK_ERROR_LOG_S + 1
        with self.assertLogs("sbhelper", logging.ERROR) as logs:
            self.srv.step(0)
        self.assertEqual(len(logs.records), 2)
        self.assertIn("49 more", logs.output[0])


class MatchmakerRows(unittest.TestCase):
    IP = "203.0.113.9"

    def http(self, port):
        m = sb.HttpMatchmaker("http://unused.invalid/")
        m._get = lambda **kw: {"status": "matched" if kw["action"] == "status" else "found opponent",
                               "opponent ip_address": [sb.ip12(self.IP), port]}
        return m

    def netlink(self, port):
        m = object.__new__(sb.NetlinkMatchmaker)
        m.shim = None
        m.N = types.SimpleNamespace(get_status=lambda shim, room, ip: (True, (self.IP, port)),
                                    get_match=lambda shim, room, ip, p: (True, (self.IP, port)))
        return m

    def test_a_row_with_a_port_no_datagram_can_go_to_is_nobody(self):
        for make in (self.http, self.netlink):
            for port in (0, -1, 65536, 70000, 2 ** 40, "70000", "x", None):
                m = make(port)
                self.assertIsNone(m.status("-1", "198.51.100.1"), (make.__name__, port))
                self.assertIsNone(m.match("-1", "198.51.100.1", 20011), (make.__name__, port))

    def test_a_good_row_is_the_opponent(self):
        for make in (self.http, self.netlink):
            for port in (1, 20011, 65535, "20011"):
                m = make(port)
                self.assertEqual(m.status("-1", "198.51.100.1"), (self.IP, int(port)))
                self.assertEqual(m.match("-1", "198.51.100.1", 20011), (self.IP, int(port)))


if __name__ == "__main__":
    unittest.main()
