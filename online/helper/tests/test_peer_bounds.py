#!/usr/bin/env python3
"""Bounds on what a linked helper's packets may make this helper do: a handler that raises, introductions and game
list queries used as a reflector, a refusal nobody asked for, text with control characters, far bundles, long seat
lists.  /usr/bin/python3 -m unittest -v test_peer_bounds"""

import logging
import os
import random
import shutil
import socket
import struct
import tempfile
import types
import unittest

import test_lobby
import test_lockstep
import test_rooms

sb = test_rooms.sb
BM = test_rooms.BM


class Handlers(unittest.TestCase):
    """Server.step's handlers and line chores, as its ticks: only the running helper outlives one that raises."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.t = 1000.0
        self.srv = sb.Server(sb.Helper(os.path.join(self.dir, "p.txt"), shelf=sb.GameShelf(folders=[])),
                             "127.0.0.1", 0, clock=lambda: self.t)
        self.addCleanup(self.srv.close)
        self.ran = []
        self.srv.helper.tick = lambda: self.ran.append("helper")

    def knock(self):
        s = socket.create_connection(self.srv.saturn.lsock.getsockname())
        self.addCleanup(s.close)

    def test_a_handler_that_raises_still_raises_where_nobody_asked_otherwise(self):
        self.srv.saturn._accept = lambda: 1 // 0
        self.knock()
        with self.assertRaises(ZeroDivisionError):
            self.srv.step(1.0)

    def test_the_running_helper_logs_a_handler_that_raises_and_runs_on(self):
        self.srv.keep_running = True
        self.srv.saturn._accept = lambda: 1 // 0
        self.knock()
        with self.assertLogs("sbhelper", logging.ERROR) as logs:
            for _ in range(20):
                self.srv.step(1.0)
        self.assertEqual(self.ran, ["helper"] * 20)                             # the ticks after it still run
        self.assertEqual(len(logs.records), 1)                                  # now and then, not 20 times
        self.assertIn("ZeroDivisionError", logs.output[0])

    def test_the_running_helper_outlives_a_line_chore_that_raises(self):
        self.srv.helper.set_presence = lambda on: [][1]
        with self.assertRaises(IndexError):
            self.srv.step(0)
        self.srv.keep_running = True
        with self.assertLogs("sbhelper", logging.ERROR) as logs:
            for _ in range(5):
                self.srv.step(0)
        self.assertEqual(self.ran, ["helper"] * 5)
        self.assertEqual(len(logs.records), 1)


class Pair(test_lobby.Lobby):
    def pair(self):
        v, x = self.make("V", hid=0x30), self.make("X", hid=1)
        self.until(lambda: self.meshed([v, x]), 40, "V and X linked")
        return v, x

    def intro(self, by, to, addr, name=b"GHOST"):
        p = by.peers[to.hid]
        salt = os.urandom(8)
        pad = sb._mac(p.sess, b"intro", salt)
        body = (salt + bytes(a ^ b for a, b in zip(os.urandom(sb.TOKEN_LEN), pad)) + socket.inet_aton(addr[0]) +
                struct.pack(">H", addr[1]) + bytes([len(name)]) + name)
        by._send(sb.D_INTRO, body, p)


class Reflection(Pair):
    """A linked helper's introductions and game list queries make us send: to few addresses, real ones, not often."""

    def targets(self, l, known):
        """The addresses l sends to that are not known ones, as they come."""
        out, sendto = set(), l.sock.sendto

        def spy(data, addr):
            if tuple(addr) not in known and addr[0] != "255.255.255.255":
                out.add(tuple(addr))
            return sendto(data, addr)
        l.sock.sendto = spy
        return out

    def test_a_peers_introductions_reach_only_so_many_addresses(self):
        v, x = self.pair()
        out = self.targets(v, {v.peers[x.hid].addr})
        t0 = self.clock.t
        for burst in range(60):                     # 20 new addresses a second for a minute
            for i in range(20):
                self.intro(x, v, ("203.0.113.200", 1024 + burst * 20 + i))
            self.advance(1.0)
        windows = (self.clock.t - t0) / sb.VOUCH_S + 1
        self.assertLessEqual(len(v.intros.vouched), sb.MAX_PEERS)
        self.assertLessEqual(len(out), windows * sb.INTROS_PER_PEER, "%d addresses were sent a HELLO" % len(out))

    def test_an_introduction_to_no_real_helper_address_is_dropped(self):
        v, x = self.pair()
        out = self.targets(v, {v.peers[x.hid].addr})
        for addr in (("203.0.113.9", 0), ("224.0.0.1", 20011), ("239.1.2.3", 20011), ("255.255.255.255", 20011),
                     ("0.0.0.0", 20011), tuple(v.ext), tuple(v.sock.lan)):
            self.intro(x, v, addr)
            self.advance(1.0)
            self.assertEqual(v.intros.vouched, [], addr)
        self.assertEqual(out, set())

    def test_an_honest_introduction_is_still_taken(self):
        v, x = self.pair()
        self.intro(x, v, ("203.0.113.9", 20011))
        self.advance(1.0)
        self.assertEqual([w.addr for w in v.intros.vouched], [("203.0.113.9", 20011)])

    def test_a_game_list_is_sent_to_a_peer_only_so_often(self):
        v, x = self.pair()
        v.games_source = lambda: (1, [(0x1234, "GAME A")], False)     # without a list there is nothing to answer
        self.advance(sb.GAMES_ASK_S + 2)
        sent, send = [], v._send

        def spy(dtype, body, p):
            if dtype == sb.D_GAMES:
                sent.append(self.clock.t)
            return send(dtype, body, p)
        v._send = spy
        for _ in range(50):
            x._send(sb.D_GAMES_Q, b"\x00", x.peers[v.hid])
        self.advance(0.5)
        self.assertEqual(len(sent), 1)
        self.advance(sb.GAMES_ANSWER_S)
        x._send(sb.D_GAMES_Q, b"\x00", x.peers[v.hid])                          # an honest re-ask is answered
        self.advance(0.5)
        self.assertEqual(len(sent), 2)


