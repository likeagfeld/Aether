#!/usr/bin/env python3
"""The browser companion: what the page shows, what each player may do from it, and who may reach it.
Simulated internet for the room rules (test_rooms); real helpers on loopback for HTTP, the long-poll and a lockstep
game's health report.  /usr/bin/python3 -m unittest -v test_web"""

import json
import os
import shutil
import socket
import struct
import subprocess
import tempfile
import threading
import time
import unittest
from unittest import mock
import urllib.error
import urllib.request

import test_e2e
import test_rooms
from test_lockstep import LsSaturn, pad_of, session_file

sb = test_rooms.sb
DH, BM = test_rooms.DH, test_rooms.BM
BM_DELAY = test_rooms.BM_DELAY
LAN_HOST = {"host": "192.168.1.20:7926"}
POST = dict(LAN_HOST, **{"x-switchboard": "1", "content-type": "application/json"})
NODE = shutil.which("node")    # the page's own script runs in node when there is one


class Page(test_rooms.Rooms):
    def page(self, l):
        pf = os.path.join(self.dir, l.name + ".txt")
        with open(pf, "w") as f:
            f.write(l.name + "\n")
        h = sb.Helper(pf, links=l, clock=self.clock)
        h.our_games.from_saturn = {DH: "DIE HARD ARCADE", BM: "SATURN BOMBERMAN"}
        l.rooms_client = True
        return sb.Web(sb.Companion(h), None, clock=self.clock, listen=False)

    def get(self, w, client="192.168.1.30"):
        status, _, body, park = w.handle("GET", "/api/state", "", LAN_HOST, b"", client)
        self.assertEqual((status, park), (200, None))
        return json.loads(body.decode())["state"]

    def do(self, w, client="192.168.1.30", **req):
        status, _, body, _ = w.handle("POST", "/api/do", "", POST, json.dumps(req).encode(), client)
        return status, json.loads(body.decode())

    def pages(self, *names, home=()):
        ls = self.group(*names, home=home)
        ws = [self.page(l) for l in ls]
        self.advance(sb.GAMES_ASK_S + 2)
        return ls, ws

    def seat_names(self, w):
        return [s.get("name") for s in self.get(w)["room"]["seats"]]


class Shows(Page):
    def test_the_lobby_shows_each_players_status(self):
        (a, b, c, d), (wa, wb, wc, wd) = self.pages("A", "B", "C", "D")
        b.presence.set_here(False)                    # reset or a disc swap: the helper is up, its Saturn is not
        c.presence.last_touch = self.clock() - sb.IDLE_S - 1
        d.presence.loading = True
        for l in (b, c, d):
            l._info_all()
        self.advance(1.0)
        st = self.get(wa)
        self.assertEqual({p["name"]: p["status"] for p in st["players"]},
                         {"A": "In lobby", "B": "Reconnecting", "C": "Idle", "D": "Loading"})
        self.assertEqual((st["where"], st["news"]), ("In the lobby", None))
        self.assertEqual((st["me"]["name"], st["lobby"]), ("A", sb.LB_IN))
        self.assertEqual(st["room"], None)
        a.presence.last_touch = self.clock() - sb.IDLE_S - 1
        self.assertEqual(self.get(wa)["me"]["status"], "Idle")

    def test_a_game_a_member_lacks_is_refused_on_the_page_by_name(self):
        (a, b), (wa, wb) = self.pages("A", "B")
        test_rooms.lists(b, {test_rooms.BM: "SATURN BOMBERMAN"})
        b._info_all()
        for p in a.peers.values():
            p.games_asked = 0
        self.advance(sb.GAMES_ASK_S + 2)
        self.do(wa, op="create")
        self.advance(2.5)
        b.rooms.join(self.room_of(b, a).rid)
        self.until(lambda: len(a.rooms.room().members) == 2, 5, "joined")
        self.assertEqual(self.do(wa, op="game", game="%08x" % test_rooms.DH),
                         (409, {"ok": False, "error": "B doesn't have DIE HARD ARCADE."}))

    def test_rooms_seats_watchers_invites_and_requests_are_shown(self):
        (a, b, c), (wa, wb, wc) = self.pages("A", "B", "C")
        self.assertEqual(self.do(wa, op="create")[0], 200)
        self.assertEqual(self.do(wa, op="game", game="%08x" % BM)[0], 200)
        self.advance(2.5)
        room = self.get(wb)["rooms"][0]
        self.assertEqual((room["host"]["name"], room["title"], room["seats"], room["taken"], room["can_join"]),
                         ("A", "SATURN BOMBERMAN", 12, 1, True))
        self.assertEqual(self.do(wb, op="join", room=room["id"], watch=True)[0], 200)
        self.until(lambda: len(a.rooms.room().members) == 2, 5, "B watches")
        self.assertEqual(self.do(wa, op="invite", player=c.hid.hex())[0], 200)
        self.assertEqual(self.do(wb, op="request", seat=2)[0], 200)
        self.advance(1.0)
        r = self.get(wa)["room"]
        self.assertEqual(([w["name"] for w in r["watching"]], [x["name"] for x in r["invited"]],
                          [(q["name"], q["seat"]) for q in r["requests"]]), (["B"], ["C"], [("B", 2)]))
        self.assertTrue(r["i_host"])
        self.assertIn({"id": "%08x" % BM, "title": "SATURN BOMBERMAN", "all": True, "without": []}, r["games"])
        self.assertTrue(self.get(wc)["rooms"][0]["invited"])
        rb = self.get(wb)["room"]
        self.assertEqual((rb["i_host"], rb["my_seat"], rb["my_request"], rb["games"]), (False, None, 2, []))


class Host(Page):
    def test_the_host_runs_the_room_from_the_page(self):
        (a, b, c), (wa, wb, wc) = self.pages("A", "B", "C")
        self.do(wa, op="create")
        self.assertEqual(self.do(wa, op="game", game="%08x" % BM), (200, {"ok": True, "arg": 0}))
        self.advance(2.5)
        rid = self.get(wb)["rooms"][0]["id"]
        for w in (wb, wc):
            self.assertEqual(self.do(w, op="join", room=rid)[0], 200)
        self.until(lambda: self.seat_names(wa)[:3] == ["A", "B", "C"], 5, "both seated")
        self.assertEqual(self.do(wa, op="seat", player=b.hid.hex(), seat=3)[0], 200)        # a swap
        self.assertEqual(self.seat_names(wa)[:3], ["A", "C", "B"])
        self.assertEqual(self.do(wa, op="seat", player=c.hid.hex(), seat=None)[0], 200)     # to watching
        self.assertEqual(([s.get("name") for s in self.get(wa)["room"]["seats"]][:3],
                          [w["name"] for w in self.get(wa)["room"]["watching"]]), (["A", None, "B"], ["C"]))
        self.advance(1.0)
        self.assertEqual(self.do(wc, op="request", seat=1)[0], 200)
        self.advance(1.0)
        self.assertEqual(self.do(wa, op="grant", player=c.hid.hex(), yes=True)[0], 200)     # A's port: A watches
        self.assertEqual((self.seat_names(wa)[:3], [x["name"] for x in self.get(wa)["room"]["watching"]]),
                         (["C", None, "B"], ["A"]))
        self.assertEqual(self.do(wa, op="seat", player=a.hid.hex(), seat=2)[0], 200)
        self.assertEqual(self.do(wa, op="private", private=True)[0], 200)
        self.assertTrue(a.rooms.room().private)
        self.assertEqual(self.seat_names(wa)[:3], ["C", "A", "B"])
        self.assertEqual(self.do(wa, op="start"), (200, {"ok": True, "arg": 3}))
        self.advance(1.0)
        self.assertEqual((a.partner.want, b.partner.want, c.partner.want), (BM, BM, BM))
        self.assertTrue(self.get(wb)["room"]["playing"])
        self.assertEqual(self.do(wa, op="start"), (200, {"ok": True, "arg": 3}))     # again: harmless
        room = self.get(wb)["room"]
        self.assertEqual((room["phase"], sorted(room["not_loaded"]), room["used"]), ("loading", ["A", "B", "C"], 10))
        self.assertLessEqual(room["secs"], sb.START_LOAD_S)
        self.assertEqual(self.do(wb, op="decide", what="cancel")[0], 403)                 # the host's call
        self.assertEqual(self.do(wa, op="decide", what="maybe")[0], 400)
        self.assertEqual(self.do(wa, op="decide", what="cancel"), (200, {"ok": True, "arg": 3}))
        self.advance(1.0)
        self.assertEqual((self.get(wb)["room"]["phase"], a.partner.want, b.partner.want, c.partner.want), ("idle", 0, 0, 0))


