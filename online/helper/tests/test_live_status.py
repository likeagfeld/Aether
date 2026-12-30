#!/usr/bin/env python3
"""Live status: what the helper tells the Aether page's "who is playing" board of its own player, when, and that
it cannot touch play. A fake page on loopback only (no name looked up, no certificate, nothing leaves the machine);
the simulated lobby of test_rooms for what a report holds.  python3 -m unittest -v test_live_status

LIVE_RERUN=1 also runs the relay and lockstep suites again (real helpers on loopback) with every helper reporting to
a page that never answers, one that refuses and a slow one, and compares each test's result with the plain run.
LIVE_FEED_SERVICE=path/to/aether_feed.py checks every report against the page's own service."""

import importlib.util
import inspect
import io
import json
import logging
import os
import re
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest import mock

import test_lobby
import test_rooms
import test_web

sb = test_lobby.sb
BM = test_rooms.BM
FIELDS = {"v", "key", "state", "name", "room", "seats", "taken", "host", "private", "title"}
TITLE_RE = re.compile(r"[ -~]{1,24}")       # the service's rule for a title
MAX_BODY = 512                              # ... and for a report's bytes
ANSWERS = {"ok": b"HTTP/1.0 204 No Content\r\nContent-Length: 0\r\n\r\n",
           "slow": b"HTTP/1.0 204 No Content\r\nContent-Length: 0\r\n\r\n",
           "refuse": b"HTTP/1.0 429 Too Many Requests\r\nContent-Length: 0\r\n\r\n",
           "flood": b"HTTP/1.0 204 No Content\r\n\r\n",
           "rubbish": b"\x00\xff\x00\xffnot an answer at all\r\n\r\n",
           "almost": b"HTTP/1.0 2049 Odd\r\n\r\n"}
# the release tree's open wall-clock reds (not this change's): left out of the comparison
K7 = ("test_peer_frozen_mid_game_both_games_redial_and_rejoin", "test_relay_into_the_saturn_keeps_the_fifo_window",
      "test_peer_lost_mid_game_then_relinked", "test_mismatched_games")
QUICK = ["test_rooms.E2E", "test_web.Live"]                         # a lockstep start and a lockstep game
FULL = QUICK + ["test_e2e.Play", "test_e2e.Stop", "test_e2e.Lobby"]     # real helpers in a lobby: relay games, stops


def wait(cond, secs=10.0):
    """Until cond() (a condition, never a timing): True when it came."""
    end = time.monotonic() + secs
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.005)
    return bool(cond())


class Board(threading.Thread):
    """A page on loopback. mode: ok, slow (delay s, then 204), refuse (429), mute (takes the call, never answers),
    flood (204, then bytes for as long as they are taken), rubbish, almost, redirect (301 to `to`)."""

    def __init__(self, mode="ok", delay=0.0, to=None):
        threading.Thread.__init__(self, daemon=True)
        self.mode, self.delay, self.to = mode, delay, to
        self.lsock = socket.socket()
        self.lsock.bind(("127.0.0.1", 0))
        self.lsock.listen(64)
        self.lsock.settimeout(0.1)
        self.url = "http://127.0.0.1:%d/aether/report" % self.lsock.getsockname()[1]
        self.hits, self.reqs, self.held, self.flooded, self.done, self.busy = 0, [], [], 0, False, 0
        self.start()

    def run(self):
        while not self.done:
            try:
                c, _ = self.lsock.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            self.hits += 1
            if self.mode == "mute":
                self.held.append(c)
            else:
                threading.Thread(target=self.serve, args=(c, self.mode), daemon=True).start()

    def serve(self, c, mode):
        c.settimeout(5)
        self.busy += 1
        try:
            raw = b""
            while b"\r\n\r\n" not in raw:
                got = c.recv(4096)
                if not got:
                    return
                raw += got
            head, _, body = raw.partition(b"\r\n\r\n")
            m = re.search(br"content-length: *(\d+)", head, re.I)
            while len(body) < (int(m.group(1)) if m else 0):
                got = c.recv(4096)
                if not got:
                    break
                body += got
            if self.delay:
                time.sleep(self.delay)
            c.sendall(b"HTTP/1.0 301 Moved\r\nLocation: " + self.to.encode() + b"\r\n\r\n" if mode == "redirect" else
                      ANSWERS[mode])
            self.reqs.append((head, body))
            while mode == "flood" and self.flooded < 1 << 26:
                self.flooded += c.send(b"x" * 65536)
        except OSError:
            pass
        finally:
            c.close()
            self.busy -= 1

    def bodies(self):
        return [json.loads(b.decode()) for _, b in self.reqs]

    def close(self):
        self.done = True
        self.lsock.close()
        for c in self.held:
            c.close()