class Refusals(test_rooms.Rooms):
    """D_ROOM_NO sets the refusal our player reads: only a host we sent a request to may."""

    def no(self, frm, to, rid, op=sb.RQ_JOIN, code=sb.E_PRIVATE):
        frm._send(sb.D_ROOM_NO, struct.pack(">IBB", rid, op, code), frm.peers[to.hid])

    def test_a_refusal_from_a_helper_we_asked_nothing_is_ignored(self):
        a, b, c = self.group("A", "B", "C")
        a.rooms.create()
        self.until(lambda: self.room_of(c, a) is not None, 5, "C lists A's room")
        self.no(a, c, self.room_of(c, a).rid)
        self.no(b, c, 0x1234)
        self.advance(1.0)
        self.assertEqual(c.rooms.note, (0, 0.0))

    def test_a_refusal_from_another_helper_does_not_end_our_join(self):
        a, b, c = self.group("A", "B", "C")
        a.rooms.create()
        self.until(lambda: self.room_of(c, a) is not None, 5, "C lists A's room")
        rid = self.room_of(c, a).rid
        a.sock.inbox.clear()
        c.rooms.messages.joining = (rid, self.clock.t + sb.ROOM_LOST_S)      # asked, the host's answer not here yet
        self.no(b, c, rid)
        self.step(0.25, skip=(a,))
        self.assertEqual((c.rooms.messages.joining[0], c.rooms.note), (rid, (0, 0.0)))

    def test_the_host_we_asked_still_refuses_us(self):
        a, b, c = self.group("A", "B", "C")
        a.rooms.invite(b.hid)                                       # a private room
        self.until(lambda: self.room_of(c, a) is not None, 5, "C lists it")
        c.rooms.messages.ask(self.room_of(c, a), sb.RQ_JOIN)
        self.advance(1.0)
        self.assertEqual(c.rooms.note[0], sb.E_PRIVATE)


class Text(unittest.TestCase):
    """Names, titles and room news from a peer are shown and logged: printable ASCII only, so no line is forged."""

    BAD = b"A\nB\r\x1b[31mC\x00\x7f\xff"

    def clean(self, s):
        self.assertTrue(all(" " <= ch <= "~" for ch in s), repr(s))

    def test_text_from_the_wire_keeps_no_control_character(self):
        got = sb._shown(self.BAD)
        self.clean(got)
        self.assertEqual(got, "A?B??[31mC???")
        self.assertEqual(sb._shown(b"SATURN BOMBERMAN ~!"), "SATURN BOMBERMAN ~!")

    def test_a_rooms_title_names_and_news_are_clean(self):
        now = 1000.0
        host = b"\x01" * 8
        r = sb.Room(7, host, now)
        r.ver, r.members, r.seats = 1, [host], [(host, 0)] + [None] * (sb.ROOM_SEATS_MAX - 1)
        r.title, r.names, r.news = "T", {host: "N"}, (1, "W")
        body = sb.room_pack(r, now)
        for text in (b"\x01T", b"\x01N", b"\x01W"):
            self.assertEqual(body.count(text), 1, text)
            body = body.replace(text, bytes([10]) + self.BAD[:10])
        got = sb.room_unpack(body, now)
        for s in (got.title, got.names[host], got.news[1]):
            self.assertEqual(s, "A?B??[31mC")


