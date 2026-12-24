#!/usr/bin/env python3
"""Reads the two helpers' logs of a hardware session and prints one row a game start: PASS, FAIL or SHORT, with the
log line that decides it. The driver's own verdict is never the result: every number here is the helpers'.

  python3 hwread.py A.log B.log [--driver A.jsonl B.jsonl] [--json out.json] [--min-runs 200]

A log is `journalctl -u aether-sbhelper -o short` output or the helper's own lines ("HH:MM:SS,mmm text"). The two logs
are paired by the lockstep session number both helpers print. For each session:
  FAIL   a console missing from the session; no GO; the host counted a differing check (with its first frame) or its
         count is not in the log; the two helpers' digests of the pads differ (the first bundle count that differs);
         the call was lost in the game; a console did not come back to the menu (or its return is not in the log);
         fewer runs than --min-runs
A Per player game (the helper's "--sync edge: every helper decides its own seat's pads"): the host's "desyncs 0" is
not a result there, since no game-state check is compared in that mode; such a row is never PASS but INPUTS EQUAL
(every digest both logs have is equal), and exit code 0 still. A game that asked for Per player and was bundled by
the host instead (the helper's "Per player off (why)", or the driver's record of the mode it asked for) is a FAIL.
"delay" is the last input delay (per seat in a Per player game, with the most any seat had).
"seen in play" is the user's own answer to hwlook.py's prompt (yes, no, not looked): what a person saw on the TVs,
beside the log's columns; it never changes a row's verdict, and the log cannot say it.
"start to GO s" is, in each helper's own log and by its own clock, from "the room's start G: our Saturn is told to
load it" (the host's Start reaching that helper) to "lockstep SID: our Saturn said GO": the disc's load, and for a
game with a shared save the save sent and read back. "launch s" is the kept line's figure within it (LOADING to the
disc's first bytes).
"return s" is the kept line's own figure (reset to reattach); "end to menu s" is from the game's end to "our Saturn
is back from its game", which a helper with no kept line (the emulator bench) prints too.
  SHORT  nothing failed, but the session ended before the first digest (600 bundles): equality was not shown
  PASS   every digest both logs have is equal, 0 differing checks, both consoles back at the menu
Go-backs, rx errors, bad packets and drops are listed and do not fail a row. A start the host's room made with no
session after it is a FAIL row of its own ("never armed").
Python 3.7+, standard library only."""

import argparse
import collections
import io
import json
import re
import sys

T_RE = re.compile(r"(?:(\d{4})-(\d\d)-(\d\d) )?(\d\d):(\d\d):(\d\d),(\d{3})")
SEAT_RE = re.compile(r"lockstep ([0-9A-F]{8}): (seat (\d+)|watching) of (\d+), delay (\d+), game ([0-9A-F]{8}), .*?; "
                     r"(we are the host|host [0-9a-f]+)")
DIGEST_RE = re.compile(r"lockstep ([0-9A-F]{8}): bundles 0-(\d+) digest ([0-9a-f]+)")
STAT_RE = re.compile(r"lockstep ([0-9A-F]{8})(?: ended \((.*?)\))?: .*?frame (-?\d+)(?:, delay (\d+))?; our Saturn: run (-?\d+), "
                     r".*?(\d+) go-backs \((\d+) bundles resent\), (\d+) runs filled, (\d+) bad packets, "
                     r".*?its counts: stalls (\d+), drops (\d+), rx errors (\d+)(.*)$")
ENDED_RE = re.compile(r"lockstep ([0-9A-F]{8}) ended \((.*?)\)(?::|$)")       # any end line, whatever follows it
LEFT_STALL_RE = re.compile(r"lockstep ([0-9A-F]{8}): --sync edge: seat (\d+)(?: \([^)]*\))?: its helper silent ([\d.]+) s; "
                           r"an idle pad")
