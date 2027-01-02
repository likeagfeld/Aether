#!/usr/bin/env python3
"""The lobby on a simulated internet: many Links in one process, each behind a NAT (households share one public
address), the matchmaker as measured (test_e2e.Matchmaker's rules, no HTTP), a fake clock.
/usr/bin/python3 -m unittest -v test_lobby"""

import collections
import importlib.util
import ipaddress
import os
import random
import re
import select
import shutil
import struct
import subprocess
import tempfile
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
SB = os.path.join(REPO, "sb")                                   # the switchboard's code
SUT = os.environ.get("SBHELPER_UNDER_TEST") or os.path.join(REPO, "helper", "sbhelper.py")
_spec = importlib.util.spec_from_file_location("sbhelper", SUT)
sb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sb)
sb.START_COUNT_S = 0          # a room's Start loads at once here; test_room_rules.Countdown runs the countdown
import test_e2e  # noqa: E402

GAME_A, GAME_B = 0xA007FED9, 0x299ABC16
with open(os.path.join(SB, "sbc.h")) as _f:
    SBC_VERSION = int(re.search(r"#define SB_VERSION\s+(\d+)", _f.read()).group(1))    # what the discs' HELLO says
CAP = 20                    # the agreed link cap, written out so a changed MAX_PEERS fails here


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class Net:
    """Full-cone NATs that keep the port: outside a household a node is (public ip, its port); inside, its LAN
    address. A broadcast reaches the sender's household on that port. home=True is a home router instead: a second
    node on one port gets another public port, a packet from outside passes only once the node has sent to that
    address (port-restricted), and nothing hairpins."""

    def __init__(self, home=False):
        self.nodes = []
        self.down = set()
        self.home = home

    def deliver(self, src, data, dst):
        if src in self.down:
            return
        if dst[0] == "255.255.255.255":
            for n in self.nodes:
                if n is not src and n.pub == src.pub and n.port == dst[1] and n not in self.down:
                    n.inbox.append((data, src.lan))
            return
        if self.home and dst[0] != src.pub:
            src.opened.add(dst)
        for n in self.nodes:
            if n in self.down or n is src:
                continue
            if n.pub == dst[0] and n.ext == dst[1]:
                if self.home and (n.pub == src.pub or (src.pub, src.ext) not in n.opened):
                    return
                n.inbox.append((data, src.lan if n.pub == src.pub else (src.pub, src.ext)))
                return
            if n.lan == dst and n.pub == src.pub:
                n.inbox.append((data, src.lan))
                return


class Sock:
    def __init__(self, net, pub, lan_ip, port):
        self.net, self.pub, self.port, self.lan = net, pub, port, (lan_ip, port)
        taken = {n.ext for n in net.nodes if n.pub == pub}
        self.ext = port if port not in taken or not net.home else 49546 + len(taken)
        self.opened = set()
        self.inbox = collections.deque()
        net.nodes.append(self)

    def sendto(self, data, addr):
        self.net.deliver(self, bytes(data), tuple(addr))

    def recvfrom(self, n):
        if not self.inbox:
            raise BlockingIOError()
        return self.inbox.popleft()

    def getsockname(self):
        return self.lan

    def close(self):
        if self in self.net.nodes:
            self.net.nodes.remove(self)


class LocalMM(test_e2e.Matchmaker):
    """The measured rules without the HTTP server; calls are logged with the fake clock."""

    def __init__(self, clock):
        self.rows, self.matched, self.log, self.expire, self.clock, self.seq = {}, {}, [], self.EXPIRE_S, clock, 0

    def _q(self, **q):
        q["t"] = self.clock()
        self.log.append(q)
        return self.answer(q)

    @staticmethod
    def _opp(r, want):
        if r.get("status") != want:
            return None
        return sb.ip_from12(r["opponent ip_address"][0]), int(r["opponent ip_address"][1])

    def wait(self, room, ip, port):
        return self._q(action="wait", gameID=room, client_ip=sb.ip12(ip), port=str(port))["status"] == \
            "waiting for a match"

    def status(self, room, ip):
        return self._opp(self._q(action="status", gameID=room, client_ip=sb.ip12(ip)), "matched")

    def match(self, room, ip, port):
        return self._opp(self._q(action="match", gameID=room, client_ip=sb.ip12(ip), port=str(port)), "found opponent")

    def timeout(self, room, ip):
        self._q(action="timeout", gameID=room, client_ip=sb.ip12(ip))

    def waiting(self, room="-1"):
        """Client IPs findable in room now, oldest first."""
        now = self.clock()
        return [sb.ip_from12(k) for _, k in sorted((r[3], k) for k, r in self.rows.items()
                                                    if r[0] == room and now - r[2] < self.expire)]


class Lobby(unittest.TestCase):
    def setUp(self):
        random.seed(7)
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.clock = Clock()
        self.wall = lambda: 1.7e9 + self.clock.t
        self.net = Net()
        self.mm = LocalMM(self.clock)
        self.all = []

    def tearDown(self):
        for l in self.all:
            l.close()

    def make(self, name, pub=None, lan=None, port=20011, game=GAME_A, online=True, stagger=1.0, hid=None):
        n = len(self.all) + 1
        pub = pub or "198.51.100.%d" % n
        lan = lan or "192.168.%d.%d" % (n, 10 + n)
        sock = Sock(self.net, pub, lan, port)
        l = sb.Links(port=port, clock=self.clock, wall=self.wall, broadcast_ports=(20011, 20012, 20013), lobby=True,
                     udp=sock, mm_sync=True, matchmaker=self.mm, stun=None)
        getattr(l, "finder", l).stun_host = None                    # an older helper has none (test_room_versions)
        if hasattr(l, "line"):      # its Saturn has said how long its own line takes (linkrtt.h)
            l.line.ms = 100
        else:
            l.line_ms = 100         # an older helper (test_room_versions)
        if hid is not None:
            l.hid = hid if isinstance(hid, bytes) else bytes([hid]) * 8     # the lowest linked id is the door
        l.ext = (pub, sock.ext)
        l.sock, l.name = sock, name
        l.set_local(name=name, game=game, title="T " + name, where=sb.W_SWITCHBOARD)
        if online:
            l.presence.set_here(True) if hasattr(l, "presence") else l.set_present(True)     # an older helper
        self.all.append(l)
        if stagger:
            self.advance(stagger)
        return l

    def step(self, dt=0.25, skip=()):
        self.clock.t += dt
        for l in list(self.all):
            if l in skip:
                l.sock.inbox.clear()
                continue
            events = l.finder.take_events if hasattr(l, "finder") else l._events    # an older helper (test_room_versions)
            events()
            l.on_readable(l.udp)
            l.tick()
            events()

    def advance(self, secs, dt=0.25, skip=()):
        end = self.clock.t + secs
        while self.clock.t < end:
            self.step(dt, skip)

    def until(self, cond, secs, what, dt=0.25):
        end = self.clock.t + secs
        while self.clock.t < end:
            self.step(dt)
            if cond():
                return self.clock.t
        self.fail("%s: not within %.0f s" % (what, secs))

    def linked(self, l):
        return sorted(p.name for p in l.peers.values() if p.state == "linked")

    def meshed(self, group):
        names = {l.name for l in group}
        return all(set(self.linked(l)) == names - {l.name} for l in group)

    def row(self, l, name, ver=sb.STATUS_SATURN_VERSION):
        """(where, game, mine, theirs) from l's STATE pages for the named peer, and the trailer."""
        start, total = 0, 1
        while start < total:
            body = l.view.state_body(True, 0, ver, start)
            n = body[1]
            for i in range(n):
                r = body[2 + 20 * i:22 + 20 * i]
                if r[8:20].rstrip(b"\0").decode() == name:
                    return (r[1], struct.unpack(">I", r[2:6])[0], r[6], r[7]), body[2 + 20 * n:]
            total = body[2 + 20 * n]
            start += max(n, 1)
        return None, l.view.state_body(True, 0, ver, 0)[2 + 20 * l.view.state_body(True, 0, ver, 0)[1]:]

    def requests(self, l, action=None):
        ip = sb.ip12(l.ext[0])
        return [q for q in self.mm.log if q["client_ip"] == ip and (action is None or q["action"] == action)]

    def assert_paced(self, l):
        """No two matchmaker requests closer than MM_GAP_S (timeouts excepted), status no faster than POLL_S."""
        qs = self.requests(l)
        ts = [q["t"] for q in qs if q["action"] != "timeout"]
        self.assertTrue(all(b - a >= sb.MM_GAP_S - 1e-9 for a, b in zip(ts, ts[1:])), [q["action"] for q in qs])
        st = [q["t"] for q in qs if q["action"] == "status"]
        self.assertTrue(all(b - a >= sb.POLL_S - 1e-9 for a, b in zip(st, st[1:])))
        self.assertEqual({q["gameID"] for q in qs}, {"-1"})


class Join(Lobby):
    def test_six_helpers_are_one_lobby_without_anyone_pressing_find(self):
        group = []
        for i in range(6):
            group.append(self.make("P%d" % i))
            self.advance(2.0)
        self.until(lambda: self.meshed(group), 30, "all six linked to each other")
        self.advance(60)
        self.assertTrue(self.meshed(group))
        for l in group:
            self.assertEqual((l.finder.find, l.view.lobby_state()), (None, sb.LB_IN))
            self.assert_paced(l)
            self.assertLessEqual(len(self.requests(l, "match")), 6)     # join look twice, a heal and a ladder step
        self.until(lambda: len(self.mm.waiting()) == 1, 10, "one door waits")
        # each pair was introduced once (one helper they share), never twice
        self.assertLessEqual(sum(l.stats["intro_tx"] for l in group), 2 * 15)

    def test_twenty_links_is_the_cap(self):
        group = [self.make("P%02d" % i, stagger=0.5) for i in range(CAP + 1)]
        self.until(lambda: self.meshed(group), 120, "21 helpers fully linked", dt=0.5)
        self.assertEqual({len(l.active()) for l in group}, {CAP})
        self.advance(5, dt=0.5)
        self.assertEqual(self.mm.waiting(), [])                 # every one is full: nobody waits in the room
        self.assertEqual({l.view.lobby_state() for l in group}, {sb.LB_FULL})
        late = self.make("LATE")
        self.advance(sb.HEAL_S[1] + 10, dt=0.5)
        self.until(lambda: self.mm.waiting() == [late.ext[0]], 10, "the late one waits alone", dt=0.5)
        self.assertEqual(self.linked(late), [])
        st = self.row(group[0], "P%02d" % 20)[1]
        self.assertEqual((st[0], st[2]), (CAP, sb.LB_FULL))

    def test_the_hub_leaving_changes_nothing_for_the_rest(self):
        hub = self.make("HUB")
        self.advance(3)
        rest = [self.make("P%d" % i) for i in range(4)]
        self.until(lambda: self.meshed([hub] + rest), 30, "all linked")
        hub.presence.set_online(False)                                   # GO OFFLINE on the hub
        self.advance(2)
        self.assertEqual(self.linked(hub), [])
        for x in rest:
            self.assertNotIn("HUB", self.linked(x))             # it said BYE: nobody waits 15 s for it
        self.assertTrue(self.meshed(rest))
        self.assertNotIn(hub.ext[0], self.mm.waiting())
        self.advance(sb.LOSS_S + 5)
        self.assertTrue(self.meshed(rest))
        late = self.make("LATE")
        self.until(lambda: self.meshed(rest + [late]), 30, "a newcomer still meets everyone")
        self.assertEqual(hub.view.lobby_state(), sb.LB_OFFLINE)

    def test_two_lobbies_that_formed_at_once_merge(self):
        a, b = self.make("A", stagger=0), self.make("B", stagger=0)    # both look in one tick: nobody waits yet
        self.step()
        self.assertEqual(self.linked(a), [])
        c, d = self.make("C"), self.make("D")
        self.until(lambda: self.meshed([a, b, c, d]), sb.HEAL_S[1] + 30, "one lobby after the early look")

    def test_a_dead_helpers_entry_is_skipped(self):
        ghost = self.make("GHOST")
        self.until(lambda: self.mm.waiting(), 10, "the ghost waits")
        self.assertEqual(self.mm.waiting(), [ghost.ext[0]])
        self.net.down.add(ghost.sock)                           # it dies; its entry stays (about 15 minutes)
        self.all.remove(ghost)
        live = self.make("LIVE")
        self.advance(sb.CANDIDATE_S + 3)
        new = self.make("NEW")
        self.until(lambda: self.meshed([live, new]), sb.CANDIDATE_S + 15, "the newcomer looks past the ghost")
        self.assertGreaterEqual(len(self.requests(live, "match")), 2)

    def test_rewait_is_rare_and_the_entry_never_expires(self):
        a = self.make("A")
        a.presence.touch_counts = False                      # untouched for 40 minutes would leave the lobby
        self.advance(40 * 60, dt=1.0)
        waits = self.requests(a, "wait")
        # a lone helper's heal finds only itself, so the heal ladder (MERGE_S, MERGE_STEPS) looks again a few times
        # (each look pops our entry: one more wait) and then stops; after it, waits are the rare refresh alone
        ladder = sb.HEAL_S[1] + sum(sb.MERGE_S[1] * 2 ** k + 30 for k in range(sb.MERGE_STEPS))
        self.assertLessEqual(len(waits), 2 + sb.MERGE_STEPS + 40 * 60 / sb.REWAIT_S[0])
        late = [w for w in waits if w["t"] - waits[0]["t"] > ladder]
        gaps = [y["t"] - x["t"] for x, y in zip(late, late[1:])]
        self.assertTrue(all(g >= sb.REWAIT_S[0] - sb.POLL_S for g in gaps), gaps)
        self.assertTrue(all(g < LocalMM.EXPIRE_S - 60 for g in gaps), gaps)
        self.assertEqual(self.mm.waiting(), [a.ext[0]])
        self.assert_paced(a)
        b = self.make("B")
        self.until(lambda: self.meshed([a, b]), 15, "found after 40 minutes")


