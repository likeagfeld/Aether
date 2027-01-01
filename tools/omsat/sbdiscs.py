"""Aether Online discs, made only by the switchboard in online/ (Rudger's): its own sb/build.sh and hook builds, its
tools/mkonline.py (the disc) and tools/mkmanifest.py (the disc's games.json entry).

    python -m omsat.sbdiscs kit [--work DIR] [--saturn-libs DIR]
        sb/build/switchboard.bin and every patches/*/build/hook.bin, by the switchboard's own build.sh scripts in
        its toolchain image (docker; SB_BUILD_IMAGE, default switchboard-build), in a copy of the switchboard's part of
        online/ under DIR (the checkout is never written), with the room program for both modems (P2LINK=1) and the WiFi
        adapter's module of each game whose disc is for both. LOBBY_VERSION and LT_COMMIT are games.json's switchboard
        version and commit, so the kit makes the bytes that games.json lists (SBLINK carries LT_COMMIT).
    python -m omsat.sbdiscs make DISC=SOURCE.cue [DISC=SOURCE.cue ...] --out OUT [--work DIR]
        tools/mkonline.py DISC SOURCE OUT [--adapter] for each (OUT/AetherOnlineGames/<NAME>/), then mkmanifest.py's entry
        for it, checked against games.json: the same match id and the same Track 01 md5, or it is refused.
        Then OUT's ONLINE.MAN (omsat.onlineman): /ONLINE.MAN for OUT as a card with no /aether.
    python -m omsat.sbdiscs list
        the discs games.json lists, with the image each needs (mkonline.py list) and its games.json match id

SATURN_LIBS / --saturn-libs: a saturn-libs checkout (github.com/R11/saturn-libs). The Card Manager's patches are the
feed's (online/aether/games.json, made by tools/mkaether.py from these discs).
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import aetherfeed, onlineman, sbmanifest

ROOT = Path(__file__).resolve().parents[2]
ONLINE = ROOT / "online"
MANIFEST = ONLINE / "games.json"
# the switchboard's part of online/ (Aether's own service/, dreampi/, front/ and client code stay out of the kit)
KIT_PARTS = ("sb", "patches", "tools", "helper", "rig", "aether", "games.json", "LICENSE")
WORK = ROOT / "build" / "switchboard"        # gitignored (build/)


class DiscError(Exception):
    pass


def manifest() -> dict:
    try:
        return sbmanifest.taken(json.loads(MANIFEST.read_text(encoding="utf-8")))
    except sbmanifest.SchemaError as e:
        raise DiscError(str(e))


def entry_of(disc: str) -> dict:
    for d in manifest()["discs"]:
        if d["disc"] == disc:
            return d
    raise DiscError("%s is not in switchboard's games.json (built at %s)" % (disc, sbmanifest.BUILT))


def entry_by_match(match_id: str) -> dict | None:
    for d in manifest()["discs"]:
        if (d.get("match_id") or "").upper() == match_id.upper():
            return d
    return None


def both_modems(disc: str) -> bool:
    """games.json's disc is the one for both modems, the NetLink and the WiFi adapter: mkonline.py --adapter makes it."""
    m = re.search(r"(?ms)^ADAPTER_IDS = (\{.*?\})", (ONLINE / "tools" / "mkonline.py").read_text(encoding="utf-8"))
    return bool(m) and ast.literal_eval(m.group(1)).get(disc, "") == entry_of(disc)["match_id"]


def copy_tree(work: Path) -> Path:
    """The switchboard's part of online/ copied to work/online (a kit already built there is kept: its build/ folders;
    the checkout's own build outputs are not copied)."""
    dest = work / "online"
    for src in (p for part in KIT_PARTS for p in ([ONLINE / part] if (ONLINE / part).is_file() else (ONLINE / part).rglob("*"))):
        rel = src.relative_to(ONLINE)
        if src.is_dir() or "__pycache__" in rel.parts or any(x.startswith("build") for x in rel.parts[:-1]):
            continue
        out = dest / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, out)
    return dest


def _env(work: Path, saturn_libs: str | None) -> dict:
    env = dict(os.environ)
    env.setdefault("SB_BUILD_IMAGE", "switchboard-build")
    env["LOBBY_VERSION"] = manifest()["switchboard"]["version"]
    env["LT_COMMIT"] = manifest()["switchboard"]["commit"]   # build.sh's git default would be this checkout's commit
    env["P2LINK"] = "1"
    if saturn_libs:
        env["SATURN_LIBS"] = str(Path(saturn_libs).resolve())
    if os.name == "nt":          # build.sh calls python3, which Windows has only as the Store's alias: this Python
        shim = work / "bin"
        shim.mkdir(parents=True, exist_ok=True)
        (shim / "python3").write_text(       # with MSYS_NO_PATHCONV, its path arguments as Windows paths
            '#!/bin/bash\na=()\nfor x in "$@"; do case "$x" in /*) x=$(cygpath -w "$x");; esac; a+=("$x"); done\n'
            'exec "%s" "${a[@]}"\n' % Path(sys.executable).as_posix(), newline="\n")
        env["PATH"] = str(shim) + os.pathsep + env.get("PATH", "")
        env["MSYS_NO_PATHCONV"] = "1"    # Git Bash would rewrite docker's -v HOST:/workspace and -w /workspace
    return env


def _bash() -> str:
    b = shutil.which("bash")
    if not b:
        raise DiscError("needs bash (on Windows: Git for Windows) and docker")
    return b