HOUSE_RE = re.compile(r"household link (?:to )?(.+?) (?:over )?(lan|public)\b")   # the path to a helper of our house
SILENT0_RE = re.compile(r"our Saturn \(seat \d+\) silent ([\d.]+) s; last packet: run 0\b")
DESYNC_RE = re.compile(r"; desyncs (\d+|unknown)(?: \(first at frame (\d+):)?")
COMPARED_RE = re.compile(r"; checks compared: (?:(\d+) runs|none)")   # a helper that says what it compared
PARTS_RE = re.compile(r"; checks first differed: (.*?)(?:;|$)")
START_RE = re.compile(r"room ([0-9A-F]{8}): start ([0-9A-F]{8}) (.+?): (\d+) playing")
REFUSED_RE = re.compile(r"room ([0-9A-F]{8}): the start is refused: (.*)$")    # an old helper and Per player
UNCOMPARED_RE = re.compile(r"lockstep ([0-9A-F]{8}): ((?:our Saturn's )?checks (?:are )?not compared: .*)$")
DROPPED = "dropped while our helper was silent"         # a seat's end reason: the others played on without it
TOLD_RE = re.compile(r"the room's start ([0-9A-F]{8}): our Saturn is told to load it")
LOADING_RE = re.compile(r"(?<!: )LOADING ([0-9A-F]{8}) (.+)$")
EDGE_RE = re.compile(r"lockstep ([0-9A-F]{8}): --sync edge: every helper decides its own seat's pads")
EDGE_OFF_RE = re.compile(r"lockstep: room session ([0-9A-F]{8}) (?:Per player|--sync edge) off \((.*)\): the host bundles")
EDGE_DELAY_RE = re.compile(r"lockstep ([0-9A-F]{8}): (?:--sync edge: seat (\d+)'s delay \d+ -> (\d+) from frame|"
                           r"Per player: seat (\d+) starts at delay (\d+))")
DIGEST_EVERY = 600
MODE_NAMES = {"edge": "Per player", "adaptive": "adaptive", "fixed": "fixed", "breaks": "breaks"}


def parse_lines(lines):
    """[(seconds, text, raw line)] for the helper's lines, in order. A log with no dates counts days by itself."""
    out, day, last = [], 0, None
    for raw in lines:
        raw = raw.rstrip("\r\n")
        cut = raw.find(" sbhelper ")
        ms = list(T_RE.finditer(raw if cut < 0 else raw[:cut]))
        if not ms:
            continue
        m = ms[-1]
        if cut >= 0:
            text = raw[cut + 10:]
            text = text.split(" ", 1)[1] if text.split(" ", 1)[0] in ("INFO", "WARNING", "ERROR", "DEBUG") and \
                " " in text else text
        else:
            text = raw[m.end():].lstrip()
        tod = int(m.group(4)) * 3600 + int(m.group(5)) * 60 + int(m.group(6)) + int(m.group(7)) / 1000.0
        if m.group(1):
            t = (int(m.group(1)) * 372 + int(m.group(2)) * 31 + int(m.group(3))) * 86400.0 + tod
        else:
            if last is not None and tod < last - 43200:
                day += 1
            last = tod
            t = day * 86400.0 + tod
        out.append((t, text, raw))
    return out


def clock(raw):
    ms = list(T_RE.finditer(raw))
    return ms[-1].group(0)[-12:] if ms else "?"


