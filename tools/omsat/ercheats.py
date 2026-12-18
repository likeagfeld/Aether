"""The erings emulator's Saturn cheat list (https://github.com/user-none/erings, gamedata/cheats/, GPL-3.0-or-later,
credited in CREDITS.md): one JSON file per disc, named and keyed by the disc's own IP.BIN product number, each with the
game's Action Replay master code and cheats. Fetched and pinned like omsat.archeats (nothing vendored):
`tools/data/cheats/er_sources.json` holds the commit and each file's SHA-256; the cache is
build/thirdparty/erings-cheats/.

Mapping is strict: a file maps only when its product number resolves through omsat.match to a GAMES.DB key as an exact
code, an alias or the same code spelt differently (skeleton) -- never a prefix or a suffix relative, which would be
another region's or version's disc -- except the 10-character cut of a longer key, which is the IP.BIN product
field of that very disc ("T-7033H-5" is T-7033H-50's). Conversion, validation and the merge into CHEATS.PAK are archeats' own
(convert, code_ok, merge_into): each file becomes the .cht-style rows archeats reads.

    python -m omsat.ercheats pin|fetch|map
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCES_PATH = ROOT / "tools" / "data" / "cheats" / "er_sources.json"
KEYMAP_PATH = ROOT / "tools" / "data" / "cheats" / "er_keymap.json"
CACHE = ROOT / "build" / "thirdparty" / "erings-cheats"
COMMIT = "200e41d09b6e4e115ee845a9d021479cc7238a20"          # user-none/erings main, 2026-11-28
SUBDIR = "gamedata/cheats"
RAW = "https://raw.githubusercontent.com/user-none/erings/{commit}/{path}"


def to_cht(text: str) -> str:
    """One erings file as the RetroArch .cht text archeats.parse_cht reads (master code first)."""
    d = json.loads(text)
    rows = []
    if d.get("master_code"):
        rows.append(("Master Code", d["master_code"]))
    rows += [(c.get("name", ""), c.get("code", "")) for c in d.get("cheats", [])]
    out = [f"cheats = {len(rows)}\n"]
    for i, (n, c) in enumerate(rows):
        code = "+".join(c.split())
        out.append(f'cheat{i}_desc = "{n}"\ncheat{i}_code = "{code}"\ncheat{i}_enable = false\n')
    return "\n".join(out)


def load_sources() -> dict:
    return json.loads(SOURCES_PATH.read_text(encoding="utf-8"))


def fetch(cache: Path = CACHE, sources: dict | None = None) -> Path:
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
            raise ValueError(f"{f['name']}: SHA-256 differs from er_sources.json")
        p.write_bytes(data)
    return cache


def cached_files(cache: Path = CACHE, sources: dict | None = None) -> dict[str, str] | None:
    """name -> .cht-style text of every pinned file, or None when the cache is missing or a file is not the pinned one."""
    src = sources or load_sources()
    out = {}
    for f in src["files"]:
        p = cache / f["name"]
        if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest() != f["sha256"]:
            return None
        out[f["name"]] = to_cht(p.read_text(encoding="utf-8"))
    return out


def map_files(raw: dict[str, str], recs, aliases) -> dict:
    """{"files": {name: {"key", "serial"} or {"key": None, "why", "serial"}}, "counts"} -- raw: name -> JSON text"""
    from .match import Matcher
    keys = [r.key for r in recs]
    m = Matcher(keys, aliases)
    out, counts = {}, {"mapped": 0, "unmapped": 0}
    for n in sorted(raw):
        serial = json.loads(raw[n]).get("serial", n[:-5])
        r = m.match(serial, "")
        cut = [k for k in keys if len(serial) == 10 and len(k) > 10 and k.startswith(serial)]   # IP.BIN's 10-char field
        if r.key and r.how in ("exact", "alias", "skeleton"):
            out[n] = {"key": r.key, "serial": serial}
        elif len(cut) == 1:                                       # the one longer key that field is cut from
            out[n] = {"key": cut[0], "serial": serial}
        else:
            out[n] = {"key": None, "serial": serial,
                      "why": f"product {serial} names no one GAMES.DB game" + (f" (only a {r.how} match)" if r.key else "")}
        counts["mapped" if out[n]["key"] else "unmapped"] += 1
    return {"files": out, "counts": counts}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=("pin", "fetch", "map"))
    ap.add_argument("--cache", default=str(CACHE))
    ap.add_argument("--gamesdb", default=str(ROOT / "build" / "db" / "GAMES.DB"))
    a = ap.parse_args(argv)
    cache = Path(a.cache)
    if a.cmd == "pin":
        names = sorted(p.name for p in cache.iterdir() if p.suffix == ".json")
        src = {"source": "erings (https://github.com/user-none/erings), gamedata/cheats: the emulator's Saturn Action Replay "
                         "lists, one file per IP.BIN product number, GPL-3.0-or-later; fetched by omsat.ercheats, not vendored",
               "commit": COMMIT, "dir": SUBDIR,
               "files": [{"name": n, "sha256": hashlib.sha256((cache / n).read_bytes()).hexdigest()} for n in names]}
        SOURCES_PATH.write_text(json.dumps(src, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(f"{SOURCES_PATH}: {len(names)} files")
    elif a.cmd == "fetch":
        print(fetch(cache))
    else:
        from .gamesdb import read_gamesdb
        recs, _, aliases = read_gamesdb(Path(a.gamesdb).read_bytes())
        raw = {f["name"]: (cache / f["name"]).read_text(encoding="utf-8") for f in load_sources()["files"]}
        km = map_files(raw, recs, aliases)
        KEYMAP_PATH.write_text(json.dumps(km, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(json.dumps(km["counts"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
