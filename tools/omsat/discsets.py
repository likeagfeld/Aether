from __future__ import annotations

_WORDS = ("volume", "vol.", "vol", "disc", "disk", "cd")      # longest first where one is a prefix of another
_ROMAN = "ivxIVX"
SET_MAX = 4095
FLAG_ALT = 0x4


def _alnum(c: str) -> bool:
    return c.isascii() and c.isalnum()


def _token(s: str, i: int):
    """(end of the word and its spaces, end of the number) for a disc token at i, else None."""
    if i and _alnum(s[i - 1]):
        return None
    low = "".join(chr(ord(c) + 32) if "A" <= c <= "Z" else c for c in s[i:i + 6])   # ASCII only
    for w in _WORDS:
        if low.startswith(w):
            j = i + len(w)
            while j < len(s) and s[j] == " ":
                j += 1
            k = j
            while k < len(s) and s[k].isascii() and s[k].isdigit():
                k += 1
            if not 1 <= k - j <= 2:
                k = j
                while k < len(s) and s[k] in _ROMAN:
                    k += 1
                if not 1 <= k - j <= 4:
                    return None
            if k < len(s) and _alnum(s[k]):
                return None
            return j, k
    return None


def _underscore(s: str, i: int):
    """'_' + 1-2 digits + '.' + 1-4 letters/digits ending the path (PHANTASM_1.cue): the digits' span, else None."""
    if s[i] != "_":
        return None
    j = k = i + 1
    while k < len(s) and s[k].isascii() and s[k].isdigit():
        k += 1
    if not 1 <= k - j <= 2 or k >= len(s) or s[k] != ".":
        return None
    ext = s[k + 1:]
    if not 1 <= len(ext) <= 4 or not all(_alnum(c) for c in ext):
        return None
    return j, k


def _scan(s: str, first_only: bool = False):
    """The masked string, and the end of the first token (or -1)."""
    out, i, first = [], 0, -1
    while i < len(s):
        t = _token(s, i) or _underscore(s, i)
        if t:
            out.append(s[i:t[0]] + "#")
            if first < 0:
                first = len("".join(out))
                if first_only:
                    return "".join(out), first
            i = t[1]
        else:
            out.append(s[i])
            i += 1
    return "".join(out), first


def mask(path: str) -> str:
    return _scan(path)[0]


def stem(path: str) -> str:
    """The masked path cut just after its first disc token (the whole masked path when it has none)."""
    m, first = _scan(path, first_only=True)
    return m if first < 0 else m[:first]


def norm_product(raw: str) -> str:
    out = []
    for c in raw:
        if c <= " ":
            break
        c = c.upper() if "a" <= c <= "z" else c
        out.append(c if ("0" <= c <= "9" or "A" <= c <= "Z" or c in "_-") else "_")
    return "".join(out[:10])


def _lcp(a: bytes, b: bytes) -> int:
    n = 0
    while n < min(len(a), len(b)) and a[n] == b[n]:
        n += 1
    return n


def assign(items) -> list[int]:
    """items: (path, product, disc, total) per image, in LIBRARY.IDX order. Returns each image's flags bits (set id << 4
    | FLAG_ALT), 0 for an image in no set."""
    buckets: dict[tuple[str, int], list[int]] = {}
    for i, (path, product, disc, total) in enumerate(items):
        p = norm_product(product or "")
        if p and 2 <= total <= 9 and 1 <= disc <= total:
            buckets.setdefault((p, total), []).append(i)
    sets = []                                    # each: [first index, stem, sig bytes, {disc: [members]}]
    for (_, total), idx in buckets.items():
        clusters: dict[str, list[int]] = {}
        for i in idx:
            clusters.setdefault(mask(items[i][0]), []).append(i)
        gs = []
        for sig, members in sorted(clusters.items(), key=lambda kv: (-len(kv[1]), kv[0].encode("utf-8"))):
            nums = {items[i][2] for i in members}
            st, sb = stem(items[members[0]][0]), sig.encode("utf-8")
            same = [g for g in gs if g[1] == st]
            tgt = next((g for g in same if not nums & g[3].keys()), None)
            if tgt is None and len(nums) < total and same:
                best = -1
                for g in same:
                    n = _lcp(g[2], sb)
                    if n > best:
                        best, tgt = n, g
            if tgt is None:
                tgt = [members[0], st, sb, {}]
                gs.append(tgt)
            for i in members:
                tgt[3].setdefault(items[i][2], []).append(i)
                tgt[0] = min(tgt[0], i)
        sets += gs
    flags = [0] * len(items)
    sid = 0
    for g in sorted((g for g in sets if len(g[3]) >= 2), key=lambda g: g[0]):
        if sid == SET_MAX:
            break
        sid += 1
        for members in g[3].values():
            for k, i in enumerate(members):
                flags[i] = sid << 4 | (FLAG_ALT if k else 0)
    return flags


def apply(res, build_date: int) -> int:
    """Sets a cardscan.ScanResult's entries' `sets` bits and rewrites its LIBRARY.IDX bytes; returns the set count."""
    from .libidx import write_libidx
    flags = assign([(e.path, res.products.get(e.path, ""), e.disc, e.disc_total) for e in res.entries])
    for e, f in zip(res.entries, flags):
        e.sets = f
    res.data = write_libidx(res.entries, res.folders, res.fingerprint, build_date)
    return max(flags, default=0) >> 4


