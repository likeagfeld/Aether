"""Variant cheats (CHEATS.PAK version 3, contract/SPEC.md §5.15): a family of public cheats that differ only in which
character, item or value they set becomes ONE cheat with a list of variants, one of them chosen (L/R in the editors);
the launcher arms the chosen one's codes.

Two kinds, found inside one game's record, between its header rows, among the shipped (not user-added) cheats:
  * a ladder: cheats whose codes write the same addresses with the same commands, only the values differ ("Player 1 is
    Ryu" / "Player 1 is Ken": one address, a value each);
  * a family: cheats with the same name once numbers and slot words are set aside ("Item Modifier 3rd Position",
    "Item Modifier 18th Position"; "Infinite Archer's" for each general), the same commands, the addresses differ.
A variant's label is what its source names say that the others do not ("Ryu", "18th Position", "Fiina"), from the
cheat's own name or from another source's name for the same codes (`aliases`); when the names say nothing apart, the
variants are numbered 1..N by the editors. No label is ever made up.
"""
from __future__ import annotations

import os
import re

from .binfmt import FormatError
from .cheatpak import C_HEADER, C_ON, C_USER, MAX_CHEATS, MAX_CODES, MAX_NAME, MAX_REC, Cheat, Record, encode_record

ITEMS_MIN, ITEMS_SPAN = 5, 0x100  # an item list: >= 5 one-code cheats of one list, one command and value, in 256 B
_PLAYER = re.compile(r"\b(p\s?[1-4]|[1-4]\s?p|player|plyr)\b", re.I)   # a player's cheat: P1/P2 pairs stay apart
FAMILY_MIN = 3                      # a family groups from this many members (a ladder from 2: one place, one value)
_SLOT = re.compile(r"\b(\d+(st|nd|rd|th)?|p\d|player|char|character|slot|member|general|position|pos|no)\b")
_INF = re.compile(r"\b(infinite|inf|unlimited|unl|unlim)\b")


def _longest(c: Cheat, aliases: dict) -> str:
    """the cheat's name, or another source's longer name for the same codes that says it and more ("Gen Fu" ->
    "Gen Fu Extra Costumes Enabled")"""
    own = _nm(c)
    more = [a for a in aliases.get(tuple(c.codes), []) if own.lower() in a.lower() and len(a) > len(own)]
    return max(more, key=len) if more else own


_COUNT = re.compile(r"\b(have|items?|each sets|quantity|qty)\b", re.I)


_SWITCH = re.compile(r"enable|unlock|costume|select|mode", re.I)   # a switch's value, not a count
_STAT = re.compile(r"\b(level|hp|mp|exp|agi|int|luc|str|def|spd|health|magic|rating|aggressiveness|agility|power)\b",
                   re.I)                                 # a character's stat set to N, not N of a thing


def _counts(c: Cheat, items_out: set) -> bool:
    """does each variant set a count: one code (command 01 or 03), the same value 1..99 in every variant, and an item
    list or a name that says so ("Have 99", "Items") -- an HP of 9999 is not one"""
    from .cheatpak import amount_ok
    vals = {fs[0][1] for _, fs in c.variants}
    return (amount_ok(c) and len(vals) == 1 and 2 <= next(iter(vals)) <= 99   # 1: a one-of (a key) held, a flag
            and (id(c) in items_out or bool(_COUNT.search(c.name)))
            and not _SWITCH.search(" ".join([c.name] + [lb or "" for lb, _ in c.variants]))
            and not _STAT.search(c.name) and not re.match(r"max(imum)?\b", c.name, re.I)
            and sum(1 for lb, _ in c.variants if lb and _STAT.search(lb)) * 2 <= len(c.variants))


def _nm(c: Cheat) -> str:
    """the cheat's whole source name (a card build's note), else its name"""
    return c.full or c.name


def cosmetic(name: str) -> str:
    """a name with its numbers, slot words, a "(...)" and a trailing "for X" set aside: the family's key"""
    n = re.sub(r"\([^)]*\)", " ", name.lower())
    n = re.sub(r"\s+for\s+\S+$", " ", n)
    n = _INF.sub("inf", n)
    n = _SLOT.sub(" ", n)
    return re.sub(r"[^a-z]", "", n)


