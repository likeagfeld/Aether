#!/usr/bin/env python3
"""Any two player lockstep game in a real room of three consoles, with live swaps (rig/macemu.py --cd, a helper each).

  /usr/bin/python3 rig/swaproom.py OUT --online DIR --boot "Game (Aether)" --game patches/<game> --script FILE
        [--swaps RUN[:SEAT],RUN[:SEAT]] [--runs N] [--line 14400,15] [--mode adaptive] [--leave 2,1,3] [--shots N] [--consoles 3]
        [--playing 2] [--cut CONSOLE:RUN[:SECS]]

Console 1 opens the room, takes seat 1 and hosts; console 2 takes seat 2; console 3 watches. FILE has keys(run, seat):
the buttons that seat's player holds at that run ("B+LEFT", or with a count of fields; None: nothing), pressed on the console that has the seat.
With a watch(run, console), that is what a console without a seat holds (L and R: another view).
With a drive(run, seat, console) as well, that is asked instead; it may look into the console's memory (console.peek).
--playing N: the first N consoles have a seat; with nobody watching a swap has seat 2 and the last one trade places.
A swap RUN:SEAT names the seat. At each
--swaps run the watcher and a player trade places through the room's page: seat 2's player first, then back, then seat
1's and back. It ends at --runs; --leave: those consoles then hold A+B+C+START in turn and each must say HELLO again.
--cut: that console's call is lost at that run, or later when FILE has a ready(console) that says so; it is then watched for SECS (40) with a picture every 5 s, and if it has not come
back to its room screens by itself, it holds A+B+C+START. The others play on.
OUT/report.json: each helper's checks, desyncs and digests; screenshots by run."""

import argparse
import importlib.util
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "emu"))
import padserver  # noqa: E402
MM_HTTP, MM_STUN = 18879, 18878
PORTS = ((18991, 18992, 22191, 18993, 22192), (18981, 18982, 22181, 18983, 22182), (18971, 18972, 22171, 18973, 22172),
         (18961, 18962, 22161, 18963, 22162), (18951, 18952, 22151, 18953, 22152))
NAMES = ("ROOM1", "ROOM2", "ROOM3", "ROOM4", "ROOM5")


def say(m):
    print(time.strftime("%H:%M:%S"), m, flush=True)


class Seen:
    """One console: its page, pad and log."""

    def __init__(self, k, out, s_run):
        self.k, self.dir, self.s_run = k, out / ("c%d" % (k + 1)), s_run
        self.dl, self.ctl, self.udp, self.web, self.call = PORTS[k]
        self.log = self.dir / "current/mac/sbhelper.log"

    def text(self):
        try:
            return self.log.read_text(errors="replace")
        except OSError:
            return ""

    def state(self):
        with urllib.request.urlopen("http://127.0.0.1:%d/api/state" % self.web, timeout=10) as f:
            return json.loads(f.read())

    def do(self, **req):
        q = urllib.request.Request("http://127.0.0.1:%d/api/do" % self.web, json.dumps(req).encode(),
                                   {"Content-Type": "application/json", "X-Switchboard": "1"})
        try:
            with urllib.request.urlopen(q, timeout=10) as f:
                return json.loads(f.read())
        except urllib.error.HTTPError as e:
            return json.loads(e.read())

    def peek(self, addr, n):
        r = padserver.ctl(self.ctl, ["peek", addr, str(n)], timeout=20)
        m = re.search(r'"%s": *"([0-9a-fA-F]{%d})"' % (addr, 2 * n), r or "")
        return m.group(1).lower() if m else None

    def run(self):
        r = int(self.peek(self.s_run, 4) or "0", 16)
        return r if r < 1 << 24 else 0

    def hold(self, keys, frames):
        padserver.ctl(self.ctl, ["hold", keys, str(frames)], timeout=30)

    def shot(self, label):
        return padserver.ctl(self.ctl, ["shot", label], timeout=30)

    def hellos(self):
        return self.text().count("HELLO ver")


def until(what, f, secs):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        try:
            r = f()
        except (OSError, ValueError, KeyError):
            r = None
        if r:
            return r
        time.sleep(0.5)
    raise SystemExit("not in %d s: %s" % (secs, what))


def player(seat, rig, keys, drive=None):
    """One seat's player, on whichever console has the seat."""
    while not rig["stop"].is_set():
        c = rig["at"][seat]
        k = (drive(rig["run"], seat, c) if drive else keys(rig["run"], seat)) if c is not None else None
        if k:
            c.hold(*(k if isinstance(k, tuple) else (k, 6)))
        if not isinstance(k, tuple):
            time.sleep(0.08)


def watcher(c, rig, watch):
    """What a console holds while it has no seat."""
    while not rig["stop"].is_set():
        k = watch(rig["run"], c) if c not in rig["at"] else None
        if k:
            c.hold(*(k if isinstance(k, tuple) else (k, 6)))
        time.sleep(0.08)