SECTION = "DISCSETS"


def clean_name(name: str) -> str:
    """A set name as the file can hold it: no '=', no control characters, trimmed."""
    return "".join(c for c in (name or "") if c >= " " and c != "=" and c != "\x7f").strip()


def parse_overrides(text: str) -> list[dict]:
    """The [DISCSETS] section as a list of {"name", "split", "members": [(path, disc, alt)]}, in file order."""
    sets: list[dict] = []
    by_name: dict[str, dict] = {}
    split = None
    seen: set[str] = set()
    inside = False
    for raw in text.replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if not line or line[0] == "#":
            continue
        if line[0] == "[" and line.endswith("]"):
            inside = line[1:-1].strip() == SECTION
            continue
        if not inside:
            continue
        eq = line.rfind("=")
        if eq <= 0:
            continue
        path, v = line[:eq].strip(), line[eq + 1:].strip()
        if not path or path in seen:
            continue                                       # an image is in one set only: the first line wins
        seen.add(path)
        if v == "0":
            if split is None:
                split = {"name": "", "split": True, "members": []}
                sets.append(split)
            split["members"].append((path, 0, False))
            continue
        sp = v.find(" ")
        if sp < 0:
            seen.discard(path)
            continue
        num, name = v[:sp], clean_name(v[sp + 1:])
        alt = num.endswith("a")
        if alt:
            num = num[:-1]
        disc = int(num) if num and num.isascii() and num.isdigit() and len(num) <= 9 else -1
        if not name or not 1 <= disc <= 9:
            seen.discard(path)
            continue
        key = "".join(c.upper() if len(c.upper()) == 1 else c for c in name)   # OrdinalIgnoreCase
        s = by_name.get(key)
        if s is None:
            s = by_name[key] = {"name": name, "split": False, "members": []}
            sets.append(s)
        s["members"].append((path, disc, alt))
    return sets


def write_overrides(sets) -> str:
    lines = []
    for s in sets:
        if s["split"]:
            lines += [f"{p}=0" for p, _, _ in s["members"]]
            continue
        name = clean_name(s["name"])
        if not name:
            continue
        lines += [f"{p}={d}{'a' if a else ''} {name}" for p, d, a in s["members"] if 1 <= d <= 9]
    return "" if not lines else f"[{SECTION}]\n" + "".join(l + "\n" for l in lines)


def replace_section(text: str, section_text: str) -> str:
    """USEREDIT.INI's text with its [DISCSETS] section replaced by `section_text` ("" removes it); every other line kept."""
    out, inside = [], False
    for raw in text.replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if line.startswith("[") and line.endswith("]"):
            inside = line[1:-1].strip() == SECTION
        if not inside:
            out.append(raw)
    body = "\n".join(out).rstrip("\n")
    body = body + "\n" if body else ""
    if section_text:
        body += ("\n" if body else "") + section_text
    return body


def resolve(items, edits=None) -> list[dict]:
    idx: dict[str, int] = {}
    for i, it in enumerate(items):
        idx.setdefault(it[0], i)
    taken: set[int] = set()
    user = []
    for e in edits or []:
        present = [m for m in e["members"] if m[0] in idx and idx[m[0]] not in taken]
        for m in present:
            taken.add(idx[m[0]])
        if e["split"]:
            continue
        groups: dict[int, list] = {}
        for m in present:
            if 1 <= m[1] <= 9:
                groups.setdefault(m[1], []).append(m)
        ms = []
        for disc, lst in groups.items():
            lead = next((k for k, m in enumerate(lst) if not m[2]), 0)
            ms += [(idx[m[0]], disc, k != lead) for k, m in enumerate(lst)]
        if len({d for _, d, _ in ms}) >= 2:
            user.append({"members": ms, "user": True})
    rest = [i for i in range(len(items)) if i not in taken]
    flags = assign([items[i] for i in rest])
    detected: dict[int, dict] = {}
    for k, i in enumerate(rest):
        sid = flags[k] >> 4
        if sid:
            detected.setdefault(sid, {"members": [], "user": False})["members"].append((i, items[i][2], bool(flags[k] & FLAG_ALT)))
    allsets = user + list(detected.values())
    allsets.sort(key=lambda r: min(m[0] for m in r["members"]))   # stable, as C#'s OrderBy
    return allsets[:SET_MAX]


def apply_edits(res, build_date: int, edits=None) -> int:
    """With no edits this is `apply` byte for byte."""
    from .libidx import write_libidx
    items = [(e.path, res.products.get(e.path, ""), e.disc, e.disc_total) for e in res.entries]
    sets = resolve(items, edits)
    for e in res.entries:
        e.sets = 0
    for s, r in enumerate(sets):
        total = max(d for _, d, _ in r["members"])
        for i, disc, alt in r["members"]:
            e = res.entries[i]
            e.sets = (s + 1) << 4 | (FLAG_ALT if alt else 0)
            if r["user"]:
                e.disc, e.disc_total = disc, total
    res.data = write_libidx(res.entries, res.folders, res.fingerprint, build_date)
    return len(sets)
