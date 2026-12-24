#!/usr/bin/env python3
# Aether Card Manager, GPL-3.0-or-later.
"""The menu music's pin (manager/VibeMenuCardManager.Core/Music/music-manifest.json) and its pieces.

The music is not in the Card Manager's packages: it is one file, BGM.MUS, and it lies in this repository's main branch
as pieces, music/<music version>/BGM.MUS.001 and so on (GitHub warns about a file over 50 MiB and takes none over
100 MiB). The Card Manager downloads the pieces, checks each, joins them and checks the whole file; the manifest names
the file (size, SHA-256), the music version and every piece (bytes, SHA-256). Every build embeds the manifest, and reads
the one on main before a download: main only has the newest music's pieces.

    python manager/release/music_manifest.py make <folder with BGM.MUS> [--music-version N] [--pieces music]
        cuts the file into <pieces>/<N>/BGM.MUS.001 ... and writes the manifest (default: the Core project's own
        file; --out for another place). Commit the manifest and that folder; remove the folder of the version before
    python manager/release/music_manifest.py check [<manifest>] [<folder with BGM.MUS>] [--pieces music]
        exit 0 when the manifest is pinned (with a folder: when its BGM.MUS is the pinned file; with --pieces: when
        that folder holds exactly the manifest's pieces)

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
MAIN = "https://raw.githubusercontent.com/likeagfeld/Aether/main/music/"
MAX_PIECE = 50 * 1024 * 1024            # GitHub warns about a larger file
PIECE = 40 * 1024 * 1024
ROOT = Path(__file__).resolve().parents[2]
DEFAULT = ROOT / "manager" / "VibeMenuCardManager.Core" / "Music" / "music-manifest.json"
PIECES = ROOT / "music"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for piece in iter(lambda: f.read(1 << 20), b""):
            h.update(piece)
    return h.hexdigest()


def _int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def problems(text):
    """Why this manifest text is not a pinned one (empty: it is)."""
    try:
        m = json.loads(text)
    except ValueError as e:
        return [f"not JSON: {e}"]
    if not isinstance(m, dict):
        return ["not a JSON object"]
    out = []
    if not _int(m.get("version")) or m["version"] != 2:
        out.append("version is not 2")
    music = m.get("music_version")
    if not _int(music) or music < 1:
        out.append("music_version is not a number from 1 up")
    if m.get("base_url") != f"{MAIN}{music}/":
        out.append(f"base_url is not {MAIN}<music_version>/")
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
        if not _int(size) or size <= 0:
            out.append(f"{name}: no size")
        if not isinstance(f.get("sha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", f["sha256"]):
            out.append(f"{name}: no sha256 (64 lower-case hex digits)")
    pieces = m.get("pieces")
    if not isinstance(pieces, list) or not pieces:
        return out + ["no pieces are listed"]
    total = 0
    for i, p in enumerate(pieces, 1):
        want = f"{NAME}.{i:03d}"
        if not isinstance(p, dict) or p.get("piece") != want:
            out.append(f"piece {i} is not named {want}")
            continue
        if not _int(p.get("bytes")) or not 0 < p["bytes"] <= MAX_PIECE:
            out.append(f"{want}: its bytes are not from 1 to {MAX_PIECE}")
        else:
            total += p["bytes"]
        if not isinstance(p.get("piece_sha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", p["piece_sha256"]):
            out.append(f"{want}: no piece_sha256 (64 lower-case hex digits)")
    if not out and files[0]["size"] != total:
        out.append(f"the pieces are {total} B together, not the file's size")
    return out


def make(folder, music, pieces, out, piece=PIECE):
    src = Path(folder) / NAME
    if not src.is_file():
        raise SystemExit(f"{src} is not there: the folder must hold {NAME}")
    if music < 1 or not 0 < piece <= MAX_PIECE:
        raise SystemExit(f"--music-version from 1 up, --piece-size from 1 to {MAX_PIECE}")
    into = Path(pieces) / str(music)
    if into.exists() and any(into.iterdir()):
        raise SystemExit(f"{into} is not empty: a new music gets the next --music-version, never the pieces of another")
    into.mkdir(parents=True, exist_ok=True)
    whole = hashlib.sha256()
    lines = []
    with open(src, "rb") as f:
        while True:
            name = f"{NAME}.{len(lines) + 1:03d}"
            h = hashlib.sha256()
            n = 0
            with open(into / name, "wb") as g:
                while n < piece:
                    b = f.read(min(1 << 20, piece - n))
                    if not b:
                        break
                    g.write(b)
                    h.update(b)
                    whole.update(b)
                    n += len(b)
            if n == 0:
                (into / name).unlink()
                break
            lines.append('    { "piece": "%s", "bytes": %d, "piece_sha256": "%s" }' % (name, n, h.hexdigest()))
    entry = '{ "name": "%s", "card_path": "%s", "size": %d, "sha256": "%s" }' % (NAME, CARD_PATH, src.stat().st_size, whole.hexdigest())
    text = '{\n  "version": 2,\n  "music_version": %d,\n  "base_url": "%s%d/",\n  "files": [\n    %s\n  ],\n  "pieces": [\n%s\n  ]\n}\n' % (
        music, MAIN, music, entry, ",\n".join(lines))
    bad = problems(text)
    if bad:
        raise SystemExit("; ".join(bad))
    with open(out, "w", encoding="ascii", newline="\n") as f:
        f.write(text)
    print(f"{out}: {NAME}, {src.stat().st_size} B, music version {music}, {len(lines)} pieces in {into}: commit both")
    return 0


def check(manifest, folder, pieces):
    text = Path(manifest).read_text(encoding="utf-8")
    bad = problems(text)
    if bad:
        print(f"{manifest}: not pinned: " + "; ".join(bad), file=sys.stderr)
        return 1
    m = json.loads(text)
    f = m["files"][0]
    said = ""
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
        said += f"; {src} is that file"
    if pieces is not None:
        at = Path(pieces) / str(m["music_version"])
        have = sorted(p.name for p in at.iterdir()) if at.is_dir() else []
        if have != [p["piece"] for p in m["pieces"]]:
            print(f"{at} does not hold exactly the manifest's {len(m['pieces'])} pieces (it has {len(have)} files)", file=sys.stderr)
            return 1
        whole = hashlib.sha256()
        for p in m["pieces"]:
            h = hashlib.sha256()
            n = 0
            with open(at / p["piece"], "rb") as g:
                for b in iter(lambda: g.read(1 << 20), b""):
                    h.update(b)
                    whole.update(b)
                    n += len(b)
            if n != p["bytes"] or h.hexdigest() != p["piece_sha256"]:
                print(f"{at / p['piece']} is not the manifest's piece ({n} B, SHA-256 {h.hexdigest()})", file=sys.stderr)
                return 1
        if whole.hexdigest() != f["sha256"]:
            print(f"the pieces in {at}, joined, are not the pinned file", file=sys.stderr)
            return 1
        said += f"; {at} holds its {len(m['pieces'])} pieces"
    print(f"{manifest}: {NAME}, {f['size']} B, sha256 {f['sha256']}, music version {m['music_version']}" + said)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="verb", required=True)
    mk = sub.add_parser("make", help="cut BGM.MUS into pieces and write the manifest")
    mk.add_argument("folder")
    mk.add_argument("--music-version", type=int, default=1, help="1 for the first music, one more for every new one")
    mk.add_argument("--pieces", default=str(PIECES), help="the folder the pieces go under (the repository's music/)")
    mk.add_argument("--piece-size", type=int, default=PIECE)
    mk.add_argument("--out", default=str(DEFAULT))
    ck = sub.add_parser("check", help="exit 0 when the manifest is pinned (and the folder's BGM.MUS, the pieces, are its)")
    ck.add_argument("manifest", nargs="?", default=str(DEFAULT))
    ck.add_argument("folder", nargs="?")
    ck.add_argument("--pieces", help="a folder that must hold the manifest's pieces under <music version>/")
    a = ap.parse_args(argv)
    return make(a.folder, a.music_version, a.pieces, a.out, a.piece_size) if a.verb == "make" else check(a.manifest, a.folder, a.pieces)


if __name__ == "__main__":
    sys.exit(main())
