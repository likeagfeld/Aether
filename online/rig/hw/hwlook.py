#!/usr/bin/env python3
"""The PC's prompt for a look at the TVs, during the hardware session's scripted games.

For each game whose press table says where play begins (play_from), when the host's helper reports that run passed,
it prints the game's title and "look at both TVs now: is a match or stage running? y/n", makes a sound, and takes
one key: y, n, or after a time nothing ("not looked"). The answers go to a file (JSON lines) that hwread.py puts in
its table beside the log's columns. It only reads the host helper's page state, as a browser tab on that page does;
it sends nothing to a helper, a driver or a game, so it can neither hold nor change the loop: the drivers hold play
for the look themselves (hwdrive.py's look_s).

  python3 hwlook.py --plan PLAN.json --tables DIR --page http://ADDR:7926 [--page http://OTHER:7926] --out looks.jsonl
Python 3.7+, standard library only (the one-key answer: Windows, or a terminal on Linux)."""

import argparse
import json
import os
import sys
import time
import urllib.request

SETTLE_RUNS = 120       # the prompt comes this many runs past play_from: the first seconds of a match are its intro
ANSWER_S = 25.0         # after this long with no key the answer is "not looked"
POLL_S = 2.0
STILL_S = 30            # a game whose run number has not moved for this long is shouted about, once
ALONE_S = 60            # so is a host that has waited alone in its room this long


def looks_first(games):
    """A plan's games in the order that keeps the looks together: the gate games, the games with a table, the rest."""
    gate = [g for g in games if g.get("stop_on_fail")]
    table = [g for g in games if g.get("table") and not g.get("stop_on_fail")]
    return gate + table + [g for g in games if not g.get("table") and not g.get("stop_on_fail")]


class Looker:
    """tick(key) often: key is a pressed key or None. fetch() returns the host helper's state or raises."""

    def __init__(self, fetch, games, play_from, record, say=print, beep=lambda: None, key=None, clock=time.monotonic,
                 wall=time.time, settle_runs=SETTLE_RUNS, answer_s=ANSWER_S, launch_runs=None):
        self.fetch, self.record, self.say, self.beep, self.clock, self.wall = fetch, record, say, beep, clock, wall
        self.games = {}
        for g in games:                 # a game listed twice (two modes) has one table
            if g.get("table") in play_from and play_from[g["table"]] is not None:
                self.games.setdefault(g["id"].lower(), (g.get("title") or g["id"].upper(), play_from[g["table"]]))
        if launch_runs is not None:     # games with no table: a look at the disc's own screen, never called play
            for g in games:
                self.games.setdefault(g["id"].lower(), (g.get("title") or g["id"].upper(), None))
        self.settle, self.answer_s, self.launch_runs = settle_runs, answer_s, launch_runs
        self.titles = dict((g["id"].lower(), g.get("title") or g["id"].upper()) for g in games)
        self.plan_games, self.short = list(games), None
        self.still = None               # (sid, run, since): the run number as last seen to move
        self.alone = None               # since when the host has waited alone in its room
        self.alerted = set()            # what was already shouted (a session's stand-still, an alone wait)
        self.done = set()               # sessions asked about
        self.launched = set()           # titles whose launch look was asked
        self.open = None                # the question that waits: dict(sid, title, t, run)

    def close(self, answer, note=None):
        q, self.open = self.open, None
        rec = dict(ev="look", sid=q["sid"], title=q["title"], answer=answer, run=q["run"], t=round(self.wall(), 3))
        if note:
            rec["note"] = note
        self.record(rec)
        self.say("%s: %s%s" % (q["title"], answer, " (%s)" % note if note else ""))

    def alert(self, text, **rec):
        self.beep()
        self.say(text)
        self.record(dict(ev="alert", text=text, t=round(self.wall(), 3), **rec))

    def watch(self, st, h, sid):
        """Shout once when a game's run number has stood still for STILL_S, or the host is alone for ALONE_S."""
        now, room = self.clock(), st.get("room") or {}
        if sid is not None:
            runs = (h.get("you") or {}).get("runs", 0)
            if self.still is None or self.still[:2] != (sid, runs):
                self.still = (sid, runs, now)
            elif now - self.still[2] >= STILL_S and ("still", sid) not in self.alerted:
                self.alerted.add(("still", sid))
                title = self.titles.get((room.get("game") or "").lower(), "the game")
                self.alert("%s STANDS STILL at run %d for %d s: look at both TVs (a pad, a disc or a console may need "
                           "you)" % (title, runs, STILL_S), sid=sid, run=runs)
        else:
            self.still = None
        seats = [x for x in room.get("seats", ()) if x.get("status") == "In the room"]
        named = [x for x in room.get("seats", ()) if x.get("name")]
        want = max([2] + [g.get("members", 2) for g in self.plan_games])
        if room.get("i_host") and sid is None and 2 <= len(named) < want:
            if self.short is None:
                self.short = now
            elif now - self.short >= ALONE_S and "short" not in self.alerted:
                self.alerted.add("short")
                self.alert("%d of %d members are in %s's room (%s): the others must join before the start" % (
                    len(named), want, named[0].get("name", "the host"), ", ".join(x["name"] for x in named)))
        else:
            self.short = None
            self.alerted.discard("short")
        if room.get("i_host") and sid is None and len(named) < 2:
            if self.alone is None:
                self.alone = now
            elif now - self.alone >= ALONE_S and "alone" not in self.alerted:
                self.alerted.add("alone")
                self.alert("%s waits ALONE in its room for %d s: is the other Saturn at its menu and online?" % (
                    seats[0].get("name", "the host") if seats else "the host", ALONE_S))
        else:
            self.alone = None
            self.alerted.discard("alone")

    def tick(self, key=None):
        try:
            st = self.fetch()
        except (OSError, ValueError, KeyError):
            st = None
        h = (st or {}).get("health") or None
        sid = h.get("sid") if h and h.get("kind") == "lockstep" and h.get("started") else None
        if st is not None:
            self.watch(st, h, sid)
        if self.open is not None:
            k = (key or "").lower()
            if k in ("y", "n") and self.open["launch"]:
                return self.close("launch seen" if k == "y" else "launch NOT seen")
            if k in ("y", "n"):
                return self.close("yes" if k == "y" else "no")
            if st is not None and sid != self.open["sid"]:
                return self.close("not looked", "the game ended before an answer")
            if self.clock() - self.open["t"] >= self.answer_s:
                return self.close("not looked")
            return
        if sid is None or sid in self.done or not h.get("you_host"):
            return
        game = self.games.get(((st.get("room") or {}).get("game") or "").lower())
        runs = (h.get("you") or {}).get("runs", 0)
        if game is None or runs < (self.launch_runs if game[1] is None else game[1] + self.settle):
            return
        self.done.add(sid)
        if game[1] is None:             # the launch look: once a game, however often it starts
            if game[0] in self.launched:
                return
            self.launched.add(game[0])
        self.open = dict(sid=sid, title=game[0], t=self.clock(), run=runs, launch=game[1] is None)
        self.beep()
        self.say("%s: look at both TVs now: %s y/n" % (game[0], "is a match or stage running?" if game[1] is not None
                                                       else "is the game's own screen (logo, title, demo or menu) "
                                                       "on both?"))