class Door(Lobby):
    """One door per lobby: only one member keeps a waiting entry; when it goes, the next in line waits at once."""

    def six(self):
        group = [self.make("P%d" % i, stagger=2.0) for i in range(6)]
        self.until(lambda: self.meshed(group), 30, "all six linked")
        self.advance(sb.HEAL_S[1] + 20)
        return group

    def door(self, group):
        self.until(lambda: len(self.mm.waiting()) == 1, 10, "one waiter")
        return next(l for l in group if l.ext[0] == self.mm.waiting()[0])

    def test_a_six_helper_lobby_has_one_waiter(self):
        group = self.six()
        d = self.door(group)
        self.assertIs(d, min(group, key=lambda l: l.hid))
        seen, n = [], len(self.mm.log)
        for _ in range(240):
            self.step(0.5)
            seen.append(self.mm.waiting())
            self.assertEqual([l.name for l in group if l.lobby.door], [d.name])
        self.assertTrue(all(w in ([], [d.ext[0]]) for w in seen), seen)
        # a heal's pop lasts to the door's status; two members' heals may take two entries in a row
        popped, gone = None, []
        for q in self.mm.log[n:] + [dict(action="wait", t=self.clock())]:
            if q["action"] == "match" and popped is None:
                popped = q["t"]
            elif q["action"] == "wait" and popped is not None:
                gone.append(q["t"] - popped)
                popped = None
        self.assertLessEqual(max(gone), sb.POLL_S + 2 * sb.MM_GAP_S)
        for l in group:
            self.assert_paced(l)

    def test_the_door_leaving_hands_over_within_seconds(self):
        group = self.six()
        d = self.door(group)
        d.presence.set_online(False)
        rest = [l for l in group if l is not d]
        self.until(lambda: len(self.mm.waiting()) == 1 and self.mm.waiting()[0] != d.ext[0], 5, "the next door")
        self.advance(30)
        self.door(rest)

    def test_a_silent_door_is_replaced_within_seconds(self):
        group = self.six()
        d = self.door(group)
        self.net.down.add(d.sock)                               # it dies; its entry stays (about 15 minutes)
        self.all.remove(d)
        rest = [l for l in group if l is not d]
        live = lambda: [ip for ip in self.mm.waiting() if ip != d.ext[0]]
        self.until(lambda: len(live()) == 1, 8, "the next door waits")
        self.advance(30)
        self.assertEqual(len(live()), 1, live())

    def test_a_newcomer_finds_the_lobby_after_the_door_leaves(self):
        for gone in ("bye", "silent"):
            self.tearDown()
            self.setUp()
            group = self.six()
            d = self.door(group)
            if gone == "bye":
                d.presence.set_online(False)
            else:
                self.net.down.add(d.sock)
            self.all.remove(d)
            rest = [l for l in group if l is not d]
            self.advance(10)
            late = self.make("LATE", pub="198.51.100.77")
            self.until(lambda: self.meshed(rest + [late]), sb.CANDIDATE_S + 20, "a newcomer meets everyone (%s)" % gone)


class StandDown(Lobby):
    """A helper that is no longer the door reads its status once more and gives its entry up: whoever is handed the
    entry after that status is never answered, so its timeout follows at once."""

    def scene(self):
        b = self.make("B", hid=2, stagger=0)
        self.advance(60)                                    # alone: its looks are over, it waits, it is the door
        self.assertTrue(b.lobby.door and b.lobby.entry and b.lobby.phase == "listen")
        a = self.make("A", hid=1, stagger=0)                # a lower id: the new door
        self.until(lambda: self.linked(a) == ["B"], 5, "A joined B")
        d = self.make("D", hid=4, stagger=0)                # takes A's entry, so that B's is the oldest again
        self.until(lambda: "timeout" in b.lobby.mm_plan, 15, "B stands down")
        return a, b, d

    def newcomer(self):
        c = self.make("C", hid=3, stagger=0)
        self.until(lambda: self.linked(c), sb.POLL_S + sb.MM_GAP_S + 1, "the newcomer linked to anyone")

    def test_a_newcomer_right_after_the_last_status_is_linked_as_fast_as_any_other(self):
        a, b, d = self.scene()
        self.until(lambda: "status" not in b.lobby.mm_plan, 5, "B's last status")
        self.assertEqual(self.mm.waiting()[0], b.ext[0])    # its entry is still there, and the oldest
        self.newcomer()

    def test_a_newcomer_after_the_timeouts_is_linked(self):
        a, b, d = self.scene()
        self.until(lambda: not any(x.lobby.entry or x.lobby.mm_plan for x in (b, d)), 10, "the timeouts of B and D")
        self.newcomer()

    def test_a_newcomer_just_before_the_last_status_is_called(self):
        a, b, d = self.scene()
        b.lobby.next_status = self.clock.t + 1.0
        self.assertEqual(self.mm.match("-1", "192.0.2.9", 5000), b.ext)
        self.until(lambda: not b.lobby.entry, 3, "B's timeout")
        self.assertEqual([c.addr for c in b.contact.cands], [("192.0.2.9", 5000)])

    def test_the_entry_is_moved_at_the_usual_pace(self):
        """A mapping that moved: timeout, then wait. Nobody has read the status there, and there is no hurry."""
        a = self.make("A", stagger=0)
        self.advance(60)
        self.until(lambda: self.requests(a)[-1]["t"] == self.clock.t, 10, "a request just now")
        a.lobby.mm_plan = ["timeout", "wait"]
        self.advance(5)
        t = [q["t"] for q in self.requests(a)][-4:]
        self.assertEqual([q["action"] for q in self.requests(a)][-4:-1], ["status", "timeout", "wait"])
        self.assertTrue(all(y - x >= sb.MM_GAP_S for x, y in zip(t, t[1:])), t)

    def test_with_a_slow_matchmaker_one_round_trip_is_left(self):
        way, queue = 0.3, []                                # an answer takes 0.3 s to come, a request to get there

        def slow(l):
            def run(op, args):
                queue.append((self.clock.t + way, l, op, args))
            l.lobby._mm_run = run

        def step(dt=0.05, skip=()):
            Lobby.step(self, dt, skip)
            for x in [x for x in queue if x[0] <= self.clock.t]:
                queue.remove(x)
                t, l, op, args = x
                if op == "answer":
                    l.finder.post("mm", *args)
                else:
                    r = getattr(self.mm, op)(l.room, *args)
                    queue.append((self.clock.t + way, l, "answer", (op, args, True, r)))
        a, b, d = self.scene()
        for l in (a, b, d):
            slow(l)
        self.step = step
        self.until(lambda: not b.lobby.entry, 5, "B's timeout", dt=0.05)
        t = {q["action"]: q["t"] for q in self.requests(b)[-2:]}
        self.assertEqual(set(t), {"status", "timeout"})
        self.assertLess(t["timeout"] - t["status"], 2 * way + 0.15)


class SplitMM(LocalMM):
    """LocalMM whose match pops only waiters of the asker's own group while `wall` is set: the queue order a cold start
    can produce (every early look finds a member of its own cluster), made on purpose."""

    def __init__(self, clock):
        super().__init__(clock)
        self.wall = None            # client ip12 -> group, or None: the measured rules alone

    def answer(self, q):
        if not self.wall or q.get("action") != "match":
            return super().answer(q)
        mine = self.wall.get(q.get("client_ip"))
        hidden = {k: r for k, r in self.rows.items() if self.wall.get(k) != mine}
        for k in hidden:
            del self.rows[k]
        try:
            return super().answer(q)
        finally:
            self.rows.update(hidden)


class Split(Lobby):
    """Two cliques that each look complete (their looks popped only their own members) merge through the heal ladder,
    not only at the REWAIT_S refresh."""

    MERGE_S = 120.0

    def setUp(self):
        super().setUp()
        self.mm = SplitMM(self.clock)

    def groups(self, stagger):
        self.mm.wall = {}
        out = {"x": [], "y": []}
        for g in ("x", "y"):
            for i in range(3):
                l = self.make("%s%d" % (g.upper(), i), stagger=0)
                self.mm.wall[sb.ip12(l.ext[0])] = g             # walled before its first look
                out[g].append(l)
                if stagger:
                    self.advance(stagger)
        return out["x"], out["y"]

    def assert_merges(self, x, y):
        everyone = x + y
        self.assertTrue(self.meshed(x) and self.meshed(y), [self.linked(l) for l in everyone])
        self.assertEqual([self.linked(l) for l in x], [sorted({"X0", "X1", "X2"} - {l.name}) for l in x])
        now = self.clock.t
        doors = [l for l in everyone if l.lobby.entry]
        self.assertEqual(sorted(l.name[0] for l in doors), ["X", "Y"], [l.name for l in doors])    # one per clique
        self.assertTrue(all(l.lobby.phase == "listen" and l.lobby.heal_at is None and not l.lobby.need_heal for l in everyone),
                        [(l.name, l.lobby.phase, l.lobby.entry, l.lobby.heal_at, l.lobby.need_heal) for l in everyone])
        self.assertGreater(min(l.lobby.next_rewait for l in doors) - now, self.MERGE_S)   # the refresh is not what merges
        self.assertEqual(sorted(self.mm.waiting()), sorted(l.ext[0] for l in doors))
        self.mm.wall = None                                     # one room again: every waiter is findable
        n = len(self.mm.log)
        self.advance(self.MERGE_S, dt=0.5)
        matches = [q for q in self.mm.log[n:] if q["action"] == "match"]
        self.assertTrue(self.meshed(everyone),
                        "two cliques %.0f s after both are findable; match requests since: %d; refresh in %.0f-%.0f s; "
                        "links: %s" % (self.MERGE_S, len(matches),
                                       min(l.lobby.next_rewait for l in everyone) - self.clock.t,
                                       max(l.lobby.next_rewait for l in everyone) - self.clock.t,
                                       {l.name: self.linked(l) for l in everyone}))

    def test_two_settled_cliques_merge_before_the_refresh(self):
        x, y = self.groups(stagger=1.0)
        self.until(lambda: self.meshed(x) and self.meshed(y), 60, "each group of three linked")
        self.advance(sb.HEAL_S[1] + 10, dt=0.5)                # their heal looks done: all listening, waiting
        self.assert_merges(x, y)

    def test_helpers_that_join_in_one_tick_are_one_lobby(self):
        """The cold start, by the measured rules alone (no wall): helpers whose looks and heal looks fall in the same
        tick pop their own entries; the heal ladder merges most such starts within MERGE_S. Seeds 0-9 (and the helper
        ids drawn from them) are pinned, each within 120 s."""
        split = []
        for n in (2, 3, 6):
            for seed in range(10):
                self.tearDown()
                self.setUp()
                self.mm.wall = None
                random.seed(seed)
                group = [self.make("P%d" % i, stagger=0, hid=random.getrandbits(64).to_bytes(8, "big"))
                         for i in range(n)]
                self.advance(self.MERGE_S, dt=0.5)
                if not self.meshed(group):
                    acts = [q["action"] for q in self.mm.log if q["action"] != "status"]
                    last = max(q["t"] for q in self.mm.log if q["action"] == "match") - 1000.0
                    split.append("%d helpers, seed %d: links %s; last match at %.1f s; %s; refresh in %.0f-%.0f s" % (
                        n, seed, {l.name: self.linked(l) for l in group}, last, " ".join(acts),
                        min(l.lobby.next_rewait for l in group) - self.clock.t,
                        max(l.lobby.next_rewait for l in group) - self.clock.t))
        self.assertEqual(split, [], "\n".join(split))