_STOP = {"for", "is", "as", "has", "have", "the", "of", "a", "an", "to", "on", "in", "and", "&", "-", ":"}


def _share_a_word(names: list[str]) -> bool:
    """a ladder's names have a word in common past numbers and little words ("Unl Energy for P1" / "No Energy for
    P1": "energy", "p1"); one that does not is a different cheat each that happens to write the same place"""
    sets = []
    for n in names:
        ws = {re.sub(r"[^a-z0-9]", "", w.lower()) for w in re.findall(r"[A-Za-z][\w']*", n)}
        sets.append({w for w in ws if w and w not in _STOP})
    return bool(set.intersection(*sets)) if sets else False


def _words(s: str) -> list[str]:
    """words, a "(...)" one word"""
    return re.findall(r"\([^)]*\)?|[^\s(]+", s)


def _split(names: list[str]) -> tuple[str, list[str]]:
    """(the shared name, each one's own part): common leading / trailing words set aside"""
    ws = [_words(n) for n in names]
    pre = len(os.path.commonprefix(ws))
    suf = len(os.path.commonprefix([w[::-1] for w in ws]))
    pre = min(pre, min(len(w) for w in ws))
    suf = min(suf, min(len(w) for w in ws) - pre)
    own = [" ".join(w[pre:len(w) - suf]) for w in ws]
    shared = " ".join(ws[0][:pre] + ws[0][len(ws[0]) - suf:])
    return shared, own


def _clean_label(s: str) -> str:
    s = s.strip(" -:,.").strip()
    if s.count("(") != s.count(")"):
        s = s.replace("(", "").replace(")", "").strip()
    s = re.sub(r"^\((.*)\)$", r"\1", s).strip()
    s = re.sub(r"^(for|is|as)\s+", "", s, flags=re.I)
    return s[:MAX_NAME].strip()


def _clean_name(s: str, fallback: str) -> str:
    s = re.sub(r"\s+(for|is|as|-|:)$", "", s.strip(), flags=re.I).strip(" -:,")
    s = re.sub(r"\(\s*\)", "", s).strip()
    return (s or fallback)[:MAX_NAME].strip()


def _minus(alias: str, name: str) -> str:
    """an alias with the cheat's own name's words taken out ("Aisha has all spells" less "Has All Spells": "Aisha"),
    a word said twice kept once"""
    drop = {w.lower() for w in _words(name)} | {"for", "is", "as", "has", "have", "the", "of"}
    out: list[str] = []
    for w in _words(alias):
        if w.lower() not in drop and w.lower() not in (x.lower() for x in out):
            out.append(w)
    return " ".join(out)


def labels_for(members: list[Cheat], aliases: dict) -> tuple[str, list[str | None], list[bool]]:
    """(the variant cheat's name, a label per member or None each when the names do not tell them apart, and per
    label whether it ends where its source name was cut at MAX_NAME -- a label another source may spell in full)"""
    names = [_nm(m) for m in members]
    base = names[0]
    if len({n.lower() for n in names}) < len(names):           # repeated names: another source's name may differ
        alt = [[n for n in aliases.get(tuple(m.codes), []) if n and n.lower() != _nm(m).lower()] for m in members]
        if all(alt):
            ns = [a[0] for a in alt]
            got = _by_split(ns, base)
            mins = [_clean_label(_minus(n, _nm(m)))[:MAX_NAME] for n, m in zip(ns, members)]
            if all(mins) and _apart(mins) and (not got or sum(map(len, mins)) < sum(map(len, got[1]))):
                return base[:MAX_NAME].rstrip(), mins, [len(n) >= MAX_NAME for n in ns]
            if got:
                return got
        elif sum(1 for a in alt if a) * 2 >= len(alt):     # most have another source's name: those are labelled
            mins = [_clean_label(_minus(a[0], _nm(m)))[:MAX_NAME] or None if a else None for a, m in zip(alt, members)]
            got = _by_split([a[0] for a in alt if a], base)
            if got:
                it = iter(zip(got[1], got[2]))
                part = [next(it) if a else (None, False) for a in alt]
                if sum(len(x) for x, _ in part if x) <= sum(len(x) for x in mins if x):
                    return got[0], [x for x, _ in part], [ct for _, ct in part]
            if _apart([x for x in mins if x]) and sum(1 for x in mins if x) * 2 >= len(mins):
                return base[:MAX_NAME].rstrip(), mins, [bool(a) and len(a[0]) >= MAX_NAME for a in alt]
    return _by_split(names, base) or (base[:MAX_NAME].rstrip(), [None] * len(members), [False] * len(members))


