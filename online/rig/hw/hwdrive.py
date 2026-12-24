#!/usr/bin/env python3
"""The hardware session's driver: one copy beside each player's helper, for an unattended run on two real Saturns.

It talks only to its own helper, on the same machine: the companion page's state and actions (room, game, start, end)
and the helper's remote pad (`sbhelper.py ctl`, a helper started with --debug-remote). A game's "mode" (adaptive, or
edge for Per player) is set by the host through the page before the start; the same game listed twice with the two
modes runs them back to back (a guest takes a game's table and times from its first entry in the plan: give both
entries the same). The mode a session really ran in is read from the helpers' logs (hwread.py). The helper is not changed. The
two drivers never talk to each other: each reads the room its helper shows. Whoever hosts the room runs the plan's
games; the other follows. When the host has run them all it leaves the room, the other becomes its host and runs them
again, so every game is started by each console as host and as guest.

One start: the host picks the game and starts it; both consoles load the disc; each driver plays its own seat's
presses from the game's table at their runs; the guest leaves (the helper's `ctl menu`, our player's leave); the host
plays on, then ends the game for everyone (the page's "End game"); both wait for their console at the menu again.

Rules it keeps:
- No Start once play has begun. A table says where play begins (play_from); a table with a Start at or past it is
  refused when it is loaded, and the driver refuses to send one again at the moment of sending. The leave is never a
  press of the table: it is `ctl menu`, which the helper takes as our player's leave and never passes to the game.
- It stops without a press: at its time limit, at its stop file, after too many failures in a row, at a failed gate,
  or when its helper stops answering, it sends nothing more, to the helper or to the game.
- Its own verdict is not the result. It writes what it did and saw (JSON lines); desyncs and digests are read from
  the two helpers' logs (hwread.py).

  python3 hwdrive.py --plan PLAN.json --page http://ADDR:7926 --sock .../sbhelper_ctl.sock --out results.jsonl
Python 3.7+, standard library only."""

import argparse
import collections
import json
import os
import re
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

BUTTONS = collections.OrderedDict((("B", 0x0001), ("C", 0x0002), ("A", 0x0004), ("START", 0x0008), ("UP", 0x0010),
                                   ("DOWN", 0x0020), ("LEFT", 0x0040), ("RIGHT", 0x0080), ("L", 0x0800),
                                   ("Z", 0x1000), ("Y", 0x2000), ("X", 0x4000), ("R", 0x8000)))
START = BUTTONS["START"]
LEAVE = 0x000F                  # A+B+C+Start: our player's leave, never a table's press
LATE_RUNS = 8                   # a press is sent up to this many runs before its first run: the helper applies a
                                # press from its own run at once, and a tick is 15 runs at 60 a second, so a press
                                # lands within about 8 runs of its row, early or late
START_GAP = 45                  # a table's START ends this many runs before play begins, at the least
START_SLIP = 20                 # a START is sent only when it would end this many runs before play, by the run number
MIN_HOLD = 20           # runs a press that must land is held (a table file's rows are checked for it)
NEVER_RUNS = 60         # a game that stands still below this run never began
ONCE_HOLD = 12          # a single press that is not START: sent from 8 runs early, it spans the driver's look
TWICE_RUNS = 60         # or the same buttons come again within this many runs
IN_GAME_S = 0.5         # a press goes out only this soon after the helper said "in a game"
                                # the driver has: that number is up to a tick old (15 runs at 60 a second) when the
                                # helper applies the press from its own run
FIRST_RUN = 30                  # no press before this run: the driver learns of a game's first runs by asking
                                # (4 times a second), so an earlier press could not be sent on time
DEFAULTS = {"play_s": 90.0, "after_guest_s": 20.0, "guest_leaves": True, "starts": 1, "stop_on_fail": False,
            "table": None, "title": None, "mode": None, "look_s": 30.0, "active": None, "members": 2,
            "peer_watches": False, "fixed_n": None}
# look_s: a game whose table says play_from is held in play this long past it, for a look at the TVs
# peer_watches: the host takes our other console out of its seat before this start (the page's "Watch"), so it
# only watches the game; before the next start without it the host seats it again in seat 2
# fixed_n: the host asks the page for Fixed N ("method") once the game runs: past the table's play_from, or past run
# FIXED_RUN without a table. Only with mode "adaptive": the helper takes it only while its host-bundled game plays
FIXED_RUN = 120
FIXED_MIN, FIXED_MAX = 2, 30    # the helper's LS_DELAY_MIN and LIVE_FIXED_MAX (a v2 hook's queue of 32, less 2)
MODES = ("adaptive", "fixed", "breaks", "edge")     # the room's input delay modes, as the page names them; edge is
                                                    # "Per player"
LIMITS = {"total_s": 4 * 3600.0, "join_s": 300.0, "start_s": 240.0, "return_s": 240.0, "fails_in_row": 3,
          "helper_s": 60.0, "still_s": 30.0, "absent_s": 1200.0, "members_s": 600.0}     # still_s: a running game whose run number stands still this long
GAME_KEYS = set(DEFAULTS) | {"id"}
PLAN_KEYS = {"peer", "first_host", "defaults", "limits", "games", "passes", "stop_file", "tables", "peer_games"}
# peer_games: the OTHER console's list, as its plan has it: a guest takes a start's times, table and leave from it
# (a game is in one console's list only); without it a guest uses the defaults and "tables"

Row = collections.namedtuple("Row", "run buttons bits fields")


def parse_buttons(text):
    """'A+RIGHT' (or 0x0084) -> the pad word; ValueError for a button the helper does not know."""
    text = str(text).strip().upper()
    if re.fullmatch(r"0X[0-9A-F]{1,4}", text):
        return int(text, 16)
    bits = 0
    for name in text.split("+"):
        if name not in BUTTONS:
            raise ValueError("unknown button %r (buttons: %s)" % (name, " ".join(BUTTONS)))
        bits |= BUTTONS[name]
    return bits