class Log:
    """One helper's log: its lockstep sessions, the launches before them, the returns after them."""

    def __init__(self, lines, name):
        self.name = name
        self.sessions = collections.OrderedDict()
        self.starts = []                # the room's starts this helper made as the host: dict(t, game, title, raw)
        self.titles = {}
        ev = parse_lines(lines)
        self.refused = []               # starts the room refused: dict(t, why, raw)
        self.lines = len(ev)
        cur = None                      # the session under way
        load = None                     # the launch under way: dict(t, game, raw, secs, failed)
        ret = None                      # the session whose return is awaited
        back = None                     # the session whose Saturn is not yet back at the menu
        edge, edge_off = set(), {}      # sessions said to be Per player, or refused it, before their seat line
        told = {}                       # game -> when this helper's Saturn was told to load it for a room's start
        path = None                     # the household link's path as last logged: lan or public
        for t, text, raw in ev:
            m = START_RE.search(text)
            if m:
                self.titles[m.group(2)] = m.group(3)
                self.starts.append(dict(t=t, game=m.group(2), title=m.group(3), raw=raw, sid=None, after=[]))
                continue
            m = HOUSE_RE.search(text)
            if m and not SEAT_RE.search(text):
                path = m.group(2)
                continue
            m = REFUSED_RE.search(text)
            if m:
                self.refused.append(dict(t=t, why=m.group(2), raw=raw))
                continue
            m = TOLD_RE.search(text)
            if m:                           # the room's start reaches this helper: Start, by this helper's clock
                told[m.group(1)] = t
                continue
            m = LOADING_RE.search(text)
            if m and not text.startswith("keep-line"):
                self.titles.setdefault(m.group(1), m.group(2))
                load = dict(t=t, game=m.group(1), raw=raw, secs=None, failed=None)
                continue
            if text.startswith("keep-line: reattached after ") and load is not None and load["secs"] is None:
                load["secs"], load["raw"] = float(text.split()[3]), raw
                continue
            if text.startswith("keep-line: no reattach after ") and (cur is None or cur["ended"] is not None):
                if load is not None:
                    load["failed"] = raw
                if self.starts and self.starts[-1]["sid"] is None:
                    self.starts[-1]["after"].append(raw)
                continue
            if text.startswith("keep-line: return: reattached after ") and ret is not None:
                ret["return_s"], ret["return_raw"] = float(text.split()[4]), raw
                ret = None
                continue
            if text.startswith("keep-line: return: no reattach after ") and ret is not None:
                ret["return_fail"] = raw
                ret = None
                continue
            if text.startswith("our Saturn is back from its game") and back is not None:
                back["back_s"], back["back_raw"] = round(t - back["ended_t"], 1), raw
                back = None
                continue
            m = EDGE_RE.search(text)
            if m:
                edge.add(m.group(1))
                if m.group(1) in self.sessions:
                    self.sessions[m.group(1)]["edge"] = True
                continue
            m = EDGE_OFF_RE.search(text)
            if m:
                edge_off[m.group(1)] = (m.group(2), raw)
                continue
            m = SEAT_RE.search(text)
            if m:
                back = None
                cur = dict(edge=m.group(1) in edge, edge_off=edge_off.get(m.group(1)), seat_delay={}, delay_max=None,
                           release_stalls=0,sid=m.group(1), seat=int(m.group(3)) if m.group(3) else None, seats=int(m.group(4)),
                           game=m.group(6), host=m.group(7) == "we are the host", t=t, raw=raw, go=None, digests={},
                           stat=None, ended=None, ended_raw=None, lost=[], leave=None, reset=None, return_s=None,
                           return_raw=None, return_fail=None, back_s=None, back_raw=None, ended_t=None, launch_s=None, launch_raw=None, desync_raw=None,
                           told_t=told.pop(m.group(6), None), start_go_s=None,
                           silent=[], uncompared=[], leave_stall=None, silent0=None, hist={},
                           path=(HOUSE_RE.search(text).group(2) if HOUSE_RE.search(text) else path))
                if load is not None and load["game"] == cur["game"]:
                    cur["launch_s"], cur["launch_raw"] = load["secs"], load["raw"]
                load = None
                self.sessions[cur["sid"]] = cur
                for s in reversed(self.starts):
                    if s["sid"] is None and s["game"] == cur["game"]:
                        s["sid"] = cur["sid"]
                        break
                continue
            if cur is None:
                continue
            sid = cur["sid"]
            m = EDGE_DELAY_RE.search(text)
            if m and m.group(1) == sid:
                seat, d = (int(m.group(2)), int(m.group(3))) if m.group(2) else (int(m.group(4)), int(m.group(5)))
                cur["seat_delay"][seat] = d
                cur["delay_max"] = max(d, cur["delay_max"] or 0)
                frame = re.search(r"delay (\d+) -> \d+ from frame (\d+)", text)
                if frame and seat not in cur["hist"]:       # no "starts at" line: the delay before the first change
                    cur["hist"][seat] = [(None, int(frame.group(1)))]
                cur["hist"].setdefault(seat, []).append((int(frame.group(2)) if frame else None, d))
                continue
            if text.startswith("lockstep %s: release stalled at frame" % sid):
                cur["release_stalls"] += 1
                continue
            if text.startswith("lockstep %s: our Saturn said GO" % sid):
                cur["go"] = t
                if cur["told_t"] is not None:
                    cur["start_go_s"] = round(t - cur["told_t"], 1)
                continue
            m = DIGEST_RE.search(text)
            if m and m.group(1) == sid:
                cur["digests"][int(m.group(2)) + 1] = (m.group(3), raw)
                continue
            m = STAT_RE.search(text)
            if m and m.group(1) == sid:
                st = dict(frame=int(m.group(3)), delay=int(m.group(4)) if m.group(4) else None,
                          run=int(m.group(5)), go_backs=int(m.group(6)),
                          resent=int(m.group(7)), filled=int(m.group(8)), bad=int(m.group(9)), stalls=int(m.group(10)),
                          drops=int(m.group(11)), rx_errors=int(m.group(12)), desyncs=None, first=None, parts=None,
                          compared=None)
                d = DESYNC_RE.search(m.group(13))
                if d:
                    parts = PARTS_RE.search(m.group(13))
                    c = COMPARED_RE.search(m.group(13))     # None: an older helper, which does not say
                    st.update(desyncs=None if d.group(1) == "unknown" else int(d.group(1)),
                              first=int(d.group(2)) if d.group(2) else None,
                              parts=parts.group(1) if parts else None,
                              compared=None if c is None else int(c.group(1) or 0))
                    seats_text = re.search(r"; (checks compared: .*?)(?:; seats given up|$)", m.group(13))
                    st["checks_text"] = seats_text.group(1) if seats_text else None
                    if st["desyncs"] and cur["desync_raw"] is None:
                        cur["desync_raw"] = raw
                cur["stat"] = st
                if m.group(2) is not None:
                    cur["ended"], cur["ended_raw"], cur["ended_t"] = m.group(2), raw, t
                    ret = back = cur
                continue
            m = ENDED_RE.search(text)
            if m and m.group(1) == sid and cur["ended"] is None:    # an end line the pattern above did not take
                cur["ended"], cur["ended_raw"], cur["ended_t"] = m.group(2), raw, t
                ret = back = cur
                continue
            m = LEFT_STALL_RE.search(text)
            if m and m.group(1) == sid:     # Per player: the one who stays waits this long for a seat that left
                cur["leave_stall"] = (int(m.group(2)), float(m.group(3)))
                continue
            m = UNCOMPARED_RE.search(text)
            if m and m.group(1) == sid:
                if m.group(2) not in cur["uncompared"]:
                    cur["uncompared"].append(m.group(2))
                continue
            if cur["ended"] is None:
                if re.search(r"call \d+ closed", text) or text.startswith("keep-line: no reattach") or \
                        ("our Saturn silent" in text and "(reset?)" in text):
                    cur["lost"].append(raw)
                elif SILENT0_RE.search(text):
                    cur["silent0"] = float(SILENT0_RE.search(text).group(1))
                elif "our Saturn (seat" in text and "silent" in text:
                    cur["silent"].append(raw)
                elif "pressed A+B+C+Start at run" in text:
                    cur["leave"] = raw
            if "hook resets the console" in text and sid in text:
                cur["reset"] = raw
                if ret is None and cur["ended"] is not None:
                    ret = cur


