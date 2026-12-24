#!/usr/bin/env python3
# Aether Card Manager, GPL-3.0-or-later.
"""The menu music's pin (manager/VibeMenuCardManager.Core/Music/music-manifest.json).

The music is not in the Card Manager's packages: it is one file, BGM.MUS, uploaded once as an asset of a release of
its own (a tag such as music-1), and every build pins it by size and SHA-256. A release cut runs:

    python manager/release/music_manifest.py make <folder with BGM.MUS> --tag music-1
        writes the manifest (default: the Core project's own file; --out for another place), then commit it
    python manager/release/music_manifest.py check [<manifest>] [<folder with BGM.MUS>]
        exit 0 when the manifest is pinned (and, with a folder, when its BGM.MUS is the pinned file)

The rules are the same as Core/Music/MusicManifest.cs Problems and Core/Music/Music.targets. Standard library only.
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

NAME = "BGM.MUS"
CARD_PATH = "aether/MUSIC/BGM.MUS"      # menu/app/audio.h OM_PATH_MUSIC
REPO = "https://github.com/likeagfeld/Aether/releases/download/"
DEFAULT = Path(__file__).resolve().parents[1] / "VibeMenuCardManager.Core" / "Music" / "music-manifest.json"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for piece in iter(lambda: f.read(1 << 20), b""):
            h.update(piece)
    return h.hexdigest()


def problems(text):
    """Why this manifest text is not a pinned one (empty: it is)."""
    try:
        m = json.loads(text)
    except ValueError as e:
        return [f"not JSON: {e}"]
    if not isinstance(m, dict):
        return ["not a JSON object"]
    out = []
    if m.get("version") != 1 or isinstance(m.get("version"), bool):
        out.append("version is not 1")
    base = m.get("base_url")
    if not isinstance(base, str) or not re.fullmatch(re.escape(REPO) + r"[A-Za-z0-9._-]+/", base):
        out.append(f"base_url is not {REPO}<tag>/")
    files = m.get("files")
    if not isinstance(files, list):
        return out + ["no files list"]
    if not files:
        return out + ["no file is listed (the release cut fills it in: manager/release/music_manifest.py)"]
    if len(files) != 1:
        out.append(f"{len(files)} files are listed: the menu reads one, {NAME}")
    for f in files:
        name = f.get("name") if isinstance(f, dict) else None
        if name != NAME:
            out.append(f"a file is named {name!r}, not {NAME}")
        if not isinstance(f, dict):
            continue
        if f.get("card_path") != CARD_PATH:
            out.append(f"{name}: card_path is not {CARD_PATH}")
        size = f.get("size")
        if not isinstance(size, int) or isinstance(size, bool) or size <= 0:
            out.append(f"{name}: no size")
        if not isinstance(f.get("sha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", f["sha256"]):
            out.append(f"{name}: no sha256 (64 lower-case hex digits)")
    return out


def make(folder, tag, out):
    if not re.fullmatch(r"[A-Za-z0-9._-]+", tag):
        raise SystemExit(f"--tag {tag!r}: letters, digits, '.', '_' and '-' only")
    src = Path(folder) / NAME
    if not src.is_file():
        raise SystemExit(f"{src} is not there: the folder must hold {NAME}")
    entry = '{ "name": "%s", "card_path": "%s", "size": %d, "sha256": "%s" }' % (NAME, CARD_PATH, src.stat().st_size, sha256(src))
    text = '{\n  "version": 1,\n  "base_url": "%s%s/",\n  "files": [\n    %s\n  ]\n}\n' % (REPO, tag, entry)
    bad = problems(text)
    if bad:
        raise SystemExit("; ".join(bad))
    with open(out, "w", encoding="ascii", newline="\n") as f:
        f.write(text)
    print(f"{out}: {NAME}, {src.stat().st_size} B, upload it once as an asset of the release tagged {tag}")
    return 0


def check(manifest, folder):
    text = Path(manifest).read_text(encoding="utf-8")
    bad = problems(text)
    if bad:
        print(f"{manifest}: not pinned: " + "; ".join(bad), file=sys.stderr)
        return 1
    f = json.loads(text)["files"][0]
    if folder is not None:
        src = Path(folder) / NAME
        if not src.is_file():
            print(f"{src} is not there", file=sys.stderr)
            return 1
        if src.stat().st_size != f["size"]:
            print(f"{src} is {src.stat().st_size} B, the manifest pins {f['size']} B", file=sys.stderr)
            return 1
        got = sha256(src)
        if got != f["sha256"]:
            print(f"{src} has SHA-256 {got}, the manifest pins {f['sha256']}", file=sys.stderr)
            return 1
    print(f"{manifest}: {NAME}, {f['size']} B, sha256 {f['sha256']}" + ("" if folder is None else f"; {Path(folder) / NAME} is that file"))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="verb", required=True)
    mk = sub.add_parser("make", help="write the manifest from a folder that holds BGM.MUS")
    mk.add_argument("folder")
    mk.add_argument("--tag", required=True, help="the tag of the release the file is uploaded to, e.g. music-1")
    mk.add_argument("--out", default=str(DEFAULT))
    ck = sub.add_parser("check", help="exit 0 when the manifest is pinned (and the folder's BGM.MUS is the pinned file)")
    ck.add_argument("manifest", nargs="?", default=str(DEFAULT))
    ck.add_argument("folder", nargs="?")
    a = ap.parse_args(argv)
    return make(a.folder, a.tag, a.out) if a.verb == "make" else check(a.manifest, a.folder)


if __name__ == "__main__":
    sys.exit(main())