class Round3(Page):
    """The page says where you are and what just happened; the host ends the game, removes players."""

    def test_the_header_the_news_and_ready_marks(self):
        (a, b), (wa, wb) = self.pages("A", "B")
        self.do(wa, op="create")
        self.do(wa, op="game", game="%08x" % BM)
        self.advance(2.5)
        self.assertEqual(self.get(wa)["where"], "Your room - SATURN BOMBERMAN - In the room")
        self.do(wb, op="join", room=self.get(wb)["rooms"][0]["id"])
        self.until(lambda: len(a.rooms.room().members) == 2, 5, "B joined")
        self.assertEqual(self.get(wb)["where"], "A's room - SATURN BOMBERMAN - In the room")
        self.assertEqual(self.do(wa, op="start")[0], 200)
        a.set_local(game=BM, where=sb.W_SWITCHBOARD, title="SATURN BOMBERMAN")
        self.advance(1.0)
        seats = self.get(wa)["room"]["seats"]
        self.assertIn("READY", seats[0]["tags"])                # loaded: READY, as on the console
        self.assertIn("LOADING", seats[1]["tags"])
        self.assertEqual(self.get(wb)["where"], "A's room - SATURN BOMBERMAN - Starting")
        self.assertEqual(self.do(wa, op="end"), (200, {"ok": True, "arg": 0}))      # while it starts: cancels
        self.until(lambda: self.get(wb)["news"] == "A cancelled the start", 5, "B is told")
        self.advance(sb.NEWS_S + 1)
        self.assertIsNone(self.get(wb)["news"])

    def test_a_started_member_reads_loading_until_it_plays(self):
        """Between its game disc's HELLO and the session, a member of the start is still loading, never in the room."""
        (a, b), (wa, wb) = self.pages("A", "B")
        for l in (a, b):
            l.ls = sb.Lockstep(l)
            l.ls.deliver = lambda data: True
        self.do(wa, op="create")
        self.do(wa, op="game", game="%08x" % BM)
        self.advance(2.5)
        self.do(wb, op="join", room=self.get(wb)["rooms"][0]["id"])
        self.until(lambda: len(a.rooms.room().members) == 2, 5, "B joined")
        self.do(wa, op="start")
        for l in (a, b):
            l.set_local(game=BM, where=sb.W_SWITCHBOARD, title="SATURN BOMBERMAN")
        self.advance(1.0)
        for w in (wa, wb):
            self.assertEqual([s.get("status") for s in self.get(w)["room"]["seats"][:2]],
                             ["Loading SATURN BOMBERMAN"] * 2)
        for l in (a, b):
            self.assertTrue(l.ls.boot.go(BM), l.name)
        self.advance(1.0)
        for w in (wa, wb):
            self.assertTrue(all(s["status"].startswith("Playing") for s in self.get(w)["room"]["seats"][:2]))
        b.ls.end("our player left the game")                    # B leaves; A plays on
        b.set_local(where=sb.W_SWITCHBOARD, partner=sb.NO_HID)
        self.advance(1.0)
        self.assertEqual(a.rooms.room().phase, sb.PH_PLAYING)
        self.assertEqual([self.get(w)["room"]["seats"][1]["status"] for w in (wa, wb)],
                         ["Left - idle pad", "In the room"])

    def test_the_host_removes_a_player_and_only_the_host(self):
        (a, b, c), (wa, wb, wc) = self.pages("A", "B", "C")
        self.do(wa, op="create")
        self.advance(2.5)
        rid = self.get(wb)["rooms"][0]["id"]
        for w in (wb, wc):
            self.do(w, op="join", room=rid)
        self.until(lambda: len(a.rooms.room().members) == 3, 5, "joined")
        self.assertEqual(self.do(wb, op="kick", player=c.hid.hex())[0], 403)
        self.assertEqual(self.do(wb, op="end")[0], 403)
        self.assertEqual(self.do(wa, op="kick", player=c.hid.hex()), (200, {"ok": True, "arg": 0}))
        self.until(lambda: self.get(wc)["room"] is None, 5, "C is out")
        self.assertEqual(self.get(wc)["news"], "A removed C from the room")
        self.assertEqual(self.do(wa, op="kick", player="00")[0], 400)

    def test_a_watcher_is_watching_not_playing_with_you(self):
        (a, b, c), (wa, wb, wc) = self.pages("A", "B", "C")
        for l in (a, b, c):
            l.ls = sb.Lockstep(l)
            l.ls.deliver = lambda data: True
        self.do(wa, op="create")
        self.do(wa, op="game", game="%08x" % BM)
        self.advance(2.5)
        rid = self.get(wb)["rooms"][0]["id"]
        self.do(wb, op="join", room=rid)
        self.do(wc, op="join", room=rid, watch=True)
        self.until(lambda: len(a.rooms.room().members) == 3, 5, "joined")
        self.do(wa, op="start")
        for l in (a, b, c):
            l.set_local(game=BM, where=sb.W_SWITCHBOARD, title="SATURN BOMBERMAN")
        self.advance(2.0)
        for l in (a, b, c):
            self.assertTrue(l.ls.boot.go(BM), l.name)
        for run in range(10):
            for l in (a, b, c):
                l.ls.from_saturn(sb.ls_up(run, 0))
            self.advance(0.05, dt=0.05)
        self.advance(2.0)
        r = self.get(wb)["room"]
        self.assertEqual(r["phase"], "playing")
        self.assertEqual(r["watching"][0]["status"], "Watching SATURN BOMBERMAN")
        self.assertEqual(self.do(wa, op="end")[0], 200)
        self.advance(1.0)
        self.assertEqual((self.get(wb)["room"]["phase"], self.get(wb)["news"]),
                         ("idle", "A ended the game - back to the room"))


