#!/usr/bin/env python3
"""Winter Heat's active player on the Mac rig: two or three Beetle consoles (rig/macemu.py --cd, each call on
emu/dlink.py's line model), a session file, rig/fakemm.py for the links. Seat 1's helper hosts. Every press is a
console's own pad (emu/padserver.py): a pad the helper adds is not played while a console plays alone.

  /usr/bin/python3 rig/whactive.py OUT --online DIR [--boot "Winter Heat (Aether)"] [--line 14400,15] [--seats 2]
        [--mode fixed|adaptive] [--delay 7] [--presses 90] [--helper OTHER/sbhelper.py] [--start-test N]
  /usr/bin/python3 rig/whactive.py OUT --online DIR --boot "Die Hard Arcade (Aether)" --idle 240    (any game)

The script: seat 1 takes the title, moves the main menu's cursor --menu times (--options N: and the option menu's;
--other N: then seat 2's pad and seat 1's in turn, and seat 2's START picks; --both N: both at once) and picks 11 EVENT HEAT, the others join
with START, everyone mashes A into the first event. While two or more compete, seat 1 stops now and then for --pair
single taps; while one competes (each console by its own game's turn bytes) only that console taps A, about every
--gap s; between turns every console does. It ends after --presses taps by a competing player, or --secs.
--start-test N: at seat 1's N-th tap in a turn of its own, seat 2 taps START twice 4 s apart (a pause?), with shots.
--idle SECS: no script (any game, --boot): START tapped on every pad each 15 s for SECS; the helpers' 10 s lines are
the result.
--events N: it ends once seat 1's game has left its N-th event (11 EVENT HEAT: speed skiing, ski jumping, ...).
--helper: another sbhelper.py for every console (one that predates the active player: the same disc as before).
OUT/report.json, OUT/cN/current/mac/watch.log (each frame's time, held buttons, and the run, stalls, turn bytes and
pad histories as they change), sbhelper.log. rig/whactive_report.py OUT prints the tables."""

import argparse
import json
import os
import re
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "emu"))
import padserver  # noqa: E402
MM_HTTP, MM_STUN = 18879, 18878
PORTS = ((18991, 18992, 22191, 18993, 22192), (18981, 18982, 22181, 18983, 22182),
         (18971, 18972, 22171, 18973, 22172), (18961, 18962, 22161, 18963, 22162))     # DL, CTL, UDP, WEB, CALL
NAMES = ("WHA1", "WHA2", "WHA3", "WHA4")
S_RUN, S_STALLS = "06002100", "06002114"    # hook.sym _S (+20: aux[LS_STALLS])
TURN, PAD_HIST = "060601F9", 0x0606D4B4     # a byte per player, 1 while it competes; 6 bytes of pad history a player
CURSOR, OPT = "06061E37", "06061E3B"        # the main menu's cursor, the option menu's
STEP = "060601B6"           # in a mode: 0x0A the event, 6 its card, 7-9 how to play, 0x0C name entry, 0x0E the results
STATE, SCREEN = "060601B4", "06061630"      # 0 in the front end's menus; the screen there (0x12 main, 0x14 option menu)
SYM = (HERE.parent / "patches/winter-heat/build/hook.sym").read_text()
# seat 1's pad word in the records the hook fills from each run's row (hook.c G.tab[1].data): the pad the game reads
PAD1 = int(re.search(r"^(\w+) \w _G$", SYM, re.M).group(1), 16) + 50      # seat 2's 0x18 on, and so on
FPF = "060FFC12"            # SGL's fields a frame, which the hook's step rate bit is read from


def say(m):
    print(time.strftime("%H:%M:%S"), m, flush=True)


def wait_log(path, pattern, secs):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        try:
            m = re.search(pattern, path.read_text(errors="replace"))
        except OSError:
            m = None
        if m:
            return m
        time.sleep(1)
    raise SystemExit("%s: no %r in %.0f s" % (path, pattern, secs))


def dl(port, req):
    with socket.create_connection(("127.0.0.1", port), timeout=60) as c:
        c.sendall((json.dumps(req) + "\n").encode())
        return json.loads(c.makefile().readline())


