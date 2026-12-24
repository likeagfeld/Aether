#!/usr/bin/env python3
"""aether_feed.py -- the "who is playing" board of Aether Online.

Each player's helper reports its own player; this service keeps the last report of each one in memory for
EXPIRY_S seconds and writes one public JSON file (now.json) that a web server hands out as a static file.

  python3 aether_feed.py --out /run/aether-feed/now.json --games games.json [--port 8791]

It listens on a loopback address only: a web server in front (nginx) takes the reports over HTTPS and passes
them on with the sender's address in X-Real-IP. Nothing is kept on disk but now.json, and that file holds no
address, no key and no report of a player who has been quiet for EXPIRY_S.

A report (POST, a JSON object of at most MAX_BODY bytes; unknown fields are refused):
  v        1
  key      32 hex digits the helper makes at random each time it starts (never shown, never stored on disk)
  state    "lobby", "room", "playing", "watching" or "gone" (leaving: the entry is dropped at once)
  name     the player's lobby name (the lobby's own rule: A-Z 0-9 space . ! ? _ -, 1 to 12); absent or "":
           the player is counted and not named
  and, in a room ("room", "playing", "watching"):
  room     8 hex digits, the room's own random number (used only to put players of one room together)
  seats    1 to SEATS_MAX          taken    0 to seats
  host     true/false (absent: false)       private  true/false (absent: false)
  game     the game's number as 8 hex digits (absent when none is picked yet)
  title    the game's title as the helper has it (optional: used only when the number is not in the games list)
A private room is published like any room, marked "private": true. Nothing that lets a stranger join is taken or
published: the room number is shown only as our own hash, and a private room is joined by invite inside the lobby.

Answers: 204 taken; 400 not a valid report; 404 another path; 411/413 no length / too long; 429 too many
reports or players from one address; 503 the board is full.

Python 3.6+, standard library only.
"""
import argparse
import hashlib
import http.server
import ipaddress
import json
import os
import re
import signal
import socket
import sys
import time

FEED_VERSION = 1
REPORT_VERSION = 1
EXPIRY_S = 90.0             # a player whose helper has been quiet this long is off the board
MAX_BODY = 512              # a report's bytes
MAX_PLAYERS = 200           # entries on the board, from all addresses
PER_SOURCE = 8              # entries one address may hold (a house with several Saturns)
RATE_PER_S = 0.5            # reports per second one address may send, after ...
RATE_BURST = 20             # ... this many at once
MAX_SOURCES = 5000          # addresses remembered for the rate limit (each for SOURCE_KEEP_S after its last)
SOURCE_KEEP_S = 120.0
WRITE_MIN_S = 2.0           # now.json is written at most this often ...
WRITE_MAX_S = 10.0          # ... and at least this often, so its "generated" stays fresh with nobody online
MAX_AGE_S = 10              # what readers are told they may cache
REQUEST_TIMEOUT_S = 5.0
DRAIN_MAX = 65536           # after an answer, up to this much unread request is read and dropped, for ...
DRAIN_S = 0.5               # ... at most this long, before the connection is closed
SEATS_MAX = 16
LOG_S = 300.0               # a line of counts this often (no names, no addresses)

NAME_RE = re.compile(r"[A-Z0-9 .!?_-]{1,12}")       # the helper's own rule for a lobby name
KEY_RE = re.compile(r"[0-9a-f]{32}")
ROOM_RE = re.compile(r"[0-9a-f]{8}")
TITLE_RE = re.compile(r"[ -~]{1,24}")               # printable ASCII, the helper's title length
STATES = ("lobby", "room", "playing", "watching", "gone")
IN_ROOM = ("room", "playing", "watching")
GAME_RE = re.compile(r"[0-9a-fA-F]{8}")
FIELDS = frozenset(("v", "key", "state", "name", "room", "seats", "taken", "host", "private", "game", "title"))
ROOM_FIELDS = ("room", "seats", "taken", "host", "private", "game", "title")
NO_GAME, UNLISTED = "No game yet", "Unlisted game"


class Refused(Exception):
    def __init__(self, status, why):
        Exception.__init__(self, why)
        self.status, self.why = status, why