class Alone(Lobby):
    """Helpers that arrived together took their own entries in the same moment: each alone, they look again after
    ALONE_S, ALONE_TRIES times, then after MERGE_S as ever. A lobby that is up, and who joins it, see none of it."""

    def heal_after(self, secs):
        """Every heal look of this test comes this long after its wait: two that waited together collide."""
        self.addCleanup(setattr, sb, "HEAL_S", sb.HEAL_S)
        sb.HEAL_S = (secs, secs)

    def waits_to_looks(self, l, since=0.0):
        """Seconds from each of l's waits to the match that followed it."""
        out, wait = [], None
        for q in self.requests(l):
            if q["action"] == "wait" and q["t"] >= since:
                wait = q["t"]
            elif q["action"] == "match" and wait is not None:
                out.append(q["t"] - wait)
                wait = None
        return out

    def assert_gaps(self, gaps, *ranges):
        self.assertGreaterEqual(len(gaps), len(ranges), gaps)
        for g, (lo, hi) in zip(gaps, ranges):
            self.assertTrue(lo <= g <= hi, "%.2f is not in %.1f-%.1f: %s" % (g, lo, hi, gaps))

    HEAL = (sb.HEAL_S[0], sb.HEAL_S[1] + sb.POLL_S + 2 * sb.MM_GAP_S)       # a status on its POLL_S step comes first
    AGAIN = (sb.ALONE_S[0], sb.ALONE_S[1] + 1.0)                            # none does here

    @staticmethod
    def merge(k):
        return sb.MERGE_S[0] * 2 ** k - 2, sb.MERGE_S[1] * 2 ** k + sb.POLL_S + 2 * sb.MM_GAP_S

    def test_two_that_looked_at_once_link_without_the_ladder(self):
        self.heal_after(8.0)
        took = []
        for seed in range(10):
            self.tearDown()
            Lobby.setUp(self)
            random.seed(seed)
            a, b = self.make("A", stagger=0, hid=1), self.make("B", stagger=0, hid=2)
            t0 = self.clock.t
            took.append(self.until(lambda: self.meshed([a, b]), 200, "linked") - t0)
            self.assert_paced(a)
            self.assert_paced(b)
        self.assertGreater(min(took), 20)                           # the first heal looks did collide
        self.assertGreaterEqual(sum(t < 40 for t in took), 8, took)

    def test_alone_it_looks_again_three_times_then_as_ever(self):
        a = self.make("A")
        a.presence.touch_counts = False
        self.advance(15 * 60)
        self.assert_gaps(self.waits_to_looks(a), self.HEAL, *[self.AGAIN] * 3, self.merge(0), self.merge(1),
                         self.merge(2), (sb.REWAIT_S[0], sb.REWAIT_S[1] + sb.POLL_S + 2))
        self.assert_paced(a)
        self.assertEqual(self.mm.waiting(), [a.ext[0]])

    def test_the_first_heal_look_reads_its_entry_on_the_status_step(self):
        a = self.make("A")
        self.until(lambda: a.lobby.heal_at is not None, 20, "its first wait")
        waited = self.requests(a, "wait")[-1]["t"]
        a.lobby.heal_at = waited + 7.0                                    # between the steps at 6 s and 9 s
        self.advance(12.0)
        self.assertGreaterEqual(self.requests(a, "match")[2]["t"] - waited, 3 * sb.POLL_S + sb.MM_GAP_S)

    def test_the_look_again_does_not_wait_for_the_status_step(self):
        a = self.make("A")
        self.until(lambda: a.lobby.alone_n == 1 and a.lobby.entry, 40, "its wait is back")
        waited = self.requests(a, "wait")[-1]["t"]
        a.lobby.heal_at = waited + 4.5
        self.advance(6.0)
        self.assertLessEqual(self.requests(a, "match")[-2]["t"] - waited, 5.0)

    def test_an_entry_another_took_is_read_at_once_and_is_no_look_of_its_own(self):
        a = self.make("A")
        self.until(lambda: a.lobby.alone_n == 1 and a.lobby.entry, 40, "its wait is back")
        waited = self.requests(a, "wait")[-1]["t"]
        a.lobby.heal_at = waited + 4.5
        self.advance(4.0)                                           # past the status at 3 s
        self.assertEqual(self.mm.match("-1", "192.0.2.9", 5000), a.ext)
        self.advance(3.0)
        self.assertEqual([c.addr for c in a.contact.cands], [("192.0.2.9", 5000)])
        self.assertEqual(a.lobby.alone_n, 1)

    def test_a_new_lobby_entry_counts_afresh(self):
        a = self.make("A")
        self.until(lambda: a.lobby.alone_n == sb.ALONE_TRIES, 80, "all used")
        a.presence.set_online(False)
        self.advance(3.0)
        a.presence.set_online(True)
        t = self.clock.t
        self.advance(90)
        self.assert_gaps(self.waits_to_looks(a, t), self.HEAL, *[self.AGAIN] * 3)

    def test_alone_again_after_a_link_counts_afresh(self):
        a = self.make("A", hid=2)
        self.until(lambda: a.lobby.alone_n == sb.ALONE_TRIES, 80, "all used")
        b = self.make("B", hid=1)                                   # the door: A's entry goes
        self.until(lambda: self.meshed([a, b]) and not a.lobby.entry, 40, "linked, B waits")
        self.advance(20)
        b.presence.set_online(False)
        t = self.clock.t
        self.advance(90)
        self.assert_gaps(self.waits_to_looks(a, t), self.HEAL, *[self.AGAIN] * 3)

    def up(self, n, settle=130):
        ls = [self.make("P%d" % i, stagger=7.0, hid=i + 1) for i in range(n)]
        self.advance(settle)
        self.assertTrue(self.meshed(ls))
        return ls

    def test_who_joins_a_lobby_that_is_up_asks_as_ever(self):
        for n in (1, 2, 5):
            self.tearDown()
            Lobby.setUp(self)
            ls = self.up(n, 400 if n == 1 else 130)                 # one alone: past its last MERGE_S look
            new = self.make("NEW", hid=99, stagger=0)
            self.until(lambda: self.meshed(ls + [new]), 20, "linked to %d" % n)
            self.advance(120)
            self.assertEqual([q["action"] for q in self.requests(new) if q["action"] != "status"],
                             ["match", "wait", "timeout"], n)       # a door until the lobby's own is known
            self.assertEqual(new.lobby.alone_n, 0)

    def test_a_lobby_that_loses_its_door_looks_as_ever(self):
        ls = self.up(3)
        self.heal_after(20.0)
        door = ls.pop(0)
        self.assertTrue(door.lobby.entry)
        door.presence.set_online(False)
        t = self.clock.t
        self.advance(120)
        self.assert_gaps(self.waits_to_looks(ls[0], t), (20.0, 25.0), self.merge(ls[0].lobby.merge_step - 2))
        self.assertEqual([l.lobby.alone_n for l in ls], [0, 0])