def peek(ctl, addr, n):
    r = padserver.ctl(ctl, ["peek", addr, str(n)], timeout=20)
    m = re.search(r'"%s": *"([0-9a-fA-F]{%d})"' % (addr, 2 * n), r or "")
    return m.group(1).lower() if m else None


class Player(threading.Thread):
    """One console's player, by what its own game shows."""

    def __init__(self, seat, ctl, a, rig):
        super().__init__(daemon=True)
        self.seat, self.ctl, self.a, self.rig = seat, ctl, a, rig
        self.taps = self.own = self.pair = 0

    def hold(self, key, frames=6):
        padserver.ctl(self.ctl, ["hold", key, str(frames)], timeout=30)

    def mash_menu(self, n, key, gap):
        for _ in range(n):
            self.hold(key, 4)
            time.sleep(gap - 0.07)

    def turn(self):
        t = peek(self.ctl, TURN, 4)
        return None if t is None else [k for k in range(4) if t[2 * k:2 * k + 2] == "01"]

    def run_now(self):
        r = peek(self.ctl, S_RUN, 4)
        r = int(r, 16) if r else 0
        return r if r < 1 << 24 else 0  # the hook's bss before it boots is not a run

    def options(self, n):
        """OPTIONS, n cursor moves in the option menu, RETURN TO MAIN MENU."""
        for want, cur, key in (("04", CURSOR, "A"), ("04", OPT, "A")):
            for _ in range(10):
                if peek(self.ctl, cur, 1) == want:
                    break
                self.hold("DOWN", 4)
                time.sleep(0.9)
            self.hold(key, 6)
            time.sleep(2.5)
            if cur == CURSOR:
                for k in range(n):
                    self.hold("DOWN" if k % 2 == 0 else "UP", 4)
                    time.sleep(0.9)

    def run(self):
        a, rig = self.a, self.rig
        while self.run_now() < 60:
            time.sleep(0.5)
        if self.seat == 0:
            self.hold("START", 8)
            at = self.run_now() + 300
            while self.run_now() < at:
                time.sleep(0.5)
            first = peek(self.ctl, CURSOR, 1)
            for k in range(a.menu):     # the main menu, 60 runs a second: down and back up
                self.hold("DOWN" if k % 2 == 0 else "UP", 4)
                time.sleep(0.9)
            if a.options:
                self.options(a.options)
            other = rig["players"][1]
            for k in range(a.other):    # the other pad moves the same cursor, then ours again
                other.hold("DOWN" if k % 2 == 0 else "UP", 4)
                time.sleep(1.5)
                self.hold("UP" if k % 2 == 0 else "DOWN", 4)
                time.sleep(1.5)
            if a.both:                  # both pads at once, each at its own pace
                t = threading.Thread(target=other.mash_menu, args=(a.both, "UP", 0.62), daemon=True)
                t.start()
                self.mash_menu(a.both, "DOWN", 0.47)
                t.join()
                time.sleep(1.5)
            for _ in range(8):          # back on 11 EVENT HEAT, whatever a press that was not taken did
                if peek(self.ctl, CURSOR, 1) == first:
                    break
                self.hold("UP", 4)
                time.sleep(0.9)
            if a.other:
                time.sleep(1.5)
                other.hold("START", 8)  # the main menu takes START as A, from any pad
                time.sleep(2.0)
            if peek(self.ctl, STATE, 2) == "0000":
                self.hold("A", 8)
            rig["picked"] = self.run_now()
            if a.menu_only:
                rig["end"] = time.monotonic() + a.menu_only
        while "picked" not in rig:
            time.sleep(0.2)
        # character select, by runs (the menus stall at a low delay): the others join 90 runs after the pick, and
        # nobody's A confirms it before 200
        while self.run_now() < rig["picked"] + (90 + 10 * self.seat if self.seat else 200):
            time.sleep(0.1)
        if self.seat:
            self.hold("START", 8)
            while self.run_now() < rig["picked"] + 200:
                time.sleep(0.1)
        still = time.monotonic() + 20
        was = None
        while not rig["stop"].is_set():
            t = self.turn()
            if a.eager and t == [self.seat] and was != t:   # our turn has just shown: taps from its first moment
                for _ in range(int(a.eager / 0.2)):
                    self.hold("A", 4)
                    time.sleep(0.2)
            if a.early and t and len(t) > 1 and not (was and len(was) > 1):     # a heat has just begun
                r0 = self.run_now()
                while self.seat == 0 and not rig["stop"].is_set():     # ... once its load is over: runs come again
                    time.sleep(0.25)
                    r0, r1 = self.run_now(), r0
                    if r0 - r1 >= 5:
                        break
                if self.seat == 0:
                    for _ in range(int(a.early / 0.7)):     # single taps, far enough apart to be measured
                        self.hold("A", 4)
                        time.sleep(0.63)
                    rig["heats"] = rig.get("heats", 0) + 1
                    if rig["heats"] == a.heats:
                        rig["end"] = time.monotonic() + 5
                else:
                    time.sleep(a.early)
            was = t
            rig["events"] = rig["events"] or bool(t)
            if t is None:
                time.sleep(0.5)
            elif len(t) > 1 or not t and not rig["events"]:     # a heat, or the menus before the first event
                if len(t) > 1 and self.seat == 0 and time.monotonic() > still and self.pair < a.pair:
                    time.sleep(1.0)
                    for _ in range(4):
                        self.hold("A", 6)
                        self.pair += 1
                        time.sleep(1.0)
                    still = time.monotonic() + 6
                else:
                    self.hold("A", 4)
                    time.sleep(0.08 + 0.03 * self.seat)
            elif t == [self.seat] or not t:
                self.hold("A", 6)
                self.taps += 1
                if t:
                    self.own += 1
                    rig["own"] += 1
                    if self.seat == 0 and self.own == a.start_test:
                        threading.Thread(target=start_test, args=(rig,), daemon=True).start()
                    if a.leave and self.seat == a.leave[3] - 1 and self.own == a.leave[1] and "left" not in rig:
                        rig["left"] = self.run_now()
                        say("seat %d holds A+B+C+START at the skier's (seat %d's) run %d" % (
                            a.leave[0], a.leave[3], rig["left"]))
                        rig["players"][a.leave[0] - 1].hold("A+B+C+START", 60)
                        rig["end"] = time.monotonic() + a.leave[2]
                time.sleep(a.gap + 0.05 * self.seat)
            else:
                time.sleep(0.25)