class Table:
    """One game's presses: per seat, rows of (first run, buttons, runs held), in order, never overlapping.
    play_from: the run play begins at; no row may hold Start at or past it. end: the run after the last press."""

    def __init__(self, seats, play_from=None, name="", play_bits=0, launch_s=None, join=None):
        self.seats, self.play_from, self.name = seats, play_from, name
        self.join = join        # (seat, run): the one START with which an idle seat joins a running game, or None
        self.play_bits, self.launch_s = play_bits, launch_s     # the buttons a row in play may hold; the load's window
        self.end = max([r.run + r.fields for rows in seats.values() for r in rows] or [0])

    @classmethod
    def from_dict(cls, d, name="", strict=False):
        if not isinstance(d, dict) or not isinstance(d.get("seats"), dict):
            raise ValueError("%s: a table is {\"play_from\": RUN, \"seats\": {\"1\": [[RUN, BUTTONS, FIELDS], ...]}}" % name)
        extra = set(d) - {"play_from", "seats", "note", "game", "play_buttons", "launch_s", "join"}
        if extra:
            raise ValueError("%s: unknown key %s" % (name, ", ".join(sorted(extra))))
        play_from = d.get("play_from")
        if play_from is not None and (not isinstance(play_from, int) or play_from < 0):
            raise ValueError("%s: play_from is a run number" % name)
        play_bits = 0
        for b in d.get("play_buttons") or ():
            play_bits |= parse_buttons(b)
        if play_bits & START:
            raise ValueError("%s: play_buttons: START is never a button of play" % name)
        window = d.get("launch_s")
        if window is not None and not (isinstance(window, list) and len(window) == 2 and all(
                isinstance(x, (int, float)) for x in window) and 0 <= window[0] < window[1]):
            raise ValueError("%s: launch_s is [LEAST, MOST] seconds from the room's start to the first step" % name)
        join = d.get("join")        # {"seat": N, "run": R}: only for a game where that START was shown to join
        if join is not None:
            if not (isinstance(join, dict) and set(join) == {"seat", "run"} and isinstance(join["run"], int) and
                    isinstance(join["seat"], int) and 2 <= join["seat"] <= 12):
                raise ValueError("%s: join is {\"seat\": 2 or more, \"run\": RUN}, one of it" % name)
            if play_from is None or join["run"] < play_from:
                raise ValueError("%s: join: a START before play begins is an ordinary row" % name)
            join = (join["seat"], join["run"])
        seats = {}
        for key, rows in d["seats"].items():
            if not re.fullmatch(r"[1-9]|1[0-2]", str(key)):
                raise ValueError("%s: seat %r: seats are 1 to 12" % (name, key))
            out, free = [], 0
            for row in rows:
                if not isinstance(row, (list, tuple)) or len(row) != 3:
                    raise ValueError("%s: seat %s: a row is [RUN, BUTTONS, FIELDS], not %r" % (name, key, row))
                run, buttons, fields = row
                if not isinstance(run, int) or isinstance(run, bool) or run < 0:
                    raise ValueError("%s: seat %s: run %r is not a run number" % (name, key, run))
                if not isinstance(fields, int) or not 1 <= fields <= 255:
                    raise ValueError("%s: seat %s run %d: fields is 1 to 255, not %r" % (name, key, run, fields))
                bits = parse_buttons(buttons)
                if bits & LEAVE == LEAVE:
                    raise ValueError("%s: seat %s run %d: A+B+C+Start is the leave, never a table's press" % (
                        name, key, run))
                if run < FIRST_RUN:
                    raise ValueError("%s: seat %s run %d: the first press is at run %d or later" % (
                        name, key, run, FIRST_RUN))
                if run < free:
                    raise ValueError("%s: seat %s run %d: rows overlap or are out of order" % (name, key, run))
                if bits & START:
                    if play_from is None:
                        raise ValueError("%s: seat %s run %d: a table with START must say play_from" % (name, key, run))
                    if run + fields + START_GAP > play_from:
                        raise ValueError("%s: seat %s run %d: START held to run %d: it must end %d runs before play "
                                         "begins (run %d)" % (name, key, run, run + fields - 1, START_GAP, play_from))
                if play_from is not None and run + fields > play_from and bits & ~play_bits:
                    raise ValueError("%s: seat %s run %d: %s is held in play (from run %d): only the table's "
                                     "play_buttons may be" % (name, key, run, str(buttons).strip().upper(), play_from))
                free = run + fields
                out.append(Row(run, str(buttons).strip().upper(), bits, fields))
            if join and int(key) == join[0]:        # the join: its own row, START held MIN_HOLD runs, once
                if any(r.run < join[1] + MIN_HOLD and join[1] < r.run + r.fields for r in out):
                    raise ValueError("%s: seat %s: the join at run %d runs into another row" % (name, key, join[1]))
                out = sorted(out + [Row(join[1], "START", START, MIN_HOLD)])
            for i, r in enumerate(out if strict else ()):
                # the driver looks every 15 runs or so and a short row can be over before it looks: a press that
                # must land is held MIN_HOLD runs, or the table has it again close by (as a mashed button has)
                near = [o for j, o in enumerate(out) if j != i and o.bits == r.bits and
                        abs(o.run - r.run) <= TWICE_RUNS]
                least = MIN_HOLD if r.bits & START else ONCE_HOLD
                in_play = play_from is not None and r.run >= play_from and not r.bits & START
                if r.fields < least and (r.bits & START or not near) and not in_play:    # play needs no single press
                    raise ValueError("%s: seat %s run %d: %s is held %d runs: a press that must land is held %d or "
                                     "more%s" % (name, key, r.run, r.buttons, r.fields, least, "" if r.bits & START
                                                 else ", or is in the table again within %d runs" % TWICE_RUNS))
            seats[int(key)] = out
        if join and join[0] not in seats:
            raise ValueError("%s: join: seat %d has no rows in the table" % (name, join[0]))
        return cls(seats, play_from, name, play_bits, tuple(window) if window else None, join)

    @classmethod
    def load(cls, path):
        with open(path) as f:
            return cls.from_dict(json.load(f), os.path.basename(path), strict=True)


class Feeder:
    """A table's rows for one seat, in one session: which to send at this run."""

    def __init__(self, table, seat):
        self.table = table
        self.seat = seat
        self.rows = list(table.seats.get(seat, ())) if table is not None else []
        self.next = 0

    def is_join(self, row):
        j = self.table.join
        return bool(j) and j[0] == self.seat and row.run == j[1] and row.bits == START

    def due(self, runs):
        """(send, missed, refused) for a console at run `runs`."""
        send, missed, refused = [], [], []
        while self.next < len(self.rows) and self.rows[self.next].run <= runs + LATE_RUNS:
            row = self.rows[self.next]
            self.next += 1
            play = self.table.play_from
            if row.bits & LEAVE == LEAVE:
                refused.append((row, "the leave combo at run %d" % row.run))
            elif self.is_join(row):             # the one START that joins a running game: sent in play
                (missed if row.run + row.fields <= runs else send).append(row)
            elif row.bits & START and (play is None or max(runs, row.run + row.fields - 1) >= play):
                refused.append((row, "START at run %d: play began at run %s" % (row.run, play)))
            elif row.bits & START and max(runs, row.run) + row.fields + START_SLIP > play:
                refused.append((row, "START at run %d: at run %d it could end within %d runs of play (run %d)" % (
                    row.run, runs, START_SLIP, play)))
            elif row.run + row.fields <= runs:
                missed.append(row)
            else:
                send.append(row)
        return send, missed, refused