def kit(work: Path = WORK, saturn_libs: str | None = None) -> dict:
    """Build the switchboard and every hook; their md5s."""
    sb = copy_tree(work)
    env = _env(work, saturn_libs)
    hooks = sorted(str(p.relative_to(sb).as_posix()) for p in (sb / "patches").glob("*/build.sh"))
    both = [d["disc"] for d in manifest()["discs"] if d.get("match_id") and both_modems(d["disc"])]
    dirs = _py(sb / "tools", "import sys, mkonline; print(*[mkonline.GAMES[d].patch[0].split('/')[0] for d in sys.argv[1:]])", *both)
    for s in [["sb/build.sh"]] + [[h] for h in hooks] + [["patches/common/p2mod/build.sh", d] for d in dirs.split()]:
        r = subprocess.run([_bash(), *s], cwd=sb, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if r.returncode:
            raise DiscError("%s failed:\n%s" % (" ".join(s), r.stdout[-4000:]))
    out = {"switchboard": _md5(sb / "sb" / "build" / "switchboard.bin")}
    for h in sorted((sb / "patches").glob("*/build/hook.bin")):
        out[h.parent.parent.name] = _md5(h)
    return out


def _md5(p: Path) -> str:
    import hashlib
    h = hashlib.md5()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _py(sb: Path, code: str, *args: str) -> str:
    r = subprocess.run([sys.executable, "-c", code, *args], cwd=sb, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       text=True)
    if r.returncode:
        raise DiscError(r.stdout.strip()[-4000:])
    return r.stdout


def make(jobs: list[tuple[str, Path]], out: Path, work: Path = WORK) -> list[dict]:
    """mkonline.py for each (disc, source), then mkmanifest.py's entry for it, checked against games.json."""
    sb = work / "online"
    if not (sb / "sb" / "build" / "switchboard.bin").is_file():
        raise DiscError("no kit in %s: python -m omsat.sbdiscs kit first" % work)
    copy_tree(work)                 # the kit's sources are the checkout's, whatever was there before
    tools = sb / "tools"
    out.mkdir(parents=True, exist_ok=True)
    made = []
    for disc, source in jobs:
        want = entry_of(disc)
        cmd = [sys.executable, "-I", str(tools / "mkonline.py"), disc, str(source), str(out)] + ["--adapter"] * both_modems(disc)
        r = subprocess.run(cmd, cwd=tools, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        print(r.stdout.rstrip())
        if r.returncode and "DIFFERS" not in r.stdout and "no reference" not in r.stdout:
            raise DiscError("mkonline.py %s failed" % disc)
        got = json.loads(_py(tools, "import json, sys, mkmanifest; print(json.dumps(mkmanifest.read(sys.argv[1], sys.argv[2])[0]))",
                             str(out / onlineman.AETHER_FOLDER), disc))
        bad = [k for k in ("match_id", "method", "disc_title") if got.get(k) != want.get(k)]
        if not sbmanifest.at_pin(want, got.get("track01_md5")):
            bad.append("track01_md5")
        if bad:
            raise DiscError("%s is not the disc switchboard's games.json lists (built at %s): %s" % (
                disc, sbmanifest.BUILT, ", ".join("%s %s, not %s" % (k, got.get(k), want.get(k)) for k in bad)))
        print("%-8s match id %s, Track 01 %s: games.json's" % (disc, got["match_id"], got["track01_md5"]))
        made.append(got)
    return made


def listing() -> list[str]:
    lines = []
    for d in manifest()["discs"]:
        if d.get("source"):
            lines.append("%-8s %s  %-34s needs %s (Track 01 md5 %s)" % (
                d["disc"], d["match_id"], d["name"], d["source"]["image"], d["source"]["track01_md5"]))
    return lines


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m omsat.sbdiscs", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    k = sub.add_parser("kit")
    k.add_argument("--work", type=Path, default=WORK)
    k.add_argument("--saturn-libs", default=os.environ.get("SATURN_LIBS"))
    m = sub.add_parser("make")
    m.add_argument("jobs", nargs="+", help="DISC=SOURCE.cue")
    m.add_argument("--out", type=Path, required=True)
    m.add_argument("--work", type=Path, default=WORK)
    sub.add_parser("list")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "list":
            print("\n".join(listing()))
        elif a.cmd == "kit":
            for name, md5 in kit(a.work, a.saturn_libs).items():
                print("%-20s %s" % (name, md5))
        else:
            jobs = []
            for j in a.jobs:
                disc, sep, src = j.partition("=")
                if not sep:
                    raise DiscError("%s: give DISC=SOURCE.cue" % j)
                jobs.append((disc.upper(), Path(src)))
            make(jobs, a.out, a.work)
            # OUT as a card: /ONLINE.MAN (or /aether/ONLINE.MAN on an Aether card)
            man = onlineman.write(a.out, log=lambda s: print("note: " + s), rooms=aetherfeed.rooms(aetherfeed.load()))
            if man is not None and onlineman._read(onlineman.path_of(a.out)) == man:   # else as it was (noted)
                print("wrote %s (%d B)" % (onlineman.path_of(a.out), len(man)))
    except (onlineman.ManifestError, sbmanifest.SchemaError) as e:
        print("error: ONLINE.MAN not written: %s" % e)
        return 1
    except DiscError as e:
        print("error: %s" % e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