class Round5(Page):
    """The title waits for P1's START and the page says so; a seat whose console resets leaves the game at once and
    the room is told; news for invites; the host's own status once its game is over."""

    def playing(self, names=("A", "B", "C")):
        ls, ws = self.pages(*names)
        for l in ls:
            l.ls = sb.Lockstep(l)
            l.ls.deliver = lambda data: True
        a, wa = ls[0], ws[0]
        self.do(wa, op="create")
        self.do(wa, op="game", game="%08x" % BM)
        self.advance(2.5)
        rid = self.get(ws[1])["rooms"][0]["id"]
        for w in ws[1:]:
            self.do(w, op="join", room=rid)
            self.advance(0.5)
        self.until(lambda: len(a.rooms.room().members) == len(ls), 5, "joined")
        self.do(wa, op="start")
        for l in ls:
            l.set_local(game=BM, where=sb.W_SWITCHBOARD, title="SATURN BOMBERMAN")
        self.advance(2.0)
        for l in ls:
            self.assertTrue(l.ls.boot.go(BM), l.name)
        return ls, ws

    def runs(self, ls, first, n, pad=lambda l, run: 0):
        for run in range(first, first + n):
            for l in ls:
                l.ls.from_saturn(sb.ls_up(run, pad(l, run)))
            self.advance(0.05, dt=0.05)

    def test_the_title_prompt_names_p1_until_p1_presses_start(self):
        (a, b, c), (wa, wb, wc) = self.playing()
        self.runs((a, b, c), 0, 20)
        self.assertEqual(self.get(wa)["prompt"], "Press START on your Saturn to begin")
        self.assertEqual(self.get(wb)["prompt"], "Waiting for A to press START")
        self.assertEqual(self.get(wb)["where"], "Waiting for A to press START")
        self.runs((a, b, c), 20, 10, lambda l, run: sb.LS_START_BIT if l is b else 0)    # not P1's START
        self.assertEqual(self.get(wc)["prompt"], "Waiting for A to press START")
        self.runs((a, b, c), 30, 1, lambda l, run: sb.LS_START_BIT if l is a else 0)
        self.runs((a, b, c), 31, 12)
        self.advance(0.5)
        for w in (wa, wb, wc):
            self.assertIsNone(self.get(w)["prompt"])
        self.assertEqual(self.get(wb)["where"], "A's room - SATURN BOMBERMAN - Playing")

    def test_a_guest_whose_saturn_resets_leaves_at_once_and_the_room_is_told(self):
        (a, b, c), (wa, wb, wc) = self.playing()
        self.runs((a, b, c), 0, 30)
        c.ls.from_saturn(sb.ls_up(29 - 2, 0))                   # C's hook: alive while it loads
        b.ls.from_saturn(sb.ls_up(29 - 2, 0))
        self.advance(sb.LS_QUIET_S - 0.5)                       # a load: quiet, but not for long
        self.assertIsNotNone(c.ls.sid)
        self.runs((a, b), 30, 5)                                # C resets: nothing more from its Saturn
        self.advance(1.0)
        self.assertIsNone(c.ls.sid, "C's helper left the game")
        self.assertIn(2, a.ls.relay.dead)
        n = a.ls.relay.next
        self.runs((a, b), 35, 10)
        self.assertGreaterEqual(a.ls.relay.next, n + 10, "A and B play on without waiting")
        self.assertEqual(self.get(wa)["news"], "C left - playing on as an idle pad")
        self.assertEqual([s.get("status") for s in self.get(wa)["room"]["seats"][:3]][2], "Left - idle pad")
        self.until(lambda: self.get(wb)["news"] == "C left: an idle pad now", 5, "B is told")
        self.assertNotEqual(c.local["where"], sb.W_PLAYING)
        self.assertIsNotNone(b.ls.sid)

    def test_a_guest_waiting_for_a_bundle_is_not_taken_for_reset_but_one_gone_for_good_is(self):
        (a, b, c), (wa, wb, wc) = self.playing()
        self.runs((a, b, c), 0, 30)
        c.ls.from_saturn(sb.ls_up(29 - 2, 0))                   # C's hook sends keepalives
        c.ls.from_saturn(sb.ls_up(30, 0, sb.LS_STALL))          # then waits for bundle 30 (its repeats do not arrive)
        self.advance(2.5)
        self.assertIsNotNone(c.ls.sid, "a stall is not a reset")
        c.ls.from_saturn(sb.ls_up(30, 0, sb.LS_STALL))
        self.advance(sb.LS_QUIET_WAIT_S + 0.5)                  # then nothing at all: it was reset while waiting
        self.assertIsNone(c.ls.sid, "C's helper left the game")
        self.assertIn(2, a.ls.relay.dead)

    def test_a_saturn_without_the_keepalive_is_never_taken_for_reset(self):
        (a, b), (wa, wb) = self.playing(("A", "B"))
        self.runs((a, b), 0, 20)
        self.advance(sb.LS_QUIET_S * 3)                          # an old hook, loading: silent, still in the game
        self.assertIsNotNone(b.ls.sid)
        self.assertNotIn(1, a.ls.relay.dead)

    def silent(self, who, secs):
        """Both play 20 runs; then the other Saturn waits for bundle 20 (its stalls every ~0.5 s) and `who`'s says
        nothing at all for secs: a console hung in play (Burning Rangers, 2026-12-21)."""
        (a, b), (wa, wb) = self.playing(("A", "B"))
        self.runs((a, b), 0, 20)
        other = b if who == "A" else a
        t0 = self.clock.t
        with self.assertLogs("sbhelper", "INFO") as logs:
            sb.log.info("the silence starts")
            while self.clock.t - t0 < secs:
                other.ls.from_saturn(sb.ls_up(20, 0, sb.LS_STALL))
                self.advance(0.5, dt=0.25)
        return a, b, [r.getMessage() for r in logs.records if "our Saturn (seat" in r.getMessage()]

    def logged(self, who, seat, other):
        # what tells a hung console from a waiting one and from a lost line: its last packet, the bundles still sent
        # it, the line's errors and the other seats; then a short line every LS_SILENT_EVERY_S; and its return
        a, b, logs = self.silent(who, sb.LS_SILENT_LOG_S + 2 * sb.LS_SILENT_EVERY_S + 1)
        me = "our Saturn (seat %d) " % seat
        self.assertEqual([me in m for m in logs], [True] * 3, logs)     # and never the waiting one's
        for part in (me + "silent", "last packet: run 19, a step", "bundles to it: next",
                     "since its last packet", "bad packets", "naks", other):
            self.assertIn(part, logs[0])
        self.assertEqual(len([m for m in logs if me + "still silent" in m]), 2, logs)
        with self.assertLogs("sbhelper", "INFO") as back:
            (a if who == "A" else b).ls.from_saturn(sb.ls_up(20, 0, sb.LS_STALL))
            self.advance(0.5, dt=0.25)
        self.assertTrue(any(me + "is back after" in r.getMessage() and "a wait's STALL for run 20" in
                            r.getMessage() for r in back.records), [r.getMessage() for r in back.records])

    def test_a_silent_host_saturn_is_logged_at_once_then_now_and_then_and_its_return_too(self):
        self.logged("A", 1, "the other seats: ")

    def test_a_silent_guest_saturn_is_logged_at_once_then_now_and_then_and_its_return_too(self):
        self.logged("B", 2, "the host's helper")

    def nobody(self, who):
        a, b, logs = self.silent(who, 150)
        self.assertTrue(logs)
        self.assertIsNotNone(a.ls.sid)
        self.assertIsNotNone(b.ls.sid)
        self.assertEqual(len(a.ls.relay.dead), 0)

    REPORT = b"IGR4 00000013 06034964 00000001 06034962 EA00FF01 "

    def report(self, run=0x13):
        head = self.REPORT[:5] + b"%08X" % run + self.REPORT[13:]
        return head + b"%02X\r\n" % (sum(head[:-1]) & 0xFF)

    def hung(self, line, chunk=16):
        """A's Saturn hangs after run 19 and sends line every 10 s from 15 s on, `chunk` bytes a read; B's waits."""
        (a, b), _ = self.playing(("A", "B"))
        self.runs((a, b), 0, 20)
        t0, due = self.clock.t, 15.0
        with self.assertLogs("sbhelper", "INFO") as logs:
            while self.clock.t - t0 < sb.LS_SILENT_LOG_S + 2 * sb.LS_SILENT_EVERY_S + 1:
                b.ls.from_saturn(sb.ls_up(20, 0, sb.LS_STALL))
                for i in range(0, len(line) if self.clock.t - t0 >= due else 0, chunk):
                    a.ls.from_saturn(line[i:i + chunk])
                due += 10.0 if self.clock.t - t0 >= due else 0
                self.advance(0.5, dt=0.25)
        return a, b, [r.getMessage() for r in logs.records if "our Saturn (seat" in r.getMessage()]

    def reported(self, chunk):
        a, _, logs = self.hung(self.report(), chunk)
        said = [m for m in logs if "reports its main loop stuck" in m]
        self.assertIn("run 19, PC 06034964, SR 00000001, PR 06034962, word EA00FF01", said[0])
        self.assertFalse([m for m in logs if "is back after" in m], logs)
        still = [m for m in logs if "still silent" in m]
        self.assertEqual(len(still), 2, logs)
        self.assertIn("last packet: a step; a freeze report for run 19", still[-1])
        self.assertIsNotNone(a.ls.sid)

    def test_a_freeze_report_is_logged_and_does_not_end_the_silence(self):
        self.reported(16)

    def test_a_freeze_report_a_byte_a_read_does_not_end_the_silence(self):
        self.reported(1)

    def none_said(self, line):
        logs = self.hung(line)[2]
        self.assertFalse([m for m in logs if "stuck" in m or "is back after" in m], logs)
        self.assertIn("no freeze report", [m for m in logs if "still silent" in m][-1])

    def test_no_freeze_report_is_said_as_none(self):
        self.none_said(b"")

    def test_a_damaged_freeze_report_is_said_as_none(self):
        self.none_said(self.report()[:-4] + b"00\r\n")

    def test_a_report_cut_off_where_the_console_went_on_costs_no_packet(self):
        (a, b), _ = self.playing(("A", "B"))
        self.runs((a, b), 0, 20)
        for cut in range(1, 54):
            f = a.ls.feed
            f.stuck.buf.clear()
            got, bad = f.packets, f.parser.bad
            a.ls.from_saturn(self.report()[:cut])
            a.ls.from_saturn(sb.ls_up(20, 0, sb.LS_STALL))
            self.assertEqual((f.packets, f.parser.bad, f.last_rx), (got + 1, bad, self.clock.t), cut)
            a.ls.from_saturn(self.report())                     # and the next whole one is read
            self.assertEqual(a.ls.session_log.stuck[1], 19)
            a.ls.session_log.stuck = None

    def test_pads_that_look_like_a_report_are_pads(self):
        (a, b), _ = self.playing(("A", "B"))
        self.runs((a, b), 0, 20)
        f, pkt = a.ls.feed, sb.ls_up(0x49, 0x47, sb.LS_STALL)
        got = f.packets
        for c in pkt:
            a.ls.from_saturn(bytes([c]))
        self.assertEqual(f.packets, got + 1)

    def test_the_silence_log_gives_up_on_no_host(self):
        self.nobody("A")

    def test_the_silence_log_gives_up_on_no_guest(self):
        self.nobody("B")

    def test_the_silence_log_switched_off_says_nothing(self):
        with mock.patch.object(sb.Links, "silence_log", False):
            self.assertEqual(self.silent("A", 20)[2], [])

    def test_an_error_in_the_silence_log_turns_it_off_and_the_game_goes_on(self):
        with mock.patch.object(sb.SessionLog, "_last_packet", side_effect=KeyError("x")):
            a, b, logs = self.silent("A", 20)
        self.assertEqual((a.silence_log, b.silence_log), (False, True))
        self.assertIsNotNone(a.ls.sid)
        self.assertIsNotNone(b.ls.sid)

    def test_the_host_hears_who_accepted_and_who_declined(self):
        (a, b, c), (wa, wb, wc) = self.pages("A", "B", "C")
        self.do(wa, op="create", private=True)
        self.do(wa, op="invite", player=b.hid.hex())
        self.do(wa, op="invite", player=c.hid.hex())
        self.advance(2.5)
        rid = self.get(wb)["rooms"][0]["id"]
        self.do(wb, op="answer", room=rid, yes=True)
        self.until(lambda: self.get(wa)["news"] == "B accepted the invite", 5, "A hears B")
        self.do(wc, op="answer", room=rid, yes=False)
        self.until(lambda: self.get(wa)["news"] == "C declined the invite", 5, "A hears C")

    def test_the_hosts_own_status_after_its_game_ends(self):
        (a, b), (wa, wb) = self.playing(("A", "B"))
        self.runs((a, b), 0, 10)
        self.assertEqual(self.get(wa)["me"]["status"], "Playing SATURN BOMBERMAN")
        self.assertEqual(self.do(wa, op="end")[0], 200)
        self.advance(1.0)
        self.assertEqual(self.get(wa)["me"]["status"], "Returning to the room")    # sent back, never "press Reset" (R11 14:49Z)
        a.presence.set_returning(False)                                  # the return's hold over (a MiSTer then loads the lobby)
        wa.C.H.launch.lobby_loading = True
        self.assertEqual(self.get(wa)["me"]["status"], "Loading the lobby")

    def test_a_console_still_in_a_game_that_is_over_is_not_shown_as_playing(self):
        (a, b), (wa, wb) = self.playing(("A", "B"))
        self.runs((a, b), 0, 10)
        self.assertEqual(self.do(wa, op="end")[0], 200)
        self.advance(1.0)
        a.presence.set_returning(False)
        with mock.patch.object(a.presence, "where", return_value=sb.W_PLAYING):     # its console has not come back
            self.assertEqual(self.get(wa)["me"]["status"], "Game over: press Reset")    # no lobby disc to load here
            with mock.patch.object(wa.C.H.launch, "lobby_disc_here", return_value=True):
                self.assertEqual(self.get(wa)["me"]["status"], "Game over")


class Round6(Page):
    """Go offline is offline: peers drop the player at once (a household link included), no invite reaches it, and
    its page says Offline."""

    def names(self, w):
        return sorted(p["name"] for p in self.get(w)["players"])

    def test_going_offline_drops_the_player_from_every_peer_at_once(self):
        (a, b, c), (wa, wb, wc) = self.pages("A", "B", "C", home=("A", "B"))
        self.assertTrue(b.household.is_member(b.peers[a.hid]))
        self.assertEqual((self.names(wb), self.names(wc)), (["A", "B", "C"], ["A", "B", "C"]))
        a.presence.set_online(False)
        self.advance(1.5)
        self.assertEqual((self.names(wb), self.names(wc)), (["B", "C"], ["B", "C"]))
        self.assertIsNone(self.row(b, "A")[0])
        self.assertIn(self.row(c, "A")[0], (None, (sb.W_GONE, 0, 0, 0)))      # the panel lists no W_GONE row
        self.assertEqual(b.peers[a.hid].state, "linked")            # the household link stays for the stock guard
        st = self.get(wa)
        self.assertEqual((st["me"]["status"], st["where"], st["lobby"]), ("Offline", "Offline", sb.LB_OFFLINE))
        self.assertEqual(self.do(wb, op="invite", player=a.hid.hex())[0], 409)
        a.presence.set_online(True)
        self.until(lambda: self.names(wb) == ["A", "B", "C"] and self.names(wc) == ["A", "B", "C"], 30, "back online")
        self.assertEqual(self.get(wa)["me"]["status"], "In lobby")

    def test_an_offline_console_gets_no_invite(self):
        (a, b, c), (wa, wb, wc) = self.pages("A", "B", "C", home=("A", "B"))
        self.do(wb, op="create", private=True)
        self.do(wb, op="invite", player=a.hid.hex())
        self.do(wb, op="invite", player=c.hid.hex())
        self.until(lambda: any(r["invited"] for r in self.get(wa)["rooms"]), 5, "A is invited")
        a.presence.set_online(False)
        self.advance(1.5)
        self.assertFalse(any(r["invited"] for r in self.get(wa)["rooms"]))
        self.assertFalse(any(row[1] & sb.RF_INVITED for row in [struct.unpack(">BB", x[:2]) for x in
                                                                a.rooms.screen._rooms_rows()]))
        self.assertEqual([x["name"] for x in self.get(wb)["room"]["invited"]], ["C"])
        self.assertEqual(self.do(wb, op="invite", player=a.hid.hex())[0], 409)
        self.advance(1.5)
        self.assertFalse(any(r["invited"] for r in self.get(wa)["rooms"]))