def check_plan(plan, tables):
    """ValueError for a plan the driver will not run. Returns the plan with its defaults and limits filled in."""
    if not isinstance(plan, dict):
        raise ValueError("a plan is a JSON object")
    extra = set(plan) - PLAN_KEYS
    if extra:
        raise ValueError("plan: unknown key %s" % ", ".join(sorted(extra)))
    if not plan.get("peer") or not isinstance(plan["peer"], str):
        raise ValueError("plan: peer is the other console's player name")
    lim = dict(LIMITS)
    given = plan.get("limits") or {}
    if set(given) - set(LIMITS) or any(not isinstance(v, (int, float)) or v <= 0 for v in given.values()):
        raise ValueError("plan: limits are positive numbers among %s" % ", ".join(sorted(LIMITS)))
    lim.update(given)
    if lim["total_s"] < lim["start_s"]:
        raise ValueError("plan: limits: total_s is shorter than one start (start_s)")
    dflt = dict(DEFAULTS)
    if set(plan.get("defaults") or {}) - set(DEFAULTS):
        raise ValueError("plan: defaults: unknown key %s" % ", ".join(sorted(set(plan["defaults"]) - set(DEFAULTS))))
    dflt.update(plan.get("defaults") or {})
    games = plan.get("games")
    if not isinstance(games, list) or not games:
        raise ValueError("plan: games is a list with a game in it")
    peer_games = plan.get("peer_games") or []
    if not isinstance(peer_games, list):
        raise ValueError("plan: peer_games is the other console's list of games")
    out, n_own = [], len(games)
    for g in games + peer_games:
        if not isinstance(g, dict) or set(g) - GAME_KEYS:
            raise ValueError("plan: game %r: unknown key %s" % (g, ", ".join(sorted(set(g) - GAME_KEYS))
                                                              if isinstance(g, dict) else "?"))
        if not re.fullmatch(r"[0-9A-Fa-f]{8}", str(g.get("id", ""))):
            raise ValueError("plan: game %r: id is the disc's 8-digit match id" % (g,))
        e = dict(dflt)
        e.update(g)
        e["id"] = e["id"].lower()
        e["title"] = e["title"] or e["id"].upper()
        for k in ("play_s", "after_guest_s", "look_s"):
            if not isinstance(e[k], (int, float)) or e[k] < (1 if k == "play_s" else 0):
                raise ValueError("plan: game %s: %s is seconds" % (e["title"], k))
        if not isinstance(e["starts"], int) or not 1 <= e["starts"] <= 50:
            raise ValueError("plan: game %s: starts is 1 to 50" % e["title"])
        if e["mode"] is not None and e["mode"] not in MODES:
            raise ValueError("plan: game %s: mode is one of %s" % (e["title"], ", ".join(MODES)))
        if not isinstance(e["members"], int) or isinstance(e["members"], bool) or not 2 <= e["members"] <= 8:
            raise ValueError("plan: game %s: members is how many are seated before the start, 2 to 8" % e["title"])
        if not isinstance(e["peer_watches"], bool):
            raise ValueError("plan: game %s: peer_watches is true or false" % e["title"])
        if e["peer_watches"] and e["members"] != 2:
            raise ValueError("plan: game %s: a watched start is between our two consoles only (members 2)" % e["title"])
        n = e["fixed_n"]
        if n is not None:
            if isinstance(n, bool) or not isinstance(n, int) or not FIXED_MIN <= n <= FIXED_MAX:
                raise ValueError("plan: game %s: fixed_n is a delay of %d to %d" % (e["title"], FIXED_MIN, FIXED_MAX))
            if e["mode"] == "edge":
                raise ValueError("plan: game %s: fixed_n is not for Per player (every helper decides its own seat's "
                                 "delay there)" % e["title"])
            if e["mode"] != "adaptive":
                raise ValueError("plan: game %s: fixed_n goes with mode adaptive (the game starts in it, then the "
                                 "host asks for Fixed N)" % e["title"])
        if e["active"] not in (None, "on", "off"):
            raise ValueError("plan: game %s: active (the host's turn-taking) is on or off" % e["title"])
        if e["table"] is not None and e["table"] not in tables:
            raise ValueError("plan: game %s: no table %r" % (e["title"], e["table"]))
        out.append(e)
    out, theirs = out[:n_own], out[n_own:]
    both = sorted(set(e["id"] for e in out) & set(e["id"] for e in theirs))
    if both:
        raise ValueError("plan: a game is in games and in peer_games (one console hosts all of a game's starts): %s"
                         % ", ".join(x.upper() for x in both))
    by_game = plan.get("tables") or {}      # {match id: table} for the games the OTHER console hosts
    if not isinstance(by_game, dict) or any(not re.fullmatch(r"[0-9A-Fa-f]{8}", str(k)) or v not in tables
                                            for k, v in by_game.items()):
        raise ValueError("plan: tables is {MATCH ID: a table's name}, each a table that is there")
    by_game = dict((k.lower(), v) for k, v in by_game.items())
    passes = plan.get("passes", 2)
    if passes not in (1, 2):
        raise ValueError("plan: passes is 1 (the first host only) or 2")
    return dict(peer=plan["peer"], first_host=bool(plan.get("first_host")), limits=lim, games=out, passes=passes,
                stop_file=plan.get("stop_file"), defaults=dflt, by_game=by_game, peer_games=theirs)


def where_of(status):
    """Where our Saturn is, from `ctl status`: none (no call), menu, loading, disc (a disc's own screens), game."""
    for line in status.splitlines():
        if line.startswith("where: "):
            w = line[7:]
            if w.startswith("menu") or "already at the menu" in w:
                return "menu"
            if w.startswith("game "):
                return "game"
            if w.startswith("loading"):
                return "loading"
            if w.startswith("disc "):
                return "disc"
            return "none"
    return "unknown"


def runs_of(answer):
    m = re.search(r"runs (\d+)-(\d+)", answer or "")
    return (int(m.group(1)), int(m.group(2))) if m else None


class RealHelper:
    """Our helper: its companion page (http://ADDR:PORT) and its ctl socket."""

    def __init__(self, page, sock, timeout=5.0):
        self.page, self.sock, self.timeout = page.rstrip("/"), sock, timeout

    def state(self):
        with urllib.request.urlopen(self.page + "/api/state", timeout=self.timeout) as r:
            return json.loads(r.read().decode("utf-8"))["state"]

    def do(self, req):
        q = urllib.request.Request(self.page + "/api/do", data=json.dumps(req).encode(), method="POST",
                                   headers={"Content-Type": "application/json", "X-Switchboard": "1"})
        try:
            with urllib.request.urlopen(q, timeout=self.timeout) as r:
                return r.status, json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            try:
                return e.code, json.loads(e.read().decode("utf-8"))
            except ValueError:
                return e.code, {"ok": False, "error": "HTTP %d" % e.code}

    def ctl(self, words):
        s = socket.socket(socket.AF_UNIX)
        s.settimeout(20.0)
        try:
            s.connect(self.sock)
            s.sendall((" ".join(words) + "\n").encode())
            out = bytearray()
            while True:
                got = s.recv(4096)
                if not got:
                    break
                out += got
        finally:
            s.close()
        return out.decode("utf-8", "replace").rstrip("\n")


