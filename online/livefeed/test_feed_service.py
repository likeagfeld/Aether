#!/usr/bin/env python3
"""Tests of aether_feed.py: python -m unittest test_feed_service (standard library only, loopback only)."""
import http.client
import json
import os
import shutil
import stat
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import aether_feed as F

KEY_A, KEY_B, KEY_C = "a" * 32, "b" * 32, "c" * 32
BOMB, HEAT = "20eb4ddd", "5ad43fb7"         # game numbers as a helper prints them
GAMES = {BOMB: ("saturn-bomberman", "Saturn Bomberman"), "SATURN BOMBERMAN": ("saturn-bomberman", "Saturn Bomberman"),
         HEAT: ("winter-heat", "Winter Heat"), "WINTER HEAT": ("winter-heat", "Winter Heat")}


def body(**kw):
    d = {"v": 1, "key": KEY_A, "state": "lobby"}
    d.update(kw)
    return json.dumps({k: v for k, v in d.items() if v is not None}).encode()


def in_room(**kw):
    d = dict(state="room", room="0000beef", seats=4, taken=2)
    d.update(kw)
    return body(**d)


class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


def board(**kw):
    c = Clock()
    return F.Board(GAMES, clock=c, wall=lambda: 1798000000.0 + c.t, **kw), c


def send(b, raw, source="198.51.100.7"):
    return b.report(source, F.parse_report(raw))


class Validation(unittest.TestCase):
    def refused(self, raw, status=400):
        with self.assertRaises(F.Refused) as cm:
            F.parse_report(raw)
        self.assertEqual(cm.exception.status, status)

    def test_a_lobby_report_is_read(self):
        rep = F.parse_report(body(name="FOX 1"))
        self.assertEqual((rep["name"], rep["state"], rep["room"]), ("FOX 1", "lobby", None))

    def test_a_room_report_is_read(self):
        rep = F.parse_report(in_room(name="FOX", game="5AD43FB7", title="WINTER HEAT", host=True))
        self.assertEqual((rep["room"], rep["seats"], rep["taken"], rep["host"], rep["private"], rep["game"],
                          rep["title"]), ("0000beef", 4, 2, True, False, HEAT, "WINTER HEAT"))

    def test_no_name_or_an_empty_one_is_a_nameless_report(self):
        self.assertIsNone(F.parse_report(body())["name"])
        self.assertIsNone(F.parse_report(body(name=""))["name"])

    def test_names_follow_the_lobbys_rule(self):
        for bad in ("fox", "FOX<b>", "A" * 13, " FOX", "FOX ", "F\u00d6X", "FOX\n", 7, ["FOX"], True):
            self.refused(body(name=bad))
        for good in ("A", "A" * 12, "MR. X!?", "A_B-C 9"):
            self.assertEqual(F.parse_report(body(name=good))["name"], good)

    def test_the_key_is_32_small_hex_digits(self):
        for bad in ("", "a" * 31, "a" * 33, "A" * 32, "g" * 32, 5, None):
            self.refused(json.dumps({"v": 1, "key": bad, "state": "lobby"}).encode())
        self.refused(b'{"v":1,"state":"lobby"}')

    def test_only_the_known_states(self):
        for bad in ("", "Lobby", "idle", 1, None):
            self.refused(json.dumps({"v": 1, "key": KEY_A, "state": bad}).encode())

    def test_the_version_must_be_the_number_1(self):
        for bad in (2, "1", True, 1.0, None):
            self.refused(json.dumps({"key": KEY_A, "state": "lobby", "v": bad}).encode())

    def test_unknown_and_repeated_fields_are_refused(self):
        self.refused(body(address="203.0.113.9"))
        self.refused(body(id="x"))
        self.refused(b'{"v":1,"key":"' + KEY_A.encode() + b'","state":"lobby","state":"gone"}')

    def test_not_json_not_an_object_not_utf8(self):
        for raw in (b"", b"hello", b"[1]", b'"x"', b"\xff\xfe{}", b"{" * 400):
            self.refused(raw)

    def test_a_long_report_is_refused_as_too_long(self):
        self.refused(b" " * (F.MAX_BODY + 1), 413)
        F.parse_report(body() + b" " * (F.MAX_BODY - len(body())))      # exactly the limit is read

    def test_room_fields_only_in_a_room(self):
        for extra in (dict(room="0000beef"), dict(seats=4), dict(game=HEAT), dict(title="WINTER HEAT"), dict(host=True),
                      dict(private=False), dict(taken=1)):
            self.refused(body(**extra))
            self.refused(body(state="gone", **extra))

    def test_a_room_needs_its_number_and_size(self):
        self.refused(in_room(room=None))
        self.refused(in_room(seats=None))
        self.refused(in_room(taken=None))
        for bad in ("beef", "0000BEEF", "0000beef0", 48879):
            self.refused(in_room(room=bad))

    def test_seat_counts_are_whole_and_in_range(self):
        for seats, taken in ((0, 0), (F.SEATS_MAX + 1, 1), (4, 5), (4, -1), (4.0, 2), ("4", 2), (True, 1), (4, True)):
            self.refused(in_room(seats=seats, taken=taken))
        F.parse_report(in_room(seats=F.SEATS_MAX, taken=F.SEATS_MAX))

    def test_flags_are_true_or_false_only(self):
        for bad in (1, 0, "true", None.__class__):
            if bad is None.__class__:
                continue
            self.refused(in_room(host=bad))
            self.refused(in_room(private=bad))

    def test_a_game_is_its_number_as_8_hex_digits(self):
        for bad in ("", "WINTER HEAT", "5ad43fb", "5ad43fb7a", "5ad43fbg", 0x5AD43FB7, ["X"]):
            self.refused(in_room(game=bad))

    def test_a_game_title_is_short_plain_text(self):
        for bad in ("", "A" * 25, "CAF\u00c9", "A\tB", "A\nB", 5, ["X"]):
            self.refused(in_room(title=bad))

    def test_a_private_rooms_game_is_read_like_any_rooms(self):
        rep = F.parse_report(in_room(private=True, game=HEAT, title="WINTER HEAT"))
        self.assertEqual((rep["private"], rep["game"], rep["title"]), (True, HEAT, "WINTER HEAT"))


