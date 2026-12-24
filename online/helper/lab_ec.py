"""What a lab call says about error correction and compression, read from the modem's own text (never guessed).

A source is one piece of text: the answering modem's +ER: line (AT+ER=1), its CONNECT line (AT\\V1 adds /LAPM, /REL,
/V42, /MNP, /NONE), its AT#UD dump, and the Saturn's CONNECT line. Text that says nothing is "unknown", never "none":
"none" needs the modem to have said none. Formats other than CONNECT/+ER are matched loosely and unverified."""

import re

SOURCES = ("er", "connect", "ud", "saturn_connect")     # the order they win in
_COMP = re.compile(r"V\.?42\s?BIS|V\.?42B\b|MNP\s?5|V\.?44")
_ON_ONLY = ("REL", "ARQ", "ALT", "EC", "ERROR", "CORRECT")


def _clean(text):
    return re.sub(r"\s+", "", text.upper())


def _field(f):
    """What one "/" field of a CONNECT line is: ("ec" | "comp", kind), ("?", None) for NONE, None for the rest (the
    rate, the modulation)."""
    if re.match(r"V\.?42B|V\.?44", f):
        return "comp", "v42bis"
    if f == "MNP5":
        return "comp", "mnp5"
    if "LAPM" in f or re.match(r"V\.?42$", f):
        return "ec", "lapm"
    if f.startswith("MNP"):
        return "ec", "mnp"
    if f in _ON_ONLY:
        return "ec", "unknown"
    return ("?", None) if f in ("NONE", "NO") else None


def _fields(text):
    """(ec, comp) from a CONNECT line's fields, as a DreamPi's modem writes it: CONNECT rate/modulation/error
    correction/compression/line rate. The first NONE answers error correction unless a field before it did, and a
    later one compression; without error correction there is none of either. None: not said."""
    ec = comp = None
    for f in _clean(re.sub(r"(?i).*CONNECT", "", text)).split("/"):
        what = _field(f)
        if what is None:
            continue
        side, kind = what
        if side == "?":
            side, kind = "comp" if ec is not None else "ec", "none"
        if side == "ec" and ec in (None, "unknown"):
            ec = kind
        elif side == "comp" and comp is None:
            comp = kind
    return ec, "none" if ec == "none" and comp is None else comp


def comp_kind(text):
    """v42bis, mnp5 or none for what the text says about compression; None if it says nothing."""
    if "/" in text:
        return _fields(text)[1]
    t = _clean(text)
    if re.search(r"V\.?42B|V\.?44", t):
        return "v42bis"
    if "MNP5" in t:
        return "mnp5"
    if t in ("NONE", "NO", "OFF", "0", "DISABLED") or "COMPRESSION:NONE" in t:
        return "none"
    return None


def ec_kind(text):
    """(kind, on) from a value or a CONNECT tail: kind lapm, mnp, none or unknown; on True/False/None. A tail that
    names no protocol but says the link is reliable (REL, ARQ, ALT, a digit above 0) is on with kind unknown."""
    if "/" in text and _fields(text)[0]:
        kind = _fields(text)[0]
        return kind, kind != "none"
    t = _COMP.sub("", _clean(text)).replace("CONNECT", "")
    if "LAPM" in t or re.search(r"V\.?42", t):
        return "lapm", True
    if re.search(r"MNP(?!5)", t):
        return "mnp", True
    if re.search(r"(^|[/\-:,])(NONE|NO|0)($|[/\-,])", t) or t in ("NONE", "NO", "0"):
        return "none", False
    if re.fullmatch(r"[1-9]", t) or any(w in t for w in _ON_ONLY):
        return "unknown", True
    return "unknown", None


def _connect_tail(line):
    m = re.search(r"CONNECT\s*\d*\s*(.*)", line, re.I)
    return m.group(1).strip() if m else ""


def _lines(lines, rx):
    return [ln for ln in lines if re.search(rx, ln, re.I)]


def read(wrapper, saturn_connect):
    """The call's error-correction reading from the wrapper's records (dreampi_lab.py's out.jsonl events for the
    setup) and the Saturn's CONNECT text. Returns ec, ec_on, ec_from, ec_raw (source -> the text read), ec_sources
    (source -> kind), comp, comp_raw, and report (each reporting command the answering modem was sent -> its result)."""
    answered = [ln for e in wrapper if e.get("ev") == "answered" for ln in e.get("lines") or []]
    ud = [ln for e in wrapper if e.get("ev") == "stats" and "#UD" in (e.get("cmd") or "").upper()
          for ln in e.get("lines") or []]
    report = dict((e["cmd"], e.get("result")) for e in wrapper
                  if e.get("ev") == "answer_at" and re.match(r"AT(\+ER|\+DR|\\V)", e.get("cmd") or "", re.I))
    raw, ec, comp, comp_raw = {}, {}, {}, {}

    def put(src, text, tail):
        raw[src], ec[src] = text, ec_kind(tail)
        if comp_kind(tail):
            comp[src], comp_raw[src] = comp_kind(tail), text
    er = _lines(answered, r"^\+ER\s*:")
    if er:
        put("er", er[-1], er[-1].split(":", 1)[1])
    cn = [ln for ln in answered if "CONNECT" in ln.upper()]
    if cn and _connect_tail(cn[-1]):
        put("connect", cn[-1], _connect_tail(cn[-1]))
    dr = _lines(answered, r"^\+DR\s*:")
    if dr and comp_kind(dr[-1].split(":", 1)[1]):
        comp["dr"], comp_raw["dr"] = comp_kind(dr[-1].split(":", 1)[1]), dr[-1]
    ecl = _lines(ud, r"(protocol|error[ -]?(control|correction)|correction|\bEC\b)[^:=]*[:=]\s*\S")
    if ecl:
        put("ud", ecl[-1], re.split(r"[:=]", ecl[-1], 1)[1])
    cl = _lines(ud, r"(compression|\bDC\b)[^:=]*[:=]\s*\S")
    if cl and comp_kind(re.split(r"[:=]", cl[-1], 1)[1]):
        comp["ud"], comp_raw["ud"] = comp_kind(re.split(r"[:=]", cl[-1], 1)[1]), cl[-1]
    if saturn_connect and _connect_tail(saturn_connect):
        put("saturn_connect", saturn_connect, _connect_tail(saturn_connect))
    kind, on, frm = "unknown", None, None
    for s in SOURCES:
        if s in ec and ec[s][0] != "unknown":
            kind, on, frm = ec[s][0], ec[s][1], s
            break
    if frm is None:
        for s in SOURCES:
            if s in ec and ec[s][1]:
                on, frm = True, s
                break
    on_comp = [v for v in comp.values() if v != "none"]
    return dict(ec=kind, ec_on=on, ec_from=frm, ec_raw=raw, ec_sources=dict((s, ec[s][0]) for s in ec),
                comp=on_comp[0] if on_comp else ("none" if comp else "unknown"), comp_raw=comp_raw, report=report)


def asked(commands, ec_knob=0):
    """True if the row asked for error correction on (\\N2, \\N4, \\N5; \\N3 is auto and asks nothing), False if
    off (\\N0, \\N1, or the disc's ec knob), None if it asked nothing. The last \\N wins."""
    want = False if ec_knob else None
    for c in commands:
        m = re.match(r"AT\\N(\d)", "".join(c.split()).upper())
        if m:
            n = int(m.group(1))
            want = False if n < 2 else True if n in (2, 4, 5) else None
    return want


def mismatch(want, on):
    """True if the call disagrees with what the row asked; False if it agrees; None if either is unknown."""
    if want is None or on is None:
        return None
    return want != on
