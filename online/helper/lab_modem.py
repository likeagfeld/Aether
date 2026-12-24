"""The modem test of one console: --lab-plan serial (a real NetLink) and comp (a Japanese XBAND modem). Every setting is
the Saturn's own, sent with each DIAL; the DreamPi runs its normal service. Error correction is always on.

  steps()          the plan: IDENT, then a DIAL and a LINE for each row of ROWS, then END
  rows()           what each row was and measured; counted False with why when it is void
  choose()         one summary per setting and the choice (the rules are at the constants below)
  table(), screen()  the same as text: the helper's log and modem-test.txt, and the Saturn's END screen

A row whose LINE was not done (its DIAL fell back or came back at another serial speed, the call was lost) is dialled
once more, then void. What the modem did not say is "unknown", never "none"."""

import logging
import re
import textwrap

import lab_ec
import lab_matrix as lm
import lab_session as ls
import lab_summary
import labwire as lw

# (UART divisor, AT%C0): 115200 / divisor is the serial speed, so 57600 is (2, 0) or (2, 1). Never under 8 in comp:
# the XBAND modem's round trips are seconds long there.
ROWS = {"serial": ((8, 0), (4, 0), (8, 1), (4, 1), (4, 1), (8, 1), (4, 0), (8, 0)),
        "comp": ((8, 0), (8, 1), (8, 0), (8, 1), (8, 0))}
REF = (8, 0)                    # what every disc dials today: the setting the others are held against
DIAL_BUDGET = 110               # a failed dial (30 s), the disc's 10 s wait and its default dial; under CALL_BACK_S
NEAR_MS = 4.0                   # medians this near are one: the slower serial speed is taken
LONGER_MS = 16.0                # a 99% this much past REF's, one frame, is still its noise
WORTH_MS, DROP_MS = 5.0, 3.0    # worth having: this much in both rows; dropped: less than this
FILE = "modem-test.txt"


def is_plan(which):
    return isinstance(which, str) and which in ROWS


def bps(div):
    return 115200 // div


def name(div, comp, short=False):
    if short:
        return "%.1f%s" % (bps(div) / 1000.0, "C" if comp else "")
    return "%d%s" % (bps(div), "+%C0" if comp else "")


def steps(which, fields):
    out = [ls.Step("S0 IDENT", 0, lw.P_IDENT, budget=300)]
    for k, (div, comp) in enumerate(ROWS[which], 1):
        meta = dict(setup="T%d-%s" % (k, name(div, comp)), knob=name(div, comp), row=k)
        ask = lm.NETLINK_IDENT_AT if k == 1 else lm.STATS_AT
        d = ls.Step("T%d dial %s" % (k, name(div, comp)), 2, lw.P_DIAL,
                    dict(setup=0, ec=0, comp=comp, mod=0, rep=1, div=div, cmds=[(lm.DIAL_QUERY, c) for c in ask]),
                    budget=DIAL_BUDGET, expect_drop=True, meta=meta)
        line = lm._line("T%d line %s" % (k, name(div, comp)), 2, fields, meta=meta, lead=d)
        line.retry = "once"
        out += [d, line]
    return out + [ls.Step("S8 END", 8, lw.P_END, budget=60, retry=False)]


def prepare(lab, run):
    """A second dial asks for no extended CONNECT unless a dial that asked for it has worked: a modem that cannot
    connect with it would void every row."""
    if run.step.meta.get("row") and run.attempt and not any(
            r.step.probe == lw.P_DIAL and r.outcome == ls.DONE and r.params.get("rep") for r in lab.session.history):
        run.params["rep"] = 0


def _last(hist, probe, row):
    got = [r for r in hist if r.step.probe == probe and r.step.meta.get("row") == row]
    return got[-1] if got else None, len(got)


def _void(ask, dial, line, said):
    """Why a row does not count, or None."""
    div, comp = ask
    if dial is None:
        return "not run"
    res = dial.result or {}
    if dial.outcome != ls.DONE:
        if res.get("fallback"):
            return "fell back (default dial)"
        got = res.get("div")
        return "serial speed %s, not %d" % (bps(got) if got else "unknown", bps(div)) \
            if res and got != div else dial.why or dial.outcome
    if line is None or line.outcome != ls.DONE:
        return "the line test: %s" % ((line.why or line.outcome) if line is not None else "not run")
    if said["ec"] not in ("lapm", "unknown"):
        return "error correction: the modem says %s" % said["ec"]
    if comp and said["comp"] not in ("none", "unknown"):
        return "compression still on (%s)" % said["comp"]
    took = re.search(r"%C0 (ok|ERROR|no answer)", dial.helper.get("dial_text") or "")
    if comp and took and took.group(1) != "ok":
        return "the modem did not take %%C0 (%s)" % took.group(1)
    return None


