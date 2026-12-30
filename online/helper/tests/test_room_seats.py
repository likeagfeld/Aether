#!/usr/bin/env python3
"""CAP_ROOM_SEATS: to a Saturn that says it, a ROOMS row carries the room's game's own seats and how many are taken, and
a refused GAME the peer idx of who lacks it. Every other client's replies stay those of the helper before it
(older_rooms_bytes.txt, written by running this file's OlderClients against that helper with OLDER_ROOMS_RECORD=FILE).
Simulated internet (test_rooms).  /usr/bin/python3 -m unittest -v test_room_seats"""

import os
import struct
import unittest
from unittest import mock

import test_lobby
import test_lobby_people
import test_rooms
import test_room_versions

sb = test_rooms.sb
SEATS = 0x800000            # written out: a changed CAP_ROOM_SEATS fails here
BM, DH, WH4 = test_rooms.BM, test_rooms.DH, test_rooms.WH4
DAY, NEXT, TWELVE = 0x3E91E365, 0x7E57A001, 0x7E57A00C
GAMES = {DH: "DIE HARD ARCADE", BM: "SATURN BOMBERMAN", WH4: "WINTER HEAT", DAY: "DAYTONA USA CE",
         TWELVE: "TWELVE AT ONCE"}
MENU = 0x8435F              # Aether's menu (onglue.h OM_GLUE_CAPS)
LITE = test_lobby_people.LITE
CLIENTS = ((5, 0x35F, 0, b"AETHER"), (6, MENU, 0, b"AETHER"), (6, LITE, BM, b"SATURN BOMBERMAN"),
           (6, 0xFFFFFFFF & ~(SEATS | sb.CAP_LINKS | sb.CAP_LOADS_DISCS), 0, b"SATURN ONLINE"))
BYTES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "older_rooms_bytes.txt")


def rows(body):
    """A ROOMS page's rows: (host name, game, seats, taken, members)."""
    out, off = [], 4
    for _ in range(body[3]):
        _, _, game, seats, taken, members, _, k = struct.unpack(">BBIBBBBB", body[off:off + 11])
        off += 11 + k
        out.append((bytes(body[off + 1:off + 1 + body[off]]).decode(), game, seats, taken, members))
        off += 1 + body[off]
    return out


class Seats(test_lobby_people.People):
    """Test helpers."""

    def setUp(self):
        super().setUp()
        p = mock.patch.object(sb, "ROOM_GAMES", sb.ROOM_GAMES + (("TWELVE AT ONCE", 12, sb.K_LOCKSTEP, 2, 6),))
        p.start()
        self.addCleanup(p.stop)

    def request(self, h, call, t, body, seq=None):
        self.seq = getattr(self, "seq", 0) + 1 if seq is None else seq
        got = sb.Decoder().feed(h.handle(call, t, self.seq & 0xFF, body))
        self.assertEqual(len(got), 1)
        return got[0][0], bytes(got[0][2])

    def rooms(self, h, call):
        """Every page's body."""
        out, start = [], 0
        while True:
            t, body = self.request(h, call, sb.T_ROOMS_Q, bytes([start]))
            self.assertEqual((t, body[2]), (sb.T_ROOMS, start))
            out.append(body)
            start += body[3]
            if start >= body[1]:
                return out
            self.assertTrue(body[3])

    def listed(self, h, call):
        return {r[0]: r[1:] for b in self.rooms(h, call) for r in rows(b)}

    def do(self, h, call, op, a=0, b=0, **kw):
        return self.request(h, call, sb.T_ROOM_DO, struct.pack(">BBI", op, a, b), **kw)

    def hosts(self, l, game, private=False):
        l.rooms.create(private=private)
        if game:
            self.assertEqual(l.rooms.set_game(game), (0, 0), l.name)

    def joined(self, a, *ls, **kw):
        for l in ls:
            l.rooms.join(self.room_of(l, a).rid, **kw)
            self.until(lambda: l.hid in a.rooms.room().members, 5, "joined")

    def town(self):
        """The viewer in the lobby with a room of each kind."""
        ls = self.group("VIEWER", "NOTHING-YET", "TWO-SEATS", "FOUR-SEATS", "TEN-SEATS", "TWELVE-SEATS", "PLAYING-TWO",
                        "GUEST-ONE", "GUEST-TWO", games=GAMES)
        v, none, two, four, ten, twelve, play, g1, g2 = ls
        self.hosts(none, 0)
        self.hosts(two, DAY)
        self.hosts(four, WH4, private=True)
        self.hosts(ten, BM)
        self.hosts(twelve, TWELVE)
        self.hosts(play, DH)
        self.advance(2.5)
        self.joined(play, g1)
        self.joined(ten, g2)
        r = play.rooms.room()
        r.phase, r.playing = sb.PH_PLAYING, True
        with mock.patch.object(play.rooms.upkeep, "tick", lambda *a: None):    # no console plays: its room is not to notice
            play.rooms.changed(r, "it plays")
            self.advance(1.0)
        return ls