class Driver:
    """The state machine; tick() often (4 times a second). record(dict) takes every event."""

    def __init__(self, helper, plan, record, clock=time.monotonic, wall=time.time, tables=None):
        self.h, self.record_fn, self.clock, self.wall = helper, record, clock, wall
        self.tables = tables or {}
        self.plan = check_plan(plan, self.tables)
        self.lim = self.plan["limits"]
        self.t0 = clock()
        self.phase, self.phase_t = "lobby", self.t0
        self.hosted = False             # our pass as the host is over
        self.host_i, self.start_n = 0, 1
        self.fails = 0
        self.cur = None                 # the start under way: its record
        self.feed = None
        self.helper_bad = None
        self.trace = None               # trace(dict): each look at a running game, its run and the time (one clock)
        self.seen_peer_room = False
        self.st = None
        self.note("begin", peer=self.plan["peer"], first_host=self.plan["first_host"],
                  games=[g["title"] for g in self.plan["games"]], passes=self.plan["passes"])

    # -- plumbing --

    def note(self, ev, **kw):
        rec = dict(ev=ev, t=round(self.wall(), 3), phase=getattr(self, "phase", None))
        rec.update(kw)
        self.record_fn(rec)

    def to(self, phase):
        self.phase, self.phase_t = phase, self.clock()

    def waited(self):
        return self.clock() - self.phase_t

    def stop(self, why):
        self.to("stopped")
        self.note("stopped", why=why)

    def do(self, op, **kw):
        req = dict(op=op)
        req.update(kw)
        status, reply = self.h.do(req)
        ok = status == 200 and bool(reply.get("ok"))
        self.note("do", op=op, args=kw, ok=ok, error=None if ok else reply.get("error", "HTTP %s" % status))
        return ok, reply

    def where(self):
        try:
            return where_of(self.h.ctl(["status"]))
        except (OSError, ValueError):
            return "unknown"

    def game(self):
        return self.plan["games"][self.host_i]

    def entry_for(self, gid, nth=0):
        """Our plan's entry for a game we are a guest in; a game listed more than once: the entry of its nth start
        (the last, past the end), as the host goes through the same list, each entry once for each of its starts.
        The guest counts the starts it sees: a start the host fails before it begins is not seen, and moves the
        later starts of that game one entry back (keep a game's entries alike in what the guest presses)."""
        same = [g for g in self.plan["games"] if g["id"] == (gid or "").lower()] or \
            [g for g in self.plan.get("peer_games", ()) if g["id"] == (gid or "").lower()]
        same = [g for g in same for _ in range(g.get("starts") or 1)]
        if same:
            return same[min(nth, len(same) - 1)]
        e = dict(self.plan.get("defaults") or DEFAULTS)     # a game only the other console hosts: this plan's
        e.update(id=(gid or "").lower(), title=(gid or "?").upper())    # defaults, as the two plans share them
        e["table"] = (self.plan.get("by_game") or {}).get(e["id"], e.get("table"))
        return e

    # -- the loop --

    def tick(self):
        if self.phase in ("done", "stopped"):
            return
        now = self.clock()
        if now - self.t0 >= self.lim["total_s"]:
            return self.stop("time limit: %.0f s" % self.lim["total_s"])
        sf = self.plan["stop_file"]
        if sf and os.path.exists(sf):
            return self.stop("stop file %s" % sf)
        try:
            self.st = self.h.state()
            self.helper_bad = None
        except (OSError, ValueError, KeyError) as e:
            if self.helper_bad is None:
                self.helper_bad = now
                self.note("helper_silent", error=str(e))
            if now - self.helper_bad >= self.lim["helper_s"]:
                self.stop("the helper has not answered for %.0f s" % (now - self.helper_bad))
            return
        getattr(self, "p_" + self.phase)(self.st)

    def health(self, st):
        h = st.get("health")
        return h if h and h.get("kind") == "lockstep" and h.get("started") else None

    def peer_seat(self, room):
        for s in room.get("seats", ()):
            if s.get("name") == self.plan["peer"]:
                return s
        return None

    def peer_member(self, room):
        """Our other console in the room: its seat, or its line among the watchers (which has no "seat")."""
        s = self.peer_seat(room)
        if s is not None:
            return s
        for w in room.get("watching", ()):
            if w.get("name") == self.plan["peer"]:
                return w
        return None

    def place_peer(self, g, room, who):
        """The peer where this start wants it: out of its seat for a watched start, in seat 2 otherwise. True when it
        is there; False after an action or a failed start (the next tick looks again)."""
        seated = who.get("seat") is not None
        if seated != bool(g["peer_watches"]):
            self.place_n = 0
            return True
        self.place_n = getattr(self, "place_n", 0) + 1
        ok, reply = (False, {"error": "the room still shows it %s" % ("seated" if seated else "watching")}) \
            if self.place_n > 3 else self.do("seat", player=who.get("id"), seat=None if g["peer_watches"] else 2)
        if not ok:
            self.place_n = 0
            self.begin("host", g)
            c = self.result("%s could not be %s: %s" % (self.plan["peer"], "moved out of its seat to watch" if
                                                        g["peer_watches"] else "seated again in seat 2",
                                                        reply.get("error")))
            c["retry"] = False
            self.after_host_start(c)
        return False

    def p_lobby(self, st):
        room = st.get("room")
        if room is None:
            theirs = [r for r in st.get("rooms", ()) if r.get("host", {}).get("name") == self.plan["peer"]]
            if theirs:
                self.seen_peer_room = True
            may_host = not self.hosted and (self.plan["first_host"] or
                                            (self.seen_peer_room and not theirs and self.waited() >= 20))
            if theirs and (self.hosted or not self.plan["first_host"]):
                if theirs[0].get("can_join") and self.waited() >= 2 and self.where() == "menu":
                    self.do("join", room=theirs[0]["id"])       # only with our own Saturn on the line, at its menu
                    self.to("lobby")
            elif may_host and self.where() == "menu":
                self.do("create")
                self.to("lobby")
            elif self.hosted and self.plan["first_host"] and self.plan["passes"] == 1:
                self.finish()
            elif self.hosted and self.waited() >= self.lim["join_s"]:
                self.finish()
            elif not self.plan["first_host"] and not self.seen_peer_room and self.where() == "none":
                self.to("lobby")                # our own Saturn is not on yet: the wait for a room has not begun
            elif self.waited() >= self.lim["join_s"] and not self.plan["first_host"] and not self.seen_peer_room:
                self.failed_wait("no room of %s's to join in %.0f s" % (self.plan["peer"], self.waited()))
            return
        if room.get("i_host"):
            if self.hosted or (not self.plan["first_host"] and self.plan["passes"] == 1):
                self.do("leave")
                return self.finish()
            return self.to("host_wait")
        if room.get("host", {}).get("name") != self.plan["peer"]:
            self.do("leave")                    # somebody else's room: not ours to test in
            return self.to("lobby")
        self.seen_peer_room = True
        self.to("guest_wait")

    def finish(self):
        self.to("done")
        self.note("done")

    def failed_wait(self, why):
        self.fails += 1
        self.note("wait_failed", why=why, fails=self.fails)
        if self.fails >= self.lim["fails_in_row"]:
            return self.stop("%d failures in a row; the last: %s" % (self.fails, why))
        self.to("lobby")

    # -- as the host --

    def begin(self, role, g, **kw):
        self.cur = dict(ev="start", role=role, game=g["id"], title=g["title"], start=self.start_n if role == "host"
                        else None, ok=None, why=None, sid=None, seat=None, runs=0, launch_s=None, return_s=None,
                        presses=0, t_start=round(self.wall(), 3), mode=g.get("mode"), mode_ran=None, play_run=None)
        self.cur.update(kw)
        self.feed = None

    def result(self, why=None):
        c, self.cur = self.cur, None
        c["ok"], c["why"] = why is None, why
        c["t"] = round(self.wall(), 3)
        c["phase"] = self.phase
        self.record_fn(c)
        if why is None:
            self.fails = 0
        else:
            self.fails += 1
        return c

    def after_host_start(self, c):
        g = self.game()
        if not c["ok"] and g["stop_on_fail"]:
            return self.stop("gate: %s failed start %d: %s" % (g["title"], c["start"], c["why"]))
        if self.fails >= self.lim["fails_in_row"]:
            return self.stop("%d failures in a row; the last: %s" % (self.fails, c["why"]))
        if self.start_n < g["starts"] and c.get("retry", True):
            self.start_n += 1
        else:
            self.host_i, self.start_n = self.host_i + 1, 1
        if self.host_i >= len(self.plan["games"]):
            self.hosted = True
            if getattr(self, "mode_set", None) not in (None, "adaptive"):
                self.do("delay", mode="adaptive")       # the room is not left in another mode for who comes next
                self.mode_set = "adaptive"
            self.do("leave")
            if self.plan["passes"] == 1 or not self.plan["first_host"]:
                return self.finish()
            return self.to("lobby")
        self.to("host_wait")

    def p_host_wait(self, st):
        room = st.get("room")
        if room is None or not room.get("i_host"):
            return self.to("lobby")
        seat = self.peer_member(room)
        ready = seat is not None and seat.get("status") == "In the room" and room.get("phase") == "idle" and \
            not self.health(st) and self.where() == "menu"
        if ready:
            self.absent = False
        if not ready:
            if getattr(self, "absent", False):          # one start was already failed for this absence: now wait
                if self.waited() < self.lim["absent_s"]:
                    return
                self.absent = False
            if self.waited() >= self.lim["join_s"]:
                g = self.game()
                self.begin("host", g)
                c = self.result("%s is not in the room at its menu after %.0f s (%s)" % (
                    self.plan["peer"], self.waited(), seat.get("status") if seat else "no seat"))
                c["retry"] = True
                self.absent = True              # not one failed start every join_s: the next wait is the long one
                self.note("member_absent", who=self.plan["peer"], title=g["title"], wait_s=self.lim["absent_s"],
                          say="%s's Saturn is not in the room at its menu: bring it back online" % self.plan["peer"])
                self.after_host_start(c)
            return
        g = self.game()
        if not self.place_peer(g, room, seat):
            return
        seated = [x for x in room.get("seats", ()) if x.get("name")]
        names = [x.get("name") for x in seated]
        short = None
        if g["members"] > 2:                    # members who are not our two consoles: wait for them, never start short
            there = [x for x in seated if x.get("status") in ("In the room", "Idle")]    # idle: at its menu, pad untouched
            if seat.get("seat") not in (None, 2):
                short = "%s is in seat %s, not seat 2 (the table's second seat)" % (self.plan["peer"], seat.get("seat"))
            elif len(there) < g["members"]:
                short = "%d of %d members in the room" % (len(there), g["members"])
        if short:
            if getattr(self, "members_t", None) is None:
                self.members_t = self.clock()
                self.note("waiting_for_members", title=g["title"], have=names, want=g["members"], why=short)
            if self.clock() - self.members_t < self.lim["members_s"]:
                return
            waited, self.members_t = self.clock() - self.members_t, None
            self.begin("host", g)
            c = self.result("%s after %.0f s (%s)" % (short, waited, ", ".join(names)))
            c["retry"] = False
            self.fails -= 1                     # members who did not come are not a failed start of ours
            return self.after_host_start(c)
        self.members_t = None
        have = [x for x in room.get("games", ()) if x.get("id") == g["id"]]
        if not have or not have[0].get("all"):
            # a member's Saturn may not have said yet which discs it has (it is still starting): that is a wait
            if getattr(self, "discs_t", None) is None:
                self.discs_t = self.clock()
                self.note("waiting_for_discs", title=g["title"], without=have[0].get("without") if have else None)
            if self.clock() - self.discs_t < self.lim["join_s"]:
                return
        waited, self.discs_t = (self.clock() - self.discs_t if getattr(self, "discs_t", None) else 0), None
        self.begin("host", g)
        self.cur["members"] = names
        if g["peer_watches"]:
            self.cur["peer_watched"] = True
        if not have or not have[0].get("all"):
            c = self.result("not every console has this disc after %.0f s (%s)" % (waited, (
                "without it: " + ", ".join(have[0].get("without", ())) if have else "nobody lists %s" % g["id"].upper())))
            c["retry"] = False
            self.fails -= 1                     # a missing disc is the card's state, not a failed start
            return self.after_host_start(c)
        if g["mode"]:                       # always said: the room may have been left in another mode
            ok, reply = self.do("delay", mode=g["mode"])
            self.mode_set = g["mode"] if ok else getattr(self, "mode_set", None)
            if not ok:
                return self.after_host_start(self.result("the room did not take the mode %s: %s" % (
                    g["mode"], reply.get("error"))))
        if g["active"]:                     # the host's turn-taking ("active player"), said before every such start
            try:
                ans = self.h.ctl(["active", g["active"]])
            except (OSError, ValueError) as e:
                ans = "error: %s" % e
            self.note("active", want=g["active"], answer=ans.splitlines()[0] if ans else "")
            if not ans.startswith("ok active player %s" % g["active"]):
                return self.after_host_start(self.result("the helper did not set the active player %s: %s" % (
                    g["active"], ans.splitlines()[0] if ans else "no answer")))
            self.cur["active"] = g["active"]
        if room.get("game") != g["id"]:
            ok, reply = self.do("game", game=g["id"])
            if not ok:
                return self.after_host_start(self.result("the room did not take the game: %s" % reply.get("error")))
        ok, reply = self.do("start")
        if not ok and "too old for Per player" in str(reply.get("error")):
            c = self.result("the room refused the start: %s" % reply.get("error"))
            c["refused"], c["retry"] = True, False      # a helper to update, not a failed start: asked once
            self.fails -= 1
            return self.after_host_start(c)
        if not ok:
            return self.after_host_start(self.result("the room did not start: %s" % reply.get("error")))
        self.cur["t_go"] = self.clock()
        self.to("host_arming")

    def armed(self, st):
        h = self.health(st)
        if not h or not h.get("you") or h["you"].get("runs", 0) < 1:
            return False
        c = self.cur
        c.update(sid=h.get("sid"), seat=h["you"].get("seat"), launch_s=round(self.clock() - c["t_go"], 1))
        c["mode_ran"] = (h.get("method") or {}).get("mode")     # the host's helper says it; a guest's does not
        if c["mode"] and c["mode_ran"] and c["mode"] != c["mode_ran"]:
            c["mode_bad"] = "the plan asked for %s and the game ran %s" % (c["mode"], c["mode_ran"])
        t = self.tables.get(c.get("table_name"))
        if t is not None and t.launch_s and not t.launch_s[0] <= c["launch_s"] <= t.launch_s[1]:
            c["table_skipped"] = "table skipped: timing (the first step came %.1f s after the start; the table is " \
                                 "for %g to %g s)" % (c["launch_s"], t.launch_s[0], t.launch_s[1])
            self.note("table_skipped", title=c["title"], why=c["table_skipped"])
            t = None                            # no press at all for this start: the game is left at idle
        self.feed = Feeder(t, c["seat"]) if t is not None and c["seat"] else None
        c["t_run0"] = self.clock()
        self.note("armed", sid=c["sid"], seat=c["seat"], title=c["title"], launch_s=c["launch_s"],
                  host=h.get("host"), delay=h.get("delay"))
        return True

    def p_host_arming(self, st):
        self.cur["table_name"] = self.game()["table"]
        if self.armed(st):
            return self.to("host_play")
        if (st.get("room") or {}).get("phase") == "waiting" and self.waited() < self.lim["start_s"]:
            self.do("decide", what="wait")      # a shared save is still being sent: the right answer is Wait
            self.cur["waits"] = self.cur.get("waits", 0) + 1
            return
        if self.waited() >= self.lim["start_s"]:
            room = st.get("room") or {}
            self.cur["never_armed"] = "never armed in %.0f s (room %s; not loaded: %s)" % (
                self.waited(), room.get("phase"), ", ".join(room.get("not_loaded", ())) or "nobody named")
            self.do("decide", what="cancel")
            self.do("end")
            self.cur["t_end"] = self.clock()
            self.to("host_return")

    def press(self, st):
        """Our seat's presses that are due. False once the game is no longer running for us."""
        h = self.health(st)
        if not h:
            return False
        runs = h["you"].get("runs", 0)
        c = self.cur
        if runs > c["runs"] or "t_moved" not in c:
            c["t_moved"] = self.clock()
        elif self.clock() - c["t_moved"] >= self.lim["still_s"] and "still" not in c:
            c["still"] = ("the game never began: it stood at run %d for %.0f s (the helper's 'release stalled ... "
                          "waiting on seat' line names the seat)" if runs < NEVER_RUNS else
                          "the game stood still %.0f s at run %d") % (
                              (runs, self.clock() - c["t_moved"]) if runs < NEVER_RUNS else
                              (self.clock() - c["t_moved"], runs))
            self.note("still", run=runs, secs=round(self.clock() - c["t_moved"], 1))
        self.cur["runs"] = max(self.cur["runs"], runs)
        if self.trace is not None:
            self.trace({"k": "run", "t": round(self.wall(), 3), "run": runs, "sid": c["sid"], "d": h.get("delay")})
        if h.get("desyncs"):
            self.cur["desyncs_seen"] = h["desyncs"]
        if self.feed is None:
            return True
        play = self.feed.table.play_from
        if play is not None and c["play_run"] is None and runs >= play:
            c["play_run"], c["t_play"] = runs, self.clock()
            self.note("play", sid=c["sid"], title=c["title"], run=runs, play_from=play)
        send, missed, refused = self.feed.due(runs)
        for row, why in refused:
            self.note("press_refused", run=row.run, buttons=row.buttons, why=why)
        for row in missed:
            self.note("press_missed", run=row.run, buttons=row.buttons, fields=row.fields, at_run=runs)
        for row in send:
            why = self.not_in_game()
            if why:
                self.note("press_refused", run=row.run, buttons=row.buttons, why=why)
                continue
            try:
                ans = self.h.ctl(["pad", row.buttons, str(row.fields)])
            except (OSError, ValueError) as e:
                ans = "error: %s" % e
            got = runs_of(ans)
            self.cur["presses"] += 1 if got else 0
            join = self.feed.is_join(row)
            self.note("press", run=row.run, buttons=row.buttons, fields=row.fields, first=got[0] if got else None,
                      last=got[1] if got else None, answer=ans.splitlines()[0] if ans else "",
                      **({"join": True} if join else {}))
            play = self.feed.table.play_from
            if row.bits & START and not join and got and (play is None or got[1] >= play):
                self.stop("START was held to run %d and play begins at run %s: the helper's answer was %r" % (
                    got[1], play, ans.splitlines()[0]))
                return True
        return True

    def not_in_game(self):
        """Why a press may not go out now, or None. A menu on a test card (DEBUG.INI) takes the helper's remote pad
        as well, so nothing is sent unless the helper says, just before, that our Saturn is in a game; a menu needs
        seconds to come back and say hello, the two questions are IN_GAME_S apart at most."""
        t = time.monotonic()
        w = self.where()
        if w != "game":
            return "our Saturn is not in a game (the helper says: %s)" % w
        if time.monotonic() - t > IN_GAME_S:
            return "our Saturn is not in a game for sure: the helper took over %.1f s to say so" % IN_GAME_S
        return None

    def looking(self, g):
        """True while play is held for the look: look_s seconds from the run that reached the table's play_from."""
        c = self.cur
        return c.get("t_play") is not None and self.clock() - c["t_play"] < g["look_s"]

    def no_play(self):
        """Marks a start whose table says where play begins and whose runs never got there."""
        c = self.cur
        play = self.feed.table.play_from if self.feed is not None else None
        if play is not None and c["play_run"] is None:
            c["no_play"] = "play_from (run %d) was not reached: the game was at run %d" % (play, c["runs"])

    def p_host_play(self, st):
        g, c = self.game(), self.cur
        if not self.press(st):
            c["early"] = "the game ended early at run %d, %.0f s in" % (c["runs"], self.clock() - c["t_run0"])
            c["t_end"] = self.clock()
            return self.to("host_return")
        if self.phase == "stopped":
            return
        self.fix(g)
        total = g["play_s"] + (g["after_guest_s"] if g["guest_leaves"] else 0)
        if (self.clock() - c["t_run0"] >= total and not self.looking(g)) or "still" in c:
            self.no_play()
            ok, reply = self.do("end")
            if not ok:
                c["end_refused"] = "the room did not end the game: %s" % reply.get("error")
            c["t_end"] = self.clock()
            self.to("host_return")

    def fix(self, g):
        """The start's fixed_n, asked of the page once: when play has begun (a table's play_from), or past FIXED_RUN."""
        c, n = self.cur, g["fixed_n"]
        if n is None or "fixed" in c:
            return
        play = self.feed.table.play_from if self.feed is not None else None
        if (c["play_run"] is None) if play is not None else c["runs"] < FIXED_RUN:
            return
        ok, reply = self.do("method", mode="fixed", n=n)
        c["fixed"] = dict(n=n, ok=ok, error=None if ok else reply.get("error", "no reason given"), run=c["runs"],
                          t=round(self.wall(), 3), method=reply.get("method"))
        if ok:
            self.mode_set = "fixed"
        else:
            c["fixed_refused"] = "Fixed %d was refused: %s" % (n, c["fixed"]["error"])

    def unfix(self, c):
        """After a start that was given Fixed N the room says Adaptive again."""
        if (c.get("fixed") or {}).get("ok"):
            ok, _ = self.do("delay", mode="adaptive")
            self.mode_set = "adaptive" if ok else "fixed"

    def p_host_return(self, st):
        c, room = self.cur, st.get("room") or {}
        seat = self.peer_member(room) if room else None
        mine = not self.health(st) and self.where() == "menu"
        theirs = seat is not None and seat.get("status") == "In the room"
        if mine and theirs and room.get("phase") == "idle":
            c["return_s"] = round(self.clock() - c["t_end"], 1)
            why = c.pop("never_armed", None) or c.pop("still", None) or c.pop("early", None) or \
                c.pop("end_refused", None) or c.pop("mode_bad", None) or c.pop("no_play", None) or \
                c.pop("fixed_refused", None)
            self.unfix(c)
            return self.after_host_start(self.result(why))
        if self.waited() >= self.lim["return_s"]:
            late = [] if mine else ["our Saturn"]
            late += [] if theirs else ["%s (%s)" % (self.plan["peer"], seat.get("status") if seat else "no seat")]
            why = c.pop("never_armed", None) or c.pop("still", None) or c.pop("early", None)
            why = (why + "; " if why else "") + "no return in %.0f s: %s" % (
                self.waited(), ", ".join(late) or "the room is %s" % room.get("phase"))
            self.unfix(c)
            self.after_host_start(self.result(why))

    # -- as the guest --

    def p_guest_wait(self, st):
        room = st.get("room")
        if room is None or room.get("i_host") or room.get("host", {}).get("name") != self.plan["peer"]:
            return self.to("lobby")
        h = self.health(st)
        if room.get("phase") in (None, "idle") and not h:
            self.guest_go = None                # no start stands: the next one is timed from its own beginning
        elif self.cur is None and getattr(self, "guest_go", None) is None:
            self.guest_go = self.clock()        # this start, as this console's helper first shows it
        if h and (self.cur is None):
            gid = (room.get("game") or "").lower()
            seen = self.__dict__.setdefault("guest_n", {})
            nth = seen.get(gid, 0)
            seen[gid] = nth + 1
            g = self.entry_for(gid, nth)
            self.begin("guest", g, table_name=g["table"], nth=nth)
            self.cur["t_go"] = getattr(self, "guest_go", None) or self.clock()
            self.guest_go = None
            self.cur["launch_s"] = None
            self.cur["mode"] = None             # the host asks for the mode; a guest's record does not claim one
        if self.cur is not None and self.armed(st):
            self.cur["launch_s"] = None         # the guest does not see the start's moment: the logs have it
            self.to("guest_play")

    def p_guest_play(self, st):
        c = self.cur
        g = self.entry_for(c["game"], c.get("nth", 0))
        if not self.press(st):
            c["t_end"] = self.clock()
            self.no_play()
            if g["guest_leaves"] and self.clock() - c["t_run0"] < g["play_s"]:
                c["early"] = "the game ended early at run %d, %.0f s in" % (c["runs"], self.clock() - c["t_run0"])
            return self.to("guest_return")
        if self.phase == "stopped":
            return
        if "still" in c:
            return                              # a game standing still gets no press of ours: the host ends it
        if g["guest_leaves"] and c["seat"] and self.clock() - c["t_run0"] >= g["play_s"] and not self.looking(g):
            self.no_play()          # (a watcher has no seat and no leave of its own: it watches until the host ends)
            why = self.not_in_game()
            if why:
                self.note("leave_refused", why=why, at_run=c["runs"])
                c["early"] = "no leave was sent: %s" % why
                c["t_end"] = self.clock()
                return self.to("guest_return")
            try:
                ans = self.h.ctl(["menu"])
            except (OSError, ValueError) as e:
                ans = "error: %s" % e
            self.note("leave", answer=ans.splitlines()[0] if ans else "", at_run=c["runs"])
            if not ans.startswith("ok"):
                c["early"] = "the leave was refused: %s" % ans
            c["t_end"] = self.clock()
            self.to("guest_return")

    def p_guest_return(self, st):
        c = self.cur
        if not self.health(st) and self.where() == "menu":
            c["return_s"] = round(self.clock() - c["t_end"], 1)
            self.result(c.pop("still", None) or c.pop("early", None) or c.pop("no_play", None))
            return self.guest_next()
        if self.waited() >= self.lim["return_s"]:
            why = c.pop("still", None) or c.pop("early", None)
            self.result((why + "; " if why else "") + "no return in %.0f s: our Saturn is not at its menu" %
                        self.waited())
            self.guest_next()

    def guest_next(self):
        if self.fails >= self.lim["fails_in_row"]:
            return self.stop("%d failures in a row" % self.fails)
        self.to("guest_wait")