class Round6Polish(Page):
    """Tags for the invited and the next host, an unanswered seat request, one game order, a page
    without the developer cost, and ROOM pages that fit one frame with long names and every tail field."""

    def room_of_three(self):
        (a, b, c), (wa, wb, wc) = self.pages("A", "B", "C")
        self.do(wa, op="create")
        self.advance(2.5)
        rid = self.get(wb)["rooms"][0]["id"]
        for w in (wb, wc):
            self.do(w, op="join", room=rid)
            self.advance(0.5)
        self.until(lambda: len(a.rooms.room().members) == 3, 5, "joined")
        return (a, b, c), (wa, wb, wc)

    def test_the_next_host_is_tagged_and_takes_over(self):
        (a, b, c), (wa, wb, wc) = self.room_of_three()
        self.advance(1.0)
        tags = {s["name"]: s["tags"] for s in self.get(wc)["room"]["seats"] if s.get("name")}
        self.assertEqual((tags["B"], tags["C"]), (["NEXT HOST"], []))
        self.assertEqual(c.rooms.screen._room_tail()[3 + c.rooms.screen._room_tail()[3] + 1], c.peers[b.hid].idx)    # the Saturn's byte
        self.do(wa, op="leave")
        self.until(lambda: b.rooms.room() is not None and b.rooms.room().host == b.hid, 5, "B hosts")
        self.until(lambda: {s["name"]: s["tags"] for s in self.get(wc)["room"]["seats"] if s.get("name")}.get("C") ==
                   ["NEXT HOST"], 5, "C is next")

    def test_an_ignored_or_unanswered_seat_request_is_told(self):
        (a, b, c), (wa, wb, wc) = self.room_of_three()
        self.assertEqual(self.do(wc, op="request", seat=1)[0], 200)
        self.until(lambda: c.hid in a.rooms.room().requests, 5, "A sees it")
        self.advance(1.0)
        self.assertEqual(self.do(wa, op="grant", player=c.hid.hex(), yes=False)[0], 200)
        self.until(lambda: self.get(wc)["news"] == "The host did not give you P1", 5, "C is told")
        self.assertEqual(self.do(wc, op="request", seat=1)[0], 200)
        self.until(lambda: c.hid in a.rooms.room().requests, 5, "asked again")
        self.advance(sb.REQ_WAIT_S - 3)
        self.assertIn(c.hid, a.rooms.room().requests)
        self.until(lambda: self.get(wc)["news"] == "No answer from the host for P1", 6, "C is told")
        self.until(lambda: c.hid not in a.rooms.room().requests, 3, "and the request is withdrawn")
        self.assertEqual(self.do(wc, op="request", seat=1)[0], 200)
        self.until(lambda: c.hid in a.rooms.room().requests, 5, "a third time")
        self.do(wa, op="grant", player=c.hid.hex(), yes=True)
        self.advance(sb.REQ_WAIT_S + 2)
        self.assertEqual(self.seat_names(wc)[0], "C")
        self.assertNotIn(self.get(wc)["news"], ("The host did not give you P1", "No answer from the host for P1"))

    def test_the_invited_are_tagged_in_the_lobby_list(self):
        (a, b, c), (wa, wb, wc) = self.pages("A", "B", "C")
        self.do(wa, op="create", private=True)
        self.do(wa, op="invite", player=b.hid.hex())
        flags = {p["name"]: p.get("invited") for p in self.get(wa)["players"]}
        self.assertEqual((flags["B"], flags["C"]), (True, False))

    def test_games_in_the_panels_order(self):
        (a, b), (wa, wb) = self.pages("A", "B")
        test_rooms.lists(a, {DH: "DIE HARD ARCADE", BM: "SATURN BOMBERMAN", 0x1234: "BULK SLASH"})
        wa.C.H.our_games.mine = lambda: (a.games_source()[1], False)
        self.do(wa, op="create")
        self.advance(2.5)
        self.do(wb, op="join", room=self.get(wb)["rooms"][0]["id"])
        self.until(lambda: len(a.rooms.room().members) == 2, 5, "B is in: B lacks BULK SLASH")
        self.assertEqual([g["title"] for g in self.get(wa)["room"]["games"]],
                         ["BULK SLASH", "DIE HARD ARCADE", "SATURN BOMBERMAN"])

    def test_the_page_shows_no_cost_and_greys_start_without_a_game(self):
        (a,), (w,) = self.pages("A")
        page = w.handle("GET", "/", "", LAN_HOST, b"", "192.168.1.5")[2].decode()
        self.assertNotIn("Each update costs", page)
        self.assertIn('<button class="go" disabled>Start</button>', page)

    def test_room_pages_fit_one_frame(self):
        names = ["LONGNAME%04d" % i for i in range(10)]
        ls, ws = self.pages(*names)
        a = ls[0]
        a.rooms.create()
        a.rooms.set_game(BM, "SATURN BOMBERMAN")
        self.advance(2.5)
        for l in ls[1:]:
            l.rooms.join(a.rooms.mine)
            self.advance(0.3)
        self.until(lambda: len(a.rooms.room().members) == 10, 10, "joined")
        for l in ls:
            l.news.tell("X" * 60)
        for l in ls:
            seen, start, total = 0, 0, 1
            while start < total:
                body = l.rooms.screen.room_body(start)
                sb.encode(sb.T_ROOM, 1, body)                  # raises if it does not fit one frame
                total, n = body[11], body[13]
                self.assertGreater(n, 0)
                start += n
                seen += n
            self.assertEqual(seen, 10)

