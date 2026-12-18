"""Which JHL-run games have cheats the immediate JHL arm cannot serve (the cheats plan, Task 2).

The immediate arm (menu/launcher/chkai.c om_chk_plan_jhl, c39b14a) runs a record under JHL when its master is in the
BIOS SCU dispatcher, OM_CHK_DISP_LO..HI = 0x060008F4..0x0600094C (no master: the default 0x06000914 is), and leaves
out any cheat with a 0x00 one-shot code. So a record NEEDS A DEFERRED ARM when its master is outside that range or it
has a 0x00 code -- but only if the game actually runs under JHL:
  1. JHL-required in tools/data/compat/loader_compat.json (loader "jhl"), or
  2. a multi-disc set (the Redump DAT's "(Disc N)" entries; Auto sends a set to JHL for the lid swap) with no
     explicit CWX row in loader_compat, or
  3. set to JHL in a PERGAME.INI given with --pergame (the user's own choice).

    python -m omsat.cheatjhlset [CHEATS.PAK] [--pergame PERGAME.INI] > build/cheatjhlset.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from . import cheatpak as cp

DISP_LO, DISP_HI = 0x060008F4, 0x0600094C          # menu/src/cheatpak.h OM_CP_DISP_LO / _HI
ROOT = Path(__file__).resolve().parents[2]


def needs(r: cp.Record) -> str | None:
    """0.2: the JHL arm takes 0x06000914 and trapa #7 for every record (chkai.h OM_CHK_JHL_*), so only one-shots"""
    n = sum(1 for c in r.cheats if any(x[2] == 0x00 for x in c.codes))
    return f"one-shot 00 x {n}" if n else None


def classify(records: dict, jhl_required: set, multi_disc: set, cwx_rows: set, pergame_jhl: set,
             titles: dict | None = None) -> dict:
    run = {k for k in records
           if k in jhl_required or k in pergame_jhl or (k in multi_disc and k not in cwx_rows)}
    out, ok = [], 0
    for k in sorted(run):
        why = needs(records[k])
        if why:
            out.append({"key": k, "title": (titles or {}).get(k, ""), "why": why,
                        "how": sorted(w for w, s in (("jhl-required", jhl_required), ("multi-disc", multi_disc),
                                                     ("pergame", pergame_jhl)) if k in s)})
        else:
            ok += 1
    return {"denominator": {"records": len(records), "jhl_run_games": len(run)}, "need_deferred": out,
            "immediate_ok": ok}


def main(argv=None) -> int:
    from .dbextra import DEFAULT_DAT, fetch_dat, parse_dat
    from .gamesdb import read_gamesdb
    from .match import Matcher
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("pak", nargs="?", default=str(ROOT / "tools" / "data" / "cheats" / "CHEATS.PAK"))
    ap.add_argument("--gamesdb", default=str(ROOT / "build" / "db" / "GAMES.DB"))
    ap.add_argument("--pergame")
    a = ap.parse_args(argv)
    recs, _, aliases = read_gamesdb(Path(a.gamesdb).read_bytes())
    m = Matcher([r.key for r in recs], aliases)
    titles = {r.key: r.title_en for r in recs}
    lc = json.loads((ROOT / "tools" / "data" / "compat" / "loader_compat.json").read_text(encoding="utf-8"))
    key = lambda g: m.match(g["product"], g.get("area", "")).key or g["product"]
    jhl = {key(g) for g in lc["games"] if g.get("loader") == "jhl"}
    cwx = {key(g) for g in lc["games"] if g.get("loader") == "cwx"}
    games, _ = parse_dat(fetch_dat(DEFAULT_DAT).read_text(encoding="utf-8"))
    sets = {k for g in games if "(Disc " in g.name and (k := m.match(g.serial, g.area).key)}
    pg = set()
    if a.pergame:
        from .pergame import parse
        for g in parse(Path(a.pergame).read_text(encoding="utf-8", errors="replace")):
            if getattr(g, "loader", "") == "jhl":
                pg.add(m.match(re.split(r"[@\[]", g.id)[0], "").key or g.id)
    out = classify(cp.read_pak(Path(a.pak).read_bytes()), jhl, sets, cwx, pg, titles)
    out["sources"] = {"jhl_required": len(jhl), "multi_disc_keys": len(sets), "cwx_rows": len(cwx),
                      "pergame_jhl": len(pg)}
    json.dump(out, sys.stdout, indent=1, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