class LostEntry(Lobby):
    """The matchmaker lost our entry without telling us: the next look finds nobody, and we wait again, once."""

    HOME = "203.0.113.5"

    def lone(self, name="A", settle=400, **kw):
        a = self.make(name, **kw)
        a.presence.touch_counts = False
        self.advance(settle)                        # past its last MERGE_S look
        return a

    def since(self, l, t, action):
        return [q["t"] for q in self.requests(l, action) if q["t"] > t]

    def test_a_lost_entry_is_waited_for_again_once(self):
        a = self.lone()
        self.mm.rows.clear()
        t = self.clock.t
        a.lobby.next_rewait = t + 5
        self.until(lambda: self.mm.waiting() == [a.ext[0]], 5 + 2 * sb.POLL_S + 3 * sb.MM_GAP_S, "waiting again")
        self.advance(200)
        self.assertEqual((len(self.since(a, t, "match")), len(self.since(a, t, "wait"))), (1, 1))
        self.assertGreater(a.lobby.next_rewait, self.clock.t)
        self.assert_paced(a)
        b = self.make("B")
        self.until(lambda: self.meshed([a, b]), 15, "a newcomer finds it")

    def test_a_heal_look_that_finds_it_lost_waits_again_too(self):
        a = self.lone(settle=0)
        self.until(lambda: a.lobby.merge_at is not None and a.lobby.entry, 90, "the ladder's first look is next")
        self.mm.rows.clear()
        self.until(lambda: self.mm.waiting() == [a.ext[0]], sb.MERGE_S[1] + 15, "waiting again")
        self.assertGreater(a.lobby.next_rewait, self.clock.t + 200)

    def test_an_entry_taken_between_the_status_and_the_match_still_links(self):
        a = self.lone()
        a.lobby.next_rewait = self.clock.t
        self.until(lambda: a.lobby.phase == "look" and not a.lobby.mm_plan, 5, "its status was read")
        n = len(self.requests(a, "match"))
        got = self.mm.match("-1", "192.0.2.9", 5000)
        self.assertEqual(got, a.ext)
        self.until(lambda: len(self.requests(a, "match")) > n, 3, "its look")
        self.assertEqual([c.addr for c in a.contact.cands], [])
        self.until(lambda: [c.addr for c in a.contact.cands] == [("192.0.2.9", 5000)], sb.POLL_S + 1, "who took it is called")
        self.until(lambda: self.mm.waiting() == [a.ext[0]], 3, "waiting again")
        self.assert_paced(a)

    def lost_look(self, a):
        """a's look has just found its entry lost; the status that settles it is still to come."""
        self.mm.rows.clear()
        a.lobby.next_rewait = self.clock.t
        self.until(lambda: a.lobby.entry_lost, 10, "found lost")

    def test_who_should_not_wait_does_not_wait_again(self):
        for why in ("away", "full", "not the door"):
            self.tearDown()
            Lobby.setUp(self)
            a = self.lone()
            self.lost_look(a)
            t = self.clock.t
            if why == "away":
                a.presence.set_here(False)
            elif why == "full":
                a.full = lambda: True
            else:
                a.lobby._update_door = lambda now: None
                a.lobby.door = False
            self.advance(60)
            self.assertEqual((a.lobby.entry, self.since(a, t, "wait"), self.since(a, t, "match")), (False, [], []), why)
            if why != "away":
                self.assertEqual(self.since(a, t, "timeout"), [], why)      # it would erase a household member's

    def test_a_status_that_fails_does_not_bring_the_loop_back(self):
        a = self.lone()
        self.lost_look(a)
        t, real = self.clock.t, self.mm.status

        def fail(*args):
            self.mm.status = real
            raise OSError("no answer")
        self.mm.status = fail
        self.until(lambda: self.mm.waiting() == [a.ext[0]], 10 + 2 * sb.POLL_S + 4, "waiting again")
        self.advance(120)
        self.assertEqual(len(self.since(a, t, "wait")), 1)
        self.assertLessEqual(len(self.since(a, t, "match")), 1)

    def test_a_wait_that_failed_is_looked_for_after_the_retry(self):
        for landed in (False, True):
            self.tearDown()
            Lobby.setUp(self)
            real = self.mm.wait

            def fail(*args):
                self.mm.wait = real
                if landed:
                    real(*args)
                raise OSError("no answer")
            self.mm.wait = fail
            a = self.make("A")
            self.advance(30)
            self.assertEqual(self.mm.waiting(), [a.ext[0]])
            self.assertLessEqual(len(self.requests(a, "match")), 4)
            self.assertGreater(a.lobby.next_rewait, self.clock.t + 200)

    def test_a_refused_wait_is_tried_again_after_ten_seconds(self):
        real, tries = self.mm.wait, []
        self.mm.wait = lambda *args: tries.append(self.clock.t)         # what netlink.py says when it cannot connect
        a = self.make("A")
        self.advance(60)
        self.assertGreaterEqual(min(y - x for x, y in zip(tries, tries[1:])), 10.0)
        self.mm.wait = real
        self.advance(12)
        self.assertEqual(self.mm.waiting(), [a.ext[0]])

    def household(self, linked):
        a = self.make("A", hid=1, pub=self.HOME, lan="10.0.0.60", stagger=0)
        b = self.make("B", hid=2, pub=self.HOME, lan="10.0.0.70", port=20012, stagger=0)
        for l in (a, b):
            l.presence.touch_counts = False
            if not linked:                          # one public address, no path between them (carrier NAT, Wi-Fi)
                l.contact.hello = lambda *args, **kw: None
        self.advance(400)
        return a, b

    def test_in_a_household_only_the_holder_waits_again(self):
        a, b = self.household(True)
        self.assertEqual((a.lobby.entry, b.lobby.entry), (True, False))
        self.mm.timeout("-1", self.HOME)            # another program at this address
        t = self.clock.t
        waits = []
        for l in (a, b):
            l.lobby.mm_issue = (lambda issue, l: lambda op: (op == "wait" and waits.append(l.name), issue(op)))(l.lobby.mm_issue, l)
        a.lobby.next_rewait = t
        self.advance(60)
        self.assertEqual(waits, ["A"])
        self.assertEqual(self.mm.rows[sb.ip12(self.HOME)][1], a.ext[1])

    def test_the_next_holder_survives_the_last_ones_late_timeout(self):
        a, b = self.household(True)
        self.all.remove(a)
        real, self.mm.timeout = self.mm.timeout, lambda *args: None
        a.shutdown()
        self.mm.timeout = real
        a.close()
        self.until(lambda: b.lobby.entry, 10, "B waits")
        self.mm.timeout("-1", self.HOME)
        t = self.clock.t
        self.until(lambda: self.mm.waiting() == [self.HOME], sb.HEAL_S[1] + 2 * sb.POLL_S + 4, "B waits again")
        self.advance(280)
        self.assertLessEqual(len(self.since(b, t, "match")), 16)        # alone now: its looks for others, no loop

    def test_two_without_a_path_do_not_fight_over_their_one_entry(self):
        a, b = self.household(False)
        t, found, n = self.clock.t, 0, 0
        while self.clock.t < t + 900:
            self.step()
            found += self.mm.waiting() == [self.HOME]
            n += 1
        self.assertGreater(found, 0.95 * n)
        self.assertLessEqual(len(self.since(a, t, "match")), 2 * sb.LOOK_TRIES * 900 / sb.REWAIT_S[0])
        self.assertLessEqual(len(self.since(a, t, "wait")), 2 * sb.LOOK_TRIES * 900 / sb.REWAIT_S[0])

    def test_we_do_not_call_ourselves(self):
        """Our look took our own entry and the wait after it failed: the status then names our own address."""
        a = self.lone()
        real = self.mm.wait

        def fail(*args):
            self.mm.wait = real
            raise OSError("no answer")
        self.mm.wait = fail
        a.lobby.next_rewait = self.clock.t
        self.until(lambda: self.mm.wait is real, 10, "the wait failed")
        self.assertEqual(self.mm.status("-1", a.ext[0]), a.ext)
        for _ in range(100):
            self.step()
            self.assertEqual(a.contact.cands, [])
        self.assertEqual(self.mm.waiting(), [a.ext[0]])


class Exit(Lobby):
    def test_a_clean_exit_says_bye_and_times_out(self):
        a, b = self.make("A"), self.make("B")
        self.until(lambda: self.meshed([a, b]) and a.lobby.entry, 30, "linked and waiting")
        n = len(self.mm.log)
        a.shutdown()
        self.assertIn("timeout", [q["action"] for q in self.mm.log[n:] if q["client_ip"] == sb.ip12(a.ext[0])])
        self.assertNotIn(a.ext[0], self.mm.waiting())
        self.all.remove(a)
        a.close()
        self.advance(1)
        self.assertEqual(b.peers[a.hid].state, "lost")        # stopping: kept to relink when it returns


class Household(Lobby):
    """Several helpers behind one public address (a MiSTer and a DreamPi at home): one holds the entry, and none
    does while any member's Saturn left in the last HOUSE_BLOCK_S (it may be in a stock wait)."""

    def home(self):
        m = self.make("MISTER", pub="203.0.113.5", lan="10.0.0.60", port=20011, hid=0x10)
        self.advance(3)
        d = self.make("DREAMPI", pub="203.0.113.5", lan="10.0.0.70", port=20012, hid=0x11)
        o1, o2 = self.make("OUT1", hid=0x40), self.make("OUT2", hid=0x41)     # the household holds the door
        self.until(lambda: self.meshed([m, d, o1, o2]), 40, "household and outsiders all linked")
        return m, d, o1, o2

    def test_one_holder_and_outsiders_reach_both(self):
        m, d, o1, o2 = self.home()
        self.advance(30)
        self.assertEqual(self.mm.waiting().count("203.0.113.5"), 1)
        holder = min((m, d), key=lambda l: l.hid)
        other = d if holder is m else m
        self.assertTrue(holder.lobby.entry)
        self.assertFalse(other.lobby.entry)
        self.assertEqual(self.mm.rows[sb.ip12("203.0.113.5")][1], holder.ext[1])
        self.assertEqual(o1.peers[other.hid].addr, ("203.0.113.5", other.ext[1]))   # introduced at the public port

    def test_no_entry_while_a_members_saturn_may_be_in_a_stock_wait(self):
        m, d, o1, o2 = self.home()
        self.advance(10)
        holder = min((m, d), key=lambda l: l.hid)
        other = d if holder is m else m
        other.presence.set_here(False)                    # e.g. the DreamPi's Saturn dials a stock game
        self.advance(2)
        self.assertNotIn("203.0.113.5", self.mm.waiting())
        self.until(lambda: self.mm.waiting() == [o1.ext[0]], 10, "an outsider is the door meanwhile")
        self.mm.answer({"action": "wait", "gameID": "04", "client_ip": sb.ip12("203.0.113.5"), "port": "1234"})
        stock = list(self.mm.rows[sb.ip12("203.0.113.5")])
        self.advance(sb.HOUSE_BLOCK_S - 10)
        self.assertEqual(self.mm.rows.get(sb.ip12("203.0.113.5")), stock)     # the stock wait was never moved
        self.assertFalse(any(q["action"] == "wait" for q in self.mm.log if q["t"] > self.clock.t - sb.HOUSE_BLOCK_S
                             + 10 and q["client_ip"] == sb.ip12("203.0.113.5")))
        other.presence.set_here(True)
        self.until(lambda: "203.0.113.5" in self.mm.waiting(), 10, "the household waits again")