class LiveSwaps(Page):
    """While a lockstep game plays, the host moves, swaps and benches players from the page and brings in a member who
    watches: every console's game takes the change at the same frame, and the room shows it."""

    def playing(self, names, sit_out=(), go_without=()):
        ls, ws = self.pages(*names)
        self.out = {}
        for l in ls:
            l.ls = sb.Lockstep(l)
            buf = self.out[l.name] = bytearray()
            l.ls.deliver = (lambda b: lambda data: b.extend(data) or True)(buf)
        a, wa = ls[0], ws[0]
        self.do(wa, op="create")
        self.do(wa, op="game", game="%08x" % BM)
        self.advance(2.5)
        rid = self.get(ws[1])["rooms"][0]["id"]
        for w in ws[1:]:
            self.do(w, op="join", room=rid)
            self.advance(0.5)
        self.until(lambda: len(a.rooms.room().members) == len(ls), 5, "joined")
        for l, seat in sit_out:
            self.assertEqual(self.do(wa, op="seat", player=l.hid.hex(), seat=seat)[0], 200)
        self.assertEqual(self.do(wa, op="start")[0], 200)
        for l in ls:
            if l.name not in go_without:
                l.set_local(game=BM, where=sb.W_SWITCHBOARD, title="SATURN BOMBERMAN")
        self.advance(2.0)
        if go_without:
            self.advance(sb.START_LOAD_S, dt=1.0)
            self.assertEqual(self.do(wa, op="decide", what="go")[0], 200)
            self.advance(2.0)
        self.on = [l for l in ls if l.name not in go_without]
        for l in self.on:
            self.assertTrue(l.ls.boot.go(BM), l.name)
        self.run = 0
        return ls, ws

    def runs(self, n):
        for _ in range(n):
            for i, l in enumerate(self.on):
                l.ls.from_saturn(sb.ls_up(self.run, pad_of(i)(self.run)))
            self.run += 1
            self.advance(0.05, dt=0.05)

    def bundles(self, l, seats):
        return [row for _, row in sb.LsDownParser(seats).feed(bytes(self.out[l.name]))]

    def test_a_member_seated_past_the_games_ports_runs_it_and_is_swapped_in_live(self):
        names = ("A", "B", "C", "D")
        ls, ws = self.pages(*names)
        a, b, c, d = ls
        wa, wb, wc, wd = ws
        self.out = {}
        for l in ls:
            l.ls = sb.Lockstep(l)
            buf = self.out[l.name] = bytearray()
            l.ls.deliver = (lambda bb: lambda data: bb.extend(data) or True)(buf)
        self.do(wa, op="create")
        self.do(wa, op="game", game="%08x" % BM)
        self.advance(2.5)
        rid = self.get(ws[1])["rooms"][0]["id"]
        for w in ws[1:]:
            self.do(w, op="join", room=rid)
            self.advance(0.5)
        self.until(lambda: len(a.rooms.room().members) == 4, 5, "joined")
        self.assertEqual(self.do(wa, op="seat", player=d.hid.hex(), seat=11)[0], 200)    # D in P11: sits out
        self.do(wa, op="start")
        self.advance(1.0)
        st = a.rooms.room().start
        self.assertEqual((st["plays"], st["watchers"]), ([a.hid, b.hid, c.hid], [d.hid]))
        self.assertEqual(d.partner.want, BM)                            # D's console loads the game too
        for l in ls:
            l.set_local(game=BM, where=sb.W_SWITCHBOARD, title="SATURN BOMBERMAN")
        self.advance(2.0)
        for l in ls:
            self.assertTrue(l.ls.boot.go(BM), l.name)
        self.on, self.run = ls, 0
        self.runs(30)
        self.advance(1.0)
        self.assertEqual(self.get(wa)["room"]["seats"][10]["status"], "Watching SATURN BOMBERMAN")
        state = self.get(wa)["room"]
        self.assertTrue(state["live"])
        self.assertEqual([x.get("port") for x in state["seats"][:4]], ["now", "now", "now", "out"])
        # winner stays, next challenger in: B out, D in, in one move
        self.assertEqual(self.do(wa, op="seat", player=d.hid.hex(), seat=2)[0], 200)
        n = a.ls.relay.map_from
        self.assertEqual(n, a.ls.relay.next)
        self.runs(40)
        self.advance(1.0)
        self.assertEqual(self.seat_names(wa)[:3] + self.seat_names(wa)[10:11], ["A", "D", "C", "B"])
        self.assertEqual(self.get(wa)["news"], "Now: D to P2, B out")
        self.until(lambda: self.seat_names(wb)[1] == "D" and self.get(wd)["news"] == "Now: D to P2, B out", 5,
                   "everyone sees the new seats")
        self.until(lambda: d.ls.seat == 1 and b.ls.seat is None, 5, "the consoles know their ports")
        rows = {l.name: self.bundles(l, 3) for l in ls}
        k = min(len(v) for v in rows.values())
        self.assertGreater(k, n + 20)
        for name in "BCD":
            self.assertEqual(rows[name][:k], rows["A"][:k], name)   # one game on every console
        delay = BM_DELAY
        for f in range(delay, k):
            src = 3 if f >= n else 1                            # port 2 plays D from frame n, B before it
            want = [sb.ls_pad(pad_of(s)(f - delay)) for s in (0, src, 2)]
            self.assertEqual(list(rows["A"][f]), want, "frame %d" % f)
        self.assertEqual(a.ls.relay.desync, 0)

    def test_the_host_swaps_benches_and_brings_back_and_a_watcher_asks_and_is_given(self):
        (a, b, c, d), (wa, wb, wc, wd) = self.playing(("A", "B", "C", "D"))
        self.runs(20)
        self.assertEqual(self.do(wa, op="seat", player=a.hid.hex(), seat=3)[0], 200)     # A and C swap
        self.runs(10)
        self.assertEqual(a.ls.relay.ports, [2, 1, 0, 3])
        self.assertEqual(self.do(wa, op="seat", player=b.hid.hex(), seat=None)[0], 200)  # B watches: P2 idle
        self.runs(10)
        self.assertEqual(a.ls.relay.ports, [2, None, 0, 3])
        self.until(lambda: b.ls.seat is None and a.ls.seat == 2 and c.ls.seat == 0, 5, "ports")
        self.assertEqual(self.do(wb, op="request", seat=2)[0], 200)                       # B asks for P2 back
        self.advance(1.0)
        self.assertEqual(self.do(wa, op="grant", player=b.hid.hex(), yes=True)[0], 200)
        self.runs(10)
        self.assertEqual(a.ls.relay.ports, [2, 1, 0, 3])
        self.assertEqual(self.seat_names(wa)[:3], ["C", "B", "A"])
        ref = self.bundles(a, 4)
        for l in (b, c, d):
            got = self.bundles(l, 4)
            self.assertEqual(got[:len(ref)], ref[:len(got)], l.name)
        self.assertGreater(len(ref), 40)

    def test_live_moves_into_an_unplugged_port_or_of_a_console_not_in_the_game_are_refused(self):
        (a, b, c, d), (wa, wb, wc, wd) = self.playing(("A", "B", "C", "D"), go_without=())
        self.runs(5)
        self.assertEqual(self.do(wb, op="seat", player=d.hid.hex(), seat=1)[0], 403)     # only the host
        self.assertEqual(self.do(wb, op="seat", player=b.hid.hex(), seat=None)[1]["error"],
                         sb.WEB_ERRORS[sb.E_PLAYING])           # a guest's own moves wait for the game's end
        before = self.seat_names(wa)
        self.assertEqual(self.do(wa, op="seat", player=d.hid.hex(), seat=5)[0], 200)     # past the ports: sits out
        self.assertEqual(a.ls.relay.ports, [0, 1, 2, None])
        self.assertEqual(self.seat_names(wa)[4], "D")
        self.assertEqual(before[:3], self.seat_names(wa)[:3])
        self.assertEqual(self.get(wa)["news"], "Now: D out")

    def test_a_port_with_no_pad_and_a_member_whose_console_is_not_in_the_game(self):
        (a, b, c, d), (wa, wb, wc, wd) = self.playing(("A", "B", "C", "D"), go_without=("C",))
        self.runs(5)
        self.assertEqual(a.ls.relay.absent, {2})
        st, err = self.do(wa, op="seat", player=d.hid.hex(), seat=3)
        self.assertEqual((st, err["error"]), (409, sb.WEB_ERRORS[sb.E_PORT_OFF]))
        st, err = self.do(wa, op="seat", player=c.hid.hex(), seat=2)
        self.assertEqual((st, err["error"]), (409, sb.WEB_ERRORS[sb.E_NOT_IN_GAME]))
        self.assertEqual(self.seat_names(wa)[:3], ["A", "B", "C"])
        self.assertEqual(a.ls.relay.ports, [0, 1, 2, 3])
        self.assertEqual([x.get("port") for x in self.get(wa)["room"]["seats"][:3]], ["now", "now", "off"])

    def test_a_room_host_outside_the_game_asks_the_lockstep_host(self):
        ls, ws = self.pages("A", "B", "C", "D")
        a, b, c, d = ls
        wa = ws[0]
        self.out = {}
        for l in ls:
            l.ls = sb.Lockstep(l)
            buf = self.out[l.name] = bytearray()
            l.ls.deliver = (lambda bb: lambda data: bb.extend(data) or True)(buf)
        self.do(wa, op="create")
        self.do(wa, op="game", game="%08x" % BM)
        self.advance(2.5)
        rid = self.get(ws[1])["rooms"][0]["id"]
        for w in ws[1:]:
            self.do(w, op="join", room=rid)
            self.advance(0.5)
        self.until(lambda: len(a.rooms.room().members) == 4, 5, "joined")
        self.assertEqual(self.do(wa, op="seat", player=d.hid.hex(), seat=11)[0], 200)
        self.assertEqual(self.do(wa, op="seat", player=a.hid.hex(), seat=12)[0], 200)
        test_rooms.lists(a, {DH: "DIE HARD ARCADE"})           # the room's host, sitting out, has no Bomberman now
        self.do(wa, op="start")
        self.advance(1.0)
        st = a.rooms.room().start
        self.assertEqual((st["plays"], st["watchers"], st["lshost"]), ([None, b.hid, c.hid], [d.hid], b.hid))
        for l in (b, c, d):
            l.set_local(game=BM, where=sb.W_SWITCHBOARD, title="SATURN BOMBERMAN")
        self.advance(2.0)
        for l in (b, c, d):
            self.assertTrue(l.ls.boot.go(BM), l.name)
        self.on, self.run = [b, c, d], 0
        self.runs(20)
        self.advance(1.0)
        self.assertEqual(a.rooms.room().phase, sb.PH_PLAYING)
        self.assertEqual(self.do(wa, op="seat", player=d.hid.hex(), seat=3)[0], 200)     # D in for C
        self.runs(10)
        self.assertEqual(b.ls.relay.ports, [None, 1, 3])
        self.until(lambda: d.ls.seat == 2 and c.ls.seat is None, 5, "the consoles know their ports")


class DelayModePage(Page):
    def test_the_host_picks_the_mode_and_a_guest_only_sees_it(self):
        (a, b), (wa, wb) = self.pages("A", "B")
        self.do(wa, op="create")
        self.advance(2.5)
        self.do(wb, op="join", room=self.get(wb)["rooms"][0]["id"])
        self.until(lambda: self.get(wb)["room"] is not None, 5, "B is in")
        self.assertEqual(self.get(wb)["room"]["delay_mode"], "adaptive")
        self.assertEqual(self.do(wb, op="delay", mode="fixed")[0], 403)
        self.assertEqual(self.do(wa, op="delay", mode="sometimes")[0], 400)
        self.assertEqual(self.do(wa, op="delay", mode="breaks"), (200, {"ok": True, "arg": sb.DM_BREAKS}))
        self.until(lambda: self.get(wb)["room"]["delay_mode"] == "breaks", 5, "B's page shows it")
        self.assertEqual(self.get(wa)["room"]["delay_mode"], "breaks")
        page = sb.COMPANION_HTML
        for m in sb.DELAY_MODES:
            self.assertIn("%s:" % m, page)                                   # a name and one line for each

class OutOfDate(Page):
    def test_an_older_helper_is_named_once_to_every_player_and_told_its_own_is_old_and_nothing_else_changes(self):
        make, tells, tails = self.make, {}, {}

        def made(n, *a, **k):
            l = make(n, *a, **k)
            if n == "C":
                l.version = sb.VERSION - 1
            tell = l.news.tell

            def told(text, short=None):
                tell(text, short)
                tells.setdefault(n, []).append(text)
                tails[n] = l.rooms.screen._room_tail()          # what our Saturn's ROOM carries just then
            l.news.tell = told
            return l
        self.make = made
        with self.assertLogs(sb.log, "WARNING") as logs:
            (a, b, c), (wa, wb, wc) = ls, ws = self.pages("A", "B", "C")
        self.assertEqual(tells, {"A": ["C's DreamPi or PC is out of date"], "B": ["C's DreamPi or PC is out of date"],
                                 "C": ["Your DreamPi or PC is out of date"]})
        self.assertIn(b"C's DreamPi or PC is out of date", tails["A"])
        self.assertIn(b"Your DreamPi or PC is out of date", tails["C"])
        said = [m for m in logs.output if "out of date" in m]
        self.assertEqual(len(said), 3, said)                                    # once per peer, on each helper
        self.assertEqual([self.get(w)["out_of_date"] for w in ws],
                         [["C's DreamPi or PC is out of date"], ["C's DreamPi or PC is out of date"], ["Your DreamPi or PC is out of date"]])
        if NODE:
            self.assertIn('<div class="news prompt">C&#39;s DreamPi or PC is out of date</div>',
                          render_room(self.get(wa), "outOfDate(S)"))
        self.assertEqual(self.do(wa, op="create")[0], 200)                      # and that is all: it plays as any other
        self.assertEqual(self.do(wa, op="game", game="%08x" % BM)[0], 200)
        self.advance(2.5)
        self.assertEqual(self.do(wc, op="join", room=self.get(wc)["rooms"][0]["id"])[0], 200)
        self.until(lambda: len(a.rooms.room().members) == 2, 5, "C in")
        self.assertEqual(self.do(wa, op="delay", mode="edge")[0], 200)
        self.until(lambda: c.rooms.room().dmode == sb.DM_EDGE, 5, "Per player with the older helper in the room")
        self.advance(sb.NEWS_S + 30)
        self.assertEqual(sorted(t for v in tells.values() for t in v if "out of date" in t),
                         ["C's DreamPi or PC is out of date"] * 2 + ["Your DreamPi or PC is out of date"])    # never said again

    def test_the_longest_name_is_whole_on_the_saturn(self):
        make = self.make

        def made(n, *a, **k):
            l = make(n, *a, **k)
            l.version = sb.VERSION - (n != "A")
            return l
        self.make = made
        (a, _), (wa, _) = self.pages("A", "ABCDEFGHIJKL")
        said = "ABCDEFGHIJKL's DreamPi or PC is out of date"
        self.assertEqual((a.news.last[1], self.get(wa)["out_of_date"]), (said, [said]))
        self.assertIn(b"Update ABCDEFGHIJKL's DreamPi or PC", a.rooms.screen._room_tail())

    def test_helpers_of_one_version_say_nothing(self):
        (a, b), (wa, wb) = self.pages("A", "B")
        self.assertEqual((a.view.out_of_date(), self.get(wa)["out_of_date"], self.get(wb)["out_of_date"]), ([], [], []))


