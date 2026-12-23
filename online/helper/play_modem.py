#!/usr/bin/env python3
"""The answering modem's setting for normal play, through the lab's answer wrapper (dreampi_lab.py): the setting's
answer_at from lab_matrix.SETUPS goes in the wrapper's control file, read afresh at every answer. lab/play_modem.sh
runs this as root; it never touches DreamPi's files.
  play_modem.py write SETTING PATH SECONDS | show PATH up|down | listening UNIT SINCE [MAX_S] | calls [OUT_JSONL]
SETTING is any lab_matrix.SETUPS name: default, ec_off, comp_off (%C0), ec_comp_off, v32b, v34 ... Every setting first
asks the answering modem to report what it negotiates (lab_matrix.EC_REPORT_AT), and one that names no modulation keeps
DreamPi's usual one (SB_ANSWER_MS, V32B). `calls` prints what each call got, in this device's local time."""

import json
import os
import re
import subprocess
import sys
import time

import dreampi_lab
import lab_ec
import lab_matrix
import lab_mode

OUT = "/run/sb-lab/out.jsonl"


def ctl(setting, deadline):
    """The control file for a setting (a lab_matrix.SETUPS name); its stats_at shows after each call what the line
    really was."""
    if setting not in lab_matrix.SETUPS:
        raise ValueError("no setting %s (%s)" % (setting, ", ".join(sorted(lab_matrix.SETUPS))))
    own = [c for c in lab_matrix.SETUPS[setting][2] if c not in lab_matrix.EC_REPORT_AT]
    return dict(setup=setting, answer_at=list(lab_matrix.EC_REPORT_AT) + own,
                stats_at=list(lab_matrix.ANSWER_STATS_AT), deadline=float(deadline),
                usual_ms=not any(re.match(r"AT\+MS", c, re.I) for c in own))


def write(path, c):
    """Whole, mode 0644, replaced atomically; refused if the wrapper itself would refuse it."""
    if any(dreampi_lab.refused(x) for x in c["answer_at"] + c["stats_at"]):
        raise ValueError("%s asks for a command that changes the modem for good" % c["setup"])
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(c, f)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def show(path, now=None, uid=None, up=True):
    """What the wrapper would use at an answer now: the setting, or why none. up: the wrapper unit runs."""
    now = time.time() if now is None else now
    c = dreampi_lab.read_control(path, now, uid)
    if not up:
        return "no setting is live: the wrapper is not running and DreamPi answers alone%s" % (
            " (the control file for %s is a leftover)" % c["setup"] if c is not None else "")
    if c is None:
        return "no setting is live: the wrapper runs, but there is no live control file at %s" % path
    return "%s is live until %s (%s%s)" % (c["setup"], _clock(c["deadline"]), " ".join(c["answer_at"]) or "no commands",
                                           ", then DreamPi's usual +MS" if c["usual_ms"] else "")


def _clock(t):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t))