for _n in [n for n in dir(Seats) if n.startswith("test_")]:
    setattr(Seats, _n, None)


class OlderClients(Seats):
    def make(self, name, **kw):
        return super().make(name, hid=len(self.all) + 1, **kw)          # the peers' order, so their idx

    def fresh(self):
        for l in self.all:
            l.close()
        self.setUp()

    def bytes_of(self, ver, caps, game, title):
        out = []

        def snap(what, *bodies):
            out.extend("%d %08X %s %s" % (ver, caps, what, b.hex()) for b in bodies)
        self.fresh()
        a, _ = self.group("A", "B")
        a.line.ms = 0                   # it never says how long its line takes (linkrtt.h): no number anywhere
        snap("ROOMS, none", *self.rooms(*self.menu(a, ver=ver, caps=caps, game=game, title=title)))
        self.fresh()
        ls = self.town()
        v, guest = ls[0], ls[-1]
        v.line.ms = 0
        h, call = self.menu(v, ver=ver, caps=caps, game=game, title=title, games=GAMES)
        snap("ROOMS", *self.rooms(h, call))
        snap("STATE", v.view.state_body(True, 0, ver, 0))
        test_rooms.lists(guest, {BM: GAMES[BM]})
        guest._info_all()
        self.assertEqual(guest.rooms.leave(), (0, 0))
        snap("CREATE", self.do(h, call, sb.RO_CREATE)[1])
        self.advance(2.5)
        self.joined(v, guest)
        for p in v.peers.values():
            p.games_asked = 0
        self.advance(sb.GAMES_ASK_S + 2)
        for g in (DH, BM):
            t, body = self.do(h, call, sb.RO_GAME, 0, g)
            snap("GAME %08X %02X" % (g, t), body)
        snap("ROOMS with ours", *self.rooms(h, call))
        snap("ROOM", self.request(h, call, sb.T_ROOM_Q, b"\0")[1])
        return out

    def test_an_older_client_reads_the_bytes_it_always_did(self):
        got = []
        for client in CLIENTS:
            got += self.bytes_of(*client)
        record = os.environ.get("OLDER_ROOMS_RECORD")
        if record:
            with open(record, "w") as f:
                f.write("\n".join(got) + "\n")
        with open(BYTES) as f:
            want = f.read().split("\n")[:-1]
        self.assertEqual(len(got), len(want))
        for g, w in zip(got, want):
            self.assertEqual(g, w)


class Welcome(Seats):
    def caps(self, l, caps, ver=6):
        pf = os.path.join(self.dir, "x.txt")
        h = sb.Helper(pf, links=l, shelf=sb.GameShelf(folders=[]), clock=self.clock)
        t, body = self.request(h, h.new_call(), sb.T_HELLO, bytes([ver]) + struct.pack(">II", caps, 0) + b"\0")
        self.assertEqual(t, sb.T_WELCOME)
        return struct.unpack(">I", body[1:5])[0]

    def test_the_bit_is_answered_only_to_a_client_that_says_it_and_each_hello_decides(self):
        a, = self.group("A")
        self.assertEqual(self.caps(a, MENU | SEATS), self.caps(a, MENU) | SEATS)
        self.assertFalse(self.caps(a, MENU) & SEATS)
        self.assertFalse(self.caps(a, 0xFFFFFFFF & ~SEATS) & SEATS)
        self.assertFalse(a.seats_client)
        self.assertFalse(self.caps(None, MENU | SEATS) & SEATS)         # no links: no rooms