def service():
    """The page's own service (aether_feed.py), where there is one: LIVE_FEED_SERVICE, or online/livefeed in the tree."""
    path = os.environ.get("LIVE_FEED_SERVICE") or os.path.join(test_lobby.REPO, "livefeed", "aether_feed.py")
    if not os.path.exists(path):
        return None
    spec = importlib.util.spec_from_file_location("aether_feed", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Report(test_rooms.Rooms):
    """What a report holds: where the player is, the lobby name, the room, the game's title from our own table."""

    def test_outside_the_lobby_there_is_none(self):
        a = self.make("A", online=False)
        self.assertFalse(a.lobby.joined)
        self.assertIsNone(sb.live_report(a))

    def test_the_name_is_always_sent_and_the_helper_holds_no_choice(self):
        """No hiding and no opt-out: nothing of a player's can take the name out of the report or stop it."""
        a, b = self.group("ALICE", "BOB")
        for gone in ("LIVE_MODES", "LIVE_DEFAULT"):
            self.assertFalse(hasattr(sb, gone), gone)
        for gone in ("live", "set_live", "live_mode"):
            self.assertFalse(hasattr(a, gone), gone)
        a.rooms.create()
        self.advance(2.5)
        for value in ("hide", "anon", None, False):         # nothing a state file or a page could have set counts
            a.live = value
            self.assertEqual(sb.live_report(a)["name"], "ALICE", value)
            del a.live

    def test_in_the_lobby_the_name_and_nothing_of_a_room(self):
        a, b = self.group("ALICE", "BOB")
        self.assertEqual(sb.live_report(a), {"v": 1, "state": "lobby", "name": "ALICE"})

    def test_a_room_its_seats_the_host_and_the_title_once_a_game_is_picked(self):
        a, b = self.group("ALICE", "BOB", games={BM: "SATURN BOMBERMAN"})
        a.rooms.create()
        self.advance(2.5)
        rid = a.rooms.room().rid
        self.assertEqual(sb.live_report(a), {"v": 1, "state": "room", "name": "ALICE", "room": "%08x" % rid,
                                             "seats": sb.ROOM_SEATS_MAX, "taken": 1, "host": True, "private": False})
        a.rooms.set_game(BM)
        b.rooms.join(rid)
        self.advance(2.5)
        self.assertEqual(sb.live_report(a), {"v": 1, "state": "room", "name": "ALICE", "room": "%08x" % rid,
                                             "seats": sb.game_seats("SATURN BOMBERMAN")[0], "taken": 2, "host": True,
                                             "private": False, "title": "SATURN BOMBERMAN"})
        self.assertEqual(sb.live_report(b), dict(sb.live_report(a), name="BOB", host=False))

    def test_a_private_room_says_so_and_still_says_what_it_plays(self):
        a, b = self.group("ALICE", "BOB", games={BM: "SATURN BOMBERMAN"})
        a.rooms.create(private=True)
        a.rooms.set_game(BM)
        self.advance(2.5)
        got = sb.live_report(a)
        self.assertEqual((got["private"], got["title"]), (True, "SATURN BOMBERMAN"))

    def test_playing_and_watching(self):
        a, b = self.group("ALICE", "BOB", games={BM: "SATURN BOMBERMAN"})
        a.rooms.create()
        a.rooms.set_game(BM)
        self.advance(2.5)
        b.rooms.join(a.rooms.room().rid, watch=True)
        self.advance(2.5)
        for phase, want in ((sb.PH_LOADING, ("room", "room")), (sb.PH_WAITING, ("room", "room")),
                            (sb.PH_PLAYING, ("playing", "watching")), (sb.PH_IDLE, ("room", "room"))):
            a.rooms.room().phase = b.rooms.room().phase = phase
            self.assertEqual((sb.live_report(a)["state"], sb.live_report(b)["state"]), want, phase)

    def test_a_game_that_is_not_in_our_table_is_unlisted_and_nothing_of_it_is_sent(self):
        a, b = self.group("ALICE", "BOB")
        a.rooms.create()
        self.advance(2.5)
        r = a.rooms.room()
        self.assertNotIn("title", sb.live_report(a))                    # no game yet: no title
        r.game, r.title = 0x5EC2E7AB, "MY SECRET PROTOTYPE"
        got = sb.live_report(a)
        self.assertEqual(got["title"], "Unlisted game")
        self.assertNotIn("PROTOTYPE", json.dumps(got))
        self.assertNotIn("5ec2e7ab", json.dumps(got).lower())
        r.game, r.title = 0, "<script>alert(1)</script>"                 # a host's own words are never passed on
        self.assertEqual(sb.live_report(a)["title"], "Unlisted game")
        r.game, r.title = next(iter(sb.ROOM_GAME_IDS)), "ANYTHING"      # a known number: our table's title, not theirs
        self.assertEqual(sb.live_report(a)["title"], sb.ROOM_GAME_IDS[r.game])

    def test_a_name_the_lobby_would_not_show_is_left_out(self):
        a, b = self.group("ALICE", "BOB")
        for bad in ("", "alice", "THIRTEEN CHARS", " PAD", "PAD ", "A\nB", "A<B"):
            a.local["name"] = bad
            self.assertNotIn("name", sb.live_report(a), bad)
        for good in ("A", "FOX 1", "TWELVE CHARS", "A.B!C?D_E-F"):
            a.local["name"] = good
            self.assertEqual(sb.live_report(a)["name"], good)

    def test_seats_stay_inside_what_the_page_takes(self):
        a, b = self.group("ALICE", "BOB")
        a.rooms.create()
        self.advance(2.5)
        r = a.rooms.room()
        r.seats = [(bytes([i]) * 8, 0) for i in range(20)]
        got = sb.live_report(a)
        self.assertEqual((got["seats"], got["taken"]), (16, 16))
        r.seats = []
        got = sb.live_report(a)
        self.assertEqual((got["seats"], got["taken"]), (1, 0))

    def test_the_seats_are_the_games_and_the_wait_line_is_not_seated(self):
        """A full two-player game with a third member next up is 2 of 2 (the page calls a room with a free seat open),
        not 3 of 12."""
        a, b = self.group("ALICE", "BOB")
        a.rooms.create()
        self.advance(2.5)
        r = a.rooms.room()
        two = next(g for g, t in sb.ROOM_GAME_IDS.items() if sb.game_seats(t, g)[0] == 2)
        r.game, r.title = two, sb.ROOM_GAME_IDS[two]
        r.seats = [(a.hid, 0), (b.hid, 0), (bytes(8), 0)] + [None] * (sb.ROOM_SEATS_MAX - 3)
        got = sb.live_report(a)
        self.assertEqual((got["seats"], got["taken"]), (2, 2))
        r.phase = sb.PH_PLAYING
        self.assertEqual(sb.live_report(a)["state"], "playing")
        r.seats[0], r.seats[2] = r.seats[2], r.seats[0]             # we are the one next up: we watch the game
        self.assertEqual(sb.live_report(a)["state"], "watching")
        r.seats[0], r.seats[2] = r.seats[2], r.seats[0]
        r.phase = sb.PH_IDLE
        r.seats[1] = None
        self.assertEqual(sb.live_report(a)["taken"], 1)             # the one next up does not fill the free seat
        r.game, r.title = 0, ""
        got = sb.live_report(a)
        self.assertEqual((got["seats"], got["taken"]), (sb.ROOM_SEATS_MAX, 2))     # no game yet: the room's own

    def everything(self):
        """One helper's reports through a whole evening, each as the thread would send it (the key added)."""
        a, b = self.group("TWELVE CHARS", "BOB", games={BM: "SATURN BOMBERMAN"})
        live = sb.LiveStatus(url="http://127.0.0.1:9/aether/report", clock=self.clock)
        out = [sb.live_report(a)]
        a.rooms.create(private=True)
        self.advance(2.5)
        out.append(sb.live_report(a))
        longest = max((g[0] for g in sb.ROOM_GAMES), key=len)
        for title, game in (("SATURN BOMBERMAN", BM), (longest, 0), ("NOT A GAME OF OURS", 0x12345678)):
            r = a.rooms.room()
            r.game, r.title = game, title
            for phase in (sb.PH_IDLE, sb.PH_PLAYING):
                r.phase = phase
                out.append(sb.live_report(a))
        self.assertEqual(sorted(set(d["state"] for d in out)), ["lobby", "playing", "room"])
        return a, live, [dict(d, key=live.key) for d in out] + [{"v": 1, "state": "gone", "key": live.key}]

    def test_only_these_fields_and_nothing_that_names_a_household(self):
        a, live, reports = self.everything()
        b = self.all[1]
        self.assertRegex(live.key, r"^[0-9a-f]{32}$")
        self.assertNotEqual(live.key, sb.LiveStatus(url="http://127.0.0.1:9/x").key)    # made anew each start
        secrets = [a.hid.hex(), b.hid.hex(), a.ext[0], b.ext[0], "BOB", "198.51.100", "192.168."]
        for d in reports:
            raw = json.dumps(d, separators=(",", ":"))
            self.assertLessEqual(set(d), FIELDS | {"key"}, d)
            for s in secrets:
                self.assertNotIn(s.lower(), raw.lower(), (s, d))
            self.assertNotIn(a.hid.hex()[:8], live.key)
            self.assertLessEqual(len(raw.encode()), MAX_BODY, raw)
        print("\nlive status: a report's body is %d to %d bytes (the service takes %d)" % (
            min(len(json.dumps(d, separators=(",", ":"))) for d in reports),
            max(len(json.dumps(d, separators=(",", ":"))) for d in reports), MAX_BODY), file=sys.stderr)

    def test_every_title_we_can_send_fits_the_pages_rule(self):
        for title in [g[0] for g in sb.ROOM_GAMES] + list(sb.ROOM_GAME_IDS.values()) + [sb.LIVE_UNLISTED]:
            self.assertTrue(TITLE_RE.fullmatch(title), title)
        for game in sb.ROOM_GAME_IDS:                                   # every number has its row (no StopIteration)
            self.assertEqual(sb._room_game("", game)[0], sb.ROOM_GAME_IDS[game])

    def test_the_pages_own_service_takes_every_report(self):
        feed = service()
        if feed is None:
            self.skipTest("no aether_feed.py here (LIVE_FEED_SERVICE, or online/livefeed): the report's form is "
                          "checked against the service on the test branch")
        a, live, reports = self.everything()
        games = feed.load_games(os.path.join(test_lobby.REPO, "aether", "games.json"))
        board = feed.Board(games)
        for d in reports:
            for d in (d, {k: v for k, v in d.items() if k != "name"}):                  # named, and without a name
                rep = feed.parse_report(json.dumps(d, separators=(",", ":")).encode())  # Refused: not the agreed form
                self.assertEqual(board.report("198.51.100.7", rep), 204, d)
        with open(os.path.join(test_lobby.REPO, "aether", "games.json")) as f:
            ready = [g for g in json.load(f)["games"] if g.get("aether_ready") is not False]
        self.assertTrue(ready)
        ours = set(g[0] for g in sb.ROOM_GAMES)
        for g in ready:                 # every released game: the title we send is the one the page knows it by
            self.assertIn(g["title"], ours, g["title"])
            board = feed.Board(games)
            d = dict(reports[2], title=g["title"], key=live.key, private=False)
            self.assertEqual(board.report("198.51.100.7", feed.parse_report(json.dumps(d).encode())), 204)
            shown = board.snapshot()["rooms"][0]["game_display"]
            self.assertEqual(shown + " (Aether)", g["display_name"])
        board = feed.Board(games)             # a player without a name: counted, the room and its game shown
        d = {k: v for k, v in dict(reports[2], title="SATURN BOMBERMAN").items() if k != "name"}
        self.assertEqual(board.report("198.51.100.7", feed.parse_report(json.dumps(d).encode())), 204)
        snap = board.snapshot()
        self.assertEqual((snap["online_count"], snap["users"], snap["recent"]), (1, [], []))
        room = snap["rooms"][0]
        self.assertEqual((room["game_display"], room["players"], room["host"], room["hidden_members"]),
                         ("Saturn Bomberman", [], None, 1))
        self.assertNotIn("TWELVE", json.dumps(snap))
        board = feed.Board(games)
        d = dict(reports[2], title=sb.LIVE_UNLISTED, key=live.key)
        board.report("198.51.100.7", feed.parse_report(json.dumps(d).encode()))
        self.assertEqual(board.snapshot()["rooms"][0]["game_display"], "Unlisted game")


class Reporter(unittest.TestCase):
    """When a report goes out, and that a page that is down, silent, slow or hostile costs the loop nothing."""

    def setUp(self):
        self.clock = test_lobby.Clock()
        self.L = types.SimpleNamespace()
        self.state, self.looks = None, 0                # what live_report says of our player; how often it is asked

        def report(L):
            self.looks += 1
            return self.state
        p = mock.patch.object(sb, "live_report", report)
        p.start()
        self.addCleanup(p.stop)
        self.boards, self.offers = [], 0
        self.before = set(threading.enumerate())

    def tearDown(self):
        for b in self.boards:
            b.close()

    def board(self, mode="ok", **kw):
        b = Board(mode, **kw)
        self.boards.append(b)
        return b

    def live(self, board):
        live = sb.LiveStatus(url=board.url, clock=self.clock)
        offer = live._offer

        def counted(d):
            self.offers += 1
            offer(d)
        live._offer = counted
        return live

    def tick(self, live, secs=1.0, settle=True):
        """One second of the loop; a report offered is waited for, so each test counts reports and not their timing."""
        self.clock.t += secs
        n = self.offers
        live.tick(self.L)
        if settle and self.offers != n:
            self.assertTrue(wait(lambda: live.calls == self.offers), "the report never ended")

    def threads(self):
        return [t for t in threading.enumerate() if t not in self.before and t.name == "live status"]

    def test_a_change_is_one_report_and_then_one_a_minute(self):
        b = self.board()
        live = self.live(b)
        for _ in range(30):
            self.tick(live)
        self.assertEqual((self.offers, b.hits, self.threads()), (0, 0, []))     # not in the lobby: nothing at all
        self.state = {"v": 1, "state": "lobby", "name": "FOX"}
        self.tick(live)
        self.assertEqual(b.bodies(), [{"v": 1, "state": "lobby", "name": "FOX", "key": live.key}])
        for _ in range(59):
            self.tick(live)
        self.assertEqual(len(b.reqs), 1)
        self.tick(live)
        self.assertEqual(len(b.reqs), 2)                                        # the keep-alive, 60 s on
        self.assertEqual(b.bodies()[1], b.bodies()[0])
        self.assertTrue(live.ok)

    def test_the_loop_looks_once_a_second_and_a_pass_in_between_is_one_compare(self):
        live = self.live(self.board())
        self.state = {"v": 1, "state": "lobby", "name": "FOX"}
        for _ in range(3000):                               # a game's loop: 300 passes a second for ten seconds
            self.tick(live, 1 / 300.0)
        self.assertLessEqual(self.looks, 11)
        self.assertEqual(self.offers, 1)

    def test_changes_are_at_least_five_seconds_apart_and_the_newest_is_the_one_sent(self):
        b = self.board()
        live = self.live(b)
        self.state = {"v": 1, "state": "lobby", "name": "FOX"}
        self.tick(live)
        for i in range(4):                                  # a room whose seats flicker
            self.state = {"v": 1, "state": "room", "name": "FOX", "room": "0000beef", "seats": 4, "taken": i,
                          "host": False, "private": False}
            self.tick(live)
        self.assertEqual(len(b.reqs), 1)
        self.tick(live)
        self.assertEqual([d.get("taken") for d in b.bodies()], [None, 3])
        for i in range(600):                                # a host flipping its room ten times a second for a minute
            self.state = dict(self.state, taken=i % 4)
            self.tick(live, 0.1)
        self.assertLessEqual(len(b.reqs), 2 + 12)

    def test_leaving_the_lobby_is_one_gone_and_then_silence(self):
        b = self.board()
        live = self.live(b)
        self.state = {"v": 1, "state": "lobby", "name": "FOX"}
        self.tick(live)
        self.state = None
        for _ in range(300):
            self.tick(live)
        self.assertEqual(b.bodies()[1:], [{"v": 1, "state": "gone", "key": live.key}])

    def test_a_clean_stop_says_gone_once(self):
        b = self.board()
        live = self.live(b)
        self.state = {"v": 1, "state": "lobby", "name": "FOX"}
        self.tick(live)
        live.close()
        live.close(wait=True)
        self.assertTrue(wait(lambda: len(b.reqs) == 2 and not live.thread.is_alive()))
        self.assertEqual(b.bodies()[1], {"v": 1, "state": "gone", "key": live.key})

    def test_a_stop_with_nothing_told_says_nothing_and_ends_the_thread(self):
        b = self.board()
        live = self.live(b)
        self.state = {"v": 1, "state": "lobby", "name": "FOX"}
        self.tick(live)
        self.state = None
        for _ in range(6):
            self.tick(live)
        self.assertEqual(len(b.reqs), 2)                    # lobby, gone
        live.close()
        live.close(wait=True)
        self.assertTrue(wait(lambda: not live.thread.is_alive()))
        self.assertEqual(len(b.reqs), 2)

    def test_a_stop_does_not_wait_for_a_page_that_never_answers(self):
        b = self.board("mute")
        live = self.live(b)
        self.state = {"v": 1, "state": "lobby", "name": "FOX"}
        self.tick(live, settle=False)
        self.assertTrue(wait(lambda: b.hits == 1))
        with mock.patch.object(sb, "LIVE_STOP_S", 0.05):
            live.close()
            live.close(wait=True)                           # returns: the thread is still in its call
        self.assertTrue(live.thread.is_alive())
        self.assertTrue(live.thread.daemon)                 # ... and never keeps the process

    def test_the_request_is_small_plain_and_carries_nothing_else(self):
        b = self.board()
        live = self.live(b)
        self.state = {"v": 1, "state": "watching", "name": "TWELVE CHARS", "room": "0000beef", "seats": 12,
                      "taken": 12, "host": False, "private": True, "title": "FIRE PRO WRESTLING S"}
        self.tick(live)
        head, body = b.reqs[0]
        lines = head.decode().split("\r\n")
        self.assertEqual(lines[0], "POST /aether/report HTTP/1.1")
        self.assertEqual(sorted(ln.split(":")[0].lower() for ln in lines[1:]),
                         ["accept-encoding", "connection", "content-length", "content-type", "host"])
        self.assertIn("Connection: close", lines)
        self.assertEqual(body, json.dumps(dict(self.state, key=live.key), separators=(",", ":")).encode())
        self.assertLessEqual(len(body), MAX_BODY)
        print("\nlive status: the largest report is %d bytes on the wire before TLS (%d of headers, %d of body)" % (
            len(head) + 4 + len(body), len(head) + 4, len(body)), file=sys.stderr)
        self.assertLessEqual(len(head) + 4 + len(body), 400)

    def test_the_address_is_https_and_the_switch_is_off(self):
        self.assertIs(sb.LIVE_STATUS, False)
        self.assertRegex(sb.LIVE_URL, r"^https://[a-z0-9.-]+/aether/report$")
        self.assertEqual((sb.LIVE_KEEP_S, sb.LIVE_MIN_S), (60.0, 5.0))
        self.assertLessEqual(sb.LIVE_TIMEOUT_S, 5.0)
        self.assertLess(sb.LIVE_STOP_S + 3.0, sb.STOP_CLOSE_S)      # beside the 3 s a deregister may take

    # -- a page that is down, silent, slow or hostile --

    def many(self, live, n=200):
        """n more seconds of a player whose state changes every second: every tick comes back."""
        for i in range(n):
            self.state = {"v": 1, "state": "room", "name": "FOX", "room": "0000beef", "seats": 4, "taken": i % 4,
                          "host": False, "private": False}
            self.tick(live, settle=False)
            self.assertLessEqual(len(live.box), 1)
        self.assertEqual(len(self.threads()), 1)

    def test_a_page_that_never_answers_holds_one_call_and_no_lock_the_loop_takes(self):
        b = self.board("mute")
        live = self.live(b)
        shelf = sb.GameShelf(folders=[tempfile.mkdtemp()])
        with mock.patch.object(sb, "LIVE_TIMEOUT_S", 60.0):
            self.state = {"v": 1, "state": "lobby", "name": "FOX"}
            self.tick(live, settle=False)
            self.assertTrue(wait(lambda: b.hits == 1))                  # the thread is in its call now, and stays
            self.many(live)
            # the locks the loop and the play paths take: the log's, the games shelf's. None is the thread's.
            locks = [h.lock for h in logging.getLogger().handlers + sb.log.handlers if h.lock is not None]
            locks += [logging._lock, shelf.lock]
            for lock in locks:
                self.assertTrue(lock.acquire(False), lock)
                lock.release()
            sb.log.info("the loop's own log line still goes out")
            self.assertEqual((b.hits, live.calls), (1, 0))              # one call, however much changed meanwhile
            self.assertGreater(self.offers, 30)
            self.assertEqual(len(live.box), 1)                          # only the newest waits; nothing piles up
            self.assertEqual(live.box[0]["taken"], self.state["taken"])

    def test_the_loops_side_never_waits_and_the_thread_never_touches_the_helper(self):
        loop = inspect.getsource(sb.LiveStatus.tick) + inspect.getsource(sb.LiveStatus._offer)
        for word in (".acquire(", ".join(", "recv", "connect", "request(", "sleep", "getresponse", ".put(", ".get(",
                     "import "):
            self.assertNotIn(word, loop, word)
        stop = inspect.getsource(sb.LiveStatus.close)
        self.assertEqual((stop.count(".join(LIVE_STOP_S)"), stop.count(".acquire(")), (1, 0))
        thread = inspect.getsource(sb.LiveStatus._run)
        for word in ("log.", "logging", "self.L", "links", "rooms", "shelf", ".lock", "mm_q", "urlopen", "getresponse",
                     "while True", "retry", "sleep"):
            self.assertNotIn(word, thread, word)
        self.assertEqual(thread.count("self.wake.acquire()"), 1)        # its one wait: for the loop's next report
        self.assertIn("create_default_context()", thread)               # the certificate is checked
        with open(test_lobby.SUT) as f:
            head = f.read().split('"""', 2)[2].split("\ndef ", 1)[0]
        for mod in ("http.client", "ssl", "urllib"):                    # a helper that reports nothing loads none
            self.assertNotRegex(head, r"(?m)^import %s\b" % re.escape(mod))

    def test_a_refusal_a_closed_port_rubbish_and_a_slow_page_each_cost_one_dropped_report(self):
        closed = socket.socket()
        closed.bind(("127.0.0.1", 0))
        gone_url = "http://127.0.0.1:%d/aether/report" % closed.getsockname()[1]
        closed.close()
        for mode in ("refuse", "rubbish", "almost", "closed"):
            with self.subTest(mode=mode):
                b = self.board("ok" if mode == "closed" else mode)
                live = self.live(b)
                if mode == "closed":
                    live.url = gone_url
                self.offers = 0
                self.state = {"v": 1, "state": "lobby", "name": "FOX"}
                for _ in range(601):
                    self.tick(live)
                self.assertEqual((self.offers, live.calls, live.ok), (11, 11, False))   # ten minutes: 1 + 10
                if mode != "closed":
                    self.assertEqual(b.hits, 11)                        # never a second try of one report
                live.close()
                self.assertTrue(wait(lambda: not live.thread.is_alive()))
        b = self.board("slow", delay=0.3)
        live = self.live(b)
        self.offers = 0
        for _ in range(8):
            self.tick(live)
        self.many(live, 20)
        self.assertTrue(wait(lambda: live.calls >= 2))
        self.assertTrue(live.ok)
        self.assertLessEqual(b.hits, self.offers)

    def test_a_timeout_drops_the_report_and_the_next_one_goes_through(self):
        b = self.board("mute")
        live = self.live(b)
        with mock.patch.object(sb, "LIVE_TIMEOUT_S", 0.2):
            self.state = {"v": 1, "state": "lobby", "name": "FOX"}
            self.tick(live)                                 # waits for the call to end: the timeout ended it
            self.assertEqual((live.calls, live.ok, b.hits), (1, False, 1))
            b.mode = "ok"
            for _ in range(60):
                self.tick(live)
            self.assertEqual((live.calls, live.ok, b.hits), (2, True, 2))

    def test_of_an_answer_only_the_status_is_read(self):
        b = self.board("flood")
        live = self.live(b)
        self.state = {"v": 1, "state": "lobby", "name": "FOX"}
        self.tick(live)
        self.assertTrue(live.ok)
        self.assertTrue(wait(lambda: b.reqs and not b.busy))
        self.assertLess(b.flooded, 1 << 26)                 # the page had 64 MB to say; the call was closed on it

    def test_a_redirect_is_not_followed(self):
        other = self.board()
        b = self.board("redirect", to=other.url)
        live = self.live(b)
        self.state = {"v": 1, "state": "lobby", "name": "FOX"}
        for _ in range(61):
            self.tick(live)
        self.assertEqual((b.hits, other.hits, live.ok), (2, 0, False))

    def test_an_https_address_that_does_not_speak_tls_is_a_dropped_report(self):
        b = self.board("rubbish")
        live = self.live(b)
        live.url = b.url.replace("http://", "https://")
        self.state = {"v": 1, "state": "lobby", "name": "FOX"}
        self.tick(live)
        self.assertEqual((live.calls, live.ok, b.reqs), (1, False, []))

    def test_a_thread_that_cannot_be_started_costs_nothing_and_the_stop_still_ends_cleanly(self):
        b = self.board()
        live = self.live(b)
        self.state = {"v": 1, "state": "lobby", "name": "FOX"}
        with mock.patch.object(sb.threading.Thread, "start", side_effect=RuntimeError("can't start new thread")) as st:
            with self.assertLogs(sb.log, "INFO") as cm:
                self.tick(live, settle=False)               # the loop's tick does not raise
                self.state = dict(self.state, state="playing")
                for _ in range(200):
                    self.tick(live, settle=False)
            self.assertEqual(st.call_count, 1)              # asked for once, at the lobby: never again in a game
        self.assertEqual(len([r for r in cm.records if "live status" in r.getMessage()]), 1)
        live.close()
        live.close(wait=True)                               # was: "cannot join thread before it is started"
        self.assertEqual((b.hits, self.threads()), (0, []))

    def test_the_certificate_store_is_read_once_on_joining_the_lobby_and_never_in_a_game(self):
        """ssl.create_default_context reads the whole certificate bundle holding the interpreter's lock: once, in the
        thread, before the first report leaves (the first report is the one on joining the lobby). No failed report,
        refusal or new connection reads it again; nor does a store that could not be read."""
        import ssl
        real = ssl.create_default_context
        for broken in (False, True):
            with self.subTest(broken=broken):
                b = self.board("rubbish")
                built, self.offers = [], 0                  # (the count of this reporter's offers)

                def build(*a, **kw):
                    built.append((self.state["state"], b.hits, threading.current_thread().name))
                    if broken:
                        raise OSError("no certificate store here")
                    return real(*a, **kw)
                live = self.live(b)
                live.url = b.url.replace("http://", "https://")
                with mock.patch.object(ssl, "create_default_context", build):
                    self.state = {"v": 1, "state": "lobby", "name": "FOX"}
                    self.tick(live)
                    self.assertEqual(built, [("lobby", 0, "live status")])
                    for i in range(400):                    # a long game: keep-alives and changes, every report fails
                        self.state = {"v": 1, "state": "playing", "name": "FOX", "room": "%08x" % (i // 50),
                                      "seats": 2, "taken": 2, "host": True, "private": False}
                        self.tick(live)
                    self.assertGreater(live.calls, 8)
                    self.assertEqual((len(built), live.ok, b.reqs), (1, False, []))
                    self.assertEqual(b.hits, 0 if broken else live.calls)       # no store: not even a connection
                live.close()
                live.close(wait=True)

    def test_the_store_is_read_at_the_helpers_start_so_a_first_lobby_second_in_a_game_never_pays_it(self):
        """The helper joins the lobby by itself the moment its Saturn is there, and a relay game outside a room can
        begin in that same second: there is no "in the lobby, no game yet" moment. So main warms the reporter up
        when the helper starts, before it serves anything: the thread, the imports and the certificate store."""
        import ssl
        real, built = ssl.create_default_context, []
        b = self.board("rubbish")

        def build(*a, **kw):
            built.append((self.state, self.offers, threading.current_thread().name))
            return real(*a, **kw)
        live = self.live(b)
        live.url = b.url.replace("http://", "https://")
        with mock.patch.object(ssl, "create_default_context", build):
            live.warm()
            live.warm()                                     # once
            self.assertTrue(wait(lambda: len(built) == 1))
            self.assertEqual(built, [(None, 0, "live status")])     # outside the lobby, nothing offered yet
            self.assertEqual((self.threads(), b.hits, live.calls), ([live.thread], 0, 0))
            self.state = {"v": 1, "state": "playing", "name": "FOX", "room": "0000beef", "seats": 2, "taken": 2,
                          "host": True, "private": False}   # the first lobby second is already a game
            for _ in range(130):
                self.tick(live)
            self.assertGreater(live.calls, 2)
            self.assertEqual(len(built), 1)
        live.close()
        live.close(wait=True)
        self.assertTrue(wait(lambda: not live.thread.is_alive()))      # a warmed thread that told nothing ends too

    def test_a_certificate_that_is_not_trusted_is_one_dropped_report(self):
        import shutil
        import ssl
        if not shutil.which("openssl"):
            self.skipTest("no openssl here to make a certificate nobody trusts")
        d = tempfile.mkdtemp()
        key, crt = os.path.join(d, "k.pem"), os.path.join(d, "c.pem")
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", key, "-out", crt,
                        "-days", "2", "-subj", "/CN=127.0.0.1"], check=True, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(crt, key)
        lsock = socket.socket()
        lsock.bind(("127.0.0.1", 0))
        lsock.listen(8)
        lsock.settimeout(0.1)
        seen, stop = [], []

        def serve():
            while not stop:
                try:
                    c, _ = lsock.accept()
                except OSError:
                    continue
                try:
                    c.settimeout(3)
                    t = ctx.wrap_socket(c, server_side=True)
                    seen.append(("request", t.recv(4096)))
                except Exception as e:
                    seen.append(("refused", type(e).__name__))
                finally:
                    c.close()
        th = threading.Thread(target=serve, daemon=True)
        th.start()
        self.addCleanup(lambda: (stop.append(1), th.join(2), lsock.close()))
        live = sb.LiveStatus(url="https://127.0.0.1:%d/aether/report" % lsock.getsockname()[1], clock=self.clock)
        self.state = {"v": 1, "state": "lobby", "name": "FOX"}
        t0 = time.monotonic()
        self.clock.t += 1.0
        live.tick(self.L)                                   # the loop's side: back at once, nothing raised
        self.assertLess(time.monotonic() - t0, 0.5)
        self.assertTrue(wait(lambda: live.calls == 1, sb.LIVE_TIMEOUT_S + 1))
        self.assertLess(time.monotonic() - t0, sb.LIVE_TIMEOUT_S + 1)
        self.assertIs(live.ok, False)
        self.assertTrue(wait(lambda: len(seen) == 1))
        self.assertEqual([k for k, _ in seen], ["refused"])                     # our side ended the handshake
        self.assertEqual(self.threads(), [live.thread])                         # and it cost the thread, no one else
        live.close()
        live.close(wait=True)

    def test_the_log_says_one_line_when_it_fails_and_one_when_it_is_back(self):
        b = self.board("refuse")
        live = self.live(b)
        self.state = {"v": 1, "state": "lobby", "name": "FOX"}
        with self.assertLogs(sb.log, "DEBUG") as cm:
            for _ in range(3600):
                self.tick(live)
            self.assertEqual(live.calls, 60)
            b.mode = "ok"
            for _ in range(3600):
                self.tick(live)
            b.mode = "refuse"
            for _ in range(120):
                self.tick(live)
        lines = [r.getMessage() for r in cm.records]
        self.assertEqual(len(lines), 3, lines)              # two hours and two minutes, 122 reports, three lines
        self.assertIn("did not take our report", lines[0])
        self.assertIn("takes our reports again", lines[1])
        self.assertIn("did not take our report", lines[2])

    def test_reports_in_an_hour_counted(self):
        """Counts, not timings: an idle lobby for an hour, and an evening of two games."""
        b = self.board()
        live = self.live(b)
        self.state = {"v": 1, "state": "lobby", "name": "FOX"}
        for _ in range(3600):
            self.tick(live)
        idle = self.offers
        self.assertEqual(idle, 60)
        size = sum(len(h) + 4 + len(body) for h, body in b.reqs)
        b2 = self.board()
        live, self.offers = self.live(b2), 0
        room = {"v": 1, "state": "room", "name": "FOX", "room": "0000beef", "seats": 12, "taken": 1, "host": True,
                "private": False}
        game = dict(room, taken=2, title="SATURN BOMBERMAN")
        evening = [(120, {"v": 1, "state": "lobby", "name": "FOX"}), (10, room), (20, dict(room, title=game["title"])),
                   (10, game), (1200, dict(game, state="playing")), (60, game), (1200, dict(game, state="playing")),
                   (30, game), (60, {"v": 1, "state": "lobby", "name": "FOX"}), (10, None)]
        for secs, state in evening:
            self.state = state
            for _ in range(secs):
                self.tick(live)
        total = sum(s for s, _ in evening)
        self.assertEqual([d["state"] for d in b2.bodies()][-1], "gone")
        self.assertLessEqual(self.offers, total // 60 + len(evening))
        print("\nlive status: an idle lobby sends %d reports an hour (%d bytes before TLS); an evening of %d min with "
              "two 20 min games sends %d (%d bytes)" % (idle, size, total // 60, self.offers,
                                                        sum(len(h) + 4 + len(body) for h, body in b2.reqs)),
              file=sys.stderr)


class Wiring(unittest.TestCase):
    """Where the helper holds it: nothing unless main made one; the loop ticks it; a stop closes it."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.srv = sb.Server(sb.Helper(os.path.join(self.dir, "netlink_player.txt")), "127.0.0.1", 0)

    def tearDown(self):
        self.srv.close()

    def test_a_server_has_none_and_runs_as_before(self):
        self.assertIsNone(self.srv.live)
        self.srv.step(0.01)

    def test_the_loop_ticks_it_once_a_pass_and_a_stop_closes_it_first_and_waits_last(self):
        calls = []
        self.srv.live = types.SimpleNamespace(tick=lambda L: calls.append(("tick", L)),
                                              close=lambda wait=False: calls.append(("close", wait)))
        for _ in range(3):
            self.srv.step(0.01)
        self.assertEqual(calls, [("tick", self.srv.links)] * 3)
        del calls[:]
        self.srv.close()
        self.assertEqual(calls, [("close", False), ("close", True)])
        self.srv.live = None
        self.srv = sb.Server(sb.Helper(os.path.join(self.dir, "netlink_player.txt")), "127.0.0.1", 0)

    def test_a_tick_that_raises_does_not_end_the_running_helper(self):
        def boom(L):
            raise RuntimeError("live status broke")
        self.srv.live = types.SimpleNamespace(tick=boom, close=lambda wait=False: None)
        self.srv.keep_running = True
        with self.assertLogs(sb.log, "ERROR") as cm:
            for _ in range(5):
                self.srv.step(0.01)
        self.assertEqual(len(cm.records), 1)                # logged once, not once a pass
        self.assertIn("live status", cm.records[0].getMessage())

    def run_main(self, *extra, **env):
        d = tempfile.mkdtemp(dir=self.dir)
        got = {}
        saved = (sb.Server.serve_forever, logging.basicConfig, signal.getsignal(signal.SIGTERM), dict(os.environ))
        sb.Server.serve_forever = lambda srv: got.update(live=srv.live)
        logging.basicConfig = lambda **kw: None
        os.environ.update(env)
        try:
            rc = sb.main(["--port", "0", "--udp-port", "0", "--udp-host", "127.0.0.1", "--lan-addr", "127.0.0.1",
                          "--player-file", os.path.join(d, "p.txt"), "--games", d, "--web-port", "0", "--lobby", "off",
                          "--stun", "127.0.0.1:9"] + list(extra))
        finally:
            sb.Server.serve_forever, logging.basicConfig = saved[0], saved[1]
            signal.signal(signal.SIGTERM, saved[2])
            os.environ.clear()
            os.environ.update(saved[3])
        self.assertEqual(rc, 0)
        return got["live"]

    def test_with_the_switch_off_main_makes_none(self):
        self.assertIs(sb.LIVE_STATUS, False)
        self.assertIsNone(self.run_main())

    def test_with_the_switch_on_every_player_has_one_and_only_a_rig_has_none(self):
        with mock.patch.object(sb, "LIVE_STATUS", True), mock.patch.object(sb, "LIVE_URL", "http://127.0.0.1:9/x"):
            live = self.run_main()
            self.assertIsInstance(live, sb.LiveStatus)
            self.assertEqual(live.thread.name, "live status")       # started by main, before the helper serves:
            self.assertEqual((live.calls, live.sent), (0, None))    # the costly part is done, nothing is sent
            self.assertTrue(wait(lambda: not live.thread.is_alive()))       # (main's stop ended it)
            for word in ("off", "0", "no"):                 # no variable turns one helper's report off
                self.assertIsInstance(self.run_main(SBHELPER_LIVE_STATUS=word), sb.LiveStatus)
            self.assertIsNone(self.run_main("--matchmaker", "http://127.0.0.1:9/none"))     # a rig's own matchmaker

    def test_there_is_no_flag_to_turn_one_helper_off(self):
        with open(test_lobby.SUT) as f:
            src = f.read()
        for gone in ("--live-status", "SBHELPER_LIVE_STATUS", "live_status"):
            self.assertEqual(src.count(gone), 0, gone)
        with mock.patch.object(sys, "stderr", io.StringIO()):
            self.assertRaises(SystemExit, sb.build_parser().parse_args, ["--live-status", "off"])


class NoChoice(test_web.Page):
    """No hiding and no opt-out: the helper's page asks nothing and takes nothing, the state file keeps nothing, and a
    helper that reports always says its player's lobby name."""

    def test_the_page_says_nothing_of_it_and_takes_no_such_op(self):
        (a,), (w,) = self.pages("A")
        self.assertNotIn("live", sb.Companion.OPS)
        for on in (False, True):
            with mock.patch.object(sb, "LIVE_STATUS", on):
                self.assertNotIn("live", self.get(w))
                for value in ("name", "anon", "hide"):
                    self.assertNotEqual(self.do(w, op="live", value=value)[0], 200)
        page = sb.COMPANION_HTML
        for words in ("Show your name", "Show my name", "Count me", "Hide me", "who is playing", "liveBar",
                      'op: "live"', "st.live"):
            self.assertEqual(page.count(words), 0, words)

    def test_the_real_report_carries_the_name_whatever_an_old_state_file_says(self):
        path = os.path.join(tempfile.mkdtemp(), "state.json")
        l = sb.Links(port=0, host="127.0.0.1", clock=self.clock, broadcast_ports=(), state_file=path)
        with open(path) as f:
            d = json.load(f)
        self.assertNotIn("live", d)
        l.close()
        with open(path, "w") as f:
            json.dump(dict(d, live="hide"), f)              # a word no helper writes: read by nothing
        l = sb.Links(port=0, host="127.0.0.1", clock=self.clock, broadcast_ports=(), state_file=path)
        self.assertFalse(hasattr(l, "live"))
        l._save_state()
        with open(path) as f:
            self.assertNotIn("live", json.load(f))
        l.close()
        a, b = self.group("ALICE", "BOB")
        board = Board()
        self.addCleanup(board.close)
        live = sb.LiveStatus(url=board.url, clock=self.clock)
        for _ in range(3):
            self.clock.t += 1.0
            live.tick(a)
        self.assertTrue(wait(lambda: live.calls == 1))
        self.assertEqual(board.bodies(), [{"v": 1, "state": "lobby", "name": "ALICE", "key": live.key}])
        live.close()


WIRE = r"""
import hashlib, json, os, random, sys, threading
stream = random.Random(20261224)
os.urandom = lambda n: bytes(stream.getrandbits(8) for _ in range(n))
import test_lobby, test_rooms
h, n, deliver = hashlib.sha256(), [0], test_lobby.Net.deliver
def hashed(self, src, data, dst):
    n[0] += 1
    h.update(repr((round(case.clock.t, 3), src.lan, bytes(data), tuple(dst))).encode())
    deliver(self, src, data, dst)
test_lobby.Net.deliver = hashed
class Evening(test_rooms.Rooms):
    def runTest(self):
        a, b, c = self.group("ALICE", "BOB", "CAROL", games={test_rooms.BM: "SATURN BOMBERMAN"})
        a.rooms.create()
        a.rooms.set_game(test_rooms.BM)
        self.advance(2.5)
        b.rooms.join(a.rooms.room().rid)
        c.rooms.join(a.rooms.room().rid, watch=True)
        self.advance(5)
        a.rooms.set_private(True)
        self.advance(5)
        b.rooms.leave()
        self.advance(5)
        c.lobby.leave("the test")
        self.advance(90)
        self.files = sorted(os.listdir(self.dir))
case = Evening()
case.setUp()
try:
    case.runTest()
finally:
    case.tearDown()
print("LIVE-WIRE " + json.dumps({"datagrams": n[0], "sha256": h.hexdigest(), "files": case.files,
                                 "threads": sorted(t.name for t in threading.enumerate())}))
"""


class Off(unittest.TestCase):
    """LIVE_STATUS False, as it ships: no reporter is ever made, so no thread and no call; and next to the helper it
    was built on (LIVE_BASE_HELPER) every datagram of a lobby evening is the same, byte for byte and time for time."""

    def wire(self, sut):
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONHASHSEED="0", SBHELPER_UNDER_TEST=sut)
        r = subprocess.run([sys.executable, "-c", WIRE], cwd=test_lobby.HERE, env=env, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT)
        text = r.stdout.decode("utf-8", "replace")
        line = [ln for ln in text.splitlines() if ln.startswith("LIVE-WIRE ")]
        self.assertTrue(line, text[-4000:])
        return json.loads(line[-1][len("LIVE-WIRE "):])

    def test_the_same_evening_twice_is_the_same_bytes_and_starts_nothing(self):
        one, two = self.wire(test_lobby.SUT), self.wire(test_lobby.SUT)
        self.assertEqual(one, two)                      # the measure repeats: a difference would be the helper's
        self.assertGreater(one["datagrams"], 500)
        self.assertEqual(one["threads"], ["MainThread"])

    def test_every_datagram_is_the_one_the_base_helper_sends(self):
        base = os.environ.get("LIVE_BASE_HELPER")
        if not base:
            self.skipTest("LIVE_BASE_HELPER=path to the sbhelper.py this change was made on (the test branch sets it)")
        ours, theirs = self.wire(test_lobby.SUT), self.wire(base)
        print("\nlive status: switch off: %d datagrams of a lobby evening, sha256 %s; the base helper: %d, %s" % (
            ours["datagrams"], ours["sha256"][:16], theirs["datagrams"], theirs["sha256"][:16]), file=sys.stderr)
        self.assertEqual(ours, theirs)

    def test_no_reporter_is_ever_made(self):
        self.assertIs(sb.LIVE_STATUS, False)
        with open(test_lobby.SUT) as f:
            src = f.read()
        self.assertEqual(src.count("LiveStatus("), 1)                   # one place makes one ...
        self.assertIn("    if LIVE_STATUS and not (a.matchmaker or a.lab):", src)
        made = []
        d = tempfile.mkdtemp()
        saved = (sb.Server.serve_forever, logging.basicConfig, signal.getsignal(signal.SIGTERM), dict(os.environ))
        before = set(threading.enumerate())

        def serve(srv):
            for _ in range(50):
                srv.step(0.001)
            made.append((srv.live, [t.name for t in threading.enumerate() if t not in before]))
        sb.Server.serve_forever, logging.basicConfig = serve, lambda **kw: None
        try:
            with mock.patch.object(sb, "LiveStatus", side_effect=AssertionError("a reporter was made")), \
                    mock.patch.object(sb, "live_report", side_effect=AssertionError("a report was built")):
                for extra in ([], ["--lobby-return", "off"]):
                    self.assertEqual(sb.main(["--port", "0", "--udp-port", "0", "--udp-host", "127.0.0.1", "--lan-addr",
                                              "127.0.0.1", "--player-file", os.path.join(d, "p.txt"), "--games", d,
                                              "--web-port", "0", "--stun", "127.0.0.1:9", "--lobby", "off"] + extra), 0)
        finally:
            sb.Server.serve_forever, logging.basicConfig = saved[0], saved[1]
            signal.signal(signal.SIGTERM, saved[2])
            os.environ.clear()
            os.environ.update(saved[3])
        self.assertEqual(len(made), 2)
        for live, threads in made:
            self.assertIsNone(live)
            self.assertNotIn("live status", threads)


RUNNER = r"""
import json, sys, unittest
skip, out = set(sys.argv[1].split(",")), {}
class R(unittest.TextTestResult):
    def addSuccess(self, t):
        out[t.id()] = "ok"
        unittest.TextTestResult.addSuccess(self, t)
    def addFailure(self, t, e):
        out[t.id()] = "FAIL"
        unittest.TextTestResult.addFailure(self, t, e)
    def addError(self, t, e):
        out[t.id()] = "ERROR"
        unittest.TextTestResult.addError(self, t, e)
    def addSkip(self, t, why):
        out[t.id()] = "skipped"
        unittest.TextTestResult.addSkip(self, t, why)
def flat(s):
    for t in s:
        if isinstance(t, unittest.TestSuite):
            for x in flat(t):
                yield x
        else:
            yield t
tests = [t for t in flat(unittest.defaultTestLoader.loadTestsFromNames(sys.argv[2:]))
         if t.id().split(".")[-1] not in skip]
unittest.TextTestRunner(resultclass=R, verbosity=2).run(unittest.TestSuite(tests))
print("LIVE-RERUN " + json.dumps(out, sort_keys=True))
"""


class Identical(unittest.TestCase):
    """The relay and lockstep suites, run again with every helper they start (in the test's process or its own)
    reporting to a page that never answers, refuses or is slow: test by test, the same results as the plain run."""

    def variant(self, url):
        """This tree's helper with the switch on, the address a loopback page's, and a reporter on every Server that
        has real Links (as main makes it; a test's stand-in for them has no lobby to report)."""
        with open(test_lobby.SUT) as f:
            src = f.read()
        for old, new in (("LIVE_STATUS = False ", "LIVE_STATUS = True  "),
                         ('LIVE_URL = "%s"' % sb.LIVE_URL, 'LIVE_URL = "%s"' % url),
                         ("        self.live = None                # main: a LiveStatus",
                          "        self.live = LiveStatus(clock=self.clock) if isinstance(self.links, Links) else None  #")):
            self.assertEqual(src.count(old), 1, old)
            src = src.replace(old, new)
        d = tempfile.mkdtemp()
        os.symlink(os.path.join(os.path.dirname(test_lobby.SUT), "themes"), os.path.join(d, "themes"))
        path = os.path.join(d, "sbhelper.py")
        with open(path, "w") as f:
            f.write(src)
        return path

    def run_suites(self, mods, sut=None):
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        env.pop("LIVE_RERUN", None)
        if sut:
            env["SBHELPER_UNDER_TEST"] = sut
        r = subprocess.run([sys.executable, "-c", RUNNER, ",".join(K7)] + mods, cwd=test_lobby.HERE, env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        text = r.stdout.decode("utf-8", "replace")
        line = [ln for ln in text.splitlines() if ln.startswith("LIVE-RERUN ")]
        self.assertTrue(line, text[-4000:])
        return json.loads(line[-1][len("LIVE-RERUN "):]), text

    def compare(self, mods, modes):
        plain, text = self.run_suites(mods)
        self.assertTrue(plain)
        self.assertEqual(sorted(set(plain.values()) - {"ok", "skipped"}), [], text[-6000:])
        for mode, delay in modes:
            board = Board(mode, delay=delay)
            try:
                got, text = self.run_suites(mods, self.variant(board.url))
            finally:
                board.close()
            diff = {k: (plain.get(k), got.get(k)) for k in set(plain) | set(got) if plain.get(k) != got.get(k)}
            print("\nlive status: %s page: %d tests of %s, %d differ from the plain run; the page was called %d times"
                  % (mode, len(got), " ".join(mods), len(diff), board.hits), file=sys.stderr)
            self.assertEqual(diff, {}, text[-6000:])
            self.assertGreater(board.hits, 0, "no helper reported: the run proved nothing")

    @unittest.skipUnless(hasattr(os, "symlink") and sys.platform != "win32", "the suites' real helpers need a Unix")
    def test_a_lockstep_start_and_game_with_a_page_that_never_answers(self):
        self.compare(QUICK, [("mute", 0.0)])

    @unittest.skipUnless(os.environ.get("LIVE_RERUN") == "1" and sys.platform != "win32",
                         "LIVE_RERUN=1 runs the relay and lockstep suites three more times (about 20 minutes)")
    def test_the_relay_and_lockstep_suites_with_a_mute_a_refusing_and_a_slow_page(self):
        self.compare(FULL, [("mute", 0.0), ("refuse", 0.0), ("slow", 2.0)])


if __name__ == "__main__":
    unittest.main()