# ---- the games: the helper's title -> the title people read ----

def slug(title):
    """The same id the page makes from a title."""
    return re.sub(r"[^a-z0-9]+", "-", str(title).lower()).strip("-")


def norm_title(title):
    return " ".join(str(title).upper().split())


def load_games(path):
    """{game number (8 small hex digits) or helper title: (id, display)} from the public games list
    ({"games": [{"match_id", "title", "display_name"}]}) or from a plain {"NUMBER OR HELPER TITLE": "Display title"}
    object. A game that is not in it is never shown by name, and a game the list marks as not ready is left out."""
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    out = {}
    if isinstance(doc, dict) and isinstance(doc.get("games"), list):
        ready = [g for g in doc["games"] if isinstance(g, dict) and g.get("aether_ready") is not False]
        pairs = [(g.get("title"), g.get("display_name") or g.get("title")) for g in ready]
        pairs += [(g["match_id"], g.get("display_name") or g.get("title")) for g in ready
                  if isinstance(g.get("match_id"), str) and GAME_RE.fullmatch(g["match_id"])]   # else not a number
    elif isinstance(doc, dict):
        pairs = list(doc.items())
    else:
        raise ValueError("games file: not an object")
    for title, display in pairs:
        if not isinstance(title, str) or not isinstance(display, str):
            continue
        display = re.sub(r"\s*\(Aether\)\s*$", "", display).strip()
        if title.strip() and display and slug(display):
            key = title.strip().lower() if GAME_RE.fullmatch(title.strip()) else norm_title(title)
            out[key] = (slug(display), display)
    return out


# ---- a report ----

