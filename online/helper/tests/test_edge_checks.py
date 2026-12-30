#!/usr/bin/env python3
"""Per player: every console's state checks reach the lockstep host and are compared; a start with a helper too old for
it is refused; a seat dropped while its helper was silent leaves the game.  /usr/bin/python3 -m unittest -v test_edge_checks"""

import logging
import random
import unittest

import test_edge_end
import test_rooms
from test_edge_diag import Lines
from test_lockstep import pad_of

sb = test_rooms.sb
BM = test_rooms.BM
LEAD = test_edge_end.LEAD
NAMES = ("A", "B", "C", "D")


def check_of(run):
    """The check of a console in step with the rest: the same on each at the same run, another at the next check."""
    return (run // 4 * 7 + run // 512) & 0x3F


class Console(test_edge_end.Console):
    """test_edge_end's, whose hook sends its check at every 4th run. split: the run its game differs from; part: only
    that LS_PARTS part; every: a hook that sends only every `every`th run."""

    def __init__(self, helper, seat, seats, split=None, part=None, every=1):
        super().__init__(helper, seat, seats)
        self.split, self.part, self.every = split, part, every
        self.checks = {}
        feed = helper.ls.from_saturn
        helper.ls.from_saturn = lambda data: feed(self.add_check(data))

    def add_check(self, data):
        up = sb.LsUpParser(1).feed(data)
        if len(up) != 1:
            return data
        (fr, pad, info, lead), run = up[0], self.run
        if info or run & 0xFF != fr or run % self.every and run:    # a wait, a keepalive, a run the hook skips
            return data if info or run & 0xFF != fr else b""
        v = 0
        if run % 4 == 0:
            v = check_of(run)
            if self.split is not None and run >= self.split and self.part in (None, sb.LS_PARTS[run >> 2 & 3]):
                v ^= 0x15
            self.checks[run] = v
        return sb.ls_up(run, pad, sb.LS_VALID | v if run % 4 == 0 else 0, lead=lead)


class Game(test_rooms.Rooms):
    def setUp(self):
        super().setUp()
        self.lines = Lines()
        lg = logging.getLogger("sbhelper")
        lg.addHandler(self.lines)
        self.addCleanup(lg.removeHandler, self.lines)
        self.addCleanup(lg.setLevel, lg.level)
        lg.setLevel(logging.INFO)

    def room(self, names, watch=(), mode=None):
        ls = self.group(*names)
        for l in ls:
            l.ls = sb.Lockstep(l)
            l.ls.deliver = lambda data: True
        a = ls[0]
        a.rooms.create()
        a.rooms.set_game(BM)
        a.rooms.set_delay_mode(sb.DM_EDGE if mode is None else mode)
        self.advance(2.5)
        for l in ls[1:]:
            l.rooms.join(self.room_of(l, a).rid, watch=l.name in watch)
        self.until(lambda: len(a.rooms.room().members) == len(ls), 5, "joined")
        for l in ls[1:]:
            if l.name in watch:
                a.rooms.seat(l.hid, None)
        return ls

    def game(self, names, watch=(), mode=None, old=(), consoles=None):
        ls = self.room(names, watch, mode)
        for l in ls:
            if l.name in old:           # a helper that sends no checks and reads no tail
                l.ls.state_checks.tail = lambda p, now: b""
                l.ls.state_checks.on_checks = lambda p, src, tail: None
        self.assertEqual(ls[0].rooms.host_start.press()[0], 0)
        self.advance(sb.START_COUNT_S + 1.0 if sb.START_COUNT_S else 1.0)
        for l in ls:
            l.set_local(game=BM, where=sb.W_SWITCHBOARD)
        self.advance(2.0)
        self.cons = []
        for l in ls:
            self.assertTrue(l.ls.boot.go(BM), l.name)
            self.assertEqual(l.ls.edge is not None, mode is None, l.name)
            self.cons.append(Console(l, l.ls.src, l.ls.seats, **(consoles or {}).get(l.name, {})))
        return ls

    def play(self, secs, skip=lambda i, c: False):
        for i in range(int(secs / 0.05)):
            for c in self.cons:
                if not skip(i, c):
                    c.tick()
            self.advance(0.05, dt=0.05)

    def lossy(self, ls, loss=0.2, late=0.0, seed=7):
        """Every helper's datagrams from now on: `loss` of them lost, the rest up to `late` s late, so out of order."""
        rng, wire, step = random.Random(seed), [], self.step

        def wrap(l):
            real = l._sendto

            def send(data, addr):
                if rng.random() >= loss:
                    wire.append((self.clock.t + rng.random() * late, len(wire), real, data, addr))
            l._sendto = send
        for l in ls:
            wrap(l)

        def stepped(*a, **k):
            for x in sorted(w for w in wire if w[0] <= self.clock.t):
                wire.remove(x)
                x[2](*x[3:])
            return step(*a, **k)
        self.step = stepped

    def bounded(self, ls):
        for l in ls:
            self.assertLessEqual(len(l.ls.feed.hashes), sb.LS_CHECKS_KEEP, l.name)
        self.assertLessEqual(len(ls[0].ls.relay.hashes), 2 * sb.LS_KEEP // 4 + 1)


class Compared(Game):
    def clean(self, names, watch=(), secs=60, consoles=None, loss=0.0, late=0.0, skip=lambda i, c: False, at_least=0.95):
        ls = self.game(names, watch, consoles=consoles)
        if loss or late:
            self.lossy(ls, loss, late)
        self.play(secs, skip)
        r = ls[0].ls.relay
        self.assertEqual((r.desync, r.first_desync), (0, None))
        runs = min(c.run for c in self.cons)
        self.assertGreater(runs, 1000)
        self.assertGreater(r.checked_n, at_least * runs / 4)          # really compared, nearly every one
        for s in range(len(ls)):
            self.assertGreater(r.checked[s][0], at_least * runs / 4, "source %d" % s)
        self.assertEqual(r.unchecked(), {})
        self.bounded(ls)
        return ls

    def test_two_consoles_in_step_compare_equal_at_the_same_run(self):
        ls = self.clean(("A", "B"))
        a, b = self.cons
        n = min(a.run, b.run) - 40
        for run in range(max(0, n - 200) // 4 * 4, n, 4):               # the frame a row is under is the consoles' run
            self.assertEqual(ls[0].ls.relay.hashes[run], {0: a.checks[run], 1: b.checks[run]}, run)
        self.assertRegex(ls[0].ls.session_log.summary(), r"desyncs 0; checks compared: \d{3} runs, seat 1 \d{3}, seat 2 \d{3}; seats")
        self.assertEqual(ls[0].rooms.L.ls.relay.at, ls[0].ls.edge.next_rel)

    def test_consoles_at_different_runs_with_loss_and_reordering_never_split(self):
        # B's console stops for a moment now and then: the two are up to a delay apart
        self.clean(("A", "B"), secs=150, loss=0.2, late=0.12, skip=lambda i, c: c.seat == 1 and i % 40 < 6)

    def test_four_seats_and_a_watcher(self):
        ls = self.clean(("A", "B", "C", "D", "W"), watch=("W",), loss=0.1, late=0.06)
        self.assertRegex(ls[0].ls.session_log.summary(), r"seat 4 \d+, watcher W \d+")

    def test_a_hook_that_sends_every_5th_run_is_compared_where_it_sends_a_check(self):
        ls = self.game(("A", "B"), consoles={"B": dict(every=5)})
        self.play(60)
        r = ls[0].ls.relay
        self.assertEqual(r.desync, 0)
        self.assertGreater(r.checked_n, self.cons[1].run / 20 - 8)
        self.assertEqual(r.unchecked(), {})

    def test_a_late_console_is_compared_from_its_first_run(self):
        ls = self.game(("A", "B"))
        self.play(40, skip=lambda i, c: c.seat == 1 and i < 200)          # B's boots 10 s later
        r = ls[0].ls.relay
        self.assertEqual((r.desync, r.unchecked()), (0, {}))
        self.assertGreater(r.checked_n, 0.95 * self.cons[1].run / 4)


    def test_the_hosts_stop_leaves_no_false_split_and_no_check_unsent(self):
        ls = self.game(("A", "B"))
        self.play(20)
        r, end = ls[0].ls.relay, ls[0].ls.edge.horizon
        self.assertEqual(ls[0].ls.leaving.stop_all(sb.LOBBY_PICK, None), end)
        self.play(5)
        self.assertEqual((ls[0].ls.sid, ls[1].ls.sid), (None, None))
        self.assertEqual(r.desync, 0)
        self.assertGreaterEqual(r.checked_n, end // 4 - 2)
        self.assertLessEqual(max(r.hashes), end)
        self.assertEqual(len([m for m in self.lines.having("ended (") if "desyncs 0; checks compared" in m]), 1)

    def test_a_feed_nobody_takes_checks_from_keeps_the_newest_ones(self):
        f = sb.LsFeed(1, 2, 3, self.clock)          # a solo console's, or a seat's whose host takes none
        for run in range(4000):
            f.feed(sb.ls_up(run, 0, sb.LS_VALID | run & 0x3F if run % 4 == 0 else 0))
        self.assertEqual(f.hashes, [(r, r & 0x3F) for r in range(4000 - 4 * sb.LS_CHECKS_KEEP, 4000, 4)])


class Split(Game):
    def split(self, names, who, at, loss=0.0, watch=(), part=None, secs=30):
        ls = self.game(names, watch, consoles={who: dict(split=at, part=part)})
        if loss:
            self.lossy(ls, loss, 0.06)
        if part:
            ls[0].ls.relay.parts = True
        self.play(secs)
        self.bounded(ls)
        return ls[0].ls.relay, ls

    def check(self, *a, **k):
        r, ls = self.split(*a, **k)
        src = [l.name for l in ls].index(a[1])
        at = a[2]
        f, row = r.first_desync
        self.assertEqual(f, at)
        self.assertEqual({s for s, v in row.items() if v != check_of(at)} <= {src}, True, row)
        n = min(c.run for c in self.cons)
        self.assertGreater(r.desync, 0.9 * (n - at) / 4)
        self.assertLessEqual(r.desync, (n - at) / 4 + 2)
        return r, ls

    def test_a_seats_split_is_counted_from_its_first_frame(self):
        r, ls = self.check(("A", "B"), "B", 400)
        self.assertRegex(ls[0].ls.session_log.summary(), r"desyncs \d+ \(first at frame 400: \{.*\}\); checks compared: \d+ runs")

    def test_the_hosts_own_split_is_counted(self):
        self.check(("A", "B"), "A", 400)

    def test_with_a_fifth_of_the_datagrams_lost(self):
        self.check(("A", "B"), "B", 400, loss=0.2)

    def test_one_of_four_seats(self):
        self.check(NAMES, "C", 404, loss=0.1)

    def test_a_watchers_console(self):
        self.check(("A", "B", "W"), "W", 400, watch=("W",))

    def test_the_part_that_split_is_named(self):
        r, ls = self.split(("A", "B"), "B", 400, part="fields")
        self.assertEqual(list(r.part_first), ["fields"])
        self.assertEqual(r.part_first["fields"], (408, 392))
        self.assertEqual(r.first_desync[0], 408)
        self.assertIn("checks first differed: state -, fpf -, fields 408 (equal at 392)", ls[0].ls.session_log.summary())

    def test_a_cd_part_is_a_hint(self):
        r, _ = self.split(("A", "B"), "B", 400, part="cd")
        self.assertEqual(r.desync, 0)
        self.assertGreater(r.hints, 10)

    def test_the_next_game_starts_its_counts_afresh(self):
        _, ls = self.check(("A", "B"), "B", 400)
        ls[0].ls._begin(5, BM, 2, 6, 0, ls[0].hid, 1, [l.hid for l in ls], edge=True, nsrc=2)
        r = ls[0].ls.relay
        self.assertEqual((r.desync, r.checked_n, r.at, ls[0].ls.state_checks.next), (0, 0, 0, {}))


class NotCompared(Game):
    def test_an_old_seats_helper(self):
        ls = self.game(("A", "B", "C"), old=("C",))
        self.play(40)
        text = ls[0].ls.session_log.summary()
        self.assertRegex(text, r"desyncs 0; checks compared: \d+ runs, seat 1 \d+, seat 2 \d+; not compared: seat 3 "
                               r"\(no checks from C\); seats given up")
        self.assertEqual(len(self.lines.having("checks not compared: no checks from C (seat 3)")), 1)

    def test_with_nothing_compared_the_count_is_unknown_and_not_0(self):
        ls = self.game(("A", "B"), old=("B",))
        self.play(40)
        text = ls[0].ls.session_log.summary()
        self.assertIn("desyncs unknown; checks compared: none; not compared: seat 1, seat 2 (no checks from B)", text)
        self.assertNotIn("desyncs 0", text)
        self.bounded(ls)

    def test_an_old_hosts_helper(self):
        ls = self.game(("A", "B"), old=("A",))
        self.play(40)
        self.assertEqual(len(self.lines.having("the host's helper takes none")), 1)
        b = ls[1].ls
        self.assertLessEqual(len(b.feed.hashes), sb.LS_CHECKS_KEEP)
        self.assertEqual(b.state_checks.tail(self.peer(ls[1], "A"), self.clock()), b"")      # and it stops sending them
        self.assertIsNotNone(b.sid)

    def peer(self, l, name):
        return [p for p in l.peers.values() if p.name == name][0]

    def test_a_seat_whose_checks_stop_is_said(self):
        ls = self.game(("A", "B"))
        self.play(20)
        ls[1].ls.state_checks.tail = lambda p, now: b""
        self.play(30)
        self.assertRegex(ls[0].ls.session_log.summary(), r"\d+ runs, none now; not compared: seat 1, "
                                             r"seat 2 \(none from B since run \d+\)")
        self.assertEqual(len(self.lines.having("checks not compared: none from B since run")), 1)

    def test_a_host_decided_game_says_what_it_compared_too(self):
        ls = self.game(("A", "B"), mode=sb.DM_ADAPTIVE)
        self.play(40)
        r = ls[0].ls.relay
        self.assertEqual((r.desync, r.unchecked()), (0, {}))
        self.assertGreater(r.checked_n, 0.9 * min(c.run for c in self.cons) / 4)
        self.assertLessEqual(r.checked[1][0], self.cons[1].run / 4 + 1)     # a repeat of a check is not another

    def test_a_dropped_seats_checks_from_its_drop_frame_are_no_split(self):
        ls = self.game(("A", "B", "C"))
        self.play(10)
        e, r = ls[0].ls.edge, ls[0].ls.relay
        x = e.drop(1)
        k = (x + 3) // 4
        ls[0].ls.state_checks.next[1] = k - 2
        ls[0].ls.state_checks.on_checks(self.peer(ls[0], "B"), 1, sb.struct.pack(">BIB", sb.EDGE_CHECKS, k - 2, 4) + bytes(4))
        self.assertIn(1, r.hashes.get(4 * (k - 1), {}))
        self.assertNotIn(1, r.hashes.get(4 * k, {}))

    def test_an_unacknowledged_check_goes_again_with_no_newer_one(self):
        ls = self.game(("A", "B"))
        self.play(5)
        b, p, now = ls[1].ls, self.peer(ls[1], "A"), self.clock()
        b.feed.hashes, b.state_checks.sent = [(400, 5), (408, 6)], (-1, 0.0)
        tail = sb.struct.pack(">BIB", sb.EDGE_CHECKS, 100, 3) + b"\x05\xff\x06"      # none at run 404
        self.assertEqual(b.state_checks.tail(p, now), tail)
        self.assertEqual(b.state_checks.tail(p, now + sb.EDGE_CHECKS_S / 2), b"")
        self.assertEqual(b.state_checks.tail(p, now + 1.01 * sb.EDGE_CHECKS_S), tail)

    def test_a_run_whose_check_was_never_sent_is_not_compared(self):
        ls = self.game(("A", "B"))
        self.play(5)
        h = ls[0].ls
        k = h.state_checks.next[1] + 5
        h.state_checks.on_checks(self.peer(ls[0], "B"), 1, sb.struct.pack(">BIB", sb.EDGE_CHECKS, k, 3) + b"\x05\xff\x06")
        self.assertEqual([1 in h.relay.hashes.get(4 * (k + i), {}) for i in range(3)], [True, False, True])

    def test_a_check_far_ahead_or_a_cut_tail_is_not_kept(self):
        ls = self.game(("A", "B"))
        self.play(5)
        h, p = ls[0].ls, self.peer(ls[0], "B")
        n = len(h.relay.hashes)
        h.state_checks.on_checks(p, 1, sb.struct.pack(">BIB", sb.EDGE_CHECKS, 0xFFFFFFFE, 200) + bytes(200))
        self.assertEqual(len(h.relay.hashes), n)
        self.assertLess(h.relay.check_at[1], h.relay.frame_now() + sb.LS_KEEP)      # nor counts as sent: that console would
        h.state_checks.tail(p, self.clock())                                             # never be named as one that stopped
        for tail in (b"", b"\x01", b"\x09" * 20, sb.struct.pack(">BIB", sb.EDGE_CHECKS, 0, 9) + b"\0"):
            h.state_checks.on_checks(p, 1, tail)
        self.assertEqual(h.state_checks.due, set())

    def test_the_page_says_it(self):
        h = sb.Companion.__new__(sb.Companion)
        ls = self.game(("A", "B"), old=("B",))
        self.play(20)
        h.L = ls[0]
        h.H = type("H", (), dict(title_for=lambda s, g: "BM"))()
        h._title = lambda g: "BM"
        out = h._health()[0]
        self.assertIsNone(out["desyncs"])
        self.assertIn("not compared: seat 1, seat 2 (no checks from B)", out["checks"])


class Refused(Game):
    def refuse(self, watch=()):
        ls = self.room(("A", "B", "FARKUS2"), watch)
        a = ls[0]
        for l in ls:
            p = [p for p in l.peers.values() if p.name == "FARKUS2"]
            if p:
                p[0].ver = sb.PER_PLAYER_VERSION - 1
        return ls, a

    def test_a_seated_players_old_helper_is_named(self):
        for watch in ((), ("FARKUS2",)):
            ls, a = self.refuse(watch)
            self.assertEqual(a.rooms.host_start.press(), (sb.E_OLD_HELPER, 0))
            r = a.rooms.room()
            self.assertEqual((r.phase, r.start, r.count_end), (sb.PH_IDLE, None, None))
            self.assertEqual(a.news.now()[1], "FARKUS2's DreamPi or PC is too old for Per player: update it, or "
                                                    "pick another delay choice")
            self.assertEqual(a.news.now(short=True)[1], "Update FARKUS2's DreamPi or PC")        # its Saturn's
            self.advance(2.0)
            self.assertEqual(ls[1].rooms.room().news[1], "Update FARKUS2's DreamPi or PC")
            a.rooms.set_delay_mode(sb.DM_ADAPTIVE)
            self.assertEqual(a.rooms.host_start.press()[0], 0)
            self.tearDown()
            self.setUp()

    def test_two_old_ones_are_both_named(self):
        ls, a = self.refuse()
        for p in a.peers.values():
            p.ver = sb.PER_PLAYER_VERSION - 1
        self.assertEqual(a.rooms.host_start.press(), (sb.E_OLD_HELPER, 0))
        self.assertRegex(a.news.now()[1], r"^\w+'s and \w+'s DreamPi or PC are too old for Per player: update them, ")

    def test_the_mode_picked_while_the_start_counts_down(self):
        ls, a = self.refuse()
        a.rooms.set_delay_mode(sb.DM_ADAPTIVE)
        was, sb.START_COUNT_S = sb.START_COUNT_S, 5.0
        self.addCleanup(setattr, sb, "START_COUNT_S", was)
        self.assertEqual(a.rooms.host_start.press()[0], 0)
        a.rooms.set_delay_mode(sb.DM_EDGE)
        self.advance(6.0)
        self.assertEqual((a.rooms.room().phase, a.rooms.room().count_end), (sb.PH_IDLE, None))
        self.assertIn("FARKUS2", a.news.now(short=True)[1])

    def test_the_short_line_fits_the_rooms_news_with_the_longest_name(self):
        self.assertLessEqual(len(sb._old_lines("N" * 12)[1]), sb.NEWS_MAX)


class NotLinked(Game):
    """Two guests whose helpers have no link to each other: each sends its pads to the other in Per player, or, when
    neither is too old for it, to the host, which passes them on (test_edge_via)."""

    def apart(self, watch=(), mode=None, one_way=False, old="C"):
        ls = self.room(("A", "B", "C"), watch, mode)
        a = ls[0]
        for l in ls:
            if l.name in old:
                l.xcaps &= ~sb.X_VIA
        self.advance(sb.INFO_S + 0.5)
        self.names = dict((p.name, p) for p in a.peers.values())
        for x, y in (("B", "C"), ("C", "B"))[:1 if one_way else 2]:
            self.names[x].members = self.names[x].members - {self.names[y].hid}
        return ls, a

    def test_the_start_is_refused_and_names_the_two(self):
        for watch in ((), ("C",)):
            ls, a = self.apart(watch)
            self.assertEqual(a.rooms.host_start.press(), (sb.E_NOT_LINKED, 0))
            r = a.rooms.room()
            self.assertEqual((r.phase, r.start, r.count_end), (sb.PH_IDLE, None, None))
            self.assertRegex(a.news.now()[1], "^(B and C|C and B) are not linked to each other, and C's DreamPi or "
                                                    "PC is too old for Per player without that: update it, wait a few "
                                                    "seconds, or pick another delay choice$")
            self.assertRegex(a.news.now(short=True)[1], "^(B and C|C and B) not linked$")
            a.rooms.set_delay_mode(sb.DM_ADAPTIVE)
            self.assertEqual(a.rooms.host_start.press()[0], 0)
            self.tearDown()
            self.setUp()

    def test_with_new_helpers_the_start_stands(self):
        ls, a = self.apart(old="")
        self.assertEqual(a.rooms.host_start.press()[0], 0)
        self.assertEqual(a.rooms.room().dmode, sb.DM_EDGE)

    def test_the_lockstep_host_is_the_one_that_has_to_pass_them_on(self):
        ls, a = self.apart(old="")
        b, c = ls[1].hid, ls[2].hid
        self.assertIsNone(a.rooms.who_plays.apart([b, c], a.hid))
        self.assertIsNotNone(a.rooms.who_plays.apart([b, c], b))                 # A sits out: B would run it, with no link to C
        line, _, old = a.rooms.who_plays.apart_line(a.rooms.room(), (b, c), b)
        self.assertEqual((line, old), ("B and C are not linked to each other", None))
        self.assertIsNone(a.rooms.who_plays.apart([b, c], b"\7" * 8))            # someone linked to both
        self.names["A2"] = p = self.names["B"].__class__.__new__(self.names["B"].__class__)
        p.__dict__.update(self.names["B"].__dict__, hid=b"\7" * 8, xflags=0)
        a.peers[p.hid] = p
        self.assertIsNotNone(a.rooms.who_plays.apart([b, c], p.hid))             # ... but too old to pass pads on
        del a.peers[p.hid]

    def test_a_link_only_one_of_them_has_said_yet_is_one(self):
        ls, a = self.apart(one_way=True)
        self.assertEqual(a.rooms.host_start.press()[0], 0)

    def test_once_they_are_linked_the_start_stands(self):
        ls, a = self.apart()
        self.assertEqual(a.rooms.host_start.press()[0], sb.E_NOT_LINKED)
        self.advance(sb.INFO_S + 1)                                     # both say it in their next INFO
        self.assertEqual(a.rooms.host_start.press()[0], 0)

    def test_the_host_and_a_member_who_does_not_play_are_no_matter(self):
        ls, a = self.apart()
        for p in (self.names["B"], self.names["C"]):
            p.members = p.members | {self.names["B"].hid, self.names["C"].hid} - {p.hid}
            p.members = p.members - {a.hid}
        self.assertIsNone(a.rooms.who_plays.apart([l.hid for l in ls], a.hid))
        self.names["B"].members = None                                  # a helper that never says its links
        self.names["C"].members = set()
        self.assertIsNone(a.rooms.who_plays.apart([l.hid for l in ls], a.hid))

    def test_the_short_line_fits_the_rooms_news_with_the_longest_names(self):
        ls, a = self.apart()
        a.rooms.name_of = lambda h, r=None: "N" * 12
        a.rooms.host_start.press()
        self.assertTrue(a.news.now(short=True)[1].endswith("not linked"))
        self.assertLessEqual(len(a.news.now(short=True)[1]), sb.NEWS_MAX)


class Dropped(Game):
    def silent(self, secs, up=True, down=True, names=("A", "B")):
        ls = self.game(names)
        self.play(5)
        a, b = ls[0], ls[1]
        real = [l._send for l in ls]
        if up:
            b._send = lambda *x: None
        if down:
            for l in ls:
                if l is not b:
                    l._send = (lambda s: lambda t, body, p: None if p.name == "B" else s(t, body, p))(l._send)
        self.play(secs)
        for l, s in zip(ls, real):
            l._send = s
        self.play(10)
        return ls

    def test_a_seat_dropped_while_its_helper_was_silent_leaves_and_the_host_plays_on(self):
        for names in (("A", "B"), ("A", "B", "C")):
            ls = self.silent(5, names=names)
            self.assertIsNone(ls[1].ls.sid)
            self.assertIsNotNone(self.cons[1].reset_at)             # its console is sent back, not left waiting
            run = self.cons[0].run
            self.play(3)
            self.assertGreater(self.cons[0].run, run + 60)
            self.assertEqual(ls[0].ls.relay.desync, 0)
            self.tearDown()
            self.setUp()

    def test_a_seat_silent_for_less_than_the_drop_plays_on(self):
        ls = self.silent(2)
        self.assertIsNotNone(ls[1].ls.sid)
        self.assertEqual((ls[0].ls.relay.desync, ls[0].ls.relay.unchecked()), (0, {}))

    def test_entries_the_host_did_not_resend_drop_us_only_after_3_s(self):
        host, seat = sb.EdgeSession(0, 2, 6, host=True), sb.EdgeSession(1, 2, 6)
        for r in range(8):
            host.own(r, 0)
            seat.own(r, 0)
        seat.receive(host.send(0.0), 0.0)
        host.receive(seat.send(0.0), 0.0)
        body = lambda n: sb.edge_pack(dict(seat=0, first=0, pads=[], have=[5, 5], horizon=60, budget=None,     # noqa: E731
                                           nsched=n, s0=n, sched=[], relay=[]), 1)
        seat.receive(body(5), 10.0)                 # it lacks entries 2-4, and they are not in it
        self.assertFalse(seat.cut_off(10.0))
        self.assertFalse(seat.cut_off(10.0 + sb.LS_LOST_S - 0.1))
        self.assertTrue(seat.cut_off(10.0 + sb.LS_LOST_S))
        seat.receive(body(2), 12.0)                 # back in time: the host counts it in again
        self.assertFalse(seat.cut_off(20.0))

    def test_a_watcher_back_from_a_silence_plays_on(self):
        ls = self.game(("A", "W", "B"), watch=("W",))
        self.play(5)
        real = ls[1]._send
        ls[1]._send = lambda *x: None
        self.play(5)
        ls[1]._send = real
        self.play(10)
        self.assertIsNotNone(ls[1].ls.sid)


class CutOff(unittest.TestCase):
    """EdgeSession.cut_off: a seat is cut off once the host has gone LS_LOST_S without resending the schedule entries
    the seat lacks, and no sooner: entries that come in that time, and it plays on."""

    def pair(self):
        host = sb.EdgeSession(0, 2, 8, host=True)
        peer = sb.EdgeSession(1, 2, 8, host_seat=0)
        for r in range(100):
            host.own(r, 1)
            peer.own(r, 2)
        peer.receive(host.send(0.0), 0.0)
        host.receive(peer.send(0.0), 0.0)
        return host, peer

    def past_ours(self, host, peer, now):
        """The host's packet with its entries starting past the ones the seat holds: it has stopped resending them."""
        m = sb.edge_unpack(host.send(now), 2, 1)
        m["sched"], m["s0"], m["nsched"] = [], len(peer.sched) + 1, len(peer.sched) + 1
        peer.receive(sb.edge_pack(m, 1), now)

    def test_a_seat_is_cut_off_only_after_the_entries_stayed_away_that_long(self):
        host, peer = self.pair()
        self.assertFalse(peer.cut_off(1.0))
        self.past_ours(host, peer, 10.0)
        self.assertFalse(peer.cut_off(10.0))
        self.assertFalse(peer.cut_off(10.0 + sb.LS_LOST_S - 0.01))
        self.past_ours(host, peer, 11.0)                    # the same again starts no new count
        self.assertTrue(peer.cut_off(10.0 + sb.LS_LOST_S))

    def test_entries_that_come_in_time_and_the_seat_plays_on(self):
        host, peer = self.pair()
        self.past_ours(host, peer, 10.0)
        peer.receive(host.send(11.0), 11.0)                 # the host's own packet: its entries from the ones we hold
        self.assertFalse(peer.cut_off(10.0 + sb.LS_LOST_S))
        self.assertFalse(peer.cut_off(60.0))


if __name__ == "__main__":
    unittest.main()