class OneNat(Lobby):
    """Helpers at home behind one router (Net(home=True)), all on port 20011, whose STUN answers after the LAN
    handshake. Public addresses are real-looking: Python counts TEST-NET ones as private."""

    HOME = "11.22.33.44"

    def setUp(self):
        super().setUp()
        self.net.home = True
        self.later = []

    def make(self, name, hid=None, stun_delay=0.3, stagger=1.0, **kw):
        l = super().make(name, stagger=0, **kw)
        if hid is not None:
            l.hid = bytes([hid]) * 8            # pins which helper introduces which (the lowest id shared)
        ext, l.ext, l.finder.stun_host = l.ext, None, ("stun", 1)

        def run(op, args, l=l, ext=ext):
            if op == "stun":
                self.later.append((self.clock.t + stun_delay, l, ext))
            else:
                sb.Lobby._mm_run(l.lobby, op, args)
        l.lobby._mm_run = run
        if stagger:
            self.advance(stagger)
        return l

    def step(self, dt=0.25, skip=()):
        for x in [x for x in self.later if x[0] <= self.clock.t + dt]:
            self.later.remove(x)
            x[1].finder.post("mm", "stun", (), True, x[2])
        super().step(dt, skip)

    def meshed(self, group):
        """Every one linked to every other (by helper id: names may repeat; household links outlive a leaver)."""
        return all({o.hid for o in group if o is not l} <= {p.hid for p in l.peers.values() if p.state == "linked"}
                   for l in group)

    def home(self, name="DREAMPI"):
        m = self.make("MISTER", hid=1, pub=self.HOME, lan="10.0.0.60")
        e = self.make("EMU", hid=2, pub=self.HOME, lan="10.0.0.22")
        f = self.make("FARKUS", hid=0x40, pub="73.12.4.9", lan="192.168.1.5")
        self.until(lambda: self.meshed([m, e, f]), 40, "MISTER, EMU and FARKUS linked")
        self.advance(10)
        d = self.make(name, hid=0x20, pub=self.HOME, lan="10.0.0.70")
        return m, e, f, d

    def test_a_late_household_member_meets_the_outsider(self):
        with self.assertLogs("sbhelper", "INFO") as got:
            m, e, f, d = self.home()
            self.until(lambda: self.meshed([m, e, f, d]), 60, "the DreamPi and FARKUS linked")
        self.assertEqual(f.peers[d.hid].addr, (self.HOME, d.ext[1]))        # at its own public port, not MISTER's
        self.assertNotEqual(d.ext[1], m.ext[1])
        self.assertFalse([x for x in got.output if "no link in" in x], "an introduction only one side was told of")
        self.until(lambda: self.HOME in self.mm.waiting(), 10, "the household waits")    # the DreamPi's look popped it
        self.assertEqual(self.mm.rows[sb.ip12(self.HOME)][1], m.ext[1])

    def test_no_half_introduction_while_a_public_port_is_unknown(self):
        m = self.make("MISTER", hid=1, pub=self.HOME, lan="10.0.0.60")
        f = self.make("FARKUS", hid=0x40, pub="73.12.4.9", lan="192.168.1.5")
        self.until(lambda: self.meshed([m, f]), 40, "MISTER and FARKUS linked")
        self.advance(10)
        d = self.make("DREAMPI", hid=0x20, pub=self.HOME, lan="10.0.0.70", stagger=0)
        d._send = (lambda send: lambda t, body, q: send(t, body[:-5] if t == sb.D_INFO else body, q))(d._send)
        d.household.first = lambda now: False          # and, as an older helper, it announces before STUN answers
        with self.assertLogs("sbhelper", "INFO") as got:
            self.advance(sb.VOUCH_S + sb.MESH_RETRY_S + 10)     # an older DreamPi helper: its port never comes
        self.assertEqual(m.peers[d.hid].ext_port, 0)
        self.assertFalse([x for x in got.output if "no link in" in x], "an introduction only one side was told of")

    def test_the_household_entry_moves_with_the_holder(self):
        m, e, f, d = self.home()
        self.until(lambda: self.meshed([m, e, f, d]), 60, "all linked")
        self.advance(5)
        self.assertEqual(self.mm.rows[sb.ip12(self.HOME)][1], m.ext[1])     # the lowest id holds it
        m.presence.set_online(False)
        self.until(lambda: self.mm.rows.get(sb.ip12(self.HOME), [0, 0])[1] == e.ext[1], 20, "EMU waits instead")
        late = self.make("LATE", hid=0x50, pub="24.8.1.3", lan="192.168.7.7")
        self.until(lambda: self.meshed([e, f, d, late]), 60, "a newcomer meets the household")

    def test_household_members_an_outsider_introduces_link_on_the_lan(self):
        quiet = lambda now: None                    # their LAN announces never meet (other port ranges, say)
        a = self.make("A", hid=0x30, pub=self.HOME, lan="10.0.0.60", stagger=0)
        a.lobby.lan_announce = quiet
        self.advance(1)
        x = self.make("X", hid=1, pub="73.12.4.9", lan="192.168.1.5")
        self.until(lambda: self.meshed([a, x]) and sorted(self.mm.waiting()) == [self.HOME, "73.12.4.9"], 40, "A and X wait")
        self.mm.timeout("-1", self.HOME)            # B's look reaches X, not A
        b = self.make("B", hid=0x31, pub=self.HOME, lan="10.0.0.70", stagger=0)
        b.lobby.lan_announce = quiet
        self.until(lambda: self.meshed([a, b, x]), 30, "X introduced A and B")
        self.assertEqual(a.peers[b.hid].addr, b.sock.lan)
        self.assertEqual((a.peers[b.hid].vouched_by, b.peers[a.hid].vouched_by), (x.hid, x.hid))

    def test_two_consoles_with_one_name_are_told_apart(self):
        m, e, f, d = self.home(name="MISTER")
        self.until(lambda: self.meshed([m, e, f, d]), 60, "all linked")
        self.advance(2)
        names = set(self.rows_of(f))
        self.assertEqual(len([n for n in names if n.startswith("MISTER")]), 2, names)
        self.assertIn("MISTER-01", names)
        self.assertIn("MISTER-20", names)
        self.assertIn("MISTER-01", self.rows_of(d))             # beside our own name, the other is marked
        self.assertEqual(d.rooms.name_of(m.hid), "MISTER-01")
        self.assertEqual(d.rooms.name_of(d.hid), "MISTER")
        self.assertIn("EMU", self.rows_of(d))                    # a name nobody else has stays as it is

    def test_household_members_on_other_lan_ports_link_by_an_introduction(self):
        quiet = lambda now: None                    # their LAN announces never meet
        Sock(self.net, self.HOME, "10.0.0.9", 20014)    # holds public 20014, so both members are remapped
        a = self.make("A", hid=0x30, pub=self.HOME, lan="10.0.0.60", port=20014, stagger=0)
        a.lobby.lan_announce = quiet
        self.advance(1)
        x = self.make("X", hid=1, pub="73.12.4.9", lan="192.168.1.5")
        self.until(lambda: self.meshed([a, x]) and sorted(self.mm.waiting()) == [self.HOME, "73.12.4.9"], 40, "A and X wait")
        self.mm.timeout("-1", self.HOME)
        b = self.make("B", hid=0x31, pub=self.HOME, lan="10.0.0.70", port=20014, stagger=0)
        b.lobby.lan_announce = quiet
        self.assertNotIn(20014, (a.sock.ext, b.sock.ext))
        self.assertNotIn(20014, a.broadcast_ports)  # only the LAN ports reach them
        self.until(lambda: self.meshed([a, b, x]), 30, "X introduced A and B")
        self.assertEqual(a.peers[b.hid].addr, b.sock.lan)

    def test_an_introduction_waits_for_the_public_port_not_the_retry(self):
        m = self.make("MISTER", hid=1, pub=self.HOME, lan="10.0.0.60")
        f = self.make("FARKUS", hid=0x40, pub="73.12.4.9", lan="192.168.1.5")
        self.until(lambda: self.meshed([m, f]), 40, "MISTER and FARKUS linked")
        self.advance(10)
        self.mm.timeout("-1", "73.12.4.9")          # the DreamPi's look finds only its household
        d = self.make("DREAMPI", hid=0x20, pub=self.HOME, lan="10.0.0.70", stun_delay=8.0, stagger=0)
        self.until(lambda: m.peers.get(d.hid) and m.peers[d.hid].state == "linked", 10, "the household linked")
        self.assertEqual(m.peers[d.hid].ext_port, 0)
        self.until(lambda: self.meshed([m, f, d]), 15, "introduced once its port came, not a retry later")
        self.assertEqual(f.peers[d.hid].addr, (self.HOME, d.ext[1]))

    def lan_copies(self, l):
        """(time, target public port) of each targeted HELLO l broadcasts."""
        sent = []
        hello = l.contact.hello

        def spy(addr, *a, **kw):
            if addr[0] == l.lobby.lan_addr and kw.get("target"):
                sent.append((self.clock.t, kw["target"]))
            return hello(addr, *a, **kw)
        l.contact.hello = spy
        return sent

    def ghost_intro(self, by, to, port):
        """by introduces to a helper at our household's public address that never answers."""
        about = types.SimpleNamespace(addr=(self.HOME, port), name="GHOST", hid=b"\x77" * 8, ext_port=port, ext_ip=None,
                                      state="linked")
        by.intros._send(by.peers[to.hid], about, os.urandom(sb.TOKEN_LEN))

    def test_introductions_to_our_public_address_broadcast_slowly(self):
        v = self.make("V", hid=0x30, pub=self.HOME, lan="10.0.0.60")
        x = self.make("X", hid=1, pub="73.12.4.9", lan="192.168.1.5")
        self.until(lambda: self.meshed([v, x]), 40, "V and X linked")
        sent = self.lan_copies(v)
        t0 = self.clock.t
        for i in range(19):                         # a linked peer naming our public address at any port
            self.ghost_intro(x, v, 30000 + i)
        self.advance(sb.VOUCH_S)
        self.assertEqual(len([w for w in v.intros.vouched]), 19)
        per_s = len(sent) / (self.clock.t - t0)
        self.assertLess(per_s, 12, "%.1f broadcast HELLOs a second" % per_s)
        for t, _ in sent:
            self.assertLessEqual(len({p for u, p in sent if t <= u < t + sb.LAN_HELLO_S}), sb.LAN_HELLO_TARGETS)

    def test_an_introduction_to_an_address_already_linked_is_dropped_with_a_line(self):
        """An introduction to an address already linked to another helper (two helpers behind one public address on one
        UDP port) is dropped with one line naming both."""
        v = self.make("V", hid=0x30, pub=self.HOME, lan="10.0.0.60")
        x = self.make("X", hid=1, pub="73.12.4.9", lan="192.168.1.5")
        self.until(lambda: self.meshed([v, x]), 40, "V and X linked")
        taken = v.peers[x.hid].addr                 # X's address as V has it linked
        about = types.SimpleNamespace(addr=taken, name="FARKUS2", hid=b"w" * 8, ext_port=taken[1], ext_ip=None, state="linked")
        with self.assertLogs(sb.log, "INFO") as got:
            x.intros._send(x.peers[v.hid], about, os.urandom(sb.TOKEN_LEN))
            self.advance(1.0)
        line = [m for m in got.output if "FARKUS2" in m and "ignored" in m]
        self.assertEqual(len(line), 1, got.output)
        self.assertIn("%s:%d" % taken, line[0])
        self.assertIn("X", line[0].split("ignored", 1)[1])
        self.assertEqual(v.intros.vouched, [])

    def test_a_reintroduction_of_the_same_helper_says_nothing(self):
        """The drop line names a different helper only: one introduced again at its own address (its name, or its shown
        name with a -suffix) is not two helpers behind one address."""
        v = self.make("V", hid=0x30, pub=self.HOME, lan="10.0.0.60")
        x = self.make("X", hid=1, pub="73.12.4.9", lan="192.168.1.5")
        self.until(lambda: self.meshed([v, x]), 40, "V and X linked")
        taken = v.peers[x.hid].addr
        for shown in ("X", "X-01"):
            about = types.SimpleNamespace(addr=taken, name=shown, hid=x.hid, ext_port=taken[1], ext_ip=None, state="linked")
            with self.assertLogs(sb.log, "INFO") as got:
                x.intros._send(x.peers[v.hid], about, os.urandom(sb.TOKEN_LEN))
                self.advance(1.0)
                sb.log.info("end")
            self.assertFalse([m for m in got.output if "ignored" in m and "already" in m], (shown, got.output))

    def test_a_pair_that_never_links_stops_broadcasting(self):
        v = self.make("V", hid=0x30, pub=self.HOME, lan="10.0.0.60")
        x = self.make("X", hid=1, pub="73.12.4.9", lan="192.168.1.5")
        self.until(lambda: self.meshed([v, x]), 40, "V and X linked")
        sent = self.lan_copies(v)
        for _ in range(10):                         # carrier NAT or Wi-Fi isolation: re-introduced for 5 minutes
            self.ghost_intro(x, v, 40000)
            self.advance(sb.MESH_RETRY_S)
        rounds = len({t for t, p in sent if p == 40000})
        self.assertLessEqual(rounds, sb.LAN_HELLO_MAX)
        self.assertGreater(rounds, 0)

    def test_a_suffix_stays_once_shown(self):
        m, e, f, d = self.home(name="MISTER")
        self.until(lambda: self.meshed([m, e, f, d]), 60, "all linked")
        self.advance(2)
        self.assertIn("MISTER-20", self.rows_of(f))
        m.presence.set_online(False)
        self.until(lambda: m.hid not in {p.hid for p in f.peers.values() if p.state == "linked"}, 30, "MISTER left")
        self.advance(5)
        self.assertIn("MISTER-20", self.rows_of(f))     # no flicker back to MISTER while the room lasts

    def test_one_first_byte_is_extended_only_where_it_collides(self):
        m = self.make("MISTER", hid=1, pub=self.HOME, lan="10.0.0.60")
        f = self.make("FARKUS", hid=0x40, pub="73.12.4.9", lan="192.168.1.5")
        self.until(lambda: self.meshed([m, f]), 40, "MISTER and FARKUS linked")
        self.advance(10)
        d = self.make("MISTER", pub=self.HOME, lan="10.0.0.70", stagger=0)
        d.hid = b"\x01\x20" + bytes(6)
        self.until(lambda: self.meshed([m, f, d]), 60, "all linked")
        self.advance(2)
        names = [n for n in self.rows_of(f) if n.startswith("MISTER")]
        self.assertEqual(len(set(names)), 2, names)
        self.assertIn(sorted(names), [["MISTER-01", "MISTER-0101"], ["MISTER-01", "MISTER-0120"]])
        self.assertEqual(self.rows_of(d).count("MISTER-01"), 1)    # beside our own name one byte is enough

    def cut(self, a, b, last):
        """a's datagrams to b are lost from a's link to b on, for last seconds."""
        plain, began = self.net.deliver, []

        def deliver(src, data, dst):
            if src is a.sock and dst[0] == b.sock.pub and (began or b.hid in a.peers):
                began.append(self.clock.t)
                if self.clock.t - began[0] < last:
                    return
            plain(src, data, dst)
        self.net.deliver = deliver
        return began

    def test_a_lost_last_hello_is_sent_again(self):
        a = self.make("A", hid=0x20)
        b = self.make("B", hid=0x30, stagger=0)
        began = self.cut(a, b, 3.0)
        self.until(lambda: self.meshed([a, b]), 30, "linked")
        self.assertTrue(began)
        self.assertLess(self.clock.t - began[0], 5.0)
        self.assertEqual(a.peers[b.hid].sess, b.peers[a.hid].sess)

    def test_a_peer_that_never_had_our_token_links_by_an_introduction(self):
        c = self.make("C", hid=0x20)
        a = self.make("A", hid=0x30)
        self.until(lambda: self.meshed([c, a]), 60, "C and A")
        b = self.make("B", hid=0x40, stagger=0)
        began = self.cut(a, b, 100.0)
        self.advance(100)
        self.assertTrue(began)
        self.assertFalse(self.meshed([c, a, b]))
        self.until(lambda: self.meshed([c, a, b]), 60, "everyone")

    def test_an_introduction_does_not_replace_a_recent_token_from_another_address(self):
        a = self.make("A", hid=0x20)
        a.known.recent[b"R" * 8] = {"addr": ("198.51.100.9", 20011), "name": "R", "seen": self.wall(), "token": b"k" * 32,
                              "played": True, "ext_port": 20012}
        for addr, ok in ((("198.51.100.8", 20011), False), (("198.51.100.9", 20013), False),
                         (("198.51.100.9", 20011), True), (("198.51.100.9", 20012), True)):
            a.contact.hs.clear()
            a.intros.vouched = [sb.Vouch(b"t" * 32, addr, "R", b"I" * 8, self.clock.t)]
            head = struct.pack(">BBHH", sb.VERSION, 0, 0, addr[1]) + b"n" * 8 + sb.NO_NONCE
            a.contact.on_hello(b"R" * 8, addr, head + sb._mac(b"t" * 32, b"hello", b"R" * 8, head)[:sb.HELLO_MAC], self.clock.t)
            self.assertEqual(b"R" * 8 in a.contact.hs, ok, addr)
            self.assertEqual(a.known.recent[b"R" * 8]["token"], b"k" * 32)

    def test_an_introduction_carries_the_shown_name(self):
        h = self.make("HUB", hid=1, pub=self.HOME, lan="10.0.0.60")
        b = self.make("SAM", hid=0x20, pub=self.HOME, lan="10.0.0.70")
        a = self.make("SAM", hid=0x40, pub="73.12.4.9", lan="192.168.1.5")
        self.until(lambda: self.meshed([h, b, a]), 60, "HUB, both SAMs linked")
        self.assertEqual(h.view.shown_name(h.peers[a.hid]), "SAM-40")
        b.presence.set_online(False)                         # left the lobby: keeps only its household link to HUB
        self.until(lambda: b.hid not in {p.hid for p in a.peers.values() if p.state == "linked"}, 30, "SAM left")
        self.mm.timeout("-1", "73.12.4.9")          # the newcomer's look reaches HUB
        r = self.make("ROO", hid=0x50, pub="24.8.1.3", lan="192.168.7.7")
        seen = set()
        end = self.clock.t + 40
        while self.clock.t < end and not self.meshed([h, a, r]):
            self.step()
            p = r.peers.get(a.hid)
            if p is not None and p.name:
                seen.add(r.view.shown_name(p))
        self.assertTrue(self.meshed([h, a, r]), "ROO met SAM by HUB's introduction")
        self.assertEqual(a.peers[r.hid].vouched_by, h.hid)
        self.assertEqual(seen, {"SAM-40"})          # as HUB's room rows show it

    def rows_of(self, l):
        out, start, total = [], 0, 1
        while start < total:
            body = l.view.state_body(True, 0, sb.LOBBY_SATURN_VERSION, start)
            n = body[1]
            out += [body[2 + 20 * i + 8:22 + 20 * i].rstrip(b"\0").decode() for i in range(n)]
            total = body[2 + 20 * n]
            start += max(n, 1)
        return out