class Others(Page):
    def setUp(self):
        super().setUp()
        (self.a, self.b, self.c), (self.wa, self.wb, self.wc) = self.pages("A", "B", "C")
        self.do(self.wa, op="create")
        self.do(self.wa, op="game", game="%08x" % BM)
        self.advance(2.5)
        rid = self.get(self.wb)["rooms"][0]["id"]
        for w in (self.wb, self.wc):
            self.do(w, op="join", room=rid)
        self.until(lambda: self.seat_names(self.wa)[:3] == ["A", "B", "C"], 5, "both seated")

    def test_a_per_player_start_with_two_helpers_not_linked_says_why(self):
        self.assertEqual(self.do(self.wa, op="delay", mode="edge")[0], 200)
        for p in self.a.peers.values():
            p.members, p.xflags = {self.a.hid}, 0
        status, reply = self.do(self.wa, op="start")
        self.assertEqual((status, reply["ok"]), (409, False))
        self.assertIn("DreamPi or PC is too old for Per player without that: update it", reply["error"])

    def test_a_non_host_moves_only_itself(self):
        a, b, c, wa, wb = self.a, self.b, self.c, self.wa, self.wb
        before = list(a.rooms.room().seats)
        for req in (dict(op="seat", player=c.hid.hex(), seat=5), dict(op="seat", player=c.hid.hex(), seat=None),
                    dict(op="seat", player=a.hid.hex(), seat=6), dict(op="game", game="%08x" % DH),
                    dict(op="start"), dict(op="private", private=True), dict(op="grant", player=c.hid.hex(), yes=True),
                    dict(op="invite", player=a.hid.hex())):
            status, reply = self.do(wb, **req)
            self.assertEqual((status, reply["ok"]), (403, False), req)
        self.advance(1.0)
        self.assertEqual(a.rooms.room().seats, before)
        self.assertEqual((a.rooms.room().game, a.rooms.room().private, a.partner.want), (BM, False, 0))
        self.assertEqual(self.do(wb, op="seat", player=b.hid.hex(), seat=5)[0], 200)        # an open port: its own
        self.advance(1.0)
        self.assertEqual(self.seat_names(wa)[:5], ["A", None, "C", None, "B"])
        self.assertEqual(self.do(wb, op="seat", player=b.hid.hex(), seat=1)[0], 409)        # A's: taken
        self.assertEqual(self.do(wb, op="seat", player=b.hid.hex(), seat=None)[0], 200)     # detach: watch
        self.advance(1.0)
        self.assertEqual([w["name"] for w in self.get(wa)["room"]["watching"]], ["B"])

    def test_the_page_refuses_before_the_rooms_do(self):
        called = []
        self.b.rooms.do = lambda op, **kw: called.append(op) or (0, 0)
        self.assertEqual(self.do(self.wb, op="seat", player=self.c.hid.hex(), seat=None)[0], 403)
        self.assertEqual(self.do(self.wb, op="start")[0], 403)
        self.assertEqual(called, [])

    def test_the_rooms_refuse_without_the_page(self):
        R = self.b.rooms
        self.assertEqual(R.do("seat", hid=self.c.hid, seat=None), (sb.E_NOT_HOST, 0))
        self.assertEqual(R.do("start"), (sb.E_NOT_HOST, 0))
        self.assertEqual(R.do("grant", hid=self.c.hid, yes=True), (sb.E_NOT_HOST, 0))


class HouseSetting(Page):
    def test_the_page_takes_the_three_values_only(self):
        (a,), (w,) = self.pages("A")
        self.assertEqual(self.get(w)["house"], {"mode": "auto", "forced": False})
        for mode in ("internet", "home", "auto", "home"):
            self.assertEqual(self.do(w, op="house", value=mode), (200, {"ok": True}))
            self.assertEqual((a.household.choice, self.get(w)["house"]["mode"]), (mode, mode))
        for bad in ("both", "", "Automatic", None, 1, ["auto"], {"auto": 1}):
            self.assertEqual(self.do(w, op="house", value=bad)[0], 400, bad)
        self.assertEqual(self.do(w, op="house")[0], 400)
        self.assertEqual(a.household.choice, "home")
        body = json.dumps({"op": "house", "value": "auto"}).encode()
        self.assertEqual(w.handle("POST", "/api/do", "", dict(LAN_HOST, **{"content-type": "application/json"}), body,
                                  "192.168.1.30")[0], 403)                      # no X-Switchboard
        self.assertEqual(a.household.choice, "home")

    def test_a_given_lan_addr_locks_it(self):
        (a,), (w,) = self.pages("A")
        a.household.forced = True
        self.assertEqual(self.do(w, op="house", value="home")[0], 409)
        self.assertEqual((a.household.choice, self.get(w)["house"]), ("auto", {"mode": "auto", "forced": True}))

    def test_it_is_under_advanced(self):
        page = sb.COMPANION_HTML
        self.assertLess(page.index("<summary>Advanced</summary>"), page.index("Saturns in this house link over"))
        self.assertEqual(page.count("Saturns in this house link over"), 1)


class Reach(Page):
    def test_only_the_home_network_and_this_page_may_ask(self):
        (a,), (w,) = self.pages("A")
        self.assertEqual(w.handle("GET", "/api/state", "", LAN_HOST, b"", "8.8.4.4")[0], 403)
        self.assertEqual(w.handle("GET", "/api/state", "", LAN_HOST, b"", "100.64.3.4")[0], 403)     # CGNAT
        self.assertEqual(w.handle("GET", "/api/state", "", {"host": "rebind.example.com"}, b"", "192.168.1.5")[0], 403)
        for host in ("192.168.1.20", "127.0.0.1:7926", "mister", "MiSTer.local:7926", "[fe80::1]:7926"):
            self.assertEqual(w.handle("GET", "/api/state", "", {"host": host}, b"", "192.168.1.5")[0], 200, host)
        body = json.dumps({"op": "create"}).encode()
        for hdr in (LAN_HOST, dict(LAN_HOST, **{"content-type": "application/json"}),
                    dict(LAN_HOST, **{"x-switchboard": "1", "content-type": "text/plain"})):
            self.assertEqual(w.handle("POST", "/api/do", "", hdr, body, "192.168.1.5")[0], 403, hdr)
        self.assertIsNone(a.rooms.room())
        self.assertEqual(w.handle("POST", "/api/do", "", POST, b"{", "192.168.1.5")[0], 400)
        self.assertEqual(self.do(w, op="seat", player="zz", seat=1)[0], 400)
        self.assertEqual(self.do(w, op="explode")[0], 400)

    def test_the_page_is_one_file_with_nothing_from_the_internet(self):
        (a,), (w,) = self.pages("A")
        status, ctype, body, _ = w.handle("GET", "/", "", LAN_HOST, b"", "192.168.1.5")
        page = body.decode()
        self.assertEqual((status, ctype), (200, "text/html; charset=utf-8"))
        self.assertNotIn("http://", page)
        self.assertNotIn("https://", page)
        self.assertNotIn("<script src", page)
        self.assertIn('name="viewport"', page)

    def test_it_listens_only_on_a_private_address(self):
        for ip, ok in (("0.0.0.0", False), ("8.8.8.8", False), ("100.64.0.9", False), ("", False), ("192.168.1.5", True),
                       ("10.0.0.2", True), ("172.20.1.1", True), ("127.0.0.1", True), ("::1", False)):
            self.assertEqual(sb.web_host_ok(ip), ok, ip)
        w = sb.Web(None, None, listen=False, host="auto", udp_host="0.0.0.0")
        real = sb.lan_address
        try:
            sb.lan_address = lambda: None
            self.assertIsNone(w._want())
        finally:
            sb.lan_address = real
        self.assertIsNone(sb.Web(None, None, listen=False, host="0.0.0.0")._want())
        self.assertIsNone(sb.Web(None, None, listen=False, host="1.1.1.1")._want())
        self.assertEqual(sb.Web(None, None, listen=False, udp_host="127.0.0.1")._want(), "127.0.0.1")
        got = sb.lan_address()
        self.assertTrue(got is None or sb.web_host_ok(got), got)


def http(port, path, body=None, headers=None, timeout=30):
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), data=body, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())


def post(port, **req):
    return http(port, "/api/do", json.dumps(req).encode(), {"Content-Type": "application/json", "X-Switchboard": "1"})


