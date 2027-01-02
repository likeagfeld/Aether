#!/usr/bin/env python3
"""sbhelper peer links on localhost sockets with a fake clock.  /usr/bin/python3 -m unittest -v test_links"""

import importlib.util
import itertools
import json
import logging
import os
import random
import shutil
import signal
import socket
import struct
import tempfile
import time
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
SUT = os.environ.get("SBHELPER_UNDER_TEST") or os.path.join(REPO, "helper", "sbhelper.py")
_spec = importlib.util.spec_from_file_location("sbhelper", SUT)
sb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sb)

GAME_A, GAME_B = 0xA007FED9, 0x299ABC16


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def rows(links):
    """STATE as {name: (idx, where, game)} plus the flags."""
    body = links.view.state_body()
    out = {}
    for i in range(body[1]):
        r = body[2 + 20 * i:2 + 20 * (i + 1)]
        out[r[8:20].rstrip(b"\0").decode()] = (r[0], r[1], struct.unpack(">I", r[2:6])[0])
    return body[0], out


class LinkTest(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.all = []

    def tearDown(self):
        for l in self.all:
            l.close()

    def make(self, name, game=GAME_A, host="127.0.0.1"):
        l = sb.Links(port=0, host=host, clock=self.clock, broadcast_ports=())
        l.set_local(name=name, game=game, title="T " + name, where=sb.W_SWITCHBOARD)
        self.all.append(l)
        return l

    def finding(self, l):
        """A find in progress, with no matchmaker thread."""
        l.finder.gen += 1
        l.finder.find = sb.Find("79", sb.ROLE_WAIT, l.finder.gen)
        l.flags |= sb.F_FINDING

    def addr(self, l):
        return ("127.0.0.1", l.port)

    def pump(self, *links, rounds=6, skip=()):
        links = links or self.all
        for _ in range(rounds):
            time.sleep(0.01)
            for l in links:
                if l in skip:
                    try:
                        while l.udp.recvfrom(2048):
                            pass
                    except OSError:
                        pass
                else:
                    l.on_readable(l.udp)
                l.tick()

    def link(self, a, b):
        a.finder.start(None, sb.ROLE_DIRECT, self.addr(b))
        b.finder.start(None, sb.ROLE_DIRECT, self.addr(a))
        self.pump()

    def advance(self, secs, *links, skip=()):
        """Move the clock in 0.5 s steps, pumping, so keepalives flow as they would in real time."""
        end = self.clock.t + secs
        while self.clock.t < end:
            self.clock.t = min(end, self.clock.t + 0.5)
            self.pump(*links, rounds=1, skip=skip)


class Links(LinkTest):
    def test_link_shows_name_game_where(self):
        a, b = self.make("ALICE"), self.make("BOB", GAME_B)
        self.link(a, b)
        fa, ra = rows(a)
        fb, rb = rows(b)
        self.assertEqual(ra["BOB"][1:], (sb.W_SWITCHBOARD, GAME_B))
        self.assertEqual(rb["ALICE"][1:], (sb.W_SWITCHBOARD, GAME_A))
        self.assertEqual(fa & (sb.F_FINDING | sb.F_FIND_FOUND), sb.F_FIND_FOUND)
        self.assertEqual(a.view.title_for(GAME_B), "T BOB")

    def test_change_is_sent_at_once(self):
        a, b = self.make("ALICE"), self.make("BOB")
        self.link(a, b)
        a.set_local(name="ALICE2", game=GAME_B)
        self.pump(rounds=2)
        self.assertEqual(rows(b)[1]["ALICE2"][2], GAME_B)
        a.set_local(where=sb.W_AWAY)
        self.pump(rounds=2)
        self.assertEqual(rows(b)[1]["ALICE2"][1], sb.W_AWAY)

    def test_a_menu_with_no_disc_is_logged_as_a_menu(self):
        a, b = self.make("ALICE"), self.make("MENU", 0)
        with self.assertLogs("sbhelper", "INFO") as got:
            self.link(a, b)
        self.assertTrue(any("MENU in a menu 00000000 'T MENU'" in m for m in got.output), got.output)
        self.assertTrue(any("ALICE in the switchboard A007FED9" in m for m in got.output), got.output)
        self.assertEqual(rows(a)[1]["MENU"][1:], (sb.W_SWITCHBOARD, 0))

    def test_hello_ignored_unless_finding(self):
        a, b = self.make("ALICE"), self.make("BOB")
        a.finder.start(None, sb.ROLE_DIRECT, self.addr(b))
        self.advance(sb.CANDIDATE_S + 1)
        self.assertEqual(rows(b)[1], {})
        flags, ra = rows(a)
        self.assertEqual(ra, {})
        self.assertEqual(flags & (sb.F_FINDING | sb.F_FIND_NONE), sb.F_FIND_NONE)

    def test_keepalive_holds_link_past_loss_time(self):
        a, b = self.make("ALICE"), self.make("BOB")
        self.link(a, b)
        self.advance(3 * sb.LOSS_S)
        self.assertEqual(rows(a)[1]["BOB"][1], sb.W_SWITCHBOARD)
        self.assertEqual(rows(b)[1]["ALICE"][1], sb.W_SWITCHBOARD)

    def test_loss_at_fifteen_seconds_then_back_without_a_new_link(self):
        a, b = self.make("ALICE"), self.make("BOB")
        self.link(a, b)
        idx = rows(a)[1]["BOB"][0]
        a.known.recent.clear()                                     # no relink HELLOs: its INFO alone must bring it back
        b.known.recent.clear()
        self.advance(sb.LOSS_S - 0.5, skip=(a,))           # a hears nothing from b
        self.assertEqual(rows(a)[1]["BOB"][1], sb.W_SWITCHBOARD)
        self.advance(1.0, skip=(a,))
        self.assertEqual(rows(a)[1]["BOB"][1], sb.W_LOST)
        self.advance(2.0)                                    # b's keepalives get through again
        self.assertEqual(rows(a)[1]["BOB"], (idx, sb.W_SWITCHBOARD, GAME_A))

    def test_lost_peer_forgotten(self):
        a, b = self.make("ALICE"), self.make("BOB")
        self.link(a, b)
        b.close()
        self.all.remove(b)
        self.advance(sb.LOSS_S + 1, a)
        self.assertEqual(rows(a)[1]["BOB"][1], sb.W_LOST)
        self.advance(sb.LOST_KEEP_S + 1, a)
        self.assertEqual(rows(a)[1], {})

    def test_hang_up_sends_bye(self):
        a, b = self.make("ALICE"), self.make("BOB")
        self.link(a, b)
        self.assertTrue(a.drop(rows(a)[1]["BOB"][0]))
        self.pump(rounds=2)
        self.assertEqual(rows(a)[1], {})
        self.assertEqual(rows(b)[1]["ALICE"][1], sb.W_GONE)
        self.advance(sb.GONE_KEEP_S + 1)
        self.assertEqual(rows(b)[1], {})
        self.assertFalse(a.drop(77))

    def test_shutdown_bye_keeps_the_peer_to_relink(self):
        a, b = self.make("ALICE"), self.make("BOB")
        self.link(a, b)
        a.shutdown()
        self.pump(b, rounds=2)
        self.assertEqual(rows(b)[1]["ALICE"][1], sb.W_LOST)

    def test_several_peers_and_no_second_link_to_a_known_one(self):
        a = self.make("ALICE")
        others = [self.make(n) for n in ("BOB", "CAROL", "DAVE")]
        for o in others:
            self.link(a, o)
        ra = rows(a)[1]
        self.assertEqual(sorted(ra), ["BOB", "CAROL", "DAVE"])
        self.assertEqual(len({r[0] for r in ra.values()}), 3)
        self.link(a, others[0])                              # find again: reaches BOB, already linked
        flags, ra2 = rows(a)
        self.assertEqual(ra2, ra)
        self.assertEqual(flags & sb.F_RESULTS, sb.F_FIND_KNOWN)
        self.assertEqual(len(a.peers), 3)

    def test_peer_cap(self):
        a = self.make("ALICE")
        for i in range(sb.MAX_PEERS):
            if i and i % sb.DH_IP_MAX == 0:
                self.advance(sb.DH_WINDOW_S)        # every helper here is on 127.0.0.1: DH_IP_MAX first contacts each
            self.link(a, self.make("P%d" % i))
        self.assertEqual(len(a.peers), sb.MAX_PEERS)
        extra = self.make("EXTRA")
        self.assertFalse(a.finder.start(None, sb.ROLE_DIRECT, self.addr(extra)))
        extra.finder.start(None, sb.ROLE_DIRECT, self.addr(a))
        self.pump()
        self.assertEqual((len(a.peers), a.view.state_body()[1]), (sb.MAX_PEERS, sb.OLD_STATE_ROWS))
        pages = [a.view.state_body(ver=sb.LOBBY_SATURN_VERSION, start=s) for s in range(0, sb.MAX_PEERS, sb.STATE_PAGE)]
        self.assertEqual({b[2 + 20 * b[1]] for b in pages}, {sb.MAX_PEERS})      # the trailer's total
        names = [b[2 + 20 * i + 8:2 + 20 * i + 20].rstrip(b"\0").decode() for b in pages for i in range(b[1])]
        self.assertEqual(sorted(names), sorted("P%d" % i for i in range(sb.MAX_PEERS)))
        self.assertNotIn("EXTRA", names)
        self.assertEqual(rows(extra)[1], {})

    def test_hello_from_a_known_peer_is_not_a_new_link(self):
        a, b = self.make("ALICE"), self.make("BOB")
        self.link(a, b)
        before = rows(a)[1]
        self.finding(a)                                      # e.g. reached again through the matchmaker
        a.contact.cands.append(sb.Candidate(self.addr(b), self.clock()))
        b.contact.hello(self.addr(a), b"\x01" * 8, first=True)
        self.pump(rounds=3)
        flags, after = rows(a)
        self.assertEqual((after, len(a.peers)), (before, 1))
        self.assertEqual(flags & sb.F_RESULTS, sb.F_FIND_KNOWN)

    def test_same_nat_link_by_broadcast(self):
        a, b = self.make("ALICE", host="0.0.0.0"), self.make("BOB", host="0.0.0.0")
        a.ext, b.ext = ("203.0.113.7", 40001), ("203.0.113.7", b.port)
        dead = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        dead.bind(("127.0.0.1", 0))                          # the public address that does not hairpin
        self.finding(a)
        self.finding(b)
        a.contact.add_candidate(dead.getsockname(), lan_target=b.port)
        b.contact.add_candidate(dead.getsockname(), lan_target=a.ext[1])
        self.pump(rounds=10)
        dead.close()
        self.assertIn("BOB", rows(a)[1])
        self.assertIn("ALICE", rows(b)[1])

    def test_broadcast_for_another_helper_ignored(self):
        a, b = self.make("ALICE"), self.make("BOB")
        b.ext = ("203.0.113.7", b.port)
        self.finding(a)
        self.finding(b)
        a.ext = ("203.0.113.7", 40001)
        b.contact.add_candidate(("203.0.113.7", 40001), lan_target=40001)
        a.contact.cands.append(sb.Candidate(self.addr(b), self.clock()))
        n = a.contact.cands[0].n
        a.contact.hello(self.addr(b), n, first=True, target=b.port + 1)
        time.sleep(0.02)
        b.on_readable(b.udp)
        self.assertEqual((rows(b)[1], a.hid in b.contact.hs), ({}, False))
        a.contact.hello(self.addr(b), n, first=True, target=b.port)
        self.pump(rounds=3)
        self.assertIn("ALICE", rows(b)[1])


def flags_of(links, name):
    """(i_ready, they_ready) from STATE for the named peer."""
    body = links.view.state_body()
    for i in range(body[1]):
        r = body[2 + 20 * i:2 + 20 * (i + 1)]
        if r[8:20].rstrip(b"\0").decode() == name:
            return r[6], r[7]
    return None


class Play(LinkTest):
    """READY, the match latch, START/GO and the DATA relay between two or three Links."""

    def idx(self, l, name):
        return rows(l)[1][name][0]

    def pair(self, game_b=GAME_A):
        a, b = self.make("ALICE"), self.make("BOB", game_b)
        self.link(a, b)
        return a, b

    def test_match_needs_both_sides(self):
        a, b = self.pair()
        self.assertEqual(a.partner.ready(self.idx(a, "BOB"), GAME_A), 0)
        self.advance(2.0)
        self.assertIsNone(a.relay.patch)
        self.assertIsNone(b.relay.patch)
        self.assertEqual(flags_of(b, "ALICE"), (0, 1))
        self.assertEqual(flags_of(a, "BOB"), (1, 0))
        self.assertEqual(b.partner.ready(self.idx(b, "ALICE"), GAME_A), 0)
        self.pump()
        self.assertTrue(a.relay.patch and b.relay.patch)
        self.advance(5.0)
        self.assertLess(a.stats["go_tx"] + b.stats["go_tx"], 8)    # agreed: no GO traffic after the match
        self.assertNotEqual(a.relay.patch.master, b.relay.patch.master)
        self.assertEqual((a.relay.patch.seed, a.relay.patch.pid, a.relay.patch.game), (b.relay.patch.seed, b.relay.patch.pid, b.relay.patch.game))
        self.assertEqual(a.relay.patch.seed, max(a.partner.go_sent[1] if a.partner.go_sent else 0, a.relay.patch.seed))
        sa, sb_ = a.relay.start_body(), b.relay.start_body()
        self.assertEqual((sa[0], struct.unpack(">I", sa[1:5])[0]), (self.idx(a, "BOB"), GAME_A))
        self.assertEqual(sa[5] + sb_[5], 1)
        self.assertEqual(sa[6:10], sb_[6:10])
        self.assertEqual((sa[10:22], sb_[10:22]), (b"BOB" + bytes(9), b"ALICE" + bytes(7)))

    def test_ready_for_another_game_refused(self):
        a, b = self.pair()
        self.assertEqual(a.partner.ready(self.idx(a, "BOB"), GAME_B), sb.E_OTHER_GAME)
        self.assertEqual(a.partner.ready(99, GAME_A), sb.E_NO_PEER)

    def test_mismatched_games_never_start(self):
        a, b = self.pair(GAME_B)
        a.partner.ready(self.idx(a, "BOB"), GAME_A)
        b.partner.ready(self.idx(b, "ALICE"), GAME_B)
        self.advance(3.0)
        self.assertIsNone(a.relay.patch)
        self.assertIsNone(b.relay.patch)
        self.assertEqual((a.stats["go_tx"], b.stats["go_tx"]), (0, 0))
        b.partner.clear_ready("MY_GAME", forget=True)            # B swaps to A's disc: its ready is gone
        b.set_local(game=GAME_A)
        self.advance(3.0)
        self.assertIsNone(a.relay.patch)
        self.assertEqual(flags_of(a, "BOB"), (1, 0))
        b.partner.ready(self.idx(b, "ALICE"), GAME_A)
        self.pump()
        self.assertTrue(a.relay.patch and b.relay.patch)

    def test_unready_cancels(self):
        a, b = self.pair()
        a.partner.ready(self.idx(a, "BOB"), GAME_A)
        self.pump()
        self.assertEqual(flags_of(b, "ALICE"), (0, 1))
        self.assertEqual(a.partner.unready(), 0)
        self.pump()
        self.assertEqual(flags_of(b, "ALICE"), (0, 0))
        b.partner.ready(self.idx(b, "ALICE"), GAME_A)
        self.advance(3.0)
        self.assertIsNone(a.relay.patch)
        self.assertIsNone(b.relay.patch)

    def test_go_naming_a_stale_epoch_is_refused(self):
        a, b = self.pair()
        sent = []
        real = b._send
        b._send = lambda t, body, addr: (sent.append(body) if t == sb.D_GO else None, real(t, body, addr))
        drop = [True]
        b._send = lambda t, body, p: (sent.append(body) if t == sb.D_GO else None,
                                      None if t == sb.D_GO and drop[0] else real(t, body, p))
        a.partner.ready(self.idx(a, "BOB"), GAME_A)
        self.pump()
        b.partner.ready(self.idx(b, "ALICE"), GAME_A)
        self.pump()                                      # B's GO never reaches A
        self.assertTrue(sent)
        old = sent[-1]
        self.assertIsNone(a.relay.patch)
        a.partner.unready()
        a.partner.ready(self.idx(a, "BOB"), GAME_A)              # a new round on A
        a.relay.on_go(a.peers[b.hid], old)
        self.assertIsNone(a.relay.patch)
        drop[0] = False
        self.advance(1.5)
        self.assertTrue(a.relay.patch and b.relay.patch)
        self.assertEqual(a.relay.patch.pid, b.relay.patch.pid)

    def test_a_lost_commit_go_is_repeated_once_asked(self):
        a, b = self.pair()
        real = a._send
        a._send = lambda t, body, addr: None if t == sb.D_GO and body[-1] == 0 else real(t, body, addr)
        a.partner.ready(self.idx(a, "BOB"), GAME_A)
        b.partner.ready(self.idx(b, "ALICE"), GAME_A)
        self.advance(2.0)                                # only A's replies to B's repeated GO get through
        self.assertTrue(a.relay.patch and b.relay.patch)
        self.assertEqual(a.relay.patch.pid, b.relay.patch.pid)

    def test_ready_is_for_one_player_and_the_game_goes_to_one(self):
        a, b, c = self.make("ALICE"), self.make("BOB"), self.make("CAROL")
        self.link(a, b)
        self.link(a, c)
        a.partner.ready(self.idx(a, "BOB"), GAME_A)
        a.partner.ready(self.idx(a, "CAROL"), GAME_A)
        self.pump()
        self.assertEqual((flags_of(b, "ALICE"), flags_of(c, "ALICE")), ((0, 0), (0, 1)))
        a.partner.ready(self.idx(a, "BOB"), GAME_A)
        c.partner.ready(self.idx(c, "ALICE"), GAME_A)
        b.partner.ready(self.idx(b, "ALICE"), GAME_A)
        self.advance(2.0)
        self.assertEqual(a.relay.patch.hid, b.hid)
        self.assertTrue(b.relay.patch)
        self.assertIsNone(c.relay.patch)
        self.assertTrue(a.relay.go(self.idx(a, "BOB"), GAME_A))
        self.pump()
        self.assertEqual(rows(c)[1]["ALICE"][1], sb.W_WITH_OTHER)
        self.assertEqual(rows(b)[1]["ALICE"][1], sb.W_WITH_ME)

    def started(self, drop_every=0):
        a, b = self.pair()
        got = {a: bytearray(), b: bytearray()}
        a.line.deliver = lambda d: (got[a].extend(d), True)[1]
        b.line.deliver = lambda d: (got[b].extend(d), True)[1]
        a.partner.ready(self.idx(a, "BOB"), GAME_A)
        b.partner.ready(self.idx(b, "ALICE"), GAME_A)
        self.pump()
        return a, b, got

    def test_relay_delivers_each_byte_once_in_order_through_loss(self):
        a, b, got = self.started()
        self.assertFalse(a.relay.go(self.idx(a, "BOB"), GAME_B))
        self.assertTrue(a.relay.go(self.idx(a, "BOB"), GAME_A))
        sent = bytes(random.Random(5).randrange(256) for _ in range(6000))
        a.relay.send(sent[:700])                          # before B's Saturn has said GO: held for it
        self.pump()
        self.assertEqual(got[b], b"")
        self.assertTrue(b.relay.go(self.idx(b, "ALICE"), GAME_A))
        b.relay.flush_early()
        self.assertEqual(bytes(got[b]), sent[:700])
        n, real = [0], a._send

        def lossy(t, body, addr):                       # both copies of every third datagram lost
            if t == sb.D_DATA:
                n[0] += 1
                if (n[0] - 1) // 2 % 3 == 2:
                    return
            real(t, body, addr)
        a._send = lossy
        for i in range(700, len(sent), 97):
            a.relay.send(sent[i:i + 97])
            self.pump(rounds=1)
        self.pump()
        self.assertEqual(bytes(got[b]), sent)
        self.assertEqual((a.relay.patch.tx_bytes, b.relay.patch.rx_bytes), (len(sent), len(sent)))
        b.relay.send(b"back")
        self.pump()
        self.assertEqual(bytes(got[a]), b"back")

    def test_data_from_another_peer_or_old_relay_dropped(self):
        a, b, got = self.started()
        c = self.make("CAROL")
        self.link(a, c)
        a.relay.go(self.idx(a, "BOB"), GAME_A)
        b.relay.go(self.idx(b, "ALICE"), GAME_A)
        pid = a.relay.patch.pid
        c._send(sb.D_DATA, struct.pack(">I", pid) + struct.pack(">IH", 0, 3) + b"bad", c.peers[a.hid])
        self.pump()
        self.assertEqual(got[a], b"")
        b.relay.end("test")
        a.relay.end("test")
        b._send(sb.D_DATA, struct.pack(">I", pid) + struct.pack(">IH", 5, 4) + b"late", b.peers[a.hid])
        self.pump()
        self.assertEqual(got[a], b"")
        self.assertEqual(a.relay.done[pid].late, 4)

    def playing(self):
        a, b, got = self.started()
        hung = {a: 0, b: 0}
        a.line.hangup = lambda: hung.__setitem__(a, hung[a] + 1)
        b.line.hangup = lambda: hung.__setitem__(b, hung[b] + 1)
        a.relay.go(self.idx(a, "BOB"), GAME_A)
        b.relay.go(self.idx(b, "ALICE"), GAME_A)
        self.pump()
        return a, b, got, hung

    def test_a_dropped_call_holds_the_relay_and_the_peer_drops_its_own(self):
        a, b, got, hung = self.playing()
        a.relay.hold("local call ended")                 # A's Saturn lost carrier: its game will redial
        self.pump()
        self.assertIsNotNone(a.relay.patch.held_since)
        self.assertIsNotNone(b.relay.patch.held_since)
        self.assertEqual((hung[a], hung[b]), (0, 1))     # B's call dropped for it, as one phone call would
        self.assertEqual(a.relay.resume(), GAME_A)       # each game's redial reaches its own helper
        self.assertEqual(b.relay.resume(), GAME_A)
        a.relay.send(b"after the redial")
        b.relay.send(b"me too")
        self.pump()
        self.assertEqual((bytes(got[b]), bytes(got[a])), (b"after the redial", b"me too"))
        a.relay.send_hangup(a.relay.patch)                          # a stale repeat of the same drop
        self.pump()
        self.assertEqual(hung[b], 1)
        a.relay.hold("local call ended")                 # a second drop is a new event
        self.pump()
        self.assertEqual(hung[b], 2)
        self.assertEqual(rows(b)[1]["ALICE"][1], sb.W_WITH_ME)

    def test_peer_lost_mid_game_drops_our_call_and_keeps_the_relay(self):
        a, b, got, hung = self.playing()
        self.advance(sb.LOSS_S + 1, skip=(a,))           # A hears nothing from B; B still hears A
        self.assertEqual(rows(a)[1]["BOB"][1], sb.W_LOST)
        self.assertIsNotNone(a.relay.patch.held_since)
        self.assertEqual(hung[a], 1)
        self.assertEqual(hung[b], 1)                     # A's drop notice reached B
        a.relay.resume()
        b.relay.resume()
        self.advance(3.0)
        self.assertEqual((hung[a], hung[b]), (1, 1))     # the link coming back drops nobody again
        a.relay.send(b"rejoined")
        self.pump()
        self.assertEqual(bytes(got[b]), b"rejoined")

    def test_a_lost_drop_notice_is_repeated_when_the_peer_returns(self):
        a, b, got, hung = self.playing()
        real, lose = a._send, [True]
        a._send = lambda t, body, addr: None if lose[0] and t == sb.D_HANGUP else real(t, body, addr)
        self.advance(sb.LOSS_S + 1, skip=(a,))           # A hears nothing from B, and all three notices are lost
        self.assertEqual((hung[a], hung[b]), (1, 0))
        lose[0] = False
        self.advance(2.0)
        self.assertEqual(hung[b], 1)
        self.assertIsNotNone(b.relay.patch.held_since)

    def test_held_relay_ends_if_the_game_never_calls_back(self):
        a, b, got, hung = self.playing()
        a.relay.hold("local call ended")
        self.advance(sb.HELD_S - 2)
        self.assertTrue(a.relay.patch)
        self.advance(3.0)
        self.assertIsNone(a.relay.patch)
        self.assertEqual(a.local["where"], sb.W_AWAY)
        a.relay.send(b"nobody")
        self.assertEqual(a.stats["relay_dropped"], 6)

    def test_held_relay_ends_when_the_peer_leaves_the_game(self):
        a, b, got, hung = self.playing()
        a.relay.hold("local call ended")
        self.pump()
        b.relay.end("re-attach")                         # B's player reset to the switchboard
        b.set_local(where=sb.W_SWITCHBOARD, partner=sb.NO_HID)
        self.pump()
        self.assertIsNone(a.relay.patch)
        self.assertEqual(a.local["where"], sb.W_AWAY)

    def test_pending_start_dropped_when_ready_cleared(self):
        a, b, got = self.started()
        self.assertTrue(a.relay.start_body())
        a.partner.clear_ready("HELLO")
        self.assertIsNone(a.relay.start_body())
        self.assertFalse(a.relay.go(self.idx(a, "BOB"), GAME_A))


class Restart(LinkTest):
    """The helper id and recent peers survive a restart; links come back without a find."""

    def setUp(self):
        super().setUp()
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        super().tearDown()
        shutil.rmtree(self.dir)

    def make_s(self, name, tag, port=0):
        l = sb.Links(port=port, host="127.0.0.1", clock=self.clock, broadcast_ports=(),
                     state_file=os.path.join(self.dir, tag + ".json"))
        l.set_local(name=name, game=GAME_A, title="T", where=sb.W_SWITCHBOARD)
        self.all.append(l)
        return l

    def test_id_persists(self):
        a = self.make_s("ALICE", "a")
        hid = a.hid
        a.close()
        self.all.remove(a)
        self.assertEqual(self.make_s("ALICE", "a").hid, hid)
        self.assertNotEqual(self.make_s("BOB", "b").hid, hid)

    def restart(self, l, name, tag, how="stop"):
        if how == "stop":
            l.shutdown()
        l.close()
        self.all.remove(l)
        return self.make_s(name, tag)

    def test_restart_relinks_without_a_find(self):
        a, b = self.make_s("ALICE", "a"), self.make_s("BOB", "b")
        self.link(a, b)
        self.advance(1.0)
        idx = rows(a)[1]["BOB"][0]
        b2 = self.restart(b, "BOB", "b")
        self.pump(a)
        self.assertEqual(rows(a)[1]["BOB"][1], sb.W_LOST)
        self.advance(3.0)
        self.assertEqual(rows(a)[1]["BOB"], (idx, sb.W_SWITCHBOARD, GAME_A))   # the same row: a new session, not a new peer
        self.assertEqual(rows(b2)[1]["ALICE"][1], sb.W_SWITCHBOARD)
        self.assertEqual((len(a.peers), b2.finder.find, a.finder.find), (1, None, None))

    def test_survivor_relinks_a_peer_it_already_forgot(self):
        a, b = self.make_s("ALICE", "a"), self.make_s("BOB", "b")
        self.link(a, b)
        b.close()                                        # killed: no BYE
        self.all.remove(b)
        self.advance(sb.LOSS_S + sb.LOST_KEEP_S + 2, a)
        self.assertEqual(rows(a)[1], {})
        b2 = self.make_s("BOB", "b")
        self.advance(sb.RELINK_SLOW_S + 1)
        self.assertIn("BOB", rows(a)[1])
        self.assertIn("ALICE", rows(b2)[1])

    def test_a_hang_up_is_final_even_if_its_bye_is_lost(self):
        a, b = self.make_s("ALICE", "a"), self.make_s("BOB", "b")
        self.link(a, b)
        a.drop(self.idx(a, "BOB"))
        self.pump(skip=(b,))                             # B never hears the BYE and keeps calling A
        self.advance(sb.LOSS_S + sb.RELINK_FAST_S * 3)
        self.assertEqual(rows(a)[1], {})
        self.assertEqual(rows(b)[1]["ALICE"][1], sb.W_LOST)

    def test_no_relink_after_a_hang_up_or_without_the_state(self):
        a, b = self.make_s("ALICE", "a"), self.make_s("BOB", "b")
        self.link(a, b)
        a.drop(self.idx(a, "BOB"))
        self.pump()
        b2 = self.restart(b, "BOB", "b")
        self.advance(5.0)
        self.assertEqual((rows(a)[1], rows(b2)[1]), ({}, {}))
        c, d = self.make_s("CAROL", "c"), self.make_s("DAVE", "d")
        self.link(c, d)
        port = d.port
        d.close()
        self.all.remove(d)
        os.remove(os.path.join(self.dir, "d.json"))
        d2 = self.make_s("DAVE", "d", port)              # same address, new identity: C's HELLOs are not for it
        self.advance(sb.LOSS_S + 1)
        self.assertEqual(rows(c)[1]["DAVE"][1], sb.W_LOST)
        self.assertEqual(rows(d2)[1], {})

    def test_a_new_identity_at_a_known_address_is_never_called_with_the_old_one(self):
        c, d = self.make_s("CAROL", "c"), self.make_s("DAVE", "d")
        self.link(c, d)
        port = d.port
        d.close()
        self.all.remove(d)
        os.remove(os.path.join(self.dir, "d.json"))
        self.advance(sb.LOSS_S + sb.LOST_KEEP_S + 2, c)  # C forgets the link, not the recent peer
        d2 = self.make_s("DAVE", "d", port)              # a fresh helper state at the same address
        self.link(c, d2)
        self.assertIn(d2.hid, c.peers)
        self.advance(sb.RELINK_SLOW_S * 3)
        self.assertEqual(d2.stats["refused"], 0)         # C's relinks to the old DAVE reached the new one
        self.assertNotIn(d.hid, c.known.recent)

    def idx(self, l, name):
        return rows(l)[1][name][0]


def as_v5(l):
    """Make l speak like a version 5 helper: INFO without the lobby fields, no mesh, no game lists."""
    def v5(body):
        off = 13
        off += 1 + body[off]
        off += 1 + body[off]
        off += 1 + 8 * body[off]
        return body[:off + 12]
    real_send, real_info = l._send, l._on_info

    def send(t, body, p):
        if t in (sb.D_DECLINE, sb.D_GAMES_Q, sb.D_GAMES):
            return
        real_send(t, v5(body) if t == sb.D_INFO else body, p)
    l._send, l.version = send, 5
    l._on_info = lambda p, body: real_info(p, v5(body))
    l.intros.mesh = lambda now: None
    return l


class Intro(LinkTest):
    """Every two linked helpers are introduced by one they share (a mesh); links need a token issued at first
    contact or vouched for. A version 5 helper keeps the played-with rule."""

    def setUp(self):
        super().setUp()
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        super().tearDown()
        shutil.rmtree(self.dir)

    def make_s(self, name, tag, game=GAME_A):
        l = sb.Links(port=0, host="127.0.0.1", clock=self.clock, broadcast_ports=(),
                     state_file=os.path.join(self.dir, tag + ".json"))
        l.set_local(name=name, game=game, title="T", where=sb.W_SWITCHBOARD)
        self.all.append(l)
        return l

    def names(self, l):
        return sorted(n for n, r in rows(l)[1].items() if r[1] not in (sb.W_LOST, sb.W_GONE))

    def play(self, a, b):
        """One game between a and b: both choose, both GO, the relay runs; then both back in the switchboard."""
        a.partner.ready(rows(a)[1][b.local["name"]][0], a.local["game"])
        b.partner.ready(rows(b)[1][a.local["name"]][0], b.local["game"])
        self.pump()
        self.assertTrue(a.relay.patch and b.relay.patch)
        a.relay.go(a.relay.patch.idx, a.relay.patch.game)
        b.relay.go(b.relay.patch.idx, b.relay.patch.game)
        self.advance(1.5)
        for l in (a, b):
            l.relay.end("re-attach")
            l.partner.clear_ready("HELLO", forget=True)
            l.set_local(where=sb.W_SWITCHBOARD, partner=sb.NO_HID)
        self.advance(1.5)

    def test_every_member_is_introduced_to_every_other(self):
        a, b, l = self.make_s("ALICE", "a"), self.make_s("BOB", "b"), self.make_s("LINKED", "l")
        self.link(a, b)
        self.link(a, l)
        self.advance(3.0)
        self.assertEqual((self.names(b), self.names(l)), (["ALICE", "LINKED"], ["ALICE", "BOB"]))
        n = self.make_s("NEWCOMER", "n")
        self.link(b, n)                                          # the newcomer reached B; A and L never looked
        self.advance(3.0)
        everyone = {"ALICE", "BOB", "LINKED", "NEWCOMER"}
        for x in (a, b, l, n):
            self.assertEqual(set(self.names(x)), everyone - {x.local["name"]}, x.local["name"])
        self.assertEqual((a.finder.find, l.finder.find), (None, None))
        self.assertEqual(n.peers[a.hid].token, a.peers[n.hid].token)
        self.assertEqual(sum(x.stats["intro_tx"] for x in (a, b, l, n)), 2 * 3)  # 3 pairs, each side told once
        self.advance(sb.MESH_RETRY_S + 2)
        self.assertEqual(sum(x.stats["intro_tx"] for x in (a, b, l, n)), 2 * 3)

    def test_the_hub_leaving_changes_nothing_for_the_rest(self):
        a = self.make_s("HUB", "a")
        rest = [self.make_s("P%d" % i, "p%d" % i) for i in range(5)]
        for x in rest:
            self.link(a, x)
        self.advance(3.0)
        self.assertTrue(a.drop(0xFF))                            # the hub hangs up on everyone
        self.advance(sb.LOSS_S + 2)
        for x in rest:
            self.assertEqual(set(self.names(x)), {y.local["name"] for y in rest} - {x.local["name"]})

    def test_a_version_5_helper_is_introduced_only_by_the_played_with_rule(self):
        a, b = self.make_s("ALICE", "a"), self.make_s("BOB", "b")
        old = as_v5(self.make_s("OLD", "o"))
        self.link(a, b)
        self.link(a, old)
        self.advance(3.0)
        self.assertEqual((self.names(b), self.names(old)), (["ALICE"], ["ALICE"]))
        self.assertIsNone(a.peers[old.hid].members)
        self.play(a, old)
        n = self.make_s("NEWCOMER", "n")
        old.finder.start(None, sb.ROLE_DIRECT, self.addr(n))      # the old helper's find reaches a newcomer
        n.finder.start(None, sb.ROLE_DIRECT, self.addr(old))
        self.advance(3.0)
        self.assertIn("ALICE", self.names(n))                    # it passes on the player it played with

    def test_a_start_that_never_ran_is_not_played(self):
        a, b = self.make_s("ALICE", "a"), self.make_s("BOB", "b")
        self.link(a, b)
        a.partner.ready(rows(a)[1]["BOB"][0], GAME_A)
        b.partner.ready(rows(b)[1]["ALICE"][0], GAME_A)
        self.pump()
        a.relay.go(a.relay.patch.idx, a.relay.patch.game)                          # B's Saturn never says GO
        self.advance(2.0)
        self.assertEqual((a.peers[b.hid].played, b.peers[a.hid].played), (False, False))
        b.relay.go(b.relay.patch.idx, b.relay.patch.game)
        self.advance(1.0)
        self.assertEqual((a.peers[b.hid].played, b.peers[a.hid].played), (True, True))

    def test_played_with_survives_a_restart(self):
        a, b = self.make_s("ALICE", "a"), self.make_s("BOB", "b")
        self.link(a, b)
        self.play(a, b)
        a.shutdown()
        a.close()
        self.all.remove(a)
        a = self.make_s("ALICE", "a")
        self.advance(3.0)
        self.assertTrue(a.peers[b.hid].played)

    def test_an_impostor_with_a_played_peers_id_gets_no_played_mark(self):
        a, b = self.make_s("ALICE", "a"), self.make_s("BOB", "b")
        self.link(a, b)
        self.play(a, b)
        b.close()                                                # B gone and forgotten; A still holds its token
        self.all.remove(b)
        self.advance(sb.LOSS_S + sb.LOST_KEEP_S + 2)
        imp = self.make_s("BOB", "imp")
        imp.hid = b.hid                                          # knows B's id (it was in INFO), not B's token
        self.link(a, imp)
        self.assertIn(b.hid, a.peers)
        self.assertFalse(a.peers[b.hid].played)

    def test_introduced_link_relinks_after_a_restart_and_hangs_up(self):
        a, b = self.make_s("ALICE", "a"), self.make_s("BOB", "b")
        self.link(a, b)
        n = self.make_s("NEWCOMER", "n")
        self.link(a, n)
        self.advance(3.0)
        self.assertEqual(self.names(n), ["ALICE", "BOB"])
        n.close()                                                # killed: B sees it lost, then it comes back
        self.all.remove(n)
        self.advance(sb.LOSS_S + 1, a, b)
        self.assertEqual(rows(b)[1]["NEWCOMER"][1], sb.W_LOST)
        n = self.make_s("NEWCOMER", "n")
        self.advance(sb.RELINK_FAST_S * 2)
        self.assertEqual(self.names(n), ["ALICE", "BOB"])
        self.assertEqual(rows(b)[1]["NEWCOMER"][1], sb.W_SWITCHBOARD)
        self.assertTrue(b.drop(rows(b)[1]["NEWCOMER"][0]))
        self.pump()
        self.assertEqual(rows(n)[1]["BOB"][1], sb.W_GONE)
        self.advance(sb.RELINK_SLOW_S + 1)
        self.assertNotIn("NEWCOMER", rows(b)[1])

    def test_a_hung_up_peer_is_refused_even_if_introduced(self):
        a, b, n = self.make_s("ALICE", "a"), self.make_s("BOB", "b"), self.make_s("NEWCOMER", "n")
        self.link(a, b)
        self.link(a, n)
        self.advance(4.0)
        self.assertEqual(self.names(b), ["ALICE", "NEWCOMER"])
        self.assertTrue(b.drop(rows(b)[1]["NEWCOMER"][0]))
        self.advance(1.0)
        token = os.urandom(sb.TOKEN_LEN)                         # an introducer that ignores B's list
        a.intros._send(a.peers[b.hid], a.peers[n.hid], token)
        a.intros._send(a.peers[n.hid], a.peers[b.hid], token)
        self.advance(4.0)
        self.assertNotIn("NEWCOMER", rows(b)[1])
        self.assertGreater(b.stats["refused"], 0)

    def test_introductions_only_over_a_link_from_a_lobby_helper_or_one_played_with(self):
        a, x = self.make_s("ALICE", "a"), self.make_s("X", "x")
        old = as_v5(self.make_s("OLD", "o"))
        self.link(a, old)
        self.link(a, x)
        self.advance(sb.INTRO_WINDOW_S + 1)                     # past the window after our own find reached it
        token = os.urandom(sb.TOKEN_LEN)
        sb.Introductions._send(old.intros, old.peers[a.hid], old.peers[a.hid], token)    # never played with A: ignored
        self.pump()
        self.assertEqual(a.stats["intro_rx"], 0)
        other = types.SimpleNamespace(addr=("127.0.0.1", 10), name="OTHER", hid=b"h" * 8, ext_port=10, ext_ip=None,
                                      state="linked")
        sb.Introductions._send(old.intros, old.peers[a.hid], other, os.urandom(sb.TOKEN_LEN))    # ... whoever it is about (one
        self.pump()                                             # to A's own address is dropped whoever sends it)
        self.assertEqual(a.stats["intro_rx"], 0)
        ghost = types.SimpleNamespace(addr=("127.0.0.1", 9), name="GHOST", hid=b"g" * 8, ext_port=9, ext_ip=None, state="linked")
        x.intros._send(x.peers[a.hid], ghost, os.urandom(sb.TOKEN_LEN))          # a lobby helper: accepted
        self.pump()
        self.assertEqual(a.stats["intro_rx"], 1)


class Security(LinkTest):
    """Forged and replayed HELLOs and datagrams change nothing."""

    def setUp(self):
        super().setUp()
        self.dir = tempfile.mkdtemp()
        self.evil = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.evil.bind(("127.0.0.1", 0))
        self.evil.setblocking(False)

    def tearDown(self):
        super().tearDown()
        self.evil.close()
        shutil.rmtree(self.dir)

    def make_s(self, name, tag, port=0):
        l = sb.Links(port=port, host="127.0.0.1", clock=self.clock, broadcast_ports=(),
                     state_file=os.path.join(self.dir, tag + ".json"))
        l.set_local(name=name, game=GAME_A, title="T", where=sb.W_SWITCHBOARD)
        self.all.append(l)
        return l

    def answers(self):
        n = 0
        try:
            while self.evil.recvfrom(4096):
                n += 1
        except OSError:
            pass
        return n

    def hello(self, hid, flags=0, n=b"\x07" * 8, echo=sb.NO_NONCE, extra=b"", mac=None):
        head = struct.pack(">BBHH", sb.VERSION, flags, 0, 0) + n + echo + extra
        return sb.DGRAM + bytes([sb.D_HELLO]) + hid + head + (mac if mac is not None else os.urandom(sb.HELLO_MAC))

    def test_forged_hellos_are_ignored(self):
        a, b = self.make("ALICE"), self.make("BOB")
        self.link(a, b)
        pub = pow(2, 12345, sb.DH_P).to_bytes(sb.DH_LEN, "big")
        forged = [self.hello(os.urandom(8)),                                  # a stranger, no token
                  self.hello(b.hid),                                          # BOB's id, not BOB's token
                  self.hello(os.urandom(8), sb.HELLO_FIRST, extra=pub, mac=bytes(sb.HELLO_MAC))]   # not finding
        for d in forged:
            self.evil.sendto(d, self.addr(a))
        self.finding(a)                                                       # finding, but not reaching us
        a.contact.cands.append(sb.Candidate(self.addr(b), self.clock()))
        self.evil.sendto(forged[2], self.addr(a))
        self.pump(a)
        self.assertEqual((sorted(rows(a)[1]), self.answers()), (["BOB"], 0))
        self.assertEqual(a.peers[b.hid].addr, self.addr(b))
        self.assertEqual(a.stats["refused"], 4)

    def test_replayed_handshake_is_rejected(self):
        a, b = self.make_s("ALICE", "a"), self.make_s("BOB", "b")
        heard = []
        real = b._sendto
        b._sendto = lambda data, addr: (heard.append(data) if addr == self.addr(a) else None, real(data, addr))
        self.link(a, b)
        self.advance(2.0)
        b._sendto = real
        port = b.port
        b.close()                                                             # B's helper dies; A keeps its token
        self.all.remove(b)
        self.advance(sb.LOSS_S + 1, a)
        self.assertEqual(rows(a)[1]["BOB"][1], sb.W_LOST)
        for src in (self.evil, None):
            if src is None:                                                   # the same address B used
                src = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                src.bind(("127.0.0.1", port))
            for d in heard:
                src.sendto(d, self.addr(a))
            self.pump(a)
            if src is not self.evil:
                src.close()
        self.assertEqual(rows(a)[1]["BOB"][1], sb.W_LOST)
        self.assertEqual(a.peers[b.hid].addr, ("127.0.0.1", port))
        b2 = self.make_s("BOB", "b")                                          # B comes back: a new session
        self.advance(sb.RELINK_FAST_S * 2)
        self.assertEqual((rows(a)[1]["BOB"][1], a.peers[b.hid].addr), (sb.W_SWITCHBOARD, self.addr(b2)))
        for d in heard:                                                       # the old session's HELLOs again
            self.evil.sendto(d, self.addr(a))
        self.pump(a)
        self.assertEqual(a.peers[b.hid].addr, self.addr(b2))
        b2.set_local(name="BOB2")
        self.pump()
        self.assertIn("BOB2", rows(a)[1])

    def test_replayed_and_forged_datagrams_on_a_live_link(self):
        a, b = self.make("ALICE"), self.make("BOB")
        heard = []
        self.link(a, b)
        real = b._sendto
        b._sendto = lambda data, addr: (heard.append(data), real(data, addr))
        b.set_local(name="BOBBY")
        b.drop(rows(b)[1]["ALICE"][0])                                         # INFO, then BYE x3
        self.pump(skip=(a,))                                                  # A never hears them
        b._sendto = real
        self.assertEqual(rows(a)[1]["BOB"][1], sb.W_SWITCHBOARD)
        bye = [d for d in heard if d[4] == sb.D_BYE]
        forged = bytearray(bye[0])
        forged[-1] ^= 1                                                       # a BYE with a bad tag
        self.evil.sendto(bytes(forged), self.addr(a))
        self.pump(a, rounds=2)
        self.assertEqual((rows(a)[1]["BOB"][1], a.stats["bad_tag"]), (sb.W_SWITCHBOARD, 1))
        info = [d for d in heard if d[4] == sb.D_INFO][0]
        self.evil.sendto(info, self.addr(a))
        self.pump(a, rounds=2)
        self.assertIn("BOBBY", rows(a)[1])                                    # the genuine copy, once
        self.assertEqual(a.peers[b.hid].addr, self.evil.getsockname())
        self.evil.sendto(info, self.addr(a))
        self.evil.sendto(bye[0], self.addr(a))
        self.pump(a, rounds=2)
        self.assertEqual(rows(a)[1]["BOBBY"][1], sb.W_GONE)
        self.assertEqual(a.stats["replayed"], 1)


class FirstContactGuard(Security):
    """Strikes, the Diffie-Hellman cap and fuzzing: only packets from addresses without a link are ever judged."""

    EVIL2 = ("203.0.113.9", 40000)

    def first(self, hid=None, pub=None, n=None):
        pub = pub if pub is not None else pow(2, random.getrandbits(64) | 2, sb.DH_P).to_bytes(sb.DH_LEN, "big")
        return self.hello(hid or os.urandom(8), sb.HELLO_FIRST, n=n or os.urandom(8), extra=pub,
                          mac=bytes(sb.HELLO_MAC))

    def dh_counter(self, l):
        calls = []
        real = l.contact._pair_key
        l.contact._pair_key = lambda pub, hid: (calls.append(pub), real(pub, hid))[1]
        return calls

    def test_strikes_ignore_an_address_then_forgive_it(self):
        a = self.make("ALICE")
        for _ in range(sb.STRIKES_MAX):                                       # forged HELLOs: no token, a bad MAC
            a._datagram(self.hello(os.urandom(8)), self.EVIL2)
        refused = a.stats["refused"]
        self.assertEqual(refused, sb.STRIKES_MAX)
        a._datagram(self.hello(os.urandom(8)), self.EVIL2)                    # now ignored outright
        a._datagram(sb.DGRAM + bytes(3), self.EVIL2)
        self.assertEqual((a.stats["refused"], a.stats["blocked"]), (refused, 2))
        self.clock.t += sb.STRIKE_BLOCK_S + 1                                 # not for ever
        a._datagram(self.hello(os.urandom(8)), self.EVIL2)
        self.assertEqual(a.stats["refused"], refused + 1)

    def test_malformed_packets_are_strikes(self):
        a = self.make("ALICE")
        bad = [sb.DGRAM + bytes(4),                                           # too short for a header
               sb.DGRAM + bytes([sb.D_HELLO]) + os.urandom(8) + bytes(5),     # a HELLO too short to parse
               self.hello(os.urandom(8), n=sb.NO_NONCE),                      # a HELLO with no nonce
               self.hello(os.urandom(8), extra=b"x"),                         # a HELLO of the wrong length
               self.hello(os.urandom(8))]                                     # no token: an HMAC failure
        for d in bad:
            a._datagram(d, self.EVIL2)
        self.assertTrue(a.strangers.blocked(self.EVIL2, self.clock()))

    def test_a_late_or_lan_hello_is_not_a_strike(self):
        """First contact from a helper our find is not reaching (a late answer, a LAN neighbour) is refused, never
        held against its address; nor is a LAN broadcast meant for another helper."""
        a = self.make("ALICE")
        for _ in range(sb.STRIKES_MAX * 4):
            a._datagram(self.first(), self.EVIL2)
        self.assertFalse(a.strangers.blocked(self.EVIL2, self.clock()))
        self.assertEqual(a.stats["blocked"], 0)

    def test_an_established_link_cannot_be_blocked(self):
        a, b = self.make("ALICE"), self.make("BOB")
        self.link(a, b)
        p = a.peers[b.hid]
        for _ in range(sb.STRIKES_MAX * 4):                                   # forged as BOB, from BOB's address
            d = bytearray(sb.DGRAM + bytes([sb.D_INFO]) + b.hid + os.urandom(4 + 20 + sb.TAG_LEN))
            a._datagram(bytes(d), p.addr)
            a._datagram(self.hello(b.hid), p.addr)
            a._datagram(sb.DGRAM + bytes(2), p.addr)
        self.assertFalse(a.strangers.blocked(p.addr, self.clock()))
        b.set_local(name="BOB2")
        self.pump(rounds=2)
        self.assertIn("BOB2", rows(a)[1])

    def test_a_blocked_address_still_carries_an_established_peer(self):
        """The per-packet path of a link never looks at the strikes: BOB's genuine datagrams from an address
        that is blocked still land (it moved there)."""
        a, b = self.make("ALICE"), self.make("BOB")
        self.link(a, b)
        evil = self.evil.getsockname()
        for _ in range(sb.STRIKES_MAX):
            a._datagram(self.hello(os.urandom(8)), evil)
        self.assertTrue(a.strangers.blocked(evil, self.clock()))
        heard = []
        real = b._sendto
        b._sendto = lambda data, addr: (heard.append(data), real(data, addr))
        b.set_local(name="BOBBY")
        b._sendto = real
        a._datagram([d for d in heard if d[4] == sb.D_INFO][-1], evil)
        self.assertIn("BOBBY", rows(a)[1])
        self.assertEqual(a.peers[b.hid].addr, evil)

    def test_a_find_reaches_an_address_once_blocked(self):
        a, c = self.make("ALICE"), self.make("CAROL")
        for _ in range(sb.STRIKES_MAX):
            a._datagram(self.hello(os.urandom(8)), self.addr(c))
        self.assertTrue(a.strangers.blocked(self.addr(c), self.clock()))
        self.link(a, c)
        self.assertIn("CAROL", rows(a)[1])

    def lan_first(self, hid=None):
        pub = pow(2, random.getrandbits(64) | 2, sb.DH_P).to_bytes(sb.DH_LEN, "big")
        return self.hello(hid or os.urandom(8), sb.HELLO_FIRST | sb.HELLO_LAN, n=os.urandom(8), extra=pub,
                          mac=bytes(sb.HELLO_MAC))

    def in_lobby(self, l):
        l.lobby.joined = True
        l._sendto = lambda data, addr: None         # its HELLOs to LAN addresses go nowhere
        return l

    def test_strikes_count_per_ip_whatever_the_port(self):
        a = self.make("ALICE")
        ip = self.EVIL2[0]
        for i in range(sb.STRIKES_MAX):                                       # a new source port each time
            a._datagram(self.hello(os.urandom(8)), (ip, 40000 + i))
        self.assertTrue(a.strangers.blocked((ip, 50000), self.clock()))
        refused = a.stats["refused"]
        a._datagram(self.hello(os.urandom(8)), (ip, 50000))
        self.assertEqual((a.stats["refused"], a.stats["blocked"]), (refused, 1))

    def test_a_linked_peer_keeps_its_ip_blocked_for_others(self):
        """A linked peer on a blocked IP is exempt, and its own bad packets do not lift the block for a neighbour
        on that IP (another port)."""
        a, b = self.make("ALICE"), self.make("BOB")
        self.link(a, b)
        p = a.peers[b.hid]
        for _ in range(sb.STRIKES_MAX):
            a._datagram(self.hello(os.urandom(8)), self.evil.getsockname())
        a._datagram(self.hello(os.urandom(8)), p.addr)                       # from the peer: judged, not ignored
        self.assertEqual(a.stats["blocked"], 0)
        a._datagram(self.hello(os.urandom(8)), (p.addr[0], 1))                # a neighbour on the same IP
        self.assertEqual(a.stats["blocked"], 1)

    def test_a_neighbour_on_a_blocked_ip_waits_for_the_block(self):
        a = self.in_lobby(self.make("ALICE"))
        for _ in range(sb.STRIKES_MAX):
            a._datagram(self.hello(os.urandom(8)), ("10.0.0.5", 30000))
        a._datagram(self.lan_first(), ("10.0.0.5", 20012))                    # a LAN helper on that IP
        self.assertEqual([c for c in a.contact.cands if c.lobby], [])
        self.clock.t += sb.STRIKE_BLOCK_S + 1
        a._datagram(self.lan_first(), ("10.0.0.5", 20012))
        self.assertEqual([c.addr for c in a.contact.cands if c.lobby], [("10.0.0.5", 20012)])

    def test_lan_candidates_are_capped_per_ip(self):
        """A full host of helpers (one per LAN port) all become candidates; more ports from that IP in
        LAN_CAND_WINDOW_S do not, and are not strikes."""
        a = self.in_lobby(self.make("ALICE"))
        ip = "192.168.1.20"
        for i in range(len(sb.LAN_PORTS) * 3):
            a._datagram(self.lan_first(), (ip, 20011 + i))
        self.assertEqual(sb.LAN_CAND_IP_MAX, len(sb.LAN_PORTS))
        self.assertEqual(sorted(c.addr[1] for c in a.contact.cands if c.lobby), list(sb.LAN_PORTS))
        self.assertEqual(a.stats["lan_capped"], len(sb.LAN_PORTS) * 2)
        self.assertFalse(a.strangers.blocked((ip, 20011), self.clock()))
        a._datagram(self.lan_first(), ("192.168.1.21", 20011))               # another IP still gets through
        self.assertEqual(len([c for c in a.contact.cands if c.lobby]), len(sb.LAN_PORTS) + 1)
        self.clock.t += sb.LAN_CAND_WINDOW_S + 0.1
        a._datagram(self.lan_first(), (ip, 30000))
        self.assertIn((ip, 30000), [c.addr for c in a.contact.cands if c.lobby])

    def test_lan_candidates_are_capped_overall(self):
        a = self.in_lobby(self.make("ALICE"))
        for i in range(sb.LAN_CAND_MAX * 2):
            a._datagram(self.lan_first(), ("10.1.%d.%d" % (i // 200, i % 200 + 1), 20011))
        self.assertEqual(len([c for c in a.contact.cands if c.lobby]), sb.LAN_CAND_MAX)
        self.assertEqual(a.stats["lan_capped"], sb.LAN_CAND_MAX)

    def test_strike_table_is_bounded(self):
        a = self.make("ALICE")
        for i in range(sb.STRIKE_ADDRS_MAX + 50):
            a._datagram(sb.DGRAM + bytes(4), ("198.51.%d.%d" % (i >> 8 & 255, i & 255), 1000 + i))
        self.assertLessEqual(len(a.strangers.strikes), sb.STRIKE_ADDRS_MAX)

    @staticmethod
    def junk_ip(i):
        return ("10.%d.%d.%d" % (i >> 16 & 255, i >> 8 & 255, i & 255), 1000)

    def test_a_flood_of_new_ips_does_not_lift_a_block(self):
        """Junk from more IPs than the strike table holds: the blocked IP stays blocked."""
        a = self.make("ALICE")
        for _ in range(sb.STRIKES_MAX):
            a._datagram(self.hello(os.urandom(8)), self.EVIL2)
        self.assertTrue(a.strangers.blocked(self.EVIL2, self.clock()))
        for i in range(sb.STRIKE_ADDRS_MAX + 100):
            a._datagram(sb.DGRAM + bytes(4), self.junk_ip(i))
        self.assertLessEqual(len(a.strangers.strikes), sb.STRIKE_ADDRS_MAX)
        self.assertTrue(a.strangers.blocked(self.EVIL2, self.clock()))

    def test_strike_table_trims_to_three_quarters_once(self):
        """Full, a new IP trims the table once to three quarters: the next quarter of new IPs costs no scan."""
        a = self.make("ALICE")
        full, keep = sb.STRIKE_ADDRS_MAX, sb.STRIKE_ADDRS_MAX - sb.STRIKE_ADDRS_MAX // 4
        for i in range(full):
            a._datagram(sb.DGRAM + bytes(4), self.junk_ip(i))
        self.assertEqual(len(a.strangers.strikes), full)
        a._datagram(sb.DGRAM + bytes(4), self.junk_ip(full))
        self.assertEqual(len(a.strangers.strikes), keep + 1)
        sizes = []
        for i in range(full + 1, full + full // 4):
            a._datagram(sb.DGRAM + bytes(4), self.junk_ip(i))
            sizes.append(len(a.strangers.strikes))
        self.assertEqual(sizes, list(range(keep + 2, full + 1)))           # one more each: no trim in between

    def test_strike_table_trim_drops_expired_entries_first(self):
        a = self.make("ALICE")
        old = sb.STRIKE_ADDRS_MAX // 4
        for i in range(old):
            a._datagram(sb.DGRAM + bytes(4), self.junk_ip(i))
        self.clock.t += sb.STRIKE_WINDOW_S + 1
        for i in range(old, sb.STRIKE_ADDRS_MAX + 1):
            a._datagram(sb.DGRAM + bytes(4), self.junk_ip(i))
        self.assertEqual(set(a.strangers.strikes), {self.junk_ip(i)[0] for i in range(old, sb.STRIKE_ADDRS_MAX + 1)})

    def lan_target_first(self, pub, echo=sb.NO_NONCE, ext_port=40001):
        head = struct.pack(">BBHH", sb.VERSION, sb.HELLO_FIRST, 0, ext_port) + os.urandom(8) + echo + pub
        return sb.DGRAM + bytes([sb.D_HELLO]) + os.urandom(8) + head + bytes(sb.HELLO_MAC)

    def test_a_bad_key_by_lan_target_is_a_strike(self):
        """The one way a bad first-contact key is struck: a LAN address answering for our find's candidate by its
        external port (the candidate's own address is known, never struck)."""
        a = self.make("ALICE")
        self.finding(a)
        a.contact.cands.append(sb.Candidate(("203.0.113.7", 40001), self.clock(), lan_target=40001))
        for _ in range(sb.STRIKES_MAX):
            a._datagram(self.lan_target_first((1).to_bytes(sb.DH_LEN, "big")), ("192.168.1.30", 20011))
        self.assertTrue(a.strangers.blocked(("192.168.1.30", 1), self.clock()))

    def test_a_mismatched_reply_by_lan_target_is_a_strike(self):
        a = self.make("ALICE")
        self.finding(a)
        a.contact.cands.append(sb.Candidate(("203.0.113.7", 40001), self.clock(), lan_target=40001))
        pub = pow(2, 99991, sb.DH_P).to_bytes(sb.DH_LEN, "big")
        for _ in range(sb.STRIKES_MAX):
            a._datagram(self.lan_target_first(pub, echo=os.urandom(8)), ("192.168.1.30", 20011))
        self.assertTrue(a.strangers.blocked(("192.168.1.30", 1), self.clock()))

    def logged(self, fn):
        """The sbhelper log lines fn() writes (a marker line keeps assertLogs from failing on none)."""
        with self.assertLogs("sbhelper", "INFO") as got:
            fn()
            sb.log.info("-- marker --")
        return [r.getMessage() for r in got.records][:-1]

    def test_refusals_from_one_ip_on_rotating_ports_log_one_line(self):
        a = self.make("ALICE")

        def flood():
            for i in range(500):
                a._datagram(self.first(), (self.EVIL2[0], 1000 + i))
        lines = self.logged(flood)
        self.assertEqual(len(lines), 1)
        self.assertIn(" ignored: ", lines[0])
        self.assertEqual(a.stats["refused"], 500)
        self.assertEqual(len(a.strangers.refused), 1)

    def test_refusals_from_many_ips_are_capped_per_window(self):
        """Rotating source IPs: at most REFUSED_LINES_MAX lines per REFUSED_LOG_S, then one line saying how many
        more were not logged, before the next one."""
        a = self.make("ALICE")

        def flood():
            for i in range(500):
                a._datagram(self.first(), ("10.9.%d.%d" % (i >> 8, i & 255), 1000))
        lines = self.logged(flood)
        self.assertEqual(len(lines), sb.REFUSED_LINES_MAX)
        self.assertLessEqual(len(a.strangers.refused), sb.REFUSED_LINES_MAX)
        self.clock.t += sb.REFUSED_LOG_S
        lines = self.logged(lambda: a._datagram(self.first(), ("10.9.200.1", 1000)))
        self.assertEqual(len(lines), 2)
        self.assertIn("%d more " % (500 - sb.REFUSED_LINES_MAX), lines[0])
        self.assertIn(" ignored: ", lines[1])

    def test_suppressed_refusals_are_counted_when_the_window_ends(self):
        a = self.make("ALICE")
        for i in range(sb.REFUSED_LINES_MAX + 7):
            a._datagram(self.first(), ("10.9.0.%d" % (i + 1), 1000))
        self.clock.t += sb.REFUSED_LOG_S
        self.assertEqual(len([m for m in self.logged(a.tick) if "7 more " in m]), 1)
        self.assertEqual([m for m in self.logged(a.tick) if " more " in m], [])      # said once

    def test_a_held_refusal_is_not_counted_as_suppressed(self):
        a = self.make("ALICE")
        for _ in range(sb.REFUSED_LINES_MAX * 3):
            a._datagram(self.first(), self.EVIL2)
        self.clock.t += sb.REFUSED_LOG_S
        lines = self.logged(lambda: a._datagram(self.first(), ("10.9.0.1", 1000)))
        self.assertEqual([m for m in lines if " more " in m], [])

    def test_refused_log_table_is_bounded(self):
        """_log_once's table (refusal and introduction lines) never grows past REFUSED_LOG_MAX keys."""
        a = self.make("ALICE")
        for i in range(sb.REFUSED_LOG_MAX + 50):
            a.strangers.log_once(("why", "10.8.%d.%d" % (i >> 8, i & 255)), self.clock(), sb.REFUSED_LOG_S)
        self.assertLessEqual(len(a.strangers.refused), sb.REFUSED_LOG_MAX)

    def test_refused_log_table_drops_expired_lines_first(self):
        """Full: the lines whose hold has run out go first (an introduction's 300 s one, older, stays)."""
        a = self.make("ALICE")
        intro = ("intro of CAROL", ("198.51.100.7", 20011))
        self.assertTrue(a.strangers.log_once(intro, self.clock(), 300.0))
        for i in range(sb.REFUSED_LOG_MAX - 1):
            a.strangers.log_once(("why", "10.8.%d.%d" % (i >> 8, i & 255)), self.clock(), sb.REFUSED_LOG_S)
        self.assertEqual(len(a.strangers.refused), sb.REFUSED_LOG_MAX)
        self.clock.t += 11.0
        new = ("bad first-contact key", "203.0.113.10")
        self.assertTrue(a.strangers.log_once(new, self.clock(), sb.REFUSED_LOG_S))
        self.assertEqual(set(a.strangers.refused), {intro, new})
        self.assertFalse(a.strangers.log_once(intro, self.clock(), 300.0))          # still held

    def test_refused_log_table_drops_the_least_recently_logged(self):
        """Full and none expired: the least recently logged go, and a line just logged stays held."""
        a = self.make("ALICE")
        for i in range(sb.REFUSED_LOG_MAX):
            a.strangers.log_once(("why", "10.8.%d.%d" % (i >> 8, i & 255)), self.clock(), sb.REFUSED_LOG_S)
            self.clock.t += 0.001
        new = ("bad first-contact key", "203.0.113.10")
        self.assertTrue(a.strangers.log_once(new, self.clock(), sb.REFUSED_LOG_S))
        self.assertLessEqual(len(a.strangers.refused), sb.REFUSED_LOG_MAX)
        self.assertNotIn(("why", "10.8.0.0"), a.strangers.refused)
        last = sb.REFUSED_LOG_MAX - 1
        self.assertIn(("why", "10.8.%d.%d" % (last >> 8, last & 255)), a.strangers.refused)
        self.assertFalse(a.strangers.log_once(new, self.clock(), sb.REFUSED_LOG_S))

    def test_dh_starts_are_capped_per_address(self):
        a = self.make("ALICE")
        self.finding(a)
        a.contact.cands.append(sb.Candidate(self.EVIL2, self.clock()))
        calls = self.dh_counter(a)
        for _ in range(sb.DH_IP_MAX * 5):                                   # a new key each time: a flood
            a._datagram(self.first(), self.EVIL2)
        self.assertEqual(len(calls), sb.DH_IP_MAX)
        self.clock.t += sb.DH_WINDOW_S + 0.1
        a._datagram(self.first(), self.EVIL2)
        self.assertEqual(len(calls), sb.DH_IP_MAX + 1)

    def test_dh_starts_are_capped_per_ip_whatever_the_port(self):
        """One IP rotating its source port gets DH_IP_MAX key agreements (a host of helpers, one per LAN port), not
        all DH_GLOBAL_MAX; the rest are refused and counted, and another IP still gets through."""
        self.assertEqual(sb.DH_IP_MAX, len(sb.LAN_PORTS))
        a = self.make("ALICE")
        self.finding(a)
        calls = self.dh_counter(a)
        ip = self.EVIL2[0]
        for i in range(sb.DH_IP_MAX * 3):
            addr = (ip, 40000 + i)
            a.contact.cands.append(sb.Candidate(addr, self.clock()))
            a._datagram(self.first(), addr)
        self.assertEqual(len(calls), sb.DH_IP_MAX)
        self.assertEqual(a.stats["dh_capped"], sb.DH_IP_MAX * 2)
        other = ("203.0.113.10", 40000)
        a.contact.cands.append(sb.Candidate(other, self.clock()))
        a._datagram(self.first(), other)
        self.assertEqual(len(calls), sb.DH_IP_MAX + 1)

    def test_a_repeated_first_contact_costs_one_key(self):
        """A real candidate says the same first-contact HELLO every HELLO_S: one Diffie-Hellman, never capped."""
        a = self.make("ALICE")
        self.finding(a)
        a.contact.cands.append(sb.Candidate(self.EVIL2, self.clock()))
        calls = self.dh_counter(a)
        hid, pub = os.urandom(8), pow(2, 99991, sb.DH_P).to_bytes(sb.DH_LEN, "big")
        for _ in range(sb.DH_IP_MAX * 5):
            a._datagram(self.first(hid=hid, pub=pub), self.EVIL2)
        self.assertEqual(len(calls), 1)

    def test_dh_starts_are_capped_overall(self):
        a = self.make("ALICE")
        self.finding(a)
        calls = self.dh_counter(a)
        for i in range(sb.DH_GLOBAL_MAX * 3):
            addr = ("203.0.113.%d" % (i + 1), 40000)
            a.contact.cands.append(sb.Candidate(addr, self.clock()))
            a._datagram(self.first(), addr)
        self.assertEqual(len(calls), sb.DH_GLOBAL_MAX)

    def test_a_bad_datagram_does_not_stop_the_loop(self):
        a = self.make("ALICE")
        seen = []

        def boom(data, addr):
            seen.append(data)
            if len(seen) == 1:
                raise ValueError("a parser bug")
        a._datagram = boom
        self.evil.sendto(b"first", self.addr(a))
        self.evil.sendto(b"second", self.addr(a))
        time.sleep(0.05)
        with self.assertLogs("sbhelper", "ERROR"):
            a.on_readable(a.udp)
        self.assertEqual(seen, [b"first", b"second"])

    def test_a_datagram_that_raises_is_a_strike_and_logged_once_in_a_while(self):
        """A crashing input repeated: one traceback per DGRAM_ERROR_LOG_S (the log is on the helper's disk), every
        one counted, and the address struck out."""
        a = self.make("ALICE")

        def boom(data, addr):
            raise ValueError("a parser bug")
        a._datagram = boom
        for _ in range(20):
            self.evil.sendto(b"x", self.addr(a))
        time.sleep(0.05)
        with self.assertLogs("sbhelper", "ERROR") as got:
            a.on_readable(a.udp)
        self.assertEqual((len(got.records), a.stats["dgram_errors"]), (1, 20))
        self.assertTrue(a.strangers.blocked(self.evil.getsockname(), self.clock()))

    def test_fuzz_first_contact_and_introductions(self):
        """Random and mutated datagrams into HELLO, first contact and INTRO handling: nothing raises, and the link
        still carries a change afterwards."""
        rnd = random.Random(2026_12_12)
        a, b = self.make("ALICE"), self.make("BOB")
        heard = []
        real = b._sendto
        b._sendto = lambda data, addr: (heard.append(data), real(data, addr))
        self.link(a, b)
        b._sendto = real
        self.finding(a)
        a.contact.cands.append(sb.Candidate(self.EVIL2, self.clock()))
        seeds = [d for d in heard if d[4] == sb.D_HELLO] + [self.first(), self.hello(os.urandom(8)),
                                                             self.hello(b.hid), sb.DGRAM + bytes(13)]
        p = b.peers[a.hid]
        kinds = [t for t in range(256) if t not in (sb.D_BYE, sb.D_HANGUP, sb.D_DECLINE)]   # those end it, rightly
        for i in range(4000):
            d = bytearray(rnd.choice(seeds))
            for _ in range(rnd.randint(1, 6)):
                k = rnd.randrange(4)
                if k == 0 and d:
                    d[rnd.randrange(len(d))] ^= 1 << rnd.randrange(8)
                elif k == 1:
                    del d[rnd.randrange(len(d) + 1):]
                elif k == 2:
                    d += os.urandom(rnd.randint(1, 300))
                else:
                    d[4:5] = bytes([rnd.choice((sb.D_HELLO, sb.D_INTRO, rnd.randrange(256)))])
            src = rnd.choice((self.EVIL2, ("127.0.0.1", 5), ("10.0.0.%d" % rnd.randint(1, 254), 20011)))
            a._datagram(bytes(d), src)
            if i % 4 == 0:                                                     # INTRO bodies from a real peer
                b._send(sb.D_INTRO, os.urandom(rnd.randint(0, 120)), p)
                b._send(rnd.choice(kinds), os.urandom(rnd.randint(0, 120)), p)
            if i % 100 == 0:                                                   # a read takes UDP_READS of them
                self.pump(a, b, rounds=1)
        self.pump(rounds=2)
        b.set_local(name="BOB2")
        self.pump(rounds=3)
        self.assertIn("BOB2", rows(a)[1])


class Wire2:
    """Two helpers with no link and a fake wire: way[i] is how long a packet from side i is under way, lose(i, k) drops
    the k-th packet it sends. Side 0 has the lower helper id."""

    def __init__(self, test, way=(0.0, 0.0), lose=lambda i, k: False):
        self.clock, self.way, self.lose = test.clock, way, lose
        self.queue, self.sent, self.crossed = [], [[], []], False
        self.addrs = [("198.51.100.%d" % (i + 1), 20011) for i in (0, 1)]
        self.ends = []
        for i in (0, 1):
            l = sb.Links(port=20011, clock=self.clock, broadcast_ports=(), stun=None, udp=self.sock(i))
            l.hid, l.ext = bytes([i + 1]) * 8, self.addrs[i]
            l.set_local(name="P%d" % i, game=GAME_A, title="T", where=sb.W_SWITCHBOARD)
            self.ends.append(l)
            test.all.append(l)

    def sock(self, i):
        def sendto(data, addr):
            self.sent[i].append((bytes(data), addr))
            if addr == self.addrs[1 - i] and not self.lose(i, len(self.sent[i]) - 1):
                self.queue.append((self.clock.t + self.way[i], 1 - i, bytes(data)))

        def recvfrom(n):
            raise BlockingIOError()
        return types.SimpleNamespace(sendto=sendto, recvfrom=recvfrom, close=lambda: None,
                                     getsockname=lambda: self.addrs[i])

    def introduce(self, i, token, by=b"\x55" * 8, addr=None):
        """As _on_intro takes it: not once the two are linked."""
        l = self.ends[i]
        if not any(p.state == "linked" for p in l.peers.values()):
            l.intros.vouched.append(sb.Vouch(token, addr or self.addrs[1 - i], "P%d" % (1 - i), by, self.clock()))
            return l.intros.vouched[-1]

    def step(self, dt=0.25):
        self.clock.t += dt
        for x in [x for x in self.queue if x[0] <= self.clock.t]:
            self.queue.remove(x)
            self.ends[x[1]]._datagram(x[2], self.addrs[1 - x[1]])
        for l in self.ends:
            l.tick()
        p = self.peers()
        self.crossed |= None not in p and p[0].token != p[1].token

    def peers(self):
        return [l.peers.get(o.hid) for l, o in (self.ends, self.ends[::-1])]

    def one_session(self):
        p = self.peers()
        return None not in p and p[0].sess == p[1].sess and p[0].token == p[1].token

    def until_linked(self, secs):
        end = self.clock.t + secs
        while self.clock.t < end and not self.one_session():
            self.step()
        return self.one_session()


class TwoIntroductions(Security):
    """Two members introduce the same two helpers at nearly the same moment, each with its own token."""

    T = (b"\x11" * sb.TOKEN_LEN, b"\x22" * sb.TOKEN_LEN, b"\x33" * sb.TOKEN_LEN)
    OTHER = ("203.0.113.77", 20011)

    def hello_of(self, w, i, token, n=b"\x07" * 8, echo=sb.NO_NONCE, flags=0):
        head = struct.pack(">BBHH", sb.VERSION, flags, 0, 0) + n + echo
        return self.hello(w.ends[i].hid, flags, n, echo, mac=sb._mac(token, b"hello", w.ends[i].hid, head)[:sb.HELLO_MAC])

    def test_every_order_of_arrival_ends_on_one_token_and_one_session(self):
        for order in itertools.permutations([(i, t) for i in (0, 1) for t in self.T[:2]]):
            for way in itertools.product((0.0, 0.5, 1.0), repeat=2):
                w = Wire2(self, way)
                for i, t in order:
                    w.introduce(i, t)
                    w.step()
                self.assertTrue(w.until_linked(6.0 + sum(way)), (order, way))
                for _ in range(20):
                    w.step()
                self.assertTrue(w.one_session() and not w.crossed, (order, way))
                self.assertEqual([l.intros.vouched for l in w.ends], [[], []], (order, way))

    def test_three_introductions_too(self):
        rnd = random.Random(3)
        for k in range(150):
            w = Wire2(self, (rnd.uniform(0, 1.5), rnd.uniform(0, 1.5)))
            todo = [(i, t) for i in (0, 1) for t in self.T]
            rnd.shuffle(todo)
            for i, t in todo:
                w.introduce(i, t)
                w.step(rnd.choice((0.0, 0.25, 0.75)))
            self.assertTrue(w.until_linked(10.0) and not w.crossed, k)

    def test_any_two_lost_packets_cost_seconds_not_the_introduction(self):
        for n in (1, 2):
            for a, b in itertools.product(range(6), repeat=2):
                w = Wire2(self, (0.25, 0.25), lambda i, k: k == (a, b)[i])
                for t in self.T[:n]:
                    w.introduce(0, t)
                    w.introduce(1, t)
                    w.step()
                self.assertTrue(w.until_linked(8.0), (n, a, b))

    def pending(self, i):
        """Side i has heard the first token, was told the second too, and nothing else has arrived."""
        w = Wire2(self)
        l = w.ends[i]
        vs = [w.introduce(i, t) for t in self.T[:2]]
        l._datagram(self.hello_of(w, 1 - i, self.T[0]), w.addrs[1 - i])
        self.assertIs(l.contact.hs[w.ends[1 - i].hid].vouch, vs[0])
        return w, l, vs

    def test_the_lower_id_keeps_its_token_and_holds_the_other_against_nobody(self):
        w, l, vs = self.pending(0)
        n = len(w.sent[0])
        for _ in range(sb.STRIKES_MAX + 1):
            l._datagram(self.hello_of(w, 1, self.T[1]), self.OTHER)
        self.assertIs(l.contact.hs[w.ends[1].hid].vouch, vs[0])
        self.assertEqual((len(w.sent[0]), l.stats["refused"], l.stats["struck"]), (n, 0, 0))

    def test_the_other_follows_and_a_peer_that_changes_for_ever_costs_an_answer_each(self):
        w, l, vs = self.pending(1)
        n = len(w.sent[1])
        nonces = [v.n for v in vs]
        for k in range(200):
            l._datagram(self.hello_of(w, 0, self.T[(k + 1) % 2]), w.addrs[0])
            h = l.contact.hs[w.ends[0].hid]
            self.assertEqual((h.vouch, h.n, h.until), (vs[(k + 1) % 2], nonces[(k + 1) % 2], vs[(k + 1) % 2].until))
        self.assertEqual((len(w.sent[1]) - n, len(l.contact.hs), len(l.intros.vouched), l.peers), (200, 1, 2, {}))

    def test_a_replay_moves_nothing_for_good(self):
        w, l, vs = self.pending(1)
        old = self.hello_of(w, 0, self.T[0])
        l._datagram(self.hello_of(w, 0, self.T[1]), w.addrs[0])
        l._datagram(old, self.OTHER)
        self.assertEqual(l.peers, {})
        l._datagram(self.hello_of(w, 0, self.T[1], echo=vs[1].n), w.addrs[0])      # who answers the second is taken
        p = l.peers[w.ends[0].hid]
        self.assertEqual((p.token, p.addr, l.intros.vouched), (self.T[1], w.addrs[0], []))
        sess = p.sess
        for d in (old, self.hello_of(w, 0, self.T[1], echo=vs[1].n), self.hello_of(w, 0, self.T[0], echo=vs[0].n)):
            l._datagram(d, self.OTHER)
        self.assertEqual((p.sess, p.token, p.addr), (sess, self.T[1], w.addrs[0]))

    def test_a_token_that_is_not_another_introduction_of_that_helper_is_refused_and_struck(self):
        for i in (0, 1):
            for why in ("another helper's", "another address", "nobody's", "run out"):
                w, l, vs = self.pending(i)
                token = self.T[1]
                if why == "another helper's":
                    vs[1].hid = b"Z" * 8
                elif why == "another address":
                    vs[1].addr = ("198.51.100.9", 20011)
                elif why == "nobody's":
                    token = self.T[2]
                else:
                    vs[1].until = self.clock()
                n = len(w.sent[i])
                for _ in range(sb.STRIKES_MAX):
                    l._datagram(self.hello_of(w, 1 - i, token), self.OTHER)
                self.assertIs(l.contact.hs[w.ends[1 - i].hid].vouch, vs[0], why)
                self.assertEqual((len(w.sent[i]), l.stats["refused"]), (n, sb.STRIKES_MAX), why)
                self.assertTrue(l.strangers.blocked(self.OTHER, self.clock()), why)

    def test_one_we_hung_up_on_is_not_followed(self):
        w, l, vs = self.pending(1)
        l.hung_up[w.ends[0].hid] = self.clock() + 60
        l._datagram(self.hello_of(w, 0, self.T[1]), w.addrs[0])
        self.assertIs(l.contact.hs[w.ends[0].hid].vouch, vs[0])
        self.assertEqual(l.stats["refused"], 1)

    def test_a_link_from_a_changed_port_drops_what_is_left_at_the_introduced_address(self):
        w, l, vs = self.pending(1)
        moved = (w.addrs[0][0], 40000)
        l._datagram(self.hello_of(w, 0, self.T[0], echo=vs[0].n), moved)
        self.assertEqual((l.peers[w.ends[0].hid].addr, vs[1].hid, l.intros.vouched), (moved, None, []))
        n = len(w.sent[1])
        for _ in range(20):
            w.step()
        self.assertEqual({addr for _, addr in w.sent[1][n:]}, {moved})

    def test_a_link_drops_the_introductions_left_of_that_helper_only(self):
        w, l, vs = self.pending(1)
        other = w.introduce(1, self.T[2], addr=("198.51.100.9", 20011))
        l._datagram(self.hello_of(w, 0, self.T[0], echo=vs[0].n), w.addrs[0])
        self.assertEqual([v.token for v in l.intros.vouched], [self.T[2]])
        sess = l.peers[w.ends[0].hid].sess
        l._datagram(self.hello_of(w, 0, self.T[1], echo=vs[1].n), w.addrs[0])
        l._datagram(self.hello_of(w, 0, self.T[2], echo=other.n), w.addrs[0])     # nor does a linked one change over
        self.assertEqual((l.peers[w.ends[0].hid].sess, l.stats["refused"]), (sess, 2))


class Hairpin:
    """One router for helpers on pub: it hairpins, and rewrites the source port of those in rewrite (a reply to
    that port reaches the sender, as the router's mapping does). Their LAN announce goes nowhere."""

    def __init__(self, pub, nodes, rewrite=()):
        self.pub, self.q, self.at, self.src = pub, [], {}, {}
        for i, l in enumerate(nodes):
            l.ext, l.lobby.lan_addr = (pub, 20011 + i), "127.0.0.1"
            self.src[l] = (pub, 1266 + i) if l in rewrite else l.ext
            self.at[l.ext[1]] = self.at[self.src[l][1]] = l
            l._sendto = lambda data, addr, l=l: self.send(l, data, addr)

    def send(self, l, data, addr):
        to = self.at.get(addr[1]) if addr[0] == self.pub else None
        if to is not None and to is not l:
            self.q.append((to, bytes(data), self.src[l]))

    def drain(self):
        while self.q:
            to, data, src = self.q.pop(0)
            to._datagram(data, src)

    def restart(self, old, new, port=None):
        """new takes old's place: its forwarded port stays; port: its rewritten one was dropped, and is now this."""
        new.ext, new.lobby.lan_addr = old.ext, old.lobby.lan_addr
        src = self.src.pop(old)
        if port is not None and src != old.ext:
            del self.at[src[1]]
            src = (self.pub, port)
        self.src[new], self.at[new.ext[1]], self.at[src[1]] = src, new, new
        new._sendto = lambda data, addr: self.send(new, data, addr)


class PortRewrite(Security):
    """A router that rewrites the source port on the way: a first HELLO takes a pending candidate when its IP is
    the candidate's and its ext_port the candidate's port (#15), with the exact address first and no strikes."""

    PUB = "11.0.0.50"                   # public to ipaddress (203.0.113.0/24 counts as private there)
    IP = "11.0.0.7"
    lan_target_first, logged = FirstContactGuard.lan_target_first, FirstContactGuard.logged

    def run_hairpin(self, net, secs=6.0):
        end = self.clock.t + secs
        while self.clock.t < end:
            self.clock.t += 0.5
            for l in self.all:
                l.tick()
                net.drain()

    def hairpin_pair(self, rewrite, make=None):
        a, b = (make or self.make)("ALICE"), (make or self.make)("BOB")
        net = Hairpin(self.PUB, (a, b), rewrite=[(a, b)[i] for i in rewrite])
        self.finding(a)
        self.finding(b)
        a.contact.add_candidate((self.PUB, b.ext[1]), lan_target=b.ext[1])      # as the matchmaker answers one household
        b.contact.add_candidate((self.PUB, a.ext[1]), lan_target=a.ext[1])
        self.run_hairpin(net)
        return a, b, net

    def linked_to(self, l, other):
        p = l.peers.get(other.hid)
        return p is not None and p.state == "linked" and p.sess is not None

    def test_a_rewritten_port_links(self):
        a, b, net = self.hairpin_pair(rewrite=(0,))
        self.assertTrue(self.linked_to(a, b) and self.linked_to(b, a))
        self.assertEqual((a.peers[b.hid].addr, b.peers[a.hid].addr), ((self.PUB, b.ext[1]), net.src[a]))
        self.assertEqual((a.finder.find, b.finder.find), (None, None))

    def test_both_sides_rewritten_at_once_link(self):
        a, b, net = self.hairpin_pair(rewrite=(0, 1))
        self.assertTrue(self.linked_to(a, b) and self.linked_to(b, a))
        self.assertEqual((a.peers[b.hid].addr, b.peers[a.hid].addr), (net.src[b], net.src[a]))

    def test_the_same_ip_with_another_ext_port_is_refused_and_logged(self):
        a = self.make("ALICE")
        self.finding(a)
        a.contact.cands.append(sb.Candidate((self.IP, 40001), self.clock()))
        pub = pow(2, 99991, sb.DH_P).to_bytes(sb.DH_LEN, "big")
        lines = self.logged(lambda: a._datagram(self.lan_target_first(pub, ext_port=40002), (self.IP, 1266)))
        self.assertEqual(a.contact.hs, {})
        self.assertTrue(any("%s:1266 ignored" % self.IP in m and "claims port 40002" in m and
                            "%s:40001" % self.IP in m for m in lines), lines)
        a.contact.cands = [sb.Candidate(("192.168.1.5", 20011), self.clock())]          # the loose rule is for public IPs
        a._datagram(self.lan_target_first(pub, ext_port=20011), ("192.168.1.5", 1266))
        self.assertEqual(a.contact.hs, {})

    def test_two_candidates_on_one_ip_take_the_one_named(self):
        a = self.make("ALICE")
        self.finding(a)
        a.contact.cands = [sb.Candidate((self.IP, 40001), self.clock()), sb.Candidate((self.IP, 40002), self.clock())]
        pub = pow(2, 99991, sb.DH_P).to_bytes(sb.DH_LEN, "big")
        a._datagram(self.lan_target_first(pub, ext_port=40002), (self.IP, 1266))
        self.assertEqual([h.n for h in a.contact.hs.values()], [a.contact.cands[1].n])
        a.contact.hs.clear()
        a.contact.cands = [sb.Candidate((self.IP, 40002), self.clock()), sb.Candidate((self.IP, 40002), self.clock())]
        a._datagram(self.lan_target_first(pub, ext_port=40002), (self.IP, 1266))
        self.assertEqual(a.contact.hs, {})                                         # several could match: none taken

    def test_the_exact_address_comes_before_a_loose_match(self):
        a = self.make("ALICE")
        self.finding(a)
        a.contact.cands = [sb.Candidate((self.IP, 40002), self.clock()), sb.Candidate((self.IP, 1266), self.clock())]
        pub = pow(2, 99991, sb.DH_P).to_bytes(sb.DH_LEN, "big")
        a._datagram(self.lan_target_first(pub, ext_port=40002), (self.IP, 1266))
        self.assertEqual([h.n for h in a.contact.hs.values()], [a.contact.cands[1].n])

    def test_a_loose_hello_naming_a_linked_player_does_not_end_the_find(self):
        a, b = self.make("ALICE"), self.make("BOB")
        self.link(a, b)
        self.finding(a)
        a.contact.cands.append(sb.Candidate((self.IP, 40001), self.clock()))
        head = struct.pack(">BBHH", sb.VERSION, sb.HELLO_FIRST, 0, 40001) + os.urandom(8) + sb.NO_NONCE + \
            pow(2, 99991, sb.DH_P).to_bytes(sb.DH_LEN, "big")
        flags = a.flags
        a._datagram(sb.DGRAM + bytes([sb.D_HELLO]) + b.hid + head + bytes(sb.HELLO_MAC), (self.IP, 1266))
        self.assertIsNotNone(a.finder.find)
        self.assertEqual(a.flags, flags)
        a._datagram(sb.DGRAM + bytes([sb.D_HELLO]) + b.hid + head + bytes(sb.HELLO_MAC), (self.IP, 40001))
        self.assertIsNone(a.finder.find)                                          # the exact address still ends it

    def test_bad_loose_hellos_do_not_block_the_ip(self):
        a = self.make("ALICE")
        self.finding(a)
        a.contact.cands.append(sb.Candidate((self.IP, 40001), self.clock()))
        mine = pow(2, 99991, sb.DH_P).to_bytes(sb.DH_LEN, "big")

        def bad():
            for _ in range(sb.STRIKES_MAX * 2):
                a._datagram(self.lan_target_first((1).to_bytes(sb.DH_LEN, "big")), (self.IP, 1266))
                a._datagram(self.lan_target_first(mine, echo=os.urandom(8)), (self.IP, 1266))
        lines = self.logged(bad)
        self.assertFalse(a.strangers.blocked((self.IP, 1), self.clock()))
        self.assertEqual((a.strangers.strikes, a.stats["struck"]), ({}, 0))
        self.assertTrue(any("bad first-contact key" in m for m in lines), lines)

    def test_loose_hellos_with_no_token_do_not_block_the_ip(self):
        a = self.make("ALICE")
        self.finding(a)
        a.contact.cands.append(sb.Candidate((self.IP, 40001), self.clock()))

        def bad(ext_port):
            head = struct.pack(">BBHH", sb.VERSION, 0, 0, ext_port) + os.urandom(8) + sb.NO_NONCE
            a._datagram(sb.DGRAM + bytes([sb.D_HELLO]) + os.urandom(8) + head + os.urandom(sb.HELLO_MAC),
                        (self.IP, 1266))
        for _ in range(sb.STRIKES_MAX * 2):
            bad(40001)
        self.assertEqual((a.strangers.strikes, a.stats["struck"]), ({}, 0))
        for _ in range(sb.STRIKES_MAX):
            bad(40002)                                                     # not the candidate's port: struck as ever
        self.assertTrue(a.strangers.blocked((self.IP, 1), self.clock()))

    def test_a_linked_players_proven_hello_on_a_rewritten_port_ends_the_find(self):
        a, b, net = self.hairpin_pair(rewrite=(0,))
        self.finding(b)
        b.contact.cands.append(sb.Candidate((self.PUB, a.ext[1]), self.clock()))
        p = b.peers[a.hid]
        a.contact.hello((self.PUB, b.ext[1]), p.sess_nonces[0], p.sess_nonces[1], p.token, reply=True)
        net.drain()
        self.assertIsNone(b.finder.find)

    def test_a_lobby_candidate_linked_on_a_rewritten_port_is_done(self):
        a, b = self.make("ALICE"), self.make("BOB")
        net = Hairpin(self.PUB, (a, b), rewrite=(a, b))
        a.contact.cands.append(sb.Candidate((self.PUB, b.ext[1]), self.clock(), lobby=True))
        b.contact.cands.append(sb.Candidate((self.PUB, a.ext[1]), self.clock(), lobby=True))
        self.run_hairpin(net, 3.0)
        self.assertTrue(self.linked_to(a, b) and self.linked_to(b, a))
        self.assertEqual((a.contact.cands, b.contact.cands), ([], []))

    def test_a_find_replaced_by_another_logs_its_end(self):
        a = self.make("ALICE")
        a._sendto = lambda data, addr: None
        a.finder.start(None, sb.ROLE_DIRECT, (self.IP, 40001))
        lines = self.logged(lambda: a.finder.start(None, sb.ROLE_DIRECT, (self.IP, 40002)))
        self.assertTrue(any(m.startswith("FIND cancelled") for m in lines), lines)

    def test_a_find_that_nobody_answered_logs_its_end(self):
        a = self.make("ALICE")
        a.finder.start(None, sb.ROLE_DIRECT, (self.IP, 40001))
        a._sendto = lambda data, addr: None
        lines = self.logged(lambda: self.advance(sb.CANDIDATE_S + 1, a))
        self.assertTrue(any(m.startswith("FIND ended") for m in lines), lines)

    def test_an_outsider_is_introduced_to_the_forwarded_port(self):
        a, b, c = self.make("ALICE"), self.make("BOB"), self.make("CAROL")
        net = Outside(self.PUB, (a, b), c, rewrite=(a,))
        for x, y in ((a, b), (b, a), (b, c), (c, b)):
            x.contact.cands.append(sb.Candidate(y.ext, self.clock(), lobby=True))
        lines = self.logged(lambda: self.run_hairpin(net, 12.0))
        self.assertEqual(b.peers[a.hid].addr, net.src[a])                  # BOB has her on the rewritten port
        self.assertTrue(any("introduced ALICE at %s:%d" % a.ext in m for m in lines), lines)
        self.assertTrue(self.linked_to(c, a) and self.linked_to(a, c))

    def test_an_introduction_takes_only_the_port_from_the_peers_claim(self):
        a, b, net = self.hairpin_pair(rewrite=(0,))
        to = sb.Peer(9, b"C" * 8, Outside.OUT, self.clock(), os.urandom(sb.TOKEN_LEN))
        p = b.peers[a.hid]
        for ip, port, want in ((self.PUB, 40001, (self.PUB, 40001)),       # a lie: another port on its own IP
                               ("12.0.0.77", 40001, net.src[a]),           # somebody else's IP: nothing changes
                               (self.PUB, 0, net.src[a]), (None, 40001, net.src[a])):       # not said
            p.ext_ip, p.ext_port = ip, port
            self.assertEqual(b.intros._addr(to, p), want, (ip, port))

    def test_a_false_port_introduced_reaches_only_a_helper_that_refuses_it(self):
        """The most it gains: a stranger's helper on its own IP strikes the introduced one. A find still links them."""
        b, c = self.make("BOB"), self.make("CAROL")
        net = Outside(self.PUB, (b,), c)
        c.intros.vouched.append(sb.Vouch(os.urandom(sb.TOKEN_LEN), b.ext, "ALICE", b"A" * 8, self.clock()))
        self.run_hairpin(net, 10.0)
        self.assertEqual((b.peers, c.peers), ({}, {}))
        self.assertTrue(b.strangers.blocked(c.ext, self.clock()))
        for x, y in ((b, c), (c, b)):
            self.finding(x)
            x.contact.add_candidate(y.ext)
        self.run_hairpin(net)
        self.assertTrue(self.linked_to(b, c) and self.linked_to(c, b))

    def test_finding_a_player_linked_on_a_rewritten_port_ends_at_once(self):
        a, b, net = self.hairpin_pair(rewrite=(0,))
        p = b.peers[a.hid]
        lines = self.logged(lambda: b.finder.start(None, sb.ROLE_DIRECT, a.ext))
        self.assertEqual((b.finder.find, b.contact.cands, b.flags & sb.F_RESULTS), (None, [], sb.F_FIND_KNOWN), lines)
        self.assertTrue(any(m.startswith("FIND reached ALICE") and "already linked" in m for m in lines), lines)
        self.assertEqual(list(b.peers.values()), [p])

    def claim(self, liar, addr, net, secs=3.0):
        """liar's INFO says its public address is addr from now on, as its helper would after such a STUN answer."""
        liar.ext = addr
        self.run_hairpin(net, secs)

    def test_a_linked_players_false_address_does_not_end_a_find_for_it(self):
        a, b, net = self.hairpin_pair(rewrite=(0,))
        p = b.peers[a.hid]
        self.claim(a, (self.IP, 40001), net)                               # a lie: it is another player's address
        self.assertEqual((p.addr, p.state, p.ext_ip, p.ext_port), (net.src[a], "linked", None, 40001))
        lines = self.logged(lambda: b.finder.start(None, sb.ROLE_DIRECT, (self.IP, 40001)))
        self.assertIsNotNone(b.finder.find)
        self.assertEqual(([c.addr for c in b.contact.cands], b.flags & sb.F_FIND_KNOWN), ([(self.IP, 40001)], 0))
        self.assertFalse(any("already linked" in m for m in lines), lines)

    def test_a_linked_players_false_address_leaves_the_lobby_trying_it(self):
        a, b, net = self.hairpin_pair(rewrite=(0,))
        self.claim(a, (self.IP, 40001), net)                               # another lobby's door, by its entry
        self.assertTrue(b.lobby._candidate((self.IP, 40001)))
        self.assertEqual([(c.addr, c.lobby) for c in b.contact.cands], [((self.IP, 40001), True)])
        self.assertFalse(b.lobby._candidate(net.src[a]))                        # the liar itself, where we see it
        self.assertEqual(len(b.contact.cands), 1)

    def test_an_outsider_claiming_our_public_ip_is_not_of_our_household(self):
        b, c = self.make("BOB"), self.make("CAROL")
        net = Outside(self.PUB, (b,), c)
        for x, y in ((b, c), (c, b)):
            self.finding(x)
            x.contact.add_candidate(y.ext)
        self.run_hairpin(net)
        p = b.peers[c.hid]
        self.assertEqual((p.addr, p.ext_ip, b.household.is_member(p), b.household.ok()),
                         (Outside.OUT, Outside.OUT[0], False, True))
        c.presence.set_here(True)
        c.presence.set_here(False)                                               # a household member so would hold us back
        lines = self.logged(lambda: self.claim(c, (self.PUB, 20012), net))
        self.assertEqual((p.state, p.lflags & sb.L_PRESENT, p.absent < sb.HOUSE_BLOCK_S), ("linked", 0, True))
        self.assertEqual((p.ext_ip, b.household.is_member(p), b.household.ok(), b.household.blocked(), b.household.paths()),
                         (None, False, True, False, ""))
        self.assertFalse(any("household link" in m for m in lines), lines)

    def test_a_claim_that_is_the_address_we_see_is_kept(self):
        a, b, net = self.hairpin_pair(rewrite=(0,))
        p = b.peers[a.hid]
        self.assertEqual((p.addr[0], p.ext_ip, p.ext_port, b.household.is_member(p)), (self.PUB, self.PUB, a.ext[1], True))
        b.finder.start(None, sb.ROLE_DIRECT, (self.PUB, 40002))              # another port on its IP is looked for
        self.assertEqual([c.addr for c in b.contact.cands], [(self.PUB, 40002)])
        p.state = "gone"                                                   # its claim ends with its link
        b.finder.start(None, sb.ROLE_DIRECT, a.ext)
        self.assertEqual([c.addr for c in b.contact.cands], [a.ext])

    def test_a_lan_peers_claim_is_kept(self):
        a, b = self.make("ALICE"), self.make("BOB")
        net = House(self.PUB, (a, b), hairpin=False)
        for x, y in ((a, b), (b, a)):
            self.finding(x)
            x.contact.add_candidate((self.PUB, y.ext[1]), lan_target=y.ext[1])
        lines = self.logged(lambda: self.run_hairpin(net, sb.CANDIDATE_S + 1))
        p = b.peers[a.hid]
        self.assertEqual((p.addr, p.state, p.ext_ip, b.household.is_member(p)), (net.lan[a], "linked", self.PUB, True))
        self.assertTrue(any(m.startswith("household link to ") and m.endswith(" over lan" + sb.HOUSE_LATE)
                            for m in lines), lines)

    def test_a_claim_seen_from_a_carriers_shared_address_is_kept(self):
        """Two players behind one carrier's NAT see each other at 100.64.x.x: neither private nor global."""
        cg = "100.64.0.5"
        a, b = self.make("ALICE"), self.make("BOB")
        net = Hairpin(cg, (a, b))
        for x, y in ((a, b), (b, a)):
            self.finding(x)
            x.contact.add_candidate(y.ext)
        for x in (a, b):
            x.ext = (self.PUB, x.ext[1])                                   # as its STUN saw it: the carrier's public IP
        self.run_hairpin(net)
        p = b.peers[a.hid]
        self.assertEqual((p.addr, p.state, p.ext_ip, b.household.is_member(p)), ((cg, 20011), "linked", self.PUB, True))
        self.finding(b)
        b.contact.add_candidate((self.PUB, 20011))                                # so the matchmaker's answer for it is known
        self.assertEqual((b.finder.find, b.contact.cands), (None, []))

    def test_an_address_that_is_no_ip_keeps_the_claim_and_does_not_raise(self):
        a, b, net = self.hairpin_pair(rewrite=(0,))
        p, got, on_info = b.peers[a.hid], [], b._on_info
        b._on_info = lambda q, body: (got.append(body), on_info(q, body))
        self.run_hairpin(net, 2.0)
        b._on_info = on_info
        for seen in ("no address", "", "11.0.0", "fe80::1%eth0"):
            p.addr, p.ext_ip = (seen, 1266), None
            b._on_info(p, got[-1])
            self.assertEqual(p.ext_ip, self.PUB, seen)                     # nothing to hold the claim against
        p.addr = net.src[a]
        a.ext = None                                                       # no STUN answer yet: 0.0.0.0, no claim
        self.run_hairpin(net, 2.0)
        self.assertEqual((p.state, p.ext_ip, p.ext_port), ("linked", None, 20011))

    def saved_pair(self, rewrite):
        return self.hairpin_pair(rewrite, make=lambda name: self.make_s(name, name))

    def restart_both(self, net, *ls, ports=(None, None)):
        """Both helpers killed and started again from their state files; ports: their new rewritten ones."""
        out = []
        for l, port in zip(ls, ports):
            l.close()
            self.all.remove(l)
            out.append(self.make_s(l.local["name"], l.local["name"]))
            net.restart(l, out[-1], port)
        return out

    def test_a_restart_relinks_while_the_rewritten_ports_last(self):
        a, b, net = self.saved_pair(rewrite=(0, 1))
        a, b = self.restart_both(net, a, b)
        self.run_hairpin(net)
        self.assertTrue(self.linked_to(a, b) and self.linked_to(b, a))

    def test_a_restart_relinks_when_one_rewritten_port_is_gone(self):
        a, b, net = self.saved_pair(rewrite=(0,))
        a, b = self.restart_both(net, a, b, ports=(1300, None))
        self.run_hairpin(net)
        self.assertTrue(self.linked_to(a, b) and self.linked_to(b, a))

    def test_a_restart_relinks_when_both_rewritten_ports_are_gone(self):
        a, b, net = self.saved_pair(rewrite=(0, 1))
        a, b = self.restart_both(net, a, b, ports=(1300, 1301))
        self.run_hairpin(net, sb.RELINK_FAST_FOR + 2 * sb.RELINK_SLOW_S)
        self.assertTrue(self.linked_to(a, b) and self.linked_to(b, a))

    def recent(self, a, addr, ext_port):
        hid = os.urandom(8)
        a.known.recent[hid] = {"addr": addr, "name": "R", "seen": a.wall(), "token": os.urandom(sb.TOKEN_LEN),
                         "played": True, "ext_port": ext_port}
        return hid

    def called(self, a):
        """The addresses one round of relinks says HELLO to."""
        sent = []
        a._sendto = lambda data, addr: sent.append(addr)
        a.contact.relink_next.clear()
        a.contact.relink(self.clock())
        return sent

    def test_a_recent_peer_is_called_at_both_its_ports(self):
        a = self.make("ALICE")
        self.recent(a, (self.IP, 1266), 40001)
        lines = self.logged(lambda: self.assertEqual(self.called(a), [(self.IP, 1266), (self.IP, 40001)]))
        self.assertTrue(any("%s:40001 too" % self.IP in m for m in lines), lines)
        self.assertEqual(self.logged(lambda: self.called(a)), [])          # said once
        a.finder.stun_host = None                                                 # Automatic would ask it for a LAN peer
        for addr, port in (((self.IP, 1266), 1266), ((self.IP, 1266), 0), (("192.168.1.5", 20011), 40001)):
            a.known.recent.clear()
            self.recent(a, addr, port)
            self.assertEqual(self.called(a), [addr])

    def test_a_lost_peer_is_called_at_both_its_ports(self):
        a, b, net = self.hairpin_pair(rewrite=(0,))
        b.peers[a.hid].state = "lost"
        self.assertEqual(self.called(b), [net.src[a], a.ext])

    def test_a_recent_peers_port_that_a_linked_player_has_is_not_called(self):
        a, b, net = self.hairpin_pair(rewrite=(0,))                        # b has a at :1266, forwarded :20011
        hid = self.recent(b, (self.PUB, 1290), 1266)                       # a false port: where the linked one is
        self.assertEqual(self.called(b), [(self.PUB, 1290)])
        b.known.recent[hid]["ext_port"] = a.ext[1]                               # its forwarded one
        self.assertEqual(self.called(b), [(self.PUB, 1290)])
        self.assertIn(hid, b.known.recent)
        b.known.recent[hid].update(addr=(self.PUB, 1266), ext_port=40009)        # its old mapping is another's now
        self.assertEqual(self.called(b), [(self.PUB, 40009)])
        b.known.recent[hid]["ext_port"] = 0
        self.assertEqual(self.called(b), [])
        self.assertNotIn(hid, b.known.recent)

    def test_a_false_port_in_recent_reaches_only_a_helper_that_refuses_it(self):
        """The most it gains: a stranger's helper on its own IP strikes ours. A find between the two still links."""
        a, b = self.make("ALICE"), self.make("BOB")
        net = Hairpin(self.PUB, (a, b))
        self.recent(a, (self.PUB, 1290), b.ext[1])
        self.run_hairpin(net, 20.0)
        self.assertEqual((a.peers, b.peers), ({}, {}))
        self.assertTrue(b.strangers.blocked(a.ext, self.clock()))
        for x, y in ((a, b), (b, a)):
            self.finding(x)
            x.contact.add_candidate(y.ext)
        self.run_hairpin(net)
        self.assertTrue(self.linked_to(a, b) and self.linked_to(b, a))

    def test_the_state_file_keeps_the_forwarded_port_and_older_files_load(self):
        a, b, net = self.saved_pair(rewrite=(0, 1))
        with open(b.known.file) as f:
            d = json.load(f)
        v = d["peers"][a.hid.hex()]
        self.assertEqual((v["addr"], v["ext_port"]), (list(net.src[a]), a.ext[1]))      # addr: what older helpers read
        for port, want in ((a.ext[1], a.ext[1]), (None, 0), ("x", 0), (-1, 0), (70000, 0), (True, 0), ([1], 0)):
            v["ext_port"] = port
            if port is None:
                del v["ext_port"]                                          # written by an older helper
            with open(b.known.file, "w") as f:
                json.dump(d, f)
            c = self.make_s("BOB", "BOB")
            r = c.known.recent[a.hid]
            self.assertEqual((c.hid, r["addr"], r["token"], r["ext_port"]),
                             (b.hid, net.src[a], b.peers[a.hid].token, want), port)
            c.known.save()                                                # and it stays through a save
            with open(b.known.file) as f:
                self.assertEqual(json.load(f)["peers"][a.hid.hex()]["ext_port"], want)

    def test_a_household_link_logs_its_path(self):
        got = []
        lines = self.logged(lambda: got.extend(self.hairpin_pair(rewrite=(0,))))
        a, b, net = got
        self.assertTrue(any(m.startswith("household link to ") and m.endswith(":1266) over public") for m in lines),
                        lines)
        ls = sb.Lockstep(b)
        lines = self.logged(lambda: ls._begin(0x1234, GAME_A, 2, 4, 1, a.hid))
        self.assertTrue(any("START waits" in m and "household link ALICE public" in m for m in lines), lines)


class Outside(Hairpin):
    """Hairpin's helpers and out, a player elsewhere whose router lets in only addresses out has sent to. The
    rewritten ports are the hairpin's own mappings: from outside only the forwarded ports get in."""

    OUT = ("12.0.0.9", 20011)

    def __init__(self, pub, nodes, out, rewrite=()):
        super().__init__(pub, nodes, rewrite)
        self.out, self.sent = out, set()
        out.ext, out.lobby.lan_addr = self.OUT, "127.0.0.1"
        out._sendto = lambda data, addr: self.send(out, data, addr)

    def send(self, l, data, addr):
        if l is self.out:
            self.sent.add(addr)
            to = self.at.get(addr[1]) if addr[0] == self.pub else None
            if to is not None and to.ext == addr:
                self.q.append((to, bytes(data), self.OUT))
        elif addr == self.OUT:
            if l.ext in self.sent:
                self.q.append((self.out, bytes(data), l.ext))
        else:
            super().send(l, data, addr)


class House(Hairpin):
    """Hairpin's helpers on one LAN too: 192.168.1.10, .11...; a LAN broadcast reaches the helper on that port."""

    def __init__(self, pub, nodes, hairpin=True):
        super().__init__(pub, nodes)
        self.hairpin, self.lan = hairpin, {}
        for i, l in enumerate(nodes):
            l.lobby.lan_addr, l.lobby.lan_ports = "255.255.255.255", (20011, 20012)
            self.lan[l] = ("192.168.1.%d" % (10 + i), 20011 + i)

    def send(self, l, data, addr):
        for to, at in self.lan.items():
            if to is not l and (addr == at or addr == ("255.255.255.255", at[1])):
                self.q.append((to, bytes(data), self.lan[l]))
        if self.hairpin:
            super().send(l, data, addr)


class HouseSetting(Security):
    """"Saturns in this house link over": Automatic, Internet only or Home network only (#15)."""

    PUB, OUT = "11.0.0.50", ("12.0.0.9", 20011)
    LAN, HAIR = ("192.168.1.11", 20012), ("11.0.0.50", 20012)
    ALLOWED = {"auto": {LAN, HAIR, OUT}, "internet": {HAIR, OUT}, "home": {LAN, OUT}}
    SAYS = {"internet": "over the internet only", "home": "over the home network only"}
    logged, run_hairpin, linked_to = FirstContactGuard.logged, PortRewrite.run_hairpin, PortRewrite.linked_to

    def at_home(self, mode, tag="a"):
        a = self.make_s("ALICE", tag)
        a.ext = (self.PUB, 20011)
        a.sent = []
        a._sendto = lambda data, addr: a.sent.append((bytes(data), addr))
        a.household.choose(mode)
        return a

    def reached(self, a, secs=3.0):
        """The addresses a says HELLO to in the next secs."""
        del a.sent[:]
        end = self.clock.t + secs
        while self.clock.t < end:
            self.clock.t += 0.5
            a.tick()
        return {addr for data, addr in a.sent if data[4] == sb.D_HELLO}

    def recent(self, a, addr):
        hid, token = os.urandom(8), os.urandom(sb.TOKEN_LEN)
        a.known.recent[hid] = {"addr": addr, "name": "R", "seen": a.wall(), "token": token, "played": True}
        return hid, token

    def token_hello(self, hid, token, n=None):
        head = struct.pack(">BBHH", sb.VERSION, 0, 0, 20012) + (n or os.urandom(8)) + sb.NO_NONCE
        return sb.DGRAM + bytes([sb.D_HELLO]) + hid + head + sb._mac(token, b"hello", hid, head)[:sb.HELLO_MAC]

    def pair_up(self, ma, mb, hairpin=True):
        a, b = self.make("ALICE"), self.make("BOB")
        net = House(self.PUB, (a, b), hairpin)
        for l, m, o in ((a, ma, b), (b, mb, a)):
            l.household.choose(m)
            self.finding(l)
            l.contact.add_candidate((self.PUB, o.ext[1]), lan_target=o.ext[1])
        self.run_hairpin(net, sb.CANDIDATE_S + 1)
        return a, b, net

    def test_one_side_set_decides_the_path(self):
        for ma, mb, path in (("internet", "auto", "public"), ("auto", "internet", "public"), ("home", "auto", "lan"),
                             ("auto", "home", "lan"), ("internet", "internet", "public"), ("home", "home", "lan")):
            with self.subTest(a=ma, b=mb):
                a, b, net = self.pair_up(ma, mb)
                self.assertTrue(self.linked_to(a, b) and self.linked_to(b, a))
                self.assertEqual((a.household.path(a.peers[b.hid]), b.household.path(b.peers[a.hid])), (path, path))
                for l in (a, b):
                    self.all.remove(l)
                    l.close()

    def test_opposite_settings_never_link_and_each_side_says_why(self):
        for hairpin in (True, False):
            got = []
            lines = self.logged(lambda: got.extend(self.pair_up("internet", "home", hairpin)))
            self.assertEqual((got[0].peers, got[1].peers), ({}, {}))
            self.assertTrue(any(m.startswith("HELLO from 192.168.1.11:20012 ignored") and self.SAYS["internet"] in m
                                for m in lines), lines)
            if hairpin:
                self.assertTrue(any(m.startswith("HELLO from 11.0.0.50:20011 ignored") and self.SAYS["home"] in m
                                    for m in lines), lines)
            self.assertTrue(any("11.0.0.50:20011 did not answer" in m and self.SAYS["home"] in m for m in lines), lines)

    def test_relink_in_each_mode(self):
        for mode, allowed in self.ALLOWED.items():
            a = self.at_home(mode, mode)
            for addr in (self.LAN, self.HAIR, self.OUT):
                self.recent(a, addr)
            self.assertEqual(self.reached(a, sb.HOUSE_PUBLIC_S + 1), allowed, mode)    # Automatic: the LAN one last

    def test_home_only_knows_its_public_ip_before_stun_answers(self):
        a = self.at_home("home")
        self.recent(a, self.HAIR)
        self.recent(a, self.OUT)
        a.known.save()
        b = self.make_s("ALICE", "a")                                  # restarted: no STUN answer yet
        b.sent = []
        b._sendto = lambda data, addr: b.sent.append((bytes(data), addr))
        self.assertEqual(self.reached(b), {self.OUT})

    def test_incoming_hellos_in_each_mode(self):
        for mode, allowed in self.ALLOWED.items():
            for addr in (self.LAN, self.HAIR, self.OUT):
                a = self.at_home(mode, "%s%d" % (mode, len(self.all)))
                a.lobby.joined = True
                a.contact.cands = [sb.Candidate(self.HAIR, self.clock(), 20012), sb.Candidate(self.OUT, self.clock())]
                pub = pow(2, 99991, sb.DH_P).to_bytes(sb.DH_LEN, "big")
                first = FirstContactGuard.lan_target_first(self, pub, ext_port=20012)
                hid, token = self.recent(a, addr)
                v = sb.Vouch(os.urandom(sb.TOKEN_LEN), addr, "V", os.urandom(8), self.clock())
                a.intros.vouched.append(v)
                for what, d in (("first", first), ("token", self.token_hello(hid, token)),
                                ("introduced", self.token_hello(os.urandom(8), v.token))):
                    with self.subTest(mode=mode, addr=addr, what=what):
                        del a.sent[:]
                        a.strangers.refused.clear()
                        a.contact.cands = [sb.Candidate(self.HAIR, self.clock(), 20012), sb.Candidate(self.OUT, self.clock())]
                        lines = self.logged(lambda: a._datagram(d, addr))
                        if mode == "auto" and addr == self.LAN:     # held while the public address has its turn
                            self.assertEqual((a.sent, lines), ([], []))
                            self.clock.t += sb.HOUSE_PUBLIC_S
                            lines = self.logged(lambda: a.household.tick(self.clock()))
                        self.assertEqual([x[1] for x in a.sent], [addr] if addr in allowed else [])
                        said = any(self.SAYS.get(mode, "-") in m for m in lines)
                        self.assertEqual(said, addr not in allowed, lines)
                self.assertEqual(a.strangers.strikes, {})

    def test_introductions_in_each_mode(self):
        for mode, want in (("auto", {self.LAN, self.HAIR, self.OUT, "lan"}), ("internet", {self.HAIR, self.OUT}),
                           ("home", {self.LAN, self.OUT, "lan"})):
            a = self.at_home(mode, "i" + mode)
            p = a.peers[b"P" * 8] = sb.Peer(1, b"P" * 8, ("12.0.0.1", 20011), self.clock(), os.urandom(sb.TOKEN_LEN))
            p.sess, p.played = os.urandom(32), True

            def intro(addr):
                salt, token = os.urandom(8), os.urandom(32)
                pad = sb._mac(p.sess, b"intro", salt)
                a.intros.on_intro(p, salt + bytes(x ^ y for x, y in zip(token, pad)) + socket.inet_aton(addr[0]) +
                            struct.pack(">H", addr[1]) + b"\x01V", self.clock())
            lines = self.logged(lambda: [intro(x) for x in (self.LAN, self.HAIR, self.OUT)])
            sent = {"lan" if x[0] == a.lobby.lan_addr else x for x in self.reached(a, sb.HOUSE_PUBLIC_S + 1)}
            self.assertEqual(sent - {p.addr}, want, mode)
            self.assertEqual(any("introduction from" in m and self.SAYS["internet"] in m for m in lines),
                             mode == "internet", lines)

    def test_a_find_says_hello_in_each_mode(self):
        for mode, want in (("auto", {self.HAIR, self.OUT, "lan"}), ("internet", {self.HAIR, self.OUT}),
                           ("home", {self.OUT, "lan"})):
            a = self.at_home(mode, "f" + mode)
            a.contact.cands = [sb.Candidate(self.HAIR, self.clock(), 20012), sb.Candidate(self.OUT, self.clock())]
            self.assertEqual({"lan" if x[0] == a.lobby.lan_addr else x for x in self.reached(a, sb.HOUSE_PUBLIC_S + 1)},
                             want, mode)

    def test_no_lan_announce_over_the_internet_only(self):
        for mode, n in (("auto", True), ("internet", False), ("home", True)):
            a = self.at_home(mode, "l" + mode)
            a.lobby.lan_announce(self.clock())
            self.assertEqual(bool(a.sent), n, mode)

    def test_a_change_keeps_the_link_there_is(self):
        a, b, net = self.pair_up("home", "auto")
        a.household.choose("internet")
        self.run_hairpin(net, 30.0)
        self.assertTrue(self.linked_to(a, b) and self.linked_to(b, a))
        p = a.peers[b.hid]
        self.assertEqual(p.addr, net.lan[b])
        was = p.sess
        h = b.contact.hs[a.hid]                                                # a rekey on the link's own address
        b.contact.hello(net.lan[a], h.n, key=h.key)
        net.drain()
        self.assertNotEqual(p.sess, was)
        p.state = "lost"                                               # lost: the next link follows the setting
        del net.q[:]
        b.contact.hello(net.lan[a], b.contact.hs[a.hid].n, key=h.key)
        net.drain()
        self.assertEqual(p.state, "lost")

    def test_the_state_file_round_trip_and_the_logged_change(self):
        a = self.make_s("ALICE", "a")
        path = os.path.join(self.dir, "a.json")

        def saved():
            with open(path) as f:
                return json.load(f)
        self.assertEqual((a.household.choice, sorted(saved())), ("auto", ["id", "peers"]))
        lines = self.logged(lambda: a.household.choose("internet"))
        self.assertTrue(any("Automatic -> Internet only" in m for m in lines), lines)
        self.assertEqual(self.logged(lambda: a.household.choose("internet")), [])
        b = self.make_s("ALICE", "a")
        self.assertEqual((b.household.choice, b.hid), ("internet", a.hid))
        b.household.choose("auto")
        self.assertEqual(sorted(saved()), ["id", "peers"])             # Automatic leaves the file as it always was
        d = dict(saved(), house=["nonsense"])
        with open(path, "w") as f:
            json.dump(d, f)
        self.assertEqual((self.make_s("ALICE", "a").household.choice, self.all[-1].hid), ("auto", a.hid))
        with self.assertRaises(ValueError):
            a.household.choose("both")

    def test_the_lan_addr_flag_or_its_env_twin_overrides_the_state(self):
        for args, env, forced in (([], {}, False), (["--lan-addr", "127.0.0.1"], {}, True),
                                  (["--lan-addr", "255.255.255.255"], {}, True),
                                  ([], {"SBHELPER_LAN_ADDR": "127.0.0.1"}, True)):
            with self.subTest(args=args, env=env):
                d = tempfile.mkdtemp(dir=self.dir)
                with open(os.path.join(d, "sbhelper_state.json"), "w") as f:
                    json.dump({"id": "01" * 8, "peers": {}, "house": "internet"}, f)
                L = self.main_links(d, args, env)
                self.assertEqual((L.household.choice, L.household.forced, L.household.mode()),
                                 ("internet", forced, "auto" if forced else "internet"))
                self.assertEqual(L.lobby.lan_addr, "127.0.0.1" if "127.0.0.1" in args or env else "255.255.255.255")

    def main_links(self, d, args, env):
        got = []
        saved = (sb.Server.serve_forever, logging.basicConfig, signal.getsignal(signal.SIGTERM), dict(os.environ))
        sb.Server.serve_forever = lambda srv: got.append(srv.helper.links)
        logging.basicConfig = lambda **kw: None
        os.environ.pop("SBHELPER_LAN_ADDR", None)
        os.environ.update(env)
        try:
            rc = sb.main(["--port", "0", "--udp-port", "0", "--udp-host", "127.0.0.1", "--player-file",
                          os.path.join(d, "p.txt"), "--games", d, "--web-port", "0", "--lobby", "off", "--matchmaker",
                          "http://127.0.0.1:9/none", "--stun", "127.0.0.1:9"] + args)
        finally:
            sb.Server.serve_forever, logging.basicConfig = saved[0], saved[1]
            signal.signal(signal.SIGTERM, saved[2])
            os.environ.clear()
            os.environ.update(saved[3])
        self.assertEqual(rc, 0)
        return got[0]


class Home(House):
    """House, where the home network is the quicker path (as it is): its copy of a datagram arrives first.
    said: (sender, address) of everything sent."""

    def __init__(self, pub, nodes, hairpin=True, rewrite=()):
        super().__init__(pub, nodes, hairpin)
        self.said = []
        for l in rewrite:                   # as Hairpin's: the router gives its hairpinned packets another port
            self.src[l] = (pub, 1266 + nodes.index(l))
            self.at[self.src[l][1]] = l

    def send(self, l, data, addr):
        self.said.append((l, addr))
        super().send(l, data, addr)

    def drain(self):
        while self.q:
            self.q.sort(key=lambda x: not sb._private(x[2][0]))
            to, data, src = self.q.pop(0)
            to._datagram(data, src)

    def restart(self, old, new, port=None):
        super().restart(old, new, port)
        new.lobby.lan_ports = old.lobby.lan_ports
        self.lan[new] = self.lan.pop(old)


class HouseAuto(Security):
    """Automatic (#15): a helper of our household is tried on its public address first. The home network takes over
    only when that address has not answered for HOUSE_PUBLIC_S, and the log says which path and why."""

    PUB, OUT = HouseSetting.PUB, HouseSetting.OUT
    N = getattr(sb, "HOUSE_PUBLIC_S", sb.CANDIDATE_S / 2)
    LATE = " over lan: the public address did not answer in %.0f s" % N
    logged, linked_to = FirstContactGuard.logged, PortRewrite.linked_to

    def home(self, hairpin=True, modes=("auto", "auto"), route="lobby", tag="", rewrite=False):
        a, b = self.make_s("ALICE", tag + "a"), self.make_s("BOB", tag + "b")
        net = Home(self.PUB, (a, b), hairpin, (a,) if rewrite else ())
        for l, m, o in ((a, modes[0], b), (b, modes[1], a)):
            l.household.choose(m)
            if route == "lobby":        # both in the lobby: their LAN announces meet, no matchmaker is asked
                l.lobby.joined, l.lobby.lan_n, l.lobby.lan_since, l.lobby.lan_next = True, os.urandom(8), self.clock(), self.clock()
            else:                       # a find: the matchmaker names the other at the household's public address
                self.finding(l)
                l.contact.add_candidate((self.PUB, o.ext[1]), lan_target=o.ext[1])
        return a, b, net

    def spend(self, net, secs, until=None):
        """Steps of 0.25 s; the seconds gone when until() first held, or None."""
        t0, end = self.clock.t, self.clock.t + secs
        while self.clock.t < end:
            self.clock.t += 0.25
            for l in self.all:
                if l.lobby.joined:
                    l.lobby.lan_announce(self.clock())
                l.tick()
                net.drain()
            if until is not None and until():
                return self.clock.t - t0
        return None

    def paths(self, a, b):
        return tuple(l.household.path(l.peers[o.hid]) if self.linked_to(l, o) else None for l, o in ((a, b), (b, a)))

    def said(self, lines, how):
        return [m for m in lines if m.startswith("household link to ") and m.endswith(how)]

    def to_lan(self, net, l):
        return [x for who, x in net.said if who is l and (sb._private(x[0]) or x[0] == l.lobby.lan_addr)]

    def retire(self, *links):
        for l in links:
            self.all.remove(l)
            l.close()

    def restart(self, net, old, name, tag, stun=False):
        """old's helper starts again from its state file. stun: its public address is not known yet."""
        self.retire(old)
        new = self.make_s(name, tag)
        net.restart(old, new)
        if stun:
            new.answer, new.ext, new.finder.stun_host, new.asked = new.ext, None, ("stun", 1), []
            new.lobby.mm_issue = new.asked.append
        return new

    def lan_pair(self, tag, hairpin=True):
        """A household linked over the home network (both set so) and saved that way, then set to Automatic."""
        a, b, net = self.home(hairpin, ("home", "home"), "find", tag)
        self.spend(net, 3.0)
        self.assertEqual(self.paths(a, b), ("lan", "lan"))
        for l in (a, b):
            l.household.choose("auto")
            self.assertTrue(sb._private(l.known.recent[(b if l is a else a).hid]["addr"][0]))
        return a, b, net

    def test_the_wait_is_half_a_candidates_life(self):
        self.assertEqual(sb.HOUSE_PUBLIC_S, sb.CANDIDATE_S / 2)            # the home network has the other half
        self.assertLess(sb.HOUSE_PUBLIC_S, sb.VOUCH_S)

    def test_both_paths_answer_and_the_link_is_the_public_one(self):
        for route, rewrite in (("lobby", False), ("find", False), ("lobby", True), ("find", True)):
            with self.subTest(route=route, rewrite=rewrite):       # rewrite: a router that changes the source port
                got = []

                def go():
                    got.extend(self.home(route=route, tag="%s%d" % (route, rewrite), rewrite=rewrite))
                    self.spend(got[2], 4 * self.N)                           # and later LAN announces do not move it
                lines = self.logged(go)
                a, b, net = got
                self.assertEqual(self.paths(a, b), ("public", "public"))
                self.assertEqual(len(self.said(lines, " over public")), 2, lines)
                self.assertFalse([m for m in lines if " over lan" in m], lines)
                self.retire(a, b)

    def test_a_silent_public_address_gives_the_home_network_after_the_wait(self):
        for route in ("lobby", "find"):
            with self.subTest(route=route):
                got = []

                def go():
                    got.extend(self.home(False, route=route, tag=route))
                    a, b, net = got
                    got.append(self.spend(net, sb.CANDIDATE_S, lambda: self.paths(a, b) == ("lan", "lan")))
                    self.spend(net, 2.0)
                lines = self.logged(go)
                a, b, net, took = got
                self.assertIsNotNone(took, lines)
                self.assertGreaterEqual(took, self.N, lines)               # the public address had its time first
                self.assertLessEqual(took, self.N + 2 * sb.HELLO_S)        # what a router that cannot hairpin costs
                self.assertEqual(len(self.said(lines, self.LATE)), 2, lines)
                self.retire(a, b)

    def test_a_saved_home_address_is_not_used_while_the_public_one_answers(self):
        a, b, net = self.lan_pair("s")
        got = []

        def go():
            a2 = self.restart(net, a, "ALICE", "sa", stun=True)
            del net.said[:]
            self.spend(net, 1.0)
            got.extend((a2, list(a2.asked), self.to_lan(net, a2)))
            a2.ext = a2.answer                                             # STUN answered
            self.spend(net, 3.0)
        lines = self.logged(go)
        a2, asked, early = got
        self.assertEqual((asked, early), (["stun"], []))                   # it asked for its public address first
        self.assertEqual(self.paths(a2, b), ("public", "public"))          # and BOB's link moved with it
        self.assertTrue(any(m.startswith("relinked to recent peer") for m in lines), lines)
        self.assertEqual(len(self.said(lines, " over public")), 2, lines)

    def test_a_restart_of_both_follows_the_same_rule(self):
        for hairpin, path in ((True, "public"), (False, "lan")):
            with self.subTest(hairpin=hairpin):
                a, b, net = self.lan_pair("r%d" % hairpin, hairpin)
                got = []

                def go():
                    a2 = self.restart(net, a, "ALICE", "r%da" % hairpin)
                    b2 = self.restart(net, b, "BOB", "r%db" % hairpin)
                    got.extend((a2, b2, self.spend(net, sb.CANDIDATE_S, lambda: self.paths(a2, b2) == (path, path))))
                    self.spend(net, 2.0)
                lines = self.logged(go)
                a2, b2, took = got
                self.assertIsNotNone(took, lines)
                self.assertTrue(any(m.startswith("relinked to recent peer") for m in lines), lines)
                if hairpin:
                    self.assertLess(took, self.N)
                    self.assertEqual(len(self.said(lines, " over public")), 2, lines)
                else:
                    self.assertGreaterEqual(took, self.N, lines)
                    self.assertLessEqual(took, self.N + 2 * sb.HELLO_S)
                    self.assertEqual(len(self.said(lines, self.LATE)), 2, lines)
                self.assertEqual(self.paths(a2, b2), (path, path))
                self.retire(a2, b2)

    def test_a_restart_with_no_stun_answer_relinks_at_home_after_the_wait(self):
        a, b, net = self.lan_pair("n", hairpin=False)
        a2 = self.restart(net, a, "ALICE", "na", stun=True)
        b2 = self.restart(net, b, "BOB", "nb", stun=True)
        took = self.spend(net, sb.CANDIDATE_S, lambda: self.paths(a2, b2) == ("lan", "lan"))
        self.assertIsNotNone(took)
        self.assertGreaterEqual(took, self.N)
        self.assertLessEqual(took, self.N + 2 * sb.HELLO_S)
        self.assertEqual((a2.asked, b2.asked), (["stun"], ["stun"]))       # asked once, not at every try

    def test_the_lan_announce_waits_for_our_public_port(self):
        a = self.make_s("ALICE", "w")
        a.sent = []
        a._sendto = lambda data, addr: a.sent.append(addr)
        a.finder.stun_host = ("stun", 1)
        a.lobby.joined, a.lobby.lan_n, a.lobby.lan_since, a.lobby.lan_next = True, os.urandom(8), self.clock(), self.clock()
        a.lobby.lan_announce(self.clock())
        self.assertEqual(a.sent, [])                                       # it would name no public port
        self.clock.t += self.N
        a.lobby.lan_announce(self.clock())
        self.assertTrue(a.sent)                                            # no internet: the home network all the same
        b = self.make_s("BOB", "w2")
        b.sent = []
        b._sendto = lambda data, addr: b.sent.append(addr)
        b.ext, b.finder.stun_host = (self.PUB, 20012), ("stun", 1)
        b.lobby.joined, b.lobby.lan_n, b.lobby.lan_since, b.lobby.lan_next = True, os.urandom(8), self.clock(), self.clock()
        b.lobby.lan_announce(self.clock())
        self.assertTrue(b.sent)

    def test_internet_only_never_takes_the_home_network(self):
        for route in ("lobby", "find"):
            with self.subTest(route=route):
                a, b, net = self.home(False, ("internet", "internet"), route, "i" + route)
                self.spend(net, 2 * sb.CANDIDATE_S)
                self.assertEqual(self.paths(a, b), (None, None))
                self.assertEqual(self.to_lan(net, a) + self.to_lan(net, b), [])
                self.retire(a, b)

    def test_home_network_only_never_takes_the_public_address_and_does_not_wait(self):
        for route in ("lobby", "find"):
            with self.subTest(route=route):
                a, b, net = self.home(True, ("home", "home"), route, "h" + route)
                took = self.spend(net, 3.0, lambda: self.paths(a, b) == ("lan", "lan"))
                self.assertIsNotNone(took)
                self.assertLessEqual(took, 2 * sb.HELLO_S)
                self.spend(net, 2 * self.N)
                self.assertEqual(self.paths(a, b), ("lan", "lan"))
                self.assertEqual([x for who, x in net.said if x[0] == self.PUB], [])
                self.retire(a, b)

    def lan_hello(self, flags, pub, ext_port):
        head = struct.pack(">BBHH", sb.VERSION, flags, 0, ext_port) + os.urandom(8) + sb.NO_NONCE + pub
        return sb.DGRAM + bytes([sb.D_HELLO]) + os.urandom(8) + head + bytes(sb.HELLO_MAC)

    def test_strikes_fall_after_the_wait_and_a_struck_address_is_not_held(self):
        a = self.make_s("ALICE", "k")
        a.ext, a.lobby.joined, a.lobby.lan_n, a.sent = (self.PUB, 20011), True, os.urandom(8), []
        a._sendto = lambda data, addr: a.sent.append(addr)
        evil = ("192.168.1.30", 20011)
        self.finding(a)
        a.contact.cands.append(sb.Candidate((self.PUB, 40001), self.clock(), lan_target=40001))
        for _ in range(sb.STRIKES_MAX):                                    # bad keys answering for our candidate
            a._datagram(self.lan_hello(sb.HELLO_FIRST, (1).to_bytes(sb.DH_LEN, "big"), 40001), evil)
        self.assertEqual((len(a.household.tries), a.strangers.blocked(evil, self.clock())), (sb.STRIKES_MAX, False))
        self.clock.t += self.N
        a.household.tick(self.clock())
        self.assertTrue(a.strangers.blocked(evil, self.clock()))                    # judged as ever, 5 s later
        a.household.tries.clear()
        del a.contact.cands[:], a.sent[:]
        pub = pow(2, 99991, sb.DH_P).to_bytes(sb.DH_LEN, "big")
        a._datagram(self.lan_hello(sb.HELLO_FIRST | sb.HELLO_LAN, pub, 20012), evil)   # its announce, struck out
        a.household.tick(self.clock())
        self.assertEqual((a.household.tries, a.contact.cands, a.sent), ({}, [], []))

    # -- a router that cannot hairpin is remembered: the wait is paid once a day, not at every link (#15) --

    DAY = getattr(sb, "HOUSE_RETRY_S", 86400.0)
    INSIDE = " over lan: the public address did not answer from inside this house (tried again after %s)"

    def record(self, l):
        with open(l.known.file) as f:
            return json.load(f).get("house_lan")

    def later(self, secs, *links):
        """The wall clock of links is secs ahead."""
        for l in links:
            l.wall = lambda: time.time() + secs

    def again(self, a, b, route="find"):
        """Both forget the other and meet anew."""
        for l, o in ((a, b), (b, a)):
            l.peers.clear(), l.known.recent.clear(), l.contact.hs.clear(), l.household.tries.clear()
            del l.contact.cands[:]
            if route == "find":
                self.finding(l)
                l.contact.add_candidate((self.PUB, o.ext[1]), lan_target=o.ext[1])

    def silent_pair(self, tag):
        """A household whose router cannot hairpin, linked over the home network after the wait."""
        a, b, net = self.home(False, route="find", tag=tag)
        took = self.spend(net, sb.CANDIDATE_S, lambda: self.paths(a, b) == ("lan", "lan"))
        self.assertGreaterEqual(took, self.N)
        return a, b, net

    def test_the_first_link_pays_the_wait_and_remembers_it_and_the_next_does_not(self):
        a, b, net = self.silent_pair("m")
        for l in (a, b):
            r = self.record(l)
            self.assertEqual((r and r["ip"], r and abs(r["t"] - time.time()) < 60), (self.PUB, True))
        got = []

        def go():
            self.again(a, b)
            got.append(self.spend(net, sb.CANDIDATE_S, lambda: self.paths(a, b) == ("lan", "lan")))
            self.spend(net, 2.0)
        lines = self.logged(go)
        self.assertLessEqual(got[0], 2 * sb.HELLO_S, lines)
        self.assertEqual(len(self.said(lines, self.INSIDE % "24 h")), 2, lines)

    def test_a_restart_remembers_it(self):
        for stun in (False, True):                                         # True: our public address not known yet
            with self.subTest(stun=stun):
                a, b, net = self.silent_pair("t%d" % stun)
                got = []

                def go():
                    a2 = self.restart(net, a, "ALICE", "t%da" % stun, stun)
                    b2 = self.restart(net, b, "BOB", "t%db" % stun, stun)
                    got.extend((a2, b2))
                    got.append(self.spend(net, sb.CANDIDATE_S, lambda: self.paths(a2, b2) == ("lan", "lan")))
                    self.spend(net, 2.0)
                lines = self.logged(go)
                a2, b2, took = got
                self.assertLessEqual(took, 2 * sb.HELLO_S, lines)
                if stun:
                    self.assertEqual((a2.asked, b2.asked), ([], []))       # nothing waits for it
                else:
                    self.assertEqual(len(self.said(lines, self.INSIDE % "24 h")), 2, lines)
                self.assertEqual((self.record(a2)["ip"], self.record(b2)["ip"]), (self.PUB, self.PUB))
                self.retire(a2, b2)

    def test_after_a_day_the_public_address_is_tried_again(self):
        for hairpin in (False, True):                                      # True: the router was changed meanwhile
            with self.subTest(hairpin=hairpin):
                a, b, net = self.silent_pair("d%d" % hairpin)
                was = self.record(a)["t"]
                self.later(self.DAY - 90, a, b)
                got = []

                def soon():
                    self.again(a, b)
                    got.append(self.spend(net, sb.CANDIDATE_S, lambda: self.paths(a, b) == ("lan", "lan")))
                    self.spend(net, 2.0)
                lines = self.logged(soon)
                self.assertLessEqual(got[0], 2 * sb.HELLO_S, lines)        # not yet
                self.assertEqual(len(self.said(lines, self.INSIDE % "1 min")), 2, lines)
                self.assertEqual(self.record(a)["t"], was)
                self.later(self.DAY + 1, a, b)
                net.hairpin = hairpin
                path = "public" if hairpin else "lan"
                self.again(a, b)
                took = self.spend(net, sb.CANDIDATE_S, lambda: self.paths(a, b) == (path, path))
                self.assertIsNotNone(took)
                if hairpin:
                    self.assertLess(took, self.N)
                    self.assertEqual((self.record(a), self.record(b)), (None, None))     # it answers: forgotten
                else:
                    self.assertGreaterEqual(took, self.N)                  # tried again, and remembered anew
                    self.assertGreater(self.record(a)["t"], was + self.DAY)
                self.retire(a, b)

    def with_record(self, tag, value, mode="auto"):
        """A helper started from a state file that holds value as the remembered failure."""
        a = self.make_s("ALICE", tag)
        a.household.choose(mode)
        a.known.save()
        with open(a.known.file) as f:
            d = json.load(f)
        d["house_lan"] = value
        with open(a.known.file, "w") as f:
            json.dump(d, f)
        self.retire(a)
        was = a.hid
        a = self.make_s("ALICE", tag)
        self.assertEqual(a.hid, was)                                       # the rest of the file is read all the same
        a.ext, a.sent = (self.PUB, 20011), []
        a._sendto = lambda data, addr: a.sent.append(addr)
        return a

    def test_a_changed_public_address_forgets_it_at_once(self):
        a = self.with_record("c", {"ip": self.PUB, "t": time.time()})
        self.assertFalse(a.household.first(self.clock()))
        a.ext = ("11.0.0.99", 20011)
        lines = self.logged(lambda: self.assertTrue(a.household.first(self.clock())))
        self.assertTrue(any("public address changed" in m for m in lines), lines)
        self.assertIsNone(self.record(a))

    def test_a_record_that_makes_no_sense_is_none(self):
        future = {"ip": self.PUB, "t": time.time() + 2 * self.DAY}         # a clock that went back
        for i, value in enumerate(("x", [self.PUB, 1], {"ip": 7, "t": 1.0}, {"ip": self.PUB, "t": "x"},
                                   {"ip": self.PUB}, future)):
            a = self.with_record("z%d" % i, value)
            self.assertTrue(a.household.first(self.clock()), value)

    def test_home_network_only_does_not_name_the_record(self):
        a = self.with_record("ho", {"ip": self.PUB, "t": time.time()}, "home")
        p = sb.Peer(1, os.urandom(8), ("192.168.1.11", 20012), self.clock(), os.urandom(sb.TOKEN_LEN))
        self.assertTrue(a.household.line(p).endswith(" over lan"))
        a.household.choose("auto")
        self.assertTrue(a.household.line(p).endswith(self.INSIDE % "24 h"))

    def test_internet_only_ignores_the_record_and_keeps_it(self):
        a = self.with_record("io", {"ip": self.PUB, "t": time.time()}, "internet")
        a.contact.cands = [sb.Candidate((self.PUB, 20012), self.clock(), 20012)]
        a.known.recent[os.urandom(8)] = {"addr": ("192.168.1.11", 20012), "name": "R", "seen": a.wall(),
                                   "token": os.urandom(sb.TOKEN_LEN), "played": True}
        for _ in range(4):
            self.clock.t += 0.5
            a.tick()
        self.assertEqual(set(a.sent), {(self.PUB, 20012)})
        a.known.save()
        self.assertEqual(self.record(a)["ip"], self.PUB)

    def test_a_working_hairpin_records_nothing(self):
        a, b, net = self.home(route="find", tag="w")
        self.spend(net, 3.0)
        self.assertEqual(self.paths(a, b), ("public", "public"))
        for l in (a, b):
            with open(l.known.file) as f:
                self.assertEqual(sorted(json.load(f)), ["id", "peers"])    # Automatic: the file as it always was

    # -- what the mutations of the first tests needed --

    def test_nothing_goes_to_the_home_network_before_the_wait(self):
        a = self.make_s("ALICE", "q")
        a.ext, a.sent = (self.PUB, 20011), []
        a._sendto = lambda data, addr: a.sent.append(addr)
        hair = (self.PUB, 20012)
        a.contact.cands = [sb.Candidate(hair, self.clock(), 20012)]
        a.intros.vouched.append(sb.Vouch(os.urandom(sb.TOKEN_LEN), hair, "V", os.urandom(8), self.clock()))
        end = self.clock.t + self.N - 0.5
        while self.clock.t < end:
            self.clock.t += 0.5
            a.tick()
        self.assertEqual(set(a.sent), {hair})
        del a.sent[:]
        a.contact.cands[0].n, a.intros.vouched[0].n = b"C" * 8, b"V" * 8
        got = []
        a.contact.hello = lambda addr, n, *args, **kw: got.append((addr[0], n))
        self.clock.t += 1.0
        a.tick()
        self.assertEqual({n for ip, n in got if ip == a.lobby.lan_addr}, {b"C" * 8, b"V" * 8})     # both, once it is over

    def test_a_link_on_the_home_network_is_rekeyed_there_at_once(self):
        a, b, net = self.lan_pair("y")                                     # Automatic now, and nothing on record
        self.assertEqual((self.record(a), self.record(b)), (None, None))
        was = a.peers[b.hid].sess
        h = b.contact.hs[a.hid]
        b.contact.hello(net.lan[a], h.n, key=h.key)
        net.drain()
        self.assertNotEqual(a.peers[b.hid].sess, was)                      # the link's own address is never held
        self.assertEqual(self.paths(a, b), ("lan", "lan"))

    def test_a_late_joiner_hears_our_announce_at_once(self):
        got = []

        def go():
            a, b, net = self.home(route="lobby", tag="j")
            a.lobby.lan_next = self.clock() + sb.LAN_SLOW_S                      # long in the lobby: its announces are rare
            got.extend((a, b, self.spend(net, sb.CANDIDATE_S, lambda: self.paths(a, b) == ("public", "public"))))
        self.logged(go)
        self.assertIsNotNone(got[2])
        self.assertLess(got[2], self.N)

    def test_a_player_in_another_house_is_reached_at_once(self):
        a = self.make_s("ALICE", "o")
        a.ext, a.sent = (self.PUB, 20011), []
        a._sendto = lambda data, addr: a.sent.append(addr)
        there = ("12.0.0.77", 20011)
        a.known.recent[os.urandom(8)] = {"addr": there, "name": "R", "seen": a.wall(), "token": os.urandom(sb.TOKEN_LEN),
                                   "played": True}
        a.contact.cands = [sb.Candidate(self.OUT, self.clock())]
        a.tick()
        self.assertEqual(set(a.sent), {self.OUT, there})
        pub = pow(2, 99991, sb.DH_P).to_bytes(sb.DH_LEN, "big")
        del a.sent[:]
        a._datagram(FirstContactGuard.lan_target_first(self, pub, ext_port=20011), self.OUT)
        self.assertEqual(a.sent, [self.OUT])                               # its first HELLO is answered at once


class IntroducedAtHome(Security):
    """Two helpers of one home who hear of each other twice at once: a member introduces them, and their LAN announces
    are first contacts. Whatever arrives first, both end on one key (#15 8137207616)."""

    PUB, X = HouseSetting.PUB, b"\x31" * sb.TOKEN_LEN
    home, retire, linked_to = HouseAuto.home, HouseAuto.retire, PortRewrite.linked_to

    def pair(self, tag, mode="home", swap=False, way=lambda: 0.003):
        """way(): how long a datagram is under way."""
        a, b, net = self.home(True, (mode, mode), tag=tag)
        a.hid, b.hid = sorted((a.hid, b.hid), reverse=swap)
        self.wire, count = [], itertools.count()

        def send(l, data, addr):
            net.q = []
            net.send(l, data, addr)
            for x in net.q:
                self.wire.append((self.clock.t + way(), next(count), x))
        for l in (a, b):
            l._sendto = lambda data, addr, l=l: send(l, data, addr)
            l.lobby.lan_next = 1e18
        return a, b

    def introduce(self, l, o, token=X):
        if not self.linked_to(l, o):
            l.intros.vouched.append(sb.Vouch(token, o.ext, "X", b"\x55" * 8, self.clock()))

    def pass_on(self):
        for x in sorted(x for x in self.wire if x[0] <= self.clock.t):
            self.wire.remove(x)
            to, data, src = x[2]
            to._datagram(data, src)

    def turn(self, *links, dt=0.004):
        self.clock.t += dt
        self.pass_on()
        for l in links:
            l.lobby.lan_announce(self.clock())
            l.tick()

    def one_key(self, a, b):
        p, q = a.peers.get(b.hid), b.peers.get(a.hid)
        return p is not None and q is not None and p.sess is not None and p.sess == q.sess

    def test_an_announce_between_an_introductions_answer_and_its_confirmation(self):
        for swap in (False, True):
            for who in (0, 1):                      # whose announce it is: A's, who began the introduction's, or B's
                a, b = self.pair("r%d%d" % (swap, who), swap=swap)
                self.introduce(b, a)
                self.introduce(a, b)
                b.intros.vouched[0].next_hello = 1e18      # A's HELLO alone
                a.tick()
                self.turn()                         # B answers
                self.assertIsNotNone(b.contact.hs[a.hid].vouch)
                l = (a, b)[who]
                l.lobby.lan_next = self.clock()
                l.lobby.lan_announce(self.clock())
                for _ in range(200):
                    self.turn(a, b)
                self.assertTrue(self.one_key(a, b), (swap, who))
                self.retire(a, b)

    def test_any_order_and_delay_ends_on_one_key_at_once(self):
        rnd = random.Random(5)
        for mode, most in (("home", 1.0), ("auto", sb.HS_KEEP_S + 1.0)):
            for k in range(150):
                a, b = self.pair("%s%d" % (mode, k), mode, rnd.random() < 0.5, lambda: rnd.uniform(0.0003, 0.012))
                t0 = self.clock()
                a.lobby.lan_next, b.lobby.lan_next = t0 + rnd.uniform(0, 0.06), t0 + rnd.uniform(0, 0.06)
                todo = sorted((t0 + at + rnd.uniform(0, 0.03), i, bytes([n + 1]) * sb.TOKEN_LEN)
                              for n in range(k % 3 + 1) for at in (rnd.uniform(0, 0.05),) for i in (0, 1))
                while self.clock() < t0 + most and not self.one_key(a, b):
                    while todo and todo[0][0] <= self.clock():
                        _, i, token = todo.pop(0)
                        self.introduce((a, b)[i], (b, a)[i], token)
                    self.turn(a, b)
                self.assertTrue(self.one_key(a, b), (mode, k))
                self.retire(a, b)

    def claim(self, l, hid, token):
        """Who was introduced to l says it is hid."""
        head = struct.pack(">BBHH", sb.VERSION, 0, 0, 0) + os.urandom(8) + sb.NO_NONCE
        l._datagram(sb.DGRAM + bytes([sb.D_HELLO]) + hid + head + sb._mac(token, b"hello", hid, head)[:sb.HELLO_MAC],
                    FirstContactGuard.EVIL2)

    def test_an_introduced_helper_that_takes_anothers_id_keeps_it_out_for_a_moment_only(self):
        for swap in (False, True):
            a, b = self.pair("c%d" % swap, swap=swap)
            b.intros.vouched.append(sb.Vouch(self.X, FirstContactGuard.EVIL2, "E", b"\x55" * 8, self.clock()))
            self.claim(b, a.hid, self.X)
            self.assertIsNotNone(b.contact.hs[a.hid].vouch)
            end = self.clock() + sb.HS_KEEP_S + 0.5
            while self.clock() < end:
                self.claim(b, a.hid, self.X)
                self.turn(a, b, dt=0.05)
            a.lobby.lan_next = self.clock()
            for _ in range(40):                     # it goes on all through A's first contact
                self.turn(a, b)
                self.claim(b, a.hid, self.X)
            self.assertTrue(self.one_key(a, b), swap)
            self.retire(a, b)

    def test_a_first_contacts_confirmation_links_though_an_introduction_replaced_it(self):
        a, b = self.pair("f")
        a, b = sorted((a, b), key=lambda l: l.hid)
        a.lobby.lan_next = self.clock()
        a.lobby.lan_announce(self.clock())
        self.clock.t += 0.004
        self.pass_on()                              # B answers
        b.intros.vouched = [sb.Vouch(self.X, a.ext, "A", b"\x55" * 8, self.clock())]
        self.claim(b, a.hid, self.X)
        self.assertIsNotNone(b.contact.hs[a.hid].vouch)
        self.wire = [x for x in self.wire if x[2][0] is a and x[2][1][5:13] == b.hid][:1]
        for _ in range(2):                          # B's answer, A's confirmation
            self.clock.t += 0.004
            self.pass_on()
        self.assertTrue(self.one_key(a, b))
        self.assertTrue(b.peers[a.hid].found)       # a first contact still: it introduces A to the others

    def test_going_back_to_a_first_contact_agrees_on_no_new_key(self):
        a, b = self.pair("d")
        a, b = sorted((a, b), key=lambda l: l.hid)
        calls = FirstContactGuard.dh_counter(self, b)
        for _ in range(8):                          # B, the higher id, follows each
            a.lobby.lan_next = self.clock()
            a.lobby.lan_announce(self.clock())
            self.clock.t += 0.004
            self.pass_on()
            self.assertIsNotNone(b.contact.hs[a.hid].pub)
            self.wire = []
            b.intros.vouched = [sb.Vouch(self.X, a.ext, "A", b"\x55" * 8, self.clock())]
            self.claim(b, a.hid, self.X)
            self.assertIsNotNone(b.contact.hs[a.hid].vouch)
        self.assertEqual(len(calls), 1)


class Wire(unittest.TestCase):
    def test_stun_xor_and_plain(self):
        tx = b"123456789012"
        port, ip = 40001 ^ 0x2112, bytes(a ^ b for a, b in zip(socket.inet_aton("203.0.113.7"), b"\x21\x12\xa4\x42"))
        attr = struct.pack(">HHBBH", 0x0020, 8, 0, 1, port) + ip
        msg = struct.pack(">HHI", 0x0101, len(attr), sb.STUN_MAGIC) + tx + attr
        self.assertEqual(sb.stun_parse(msg), (tx, ("203.0.113.7", 40001)))
        attr = struct.pack(">HHBBH", 0x0001, 8, 0, 1, 1234) + socket.inet_aton("1.2.3.4")
        msg = struct.pack(">HHI", 0x0101, len(attr), sb.STUN_MAGIC) + tx + attr
        self.assertEqual(sb.stun_parse(msg), (tx, ("1.2.3.4", 1234)))
        self.assertIsNone(sb.stun_parse(msg[:4] + b"\0\0\0\0" + msg[8:]))
        self.assertIsNone(sb.stun_parse(b"SBL1" + bytes(30)))
        self.assertEqual(sb.stun_request(tx)[:8], struct.pack(">HHI", 1, 0, sb.STUN_MAGIC))

    def test_addresses(self):
        self.assertEqual(sb.parse_address("#10*0*0*22#"), ("10.0.0.22", sb.DEFAULT_UDP_PORT))
        self.assertEqual(sb.parse_address("10.0.0.60:20012"), ("10.0.0.60", 20012))
        for bad in ("", "10.0.0", "1.2.3.400", "a.b.c.d", "1.2.3.4:0", "1.2.3.4:x"):
            self.assertIsNone(sb.parse_address(bad), bad)
        self.assertEqual((sb.ip12("10.0.0.22"), sb.ip_from12("010000000022")), ("010000000022", "10.0.0.22"))


class Control(unittest.TestCase):
    """The Saturn's view of the links: POLL, FIND, DROP, TITLE?."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.clock = Clock()
        self.la = sb.Links(port=0, host="127.0.0.1", clock=self.clock, broadcast_ports=())
        self.lb = sb.Links(port=0, host="127.0.0.1", clock=self.clock, broadcast_ports=())
        with open(os.path.join(self.dir, "b.txt"), "w") as f:
            f.write("BOB\n")
        self.ha = sb.Helper(os.path.join(self.dir, "a.txt"), self.la)
        self.hb = sb.Helper(os.path.join(self.dir, "b.txt"), self.lb)
        self.ca, self.cb = self.ha.new_call(), self.hb.new_call()

    def tearDown(self):
        self.la.close()
        self.lb.close()
        shutil.rmtree(self.dir)

    def ask(self, h, call, t, body=b"", seq=1):
        r = h.handle(call, t, seq, body)
        return sb.Decoder().feed(r)[0] if r else None

    def hello(self, h, call, game, title):
        body = bytes([1]) + struct.pack(">II", 3, game) + bytes([len(title)]) + title
        return self.ask(h, call, sb.T_HELLO, body)

    def pump(self):
        for _ in range(6):
            time.sleep(0.01)
            for l in (self.la, self.lb):
                l.on_readable(l.udp)
                l.tick()

    def test_find_poll_title_drop(self):
        t, _, body = self.hello(self.ha, self.ca, GAME_A, b"DIE HARD")
        self.assertEqual(struct.unpack(">I", body[1:5])[0], sb.CAPS & ~(sb.CAP_ROOM_STATUS | sb.CAP_DISC_REPORT | sb.CAP_PLAYER_GAMES))
        self.hello(self.hb, self.cb, GAME_B, b"LAST BRONX")
        self.assertEqual(self.ask(self.ha, self.ca, sb.T_SET_NAME, b"\x05ALICE")[0], sb.T_OK)
        addr = ("127.0.0.1:%d" % self.lb.port).encode()
        self.assertEqual(self.ask(self.ha, self.ca, sb.T_FIND, b"\0\0\x03" + bytes([len(addr)]) + addr)[0], sb.T_OK)
        self.assertEqual(self.ask(self.ha, self.ca, sb.T_POLL)[2][0] & sb.F_FINDING, sb.F_FINDING)
        addr = ("127.0.0.1:%d" % self.la.port).encode()
        self.ask(self.hb, self.cb, sb.T_FIND, b"\0\0\x03" + bytes([len(addr)]) + addr)
        self.pump()
        t, s, st = self.ask(self.ha, self.ca, sb.T_POLL, seq=9)
        self.assertEqual((t, s, st[0], st[1]), (sb.T_STATE, 9, sb.F_FIND_FOUND, 1))
        idx, where, game = st[2], st[3], struct.unpack(">I", st[4:8])[0]
        self.assertEqual((where, game, st[10:22]), (sb.W_SWITCHBOARD, GAME_B, b"BOB" + bytes(9)))
        self.assertEqual(self.ask(self.hb, self.cb, sb.T_POLL)[2][10:15], b"ALICE")
        t, _, tb = self.ask(self.ha, self.ca, sb.T_TITLE_Q, struct.pack(">I", GAME_B))
        self.assertEqual((t, tb), (sb.T_TITLE, struct.pack(">I", GAME_B) + b"\x0aLAST BRONX"))
        self.assertEqual(self.ask(self.ha, self.ca, sb.T_TITLE_Q, b"\0\0\0\1")[2], b"\0\0\0\1\0")
        self.assertEqual(self.ask(self.ha, self.ca, sb.T_DROP, bytes([idx + 1]))[2][0], sb.E_NO_PEER)
        self.assertEqual(self.ask(self.ha, self.ca, sb.T_DROP, bytes([idx]))[0], sb.T_OK)
        self.pump()
        self.assertEqual(self.ask(self.ha, self.ca, sb.T_POLL)[2][1], 0)
        self.assertEqual(self.ask(self.hb, self.cb, sb.T_POLL)[2][3], sb.W_GONE)

    def test_find_body_checked(self):
        self.hello(self.ha, self.ca, GAME_A, b"X")
        for bad in (b"", b"\0\0", b"7a\x01", b"79\x04", b"\0\0\x03", b"\0\0\x03\x04abcd", b"\0\0\x03\x09999.1.1.1"):
            self.assertEqual(self.ask(self.ha, self.ca, sb.T_FIND, bad)[2][0], sb.E_BAD_BODY, bad)
        self.assertEqual(self.ask(self.ha, self.ca, sb.T_DROP)[2][0], sb.E_BAD_BODY)
        self.assertEqual(self.ask(self.ha, self.ca, sb.T_CANCEL_FIND)[0], sb.T_OK)

    def test_requests_before_hello(self):
        for t in (sb.T_FIND, sb.T_DROP, sb.T_CANCEL_FIND, sb.T_TITLE_Q):
            self.assertEqual(self.ask(self.ha, self.ca, t, b"\0\0\x01")[2][0], sb.E_NEED_HELLO)

    def test_call_end_means_away(self):
        self.hello(self.ha, self.ca, GAME_A, b"X")
        self.assertEqual(self.la.local["where"], sb.W_SWITCHBOARD)
        self.ha.call_ended(self.ca)
        self.assertEqual(self.la.local["where"], sb.W_AWAY)

    def test_no_links_refuses_peer_requests(self):
        h = sb.Helper(os.path.join(self.dir, "c.txt"))
        c = h.new_call()
        self.hello(h, c, GAME_A, b"X")
        self.assertEqual(self.ask(h, c, sb.T_FIND, b"\0\0\x01")[2][0], sb.E_NO_LINKS)
        self.assertEqual(self.ask(h, c, sb.T_POLL)[2], b"\0\0")


if __name__ == "__main__":
    unittest.main()