def shots(rig, label):
    for i, p in enumerate(rig["players"]):
        rig["shots"].append(padserver.ctl(p.ctl, ["shot", "%s_c%d" % (label, i + 1)], timeout=30))


def events_over(rig, n):
    """Whether seat 1's game has left its n-th event (its state and step words); each seat's first turn is shot, the game's load over."""
    ctl = rig["players"][0].ctl
    st, step = peek(ctl, STATE, 2), peek(ctl, STEP, 2)
    if st is None or step is None:
        return False
    now = st != "0000" and step == "000a"
    if rig.get("in") and not now:
        rig["over"] = rig.get("over", 0) + 1
    rig["in"] = now
    t = rig["players"][0].turn() if now else None
    if t and len(t) == 1 and rig["players"][t[0]].own >= 3 and t[0] not in rig.setdefault("shot", set()):
        rig["shot"].add(t[0])
        shots(rig, "turn%d" % (t[0] + 1))
    return rig.get("over", 0) >= n


def start_test(rig):
    """Seat 2, waiting its turn, taps START; 4 s later again."""
    for k in range(2):
        say("seat 2 taps START (%d)" % (k + 1))
        rig["players"][1].hold("START", 6)
        time.sleep(2.5)
        for i, p in enumerate(rig["players"]):
            rig["shots"].append(padserver.ctl(p.ctl, ["shot", "start%d_c%d" % (k + 1, i + 1)], timeout=30))
        time.sleep(1.5)


