"""Public Action Replay codes for the Saturn (Aether 0.2, the user's Task E): libretro-database's `cht/Sega - Saturn`
(CC-BY-SA-4.0, credited in CREDITS.md), one RetroArch .cht file per disc, named as the Redump DAT names that disc.

Nothing is vendored: `python -m omsat.archeats fetch` downloads the files of the pinned commit into a cache
(build/thirdparty/libretro-saturn-cht/), each checked against `tools/data/cheats/ar_sources.json` (path and SHA-256).
`map` names each file's GAMES.DB key: the file name is a Redump DAT game name (the DAT dbextra pins), so the DAT's serial
for that name is the disc's product, resolved through omsat.match as the menu resolves it. A file maps only when its name
says the region (strict, the user's rule: a list's cheats go only to the region or version it names); one whose DAT
entries of that name and region carry different serials, or none, stays unmapped and is listed. `tools/data/cheats/
ar_keymap.json` is the result; CHEATS.PAK's build reads it with the cache (kaicheats.PAK_LAYERS stays first).

Action Replay code lines, as the Saturn cart reads them (8 hex digits of type + address, 4 of value):
  1aaaaaaa vvvv  16-bit write, every frame   -> Kai cmd 0x01
  3aaaaaaa 00vv  8-bit write, every frame    -> Kai cmd 0x03
  Faaaaaaa vvvv  master code (the hook)      -> the record's master
  Baaaaaaa 0000  the code handler's location -> the record's location
Anything else is not converted, and the cheat holding it is dropped and counted, never patched: `D` (the next code only
while a word equals a value: Kai's 0x0D gates every code, so it does not mean the same), `0`/`6` (no cart type; some are
typos of `1`, which cannot be told), `?` placeholders (the user picks a value), a "Modifier" whose values are all 0000 (the same placeholder, as
GameHacking.org's export writes it), and malformed lines. Every code also goes
through the console editor's rule (menu/launcher/chkai.c om_chk_code_ok, mirrored in code_ok). Names longer than the
format's 30 characters are cut, as the Kai conversion cuts them.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path

from .cheatpak import C_ON, G_CWX, G_MASTER, MAX_CHEATS, MAX_CODES, MAX_NAME, Cheat, Record

ROOT = Path(__file__).resolve().parents[2]
SOURCES_PATH = ROOT / "tools" / "data" / "cheats" / "ar_sources.json"
KEYMAP_PATH = ROOT / "tools" / "data" / "cheats" / "ar_keymap.json"
CACHE = ROOT / "build" / "thirdparty" / "libretro-saturn-cht"
COMMIT = "f89f09cbe13f9f7863ecf20d0ebf2c5ce53be029"         # libretro-database master, 2026-11-27
SUBDIR = "cht/Sega - Saturn"
RAW = "https://raw.githubusercontent.com/libretro/libretro-database/{commit}/{path}"
# a shipped record leaves room for the user's own on every game: 50 of the 128 cheats and 128 of the 512 codes
SHIP_MAX_CHEATS, SHIP_MAX_CODES = MAX_CHEATS - 50, MAX_CODES - 128
DEFAULT_CACHE4 = 8                                          # chkai.h om_chk_default_master: 8 x 4 = the 30-code cap

# chkai.c om_chk_code_ok
_HW, _LW = (0x06000000, 0x06100000), (0x00200000, 0x00300000)
_BLOB = (0x06002580, 0x06002D48)
_GUARD = (0x06000000, 0x06002D48)              # 0.2: past the IGR stub it is the game's IP (was 0x06004000)


def code_ok(addr: int, cmd: int) -> str | None:
    """None, or why the console editor refuses the code (chkai.c om_chk_code_ok, same order)."""
    if cmd not in (0x00, 0x01, 0x03, 0x0D):
        return "cmd"
    if not (_HW[0] <= addr < _HW[1] or _LW[0] <= addr < _LW[1]):
        return "range"
    if cmd != 0x03 and addr & 1:
        return "odd"
    if _BLOB[0] <= addr < _BLOB[1]:
        return "blob"
    if _GUARD[0] <= addr < _GUARD[1]:
        return "guard"
    return None


# --------------------------------------------------------------------------------------------------------------
# The .cht files
# --------------------------------------------------------------------------------------------------------------

_ENTRY = re.compile(r'^cheat(\d+)_(desc|code|enable)\s*=\s*"?(.*?)"?\s*$', re.M)


def parse_cht(text: str) -> list[tuple[str, str]]:
    """RetroArch's .cht: (desc, code) per cheat, in index order."""
    rows: dict[int, dict] = {}
    for i, k, v in _ENTRY.findall(text):
        rows.setdefault(int(i), {})[k] = v
    return [(r.get("desc", ""), r.get("code", "")) for _, r in sorted(rows.items())]


