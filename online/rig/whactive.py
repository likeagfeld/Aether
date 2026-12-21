#!/usr/bin/env python3
"""EXPERIMENT (game-feel audit): the active player's input delay in Winter Heat. Two Beetle consoles (rig/macemu.py
--cd, each call on emu/dlink.py's line model) on a PROBE=1 disc, a session file, rig/fakemm.py for the links, the
helper's --lag-probe on both. Seat 1's helper hosts.

  /usr/bin/python3 rig/whactive.py OUT --online DIR [--boot "Winter Heat (Aether)"] [--line 14400,15]
        [--mode fixed|adaptive] [--delay 7] [--edge] [--plan "FRAME:SEAT:DELAY;..."] [--presses 60]
        [--probe-extra first=600]

--edge: both helpers --sync edge (Per player's machinery) with the delay pinned, so only --plan moves a seat.
--plan: the session file's edge_sched: from FRAME seat SEAT (1-based) plays at DELAY runs (255: an idle pad).
--event: both helpers play rig/lsharness.py's Winter Heat script for their seat (--lag-probe wh,until=RUN) to ski
jumping's first turn, then go still and seat 1's real pad (emu/padserver.py) taps A --presses times about a
second apart: the press is the frame
watch.log shows the button held, the reaction the frame the game's pad history (0x0606D4B4) changes.
OUT/report.json: per press (F, R-F on each console), stalls and digests.
OUT/c1|c2/current/mac/watch.log: each console's run, hook stall count and menu cursor by emulator frame (dlink)."""

import argparse
import json
import random
import os
import re
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "emu"))
import padserver  # noqa: E402
MM_HTTP, MM_STUN = 18879, 18878
PORTS = ((18991, 18992, 22191, 18993, 22192), (18981, 18982, 22181, 18983, 22182))    # DL, CTL, UDP, WEB, CALL
NAMES = ("WHA1", "WHA2")
S_RUN, S_STALLS, CURSOR = "06002100", "06002114", "06061E37"    # hook.sym _S (+20: aux[LS_STALLS]); hook.c LS_PROBE
TURN, PAD_HIST = "060601F8", "0606D4B4"     # a byte per player, 1 while it competes; player 1's per-field pad history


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


def turn_of(ctl):
    r = padserver.ctl(ctl, ["peek", TURN, "4"], timeout=20)
    m = re.search(r'"%s": *"([0-9a-fA-F]{8})"' % TURN, r or "")
    return m.group(1).lower() if m else None


def event(a, rep):
    """The helpers' script (--lag-probe wh,until=RUN) plays both seats to ski jumping's first turn; then seat 1's taps."""
    ctls = [p[1] for p in PORTS]
    t0 = time.monotonic()
    while True:
        r = padserver.ctl(ctls[0], ["peek", S_RUN, "4"], timeout=20)
        m = re.search(r'"%s": *"([0-9a-fA-F]{8})"' % S_RUN, r or "")
        run_now = int(m.group(1), 16) if m else 0
        if a.until + 60 <= run_now < 1 << 24:   # the hook's bss before it boots is not a run
            break
        if time.monotonic() - t0 > a.secs:
            raise SystemExit("run %d, not %d, in %.0f s" % (run_now, a.until + 60, a.secs))
        time.sleep(2)
    rep["turn_start"] = turn_of(ctls[0])
    say("run %d, turn bytes %s: seat 1's taps begin" % (run_now, rep["turn_start"]))
    rng = random.Random(1)
    for n in range(a.presses):
        padserver.ctl(ctls[0], ["hold", "A", "6"], timeout=20)      # the history showed A only (not UP/DOWN, not B)
        time.sleep(0.9 + 0.4 * rng.random())
    rep["turn_end"] = turn_of(ctls[0])