class Rows(Seats):
    WANT = {"NOTHING-YET": (0, 0, 0, 1), "TWO-SEATS": (DAY, 2, 1, 1), "TEN-SEATS": (BM, 10, 2, 2),
            "TWELVE-SEATS": (TWELVE, 12, 1, 1)}

    def test_every_rooms_own_seats_and_nothing_else_moves(self):
        v = self.town()[0]
        new = self.rooms(*self.menu(v, caps=MENU | SEATS, games=GAMES))
        got = {r[0]: r[1:] for b in new for r in rows(b)}
        self.assertEqual({k: got[k] for k in self.WANT}, self.WANT)
        self.assertEqual(got["FOUR-SEATS"], (WH4, 4, 1, 1))
        self.assertEqual(got["PLAYING-TWO"], (DH, 0, 0, 2))             # a build of it no table here has: not known
        old = self.rooms(*self.menu(v, caps=MENU, games=GAMES))
        self.assertGreater(len(old), 1)                                 # more than a page
        self.assertEqual([len(b) for b in new], [len(b) for b in old])
        for n, o in zip(new, old):
            n, off = bytearray(n), 4
            for _ in range(n[3]):
                self.assertEqual(o[off + 6], sb.ROOM_SEATS_MAX)
                n[off + 6:off + 8] = o[off + 6:off + 8]
                off += 11 + n[off + 10]
                off += 1 + n[off]
            self.assertEqual(bytes(n[1:]), o[1:])

    def test_no_rooms(self):
        a, _ = self.group("A", "B")
        self.assertEqual([b[1:] for b in self.rooms(*self.menu(a, caps=MENU | SEATS))], [b"\0\0\0"])

    def test_a_player_past_the_games_seats_takes_none_and_the_gen_moves_with_the_count(self):
        a, b, c, d = self.group("A", "B", "C", "D", games=GAMES)
        self.hosts(a, DAY)
        self.advance(2.5)
        h, call = self.menu(d, caps=MENU | SEATS, games=GAMES)
        gens, want = [], ((1, 1), (2, 2), (2, 3))
        for l, (taken, members) in zip((None, b, c), want):
            if l:
                self.joined(a, l)
            self.advance(1.0)
            self.assertEqual(self.listed(h, call), {"A": (DAY, 2, taken, members)})
            gens.append(self.rooms(h, call)[0][0])
        self.assertEqual(len(set(gens)), 3)
        self.assertEqual(a.rooms.set_game(WH4), (0, 0))
        self.advance(1.0)
        self.assertEqual(self.listed(h, call), {"A": (WH4, 4, 3, 3)})
        self.assertEqual(a.rooms.set_game(0), (0, 0))
        self.advance(1.0)
        self.assertEqual(self.listed(h, call), {"A": (0, 0, 0, 3)})

    def test_a_game_only_the_host_knows_has_no_number_for_a_guest(self):
        a, b = self.group("A", "B", games={DAY: GAMES[DAY], NEXT: "NEXT YEARS GAME"})
        self.hosts(a, NEXT)
        self.advance(2.5)
        self.assertEqual(self.listed(*self.menu(b, caps=MENU | SEATS)), {"A": (NEXT, 0, 0, 1)})
        self.assertEqual(self.listed(*self.menu(a, caps=MENU | SEATS)), {"A": (NEXT, 2, 1, 1)})     # as it plays it

    def test_every_published_game_is_known(self):
        for game in list(sb.ROOM_GAME_IDS) + list(sb.RELAY_GAME_IDS):
            self.assertTrue(sb.seats_known("", game), "%08X" % game)
        self.assertFalse(sb.seats_known("", NEXT))
        self.assertFalse(sb.seats_known("WINTER HEAT", NEXT))           # two seats or four


