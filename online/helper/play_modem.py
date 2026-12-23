#!/usr/bin/env python3
"""The answering modem's setting for normal play, through the lab's answer wrapper (dreampi_lab.py): the setting's
answer_at from lab_matrix.SETUPS goes in the wrapper's control file, read afresh at every answer. lab/play_modem.sh
runs this as root; it never touches DreamPi's files.
  play_modem.py write SETTING PATH SECONDS | show PATH | listening UNIT SINCE [MAX_S] | calls [OUT_JSONL]
SETTING is any lab_matrix.SETUPS name: default, ec_off, comp_off (%C0), ec_comp_off, v32b, v34 ... Every setting first
asks the answering modem to report what it negotiates (lab_matrix.EC_REPORT_AT); `calls` prints what each call got."""

import json
import os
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
                stats_at=list(lab_matrix.ANSWER_STATS_AT), deadline=float(deadline))


def write(path, c):
    """Whole, mode 0644, replaced atomically; refused if the wrapper itself would refuse it."""
    if any(dreampi_lab.refused(x) for x in c["answer_at"] + c["stats_at"]):
        raise ValueError("%s asks for a command that changes the modem for good" % c["setup"])
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(c, f)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def show(path, now=None, uid=None):
    """What the wrapper would use at an answer now: the setting, or why none."""
    now = time.time() if now is None else now
    c = dreampi_lab.read_control(path, now, uid)
    if c is not None:
        return "%s (answer_at %s; for %.0f s more)" % (c["setup"], " ".join(c["answer_at"]) or "none",
                                                       c["deadline"] - now)
    return "none: no live control file at %s (calls answer as DreamPi alone)" % path


def _calls(events):
    """The wrapper's events grouped by call: a call's answer_at lines start it, its answered line ends the answer."""
    calls, cur = [], []
    for e in events:
        if e.get("ev") in ("answer_at", "answer") and any(x.get("ev") == "answered" for x in cur):
            calls.append(cur)
            cur = []
        cur.append(e)
    return calls + ([cur] if cur else [])


def calls(path):
    """One line per answered call in the wrapper's out.jsonl: time, setting, CONNECT text, error correction and
    compression as the modem said them (lab_ec; "unknown" when it said nothing)."""
    events = []
    with open(path) as f:
        for ln in f:
            try:
                events.append(json.loads(ln))
            except ValueError:
                pass
    out = []
    for c in _calls(events):
        done = [e for e in c if e.get("ev") == "answered"]
        if not done:
            continue
        cn = [x for x in done[-1].get("lines") or [] if "CONNECT" in x.upper()]
        r = lab_ec.read(c, None)
        when = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(done[-1]["t"]))
        out.append("%s  %-12s  %-24s  ec %s  comp %s" % (when, done[-1].get("setup", "?"),
                                                         cn[-1] if cn else "no CONNECT", r["ec"], r["comp"]))
    return out


def listening(unit, since, most=lab_matrix.LISTEN_MAX_S, poll=2.0):
    """Seconds until DreamPi under unit logged <LISTENING> since `since`, or None after `most` s (or no journal)."""
    mode = "wrapper" if unit == "sb-lab-dreampi" else "dreampi"
    t0 = time.monotonic()
    while True:
        heard = lab_mode.journal_listening(mode, since - 1)
        waited = time.monotonic() - t0
        if heard:
            return waited
        if heard is None and waited >= lab_matrix.LISTEN_UNKNOWN_S or waited >= most:
            return None
        time.sleep(poll)


def main(argv):
    if argv[:1] == ["write"] and len(argv) == 4:
        write(argv[2], ctl(argv[1], time.time() + float(argv[3])))
        return 0
    if argv[:1] == ["show"] and len(argv) == 2:
        print(show(argv[1], uid=os.environ.get("SB_LAB_UID")))
        return 0
    if argv[:1] == ["listening"] and len(argv) in (3, 4):
        s = listening(argv[1], float(argv[2]), *(float(x) for x in argv[3:]))
        print("listening after %.0f s" % s if s is not None else "no <LISTENING> seen")
        return 0 if s is not None else 1
    if argv[:1] == ["calls"] and len(argv) in (1, 2):
        try:
            for ln in calls(argv[1] if len(argv) == 2 else OUT) or ["no answered calls"]:
                print(ln)
        except IOError as e:
            sys.stderr.write("play_modem: %s\n" % e)
            return 1
        return 0
    sys.stderr.write(__doc__.splitlines()[-3].strip() + "\n")
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except ValueError as e:
        sys.stderr.write("play_modem: %s\n" % e)
        sys.exit(2)