class StockGuard(Lobby):
    def test_away_means_timeout_now_and_back_means_wait(self):
        a, b = self.make("A"), self.make("B")
        self.until(lambda: self.meshed([a, b]), 20, "linked")
        self.advance(10)
        a, b = sorted((a, b), key=lambda l: l.hid)              # the door waits
        self.assertEqual(self.mm.waiting(), [a.ext[0]])
        ip = sb.ip12(a.ext[0])
        self.until(lambda: self.mm.log[-1]["client_ip"] == ip and self.mm.log[-1]["t"] == self.clock.t, 10,
                   "a request from A just now")
        a.presence.set_here(False)                        # the Saturn left the helper call (a stock game, a reset)
        n = len(self.mm.log)
        self.step()                                 # 0.25 s later: the timeout goes ahead of the 1 s gap
        self.assertEqual([q["action"] for q in self.mm.log[n:] if q["client_ip"] == sb.ip12(a.ext[0])], ["timeout"])
        self.mm.answer({"action": "wait", "gameID": "09", "client_ip": sb.ip12(a.ext[0]), "port": "5555"})
        self.advance(sb.GONE_LEAVE_S - 5)
        self.assertEqual(self.mm.rows[sb.ip12(a.ext[0])][0], "09")        # no lobby wait over the stock one
        self.assertEqual(self.linked(a), [b.name])                          # links stay while it may come back
        a.presence.set_here(True)
        self.until(lambda: a.ext[0] in self.mm.waiting(), 5, "waiting again once back")

    def test_saturn_gone_two_minutes_leaves_the_lobby(self):
        a, b = self.make("A"), self.make("B")
        self.until(lambda: self.meshed([a, b]), 20, "linked")
        a.presence.set_here(False)
        self.advance(sb.GONE_LEAVE_S + 2)
        self.assertEqual((self.linked(a), self.linked(b), a.view.lobby_state()), ([], [], sb.LB_GONE_LEFT))
        a.presence.set_here(True)
        self.until(lambda: self.meshed([a, b]), 20, "back in the lobby")

    def test_off_shown_while_away(self):
        a, b = self.make("A"), self.make("B")
        self.until(lambda: self.meshed([a, b]), 20, "linked")
        a.presence.set_here(False)
        self.advance(1.5)
        self.assertEqual(self.row(b, "A")[0][0], sb.W_RECONNECTING)     # Offline after AWAY_GRACE_S
        a.presence.set_here(True)
        self.advance(1.5)
        self.assertEqual(self.row(b, "A")[0][0], sb.W_SWITCHBOARD)


class Idle(Lobby):
    def test_idle_after_two_minutes_and_out_after_ten(self):
        a, b = self.make("A"), self.make("B")
        self.until(lambda: self.meshed([a, b]), 20, "linked")
        a.presence.touch()
        b.presence.touch()
        self.advance(sb.IDLE_S - 5, dt=0.5)
        b.presence.touch()
        self.assertEqual(self.row(b, "A")[0][0], sb.W_SWITCHBOARD)
        self.advance(10, dt=0.5)
        self.assertEqual(self.row(b, "A")[0][0], sb.W_IDLE)
        for _ in range(int(sb.IDLE_LEAVE_S)):
            self.step(1.0)
            b.presence.touch()
            if not self.linked(a):
                break
        self.assertAlmostEqual(self.clock.t - a.presence.last_touch, sb.IDLE_LEAVE_S, delta=1.5)
        self.assertEqual((self.linked(b), a.view.lobby_state()), ([], sb.LB_IDLE_LEFT))
        self.assertNotIn(a.ext[0], self.mm.waiting())
        a.presence.touch()                                   # any button: back
        self.until(lambda: self.meshed([a, b]), 20, "back after a touch")

    def test_a_lockstep_game_is_not_idle_and_keeps_its_links(self):
        a, b = self.make("A"), self.make("B")
        self.until(lambda: self.meshed([a, b]), 20, "linked")
        a.presence.touch()
        b.presence.touch()
        for l, other, seat in ((a, b, 0), (b, a, 1)):
            l.ls = sb.Lockstep(l)
            l.ls._begin(0x5151, GAME_A, 2, 6, seat, a.hid, 2)
            l.ls.recv = {b.hid: 1} if seat == 0 else {}
            self.assertTrue(l.ls.boot.go(GAME_A))
        self.advance(sb.IDLE_LEAVE_S + 10, dt=1.0)
        self.assertEqual((self.linked(a), self.linked(b)), (["B"], ["A"]))
        a.ls.active = b.ls.active = False           # the game is over: ten idle minutes from here
        self.advance(sb.IDLE_LEAVE_S + 10, dt=1.0)
        self.assertEqual(a.view.lobby_state(), sb.LB_IDLE_LEFT)

    def hello_then_ten_minutes(self, caps):
        a, b = self.make("A"), self.make("B")
        self.until(lambda: self.meshed([a, b]), 20, "linked")
        ha = sb.Helper(os.path.join(self.dir, "a.txt"), links=a, clock=self.clock)
        ha.handle(ha.new_call(), sb.T_HELLO, 1, bytes([5]) + struct.pack(">II", caps, 0) + bytes([6]) + b"AETHER")
        for _ in range(int(sb.IDLE_LEAVE_S) + 10):
            self.step(1.0)
            b.presence.touch()
        return a

    def test_a_remote_driven_saturn_is_never_idle(self):
        """A Saturn whose HELLO says CAP_UNATTENDED (nobody at its pads) never idles out of the lobby."""
        a = self.hello_then_ten_minutes(0x5F | sb.CAP_DEBUG | sb.CAP_UNATTENDED)
        self.assertNotEqual(a.view.lobby_state(), sb.LB_IDLE_LEFT)
        self.assertEqual(self.linked(a), ["B"])

    def test_a_saturn_without_cap_unattended_still_leaves_after_ten_idle_minutes(self):
        a = self.hello_then_ten_minutes(0x5F)
        self.assertEqual(a.view.lobby_state(), sb.LB_IDLE_LEFT)

    def test_a_switchboard_disc_hello_still_leaves_after_ten_idle_minutes(self):
        """Every switchboard disc HELLOs with CAP_DEBUG (sbc.h SB_CAPS): a disc's HELLO, exactly SB_CAPS, still idles out."""
        line = re.search(r"#define SB_CAPS.*", open(os.path.join(SB, "sbc.h")).read()).group(0)
        caps = int(re.search(r"0x([0-9A-Fa-f]+)u", line).group(1), 16)
        for name in re.findall(r"SB_CAP_(\w+)", line):
            caps |= getattr(sb, "CAP_" + name)
        self.assertTrue(caps & sb.CAP_DEBUG)                     # the premise: a disc's HELLO says CAP_DEBUG
        a = self.hello_then_ten_minutes(caps)
        self.assertEqual(a.view.lobby_state(), sb.LB_IDLE_LEFT)

    def test_an_old_saturn_is_never_idle(self):
        a, b = self.make("A"), self.make("B")
        a.presence.touch_counts = b.presence.touch_counts = False
        self.until(lambda: self.meshed([a, b]), 20, "linked")
        self.advance(sb.IDLE_LEAVE_S + 10, dt=1.0)
        self.assertEqual(self.linked(a), ["B"])