class Live(test_e2e.LobbyE2E):
    """Real helpers on loopback, each with its page on 127.0.0.1."""
    distinct = False

    def web_player(self, tag, name, n, args=()):
        port = test_e2e.free_port()
        h = test_e2e.HelperProc(tag, self.dir, self.mm, self.stun, name,
                                list(args) + self.lan + ["--web-port", str(port)], udp=self.ports[n])
        h.web = port
        self.helpers.append(h)
        end = time.monotonic() + 10
        while time.monotonic() < end:
            try:
                socket.create_connection(("127.0.0.1", port), 0.5).close()
                return h
            except OSError:
                time.sleep(0.2)
        raise AssertionError("no page\n" + h.log())

    def test_a_long_poll_answers_when_the_room_changes(self):
        h = self.web_player("w0", "HOSTY", 0)
        s = test_e2e.LobbySaturn(h, 0, b"SATURN ONLINE", keep=True)
        self.saturns.append(s)
        status, first = http(h.web, "/api/state")
        self.assertEqual((status, first["state"]["me"]["name"]), (200, "HOSTY"))
        self.assertIn("companion page on http://127.0.0.1:%d/" % h.web, h.log())
        got = []
        t = threading.Thread(target=lambda: got.append((time.monotonic(), http(h.web, "/api/state?v=" + first["v"]))))
        t0 = time.monotonic()
        t.start()
        time.sleep(1.5)
        self.assertEqual(got, [])                                   # parked: nothing changed
        self.assertEqual(post(h.web, op="create")[0], 200)
        t.join(5)
        self.assertEqual(len(got), 1)
        when, (status, after) = got[0]
        self.assertLess(when - t0, 1.5 + sb.WEB_POLL_S + 1.0)
        self.assertNotEqual(after["v"], first["v"])
        self.assertTrue(after["state"]["room"]["i_host"])
        self.assertIn("companion: create", h.log())

    def test_the_health_report_names_the_seat_the_host_waits_on(self):
        names = ["HOST", "QUICK", "SLOW"]
        path = session_file(self.dir, names, 3)
        hs = [self.web_player("h%d" % i, nm, i, ["--session", path]) for i, nm in enumerate(names)]
        ss = [LsSaturn(h) for h in hs]
        self.saturns += ss
        threads = [threading.Thread(target=s.start) for s in ss]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        def slow(r):
            time.sleep(0.03)
            return pad_of(2)(r)
        pads = [pad_of(0), pad_of(1), slow]
        threads = [threading.Thread(target=s.run, args=(300, pads[i])) for i, s in enumerate(ss)]
        for t in threads:
            t.start()
        seen = {}
        end = time.monotonic() + 30
        while len(seen) < 3 and time.monotonic() < end and any(t.is_alive() for t in threads):
            for h in hs:
                hl = http(h.web, "/api/state")[1]["state"]["health"]
                rep = hl and hl["report"]
                if rep and rep["waits_on"] and h.tag not in seen and rep["frame"] > 60:
                    seen[h.tag] = (hl, rep)
            time.sleep(0.3)
        for t in threads:
            t.join()
        self.assertEqual(sorted(seen), ["h0", "h1", "h2"], hs[0].log()[-2000:])
        for tag, (hl, rep) in seen.items():
            self.assertEqual((hl["kind"], hl["seats"], hl["delay"], hl["host"]), ("lockstep", 3, 3, "HOST"))
            self.assertEqual(rep["waits_on"], "SLOW", (tag, rep))
            late = {x["name"]: x["late"] for x in rep["rows"]}
            self.assertGreater(late["SLOW"], max(late["HOST"], late["QUICK"]), (tag, rep))
        self.assertTrue(seen["h0"][0]["you_host"])
        self.assertEqual(seen["h2"][0]["you"]["seat"], 3)


def render_room(state, call="renderRoom(S.room)"):
    """The page's own renderRoom() (or another of its functions) run by node on a state the helper served: its HTML."""
    page = sb.COMPANION_HTML
    js = page[page.index("<script>") + 8:page.rindex("</script>")]
    stub = ("const document = {getElementById: () => ({addEventListener() {}}), addEventListener() {}};" + chr(10) +
            "const window = {scrollTo() {}}; const fetch = () => new Promise(() => {});" + chr(10))
    run = chr(10) + "S = %s; process.stdout.write(%s);" % (json.dumps(state), call) + chr(10)
    d = tempfile.mkdtemp()
    try:
        f = os.path.join(d, "page.js")
        with open(f, "w", encoding="utf-8") as fh:
            fh.write(stub + js + run)
        return subprocess.check_output([NODE, f], timeout=30).decode("utf-8")
    finally:
        shutil.rmtree(d)


class AskMidGame(Page):
    """A guest asks for a seat from the page while the lockstep game plays, as between games: the ports in play are
    listed with Ask for Pn (Withdraw ask once asked); the host's Give takes the port live."""

    playing = LiveSwaps.playing
    runs = LiveSwaps.runs

    def test_a_guest_may_ask_mid_game_and_the_host_may_not(self):
        (a, b, c, d), (wa, wb, wc, wd) = self.playing(("A", "B", "C", "D"))
        self.runs(10)
        self.assertFalse(self.get(wa)["room"]["can_ask"])      # the host moves; it does not ask
        self.assertTrue(self.get(wb)["room"]["can_ask"])
        self.assertEqual(self.do(wa, op="seat", player=b.hid.hex(), seat=None)[0], 200)     # B to watching
        self.runs(10)
        self.assertEqual(self.do(wb, op="request", seat=2)[0], 200)
        self.advance(1.0)
        self.assertEqual(self.do(wa, op="grant", player=b.hid.hex(), yes=True)[0], 200)
        self.runs(10)
        self.assertEqual(self.seat_names(wa)[:4], ["A", "B", "C", "D"])
        self.assertEqual(a.ls.relay.ports[1], 1)

    @unittest.skipUnless(NODE, "node is needed to run the page's script")
    def test_the_page_shows_ask_and_withdraw_mid_game(self):
        (a, b, c, d), (wa, wb, wc, wd) = self.playing(("A", "B", "C", "D"))
        self.runs(10)
        self.assertEqual(self.do(wa, op="seat", player=b.hid.hex(), seat=None)[0], 200)
        self.runs(10)
        hb = render_room(self.get(wb))
        self.assertIn("Ask for P2", hb)                         # B asks mid-game for the seat it left
        self.assertNotIn("Ask for", render_room(self.get(wa)))
        self.assertEqual(self.do(wb, op="request", seat=2)[0], 200)
        self.advance(1.0)
        self.assertIn("Withdraw ask", render_room(self.get(wb)))
        self.assertIn("Give P2", render_room(self.get(wa)))


class Countdown(Page):
    """The Start's countdown on the page: every member sees the seconds (the room's secs); the host can cancel it."""

    def setUp(self):
        super().setUp()
        self.addCleanup(setattr, sb, "START_COUNT_S", sb.START_COUNT_S)
        sb.START_COUNT_S = 5.0

    def room3(self):
        (a, b, c), (wa, wb, wc) = self.pages("A", "B", "C")
        self.do(wa, op="create")
        self.do(wa, op="game", game="%08x" % BM)
        self.advance(2.5)
        rid = self.get(wb)["rooms"][0]["id"]
        for w in (wb, wc):
            self.do(w, op="join", room=rid)
        self.until(lambda: self.seat_names(wa)[:3] == ["A", "B", "C"], 5, "seated")
        return (a, b, c), (wa, wb, wc)

    def test_every_page_shows_the_seconds_and_the_hosts_cancel_stops_it(self):
        (a, b, c), (wa, wb, wc) = self.room3()
        self.assertIsNone(self.get(wb)["room"]["secs"])
        self.assertEqual(self.do(wa, op="start"), (200, {"ok": True, "arg": 3}))
        self.advance(1.5)
        for w in (wa, wb, wc):
            r = self.get(w)["room"]
            self.assertEqual(r["phase"], "idle")
            self.assertIn(r["secs"], (3, 4))
        self.assertEqual(self.do(wb, op="decide", what="cancel")[0], 403)     # a guest cannot
        self.assertEqual(self.do(wa, op="decide", what="cancel"), (200, {"ok": True, "arg": 0}))
        self.advance(1.0)
        self.assertIsNone(self.get(wb)["room"]["secs"])
        self.advance(sb.START_COUNT_S + 1.0)
        self.assertEqual((self.get(wb)["room"]["phase"], a.rooms.room().start), ("idle", None))

    @unittest.skipUnless(NODE, "node is needed to run the page's script")
    def test_the_page_says_starting_in_and_only_the_host_has_cancel(self):
        (a, b, c), (wa, wb, wc) = self.room3()
        self.assertIn("Start SATURN BOMBERMAN", render_room(self.get(wa)))
        self.do(wa, op="start")
        self.advance(1.5)
        ha, hb = render_room(self.get(wa)), render_room(self.get(wb))
        for h in (ha, hb):
            self.assertRegex(h, r"Starting <b>SATURN BOMBERMAN</b> in [34] s")
        self.assertIn("Cancel the start", ha)
        self.assertNotIn("Start SATURN BOMBERMAN", ha)          # Start is Cancel while it counts
        self.assertNotIn("Cancel the start", hb)