def rows(lab):
    hist = lab.session.history if lab.session is not None else []
    out = []
    for k, ask in enumerate(ROWS[lab.opts.plan], 1):
        dial, dials = _last(hist, lw.P_DIAL, k)
        line, _ = _last(hist, lw.P_LINE, k)
        res = (dial.result or {}) if dial is not None else {}
        said = lab_ec.read([], res.get("connect"))
        got = res.get("div")
        if got is None and res and not res.get("fallback") and ask[0] == REF[0]:
            got = REF[0]                        # a disc from before the serial speed was chosen: its one speed
        why = _void(ask, dial, line, said)
        q, bad, lost = {}, None, None
        if line is not None and line.result:
            q = {n: lab_summary._ms256(v) for n, v in (line.result.get("rtt256") or {}).items()}
            lost = line.result.get("lost")
            sides = ((line.whole or {}).get("common") or {}).get("bad"), (line.helper.get("line") or {}).get("bad_in")
            bad = sum(v or 0 for v in sides)
        out.append(dict(row=k, ask=ask, setting=name(*ask), asked=bps(ask[0]), got=bps(got) if got else None,
                        dials=dials, fallback=res.get("fallback"), connect=res.get("connect"), ec=said["ec"],
                        comp=said["comp"], dial=dial.helper.get("dial_text") if dial is not None else None,
                        median=q.get("median"), p90=q.get("p90"), p99=q.get("p99"), longest=q.get("max"), lost=lost,
                        bad=bad, counted=why is None, why=why))
    return out


def _mean(v):
    return sum(v) / float(len(v))


def choose(rs):
    """dict(settings: a summary each in the rows' order, choice: the setting or None, why). A setting is out with more
    lost or bad a row, or a 99% more than LONGER_MS longer, than REF; of the rest the lowest median, the slower serial speed
    within NEAR_MS; that one is worth having at WORTH_MS less than REF in both its rows."""
    out = []
    for ask in dict.fromkeys(r["ask"] for r in rs):
        got = [r for r in rs if r["ask"] == ask and r["counted"]]
        s = dict(ask=ask, setting=name(*ask), rows=[r for r in rs if r["ask"] == ask], counted=len(got), out=None,
                 unconfirmed=bool(got) and any(r["comp"] == "unknown" or r["ec"] == "unknown" for r in got))
        if got:
            s.update({k: _mean([r[k] for r in got]) for k in ("median", "p99", "lost", "bad")})
        out.append(s)
    ref = next((s for s in out if s["ask"] == REF and s["counted"]), None)
    if ref is None:
        return dict(settings=out, choice=None, why="no row at %s counted: nothing to compare with" % name(*REF))
    for s in out:
        if not s["counted"]:
            s["out"] = "no row counted"
            continue
        s["gains"] = [ref["median"] - r["median"] for r in s["rows"] if r["counted"]]
        worse = [w for k, w in (("lost", "more lost"), ("bad", "more bad")) if s[k] > ref[k]]
        if s["p99"] - ref["p99"] > LONGER_MS:
            worse.append("a longer 99%")
        s["out"] = " and ".join(worse) or None
    left = [s for s in out if not s["out"]]
    best = min(s["median"] for s in left)
    pick = max((s for s in left if s["median"] - best <= NEAR_MS), key=lambda s: (s["ask"][0], -s["median"]))
    gain = ref["median"] - pick["median"]
    if pick is ref:
        why = "nothing else is faster and as smooth"
    elif gain < DROP_MS:
        why = "only %.0f ms less with %s: drop it" % (gain, pick["setting"])
    elif pick["counted"] < 2 or min(pick["gains"]) < WORTH_MS:
        why = "not clear: %s is %s ms less, wanted %.0f in both rows" % (
            pick["setting"], " and ".join("%.0f" % g for g in pick["gains"]), WORTH_MS)
    else:
        why = "%s ms less" % " and ".join("%.0f" % g for g in pick["gains"])
        if pick["unconfirmed"]:
            why += "; unconfirmed, the modem does not say all it does"
        return dict(settings=out, choice=pick["setting"], why=why)
    return dict(settings=out, choice=ref["setting"], why=why)


def _ms(v, fmt="%.1f"):
    return "--" if v is None else fmt % v


def _n(v):
    return "--" if v is None else "%d" % v