def run(a):
    out = Path(a.out).resolve()
    out.mkdir(parents=True)
    n = a.seats
    ports = PORTS[:n]
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1",
               SBHELPER_LAN_PORTS=",".join(str(p[2]) for p in ports))
    mm = subprocess.Popen(["/usr/bin/python3", str(HERE / "fakemm.py"), "--http", str(MM_HTTP), "--stun", str(MM_STUN)],
                          stdout=open(out / "fakemm.log", "w"), stderr=subprocess.STDOUT, start_new_session=True)
    sfile = out / "session.json"
    hargs = ("--session %s --matchmaker http://127.0.0.1:%d/match_service.php --stun 127.0.0.1:%d --lan-addr 127.0.0.1 "
             "--lan-ports %s" % (sfile, MM_HTTP, MM_STUN, env["SBHELPER_LAN_PORTS"]))
    rep = dict(line=a.line, mode=a.mode, delay=a.delay, seats=n, helper=a.helper, start_test=a.start_test,
               loss=a.loss, leave=a.leave)
    dirs = [out / ("c%d" % (i + 1)) for i in range(n)]
    logs = [d / "current" / "mac" / "sbhelper.log" for d in dirs]
    rig = dict(stop=threading.Event(), events=False, own=0, shots=[])
    try:
        time.sleep(1)
        for k, (d, name, p) in enumerate(zip(dirs, NAMES, ports)):
            line = a.line + (",%s,%d" % (a.loss[0], a.loss[1] + k) if a.loss and a.line else "")    # a draw a console
            subprocess.run(["/usr/bin/python3", str(HERE / "macemu.py"), "start", "--dir", str(d), "--name", name,
                            "--cd", "--online", a.online, "--boot", a.boot, "--helper-args", hargs,
                            "--ports", ",".join(map(str, p))] + (["--line", line] if a.line else []) +
                           (["--helper", a.helper] if a.helper else []),
                           check=True, stdout=open(out / ("macemu-%s.log" % name), "w"), stderr=subprocess.STDOUT,
                           env=env)
        game = wait_log(logs[0], r"HELLO ver \d+ caps \w+ game (\w{8})", 240).group(1)
        for lg in logs[1:]:
            wait_log(lg, r"HELLO ver \d+ caps \w+ game (\w{8})", 240)
        sfile.write_text(json.dumps(dict(seats=list(NAMES[:n]), delay=a.delay, pad=2, mode=a.mode, pin=a.pin,
                                         game=game)))
        for lg in logs:
            wait_log(lg, r"our Saturn said GO", 300)
        say("lockstep started (game %s)" % game)
        for p in ports:
            dl(p[0], {"watch": [["run", S_RUN, 4], ["stalls", S_STALLS, 2], ["turn", TURN, 4], ["cur", CURSOR, 1],
                               ["opt", OPT, 1], ["st", STATE, 2], ["step", STEP, 2], ["scr", SCREEN, 2], ["fpf", FPF, 1]] +
                               [["p%d" % (k + 1), "%08X" % (PAD1 + 0x18 * k), 2] for k in range(n)] +
                               [["h%d" % (k + 1), "%08X" % (PAD_HIST + 6 * k), 6] for k in range(n)]})
        rig["players"] = [Player(i, p[1], a, rig) for i, p in enumerate(ports)]
        end = time.monotonic() + (a.idle or a.secs)
        for p in rig["players"] if not a.idle else ():
            p.start()
        while a.idle and time.monotonic() < end:
            for p in rig["players"]:
                p.hold("START", 6)
            time.sleep(15)
        while time.monotonic() < min(end, rig.get("end", end)) and rig["own"] < a.presses:
            time.sleep(1 if a.events else 5)
            if a.events and events_over(rig, a.events):
                say("event %d is over" % a.events)
                break
            if a.worse and rig["own"] >= a.presses // 2 and "worse" not in rep:
                rep["worse"] = a.worse      # the second half of the session on another line
                for p in ports:
                    dl(p[0], {"line": a.worse})
                say("line -> %s" % a.worse)
        rig["stop"].set()
        say("%d taps by a competing player (%s)" % (rig["own"], ", ".join("seat %d: %d" % (p.seat + 1, p.own)
                                                                         for p in rig["players"])))
        time.sleep(12)                  # one more 10 s report line and digest on each helper
        rep["shots"] = rig["shots"] + [padserver.ctl(p[1], ["shot", "end"], timeout=30) for p in ports]
        for i, lg in enumerate(logs):
            text = lg.read_text(errors="replace")
            rep["c%d" % (i + 1)] = dict(
                digests=re.findall(r"bundles 0-(\d+) digest (\w+)", text),
                local=re.findall(r"seat (\d+) \(\w+\) played its own pad for frames (\d+)-(\d+) \(([^)]*)\)", text),
                began=re.findall(r"seat (\d+) \(\w+\) plays its own pad at once from frame (\d+)", text),
                delays=re.findall(r"\d\d:\d\d:\d\d.*?(input delay.*)", text),
                desyncs=re.findall(r"desyncs (\d+)", text)[-3:],
                left=re.findall(r"(our player pressed A\+B\+C\+Start[^\n]*|seat \d+ \(\w+\) left[^\n]*|"
                                r"\w+ left the game[^\n]*)", text)[:6],
                frames=(re.findall(r"lockstep \w+: (\d+) frames/s", text) or ["?"])[-3:],
                last_report=(re.findall(r"our Saturn: (run \d+.*?rx errors \d+)", text) or [""])[-1])
            say("c%d: %s" % (i + 1, rep["c%d" % (i + 1)]["last_report"][:200]))
    finally:
        rig["stop"].set()
        for d, p in zip(dirs, ports):
            subprocess.run(["/usr/bin/python3", str(HERE / "macemu.py"), "stop", "--dir", str(d),
                            "--ports", ",".join(map(str, p))], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            os.killpg(mm.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        (out / "report.json").write_text(json.dumps(rep, indent=1))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out")
    ap.add_argument("--online", required=True, help="the folder holding the disc's folder (tools/mkonline.py's OUTDIR/"
                    "AetherOnlineGames)")
    ap.add_argument("--boot", default="Winter Heat (Aether)")
    ap.add_argument("--line", default="14400,15", metavar="BPS,MS")
    ap.add_argument("--worse", metavar="BPS,MS", help="this line model from half the presses on")
    ap.add_argument("--seats", type=int, default=2, choices=(2, 3, 4))
    ap.add_argument("--loss", type=lambda v: (v.split(",")[0], int((v.split(",") + ["1"])[1])), metavar="PCT[,SEED]",
                    help="that share of each line's frames arrives damaged and is sent again (emu/modemline.py)")
    ap.add_argument("--leave", type=lambda v: tuple(int(x) for x in v.split(",")), metavar="SEAT,N,SECS,SKIER",
                    help="at SKIER's N-th tap in a turn of its own SEAT holds A+B+C+START; the session ends SECS later")
    ap.add_argument("--mode", default="fixed", choices=("fixed", "adaptive"))
    ap.add_argument("--delay", type=int, default=7)
    ap.add_argument("--pin", action="store_true", help="the session file pins the delay")
    ap.add_argument("--presses", type=int, default=90)
    ap.add_argument("--events", type=int, default=0, metavar="N", help="end once seat 1's game has left its N-th event")
    ap.add_argument("--menu", type=int, default=12, help="cursor moves on the main menu")
    ap.add_argument("--options", type=int, default=0, metavar="N", help="then OPTIONS, N moves there, and back")
    ap.add_argument("--other", type=int, default=0, metavar="N", help="then seat 2's pad and seat 1's move the main "
                    "menu's cursor in turn N times, and seat 2's START picks")
    ap.add_argument("--both", type=int, default=0, metavar="N", help="then both pads press in the main menu at once, N "
                    "times each at their own pace")
    ap.add_argument("--menu-only", type=float, default=0, metavar="SECS", help="end this long after the pick")
    ap.add_argument("--pair", type=int, default=12, help="seat 1's single taps while two or more compete")
    ap.add_argument("--gap", type=float, default=0.7)
    ap.add_argument("--start-test", type=int, default=0, metavar="N")
    ap.add_argument("--early", type=float, default=0, metavar="SECS", help="when a heat of two or more begins, seat 1 "
                    "taps A singly for this long and the others press nothing")
    ap.add_argument("--heats", type=int, default=0, metavar="N", help="with --early: end after the N-th such heat's taps")
    ap.add_argument("--eager", type=float, default=0, metavar="SECS", help="a console taps A five times a second for "
                    "this long from the moment its own turn shows")
    ap.add_argument("--helper", help="another sbhelper.py (a before/after pair)")
    ap.add_argument("--idle", type=float, default=0, metavar="SECS")
    ap.add_argument("--secs", type=float, default=900)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))   # run()'s finally stops the consoles
    return run(ap.parse_args())


if __name__ == "__main__":
    sys.exit(main())