def _no_repeats(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            raise ValueError("a field twice")
        d[k] = v
    return d


def _flag(d, k):
    v = d.get(k, False)
    if v is not True and v is not False:
        raise Refused(400, k)
    return v


def _whole(d, k, lo, hi):
    v = d.get(k)
    if type(v) is not int or not lo <= v <= hi:
        raise Refused(400, k)
    return v


def parse_report(raw):
    """The report in raw (bytes), checked field by field; Refused says why not."""
    if len(raw) > MAX_BODY:
        raise Refused(413, "too long")
    try:
        d = json.loads(raw.decode("utf-8"), object_pairs_hook=_no_repeats)
    except (ValueError, RecursionError):
        raise Refused(400, "not JSON")
    if type(d) is not dict:
        raise Refused(400, "not an object")
    if not FIELDS.issuperset(d):
        raise Refused(400, "unknown field")
    if type(d.get("v")) is not int or d["v"] != REPORT_VERSION:
        raise Refused(400, "v")
    key, state, name = d.get("key"), d.get("state"), d.get("name", "")
    if not isinstance(key, str) or not KEY_RE.fullmatch(key):
        raise Refused(400, "key")
    if not isinstance(state, str) or state not in STATES:
        raise Refused(400, "state")
    if not isinstance(name, str) or (name and (not NAME_RE.fullmatch(name) or name != name.strip())):
        raise Refused(400, "name")
    rep = {"key": key, "state": state, "name": name or None, "room": None, "seats": None, "taken": None,
           "host": False, "private": False, "game": None, "title": None}
    if state not in IN_ROOM:
        if any(k in d for k in ROOM_FIELDS):
            raise Refused(400, "room fields outside a room")
        return rep
    room = d.get("room")
    if not isinstance(room, str) or not ROOM_RE.fullmatch(room):
        raise Refused(400, "room")
    rep["room"] = room
    rep["seats"] = _whole(d, "seats", 1, SEATS_MAX)
    rep["taken"] = _whole(d, "taken", 0, rep["seats"])
    rep["host"], rep["private"] = _flag(d, "host"), _flag(d, "private")
    game, title = d.get("game"), d.get("title")
    if game is not None and (not isinstance(game, str) or not GAME_RE.fullmatch(game)):
        raise Refused(400, "game")
    if title is not None and (not isinstance(title, str) or not TITLE_RE.fullmatch(title)):
        raise Refused(400, "title")
    rep["game"], rep["title"] = (game.lower() if game else None), title
    return rep


def norm_source(text):
    """One word per sender for the limits: an IPv4 address, or an IPv6 address's /64."""
    try:
        ip = ipaddress.ip_address(str(text).strip())
    except ValueError:
        return "?"
    if ip.version == 6:
        if ip.ipv4_mapped is not None:
            return str(ip.ipv4_mapped)
        return str(ipaddress.ip_network((int(ip) >> 64 << 64, 64)).network_address) + "/64"
    return str(ip)


# ---- the board ----

class Board:
    def __init__(self, games=None, clock=time.monotonic, wall=time.time, expiry=EXPIRY_S, max_players=MAX_PLAYERS,
                 per_source=PER_SOURCE, rate=RATE_PER_S, burst=RATE_BURST, max_sources=MAX_SOURCES, blocked=()):
        self.games = games or {}
        self.clock, self.wall = clock, wall
        self.expiry, self.max_players, self.per_source = expiry, max_players, per_source
        self.rate, self.burst, self.max_sources = rate, burst, max_sources
        self.blocked = tuple(b.upper() for b in blocked if b.strip())
        self.salt = os.urandom(16)      # keys, addresses and room numbers are held only as hashes with it
        self.entries = {}               # hash of a key -> its last report
        self.names = {}                 # a name -> the key that holds it while that entry lives
        self.sources = {}               # hash of an address -> [tokens, when]
        self.last_played = {}           # game id -> when a report last said "playing" (no player in it)
        self.dirty = True
        self.stats = {}

    def _h(self, kind, text):
        return hashlib.sha256(self.salt + kind + text.encode("utf-8")).hexdigest()[:24]

    def _count(self, what):
        self.stats[what] = self.stats.get(what, 0) + 1

    def _allow(self, src, now):
        b = self.sources.get(src)
        if b is None:
            if len(self.sources) >= self.max_sources:
                return False
            b = self.sources[src] = [float(self.burst), now]
        b[0] = min(float(self.burst), b[0] + (now - b[1]) * self.rate)
        b[1] = now
        if b[0] < 1.0:
            return False
        b[0] -= 1.0
        return True

    def _drop(self, kh):
        e = self.entries.pop(kh, None)
        if e is not None:
            if e["name"] and self.names.get(e["name"]) == kh:
                del self.names[e["name"]]
            self.dirty = True
        return e

    def expire(self):
        now = self.clock()
        for kh in [k for k, e in self.entries.items() if now - e["seen"] > self.expiry]:
            self._drop(kh)
        for s in [s for s, b in self.sources.items() if now - b[1] > SOURCE_KEEP_S]:
            del self.sources[s]

    def report(self, source, rep):
        """Take one checked report from source (an address as text). Returns the HTTP status."""
        now = self.clock()
        self.expire()
        src = self._h(b"s", norm_source(source))
        if not self._allow(src, now):
            self._count("429 rate")
            return 429
        kh = self._h(b"k", rep["key"])
        if rep["state"] == "gone":
            self._drop(kh)
            self._count("gone")
            return 204
        old = self.entries.get(kh)
        if old is None:
            if len(self.entries) >= self.max_players:
                self._count("503 full")
                return 503
            if sum(1 for e in self.entries.values() if e["src"] == src) >= self.per_source:
                self._count("429 players")
                return 429
        name = rep["name"]
        if name and any(b in name for b in self.blocked):
            name = None
        if name and self.names.get(name, kh) != kh:
            name = None                 # that name is on the board from another helper: counted, not named
        if old is not None and old["name"] and old["name"] != name and self.names.get(old["name"]) == kh:
            del self.names[old["name"]]
        if name:
            self.names[name] = kh
        game = (self.games.get(rep["game"]) if rep["game"] else None) or \
            (self.games.get(norm_title(rep["title"])) if rep["title"] else None)
        self.entries[kh] = {"name": name, "state": rep["state"], "seen": now, "src": src,
                            "room": self._h(b"r", rep["room"])[:8] if rep["room"] else None,
                            "seats": rep["seats"], "taken": rep["taken"], "host": rep["host"],
                            "private": rep["private"], "game": game,
                            "unlisted": game is None and bool(rep["game"] or rep["title"])}
        if game and rep["state"] == "playing":
            self.last_played[game[0]] = self.wall()
        self.dirty = True
        self._count("taken")
        return 204

    def snapshot(self):
        """The public file's content (a dict). Holds no key, no address and no room number of the lobby's."""
        self.expire()
        now = self.clock()
        live = sorted(self.entries.values(), key=lambda e: (e["name"] is None, e["name"] or "", e["seen"]))
        by_room = {}
        for e in live:
            if e["room"]:
                by_room.setdefault(e["room"], []).append(e)
        rooms, room_game = [], {}
        for rid in sorted(by_room):
            ms = by_room[rid]
            head = sorted(ms, key=lambda e: (not e["host"], -e["seen"]))[0]     # the host's word, else the newest
            members = max(len(ms), head["taken"])
            game = head["game"] or next((e["game"] for e in ms if e["game"]), None)
            if game is None:            # shown by words only: a title that is not in the list is never passed on
                game = (None, UNLISTED if any(e["unlisted"] for e in ms) else NO_GAME)
            room_game[rid] = game       # every member is shown with the room's game
            names = [e["name"] for e in sorted(ms, key=lambda e: not e["host"]) if e["name"]]
            rooms.append({"id": rid, "game": game[0], "game_display": game[1],
                          "host": next((e["name"] for e in ms if e["host"] and e["name"]), None),
                          "private": any(e["private"] for e in ms),      # if any member says so
                          "playing": any(e["state"] == "playing" for e in ms),
                          "seats": head["seats"], "taken": head["taken"], "members": members,
                          "players": names, "hidden_members": members - len(names)})
        rooms.sort(key=lambda r: (r["private"], r["playing"], r["game_display"], r["id"]))
        users = []
        for e in live:
            if not e["name"]:
                continue
            shown = e["room"] is not None
            game = room_game.get(e["room"]) if shown else None
            users.append({"username": e["name"], "online": True, "status": e["state"],
                          "current_game": game[0] if game else None,
                          "current_game_display": game[1] if game else None,
                          "room": e["room"] if shown else None, "host": bool(e["host"] and shown),
                          "last_seen_s": int(now - e["seen"])})
        games = []
        for gid, display in sorted(set(self.games.values()), key=lambda g: g[1].lower()):
            t = self.last_played.get(gid)
            games.append({"id": gid, "display": display,
                          "players_now": sum(1 for e in live if (room_game.get(e["room"]) or (None,))[0] == gid),
                          "rooms_now": sum(1 for r in rooms if r["game"] == gid),
                          "last_played": _iso(t) if t else None})
        return {"version": FEED_VERSION, "generated": _iso(self.wall()), "max_age_s": MAX_AGE_S,
                "source": {"online": True, "error": None, "reporting_helpers": len(live)},
                "online_count": len(live), "playing_count": sum(1 for e in live if e["state"] == "playing"),
                "room_count": len(rooms), "users": users, "rooms": rooms, "games": games}


def _iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def write_atomic(path, data):
    """Readers see the old file or the new one, never a part of one: written beside it, then renamed over it."""
    tmp = os.path.join(os.path.dirname(path) or ".", "." + os.path.basename(path) + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        try:
            os.chmod(tmp, 0o644)        # whatever the umask: the web server must be able to read it
        except OSError:
            pass
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


class Writer:
    def __init__(self, board, path, clock=time.monotonic):
        self.board, self.path, self.clock = board, path, clock
        self.last = None

    def tick(self):
        """Write when something changed (at most every WRITE_MIN_S) and at least every WRITE_MAX_S. True: written."""
        now = self.clock()
        self.board.expire()
        age = None if self.last is None else now - self.last
        if age is not None and age < WRITE_MAX_S and not (self.board.dirty and age >= WRITE_MIN_S):
            return False
        data = json.dumps(self.board.snapshot(), separators=(",", ":")).encode("utf-8") + b"\n"
        write_atomic(self.path, data)
        self.board.dirty = False
        self.last = now
        return True


# ---- the loopback listener ----

class Handler(http.server.BaseHTTPRequestHandler):
    timeout = REQUEST_TIMEOUT_S
    server_version = "aether-feed"
    sys_version = ""
    protocol_version = "HTTP/1.0"

    def log_message(self, *a):          # no request line, so no address, ever reaches a log
        pass

    def finish(self):
        """Close gently. A refusal goes out before the body is read, and a close on unread bytes resets the
        connection: the sender could lose the answer (seen in the tests). So: say we are done, then read and drop
        what is still coming, within DRAIN_MAX and DRAIN_S."""
        try:
            self.wfile.flush()
            self.connection.shutdown(socket.SHUT_WR)
            self.connection.settimeout(DRAIN_S)
            left = DRAIN_MAX
            while left > 0:
                got = self.connection.recv(min(4096, left))
                if not got:
                    break
                left -= len(got)
        except OSError:
            pass
        http.server.BaseHTTPRequestHandler.finish(self)

    def _answer(self, status, body=b""):
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if body and self.command != "HEAD":
            self.wfile.write(body)

    def do_GET(self):
        if self.path == self.server.health_path:
            return self._answer(200, b"ok\n")
        self._answer(404)

    def do_POST(self):
        board = self.server.board
        if self.path != self.server.report_path:
            return self._answer(404)
        try:
            n = int(self.headers.get("Content-Length", ""))
        except ValueError:
            board._count("411")
            return self._answer(411)
        if n < 0 or n > MAX_BODY:
            board._count("413")
            return self._answer(413)
        raw = self.rfile.read(n)
        if len(raw) != n:
            return self._answer(400)
        try:
            rep = parse_report(raw)
        except Refused as e:
            board._count("%d %s" % (e.status, e.why))
            return self._answer(e.status)
        # the web server in front sets this header itself; without it every sender shares one allowance
        source = self.headers.get("X-Real-IP") or self.client_address[0]
        self._answer(board.report(source, rep))


def make_server(board, host="127.0.0.1", port=0, report_path="/aether/report", health_path="/aether/feed-health"):
    if not ipaddress.ip_address(host).is_loopback:
        raise ValueError("this service listens on a loopback address only (a web server stands in front)")
    srv = http.server.HTTPServer((host, port), Handler)
    srv.board, srv.report_path, srv.health_path = board, report_path, health_path
    srv.timeout = 1.0
    return srv


def main(argv=None):
    ap = argparse.ArgumentParser(description="Aether Online's who-is-playing board")
    ap.add_argument("--out", required=True, help="the public file, e.g. /run/aether-feed/now.json")
    ap.add_argument("--games", help="the games list (games.json): helper titles and the titles shown")
    ap.add_argument("--blocked", help="a text file, one word a line: a name holding one is counted, not shown")
    ap.add_argument("--bind", default="127.0.0.1", help="a loopback address")
    ap.add_argument("--port", type=int, default=8791)
    ap.add_argument("--path", default="/aether/report", help="the path reports are posted to")
    a = ap.parse_args(argv)
    games = load_games(a.games) if a.games else {}
    blocked = ()
    if a.blocked:
        with open(a.blocked, encoding="utf-8") as f:
            blocked = [ln.strip() for ln in f if ln.strip() and not ln.startswith("#")]
    board = Board(games, blocked=blocked)
    writer = Writer(board, a.out)
    srv = make_server(board, a.bind, a.port, a.path)
    stop = []
    signal.signal(signal.SIGTERM, lambda *_: stop.append(1))
    print("aether-feed: %d games known, reports on http://%s:%d%s, writing %s" %
          (len(set(games.values())), a.bind, srv.server_address[1], a.path, a.out), flush=True)
    writer.tick()
    next_log = time.monotonic() + LOG_S
    try:
        while not stop:
            srv.handle_request()
            try:
                writer.tick()
            except OSError as e:
                board._count("write failed: %s" % type(e).__name__)
            if time.monotonic() >= next_log:
                next_log = time.monotonic() + LOG_S
                print("aether-feed: %d on the board; since the last line: %s" %
                      (len(board.entries), json.dumps(board.stats, sort_keys=True)), flush=True)
                board.stats = {}
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