class OldHost(Seats):
    """A room of a helper from before the bit."""
    def make(self, name, **kw):
        with mock.patch.object(test_lobby, "sb", self.ao if name.startswith("OLD") else sb):
            return super().make(name, **kw)

    @classmethod
    def setUpClass(cls):
        cls.ao = test_room_versions.ao_helper()
        if cls.ao is None:
            raise unittest.SkipTest("no AO helper here (test_room_versions.ao_helper)")

    def test_its_seats_come_from_the_game_and_its_title(self):
        old, v, g = self.group("OLDIE", "VIEWER", "GUEST", games=GAMES)
        h, call = self.menu(v, caps=MENU | SEATS, games=GAMES)
        self.hosts(old, 0)
        self.advance(2.5)
        self.assertEqual(self.listed(h, call), {"OLDIE": (0, 0, 0, 1)})
        self.joined(old, g)
        for game, seats, taken in ((BM, 10, 2), (WH4, 4, 2), (DAY, 2, 2), (DH, 0, 0)):
            self.assertEqual(old.rooms.set_game(game), (0, 0))
            self.advance(1.0)
            self.assertEqual(self.listed(h, call), {"OLDIE": (game, seats, taken, 2)})


class WhoLacks(Seats):
    newcomer = test_lobby_people.Lists.newcomer
    silent, unread = test_lobby_people.WhyNot.silent, test_lobby_people.WhyNot.unread

    def room(self, *lacking, names=("A", "B", "C", "D"), caps=MENU | SEATS):
        """A hosts everyone; lacking: those without Die Hard."""
        ls = self.group(*names)
        a = ls[0]
        for l in ls:
            if l.name in lacking:
                self.only_bm(l)
        for l in ls:
            for p in l.peers.values():
                p.games_asked = 0
        self.advance(sb.GAMES_ASK_S + 2)
        h, call = self.menu(a, caps=caps, games={BM: GAMES[BM]} if "A" in lacking else GAMES)
        self.assertEqual(self.do(h, call, sb.RO_CREATE)[0], sb.T_OK)
        self.advance(2.5)
        self.joined(a, *ls[1:])
        return ls, h, call

    def only_bm(self, l):
        test_rooms.lists(l, {BM: GAMES[BM]})
        l._info_all()

    def names(self, h, call):
        """{idx: name} as the host's ROOM has them."""
        t, body = self.request(h, call, sb.T_ROOM_Q, b"\0")
        self.assertEqual((t, body[11], body[13]), (sb.T_ROOM, body[13], body[13]))      # one page
        out, off = {}, 14
        for _ in range(body[13]):
            out[body[off]] = bytes(body[off + 6:off + 6 + body[off + 5]]).decode()
            off += 6 + body[off + 5]
        return out

    def refused(self, h, call, game=DH, **kw):
        """The names a refused GAME's idx stand for."""
        t, body = self.do(h, call, sb.RO_GAME, 0, game, **kw)
        self.assertEqual((t, body[:2]), (sb.T_ERROR, bytes([23, 0])))
        self.assertEqual(body[2], len(body) - 3)
        who = self.names(h, call)
        return [who[i] for i in body[3:]]

    def test_one_and_once_it_is_removed_the_game_is_set(self):
        ls, h, call = self.room("C")
        self.assertEqual(self.refused(h, call), ["C"])
        t, body = self.do(h, call, sb.RO_GAME, 0, DH)
        self.assertEqual(self.do(h, call, sb.RO_KICK, body[3])[0], sb.T_OK)
        self.assertEqual(self.do(h, call, sb.RO_GAME, 0, DH), (sb.T_OK, b"\0\0"))
        self.assertEqual(sorted(self.names(h, call).values()), ["A", "B", "D"])

    def test_several_a_watcher_too(self):
        ls, h, call = self.room("B", "D")
        ls[3].rooms.leave()
        self.advance(1.0)
        self.joined(ls[0], ls[3], watch=True)
        self.assertEqual(self.refused(h, call), ["B", "D"])

    def test_all_the_host_is_idx_0(self):
        ls, h, call = self.room("A", "B", "C", "D")
        t, body = self.do(h, call, sb.RO_GAME, 0, DH)
        self.assertEqual((t, body[:4]), (sb.T_ERROR, bytes([23, 0, 4, 0])))
        self.assertEqual(self.refused(h, call), ["A", "B", "C", "D"])

    def test_the_idx_are_those_of_who_is_there_now(self):
        ls = self.group("A", "B", "C", "D", "E")
        a, b, c, d, e = ls
        for l in (b, c, e):
            self.only_bm(l)
        for p in a.peers.values():
            p.games_asked = 0
        self.advance(sb.GAMES_ASK_S + 2)
        h, call = self.menu(a, caps=MENU | SEATS)
        self.do(h, call, sb.RO_CREATE)
        self.advance(2.5)
        self.joined(a, b, c, d)
        self.assertEqual(self.refused(h, call), ["B", "C"])
        gone = a.peers[b.hid].idx
        b.rooms.leave()
        self.advance(1.0)
        a.peers[b.hid].idx, a.peers[e.hid].idx = a.peers[e.hid].idx, gone       # the number B had is E's now
        self.joined(a, e)
        self.advance(1.0)
        self.assertEqual(self.refused(h, call), ["C", "E"])
        c.rooms.leave()
        self.advance(1.0)
        self.assertEqual(self.refused(h, call), ["E"])
        self.assertEqual(self.names(h, call)[gone], "E")

    def test_a_list_still_on_its_way_is_not_a_missing_game(self):
        ls, h, call = self.room("C")
        a, b, c, d = ls
        self.newcomer((a, c, d), b, games=None)
        self.assertTrue(a.lists.due(b.hid))
        self.assertEqual(self.refused(h, call), ["C"])
        c.rooms.leave()
        self.advance(0.5)
        self.assertTrue(a.lists.due(b.hid))
        self.assertEqual(self.refused(h, call), [])                     # refused, and nobody known to lack it
        self.assertEqual(a.news.now()[1], "B's games are not read yet")

    def test_a_card_that_does_not_answer_is_not_a_missing_game(self):
        ls, h, call = self.room("C")
        a, b, c, d = ls
        self.silent(b, (a, c, d))
        self.advance(2.5)
        self.assertEqual(a.lists.no_games(b.hid), sb.OUT_CARD)
        self.assertEqual(self.refused(h, call), ["C"])
        c.rooms.leave()
        self.advance(1.0)
        self.assertEqual(self.do(h, call, sb.RO_GAME, 0, DH), (sb.T_OK, b"\0\0"))        # it holds nothing up

    def test_a_resend_is_answered_with_the_same_bytes(self):
        ls, h, call = self.room("C")
        first = self.do(h, call, sb.RO_GAME, 0, DH)
        ls[2].rooms.leave()
        self.advance(1.0)
        self.assertEqual(self.do(h, call, sb.RO_GAME, 0, DH, seq=self.seq), first)

    def test_every_other_refusal_stays_two_bytes(self):
        ls, h, call = self.room("C")
        a, b = ls[:2]
        self.assertEqual(self.do(h, call, sb.RO_SWITCH, 0, DH), (sb.T_ERROR, bytes([23, 0])))
        self.assertEqual(self.do(h, call, sb.RO_JOIN, 250), (sb.T_ERROR, bytes([sb.E_NO_ROOM, 0])))
        hb, cb = self.menu(b, caps=MENU | SEATS)
        self.assertEqual(self.do(hb, cb, sb.RO_GAME, 0, DH), (sb.T_ERROR, bytes([sb.E_NOT_HOST, 0])))
        old, call = self.menu(a, caps=MENU)
        self.assertEqual(self.do(old, call, sb.RO_GAME, 0, DH), (sb.T_ERROR, bytes([23, 0])))

    def test_a_full_room_fits_a_frame(self):
        ls, h, call = self.room("B")
        a, r = ls[0], ls[0].rooms.room()
        b = ls[1].hid
        r.members = r.members + [b] * 40
        t, body = self.do(h, call, sb.RO_GAME, 0, DH)
        self.assertEqual((t, body[2], len(body)), (sb.T_ERROR, sb.ROOM_MEMBERS, 3 + sb.ROOM_MEMBERS))


if __name__ == "__main__":
    unittest.main()