def tokens(code: str) -> list[tuple[str, str]] | None:
    """`AAAAAAAA+VVVV+...` (or the 12-digit `AAAAAAAAVVVV` some files use) as (address word, value) pairs; None when
    malformed."""
    out, pend = [], None
    for t in (x.strip().upper() for x in code.split("+") if x.strip()):
        if pend is None and len(t) == 12:
            out.append((t[:8], t[8:]))
        elif pend is None and len(t) == 8:
            pend = t
        elif pend is not None and len(t) == 4:
            out.append((pend, t))
            pend = None
        else:
            return None
    return out if pend is None and out else None


@dataclass
class Converted:
    master: tuple[int, int] | None = None
    location: int = 0
    cheats: list[Cheat] = field(default_factory=list)
    dropped: dict[str, int] = field(default_factory=dict)
    cut_names: int = 0
    cleaned_names: int = 0         # a tab, a typographic mark or an accent cleaned out of the name


def _drop(c: Converted, why: str):
    c.dropped[why] = c.dropped.get(why, 0) + 1


_ASCII = {"‘": "'", "’": "'", "“": "'", "”": "'", "–": "-", "—": "-", "…": "...",
          "×": "x", "　": " "}


def clean_name(s: str) -> str:
    """a source's cheat name as the console can show it: tabs and other spacing one space, typographic marks their
    ASCII ones, accents dropped (NFKD), anything else left out"""
    import unicodedata
    s = "".join(_ASCII.get(ch, ch) for ch in s)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch if 0x20 <= ord(ch) <= 0x7E else (" " if ch.isspace() else "") for ch in s)
    return re.sub(r"\s+", " ", s).strip()


def convert(rows: list[tuple[str, str]]) -> Converted:
    c = Converted()
    for desc, code in rows:
        pairs = tokens(code)
        if pairs is None:
            _drop(c, "malformed" if code.strip() else "empty")
            continue
        codes, why = [], None
        for a, v in pairs:
            if not re.fullmatch(r"[0-9A-F]{8}", a) or not re.fullmatch(r"[0-9A-F]{4}", v):
                why = "placeholder" if "?" in a + v else "malformed"
                break
            kind, addr, val = a[0], int(a[1:], 16), int(v, 16)
            if kind == "F":
                if not (0x06000000 <= addr < 0x06100000) or addr & 1:
                    why = "master"
                    break
                c.master = c.master or (addr, val)
                continue
            if kind == "B":
                c.location = c.location or addr
                continue
            if kind == "1":
                cmd = 0x01
            elif kind == "3":
                if val > 0xFF:
                    why = "8-bit value over FF"
                    break
                cmd = 0x03
            else:
                why = {"D": "conditional"}.get(kind, f"type {kind}")
                break
            bad = code_ok(addr, cmd)
            if bad:
                why = f"editor:{bad}"
                break
            codes.append((addr, val, cmd))
        if why:
            _drop(c, why)
            continue
        if not codes:
            continue                                          # the master-code row itself
        if (re.search(r"modif", desc, re.I) and all(v == 0 for _, v, _ in codes)
                and not re.search(r"(?<![\w.-])0+(?![\w.-])", desc)):   # a name that says its value is 0 ("Damage
            # Modifier (0)", a time of 00'00'00) means it; a range "(00-03)" is a choice, still a placeholder
            _drop(c, "zero modifier")                          # a "choose a value" code the export wrote as 0000:
            continue                                          # a placeholder, as "?" is (it would set the value to 0)
        if "??" in desc:                                      # "Race ?? Laps": the value is the user's to choose, and
            _drop(c, "placeholder name")                      # the export wrote one in (usually 0)
            continue
        name = clean_name(desc)
        if name != desc.strip():
            c.cleaned_names += 1
        if not name or any(ord(ch) < 0x20 or ord(ch) > 0x7E for ch in name) or len(codes) > 255:
            _drop(c, "name" if len(codes) <= 255 else "too many codes")
            continue
        if len(name) > MAX_NAME:
            c.cut_names += 1
        c.cheats.append(Cheat(name[:MAX_NAME], 0, codes, full=name))
    return c


# --------------------------------------------------------------------------------------------------------------
# Fetch (pinned) and map
# --------------------------------------------------------------------------------------------------------------


def load_sources() -> dict:
    return json.loads(SOURCES_PATH.read_text(encoding="utf-8"))