def lose_call(rig, cs, k, at, secs=40):
    """Console k's call is lost at run `at`: does it come back to its room screens, by itself or by A+B+C+START?"""
    c = cs[k - 1]
    end = time.monotonic() + 400
    while rig["run"] < at or rig["ready"] and not rig["ready"](c) and time.monotonic() < end:
        rig["run"] = max(rig["run"], cs[0].run())
        time.sleep(0.2)
    n, t, was = c.hellos(), time.monotonic(), c.run()
    say("run %d: %s loses its call: %s" % (rig["run"], NAMES[c.k], padserver.ctl(c.ctl, ["cut"], timeout=30)))
    r = dict(run=was, itself=None, buttons=None)
    for i in range(secs):
        if c.hellos() > n:
            r["itself"] = round(time.monotonic() - t, 1)
            break
        if i % 5 == 0:
            for x in cs:
                x.shot("cut%02d_c%d" % (i, x.k + 1))
        time.sleep(1)
    r["step"] = c.run()
    if r["itself"] is None:
        t = time.monotonic()
        rig["at"] = [None if x is c else x for x in rig["at"]]
        time.sleep(1)
        c.hold("A+B+C+START", 60)
        while c.hellos() == n and time.monotonic() - t < 60:
            time.sleep(0.5)
        r["buttons"] = round(time.monotonic() - t, 1) if c.hellos() > n else None
    for x in cs:
        x.shot("cutend_c%d" % (x.k + 1))
    say("%s after its call was lost: %s" % (NAMES[c.k], json.dumps(r)))
    return r