class Sources(unittest.TestCase):
    def test_one_word_per_sender(self):
        self.assertEqual(F.norm_source(" 198.51.100.7 "), "198.51.100.7")
        self.assertEqual(F.norm_source("::ffff:198.51.100.7"), "198.51.100.7")
        self.assertEqual(F.norm_source("2001:db8:1:2:aaaa::1"), F.norm_source("2001:db8:1:2:bbbb::2"))
        self.assertNotEqual(F.norm_source("2001:db8:1:2::1"), F.norm_source("2001:db8:1:3::1"))
        self.assertEqual(F.norm_source("not an address"), "?")
        self.assertEqual(F.norm_source("198.51.100.7, 203.0.113.1"), "?")


class TheBoard(unittest.TestCase):
    def test_a_player_in_the_lobby_is_listed(self):
        b, _ = board()
        self.assertEqual(send(b, body(name="FOX")), 204)
        s = b.snapshot()
        self.assertEqual(s["online_count"], 1)
        self.assertEqual(s["users"], [{"username": "FOX", "online": True, "status": "lobby", "current_game": None,
                                       "current_game_display": None, "room": None, "host": False, "last_seen_s": 0}])
        self.assertEqual(s["rooms"], [])

    def test_the_file_has_what_the_page_checks(self):
        b, _ = board()
        s = b.snapshot()
        self.assertEqual(s["version"], 1)
        self.assertEqual(s["generated"], "2026-12-23T04:43:20Z")      # 1798001000, by datetime
        self.assertEqual((s["source"]["online"], s["source"]["error"]), (True, None))
        self.assertEqual((s["users"], s["rooms"], s["online_count"], s["playing_count"], s["room_count"]),
                         ([], [], 0, 0, 0))
        self.assertEqual([g["id"] for g in s["games"]], ["saturn-bomberman", "winter-heat"])

    def test_a_quiet_player_leaves_after_the_expiry(self):
        b, c = board()
        send(b, body(name="FOX"))
        c.t += F.EXPIRY_S
        self.assertEqual(b.snapshot()["online_count"], 1)
        self.assertEqual(b.snapshot()["users"][0]["last_seen_s"], 90)
        c.t += 0.5
        s = b.snapshot()
        self.assertEqual((s["online_count"], s["users"]), (0, []))
        self.assertEqual((b.entries, b.names), ({}, {}))

    def test_a_new_report_keeps_a_player_and_replaces_the_old_one(self):
        b, c = board()
        send(b, body(name="FOX"))
        c.t += 60
        send(b, in_room(name="FOX", game=HEAT))
        c.t += 60
        s = b.snapshot()
        self.assertEqual(len(s["users"]), 1)
        self.assertEqual((s["users"][0]["status"], s["users"][0]["current_game_display"]), ("room", "Winter Heat"))

    def test_gone_removes_the_player_at_once_and_only_with_its_key(self):
        b, _ = board()
        send(b, body(name="FOX"))
        self.assertEqual(send(b, body(key=KEY_B, state="gone", name="FOX")), 204)
        self.assertEqual(b.snapshot()["online_count"], 1)
        self.assertEqual(send(b, body(state="gone")), 204)
        self.assertEqual(b.snapshot()["online_count"], 0)
        self.assertEqual(b.names, {})

    def test_a_live_name_cannot_be_taken_by_another_key(self):
        b, c = board()
        send(b, in_room(name="FOX", game=HEAT))
        send(b, body(key=KEY_B, name="FOX"), source="203.0.113.5")
        s = b.snapshot()
        self.assertEqual(s["online_count"], 2)                      # counted ...
        self.assertEqual([(u["username"], u["status"]) for u in s["users"]], [("FOX", "room")])   # ... not named
        c.t += 80
        send(b, body(key=KEY_B, name="FOX"), source="203.0.113.5")
        c.t += 20                                                   # the first FOX's helper went quiet
        send(b, body(key=KEY_B, name="FOX"), source="203.0.113.5")
        s = b.snapshot()
        self.assertEqual([(u["username"], u["status"]) for u in s["users"]], [("FOX", "lobby")])

    def test_a_player_who_changes_name_frees_the_old_one(self):
        b, _ = board()
        send(b, body(name="FOX"))
        send(b, body(name="WOLF"))
        send(b, body(key=KEY_B, name="FOX"))
        self.assertEqual(sorted(u["username"] for u in b.snapshot()["users"]), ["FOX", "WOLF"])

    def test_a_nameless_player_is_counted_and_not_listed(self):
        b, _ = board()
        send(b, body())
        s = b.snapshot()
        self.assertEqual((s["online_count"], s["users"]), (1, []))

    def test_a_blocked_word_hides_the_name(self):
        b, _ = board(blocked=["bad"])
        send(b, body(name="XBADX"))
        s = b.snapshot()
        self.assertEqual((s["online_count"], s["users"]), (1, []))

    def test_a_public_room_is_put_together_from_its_members(self):
        b, _ = board()
        send(b, in_room(name="FOX", host=True, game=BOMB, seats=10, taken=3))
        send(b, in_room(key=KEY_B, name="OWL", seats=10, taken=3), source="203.0.113.5")
        send(b, in_room(key=KEY_C, seats=10, taken=3), source="203.0.113.6")
        s = b.snapshot()
        self.assertEqual(s["room_count"], 1)
        r = s["rooms"][0]
        self.assertEqual((r["game"], r["game_display"], r["host"], r["private"], r["playing"], r["seats"], r["taken"],
                          r["members"], r["players"], r["hidden_members"]),
                         ("saturn-bomberman", "Saturn Bomberman", "FOX", False, False, 10, 3, 3, ["FOX", "OWL"], 1))
        self.assertEqual({u["room"] for u in s["users"]}, {r["id"]})
        self.assertNotIn("0000beef", json.dumps(s))                  # the lobby's own room number is not published
        g = {g["id"]: g for g in s["games"]}["saturn-bomberman"]
        self.assertEqual((g["players_now"], g["rooms_now"], g["last_played"]), (3, 1, None))
        self.assertEqual({u["current_game_display"] for u in s["users"]}, {"Saturn Bomberman"})   # the room's game

    def test_two_rooms_on_one_game_stay_two(self):
        b, _ = board()
        send(b, in_room(name="FOX", game=HEAT))
        send(b, in_room(key=KEY_B, name="OWL", game=HEAT, room="0000cafe"))
        self.assertEqual(len(b.snapshot()["rooms"]), 2)

    def test_playing_is_counted_and_stamps_the_game(self):
        b, _ = board()
        send(b, in_room(name="FOX", state="playing", game=HEAT, host=True))
        send(b, in_room(key=KEY_B, name="OWL", state="watching", game=HEAT))
        s = b.snapshot()
        self.assertEqual((s["playing_count"], s["rooms"][0]["playing"]), (1, True))
        self.assertEqual([u["status"] for u in s["users"]], ["playing", "watching"])
        g = {g["id"]: g for g in s["games"]}["winter-heat"]
        self.assertEqual((g["players_now"], g["last_played"]), (2, s["generated"]))

    def test_a_private_room_is_a_room_marked_private_with_its_game(self):
        b, _ = board()
        send(b, in_room(name="FOX", state="playing", private=True, host=True, game=HEAT))
        send(b, in_room(key=KEY_B, name="OWL", state="playing", game=HEAT))     # a member that did not say private
        send(b, in_room(key=KEY_C, name="KITE", room="0000cafe", game=BOMB))    # a public room beside it
        s = b.snapshot()
        priv = [r for r in s["rooms"] if r["private"]]
        self.assertEqual(len(priv), 1)
        r = priv[0]
        self.assertEqual((r["game"], r["game_display"], r["host"], r["playing"], r["seats"], r["taken"], r["members"],
                          r["players"], r["hidden_members"]),
                         ("winter-heat", "Winter Heat", "FOX", True, 4, 2, 2, ["FOX", "OWL"], 0))
        self.assertEqual(sorted(r) , sorted(next(x for x in s["rooms"] if not x["private"])))    # the same fields
        self.assertEqual((s["room_count"], s["playing_count"]), (2, 2))
        for u in s["users"][:1] + s["users"][2:]:       # FOX and OWL (KITE sorts between them)
            self.assertEqual((u["status"], u["current_game"], u["current_game_display"], u["room"]),
                             ("playing", "winter-heat", "Winter Heat", r["id"]))
        self.assertEqual([u["host"] for u in s["users"]], [True, False, False])
        g = {g["id"]: g for g in s["games"]}["winter-heat"]
        self.assertEqual((g["players_now"], g["rooms_now"]), (2, 1))
        self.assertNotIn("0000beef", json.dumps(s))                  # nothing a stranger could join with

    def test_a_game_that_is_not_in_the_games_list_is_never_shown(self):
        b, _ = board()
        send(b, in_room(name="FOX", game="0badf00d", title="VISIT EXAMPLE DOT COM"))
        s = b.snapshot()
        self.assertNotIn("EXAMPLE", json.dumps(s).upper())
        self.assertNotIn("0badf00d", json.dumps(s))
        self.assertEqual((s["rooms"][0]["game"], s["rooms"][0]["game_display"]), (None, "Unlisted game"))
        self.assertEqual((s["users"][0]["current_game"], s["users"][0]["current_game_display"]), (None, "Unlisted game"))

    def test_a_room_with_no_game_says_so(self):
        b, _ = board()
        send(b, in_room(name="FOX"))
        s = b.snapshot()
        self.assertEqual((s["rooms"][0]["game"], s["rooms"][0]["game_display"]), (None, "No game yet"))
        self.assertEqual((s["users"][0]["current_game"], s["users"][0]["current_game_display"]), (None, "No game yet"))

    def test_an_unknown_number_with_a_known_title_is_that_game(self):
        b, _ = board()
        send(b, in_room(name="FOX", game="06aac79e", title="Winter  heat"))     # another build of the disc
        self.assertEqual(b.snapshot()["rooms"][0]["game"], "winter-heat")

    def test_nothing_of_the_sender_is_in_the_file(self):
        b, _ = board()
        send(b, in_room(name="FOX", game=HEAT), source="198.51.100.7")
        text = json.dumps(b.snapshot())
        for secret in ("198.51.100.7", KEY_A, "0000beef"):
            self.assertNotIn(secret, text)
        self.assertNotIn("198.51.100.7", repr(b.entries) + repr(b.sources))    # nor kept in memory as it came