def _key():
    """A key pressed since the last call, or None; never waits."""
    if os.name == "nt":
        import msvcrt
        return msvcrt.getwch() if msvcrt.kbhit() else None
    import select
    return sys.stdin.read(1) if select.select([sys.stdin], [], [], 0)[0] else None


def _beep():
    if os.name == "nt":
        import winsound
        winsound.Beep(880, 400)
        winsound.Beep(1320, 400)
    else:
        sys.stdout.write("\a")
        sys.stdout.flush()


def main(argv=None):
    ap = argparse.ArgumentParser(description="ask for a look at the TVs when a scripted game should be in play")
    ap.add_argument("--plan", required=True)
    ap.add_argument("--tables", required=True)
    ap.add_argument("--page", action="append", required=True, help="a helper's page; give both, either may host")
    ap.add_argument("--out", required=True)
    ap.add_argument("--launch-runs", type=int, help="also ask, for a game with no table, whether its own screen is "
                    "up on both TVs, this many runs into the game (about 60 runs a second)")
    ap.add_argument("--poll", type=float, default=POLL_S, help="seconds between reads of a page (default %(default)s)")
    a = ap.parse_args(argv)
    with open(a.plan) as f:
        games = json.load(f)["games"]
    play = {}
    for name in os.listdir(a.tables):
        if name.endswith(".json"):
            with open(os.path.join(a.tables, name)) as f:
                play[name[:-5]] = json.load(f).get("play_from")
    out = open(a.out, "a", buffering=1)

    def fetcher(page):
        def fetch():
            with urllib.request.urlopen(page.rstrip("/") + "/api/state", timeout=3) as r:
                return json.loads(r.read().decode("utf-8"))["state"]
        return fetch
    lookers = [Looker(fetcher(p), games, play, lambda r: out.write(json.dumps(r, sort_keys=True) + "\n"), beep=_beep,
                      launch_runs=a.launch_runs) for p in a.page]
    print("looks: %d games with a table; waiting. Ctrl+C ends this window only." % len(lookers[0].games))
    nxt = 0.0
    try:
        while True:
            k = _key()
            if k is not None or time.monotonic() >= nxt:
                for lk in lookers:
                    lk.tick(k if lk.open is not None else None)
                if time.monotonic() >= nxt:
                    nxt = time.monotonic() + a.poll
            time.sleep(0.05)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