def swap(rig, cs, seat, who):
    r = cs[0].do(op="seat", player=rig["ids"][who], seat=seat + 1)
    say("run %d: %s takes seat %d from %s: %s" % (rig["run"], NAMES[who.k], seat + 1, NAMES[rig["at"][seat].k], r))
    rig["at"][seat] = who


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--online", required=True)
    ap.add_argument("--boot", required=True)
    ap.add_argument("--game", required=True)
    ap.add_argument("--script", required=True)
    ap.add_argument("--swaps", default="")
    ap.add_argument("--runs", type=int, default=6000)
    ap.add_argument("--line", default="14400,15")
    ap.add_argument("--mode", default="adaptive")
    ap.add_argument("--leave", default="")
    ap.add_argument("--cut", default="")
    ap.add_argument("--shots", type=int, default=500)
    ap.add_argument("--consoles", type=int, default=3, choices=(2, 3, 4, 5))
    ap.add_argument("--playing", type=int, default=2, choices=(2, 3, 4))
    ap.add_argument("--secs", type=float, default=1500)
    a = ap.parse_args()
    out = Path(a.out).resolve()
    out.mkdir(parents=True)
    sym = (HERE.parent / a.game / "build/hook.sym").read_text()
    s_run = re.search(r"^(\w+) \w _S$", sym, re.M).group(1).upper()
    spec = importlib.util.spec_from_file_location("keys", a.script)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    cs = [Seen(k, out, s_run) for k in range(a.consoles)]
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", SBHELPER_LAN_PORTS=",".join(str(c.udp) for c in cs))
    mm = subprocess.Popen(["/usr/bin/python3", str(HERE / "fakemm.py"), "--http", str(MM_HTTP), "--stun", str(MM_STUN)],
                          stdout=open(out / "fakemm.log", "w"), stderr=subprocess.STDOUT, start_new_session=True)
    hargs = ("--web-host 127.0.0.1 --matchmaker http://127.0.0.1:%d/match_service.php --stun 127.0.0.1:%d --lan-addr 127.0.0.1 --lan-ports %s"
             % (MM_HTTP, MM_STUN, env["SBHELPER_LAN_PORTS"]))
    rig = dict(stop=threading.Event(), run=0, at=cs[:a.playing], ids={}, ready=getattr(script, "ready", None))
    rep = dict(swaps=[], left={})
    try:
        time.sleep(1)
        for c in cs:
            subprocess.run(["/usr/bin/python3", str(HERE / "macemu.py"), "start", "--dir", str(c.dir), "--name", NAMES[c.k],
                            "--cd", "--online", a.online, "--boot", a.boot, "--helper-args", hargs, "--line", a.line,
                            "--ports", ",".join(map(str, PORTS[c.k]))], check=True, env=env,
                           stdout=open(out / ("macemu-%d.log" % c.k), "w"), stderr=subprocess.STDOUT)
        for c in cs:
            until("console %d on its disc's room screens" % (c.k + 1), c.hellos, 240)
        game = re.search(r"HELLO ver .*?game (\w{8})", cs[0].text()).group(1).lower()
        (out / "state0.json").write_text(json.dumps(cs[0].state(), indent=1))
        say("create: %s" % cs[0].do(op="create", private=False))
        rid = until("the room", lambda: cs[0].state()["state"]["room"]["id"], 20)
        for c in cs[1:]:
            until("the room seen by %s" % NAMES[c.k], lambda: c.do(op="join", room=rid, watch=c.k >= a.playing).get("ok"), 60)
        until("everyone in the room", lambda: len(cs[0].state()["state"]["room"]["watching"]) == len(cs) - a.playing and
              sum("name" in s for s in cs[0].state()["state"]["room"]["seats"]) == a.playing, 60)
        room = cs[0].state()["state"]["room"]
        (out / "state1.json").write_text(json.dumps(cs[0].state(), indent=1))
        for m in [s for s in room["seats"] if "name" in s] + room["watching"]:
            rig["ids"][cs[NAMES.index(m["name"])]] = m["id"]
        say("game: %s" % cs[0].do(op="game", game=game))
        say("delay: %s" % cs[0].do(op="delay", mode=a.mode))
        time.sleep(1)
        say("start: %s" % cs[0].do(op="start"))
        for c in cs:
            until("GO on console %d" % (c.k + 1), lambda: "our Saturn said GO" in c.text(), 300)
        say("playing")
        seats = re.findall(r"room session \w+ for \w+: (\d+) seats", cs[0].text())[-1:]
        if seats != [str(a.playing)]:
            raise SystemExit("the room plays with %s seats, not %d" % (seats, a.playing))
        for c in cs if hasattr(script, "watch") else ():
            threading.Thread(target=watcher, args=(c, rig, script.watch), daemon=True).start()
        for s in range(a.playing):
            threading.Thread(target=player, args=(s, rig, script.keys, getattr(script, "drive", None)), daemon=True).start()
        swaps, shot, end, last = [[int(y) for y in x.split(":")] for x in a.swaps.split(",") if x], 0, time.monotonic() + a.secs, (0, time.monotonic())
        trade = len(cs) == a.playing
        watch, n = cs[-1 if trade else a.playing], 0        # who takes the seat: with nobody watching, the last seat's
        while rig["run"] < a.runs and time.monotonic() < end:
            now = rig["at"][0].run()        # before the hook has cleared its memory: something else
            rig["run"] = max(rig["run"], now) if now < rig["run"] + 2000 else rig["run"]
            if rig["run"] != last[0]:
                last = rig["run"], time.monotonic()
            elif time.monotonic() - last[1] > 60:
                say("no step for 60 s at run %d" % last[0])
                break
            if rig["run"] // a.shots > shot:
                shot = rig["run"] // a.shots
                for c in cs:
                    c.shot("r%06d_c%d" % (shot * a.shots, c.k + 1))
            if swaps and rig["run"] >= swaps[0][0]:
                at = swaps.pop(0)
                seat = at[1] - 1 if at[1:] else 1 if trade else (1, 1, 0, 0)[n % 4]
                old = rig["at"][seat]
                swap(rig, cs, seat, watch)
                if trade:
                    rig["at"][-1] = old
                rep["swaps"].append((rig["run"], seat + 1, NAMES[watch.k], NAMES[old.k]))
                watch, n = old, n + 1
                time.sleep(4)
                for c in cs:
                    c.shot("swap%d_c%d" % (n, c.k + 1))
            time.sleep(0.1)
        if a.cut:
            rep["cut"] = lose_call(rig, cs, *[int(x) for x in a.cut.split(":")])
        rep["runs"] = rig["run"]
        rig["stop"].set()
        time.sleep(12)
        for c in cs:
            c.shot("end_c%d" % (c.k + 1))
            t = c.text()
            rep[NAMES[c.k]] = dict(digests=re.findall(r"bundles 0-(\d+) digest (\w+)", t)[-4:],
                                   desyncs=re.findall(r"desyncs? (\d+)[^\n]{0,60}", t)[-3:],
                                   ports=re.findall(r"ports from frame[^\n]*", t),
                                   report=(re.findall(r"our Saturn: (run \d+[^\n]*rx errors \d+)", t) or [""])[-1])
        ls = cs[0].state()["state"]
        rep["health"] = {k: ls.get(k) for k in ("health", "link", "play") if k in ls}
        for k in [int(x) for x in a.leave.split(",") if x]:
            c = cs[k - 1]
            n, t = c.hellos(), time.monotonic()
            c.hold("A+B+C+START", 60)
            while c.hellos() == n and time.monotonic() - t < 90:
                time.sleep(0.5)
            rep["left"][NAMES[c.k]] = round(time.monotonic() - t, 1) if c.hellos() > n else None
            say("%s back on its room screens: %s s" % (NAMES[c.k], rep["left"][NAMES[c.k]]))
            time.sleep(5)
            for x in cs:
                x.shot("left%d_c%d" % (k, x.k + 1))
    finally:
        rig["stop"].set()
        for c in cs:
            subprocess.run(["/usr/bin/python3", str(HERE / "macemu.py"), "stop", "--dir", str(c.dir), "--ports",
                            ",".join(map(str, PORTS[c.k]))], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            os.killpg(mm.pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):     # macOS: a group whose last process is gone
            pass
        (out / "report.json").write_text(json.dumps(rep, indent=1))
    say(json.dumps(rep)[:1500])
    return 0


if __name__ == "__main__":
    sys.exit(main())