class Limits(unittest.TestCase):
    def test_one_address_holds_only_so_many_players(self):
        b, _ = board(per_source=3)
        for i in range(3):
            self.assertEqual(send(b, body(key="%032x" % i, name="P%d" % i)), 204)
        self.assertEqual(send(b, body(key="%032x" % 9, name="P9")), 429)
        self.assertEqual(send(b, body(key="%032x" % 1, name="P1")), 204)         # one it already holds: fine
        self.assertEqual(send(b, body(key="%032x" % 9, name="P9"), source="203.0.113.5"), 204)
        self.assertEqual(b.snapshot()["online_count"], 4)

    def test_one_address_sends_only_so_fast(self):
        b, c = board(rate=0.5, burst=4)
        self.assertEqual([send(b, body(name="FOX")) for _ in range(6)], [204] * 4 + [429] * 2)
        self.assertEqual(send(b, body(key=KEY_B, name="OWL"), source="203.0.113.5"), 204)    # others are not held up
        c.t += 2.0
        self.assertEqual([send(b, body(name="FOX")) for _ in range(2)], [204, 429])

    def test_the_board_is_full_at_its_cap(self):
        b, _ = board(max_players=2)
        self.assertEqual(send(b, body(name="A"), source="203.0.113.1"), 204)
        self.assertEqual(send(b, body(key=KEY_B, name="B"), source="203.0.113.2"), 204)
        self.assertEqual(send(b, body(key=KEY_C, name="C"), source="203.0.113.3"), 503)
        self.assertEqual(send(b, body(name="A"), source="203.0.113.1"), 204)

    def test_the_addresses_remembered_are_capped_and_forgotten(self):
        b, c = board(max_sources=2)
        self.assertEqual(send(b, body(name="A"), source="203.0.113.1"), 204)
        self.assertEqual(send(b, body(key=KEY_B, name="B"), source="203.0.113.2"), 204)
        self.assertEqual(send(b, body(key=KEY_C, name="C"), source="203.0.113.3"), 429)
        c.t += F.SOURCE_KEEP_S + 1
        self.assertEqual(send(b, body(key=KEY_C, name="C"), source="203.0.113.3"), 204)
        self.assertEqual(len(b.sources), 1)