# -- the machine's load, sampled by the driver itself (nothing installed, no other process) --

def parse_stat(text):
    """(busy, total) jiffies of the whole machine from /proc/stat's first line; idle and iowait are not busy."""
    for line in text.splitlines():
        f = line.split()
        if f and f[0] == "cpu" and len(f) >= 5:
            try:
                v = [int(x) for x in f[1:9]]
            except ValueError:
                return None
            return sum(v) - v[3] - (v[4] if len(v) > 4 else 0), sum(v)
    return None


def busy_pct(a, b):
    """The machine's busy share between two parse_stat readings, in per cent of all its cores; None with no time."""
    if not a or not b or b[1] <= a[1]:
        return None
    return 100.0 * (b[0] - a[0]) / (b[1] - a[1])


def parse_pid_stat(text):
    """utime + stime (clock ticks) from /proc/PID/stat; the name may hold spaces and brackets."""
    f = text[text.rfind(")") + 1:].split()
    try:
        return int(f[11]) + int(f[12]) if ")" in text else None
    except (IndexError, ValueError):
        return None


def find_helper(proc, folder):
    """The pid of the helper: a process whose command line names an sbhelper.py; the one in `folder` first, then one
    started with --debug-remote (the one a driver can talk to), then the lowest."""
    found = []
    try:
        names = os.listdir(proc)
    except OSError:
        return None
    for name in names:
        if not name.isdigit():
            continue
        try:
            with open(os.path.join(proc, name, "cmdline"), "rb") as f:
                args = f.read().decode("utf-8", "replace").split("\0")
        except OSError:
            continue
        paths = [a for a in args if a.replace("\\", "/").endswith("/sbhelper.py") or a == "sbhelper.py"]
        if not paths:
            continue
        here = any(os.path.dirname(a).rstrip("/") == str(folder).rstrip("/") for a in paths)
        found.append((0 if here else 1 if "--debug-remote" in args else 2, int(name)))
    return min(found)[1] if found else None


