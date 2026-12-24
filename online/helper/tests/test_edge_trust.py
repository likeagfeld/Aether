#!/usr/bin/env python3
"""--sync edge / Per player: a D_LS_EDGE counts only for the seat the session gave its (authenticated) sender; frames far
past the horizon and pads of a seat that was not dropped are not kept; the schedule a helper holds is bounded.
/usr/bin/python3 -m unittest -v test_edge_trust"""

import struct
import unittest

import test_rooms
import test_web
from test_lockstep import pad_of

sb = test_rooms.sb
BM = test_rooms.BM
FORGED = 0x40           # a pad pad_of() never gives


class Edge(test_web.Page):
    """A room's edge game on A (the lockstep host), B, C ...; `out` are linked helpers that stay in the lobby."""

    def playing(self, names, out=(), sit_out=(), sync="edge", pages=None, before_go=None):
        ls, ws = pages or self.pages(*names)
        self.ws = ws
        self.out = {}
        for l in ls:
            l.sync = sync
            l._info_all()
            l.ls = sb.Lockstep(l)
            buf = self.out[l.name] = bytearray()
            l.ls.deliver = (lambda b: lambda data: b.extend(data) or True)(buf)
        self.advance(2.0)
        room = [(l, w) for l, w in zip(ls, ws) if l.name not in out]
        a, wa = room[0]
        self.do(wa, op="create")
        self.do(wa, op="game", game="%08x" % BM)
        self.do(wa, op="delay", mode="adaptive")        # sync decides here: --sync edge keeps its first delays
        self.advance(2.5)
        rid = self.get(room[1][1])["rooms"][0]["id"]
        for _, w in room[1:]:
            self.do(w, op="join", room=rid)
            self.advance(0.5)
        self.until(lambda: len(a.rooms.room().members) == len(room), 5, "joined")
        for name, seat in sit_out:
            l = [x for x, _ in room if x.name == name][0]
            self.assertEqual(self.do(wa, op="seat", player=l.hid.hex(), seat=seat)[0], 200)
        self.assertEqual(self.do(wa, op="start")[0], 200)
        self.on = [l for l, _ in room]
        if before_go:                   # the room's start has reached every helper; the lockstep START has not
            self.advance(0.5)
            before_go(ls)
        for l in self.on:
            l.set_local(game=BM, where=sb.W_SWITCHBOARD, title="SATURN BOMBERMAN")
        self.advance(2.0)
        for l in self.on:
            self.assertTrue(l.ls.go(BM), l.name)
            self.assertEqual(l.ls.edge is not None, sync == "edge", l.name)
        self.run = 0
        self.runs(40)
        return ls, ws

    def runs(self, n):
        for _ in range(n):
            for l in self.on:
                l.ls.from_saturn(sb.ls_up(self.run, pad_of(l.ls.src)(self.run)))
            self.run += 1
            self.advance(0.05, dt=0.05)

    def bundles(self, l):
        return [row for _, row in sb.LsDownParser(l.ls.seats).feed(bytes(self.out[l.name]))]

    def forge(self, frm, to, **fields):
        """frm sends `to` a D_LS_EDGE of to's session over their link, as any linked helper that heard the sid can."""
        e = to.ls.edge
        m = dict(seat=0, first=0, pads=[], have=[-1] * e.nsrc, horizon=0, budget=None, nsched=0, s0=0, sched=[],
                 relay=[])
        m.update(fields)
        frm._send(sb.D_LS_EDGE, struct.pack(">I", to.ls.sid) + sb.edge_pack(m, e.width), frm.peers[to.hid])
        self.advance(0.05, dt=0.05)

    def one_game(self, more=60):
        """Every console in the game plays on and gets the same bundles, none of them forged."""
        before = min(len(self.bundles(l)) for l in self.on)
        self.runs(more)
        rows = [self.bundles(l) for l in self.on]
        k = min(len(r) for r in rows)
        self.assertGreater(k, before + more // 2)
        for r in rows[1:]:
            self.assertEqual(r[:k], rows[0][:k])
        for l in self.on:
            for s in range(l.ls.edge.nsrc):
                self.assertNotIn(FORGED, l.ls.edge.pads[s].values(), "%s holds a forged pad of seat %d" % (l.name, s + 1))


class Seat(Edge):
    def test_a_linked_helper_outside_the_game_cannot_send_a_seats_pads(self):
        a, b, c, x = self.playing(("A", "B", "C", "X"), out=("X",))[0]
        e = a.ls.edge
        for seat in (0, 1, 2):          # the host's own seat too
            first = e.have[seat] + 1
            self.forge(x, a, seat=seat, first=first, pads=[FORGED] * 200)
            self.assertNotIn(FORGED, e.pads[seat].values(), "seat %d" % (seat + 1))
        for l in (a, b):                # nor is it a watcher whose lack of every frame holds the rest
            self.forge(x, l, seat=3, have=[-1] * 3)
            self.assertNotIn(3, l.ls.edge.peer_have, l.name)
        self.assertIn("X", a.ls.edge_drops)             # counted and logged, as a datagram edge_unpack refuses is
        self.one_game()

    def test_a_linked_helper_outside_the_game_cannot_pose_as_the_lockstep_host(self):
        a, b, c, x = self.playing(("A", "B", "C", "X"), out=("X",))[0]
        e = b.ls.edge
        sched, horizon = list(e.sched), e.horizon
        self.assertEqual(e.host_seat, 0)
        self.forge(x, b, seat=0, horizon=horizon + 100000, nsched=len(sched) + 1, s0=len(sched),
                   sched=[(e.next_rel + 5, 2, sb.EDGE_DROP)])
        self.assertEqual((e.sched, e.horizon), (sched, horizon))
        self.one_game()

    def test_a_player_cannot_send_another_seats_pads_or_the_hosts_schedule(self):
        a, b, c = self.playing(("A", "B", "C"))[0]
        ea, eb = a.ls.edge, b.ls.edge
        for seat in (0, 1):             # C as A (to A itself) and as B
            self.forge(c, a, seat=seat, first=ea.have[seat] + 1, pads=[FORGED] * 200)
            self.assertNotIn(FORGED, ea.pads[seat].values(), "seat %d" % (seat + 1))
        sched, horizon = list(eb.sched), eb.horizon
        self.forge(c, b, seat=0, horizon=horizon + 100000, nsched=len(sched) + 1, s0=len(sched),
                   sched=[(eb.next_rel + 5, 1, sb.EDGE_DROP)])
        self.assertEqual((eb.sched, eb.horizon), (sched, horizon))
        for e, l in ((ea, a), (eb, b)):                 # a player is not a watcher either
            self.forge(c, l, seat=3, have=[-1] * 3)
            self.assertNotIn(3, e.peer_have, l.name)
        self.one_game()

    def test_a_seat_that_was_not_dropped_is_not_relayed(self):
        a, b, c = self.playing(("A", "B", "C"))[0]
        e = a.ls.edge
        self.forge(c, a, seat=2, have=list(e.have), relay=[(1, e.have[1] + 1, [FORGED] * 200)])
        self.assertNotIn(FORGED, e.pads[1].values())
        self.one_game()

    def test_a_watchers_helper_is_still_heard_by_every_helper(self):
        """A member that sits out sends what it holds; the host and the other seats take it (their resends follow it)."""
        a, b, c, d = self.playing(("A", "B", "C", "D"), sit_out=(("D", 11),))[0]
        self.assertEqual((a.ls.seats, d.ls.src), (3, 3))
        self.runs(40)
        for l in (a, b, c):
            self.assertIn(3, l.ls.edge.peer_have, l.name)
            self.assertNotIn("D", l.ls.edge_drops, l.name)
        self.assertEqual(d.ls.edge_drops, {})
        ea, eb = a.ls.edge, b.ls.edge   # a watcher is no seat, and not the host
        self.forge(d, a, seat=1, first=ea.have[1] + 1, pads=[FORGED] * 200)
        sched, horizon = list(eb.sched), eb.horizon
        self.forge(d, b, seat=0, horizon=horizon + 100000, nsched=len(sched) + 1, s0=len(sched),
                   sched=[(eb.next_rel + 5, 1, sb.EDGE_DROP)])
        self.assertEqual((eb.sched, eb.horizon), (sched, horizon))
        self.one_game()
        self.assertGreater(len(self.bundles(d)), 60)

    def test_a_live_swap_moves_ports_not_sources_so_nothing_is_dropped_after_it(self):
        (a, b, c), (wa, wb, wc) = self.playing(("A", "B", "C"))
        self.assertEqual(self.do(wa, op="seat", player=b.hid.hex(), seat=1)[0], 200)     # B to P1: A and B swap
        self.runs(40)
        self.assertEqual((b.ls.seat, a.ls.seat), (0, 1))        # every helper's ports moved (the schedule)
        self.one_game(100)
        self.assertEqual([l.ls.edge_drops for l in (a, b, c)], [{}, {}, {}])

    def test_an_honest_game_drops_nothing(self):
        a, b, c = self.playing(("A", "B", "C"))[0]
        self.one_game(200)
        self.assertEqual([l.ls.edge_drops for l in (a, b, c)], [{}, {}, {}])


class Swap(Edge):
    """A live seat change in a Per player game: every console plays the new ports from one frame."""

    def lossy(self, l, every=3):
        """Every `every`th D_LS_EDGE l sends is lost (its schedule entries with it), now to one helper, now another."""
        real, n = l._send, [0]

        def send(dtype, body, p):
            n[0] += dtype == sb.D_LS_EDGE
            if dtype != sb.D_LS_EDGE or n[0] % every:
                real(dtype, body, p)
        l._send = send

    def sources(self, l):
        """Per frame released to l's console: the source whose pad each port plays (None: an idle pad)."""
        e, out = l.ls.edge, []
        for f, row in enumerate(self.bundles(l)):
            want = {s: pad_of(s)(e.sample(f, s)) if e.sample(f, s) >= 0 else 0 for s in range(e.nsrc)
                    if e.sample(f, s) is not None}
            srcs = []
            for p in range(e.seats):
                hit = [s for s in want if want[s] == row[p]] + ([None] if row[p] == 0 else [])
                # two sources' pads (or one's and an idle pad) can be equal at a frame: then as the frame before
                last = out[-1][p] if out else p
                srcs.append(last if last in hit else hit[0] if hit else "?")
            out.append(srcs)
        return out

    def changes(self, l):
        src = self.sources(l)
        return [(f, x) for f, x in enumerate(src) if f == 0 or x != src[f - 1]]

    def test_a_swap_plays_the_other_helpers_pad_from_one_frame_on_every_console_and_back(self):
        (a, b, c), (wa, wb, wc) = self.playing(("A", "B", "C"))
        self.lossy(a)
        self.runs(30)
        self.assertEqual(self.do(wa, op="seat", player=b.hid.hex(), seat=1)[0], 200)     # B to P1: A and B swap
        self.assertEqual(self.seat_names(wa)[:3], ["B", "A", "C"])
        self.runs(200)
        self.assertEqual(self.do(wa, op="seat", player=a.hid.hex(), seat=1)[0], 200)     # and back
        self.runs(200)
        self.one_game(100)
        got = self.changes(a)
        self.assertEqual([x for _, x in got], [[0, 1, 2], [1, 0, 2], [0, 1, 2]])
        self.assertGreater(got[2][0] - got[1][0], 100)
        for l in (b, c):
            n = len(self.bundles(l))
            self.assertEqual(self.changes(l), [x for x in got if x[0] < n], l.name)
            self.assertGreater(n, got[2][0] + 100, l.name)
        for l in (a, b, c):
            self.assertEqual((l.ls.port_of(a.hid), l.ls.port_of(b.hid)), (0, 1), l.name)
            self.assertEqual(l.ls.edge_drops, {}, l.name)

    def test_a_player_moved_out_plays_nothing_and_comes_back(self):
        (a, b, c), (wa, wb, wc) = self.playing(("A", "B", "C"))
        self.runs(30)
        self.assertEqual(self.do(wa, op="seat", player=b.hid.hex(), seat=None)[0], 200)
        self.runs(150)
        self.assertEqual(self.do(wa, op="seat", player=b.hid.hex(), seat=3)[0], 200)     # B to P3: C out
        self.runs(150)
        self.one_game(60)
        got = self.changes(a)
        self.assertEqual([x for _, x in got], [[0, 1, 2], [0, None, 2], [0, None, 1]])
        for l in (b, c):
            self.assertEqual(self.changes(l), got, l.name)

    def test_a_watcher_from_the_start_takes_a_seat_plays_and_gives_it_back(self):
        (a, b, c, d, e), (wa, wb, wc, wd, we) = self.playing(("A", "B", "C", "D", "E"), sit_out=(("D", 11), ("E", 12)))
        for l in self.on:
            self.assertEqual((l.ls.srcs, l.ls.edge.nsrc), (a.ls.srcs, 5), l.name)
        w = a.ls.srcs.index(d.hid)
        self.lossy(a)
        self.runs(30)
        self.assertEqual(self.do(wa, op="seat", player=d.hid.hex(), seat=2)[0], 200)     # D to P2: B watches
        self.assertEqual(self.seat_names(wa)[:3], ["A", "D", "C"])
        self.runs(200)
        self.assertEqual(self.do(wa, op="seat", player=b.hid.hex(), seat=2)[0], 200)     # and B back
        self.assertEqual(self.seat_names(wa)[:3], ["A", "B", "C"])
        self.runs(200)
        self.one_game(100)
        got = self.changes(a)
        self.assertEqual([x for _, x in got], [[0, 1, 2], [0, w, 2], [0, 1, 2]])
        f, g = got[1][0], got[2][0]
        self.assertGreater(g - f, 100)
        rows, ed = self.bundles(a), a.ls.edge
        self.assertGreaterEqual(ed.delay_at(f, w), a.ls.delay)
        self.assertEqual((ed.sample(f - 1, w), ed.sample(f, w)), (None, f - ed.delay_at(f, w)))
        self.assertEqual([r[1] for r in rows[f:g]], [pad_of(w)(ed.sample(x, w)) for x in range(f, g)])
        self.assertNotEqual([r[1] for r in rows[f:g]], [pad_of(1)(ed.sample(x, 1)) for x in range(f, g)])
        for l in (b, c, d, e):
            n = len(self.bundles(l))
            self.assertEqual(self.changes(l), [x for x in got if x[0] < n], l.name)
            self.assertGreater(n, g + 100, l.name)
            self.assertEqual(l.ls.edge.sched, ed.sched, l.name)
        for l in self.on:
            self.assertEqual((l.ls.port_of(b.hid), l.ls.port_of(d.hid)), (1, None), l.name)
            self.assertEqual(l.ls.edge_drops, {}, l.name)

    def test_a_seated_watcher_starts_at_what_its_own_path_asks_as_a_seat_does(self):
        (a, b, c, d), _ = self.playing(("A", "B", "C", "D"), sit_out=(("D", 11),))
        w, e, ls = a.ls.srcs.index(d.hid), a.ls.edge, a.ls
        self.runs(30)
        self.assertEqual(ls._edge_join_delays([0, w, 2]), {w: ls.delay})      # not Per player: the playing seats' delay
        ls.edge_v2, ls.edge_seats.v2 = True, sb.EDGE_V2                       # Per player
        self.assertEqual(ls._edge_join_delays([0, w, 2]), {w: ls.delay})      # its path unknown
        ask = lambda s: sb.EdgeDelay.fields(s, ls._run_s())      # noqa: E731   (in runs at the game's step rate)
        e.budget = 0.100
        e.budgets.update({1: 0.100, 2: 0.100, w: 0.130})
        self.assertGreater(ask(0.130), ask(0.100))
        self.assertEqual(ls._edge_join_delays([0, w, 2]), {w: ask(0.130)})
        e.budgets[w] = 0.900                                                  # a bad line: its own ask, up to the cap
        self.assertEqual(ls._edge_join_delays([0, w, 2]), {w: min(ask(0.900), sb.EDGE_V2["edge_cap"])})
        self.assertEqual(ls._edge_join_delays([0, 1, 2]), {})                 # no watcher among them

    def test_a_host_that_watches_seats_itself_mid_game(self):
        (a, b, c, d), (wa, wb, wc, wd) = self.playing(("A", "B", "C", "D"), sit_out=(("A", 11), ("D", 1)))
        self.assertTrue(a.ls.host)
        w = a.ls.srcs.index(a.hid)
        self.assertGreaterEqual(w, a.ls.seats)
        self.runs(60)
        self.assertEqual(self.do(wa, op="seat", player=a.hid.hex(), seat=1)[0], 200)
        self.runs(200)
        self.one_game(100)
        got = self.changes(b)
        self.assertEqual([x[0] for _, x in got], [0, w])
        for l in (a, c, d):
            self.assertEqual(self.changes(l), got, l.name)

    def test_every_helper_takes_the_hosts_order_of_the_watchers_whatever_its_own(self):
        class Other(dict):              # this helper's room start lists the watchers the other way round
            def update(self, *a, **kw):
                dict.update(self, *a, **kw)
                self["watchers"] = sorted(self["watchers"], reverse=self["rev"])

        def turned(ls):
            for l, rev in ((ls[1], True), (ls[3], False), (ls[4], True)):
                self.assertEqual(len(l.ls.rcfg["watchers"]), 2)
                l.ls.rcfg = Other(l.ls.rcfg, rev=rev)
                l.ls.rcfg.update()
        (a, b, c, d, e), _ = self.playing(("A", "B", "C", "D", "E"), sit_out=(("D", 11), ("E", 12)), before_go=turned)
        self.assertNotEqual(b.ls.rcfg["watchers"], d.ls.rcfg["watchers"])
        for l in self.on:
            self.assertEqual(l.ls.srcs, a.ls.srcs, l.name)
            self.assertEqual(l.ls.src, a.ls.srcs.index(l.hid), l.name)
        w = a.ls.srcs.index(e.hid)
        self.runs(30)
        self.assertEqual(self.do(self.ws[0], op="seat", player=e.hid.hex(), seat=3)[0], 200)
        self.runs(150)
        self.one_game(100)
        for l in self.on:
            self.assertEqual([x for _, x in self.changes(l)], [[0, 1, 2], [0, 1, w]], l.name)
            self.assertEqual(l.ls.edge_drops, {}, l.name)

    def test_another_watchers_helper_cannot_send_a_seated_watchers_pads(self):
        (a, b, c, d, e), _ = self.playing(("A", "B", "C", "D", "E"), sit_out=(("D", 11), ("E", 12)))
        wa = self.ws[0]
        w = a.ls.srcs.index(d.hid)
        self.runs(30)
        self.assertEqual(self.do(wa, op="seat", player=d.hid.hex(), seat=2)[0], 200)
        self.runs(100)
        f = b.ls.edge.have[w] + 1
        for to in (a, b, c):
            self.forge(e, to, seat=w, first=f, pads=[FORGED] * 8, have=[-1] * 5)
            self.assertEqual(to.ls.edge_drops[e.name][2], 1, to.name)
        self.one_game(100)
        self.assertEqual([x for _, x in self.changes(b)], [[0, 1, 2], [0, w, 2]])

    def test_the_host_bundled_swap_is_as_it_was(self):
        (a, b, c), (wa, wb, wc) = self.playing(("A", "B", "C"), sync="host")
        self.runs(30)
        self.assertEqual(self.do(wa, op="seat", player=b.hid.hex(), seat=1)[0], 200)
        self.runs(60)
        self.assertEqual(a.ls.relay.ports, [1, 0, 2])
        self.assertEqual((b.ls.seat, a.ls.seat), (0, 1))


class Bounds(unittest.TestCase):
    """EdgeSession alone: what one seat's helper, or the lockstep host, can make another hold."""

    def session(self, seat=1, seats=2, **kw):
        return sb.EdgeSession(seat, seats, 2, host=False, host_seat=0, **kw)

    def body(self, e, **fields):
        m = dict(seat=0, first=0, pads=[], have=[-1] * e.seats, horizon=0, budget=None, nsched=len(e.sched), s0=0,
                 sched=[], relay=[])
        m.update(fields)
        return sb.edge_pack(m, e.width)

    def test_frames_far_past_the_horizon_are_not_kept(self):
        e = self.session()
        e.receive(self.body(e, horizon=100), 0.0)
        for i in range(2000):           # the host's seat, far ahead: 2000 datagrams of 255 frames each
            e.receive(self.body(e, first=10 ** 6 + 255 * i, pads=[1] * 255, horizon=100), 0.0)
        self.assertEqual(e.pads[0], {})
        e.receive(self.body(e, first=0, pads=[1] * 255, horizon=100), 0.0)      # what it can play is kept
        self.assertEqual(e.have[0], 254)
        e.receive(self.body(e, first=100 + sb.EDGE_FAR - 5, pads=[1] * 10, horizon=100), 0.0)
        self.assertEqual(max(e.pads[0]), 100 + sb.EDGE_FAR - 1)                # up to the window's end, no further

    def test_a_far_frame_refused_is_taken_when_the_horizon_reaches_it(self):
        e = self.session()
        f = sb.EDGE_FAR + 50
        e.receive(self.body(e, first=f, pads=[7]), 0.0)
        self.assertNotIn(f, e.pads[0])
        e.receive(self.body(e, first=f, pads=[7], horizon=100), 0.0)            # the sender repeats what we lack
        self.assertEqual(e.pads[0].get(f), 7)

    def test_no_datagram_brings_our_own_seats_pads(self):
        e = self.session(seat=1)
        e.receive(self.body(e, seat=1, first=0, pads=[FORGED] * 20, horizon=100), 0.0)
        self.assertEqual(e.pads[1], {})

    def test_the_schedule_a_helper_holds_is_bounded(self):
        e = self.session()
        self.addCleanup(setattr, sb, "EDGE_SCHED_MAX", sb.EDGE_SCHED_MAX)
        self.assertLessEqual(sb.EDGE_SCHED_MAX, 0xFFFF)         # D_LS_EDGE counts its entries in 16 bits
        sb.EDGE_SCHED_MAX = 200
        for _ in range(20):
            n = len(e.sched)
            e.receive(self.body(e, nsched=n + 64, s0=n, sched=[(1000 + n + i, 1, 3) for i in range(64)]), 0.0)
        self.assertEqual(len(e.sched), 200)

    def test_relayed_pads_are_kept_only_under_a_seats_drop_frame(self):
        e = self.session(seat=1, seats=4)
        e.receive(self.body(e, horizon=200), 0.0)
        e.receive(self.body(e, seat=3, relay=[(2, 0, [FORGED] * 50)]), 0.0)
        self.assertEqual(e.pads[2], {})                         # seat 3 plays: only its own helper or the host sends them
        e.receive(self.body(e, horizon=200, nsched=5, s0=4, sched=[(30, 2, sb.EDGE_DROP)],
                            relay=[(2, 0, [5] * 50)]), 0.0)
        self.assertEqual(sorted(e.pads[2]), list(range(30)))    # its last pads before the drop, as the host relays them


if __name__ == "__main__":
    unittest.main()