def read_log(path, name=None):
    with io.open(path, encoding="utf-8", errors="replace") as f:
        return Log(f, name or path)


def _pair(a, b, f):
    return "%s/%s" % tuple("-" if x is None else f(x) for x in (a, b))


def judge(sid, sa, sb_, names, min_runs):
    """One session's row from the two helpers' records of it (either may be None)."""
    both = [s for s in (sa, sb_) if s is not None]
    one = both[0]
    row = dict(sid=sid, game=one["game"], t=one["t"], verdict="PASS", why=None, evidence=None, warn=[],
               runs=[s["stat"]["run"] if s and s["stat"] else None for s in (sa, sb_)],
               go_backs=[s["stat"]["go_backs"] if s and s["stat"] else None for s in (sa, sb_)],
               rx_errors=[s["stat"]["rx_errors"] if s and s["stat"] else None for s in (sa, sb_)],
               bad_packets=[s["stat"]["bad"] if s and s["stat"] else None for s in (sa, sb_)],
               drops=[s["stat"]["drops"] if s and s["stat"] else None for s in (sa, sb_)],
               launch_s=[s["launch_s"] if s else None for s in (sa, sb_)],
               start_go_s=[s["start_go_s"] if s else None for s in (sa, sb_)],
               at=(T_RE.search(one["raw"]).group(0) if T_RE.search(one["raw"]) else None), seats=one["seats"],
               left=[x for x in (s["leave"] for s in both) if x],
               return_s=[s["return_s"] if s else None for s in (sa, sb_)],
               back_s=[s["back_s"] if s else None for s in (sa, sb_)],
               host=names[0] if sa and sa["host"] else names[1] if sb_ and sb_["host"] else None,
               desyncs=None, first_differed=None, digests_equal=0, digests_common=0, digest_to=None,
               ended=one["ended"], mode="per player" if one["edge"] else "host-bundled", delay=None, delay_max=None)
    fails = []

    def fail(why, raw):
        fails.append((why, raw))

    for s, n, other in ((sa, names[0], names[1]), (sb_, names[1], names[0])):
        if s is None:
            fail("only in %s's log: %s's helper has no session %s" % (other, n, sid), one["raw"])
    for s, n in ((sa, names[0]), (sb_, names[1])):
        if s is not None and s["go"] is None:
            fail("%s's Saturn never said GO" % n, s["raw"])
        if s is not None and s["ended"] and DROPPED in s["ended"]:
            fail("%s's helper was dropped while it was silent: the others played on without its Saturn" % n,
                 s["ended_raw"])
    host = next((s for s in both if s["host"]), None)
    per = one["edge"]
    if len(set(s["edge"] for s in both)) > 1:
        fail("the two helpers disagree on the mode: Per player in %s's log only" % (
            names[0] if sa["edge"] else names[1]), one["raw"])
    for s in both:
        if s["edge_off"] and not s["edge"]:
            fail("Per player was asked for and the host bundled instead (%s)" % s["edge_off"][0], s["edge_off"][1])
    src = host or one
    stall = next((s["leave_stall"] for s in both if s["leave_stall"]), None)
    row["leave_stall_s"] = stall[1] if stall else None
    if stall:
        row["warn"].append("the console that stayed stood still about %g s when seat %d left (Per player)" % (
            stall[1], stall[0]))
    paths = sorted(set(s["path"] for s in both if s["path"]))
    row["path"] = "/".join(paths) or None
    row["delay_hist"] = dict((k, list(v)) for k, v in sorted(src["hist"].items())) if per else {}
    if row["delay_hist"]:
        row["warn"].append("delay changes: " + "; ".join("P%d %s" % (k, ", ".join(
            "%d -> %d at frame %d" % (v[i - 1][1], v[i][1], v[i][0]) for i in range(1, len(v))) or "none")
            for k, v in row["delay_hist"].items()))
    if per:
        d = src["seat_delay"]
        row["delay"] = ", ".join("P%d %d" % (k, d[k]) for k in sorted(d)) or None
        row["delay_max"] = src["delay_max"]
    elif src["stat"] is not None and src["stat"]["delay"] is not None:
        row["delay"] = str(src["stat"]["delay"])
    says = [s for s in ([host] if host is not None else []) + both
            if s["stat"] is not None and s["stat"]["compared"] is not None]     # helpers that say what they compared
    told = [s for s in says if s["stat"]["compared"] and s["stat"]["desyncs"] is not None]
    row["compared"] = told[0]["stat"]["compared"] if told else None
    if told and told[0]["stat"].get("checks_text"):
        row["warn"].append(told[0]["stat"]["checks_text"])      # per seat, the members that are not ours too
    if says:
        host = told[0] if told else None        # the count is the comparing helper's, in either mode
    if (says and told) or (not says and not per and host is not None and host["stat"] is not None
                           and host["stat"]["desyncs"] is not None):
        st = host["stat"]
        row["desyncs"], row["first_differed"] = st["desyncs"], st["first"]
        if st["desyncs"]:
            fail("%d checks differed, the first at frame %s%s" % (
                st["desyncs"], st["first"], " (%s)" % st["parts"].strip() if st["parts"] else ""),
                host["desync_raw"] or host["ended_raw"] or host["raw"])
    third = len(both) == 2 and host is None and not says and not any(s["host"] for s in both)
    if row["desyncs"] is None and len(both) == 2 and not per and not says and not third:
        fail("the host's count of differing checks is not in the log%s" % (
            "" if host is not None else " (neither log is the session's host's)"),
            (host or one)["ended_raw"] or (host or one)["raw"])
    if sa is not None and sb_ is not None:
        common = sorted(set(sa["digests"]) & set(sb_["digests"]))
        row["digests_common"] = len(common)
        last_equal = None
        for n in common:
            if sa["digests"][n][0] != sb_["digests"][n][0]:
                fail("the pads differ: bundles 0-%d digest %s on %s, %s on %s (equal up to %s)" % (
                    n - 1, sa["digests"][n][0], names[0], sb_["digests"][n][0], names[1],
                    "bundle %d" % (last_equal - 1) if last_equal else "nothing"), sb_["digests"][n][1])
                break
            row["digests_equal"] += 1
            last_equal = n
        row["digest_to"] = last_equal - 1 if last_equal else None
        if last_equal and not any(f[0].startswith("the pads differ") for f in fails):
            row["evidence"] = sa["digests"][last_equal][1]
    for s, n in ((sa, names[0]), (sb_, names[1])):
        if s is None:
            continue
        if s["lost"]:
            fail("%s's call was lost in the game" % n, s["lost"][0])
        if s["return_fail"]:
            fail("%s's Saturn did not come back to the menu" % n, s["return_fail"])
        elif s["return_s"] is None and s["back_s"] is None:
            fail("%s's return to the menu is not in the log" % n, s["ended_raw"] or s["raw"])
        if s["ended"] is None:
            fail("%s's log has no end of the session" % n, s["raw"])
        elif s["stat"] is not None and s["stat"]["run"] < min_runs:
            fail("%s's Saturn played only %d runs" % (n, s["stat"]["run"]), s["ended_raw"])
        st = s["stat"] or {}
        for key, label in (("go_backs", "go-backs"), ("rx_errors", "rx errors"), ("bad", "bad packets"),
                           ("drops", "drops")):
            if st.get(key):
                row["warn"].append("%s: %d %s" % (n, st[key], label))
        if s["silent0"] is not None:
            row["warn"].append("%s: its Saturn was silent %.1f s before its first step (run 0)" % (n, s["silent0"]))
        if s["silent"]:
            row["warn"].append("%s: its Saturn was silent %d times" % (n, len(s["silent"])))
        row["warn"] += ["%s: %s" % (n, x) for x in s["uncompared"]]
        if s["release_stalls"]:
            row["warn"].append("%s: %d releases stalled" % (n, s["release_stalls"]))
    if fails:
        row["verdict"], row["why"], row["evidence"] = "FAIL", "; ".join(f[0] for f in fails), fails[0][1]
        row["fails"] = [f[0] for f in fails]
    elif not row["digests_common"]:
        row["verdict"] = "SHORT"
        row["why"] = "no digest in both logs (the first is at %d bundles): equality was not shown" % DIGEST_EVERY
        row["evidence"] = one["ended_raw"]
    elif third and not told:
        row["verdict"] = "INPUTS"
        row["why"] = ("inputs equal (%d digests, to bundle %d); the host's helper is neither of these two, so its "
                      "count of differing checks is not here" % (row["digests_equal"], row["digest_to"]))
    elif says and not told:
        row["verdict"] = "INPUTS"
        row["why"] = ("inputs equal (%d digests, to bundle %d); game state not compared (the helper compared no "
                      "checks)" % (row["digests_equal"], row["digest_to"]))
    elif per and not told:  # an older helper's "desyncs 0" says nothing here: it compared no check in a Per player game
        row["verdict"] = "INPUTS"
        row["why"] = "inputs equal (%d digests, to bundle %d); game state not compared in a Per player game" % (
            row["digests_equal"], row["digest_to"])
    return row