class Games(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)

    def write(self, doc):
        p = os.path.join(self.dir, "games.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(doc, f)
        return p

    def test_the_public_games_list_is_read(self):
        g = F.load_games(self.write({"format": 1, "games": [
            {"title": "SEGA RALLY CHAMP. PLUS", "display_name": "Sega Rally Championship Plus (Aether)"},
            {"title": "WINTER HEAT", "display_name": "Winter Heat (Aether)", "aether_ready": True,
             "match_id": "5AD43FB7"}, {"title": 5}, "x", {"title": "ODD", "display_name": "Odd", "match_id": "xyz"},
            {"title": "NOT OUT YET", "display_name": "Not Out Yet (Aether)", "aether_ready": False,
             "match_id": "0BADF00D"}]}))
        self.assertEqual(g, {"SEGA RALLY CHAMP. PLUS": ("sega-rally-championship-plus", "Sega Rally Championship Plus"),
                             "WINTER HEAT": ("winter-heat", "Winter Heat"), HEAT: ("winter-heat", "Winter Heat"),
                             "ODD": ("odd", "Odd")})

    def test_a_plain_map_is_read(self):
        self.assertEqual(F.load_games(self.write({"winter  heat": "Winter Heat", "06AAC79E": "Winter Heat"})),
                         {"WINTER HEAT": ("winter-heat", "Winter Heat"), "06aac79e": ("winter-heat", "Winter Heat")})

    def test_the_id_is_the_pages_own(self):
        self.assertEqual(F.slug("Virtual-On"), "virtual-on")
        self.assertEqual(F.slug("  WarCraft II: Tides! "), "warcraft-ii-tides")


class Writing(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.path = os.path.join(self.dir, "now.json")

    def test_the_file_is_replaced_whole_and_no_part_file_stays(self):
        F.write_atomic(self.path, b'{"a":1}\n')
        first = os.stat(self.path)
        F.write_atomic(self.path, b'{"a":2}\n')
        with open(self.path, "rb") as f:
            self.assertEqual(f.read(), b'{"a":2}\n')
        self.assertEqual(os.listdir(self.dir), ["now.json"])
        if os.name == "posix":
            self.assertNotEqual(os.stat(self.path).st_ino, first.st_ino)     # a new file renamed in, not a rewrite
            self.assertEqual(stat.S_IMODE(os.stat(self.path).st_mode), 0o644)

    def test_a_failed_write_leaves_the_old_file(self):
        F.write_atomic(self.path, b"old\n")
        real = os.replace

        def fail(a, b):
            raise OSError("no")
        os.replace = fail
        try:
            with self.assertRaises(OSError):
                F.write_atomic(self.path, b"new\n")
        finally:
            os.replace = real
        with open(self.path, "rb") as f:
            self.assertEqual(f.read(), b"old\n")
        self.assertEqual(os.listdir(self.dir), ["now.json"])

    def test_a_reader_never_sees_the_file_while_it_is_written(self):
        F.write_atomic(self.path, b"old\n")
        seen = []
        real = os.replace

        def look(a, b):
            with open(self.path, "rb") as f:
                seen.append(f.read())
            real(a, b)
        os.replace = look
        try:
            F.write_atomic(self.path, b"new" * 1000)
        finally:
            os.replace = real
        self.assertEqual(seen, [b"old\n"])           # until the rename, the whole old file

    def test_written_on_change_not_too_often_and_kept_fresh(self):
        b, c = board()
        w = F.Writer(b, self.path, clock=c)
        self.assertTrue(w.tick())                                   # first: an empty board is a file too
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["online_count"], 0)
        send(b, body(name="FOX"))
        c.t += F.WRITE_MIN_S - 0.5
        self.assertFalse(w.tick())                                  # too soon
        c.t += 0.5
        self.assertTrue(w.tick())
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["users"][0]["username"], "FOX")
        c.t += F.WRITE_MAX_S - 0.5
        self.assertFalse(w.tick())                                  # nothing changed
        c.t += 0.5
        self.assertTrue(w.tick())                                   # "generated" is renewed

    def test_an_expiry_is_written_without_a_new_report(self):
        b, c = board()
        w = F.Writer(b, self.path, clock=c)
        send(b, body(name="FOX"))
        w.tick()
        b.dirty = False
        w.last = c.t + F.EXPIRY_S - 1                               # as if written just before the expiry
        c.t += F.EXPIRY_S + 2
        self.assertTrue(w.tick())
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["online_count"], 0)