class Ask(Lobby):
    def pair(self, game_b=GAME_A):
        a, b = self.make("A"), self.make("B", game=game_b)
        self.until(lambda: self.meshed([a, b]), 20, "linked")
        return a, b

    def idx(self, l, other):
        return l.peers[other.hid].idx

    def test_decline_then_accept(self):
        a, b = self.pair()
        self.assertEqual(a.partner.ask(self.idx(a, b)), 0)
        self.advance(1.5)
        self.assertEqual(self.row(b, "A")[0][3] & sb.R_THEY_ASKED, sb.R_THEY_ASKED)
        self.assertEqual(self.row(a, "B")[0][2] & sb.R_ASKED, sb.R_ASKED)
        self.assertEqual(b.partner.decline(self.idx(b, a)), 0)
        self.advance(1.0)
        self.assertEqual(self.row(a, "B")[0][3] & sb.R_DECLINED, sb.R_DECLINED)
        self.assertIsNone(a.partner.asked)
        self.assertEqual(self.row(b, "A")[0][3] & sb.R_THEY_ASKED, 0)
        self.advance(sb.DECLINED_S + 1)
        self.assertEqual(self.row(a, "B")[0][3] & sb.R_DECLINED, 0)
        a.partner.ask(self.idx(a, b))
        self.advance(1.5)
        self.assertEqual(self.row(b, "A")[0][3] & sb.R_THEY_ASKED, sb.R_THEY_ASKED)    # a new ask shows again
        b.partner.ask(self.idx(b, a))                  # ACCEPT
        self.advance(1.5)
        self.assertIs(a.partner.peer(), a.peers[b.hid])
        self.assertIs(b.partner.peer(), b.peers[a.hid])
        self.assertEqual(self.row(a, "B")[0][2] & sb.R_PARTNER, sb.R_PARTNER)
        self.assertIsNone(a.relay.patch)                  # accepting starts nothing: a game is picked next

    def test_either_picks_and_both_start_it_once(self):
        a, b = self.pair(GAME_B)
        loads = []
        b.on_want = loads.append
        a.partner.ask(self.idx(a, b))
        self.advance(1.0)
        b.partner.ask(self.idx(b, a))
        self.advance(1.0)
        self.assertEqual(b.partner.pick(GAME_A), 0)    # B picks A's game: A is on it, B must load it
        self.advance(1.0)
        self.assertEqual((a.partner.want, b.partner.want, loads), (GAME_A, GAME_A, []))
        self.assertIsNone(a.relay.patch)
        b.presence.set_here(False)                        # B's system loads the disc
        b.set_local(game=GAME_A, where=sb.W_AWAY)
        self.advance(5)
        b.set_local(where=sb.W_SWITCHBOARD)         # its switchboard says HELLO on the new disc
        b.presence.set_here(True)
        self.advance(2)
        self.assertTrue(a.relay.patch and b.relay.patch)
        sa, sb_ = a.relay.start_body(), b.relay.start_body()
        self.assertEqual(sa[6:10], sb_[6:10])
        self.assertEqual(sa[5] + sb_[5], 1)
        self.assertTrue(a.relay.go(a.relay.patch.idx, GAME_A) and b.relay.go(b.relay.patch.idx, GAME_A))
        self.assertEqual((a.partner.want, b.partner.want), (0, 0))
        self.advance(2)
        for l in (a, b):                            # back from the game: the pick is used up, nothing restarts
            l.relay.end("re-attach")
            l.partner.clear_ready("HELLO")
            l.set_local(where=sb.W_SWITCHBOARD, partner=sb.NO_HID)
        self.advance(5)
        self.assertEqual((a.relay.patch, b.relay.patch, a.partner.want, b.partner.want), (None, None, 0, 0))
        self.assertIs(a.partner.peer(), a.peers[b.hid])

    def test_my_game_right_after_hello_keeps_the_start_agreed_between(self):
        a, b = self.pair()
        a.partner.ask(self.idx(a, b))
        b.partner.ask(self.idx(b, a))
        self.advance(1.5)
        ha = sb.Helper(os.path.join(self.dir, "a.txt"), links=a, clock=self.clock)
        call = ha.new_call()
        hello = bytes([5]) + struct.pack(">I", 0x5F) + struct.pack(">I", GAME_A) + bytes([3]) + b"T A"
        self.assertEqual(sb.Decoder().feed(ha.handle(call, sb.T_HELLO, 1, hello))[0][0], sb.T_WELCOME)
        b.partner.pick(GAME_A)                         # the partner's pick lands between HELLO and MY_GAME
        self.advance(1.0)
        self.assertTrue(a.relay.patch)
        ha.handle(call, sb.T_MY_GAME, 2, struct.pack(">I", GAME_A) + bytes([3]) + b"T A")
        self.assertTrue(a.relay.patch and a.relay.start_body())
        ha.handle(call, sb.T_MY_GAME, 3, struct.pack(">I", GAME_B) + bytes([3]) + b"T B")
        self.assertIsNone(a.relay.patch)                  # a different disc does cancel it

    def test_the_discs_second_hello_keeps_the_start_agreed_between(self):
        a, b = self.pair()
        a.partner.ask(self.idx(a, b))
        b.partner.ask(self.idx(b, a))
        self.advance(1.5)
        ha = sb.Helper(os.path.join(self.dir, "a.txt"), links=a, clock=self.clock)
        call = ha.new_call()
        hello = lambda caps, game: bytes([5]) + struct.pack(">II", caps, game) + bytes([3]) + b"T A"
        ha.handle(call, sb.T_HELLO, 1, hello(0x225F, GAME_A))
        b.partner.pick(GAME_A)                         # the partner's pick lands between the two HELLOs
        self.advance(1.0)
        self.assertTrue(a.relay.patch)
        ha.handle(call, sb.T_HELLO, 2, hello(0x235F, GAME_A))      # again, saying it loads discs
        self.assertTrue(a.relay.patch and a.relay.start_body())
        self.assertEqual(ha.saturn_caps, 0x235F)
        ha.handle(call, sb.T_HELLO, 3, hello(0x225F, GAME_A))
        self.assertIsNone(a.relay.patch)                  # a reset's HELLO on the same disc still re-attaches

    def test_the_partner_load_is_asked_of_the_helper(self):
        a, b = self.pair(GAME_B)
        loads = []
        b.on_want = loads.append
        a.partner.ask(self.idx(a, b))
        b.partner.ask(self.idx(b, a))
        self.advance(1.5)
        a.partner.pick(GAME_B)                         # A picks B's game: A loads it, B has it already
        self.advance(1.0)
        self.assertEqual(loads, [GAME_B])
        self.assertEqual(self.row(a, "B")[1][4:8], struct.pack(">I", GAME_B))   # STATE trailer: the pending game

    def test_simultaneous_picks_agree(self):
        a, b = self.pair(GAME_B)
        a.partner.ask(self.idx(a, b))
        b.partner.ask(self.idx(b, a))
        self.advance(1.5)
        a.partner.pick(GAME_A)
        b.partner.pick(GAME_B)
        self.advance(2.0)
        self.assertEqual(a.partner.want, b.partner.want)

    def test_ask_needs_a_linked_peer_and_no_game_running(self):
        a, b = self.pair()
        self.assertEqual(a.partner.ask(99), sb.E_NO_PEER)
        self.assertEqual(a.partner.pick(GAME_A), sb.E_NOT_PARTNER)


class MenuClient(Lobby):
    """A's Saturn is a Satiator menu (it loads images itself) on a DreamPi helper, which sees no discs; B is a MiSTer.
    Wire values are written out: MY_GAMES 19, LOADING 1A, LOAD 38, caps 100 (loads discs) and 80 (helper takes it)."""
    pair, idx = Ask.pair, Ask.idx

    def menu_helper(self, a, caps=0x5F | 0x100):
        with open(os.path.join(self.dir, "a.txt"), "w") as f:
            f.write("A\n")
        ha = sb.Helper(os.path.join(self.dir, "a.txt"), links=a, shelf=sb.GameShelf(folders=[]), clock=self.clock)
        ha.call = ha.new_call()
        t, _, body = self.frame(ha, sb.T_HELLO, bytes([5]) + struct.pack(">II", caps, 0) + b"\x0dSATIATOR MENU")
        self.assertEqual(t, sb.T_WELCOME)
        self.assertTrue(struct.unpack(">I", body[1:5])[0] & 0x80)
        return ha

    def frame(self, h, t, body=b""):
        return sb.Decoder().feed(h.handle(h.call, t, 1, body))[0]

    def poll(self, h):
        return self.frame(h, 0x12, b"\x00\x00")

    def partners(self, a, b):
        a.partner.ask(self.idx(a, b))
        b.partner.ask(self.idx(b, a))
        self.advance(1.5)
        self.assertIs(a.partner.peer(), a.peers[b.hid])

    def send_list(self, ha, rows, gen=1):
        body = bytes([gen, 0, len(rows), 0, len(rows)]) + b"".join(struct.pack(">I", g) + bytes([len(t)]) + t
                                                                  for g, t in rows)
        self.assertEqual(self.frame(ha, 0x19, body)[0], sb.T_OK)

    def test_the_partners_pick_tells_the_menu_to_load_it_and_peers_see_loading(self):
        a, b = self.pair(GAME_B)
        ha = self.menu_helper(a)
        self.send_list(ha, [(GAME_A, b"DIE HARD"), (GAME_B, b"LAST BRONX"), (0x777, b"ONLY THE MENU")])
        b.games_source = lambda: (1, [(GAME_A, "DIE HARD"), (GAME_B, "LAST BRONX")], False)
        self.until(lambda: b.peers[a.hid].games is not None and len(b.peers[a.hid].games) == 3, 10, "A's list at B")
        self.assertFalse(b.peers[a.hid].lflags & sb.L_PLAIN)     # the menu's list, not "has every game"
        self.partners(a, b)
        rows = {r[0]: r[1] for r in sb.pick_rows(dict(b.games_source()[1]), b.peers[a.hid].games)}
        self.assertEqual(rows[0x777], sb.GAME_THEIRS)            # B: "you don't have it"
        self.assertEqual(self.poll(ha)[0], sb.T_STATE)
        b.partner.pick(GAME_A)
        self.advance(1.0)
        t, _, body = self.poll(ha)
        self.assertEqual((t, body), (0x38, struct.pack(">IB", GAME_A, 2) + b"\x08DIE HARD\x01B"))
        self.assertEqual(self.poll(ha)[0], 0x38)                 # again until LOADING
        self.assertEqual(self.frame(ha, 0x1A, struct.pack(">IB", GAME_A, 0))[0], sb.T_OK)
        t, _, st = self.poll(ha)
        self.assertEqual(t, sb.T_STATE)
        tr = st[2 + 20 * st[1]:]
        self.assertEqual((tr[4:8], tr[8]), (struct.pack(">I", GAME_A), 1))   # pending game, loading here
        self.advance(1.0)
        self.assertEqual(self.row(b, "A")[0][:2], (sb.W_LOADING, GAME_A))
        a.presence.set_here(False)                                     # the menu boots the image: silent
        self.advance(5)
        self.assertEqual(self.row(b, "A")[0][:2], (sb.W_LOADING, GAME_A))
        ha.call = ha.new_call()                                  # the disc's switchboard re-attaches
        t, _, w = self.frame(ha, sb.T_HELLO, bytes([5]) + struct.pack(">II", 0x5F, GAME_A) + b"\x08DIE HARD")
        at = 6 + w[5] + 4
        self.assertEqual((w[at:at + 4], w[at + 5:at + 6]), (struct.pack(">I", GAME_A), b"B"))
        a.presence.set_here(True)
        self.advance(1.0)
        self.assertEqual(self.row(b, "A")[0][:2], (sb.W_SWITCHBOARD, GAME_A))
        self.assertEqual(len(ha.our_games.from_saturn), 3)                # kept: the disc's switchboard does not resend it
        b.set_local(game=GAME_A)                                 # B's MiSTer loaded it too
        self.advance(2.0)
        self.assertTrue(a.relay.patch and b.relay.patch and a.relay.start_body() and b.relay.start_body())

    def test_a_menu_that_cannot_load_ends_the_pending_start_for_good(self):
        a, b = self.pair(GAME_B)
        ha = self.menu_helper(a)
        self.partners(a, b)
        b.partner.pick(GAME_B)
        self.advance(1.0)
        self.assertEqual(self.poll(ha)[0], 0x38)
        self.assertEqual(self.frame(ha, 0x1A, struct.pack(">IB", GAME_B, 1))[0], sb.T_OK)
        self.assertEqual(a.partner.want, 0)
        # the pick is marked done: the check below alone passes without it whenever B's random id is the lower one
        self.assertGreaterEqual(a.partner.want_done_t, a.peers[b.hid].want_t)
        self.advance(3.0)
        self.assertEqual((a.partner.want, self.poll(ha)[0]), (0, sb.T_STATE))     # B's standing pick is not taken again
        b.partner.pick(GAME_A)                                      # a new pick is
        self.advance(1.0)
        self.assertEqual(a.partner.want, GAME_A)
        self.assertEqual(self.poll(ha)[0], 0x38)

    def test_a_pick_outside_the_menus_list_is_not_loaded(self):
        a, b = self.pair(GAME_B)
        ha = self.menu_helper(a)
        self.send_list(ha, [(GAME_A, b"DIE HARD")])
        self.partners(a, b)
        b.partner.pick(GAME_B)
        self.advance(1.0)
        self.assertEqual(self.poll(ha)[0], sb.T_STATE)

    def test_an_old_switchboard_is_never_sent_load(self):
        a, b = self.pair(GAME_B)
        ha = self.menu_helper(a, caps=0x5F)
        self.partners(a, b)
        b.partner.pick(GAME_B)
        self.advance(1.0)
        t, _, st = self.poll(ha)
        self.assertEqual(t, sb.T_STATE)
        self.assertEqual(st[2 + 20 * st[1] + 8], 0)              # not loading here: its player puts the disc in
        old = sb.Helper(os.path.join(self.dir, "a.txt"), links=a, shelf=sb.GameShelf(folders=[]), clock=self.clock)
        old.call = old.new_call()
        self.frame(old, sb.T_HELLO, bytes([4]) + struct.pack(">II", 0x3F, GAME_A) + b"\x08DIE HARD")
        self.assertEqual(self.frame(old, 0x12)[0], sb.T_STATE)