def pair(la, lb, min_runs=200, driver=(), looks=()):
    """The rows, in the order of the session's starts."""
    names = (la.name, lb.name)
    titles = dict(lb.titles)
    titles.update(la.titles)
    rows = []
    for sid in list(la.sessions) + [s for s in lb.sessions if s not in la.sessions]:
        row = judge(sid, la.sessions.get(sid), lb.sessions.get(sid), names, min_runs)
        row["title"] = titles.get(row["game"], row["game"])
        rows.append(row)
    for log in (la, lb):
        for s in log.starts:
            if s["sid"] is None:
                rows.append(dict(sid=None, game=s["game"], title=s["title"], t=s["t"], verdict="FAIL", warn=[],
                                 why="never armed: %s's room started it and no session followed" % log.name,
                                 fails=["never armed"], evidence=s["after"][0] if s["after"] else s["raw"],
                                 host=log.name, runs=[None, None], go_backs=[None, None], rx_errors=[None, None],
                                 bad_packets=[None, None], drops=[None, None], launch_s=[None, None],
                                 start_go_s=[None, None],
                                 return_s=[None, None], back_s=[None, None], desyncs=None, first_differed=None, digests_equal=0,
                                 digests_common=0, digest_to=None, ended=None, mode=None, delay=None,
                                 delay_max=None))
    said = [r for r in driver if r.get("ev") == "start" and r.get("role") == "host" and r.get("refused")]
    for log in (la, lb):
        for i, x in enumerate(log.refused):     # no game in the helper's line: the driver's record names it, in order
            rows.append(dict(sid=None, game=None, title=said[i].get("title", "?") if i < len(said) else "?", t=x["t"],
                             verdict="REFUSED", warn=[], why="the room refused the start: " + x["why"], fails=[],
                             evidence=x["raw"], host=log.name, runs=[None, None], go_backs=[None, None],
                             rx_errors=[None, None], bad_packets=[None, None], drops=[None, None],
                             launch_s=[None, None], start_go_s=[None, None], return_s=[None, None],
                             back_s=[None, None], desyncs=None, first_differed=None, digests_equal=0,
                             digests_common=0, digest_to=None, ended=None, mode="per player", delay=None,
                             delay_max=None))
    rows.sort(key=lambda r: r["t"])
    by_sid = {}
    for rec in driver:
        if rec.get("ev") == "start" and rec.get("sid") and rec.get("role") == "host":
            by_sid[rec["sid"].upper()] = rec
    seen = dict((x["sid"].upper(), x.get("answer")) for x in looks if x.get("ev") == "look" and x.get("sid"))
    for n, row in enumerate(rows, 1):
        row["n"] = n
        row["seen"] = seen.get(row["sid"] or "")
        d = by_sid.get(row["sid"] or "")
        row["driver"] = None if d is None else dict(start=d.get("start"), ok=d.get("ok"), why=d.get("why"),
                                                    presses=d.get("presses"), mode=d.get("mode"))
        asked = d.get("mode") if d else None
        if asked and row["mode"] and (asked == "edge") != (row["mode"] == "per player"):
            why = "the plan asked for %s and the game ran %s" % (
                MODE_NAMES.get(asked, asked), "Per player" if row["mode"] == "per player" else "host-bundled")
            row["why"] = why if row["verdict"] != "FAIL" else row["why"] + "; " + why
            row["verdict"] = "FAIL"
        del row["t"]
    return rows