class OverHttp(unittest.TestCase):
    def setUp(self):
        self.board, _ = board(per_source=2)
        self.srv = F.make_server(self.board)
        self.port = self.srv.server_address[1]
        self.stop = False
        self.t = threading.Thread(target=self.serve, daemon=True)
        self.t.start()

    def serve(self):
        self.srv.timeout = 0.05
        while not self.stop:
            self.srv.handle_request()

    def tearDown(self):
        self.stop = True
        self.t.join(5)
        self.srv.server_close()

    def ask(self, method, path, data=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            c.request(method, path, body=data, headers=headers or {})
            r = c.getresponse()
            return r.status, r.read()
        finally:
            c.close()

    def test_a_report_is_taken_and_the_answer_is_empty(self):
        self.assertEqual(self.ask("POST", "/aether/report", body(name="FOX"), {"X-Real-IP": "198.51.100.7"}), (204, b""))
        self.assertEqual(self.board.snapshot()["users"][0]["username"], "FOX")

    def test_bad_reports_get_their_status(self):
        self.assertEqual(self.ask("POST", "/aether/report", b"{}")[0], 400)
        self.assertEqual(self.ask("POST", "/aether/report", b"x" * (F.MAX_BODY + 1))[0], 413)
        self.assertEqual(self.ask("POST", "/elsewhere", body())[0], 404)
        self.assertEqual(self.ask("GET", "/aether/report")[0], 404)
        self.assertEqual(self.ask("PUT", "/aether/report", body())[0], 501)
        self.assertEqual(self.board.snapshot()["online_count"], 0)

    def test_the_limit_follows_the_header_the_web_server_sets(self):
        h = {"X-Real-IP": "198.51.100.7"}
        self.assertEqual(self.ask("POST", "/aether/report", body(key=KEY_A), h)[0], 204)
        self.assertEqual(self.ask("POST", "/aether/report", body(key=KEY_B), h)[0], 204)
        self.assertEqual(self.ask("POST", "/aether/report", body(key=KEY_C), h)[0], 429)
        self.assertEqual(self.ask("POST", "/aether/report", body(key=KEY_C), {"X-Real-IP": "203.0.113.5"})[0], 204)

    def test_a_refusal_sent_before_the_body_was_read_always_arrives(self):
        # closing with the body unread could reset the connection before the sender read the answer
        for _ in range(150):
            self.assertEqual(self.ask("POST", "/aether/report", b"x" * (F.MAX_BODY + 1))[0], 413)
            self.assertEqual(self.ask("POST", "/elsewhere", body())[0], 404)
            self.assertEqual(self.ask("PUT", "/aether/report", body())[0], 501)

    def test_a_length_over_the_limit_is_refused_before_the_body_is_read(self):
        import socket
        s = socket.create_connection(("127.0.0.1", self.port), timeout=2)     # under the 5 s request timeout
        try:
            s.sendall(b"POST /aether/report HTTP/1.0\r\nContent-Length: 10000000\r\n\r\n")  # and no body
            self.assertTrue(s.recv(100).startswith(b"HTTP/1.0 413"))
        finally:
            s.close()

    def test_the_health_path_answers(self):
        self.assertEqual(self.ask("GET", "/aether/feed-health"), (200, b"ok\n"))

    def test_only_a_loopback_address(self):
        for host in ("0.0.0.0", "198.51.100.7"):
            with self.assertRaises(ValueError):
                F.make_server(self.board, host=host)


if __name__ == "__main__":
    unittest.main()
