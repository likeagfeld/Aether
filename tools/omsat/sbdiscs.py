"""Aether Online discs, made only by R11's switchboard at Aether's pin: the vendored tree's own build.sh and hook
builds, its mkonline.py (the disc) and its mkmanifest.py (the disc's games.json entry), unmodified.

    python -m omsat.sbdiscs kit [--work DIR] [--saturn-libs DIR]
        build/switchboard.bin and every patches/*/build/hook.bin at the pin, by switchboard's own build.sh scripts in
        its toolchain image (docker; SB_BUILD_IMAGE, default switchboard-build), in a copy of online/switchboard under
        DIR (the vendored tree is never written). LOBBY_VERSION and LT_COMMIT are the pinned games.json's switchboard
        version and commit, so the kit makes the bytes that games.json lists (SBLINK carries LT_COMMIT).
    python -m omsat.sbdiscs make DISC=SOURCE.cue [DISC=SOURCE.cue ...] --out OUT [--lib DIR] [--work DIR]
        switchboard's mkonline.py DISC SOURCE OUT for each (OUT/online/<DISC>/), then mkmanifest.py's entry for it,
        checked against the pinned games.json: the same match id and the same Track 01 md5, or it is refused. Then
        OUT's ONLINE.MAN (omsat.onlineman): /ONLINE.MAN for OUT as a switchboard-front card (no /aether).
    python -m omsat.sbdiscs list
        the discs the pin makes, with the image each needs (mkonline.py list) and its games.json match id

--lib: Sega's XBAND files for the lockstep discs made from a retail image (switchboard's docs/patch-your-own.md);
SATURN_LIBS / --saturn-libs: a saturn-libs checkout (switchboard's docs/building.md). The Card Manager's patches are R11's
(switchboard main's aether/games.json, made by its mkaether.py from these discs).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import onlineman, sbmanifest, sbvendor

ROOT = sbvendor.ROOT
VENDORED = sbvendor.VENDORED
MANIFEST = VENDORED / "games.json"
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
    raise DiscError("%s is not in switchboard's games.json at %s" % (disc, sbvendor.short()))


def entry_by_match(match_id: str) -> dict | None:
    for d in manifest()["discs"]:
        if (d.get("match_id") or "").upper() == match_id.upper():
            return d
    return None


def copy_tree(work: Path) -> Path:
    """The vendored tree copied to work/switchboard (a kit already built there is kept: its build/ folders)."""
    dest = work / "switchboard"
    for src in VENDORED.rglob("*"):
        rel = src.relative_to(VENDORED)
        if src.is_dir() or "__pycache__" in rel.parts:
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
    """Build the switchboard and every hook at the pin; their md5s."""
    sb = copy_tree(work)
    env = _env(work, saturn_libs)
    scripts = ["build.sh"] + sorted(str(p.relative_to(sb).as_posix()) for p in (sb / "patches").glob("*/build.sh"))
    for s in scripts:
        r = subprocess.run([_bash(), s], cwd=sb, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if r.returncode:
            raise DiscError("%s failed:\n%s" % (s, r.stdout[-4000:]))
    out = {"switchboard": _md5(sb / "build" / "switchboard.bin")}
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


def make(jobs: list[tuple[str, Path]], out: Path, lib: str | None = None, work: Path = WORK) -> list[dict]:
    """mkonline.py for each (disc, source), then mkmanifest.py's entry for it, checked against the pinned games.json."""
    sb = work / "switchboard"
    if not (sb / "build" / "switchboard.bin").is_file():
        raise DiscError("no kit in %s: python -m omsat.sbdiscs kit first" % work)
    copy_tree(work)                 # the kit's sources are the pin's, whatever was there before
    out.mkdir(parents=True, exist_ok=True)
    made = []
    for disc, source in jobs:
        want = entry_of(disc)
        cmd = [sys.executable, "-I", str(sb / "mkonline.py"), disc, str(source), str(out)]
        if lib:
            cmd += ["--lib", str(lib)]
        r = subprocess.run(cmd, cwd=sb, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        print(r.stdout.rstrip())
        if r.returncode and "DIFFERS" not in r.stdout and "no reference" not in r.stdout:
            raise DiscError("mkonline.py %s failed" % disc)
        got = json.loads(_py(sb, "import json, sys, mkmanifest; print(json.dumps(mkmanifest.entry(sys.argv[1], sys.argv[2])[0]))",
                             str(out / "online"), disc))
        bad = [k for k in ("match_id", "method", "disc_title") if got.get(k) != want.get(k)]
        front = sbmanifest.front_of(want, got.get("track01_md5"))   # either front's Track 01 (FRONT=aether: schema 2)
        if front is None:
            bad.append("track01_md5")
        if bad:
            raise DiscError("%s is not the disc switchboard's games.json lists at %s: %s" % (
                disc, sbvendor.short(), ", ".join("%s %s, not %s" % (k, got.get(k), want.get(k)) for k in bad)))
        print("%-8s match id %s, Track 01 %s: the pinned games.json's (%s front)" % (
            disc, got["match_id"], got["track01_md5"], front))
        got["front"] = front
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
    m.add_argument("--lib", default=os.environ.get("SB_XBAND_LIB"))
    m.add_argument("--work", type=Path, default=WORK)
    sub.add_parser("list")
    a = ap.parse_args(argv)
    try:
        if (ROOT / ".git").exists() and sbvendor.check():     # a checkout (the release files have no git to ask)
            raise DiscError("online/switchboard is not the pinned commit's: python -m omsat.sbvendor check")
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
            make(jobs, a.out, a.lib, a.work)
            # OUT as a card: /ONLINE.MAN (or /aether/ONLINE.MAN on an Aether card)
            man = onlineman.write(a.out, log=lambda s: print("note: " + s))
            if man is not None and onlineman._read(onlineman.path_of(a.out)) == man:   # else as it was (noted)
                print("wrote %s (%d B)" % (onlineman.path_of(a.out), len(man)))
    except (onlineman.ManifestError, sbmanifest.SchemaError) as e:
        print("error: ONLINE.MAN not written: %s" % e)
        return 1
    except (DiscError, sbvendor.VendorError) as e:
        print("error: %s" % e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