def played(r):
    """The runs a row's game was played: the most either console counted."""
    return max([x for x in r["runs"] if x is not None] or [0])


def _span(vals, fmt="%.1f"):
    vals = sorted(v for v in vals if v is not None)
    return "-" if not vals else fmt % vals[0] if vals[0] == vals[-1] else (fmt + " to " + fmt) % (vals[0], vals[-1])


def by_mode(rows):
    """One line a delay mode: what all its starts came to."""
    out = []
    for mode in ("per player", "host-bundled"):
        rs = [r for r in rows if r.get("mode") == mode and r["verdict"] != "REFUSED"]
        if not rs:
            continue
        n = collections.Counter(r["verdict"] for r in rs)
        delays = sorted(set(r["delay"] for r in rs if r.get("delay")))
        out.append("%s: %d starts, %d PASS, %d INPUTS EQUAL, %d FAIL, %d SHORT; differing checks %d; checks compared "
                   "in %d of %d; start to GO %s s; delay %s; stall at leave %s" % (
                       mode, len(rs), n["PASS"], n["INPUTS"], n["FAIL"], n["SHORT"],
                       sum(r["desyncs"] or 0 for r in rs), sum(1 for r in rs if r.get("compared")), len(rs),
                       _span([v for r in rs for v in r["start_go_s"]]),
                       delays[0] if len(delays) == 1 else "%d different" % len(delays) if delays else "-",
                       _span([r.get("leave_stall_s") for r in rs], "%g") +
                       (" s" if any(r.get("leave_stall_s") is not None for r in rs) else "")))
    return out + [""] if out else out