HEAD = "%-3s %-11s %-6s %-6s %-5s %-7s %-7s %7s %7s %7s %8s %5s %4s" % (
    "row", "asked", "got", "fell", "dials", "ec", "comp", "median", "90%", "99%", "longest", "lost", "bad")


def row_text(r):
    return ("%-3d %-11s %-6s %-6s %-5d %-7s %-7s %7s %7s %7s %8s %5s %4s%s" % (
        r["row"], r["setting"], r["got"] or "?", "?" if r["fallback"] is None else "yes" if r["fallback"] else "no",
        r["dials"], r["ec"], r["comp"], _ms(r["median"]), _ms(r["p90"]), _ms(r["p99"]), _ms(r["longest"]),
        _n(r["lost"]), _n(r["bad"]), "" if r["counted"] else "  VOID: %s" % r["why"])).rstrip()


def _setting_text(s):
    def each(k, f):
        return " / ".join(f(r[k]) if r["counted"] else "void" for r in s["rows"])
    return "%-11s median %s, 99%% %s, lost %s, bad %s%s%s" % (
        s["setting"], each("median", _ms), each("p99", _ms), each("lost", _n), each("bad", _n),
        "; less by %s" % " / ".join("%.1f" % g for g in s["gains"]) if s.get("gains") and s["ask"] != REF else "",
        "; OUT: %s" % s["out"] if s["out"] else "")


def table(lab, rs=None):
    """The whole result as lines of text."""
    rs = rs if rs is not None else rows(lab)
    c = choose(rs)
    out = ["Modem test %s, session %s%s. Round trips in ms, Saturn to helper and back." % (
        lab.opts.plan, "S%07X" % lab.sid if lab.sid is not None else "none",
        ", stopped: %s" % lab.stopped if lab.stopped else ""), HEAD]
    out += [row_text(r) for r in rs]
    out += ["", "What the Saturn's modem said:"]
    out += ["%-3d %s | dial: %s" % (r["row"], r["connect"] or "nothing", r["dial"] or "unknown") for r in rs]
    out += ["", "Per setting:"] + [_setting_text(s) for s in c["settings"]]
    return out + ["", "CHOICE: %s (%s)" % (c["choice"] or "none", c["why"])]


def screen(lab):
    """END's lines: 38 columns, 20 rows."""
    rs = rows(lab)
    c = choose(rs)
    out = ["MODEM TEST %s: DONE. ms, C = %%C0" % lab.opts.plan.upper(), "  SER  EC/CO  MED  90%  99% LONG LO BA"]
    short = {"lapm": "L", "none": "-", "v42bis": "V", "unknown": "?"}
    for r in rs:
        head = "%d %-5s " % (r["row"], name(*r["ask"], short=True))
        if r["counted"]:
            out.append(head + "%s/%s %5s %4s %4s %4s %2s %2s" % (
                short.get(r["ec"], "M"), short.get(r["comp"], "M"), _ms(r["median"], "%.0f"), _ms(r["p90"], "%.0f"),
                _ms(r["p99"], "%.0f"), _ms(r["longest"], "%.0f"), _n(r["lost"]), _n(r["bad"])))
        else:
            out.append(head + "VOID " + r["why"])
    out.append("")
    for s in c["settings"]:
        both = "/".join(_ms(r["median"], "%.0f") if r["counted"] else "--" for r in s["rows"])
        out.append("%-5s %s%s" % (name(*s["ask"], short=True), both, " OUT " + s["out"] if s["out"] else ""))
    out += textwrap.wrap("CHOICE %s: %s" % (c["choice"] or "none", c["why"]), 38)
    return [x[:38] for x in out][:20]


def write(lab):
    """The table in the helper's log and in FILE in the session's folder: at END, and when the session stops early."""
    lines = table(lab)
    if lines == getattr(lab, "modem_table", None):
        return
    lab.modem_table = lines
    log = logging.getLogger("sbhelper")
    for x in lines:
        log.info("modem test: %s", x)
    if lab.log.dir:
        lab.log.put_text(FILE, "\n".join(lines) + "\n")


def step_done(lab, run):
    """A row's line in the helper's log as it ends."""
    k = run.step.meta.get("row")
    if not k or run.step.probe != lw.P_LINE:
        return
    r = rows(lab)[k - 1]
    text = row_text(r)
    if run.outcome != ls.DONE and run.attempt == 0:
        text = "%s: %s; dialling once more" % (r["setting"], r["why"])
    logging.getLogger("sbhelper").info("modem test: row %d of %d: %s", k, len(ROWS[lab.opts.plan]), text)