def _by_split(ns: list[str], base: str):
    shared, own = _split(ns)
    cut = [len(n) >= MAX_NAME and bool(o) and n.rstrip().endswith(o.rstrip()) for n, o in zip(ns, own)]
    own = [_clean_label(o) for o in own]
    if all(own) and _apart(own):
        return _clean_name(shared, base), own, cut
    return None


def _apart(labels: list[str]) -> bool:
    """the labels say something apart: not all the same (two variants may share one: the editors number them too)"""
    return len({x.lower() for x in labels}) * 2 >= len(labels) > 1


def _complete_cut_labels(cheats: list[Cheat], cuts: dict) -> None:
    """a label cut short with its source name ("Bastlio") becomes the one longer label of the record that starts with
    it ("Bastlion"), when there is exactly one"""
    full = {lb for c in cheats for lb, _ in (c.variants or []) if lb}
    for c in cheats:
        if not c.variants:
            continue
        for k, (lb, fs) in enumerate(c.variants):
            if lb and cuts.get((id(c), k)):
                longer = {m for m in full if m != lb and m.startswith(lb) and " " not in m[len(lb):]}
                if len(longer) == 1:
                    c.variants[k] = (longer.pop(), fs)


def _sections(cheats: list[Cheat], keep: int = 0) -> list[list[int]]:
    """indices of the groupable cheats, one list per header-row section (the first `keep` never: Kai's own menu)"""
    out, cur = [], []
    for i, c in enumerate(cheats):
        if c.flags & C_HEADER:
            out.append(cur)
            cur = []
        elif i >= keep and not (c.flags & C_USER) and c.codes and not c.variants:
            cur.append(i)
    out.append(cur)
    return out