class TextOnLinks(Pair):
    def test_an_introduced_name_reaches_the_log_on_one_line(self):
        v, x = self.pair()
        with self.assertLogs(sb.log, "INFO") as got:
            self.intro(x, v, ("203.0.113.9", 20011), name=b"A\nB\x1b[0m")
            self.advance(1.0)
        line = [m for m in got.output if "introduced" in m]
        self.assertEqual(len(line), 1, got.output)
        self.assertNotIn("\n", line[0])
        self.assertNotIn("\x1b", line[0])


class FarBundles(unittest.TestCase):
    def test_bundles_far_past_the_ones_held_are_not_kept(self):
        f = sb.LsFeed(0, 1, 2, test_lockstep.Clock())
        for i in range(5000):
            f.add(10 ** 6 + 7 * i, b"\x01")
        self.assertEqual(len(f.bundles), 0)
        for fr in range(sb.LS_KEEP - 1, 0, -1):         # out of order within the window: kept, played once whole
            f.add(fr, bytes([fr & 0xFF]))
        f.add(sb.LS_KEEP + 5, b"\x02")
        self.assertEqual((f.have, len(f.bundles)), (0, sb.LS_KEEP - 1))
        f.add(0, b"\x00")
        self.assertEqual(f.have, sb.LS_KEEP)
        f.add(sb.LS_KEEP + 5, b"\x02")                  # in the window now
        self.assertIn(sb.LS_KEEP + 5, f.bundles)

    def test_the_frames_a_feed_forgets_are_those_ls_keep_under_the_next_to_send(self):
        """In any order: late, repeated, a go-back, a console whose run is past what came (sent ahead of have)."""
        dropped = ahead = 0
        for seed in range(60):
            rng, f = random.Random(seed), sb.LsFeed(0, 2, 0, lambda: 1.0)
            f.run = 0
            for _ in range(1500):
                fr = f.have + rng.choice((0, 0, 0, 0, 1, 2, rng.randint(-20, 40), rng.randint(0, sb.LS_KEEP + 20)))
                if rng.random() < 0.3:
                    x = rng.choice((f.sent - rng.randint(0, 60), f.have, f.have, f.have + rng.randint(0, 2 * sb.LS_KEEP)))
                    f.sent = max(0, x)
                    f.run = max(0, f.sent - rng.randint(0, 20))
                sides = (f.bundles, f.ready_t, f.pframe, f.lead)
                was, new = [set(x) for x in sides], f.have <= fr < f.have + sb.LS_KEEP
                f.add(fr, bytes([fr & 0x3F, 0]), fr, 0.01)
                held = was[0] | ({fr} if new else set())
                gone = {k for k in held if k < f.sent - sb.LS_KEEP}     # what a look at every one finds
                self.assertEqual(set(f.bundles), held - gone, seed)
                for x, w in zip(sides[1:], was[1:]):
                    self.assertEqual(set(x) - {fr}, w - gone - {fr}, seed)
                    self.assertFalse(set(x) & gone, seed)
                dropped += len(gone)
                ahead += bool(gone and max(gone) >= f.have)
        self.assertGreater(dropped, 10000)
        self.assertGreater(ahead, 100)


class LongLists(unittest.TestCase):
    def room(self, seats=sb.ROOM_SEATS_MAX, plays=None):
        now = 1000.0
        host = b"\x01" * 8
        r = sb.Room(7, host, now)
        r.ver, r.members, r.seats = 1, [host], [(host, 0)] + [None] * (seats - 1)
        if plays is not None:
            r.stamp, r.phase, r.playing = 1, sb.PH_LOADING, True
            r.start = dict(stamp=1, sid=7, game=BM, kind=sb.K_RELAY, delay=0, pad=0, lshost=host,
                           plays=[host] * plays, watchers=[], go=False)
        return sb.room_unpack(sb.room_pack(r, now), now)

    def test_a_room_with_more_seats_than_a_room_has_is_dropped(self):
        self.assertEqual(len(self.room().seats), sb.ROOM_SEATS_MAX)
        for n in (sb.ROOM_SEATS_MAX + 1, 100, 255):
            self.assertIsNone(self.room(seats=n), n)

    def test_a_start_with_more_players_than_a_game_seats_is_dropped(self):
        self.assertEqual(len(self.room(plays=sb.LS_SEATS_MAX).start["plays"]), sb.LS_SEATS_MAX)
        for n in (sb.LS_SEATS_MAX + 1, 100, 255):
            self.assertIsNone(self.room(plays=n), n)


if __name__ == "__main__":
    unittest.main()