def read_throttled():
    """The Pi's under-voltage and throttling word ("0x50000"), or None where there is none. At most once a minute."""
    now = time.monotonic()
    if read_throttled.at is not None and now - read_throttled.at < 60.0:
        return read_throttled.last
    read_throttled.at, out = now, None
    try:
        with open("/sys/devices/platform/soc/soc:firmware/get_throttled") as f:
            out = "0x" + f.read().strip().lower().replace("0x", "")
    except OSError:
        if read_throttled.cmd is not False:
            try:
                got = subprocess.run(["vcgencmd", "get_throttled"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     timeout=1.0)
                out = got.stdout.decode("ascii", "replace").strip().split("=")[-1] or None
            except (OSError, subprocess.SubprocessError):
                read_throttled.cmd = False      # not there, or slow: never asked again
    read_throttled.last = out
    return out


read_throttled.at = read_throttled.last = read_throttled.cmd = None


class LoadSampler:
    """One line every `every` seconds: {"k": "cpu", "t", "busy" (% of the whole machine), "helper" (% of ONE core the
    helper's process used), "pid", "temp_c", "throttled"}. tick() from the driver's loop; it reads three small files."""

    def __init__(self, record, folder, clock=time.monotonic, wall=time.time, proc="/proc",
                 thermal="/sys/class/thermal/thermal_zone0/temp", hz=None, throttled=read_throttled, every=5.0):
        self.record, self.folder, self.clock, self.wall = record, folder, clock, wall
        self.proc, self.thermal, self.throttled, self.every = proc, thermal, throttled, every
        try:
            self.hz = hz or os.sysconf("SC_CLK_TCK")
        except (AttributeError, ValueError, OSError):
            self.hz = 100
        self.last = None                # (time, machine, pid, the helper's ticks)

    def _read(self, *path):
        try:
            with open(os.path.join(*path)) as f:
                return f.read()
        except OSError:
            return None

    def tick(self):
        now = self.clock()
        if self.last is not None and now - self.last[0] < self.every:
            return
        machine = parse_stat(self._read(self.proc, "stat") or "")
        if machine is None:
            return
        pid = self.last[2] if self.last else None
        ticks = parse_pid_stat(self._read(self.proc, str(pid), "stat") or "") if pid else None
        if ticks is None:
            pid = find_helper(self.proc, self.folder)
            ticks = parse_pid_stat(self._read(self.proc, str(pid), "stat") or "") if pid else None
        was, self.last = self.last, (now, machine, pid, ticks)
        if was is None:
            return
        dt = now - was[0]
        helper = None
        if ticks is not None and was[3] is not None and was[2] == pid and dt > 0 and ticks >= was[3]:
            helper = round(100.0 * (ticks - was[3]) / self.hz / dt, 1)
        busy = busy_pct(was[1], machine)
        temp = self._read(self.thermal) if self.thermal else None
        try:
            temp = round(int(temp.strip()) / 1000.0, 1) if temp else None
        except ValueError:
            temp = None
        self.record({"k": "cpu", "t": round(self.wall(), 3), "busy": None if busy is None else round(busy, 1),
                     "helper": helper, "pid": pid, "temp_c": temp,
                     "throttled": self.throttled() if self.throttled else None})


def main(argv=None):
    ap = argparse.ArgumentParser(description="the hardware session's driver, beside one helper")
    ap.add_argument("--plan", required=True, help="the plan (JSON): peer, first_host, games, limits")
    ap.add_argument("--page", required=True, help="our helper's companion page, http://ADDR:7926")
    ap.add_argument("--sock", required=True, help="our helper's ctl socket (sbhelper_ctl.sock beside its state file)")
    ap.add_argument("--out", required=True, help="what the driver did and saw, JSON lines (appended)")
    ap.add_argument("--tables", help="folder of the games' press tables (NAME.json for a game's \"table\": \"NAME\")")
    ap.add_argument("--tick", type=float, default=0.25)
    ap.add_argument("--helper-dir", help="the folder of the helper's sbhelper.py, for the load lines (default: the "
                                         "ctl socket's folder)")
    ap.add_argument("--check", action="store_true", help="check the plan and its tables, then stop")
    a = ap.parse_args(argv)
    with open(a.plan) as f:
        plan = json.load(f)
    tables = {}
    if a.tables:
        for name in sorted(os.listdir(a.tables)):
            if name.endswith(".json"):
                tables[name[:-5]] = Table.load(os.path.join(a.tables, name))
    try:
        check_plan(plan, tables)
    except ValueError as e:
        print("hwdrive: %s" % e, file=sys.stderr)
        return 2
    if a.check:
        print("hwdrive: the plan and %d tables are in order" % len(tables))
        return 0
    out = open(a.out, "a", buffering=1)

    def record(rec):
        out.write(json.dumps(rec, sort_keys=True) + "\n")

    d = Driver(RealHelper(a.page, a.sock), plan, record, tables=tables)
    runs = open(a.out + ".runs.jsonl", "a", buffering=1)       # a line a look while a game runs: OUT.runs.jsonl
    cpu = open(a.out + ".cpu.jsonl", "a", buffering=1)         # a line every 5 s, the driver's whole life: OUT.cpu.jsonl
    d.trace = lambda rec: runs.write(json.dumps(rec, separators=(",", ":")) + "\n")
    load = LoadSampler(lambda rec: cpu.write(json.dumps(rec, separators=(",", ":"), sort_keys=True) + "\n"),
                       a.helper_dir or os.path.dirname(os.path.abspath(a.sock)))

    def term(*_):
        if d.phase not in ("done", "stopped"):
            d.stop("stopped by a signal")
    signal.signal(signal.SIGTERM, term)
    signal.signal(signal.SIGINT, term)
    while d.phase not in ("done", "stopped"):
        d.tick()
        try:
            load.tick()
        except Exception:               # the load lines are an extra: they never stop a session
            pass
        time.sleep(a.tick)
    for f in (out, runs, cpu):
        f.close()
    return 0 if d.phase == "done" else 1


if __name__ == "__main__":
    sys.exit(main())