def fetch(cache: Path = CACHE, sources: dict | None = None) -> Path:
    """Downloads every pinned file not already in the cache with its pinned hash; a mismatch is an error."""
    src = sources or load_sources()
    cache.mkdir(parents=True, exist_ok=True)
    import urllib.request
    for f in src["files"]:
        p = cache / f["name"]
        if p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest() == f["sha256"]:
            continue
        url = RAW.format(commit=src["commit"], path=urllib.parse.quote(f"{src['dir']}/{f['name']}"))
        req = urllib.request.Request(url, headers={"User-Agent": "Aether-omsat/0.2 (CHEATS.PAK build)"})
        with urllib.request.urlopen(req, timeout=120) as r:
            data = r.read()
        if hashlib.sha256(data).hexdigest() != f["sha256"]:
            raise ValueError(f"{f['name']}: SHA-256 differs from ar_sources.json")
        p.write_bytes(data)
    return cache


def cached_files(cache: Path = CACHE, sources: dict | None = None) -> dict[str, str] | None:
    """name -> text of every pinned file, or None when the cache is missing or any file is not the pinned one."""
    src = sources or load_sources()
    out = {}
    for f in src["files"]:
        p = cache / f["name"]
        if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest() != f["sha256"]:
            return None
        out[f["name"]] = p.read_bytes().decode("utf-8", errors="replace")
    return out


_TAG = re.compile(r"\s*\((RetroArch|diff|Rumble|R)\)", re.I)
_REV = re.compile(r"\s*\((Rev [A-Z0-9]+|v[0-9.]+)\)", re.I)
_REGIONS = ("USA", "Europe", "Japan", "Brazil", "Korea", "Asia", "Taiwan", "Germany", "France", "Spain", "Italy", "UK")


def _key_title(name: str) -> tuple[str, frozenset]:
    """(the title without its tags, comparable; the regions the name lists): "Horde, The (USA)" -> ("horde the", {USA})"""
    n = _REV.sub("", _TAG.sub("", name))
    head = re.split(r"\s*\(", n, 1)[0]
    head = re.sub(r",\s*(The|A|An)$", r" \1", head).strip()
    head = re.sub(r"^(The|A|An)\s+(.*)$", r"\2 \1", head)
    regs = frozenset(re.findall(r"\b(" + "|".join(_REGIONS) + r")\b", n))
    return re.sub(r"[^a-z0-9]+", " ", head.lower()).strip(), regs


def map_files(names: list[str], dat_games, recs, aliases) -> dict:
    """{"files": {name: {"key", "serial", "dat"} or {"key": None, "why"}}, "counts"}"""
    from .match import Matcher
    m = Matcher([r.key for r in recs], aliases)
    by_title: dict[str, list] = {}
    for g in dat_games:
        if "(Disc " in g.name and "(Disc 1)" not in g.name:
            continue
        t, regs = _key_title(g.name.replace(" (Disc 1)", ""))
        by_title.setdefault(t, []).append((regs, g))
    out, counts = {}, {"mapped": 0, "unmapped": 0}
    for n in sorted(names):
        stem = n[:-4] if n.lower().endswith(".cht") else n
        t, regs = _key_title(stem)
        if not regs:
            out[n] = {"key": None, "why": "no region in the name"}
        else:
            # the discs of that title sold in (at least) the regions the file names: "(USA)" is the "(USA, Brazil)" disc
            # (exactly those regions first; a wider disc only when none is)
            gs = ([g for r, g in by_title.get(t, []) if regs == r]
                  or [g for r, g in by_title.get(t, []) if regs <= r])
            sers = sorted({g.serial for g in gs})
            keys = sorted({m.match(g.serial, g.area).key or "" for g in gs})      # an alias serial is its key's
            if not gs:
                out[n] = {"key": None, "why": "no Redump DAT entry of this name and region"}
            elif len(keys) > 1:
                out[n] = {"key": None, "why": "DAT entries of this name and region are different discs: "
                                                + ", ".join(f"{s} ({m.match(s, '').key})" for s in sers)}
            elif not keys[0]:
                out[n] = {"key": None, "why": f"serial {', '.join(sers)} names no GAMES.DB game"}
            else:
                out[n] = {"key": keys[0], "serial": ", ".join(sers), "dat": sorted(g.name for g in gs)}
        counts["mapped" if out[n]["key"] else "unmapped"] += 1
    return {"files": out, "counts": counts}


# --------------------------------------------------------------------------------------------------------------
# Into CHEATS.PAK's records
# --------------------------------------------------------------------------------------------------------------