class Theme(Page):
    """The page's look: a theme file (themes/NAME.json: CSS variables and the header's text) picked by --page-theme NAME,
    else the one named like this Saturn's menu (its HELLO title); switchboard's own when there is none or it is bad."""

    def setUp(self):
        super().setUp()
        self.themes = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.themes)

    def html(self, w):
        status, kind, body, park = w.handle("GET", "/", "", LAN_HOST, b"", "192.168.1.30")
        self.assertEqual((status, kind, park), (200, "text/html; charset=utf-8", None))
        return body.decode()

    def hello(self, w, title, caps, game=0):
        h = w.C.H
        call = h.new_call()
        body = bytes([5]) + struct.pack(">II", caps, game) + bytes([len(title)]) + title
        self.assertEqual(sb.Decoder().feed(h.handle(call, sb.T_HELLO, 1, body))[0][0], sb.T_WELCOME)

    def theme(self, name, raw):
        with open(os.path.join(self.themes, name + ".json"), "w", encoding="utf-8") as f:
            f.write(raw if isinstance(raw, str) else json.dumps(raw))

    def web(self):
        (a,), (w,) = self.pages("ANNA")
        w.themes_dir = self.themes
        return w

    def test_the_switchboard_look_by_default(self):
        w = self.web()
        page = self.html(w)
        self.assertEqual(page.encode(), w.page)
        self.assertEqual(page, sb.COMPANION_HTML)
        self.assertIn("<title>Saturn Online</title>", page)
        self.assertIn("<h1>SATURN ONLINE</h1>", page)
        self.assertNotIn("@@", page)
        self.assertNotIn("theme-color", page)

    def test_the_shipped_aether_theme_mirrors_aethers_look(self):
        theme, why = sb.load_theme("aether")                    # helper/themes/aether.json
        self.assertIsNone(why)
        self.assertEqual((theme["title"], theme["header"], theme["color"]), ("Aether Online", ["AETHER", "ONLINE"], "#0a1438"))
        page = sb.companion_html(theme)
        self.assertIn("<title>Aether Online</title>", page)
        self.assertIn('<meta name="theme-color" content="#0a1438">', page)
        self.assertIn("<h1>AETHER<small>ONLINE</small></h1>", page)
        self.assertIn("--grad:linear-gradient(180deg,#1c3c8c 0,#0a1438 420px)", page)
        self.assertIn("--bg:#0a1438", page)
        self.assertNotIn("SATURN ONLINE", page)
        self.assertEqual(page.split("<script>")[1], sb.COMPANION_HTML.split("<script>")[1])   # the same page otherwise

    def test_the_lobby_disc_gets_the_menus_page(self):
        aether = sb.companion_html(sb.load_theme("aether")[0])
        w = self.web()
        w.themes_dir = sb.THEMES_DIR                            # the shipped themes
        for title, page in ((b"AETHER ONLINE", aether), (b"AETHER ONLINE 2", sb.COMPANION_HTML), (b"AETHER", aether)):
            self.hello(w, title, 0x5F | sb.CAP_ROOMS | sb.CAP_PINGS)
            self.assertEqual(self.html(w), page, title)

    def test_every_theme_variable_is_one_the_page_uses(self):
        theme, _ = sb.load_theme("aether")
        for k in theme["vars"]:
            self.assertIn("var(--%s)" % k, sb.COMPANION_PAGE, k)

    def test_a_given_theme_is_served_and_wins_over_the_menu(self):
        self.theme("pink", {"title": "Pink", "header": "PINK", "vars": {"bg": "#ff00aa"}})
        w = self.web()
        w.theme = "pink"
        self.hello(w, b"AETHER", 0x435F)
        page = self.html(w)
        self.assertIn("<title>Pink</title>", page)
        self.assertIn("<h1>PINK</h1>", page)
        self.assertIn("<style>:root{--bg:#ff00aa}</style></head>", page)

    def test_the_menu_names_the_theme_a_game_keeps_it_another_program_replaces_it(self):
        self.theme("aether", {"header": ["AETHER", "ONLINE"]})
        w = self.web()
        self.assertIn("<h1>SATURN ONLINE</h1>", self.html(w))
        self.hello(w, b"AETHER", 0x435F)
        self.assertIn("<h1>AETHER<small>ONLINE</small></h1>", self.html(w))
        self.hello(w, b"SATURN BOMBERMAN", 0x5F | sb.CAP_MENU_RETURN, BM)   # its game: the menu's theme stays
        self.assertIn("<h1>AETHER<small>ONLINE</small></h1>", self.html(w))
        self.hello(w, b"SWITCHBOARD", 0x5F)                       # a switchboard disc (game 0, no LOADS_DISCS)
        self.assertIn("<h1>SATURN ONLINE</h1>", self.html(w))
        self.hello(w, b"AETHER", 0x435F)
        self.hello(w, b"SATIATOR MENU", 0x35F | sb.CAP_PINGS)    # another menu, pings or not: no such theme
        self.assertIn("<h1>SATURN ONLINE</h1>", self.html(w))

    def test_a_theme_file_is_named_from_the_title(self):
        self.assertEqual([sb.theme_name(t) for t in ("AETHER", "SATIATOR MENU", " Kai 2 ", "../etc", "")],
                         ["aether", "satiator-menu", "kai-2", "etc", None])

    def test_a_missing_or_bad_theme_never_stops_the_page(self):
        w = self.web()
        bad = {"broken": "{not json", "list": "[1, 2]", "escape": {"vars": {"bg": "red}</style><script>x()"}},
               "varname": {"vars": {"bg;color": "red"}}, "quote": {"color": '"><script>'},
               "header": {"header": ["A", "B", "C"]}, "long": {"title": "x" * 200}}
        for name, raw in bad.items():
            self.theme(name, raw)
        with self.assertLogs("sbhelper", "WARNING") as got:
            for name in list(bad) + ["nosuch", "../aether"]:
                w.theme = name
                self.assertEqual(self.html(w), sb.COMPANION_HTML, name)
            self.html(w)                                        # each problem is logged once
        self.assertEqual(len(got.output), len(bad) + 2)
        self.theme("odd", {"title": "<b>&", "header": ["<i>"]})    # text is text
        w.theme = "odd"
        page = self.html(w)
        self.assertIn("<title>&lt;b&gt;&amp;</title>", page)
        self.assertIn("<h1>&lt;i&gt;</h1>", page)

    def test_a_token_in_a_themes_text_is_only_text(self):
        page = sb.companion_html({"title": "@@THEME@@", "header": ["@@TITLE@@", "@@HEADER@@"], "vars": {"bg": "red"}})
        self.assertIn("<title>@@THEME@@</title>", page)
        self.assertIn("<h1>@@TITLE@@<small>@@HEADER@@</small></h1>", page)
        self.assertIn("<style>:root{--bg:red}</style></head>", page)

    def test_the_option(self):
        self.assertIsNone(sb.build_parser().parse_args([]).page_theme)
        self.assertEqual(sb.build_parser().parse_args(["--page-theme", "aether"]).page_theme, "aether")


class Restarted(Page):
    """A helper that starts again while its player was in a room: the room does not come with it, and they are told."""

    LONG, SHORT = "This helper restarted, so you are no longer in your room.", b"Helper restarted: join the room again"

    def in_a_room(self):
        (a, b), (wa, wb) = self.pages("A", "B")
        a.known.file = os.path.join(self.dir, "A-state.json")
        self.do(wb, op="create")
        self.advance(2.5)
        self.assertEqual(self.do(wa, op="join", room=self.get(wa)["rooms"][0]["id"])[0], 200)
        self.until(lambda: self.seat_names(wb)[:2] == ["B", "A"], 5, "A in B's room")
        self.advance(1.0)
        return a, b, wa, wb

    def kept(self, l):
        with open(l.known.file) as f:
            return "room" in json.load(f)

    def again(self, old):
        """old's helper as a new process on the same state file and address."""
        self.all.remove(old)
        l = sb.Links(port=20011, clock=self.clock, wall=self.wall, broadcast_ports=(20011, 20012, 20013), lobby=True,
                     udp=old.sock, mm_sync=True, matchmaker=self.mm, stun=None, state_file=old.known.file)
        l.finder.stun_host, l.ext, l.sock, l.name = None, old.ext, old.sock, old.name
        self.assertEqual(l.hid, old.hid)
        l.set_local(name=old.name, game=0, title="SATURN ONLINE", where=sb.W_SWITCHBOARD)
        self.all.append(l)
        return l, self.page(l)

    def test_the_page_the_room_program_and_the_menu_are_told_once_the_saturn_is_back(self):
        a, b, wa, wb = self.in_a_room()
        self.assertTrue(self.kept(a))
        n, wn = self.again(a)
        self.advance(60.0)                      # its Saturn is still dialling: what it must hear waits for it
        st = self.get(wn)
        self.assertTrue(st["news"].startswith(self.LONG), st["news"])
        self.assertEqual((st["room"], st["note"]), (None, None))
        self.assertEqual(n.rooms.screen._room_head()[-1], sb.E_RESTARTED)          # the menu: "You're no longer in the room"
        self.assertIn(self.SHORT, n.rooms.screen._room_tail())                    # the room program's news rows
        n.presence.set_here(True)
        n.rooms.screen.room_body(0)                    # the Saturn's first ROOM?
        self.advance(sb.ROOM_NOTE_S - 2)
        self.assertEqual(n.rooms.screen._room_head()[-1], sb.E_RESTARTED)
        self.assertIn(self.SHORT, n.rooms.screen._room_tail())
        self.advance(sb.NEWS_S)
        self.assertEqual((n.rooms.screen._room_head()[-1], self.get(wn)["news"]), (0, None))
        self.assertNotIn(self.SHORT, n.rooms.screen._room_tail())
        self.assertFalse(self.kept(n))          # said once: the next start says nothing
        self.assertEqual(self.seat_names(wb)[:2], ["B", None])
        n2, wn2 = self.again(n)
        self.assertEqual((self.get(wn2)["news"], n2.rooms.screen._room_head()[-1]), (None, 0))

    def test_a_helper_stopped_in_the_usual_way_tells_its_player_too(self):
        a, b, wa, wb = self.in_a_room()
        a.shutdown()                            # SIGTERM: it leaves its room and says goodbye
        self.assertTrue(self.kept(a))
        n, wn = self.again(a)
        self.assertTrue(self.get(wn)["news"].startswith(self.LONG))
        self.assertEqual(n.rooms.screen._room_head()[-1], sb.E_RESTARTED)

    def test_a_helper_whose_player_left_the_room_says_nothing(self):
        a, b, wa, wb = self.in_a_room()
        self.assertEqual(self.do(wa, op="leave")[0], 200)
        self.advance(1.0)
        self.assertFalse(self.kept(a))
        a.shutdown()
        self.assertFalse(self.kept(a))
        n, wn = self.again(a)
        self.assertEqual((self.get(wn)["news"], n.rooms.screen._room_head()[-1]), (None, 0))

    def test_a_helper_started_long_after_says_nothing(self):
        a, b, wa, wb = self.in_a_room()
        self.advance(sb.ROOM_KEEP_S + 5, dt=5.0)        # the file is kept current while the room lasts
        with open(a.known.file) as f:
            self.assertGreater(json.load(f)["room"]["t"], self.wall() - 10)
        self.all.remove(a)                               # the helper stops; nothing starts it for a long time
        self.advance(sb.RESTART_SAY_S + 5, dt=5.0)
        self.all.append(a)
        n, wn = self.again(a)
        self.assertEqual((self.get(wn)["news"], n.rooms.screen._room_head()[-1]), (None, 0))


if __name__ == "__main__":
    unittest.main()