def group_record(r: Record, aliases: dict | None = None, keep: int = 0) -> Record:
    """r with its ladders and families each folded into one variant cheat at the first member's place (in place of the
    members); the chosen variant is the first one on, else the first. Everything else stays as it is, in order. The
    first `keep` cheats (a card build: Pseudo Saturn Kai's own list, as Kai shows it) are never grouped."""
    aliases = aliases or {}
    groups: dict[int, list[int]] = {}       # first member's index -> members
    items: set[int] = set()                 # those of them that are item lists
    taken: set[int] = set()
    for sec in _sections(r.cheats, keep):
        by_addr: dict[tuple, list[int]] = {}
        for i in sec:
            c = r.cheats[i]
            by_addr.setdefault(tuple((a, cmd) for a, v, cmd in c.codes), []).append(i)
        for ms in by_addr.values():
            if len(ms) > 1 and _share_a_word([_nm(r.cheats[i]) for i in ms]):
                groups[ms[0]] = ms
                taken.update(ms)
        by_name: dict[tuple, list[int]] = {}
        for i in sec:
            if i in taken:
                continue
            c = r.cheats[i]
            k = cosmetic(_nm(c))
            if k:
                by_name.setdefault((k, tuple(cmd for a, v, cmd in c.codes)), []).append(i)
        for ms in by_name.values():
            if len(ms) >= FAMILY_MIN:
                groups[ms[0]] = ms
                taken.update(ms)
        # item lists: one-code cheats of one public list that write the same value with the same command to places
        # close together ("Have 50" of each item), whatever their names
        by_val: dict[tuple, list[int]] = {}
        for i in sec:
            c = r.cheats[i]
            if (i not in taken and len(c.codes) == 1 and c.src and c.codes[0][1] != 0
                    and not _PLAYER.search(_nm(c))):           # value 0: a choose-a-value code written as 0
                a, v, cmd = c.codes[0]
                by_val.setdefault((c.src, cmd, v), []).append(i)
        for ms in by_val.values():
            ms = sorted(ms, key=lambda i: r.cheats[i].codes[0][0])
            cl: list[int] = []
            for i in ms + [None]:
                if i is not None and cl and r.cheats[i].codes[0][0] - r.cheats[cl[0]].codes[0][0] <= ITEMS_SPAN:
                    cl.append(i)
                    continue
                if len(cl) >= ITEMS_MIN:
                    cl.sort()
                    groups[cl[0]] = cl
                    items.add(cl[0])
                    taken.update(cl)
                cl = [i] if i is not None else []
    out: list[Cheat] = []
    items_out: set[int] = set()
    cuts: dict = {}
    for i, c in enumerate(r.cheats):
        if i in groups:
            ms = [r.cheats[j] for j in groups[i]]
            ms = ms[:255]
            name, labels, cut = labels_for(ms, aliases)
            if i in items and (name == _nm(ms[0])[:MAX_NAME].rstrip() or not all(labels)):
                # names with nothing in common: the value is the name, each cheat's whole name its label
                name = f"Each sets {ms[0].codes[0][1]}"
                full = [_longest(m, aliases) for m in ms]
                split = _by_split(full, name)
                if split and split[0] != name:                 # "Bayman Extra Costumes Enabled", ...: the shared part
                    name, labels, cut = split
                else:
                    labels = [_clean_label(f)[:MAX_NAME].rstrip() or None for f in full]
                    cut = [len(f) > MAX_NAME for f in full]
            ticks = [bool(m.flags & C_ON) for m in ms]
            v = Cheat(name, (c.flags & ~C_ON) | (C_ON if any(ticks) else 0), list(ms[0].codes))
            v.variants = [(lb, [(a, val) for a, val, cmd in m.codes]) for lb, m in zip(labels, ms)]
            v.ticks = ticks
            if i in items:
                items_out.add(id(v))
            for k, ct in enumerate(cut):
                cuts[(id(v), k)] = ct
            out.append(v)
            for j in groups[i][255:]:
                out.append(r.cheats[j])                    # past 255 variants: left as cheats of their own
        elif i not in taken:
            out.append(c)
    for c in out:                                       # amounts: a count each variant sets, of one code
        if c.variants and _counts(c, items_out):
            c.amounts = [0] * len(c.variants)
    _complete_cut_labels(out, cuts)
    for c in out:                                       # a label that only repeats the cheat's name says nothing
        if c.variants:
            c.variants = [(None if lb is not None and lb.lower() == c.name.lower() else lb, fs) for lb, fs in c.variants]
    return Record(r.master_addr, r.master_value, r.flags, r.location, r.cache4, out)


USER_ROOM = 50                      # every shipped record leaves room for 50 of the user's own cheats
USER_ROW = 3 + MAX_NAME             # a user cheat's row at its largest name
USER_CODES = 128                    # and 128 codes of theirs, 8 B each


def ship_cap(r: Record) -> tuple[Record, int]:
    """r's cheats in order while they fit with the user's room (MAX_CHEATS - 50 rows, MAX_CODES - 128 codes, the
    record MAX_REC less 50 user rows); (the record, how many cheats did not fit)"""
    out = Record(r.master_addr, r.master_value, r.flags, r.location, r.cache4, [])
    dropped = 0
    rows = MAX_CHEATS - USER_ROOM
    codes = MAX_CODES - USER_CODES
    room = MAX_REC - USER_ROOM * USER_ROW - USER_CODES * 8
    for c in r.cheats:
        if len(out.cheats) + 1 > rows or sum(len(x.codes) for x in out.cheats) + len(c.codes) > codes:
            dropped += 1
            continue
        out.cheats.append(c)
        try:
            ok = len(encode_record(out)) <= room
        except FormatError:
            ok = False
        if not ok:
            out.cheats.pop()
            dropped += 1
    return out, dropped