def merge_into(records: dict[str, Record], files: dict[str, str], keymap: dict, only_new: bool = False,
               cap: bool = True, src: str = "") -> dict:
    """Adds the mapped files' cheats to records (in place): a key with a record (Kai's) takes the AR cheats whose code
    lines no cheat of that record has (dedupe by code content; Kai's master and place stay) -- unless only_new, which
    leaves every existing record as it is; a key without one gets a new record, with the file's master code and
    location when it has them (none: flags 0, a record only the editors' default master or a universal engine can run).
    cap False (a card build, which groups variants first and caps after: omsat.cheatvar.ship_cap): every cheat, and a
    duplicate's name kept as an alias of its codes (the variants' labels). Returns the report."""
    rep = {"files": 0, "keys_new": 0, "keys_added_to": 0, "cheats_added": 0, "cheats_dup": 0, "no_master": [],
           "dropped": {}, "cut_names": 0, "over_cap": 0}
    for name, row in sorted(keymap["files"].items()):
        k = row.get("key")
        if not k or name not in files:
            continue
        c = convert(parse_cht(files[name]))
        rep["files"] += 1
        rep["cut_names"] += c.cut_names
        for why, n in c.dropped.items():
            rep["dropped"][why] = rep["dropped"].get(why, 0) + n
        if not c.cheats:
            continue
        r = records.get(k)
        new = r is None
        if not new and only_new:
            rep["skipped_existing"] = rep.get("skipped_existing", 0) + 1
            continue
        if new:
            if c.master:
                r = Record(c.master[0], c.master[1], G_MASTER | G_CWX, c.location, DEFAULT_CACHE4)
            else:
                r = Record(0, 0, 0, 0, 0)
                rep["no_master"].append(k)
        have = {tuple(x.codes) for x in r.cheats}
        added = 0
        for ch in c.cheats:
            if tuple(ch.codes) in have:
                rep["cheats_dup"] += 1
                if (ch.full or ch.name) not in r.aliases.setdefault(tuple(ch.codes), []):
                    r.aliases[tuple(ch.codes)].append(ch.full or ch.name)
                continue
            if cap and (len(r.cheats) + 1 > SHIP_MAX_CHEATS
                        or sum(len(x.codes) for x in r.cheats) + len(ch.codes) > SHIP_MAX_CODES):
                rep["over_cap"] += 1
                continue
            r.cheats.append(Cheat(ch.name, ch.flags & C_ON, list(ch.codes), full=ch.full, src=src))
            have.add(tuple(ch.codes))
            added += 1
        rep["cheats_added"] += added
        if new and added:
            records[k] = r
            rep["keys_new"] += 1
        elif added:
            rep["keys_added_to"] += 1
    rep["no_master"] = sorted(set(rep["no_master"]) & set(records))
    return rep


# --------------------------------------------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------------------------------------------


def cmd_pin(a) -> int:
    """one-time: pin the cache's files (as downloaded from the commit) into ar_sources.json"""
    files = sorted(p.name for p in Path(a.cache).iterdir() if p.suffix.lower() == ".cht")
    src = {"source": "libretro-database (https://github.com/libretro/libretro-database), cht/Sega - Saturn: RetroArch "
                     "cheat files of public Action Replay codes, CC-BY-SA-4.0; fetched by omsat.archeats, not vendored",
           "commit": COMMIT, "dir": SUBDIR,
           "files": [{"name": n, "sha256": hashlib.sha256((Path(a.cache) / n).read_bytes()).hexdigest()} for n in files]}
    SOURCES_PATH.write_text(json.dumps(src, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"{SOURCES_PATH}: {len(files)} files")
    return 0


def cmd_fetch(a) -> int:
    print(fetch(Path(a.cache)))
    return 0


def cmd_map(a) -> int:
    from .dbextra import DEFAULT_DAT, fetch_dat, parse_dat
    from .gamesdb import read_gamesdb
    dat = fetch_dat(Path(a.dat) if a.dat else DEFAULT_DAT).read_text(encoding="utf-8")
    games, _ = parse_dat(dat)
    recs, _, aliases = read_gamesdb(Path(a.gamesdb).read_bytes())
    names = [f["name"] for f in load_sources()["files"]]
    km = map_files(names, games, recs, aliases)
    KEYMAP_PATH.write_text(json.dumps(km, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(km["counts"]))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pin")
    p.add_argument("--cache", default=str(CACHE))
    f = sub.add_parser("fetch")
    f.add_argument("--cache", default=str(CACHE))
    m = sub.add_parser("map")
    m.add_argument("--gamesdb", default=str(ROOT / "build" / "db" / "GAMES.DB"))
    m.add_argument("--dat")
    a = ap.parse_args(argv)
    return {"pin": cmd_pin, "fetch": cmd_fetch, "map": cmd_map}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