def is_up(unit="sb-lab-dreampi"):
    """True if the unit is active; None if systemd cannot be asked."""
    try:
        p = subprocess.run(["systemctl", "is-active", unit], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return p.stdout.strip() == b"active"


def _calls(events):
    """The wrapper's events grouped by call: (events, end), end the time it was over (its hang-up, the next call, or
    the wrapper's end) or None. A call's answer_at lines start it. Between them come ("start"|"end", event)."""
    out, cur = [], []

    def close(t):
        if cur:
            out.append((list(cur), t))
            del cur[:]
    for e in events:
        ev = e.get("ev")
        answered = any(x.get("ev") == "answered" for x in cur)
        if ev in ("start", "end"):
            close(e.get("t"))
            out.append((ev, e))
            continue
        if ev in ("answer_at", "answer") and answered or ev == "answered" and answered:
            close(e.get("t"))
        cur.append(e)
        if ev in ("restore", "hangup"):
            close(e.get("t"))
    close(None)
    return out


def _results(c):
    """What the modem said to the setting's own commands, and to those only asking it to report (if refused)."""
    sent = [(e.get("cmd", "?"), e.get("result", "?")) for e in c if e.get("ev") == "answer_at"]
    own = [(k, v) for k, v in sent if k not in lab_matrix.EC_REPORT_AT]
    bits = []
    if own:
        bits.append("[%s]" % ", ".join("%s %s" % (re.sub("^AT", "", k), v) for k, v in own))
    bad = ["%s %s" % (re.sub("^AT", "", k), v) for k, v in own if v != "OK"]
    if bad:
        bits.append("!!! NOT TAKEN BY THE MODEM: %s: this call is not this setting" % ", ".join(bad))
    mute = [re.sub("^AT", "", k) for k, v in sent if k in lab_matrix.EC_REPORT_AT and v != "OK"]
    if mute:
        bits.append("(no report from: %s)" % ", ".join(mute))
    return "  ".join(bits)


def calls(path, up=None):
    """The wrapper's out.jsonl as lines, in this device's local time (the helper log's): the wrapper's starts and
    ends, and each answered call: from, to, setting ("no setting" when none was live), the error correction and
    compression the modem named (lab_ec), its raw CONNECT text, and its answer to each of the setting's commands."""
    events = []
    with open(path) as f:
        for ln in f:
            try:
                events.append(json.loads(ln))
            except ValueError:
                pass
    events = [e for e in events if isinstance(e, dict)]
    out = []
    for c, end in _calls(events):
        if c == "start":
            out.append("%s  wrapper started" % _clock(end["t"]))
        elif c == "end":
            out.append("%s  wrapper ended (%s): DreamPi answers alone, no setting" % (_clock(end["t"]),
                                                                                       end.get("why", "?")))
        else:
            done = [e for e in c if e.get("ev") == "answered"]
            if not done:
                continue
            cn = [x for x in done[-1].get("lines") or [] if "CONNECT" in x.upper()]
            r = lab_ec.read(c, None)
            row = "%s  to %-19s  %-14s  ec %s  comp %s  %s" % (
                _clock(done[-1]["t"]), _clock(end) if end is not None else "now" if up else "?",
                done[-1].get("setup") or "no setting", r["ec"], r["comp"], cn[-1] if cn else "no CONNECT")
            out.append("  ".join(x for x in (row, _results(c)) if x))
    if up is False:
        out.append("The wrapper is not running: no setting is live, and calls are answered by DreamPi alone.")
    return out


def listening(unit, since, most=lab_matrix.LISTEN_MAX_S, poll=2.0, up=is_up):
    """Seconds until DreamPi under unit logged <LISTENING> since `since`; None after `most` s, with no journal, or as
    soon as the unit is not active (it is looked at once more after <LISTENING>)."""
    mode = "wrapper" if unit == "sb-lab-dreampi" else "dreampi"
    t0 = time.monotonic()
    down = 0
    while True:
        heard = lab_mode.journal_listening(mode, since - 1)
        waited = time.monotonic() - t0
        down = 0 if up(unit) is not False else down + 1
        if down >= (1 if mode == "wrapper" else 5):     # dreampi.service may still be on its way up
            return None
        if heard and not down:
            return waited
        if heard is None and waited >= lab_matrix.LISTEN_UNKNOWN_S or waited >= most:
            return None
        time.sleep(poll)


def main(argv):
    if argv[:1] == ["write"] and len(argv) == 4:
        write(argv[2], ctl(argv[1], time.time() + float(argv[3])))
        return 0
    if argv[:1] == ["check"] and len(argv) == 3:
        ctl(argv[1], 0)
        if not re.match(r"[1-9][0-9]{0,5}$", argv[2]):
            raise ValueError("the time must be seconds, not %r" % argv[2])
        return 0
    if argv[:1] == ["show"] and len(argv) == 3:
        print(show(argv[1], uid=os.environ.get("SB_LAB_UID"), up=argv[2] == "up"))
        return 0
    if argv[:1] == ["listening"] and len(argv) in (3, 4):
        s = listening(argv[1], float(argv[2]), *(float(x) for x in argv[3:]))
        print("listening after %.0f s" % s if s is not None else "no <LISTENING> seen")
        return 0 if s is not None else 1
    if argv[:1] == ["calls"] and len(argv) in (1, 2):
        try:
            for ln in calls(argv[1] if len(argv) == 2 else OUT, is_up()) or ["no answered calls"]:
                print(ln)
        except IOError as e:
            sys.stderr.write("play_modem: %s: no wrapper has run since this DreamPi started, so no setting was live\n"
                             % e)
            return 1
        return 0
    sys.stderr.write(__doc__.splitlines()[-5].strip() + "\n")
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except ValueError as e:
        sys.stderr.write("play_modem: %s\n" % e)
        sys.exit(2)