class CClient:
    """sbc.c built for the host (csbc_main.c), its UART wired to a Helper's handle(); frames it sent are kept."""

    def __init__(self, exe, helper):
        self.h, self.sent, self.dec, self.mute = helper, [], sb.Decoder(), False
        self.seqs = []                  # each sent frame's seq
        self.to_c, self.c_in = os.pipe()
        self.c_out, self.from_c = os.pipe()
        self.p = subprocess.Popen([exe, str(self.to_c), str(self.from_c)], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, pass_fds=(self.to_c, self.from_c))
        os.close(self.to_c)
        os.close(self.from_c)

    def __call__(self, line):
        self.p.stdin.write((line + "\n").encode())
        self.p.stdin.flush()
        out = self.p.stdout.fileno()
        while True:
            ready = select.select([out, self.c_out], [], [], 10)[0]
            if not ready:
                raise AssertionError("no answer to " + line)
            if self.c_out in ready:
                for t, seq, body in self.dec.feed(os.read(self.c_out, 4096)):
                    self.sent.append((t, body))
                    self.seqs.append(seq)
                    reply = self.h.handle(self.h.call, t, seq, body)
                    if reply and not self.mute:
                        os.write(self.c_in, reply)
            elif out in ready:
                return self.p.stdout.readline().decode().strip()

    def close(self):
        self.p.stdin.close()
        self.p.wait()
        self.p.stdout.close()
        os.close(self.c_in)
        os.close(self.c_out)


class MenuClientC(Lobby):
    """MenuClient's exchanges made by sbc.c itself, so a Satiator menu can use it unchanged."""
    pair, idx = Ask.pair, Ask.idx
    partners = MenuClient.partners

    @classmethod
    def setUpClass(cls):
        cc = shutil.which("cc")
        if not cc:
            raise unittest.SkipTest("no host cc")
        cls.bin = tempfile.mkdtemp()
        cls.exe = os.path.join(cls.bin, "csbc")
        subprocess.check_call([cc, "-std=c99", "-Wall", "-Werror", "-D_POSIX_C_SOURCE=200809L",
                               "-I", os.path.join(HERE, "stub"), "-I", SB, "-o", cls.exe,
                               os.path.join(HERE, "csbc_main.c"),
                               os.environ.get("SBC_UNDER_TEST") or os.path.join(SB, "sbc.c"),
                               os.path.join(SB, "sbframe.c")])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.bin)

    def client(self, a, hello="hello 15F 4 0 SATIATOR MENU"):
        with open(os.path.join(self.dir, "a.txt"), "w") as f:
            f.write("A\n")
        ha = sb.Helper(os.path.join(self.dir, "a.txt"), links=a, shelf=sb.GameShelf(folders=[]), clock=self.clock)
        ha.call = ha.new_call()
        c = CClient(self.exe, ha)
        self.addCleanup(c.close)
        self.assertEqual(c(hello)[:4], "ok A")
        return ha, c

    def test_a_menu_hello_loads_its_list_and_is_sent_the_partners_pick(self):
        a, b = self.pair(GAME_B)
        ha, c = self.client(a)
        self.assertEqual(c.sent[0], (sb.T_HELLO, bytes([SBC_VERSION]) + struct.pack(">II", 0x15F, 0) + b"\x0dSATIATOR MENU"))
        self.assertTrue(int(c("hello 15F 4 0 SATIATOR MENU").split()[2], 16) & 0x80)
        self.assertEqual(c("mygames 1 %X=DIE_HARD %X=LAST_BRONX 777=ONLY_THE_MENU" % (GAME_A, GAME_B)), "1")
        self.assertEqual(ha.our_games.from_saturn, {GAME_A: "DIE HARD", GAME_B: "LAST BRONX", 0x777: "ONLY THE MENU"})
        self.partners(a, b)
        self.assertEqual(c("poll")[0], "1")
        b.partner.pick(GAME_A)
        self.advance(1.0)
        self.assertEqual(c("poll"), "3 %08X 2 DIE HARD|B" % GAME_A)
        self.assertEqual(c("loading %X 0" % GAME_A), "1")
        self.assertEqual(c.sent[-1], (0x1A, struct.pack(">IB", GAME_A, 0)))
        self.assertEqual(c("poll")[0], "1")

    def test_a_lockstep_start_carries_the_session_seed_after_the_name(self):
        a, b = self.pair(GAME_B)
        ha, c = self.client(a, "hello_sb %X GUARDIAN HEROES" % GAME_A)
        a.ls = sb.Lockstep(a)
        a.ls._begin(0x1234567, GAME_A, 6, 4, 1, b.hid, 2)
        self.assertEqual(c("poll_sb"), "2 %08X 2 4C530602 %08X" % (GAME_A, sb.ls_session_seed(0x1234567)))
        a.ls.boot.pending = a.ls.boot.pending[:22]                     # an older helper: nothing after the name
        self.assertEqual(c("poll_sb"), "2 %08X 2 4C530602 00000000" % GAME_A)

    def test_our_own_pick_answers_3_and_the_load_follows(self):
        a, b = self.pair(GAME_B)
        ha, c = self.client(a)
        self.partners(a, b)
        self.assertEqual(c("pick %X" % GAME_A), "3")
        load = c("poll")
        self.assertEqual((load[:13], load.split("|")[1]), ("3 %08X 1 " % GAME_A, "B"))

    def test_an_unanswered_poll_after_a_load_is_not_another_load(self):
        a, b = self.pair(GAME_B)
        ha, c = self.client(a)
        self.partners(a, b)
        b.partner.pick(GAME_B)
        self.advance(1.0)
        self.assertEqual(c("poll")[0], "3")
        c.mute = True
        self.assertEqual(c("poll"), "0 256")      # SB_E_NO_ANSWER

    def test_one_try_a_call_then_the_same_request_resends_with_its_seq(self):
        """sbc_step: a menu that keeps drawing gets SB_E_PENDING after one unanswered try; the same request made next
        goes again with the same seq and the tries it had left."""
        a, b = self.pair(GAME_B)
        ha, c = self.client(a)
        self.assertEqual(c("step 1"), "1")
        c.mute = True
        n = len(c.sent)
        self.assertEqual(c("poll"), "0 258")      # SB_E_PENDING, after one frame
        self.assertEqual(len(c.sent), n + 1)
        c.mute = False
        self.assertEqual(c("poll")[0], "1")
        self.assertEqual((len(c.sent), c.seqs[-1]), (n + 2, c.seqs[-2]))     # its seq kept
        c.mute = True
        self.assertEqual(c("poll"), "0 258")
        self.assertEqual(c("poll"), "0 256")      # its last try: SB_E_NO_ANSWER
        self.assertEqual(c.seqs[-1], c.seqs[-2])
        self.assertEqual(c("poll"), "0 258")      # a new request: a new seq
        self.assertNotEqual(c.seqs[-1], c.seqs[-2])
        c.mute = False
        self.assertEqual(c("step 0"), "0")
        self.assertEqual(c("poll")[0], "1")

    def test_a_menu_that_cannot_load_says_so(self):
        a, b = self.pair(GAME_B)
        ha, c = self.client(a)
        self.partners(a, b)
        b.partner.pick(GAME_B)
        self.advance(1.0)
        self.assertEqual(c("poll")[0], "3")
        self.assertEqual(c("loading %X 1" % GAME_B), "1")
        self.assertEqual((c.sent[-1], a.partner.want), ((0x1A, struct.pack(">IB", GAME_B, 1)), 0))

    def test_a_long_list_goes_in_full_pages_and_an_empty_one_in_one(self):
        a, b = self.pair(GAME_B)
        ha, c = self.client(a)
        rows = {0x100 + i: "GAME %02d %s" % (i, "X" * 16) for i in range(11)}
        self.assertEqual(c("mygames 4 " + " ".join("%X=%s" % (g, t.replace(" ", "_")) for g, t in rows.items())), "1")
        self.assertEqual(ha.our_games.from_saturn, rows)
        pages = [body for t, body in c.sent if t == 0x19]
        self.assertEqual([(p[3], p[4]) for p in pages], [(0, 4), (4, 4), (8, 3)])
        self.assertTrue(all(len(p) <= 126 for p in pages))
        self.assertEqual(c("mygames 5"), "1")
        self.assertEqual((c.sent[-1], ha.our_games.from_saturn), ((0x19, bytes([5, 0, 0, 0, 0])), {}))

    def test_the_switchboards_own_calls_are_unchanged(self):
        a, b = self.pair(GAME_B)
        ha, c = self.client(a, hello="hello_sb %X DIE HARD" % GAME_A)
        self.assertEqual(c.sent[0], (sb.T_HELLO, bytes([SBC_VERSION]) + struct.pack(">II", 0x5F | sb.CAP_ROSTER | sb.CAP_DEBUG, GAME_A) +
                                     b"\x08DIE HARD"))
        self.partners(a, b)
        b.partner.pick(GAME_B)
        self.advance(1.0)
        self.assertEqual(c("poll_sb")[0], "1")
        self.assertEqual(c("poll")[0], "1")         # LOAD is never sent without caps 100


class GameLists(Lobby):
    def test_lists_are_swapped_on_link_and_rows_say_why(self):
        a, b = self.make("A"), self.make("B")
        a.games_source = lambda: (3, [(GAME_A, "DIE HARD"), (0x111, "TOUGE"), (0x222, "WINTER HEAT")], False)
        b.games_source = lambda: (9, [(GAME_A, "DIE HARD"), (0x333, "LAST BRONX"), (0x223, "WINTER HEAT")], False)
        self.until(lambda: self.meshed([a, b]), 20, "linked")
        self.until(lambda: a.peers[b.hid].games is not None and b.peers[a.hid].games is not None, 10, "lists")
        rows = sb.pick_rows(dict(a.games_source()[1]), a.peers[b.hid].games)
        self.assertEqual(rows[0], (GAME_A, sb.GAME_HERE | sb.GAME_THEIRS | sb.GAME_PLAYABLE, "DIE HARD"))
        why = {r[0]: r[1] for r in rows}
        self.assertEqual(why[0x111], sb.GAME_HERE)                      # they don't have it
        self.assertEqual(why[0x333], sb.GAME_THEIRS)                    # you don't have it
        self.assertEqual(why[0x222], sb.GAME_HERE | sb.GAME_OTHER_VERSION)
        self.assertEqual(why[0x223], sb.GAME_THEIRS | sb.GAME_OTHER_VERSION)
        plain = sb.pick_rows(None, a.peers[b.hid].games)                # a plain Saturn: put in any of theirs
        self.assertTrue(all(r[1] & sb.GAME_PLAYABLE for r in plain))

    def test_a_new_list_is_fetched(self):
        a, b = self.make("A"), self.make("B")
        games = [(GAME_A, "DIE HARD")]
        b.games_source = lambda: (len(games), list(games), False)
        self.until(lambda: self.meshed([a, b]), 20, "linked")
        self.until(lambda: a.peers[b.hid].games == {GAME_A: "DIE HARD"}, 10, "first list")
        games += [(0x1000 + i, "GAME %d" % i) for i in range(60)]       # more than one datagram
        self.until(lambda: len(a.peers[b.hid].games or {}) == 61, 10, "second list")


if __name__ == "__main__":
    unittest.main()