def by_game(rows):
    """One line a game: its starts in Per player beside its starts in a host-bundled mode."""
    out, titles = [], []
    for r in rows:
        if r["title"] not in titles:
            titles.append(r["title"])
    for t in titles:
        cells = []
        for mode in ("per player", "host-bundled"):
            rs = [r for r in rows if r["title"] == t and r.get("mode") == mode]
            if not rs:
                cells.append("%s: no start" % mode)
                continue
            res = collections.Counter("INPUTS EQUAL" if r["verdict"] == "INPUTS" else r["verdict"] for r in rs)
            go = [v for r in rs for v in r["start_go_s"] if v is not None]
            cells.append("%s %s, %s, GO %s" % (
                mode, " ".join(k if v == 1 else "%s x%d" % (k, v) for k, v in sorted(res.items())),
                "; ".join("%d of %d compared" % (r["compared"], played(r)) if r.get("compared") else "none compared"
                          for r in rs), "%.1f s" % max(go) if go else "-"))
        out.append("%s: %s" % (t, " | ".join(cells)))
    return out + [""] if out else out


def by_path(rows):
    """For a game and mode played over both the home network and the internet: the two side by side."""
    out, keys = [], []
    for r in rows:
        k = (r["title"], r.get("mode"))
        if k not in keys and r.get("path") in ("lan", "public"):
            keys.append(k)
    for title, mode in keys:
        cells = []
        for path, name in (("lan", "home"), ("public", "internet")):
            rs = [r for r in rows if (r["title"], r.get("mode"), r.get("path")) == (title, mode, path)]
            if not rs:
                break
            res = collections.Counter("INPUTS EQUAL" if r["verdict"] == "INPUTS" else r["verdict"] for r in rs)
            go = [v for r in rs for v in r["start_go_s"] if v is not None]
            delays = sorted(set(r["delay"] for r in rs if r.get("delay")))
            cells.append("%s %s, GO %s, delay %s" % (
                name, " ".join(k if v == 1 else "%s x%d" % (k, v) for k, v in sorted(res.items())),
                "%.1f s" % max(go) if go else "-", " or ".join(delays) or "-"))
        if len(cells) == 2:
            out.append("paths, %s %s: %s" % (title, mode, " | ".join(cells)))
    return out + [""] if out else out