def run(a):
    out = Path(a.out).resolve()
    out.mkdir(parents=True)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1",
               SBHELPER_LAN_PORTS="%d,%d" % (PORTS[0][2], PORTS[1][2]))
    mm = subprocess.Popen(["/usr/bin/python3", str(HERE / "fakemm.py"), "--http", str(MM_HTTP), "--stun", str(MM_STUN)],
                          stdout=open(out / "fakemm.log", "w"), stderr=subprocess.STDOUT, start_new_session=True)
    sfile = out / "session.json"
    probe = "wh,n=%d%s" % (a.presses, "," + a.probe_extra if a.probe_extra else "")
    if a.event or a.idle:               # a scenario far past the session: the helper presses nothing
        probe = "wh,first=9000000,n=1,until=%d" % a.until
    hargs = ("--session %s --matchmaker http://127.0.0.1:%d/match_service.php --stun 127.0.0.1:%d --lan-addr 127.0.0.1 "
             "--lan-ports %s --lag-probe %s%s" % (
                 sfile, MM_HTTP, MM_STUN, env["SBHELPER_LAN_PORTS"], probe, " --sync edge" if a.edge else ""))
    plan = [[int(x) for x in step.split(":")] for step in filter(None, (a.plan or "").split(";"))]
    rep = dict(line=a.line, mode=a.mode, delay=a.delay, edge=a.edge, plan=a.plan, probe=probe, event=a.event)
    dirs = [out / "c1", out / "c2"]
    logs = [d / "current" / "mac" / "sbhelper.log" for d in dirs]
    try:
        time.sleep(1)
        for d, name, p in zip(dirs, NAMES, PORTS):
            subprocess.run(["/usr/bin/python3", str(HERE / "macemu.py"), "start", "--dir", str(d), "--name", name,
                            "--cd", "--online", a.online, "--boot", a.boot, "--helper-args", hargs,
                            "--ports", ",".join(map(str, p))] + (["--line", a.line] if a.line else []) +
                           (["--helper", a.helper] if a.helper else []),
                           check=True, stdout=open(out / ("macemu-%s.log" % name), "w"), stderr=subprocess.STDOUT,
                           env=env)
        game = wait_log(logs[0], r"HELLO ver \d+ caps \w+ game (\w{8})", 240).group(1)
        wait_log(logs[1], r"HELLO ver \d+ caps \w+ game (\w{8})", 240)
        sfile.write_text(json.dumps(dict(seats=list(NAMES), delay=a.delay, pad=2, mode=a.mode, pin=a.pin or a.edge,
                                         game=game, edge_sched=plan)))
        for lg in logs:
            wait_log(lg, r"our Saturn said GO", 300)
        say("lockstep started (game %s)" % game)
        for p in PORTS:
            dl(p[0], {"watch": [["run", S_RUN, 4], ["stalls", S_STALLS, 2], ["turn", TURN, 4]] +
                               ([["cur", PAD_HIST, 6]] if a.event else [["cur", CURSOR, 1]])})
        if a.event:
            event(a, rep)
        elif a.idle:                    # any game: Start on both pads now and then, the helpers' 10 s lines the result
            end = time.monotonic() + a.idle
            while time.monotonic() < end:
                for p in PORTS:
                    padserver.ctl(p[1], ["hold", "START", "6"], timeout=20)
                time.sleep(15)
        else:
            wait_log(logs[0], r"lag probe summary (\{.*\})", a.secs)
            wait_log(logs[1], r"lag probe summary (\{.*\})", 60)
        time.sleep(12)                  # one more 10 s report line and digest on each helper
        for i, (d, p) in enumerate(zip(dirs, PORTS)):
            r = subprocess.run(["/usr/bin/python3", str(HERE / "macemu.py"), "ctl", "shot", "end", "--dir", str(d),
                                "--ports", ",".join(map(str, p))], capture_output=True, text=True)
            rep["shot%d" % (i + 1)] = r.stdout.strip()
        for i, lg in enumerate(logs):
            text = lg.read_text(errors="replace")
            c = dict(summary=None if a.event or a.idle else json.loads(re.findall(r"lag probe summary (\{.*\})", text)[-1]),
                     presses=[(int(k), int(s), int(f), w) for k, s, f, w in
                              re.findall(r"lag probe: press (\d+) by seat (\d+) at run (\d+): (.*)", text)],
                     digests=re.findall(r"bundles 0-(\d+) digest (\w+)", text),
                     delays=re.findall(r"\d\d:\d\d:\d\d.*?((?:input delay|seat \d+'s delay|seat \d+ at delay).*)", text),
                     desyncs=re.findall(r"desyncs (\d+)", text)[-3:],
                     last_report=(re.findall(r"our Saturn: (run \d+.*?rx errors \d+)", text) or [""])[-1])
            rep["c%d" % (i + 1)] = c
            say("c%d: %s" % (i + 1, c["last_report"][:160] if a.event or a.idle else re.findall(r"lag probe \w+: R-F.*", text)[-1]))
    finally:
        for d, p in zip(dirs, PORTS):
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
    ap.add_argument("--online", required=True, help="the folder holding the PROBE=1 disc folder (mkonline.py --probe)")
    ap.add_argument("--boot", default="Winter Heat (Aether)")
    ap.add_argument("--line", default="14400,15", metavar="BPS,MS")
    ap.add_argument("--mode", default="fixed", choices=("fixed", "adaptive"))
    ap.add_argument("--delay", type=int, default=7)
    ap.add_argument("--pin", action="store_true", help="the session file pins the delay")
    ap.add_argument("--edge", action="store_true")
    ap.add_argument("--plan")
    ap.add_argument("--presses", type=int, default=60)
    ap.add_argument("--probe-extra", default="", help="more --lag-probe settings, e.g. first=600,gap=60")
    ap.add_argument("--event", action="store_true")
    ap.add_argument("--idle", type=float, default=0, metavar="SECS",
                    help="no probe (any game, --boot): Start tapped on both pads every 15 s for SECS")
    ap.add_argument("--helper", help="another sbhelper.py (a before/after pair)")
    ap.add_argument("--until", type=int, default=3600, help="--event: the helpers' script plays to this run")
    ap.add_argument("--secs", type=float, default=900)
    return run(ap.parse_args())


if __name__ == "__main__":
    sys.exit(main())