def text(rows, names):
    out = ["logs: A = %s, B = %s; pairs are A/B" % names, ""]
    head = ("#", "game", "session", "host", "path", "mode", "result", "runs", "digests", "differing", "delay", "go-backs",
            "rx errors", "seen in play",
            "stall at leave s", "start to GO s", "launch s", "return s", "end to menu s")
    table = [head]
    for r in rows:
        dig = "-" if not r["digests_common"] else "%d of %d equal%s" % (
            r["digests_equal"], r["digests_common"], " (to bundle %d)" % r["digest_to"] if r["digest_to"] else "")
        hist = r.get("delay_hist") or {}
        table.append((str(r["n"]), r["title"], r["sid"] or "-", r["host"] or "-", r.get("path") or "-",
                      r["mode"] or "-",
                      "INPUTS EQUAL" if r["verdict"] == "INPUTS" else r["verdict"],
                      _pair(r["runs"][0], r["runs"][1], str), dig,
                      "not compared" if r["verdict"] == "INPUTS" or (r["mode"] == "per player" and r["desyncs"] is None)
                      else "-" if r["desyncs"] is None else
                      str(r["desyncs"]) + (" (first frame %s)" % r["first_differed"] if r["desyncs"] else "") +
                      (" (%d of %d runs compared)" % (r["compared"], played(r)) if r.get("compared") else ""),
                      (", ".join("P%d %d/%d/%d" % (k, v[0][1], max(x[1] for x in v), v[-1][1])
                                 for k, v in hist.items()) + " (first/most/last)") if hist else
                      (r["delay"] or "-") + (" (most %d)" % r["delay_max"] if r["delay_max"] else ""),
                      _pair(r["go_backs"][0], r["go_backs"][1], str), _pair(r["rx_errors"][0], r["rx_errors"][1], str),
                      r.get("seen") or "-",
                      "-" if r.get("leave_stall_s") is None else "%g" % r["leave_stall_s"],
                      _pair(r["start_go_s"][0], r["start_go_s"][1], lambda v: "%.1f" % v),
                      _pair(r["launch_s"][0], r["launch_s"][1], lambda v: "%.1f" % v),
                      _pair(r["return_s"][0], r["return_s"][1], lambda v: "%.1f" % v),
                      _pair(r["back_s"][0], r["back_s"][1], lambda v: "%.1f" % v)))
    width = [max(len(row[i]) for row in table) for i in range(len(head))]
    for row in table:
        out.append("  ".join(c.ljust(w) for c, w in zip(row, width)).rstrip())
    out.append("")
    for r in rows:
        if r["why"]:
            out.append("%d %s %s: %s" % (r["n"], r["title"], r["verdict"], r["why"]))
        for w in r["warn"]:
            out.append("%d %s note: %s" % (r["n"], r["title"], w))
        if r["evidence"]:
            out.append("%d   %s" % (r["n"], r["evidence"][-260:] if len(r["evidence"]) > 260 else r["evidence"]))
    n = collections.Counter(r["verdict"] for r in rows)
    out.append("")
    out += by_mode(rows) + by_game(rows) + by_path(rows)
    looked = collections.Counter(r.get("seen") for r in rows if r.get("seen"))
    if looked:
        out.append("in play, as seen on the TVs: %d yes, %d no, %d not looked" % (
            looked["yes"], looked["no"], looked["not looked"]))
    out.append("%d starts: %d PASS, %d INPUTS EQUAL (state not compared), %d FAIL, %d SHORT%s" % (
        len(rows), n["PASS"], n["INPUTS"], n["FAIL"], n["SHORT"],
        ", %d REFUSED (a helper too old for Per player)" % n["REFUSED"] if n["REFUSED"] else ""))
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description="one pass/fail row a game start, from the two helpers' logs")
    ap.add_argument("a", help="the first DreamPi's helper log")
    ap.add_argument("b", help="the second DreamPi's")
    ap.add_argument("--names", nargs=2, metavar=("A", "B"), help="what to call them (default: the file names)")
    ap.add_argument("--driver", nargs="+", default=[], help="the drivers' JSON lines: adds the plan's start numbers")
    ap.add_argument("--looks", nargs="+", default=[], help="hwlook.py's answers: adds the \"seen in play\" column")
    ap.add_argument("--json", help="write the rows here too")
    ap.add_argument("--min-runs", type=int, default=200)
    a = ap.parse_args(argv)
    names = tuple(a.names) if a.names else (a.a, a.b)
    la, lb = read_log(a.a, names[0]), read_log(a.b, names[1])
    driver = []
    for path in a.driver:
        with io.open(path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    driver.append(json.loads(line))
    looks = []
    for path in a.looks:
        with io.open(path, encoding="utf-8") as f:
            looks += [json.loads(line) for line in f if line.strip()]
    rows = pair(la, lb, a.min_runs, driver, looks)
    print(text(rows, names))
    if a.json:
        with io.open(a.json, "w", encoding="utf-8", newline="\n") as f:
            json.dump(rows, f, indent=1, sort_keys=True)
    if not la.lines or not lb.lines:
        print("hwread: %s has no helper lines" % (a.a if not la.lines else a.b), file=sys.stderr)
        return 2
    if not rows:
        print("hwread: no game start in these logs", file=sys.stderr)
        return 1
    return 0 if all(r["verdict"] in ("PASS", "INPUTS", "REFUSED") for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
