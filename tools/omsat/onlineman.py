"""ONLINE.MAN: the card's manifest of its switchboard discs, for R11's lab mode (switchboard #20, the S0 gate): the
disc forwards it whole, and the lab checks each disc's Track 01 md5 against the pinned games.json.

    python -m omsat online-man CARD        write it again (python -m omsat.onlineman CARD [--dry-run] [--rehash])

Where: /aether/ONLINE.MAN on an Aether card (its discs: AetherOnlineGames/, as ONLINE.IDX lists them); on a card with
no /aether (a switchboard-front card, discs in /online/<DISC>/ as switchboard's docs say) /ONLINE.MAN at the root,
written only here (the Card Manager writes Aether cards only). online_idx writes it with ONLINE.IDX, sbdiscs make after
making discs. Replaced whole. The Card Manager's Core/Card/OnlineManifest.cs writes the same bytes
(contract/fixtures/online_man.json holds both to that).

One JSON object, compact (no spaces, no newline), printable-ASCII paths, at most MAX bytes:
    {"format":1,"front":..,"aether_build":..,"switchboard_commit":..,"games_json_schema":..,"written":..,"discs":[..]}
    front               "aether" or "switchboard", the front the discs were built with (below)
    aether_build        <version>-<commit> from the card's /autoboot.iso build string ("Aether 0.3 007dafb 2026-11-30"
                        gives 0.3-007dafb; a build without a commit, 0.3-dev); a card without one, this checkout's
    switchboard_commit  the commit the pinned games.json says its discs were built from (its "switchboard" "commit",
                        what lab mode's gate compares it with); the pin (sbvendor.short) when it names none.
                        games_json_schema: the pinned games.json's schema
    written             UTC, yyyy-mm-ddThh:mm:ssZ
    discs               each {"disc","match_id","track01","track01_md5"}, sorted by disc (then track01 path): every
                        disc read_disc reads whose match id the pinned games.json lists (SBLINK included; SBLOBBY has
                        none); card paths from the root ("/AetherOnlineGames/..."); track01_md5 is the md5 of the file
                        on the card now, never games.json's. A disc whose match id is not at the pin is left out.

front: each disc's Track 01 md5 is looked up with sbmanifest.front_of. Discs it does not know (a Track 01 neither front
made at the pin) go in with their real md5 and do not vote, nor does a disc both fronts make alike (games.json gives it
the same md5 twice: SBLINK; a card of only such discs says "switchboard"); every known disc must say the same front, else nothing is
written. No known disc at all is refused too (any front would be a guess).

Refused (ManifestError, nothing written): fronts that disagree or none known, a path that is not printable ASCII, or a
file over MAX bytes (the disc sends only that much, else status 13). A refusal, or a card with no such discs, removes an
older ONLINE.MAN, so the lab never checks md5s of discs no longer there (it then says the manifest is missing), unless
that ONLINE.MAN still describes the card exactly: its discs are every switchboard disc on the card (any match id), by
Track 01 path and md5. That is a card whose discs did not change, written by a writer at another pin (2026-12-10); the
lab's gate still compares its switchboard_commit and md5s with the lab's own pin.
write() leaves an ONLINE.MAN that differs only in "written" as it is (online-man always writes it).

ONLINE.MD5, beside it (/aether/ONLINE.MD5, or /ONLINE.MD5 at the root): the md5s already read, so a save reads only the
Track 01s that are new or changed, not the card's whole ~1 GB again. ASCII; the Card Manager's OnlineManifest.Md5Cache
reads and writes the same bytes (contract/fixtures/online_man.json "md5_cache"):
    ONLINE.MD5 1
    <md5> <size> <mtime> <track01 card path>        a line each, "\n" ends, sorted by path (ordinal)
mtime: the file's modified time in ns since 1970-01-01 UTC, in whole 100 ns (what both stat calls give alike). A Track
01 whose path, size and mtime are the cache's takes the cache's md5; any other is read whole. The file then holds the
Track 01s this run looked at (a removed disc drops out), written only when it changed (also on a refusal: the md5s are
still right), removed with no discs. One that does not parse counts as empty. --rehash reads every Track 01 again.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import sbmanifest, sbvendor

ROOT = Path(__file__).resolve().parents[2]
NAME = "ONLINE.MAN"
CACHE_NAME = "ONLINE.MD5"
CACHE_HEAD = "ONLINE.MD5 1"
MAX = 4096
FORMAT = 1
AETHER_FOLDER = "AetherOnlineGames"     # online_idx.FOLDER
SB_FOLDER = "online"                    # switchboard's card layout: /online/<DISC>/<DISC>.cue
ISO_WINDOW = 4 << 20                    # ReleaseAssembler.BuildOf reads the first 4 MB
_WORD = r"(?:Aether|VibeMenu)"          # CardPaths.BuildWord
BUILD_RE = re.compile(_WORD + r" ([0-9]+\.[0-9]+[0-9A-Za-z.]*) ([0-9a-f]{7,40})[^\x00\s]*(?: [0-9]{4}-[0-9]{2}-[0-9]{2})?")
DEV_RE = re.compile(_WORD + r" ([0-9]+\.[0-9]+[0-9A-Za-z.]*) dev(?![0-9A-Za-z])")   # AetherBuild.DevRe


class ManifestError(Exception):
    pass


def _reader():
    import importlib.util
    spec = importlib.util.spec_from_file_location("sbhelper", ROOT / "online" / "switchboard" / "helper" / "sbhelper.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def build_of_iso(iso: Path) -> str | None:
    """'<version>-<commit>' (or '<version>-dev') from an autoboot.iso's build string, as the Card Manager reads it."""
    try:
        with open(iso, "rb") as f:
            text = f.read(ISO_WINDOW).decode("latin-1")
    except OSError:
        return None
    m = BUILD_RE.search(text)
    if m:
        return "%s-%s" % (m.group(1), m.group(2))
    m = DEV_RE.search(text)
    return "%s-dev" % m.group(1) if m else None


def own_build() -> str:
    """This checkout's: menu/src/version.h's version and git's short commit (or dev)."""
    try:
        m = re.search(r'#define\s+VIBEMENU_VERSION\s+"([^"]*)"', (ROOT / "menu" / "src" / "version.h").read_text(encoding="utf-8"))
        ver = m.group(1) if m else "0"
    except OSError:
        ver = "0"
    try:
        r = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short=7", "HEAD"], capture_output=True, text=True)
        sha = r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else "dev"
    except OSError:
        sha = "dev"
    return "%s-%s" % (ver, sha)


def aether_build(card: Path) -> str:
    return build_of_iso(Path(card) / "autoboot.iso") or own_build()


def _md5(p: Path) -> str:
    h = hashlib.md5()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


_CACHE_LINE = re.compile(r"([0-9a-f]{32}) (0|[1-9][0-9]*) (-?[0-9]+) (/[ -~]*)")


class Md5Cache:
    """ONLINE.MD5: card path -> (size, mtime, md5). old: as read; new: what this run looked at; reads: card paths read
    whole."""

    def __init__(self, old: dict | None = None):
        self.old = dict(old or {})
        self.new: dict[str, tuple[int, int, str]] = {}
        self.reads: list[str] = []

    @staticmethod
    def parse(data: bytes) -> dict:
        try:
            lines = data.decode("ascii").split("\n")
        except UnicodeDecodeError:
            return {}
        if lines[0] != CACHE_HEAD:
            return {}
        out = {}
        for line in lines[1:]:
            m = _CACHE_LINE.fullmatch(line)
            if m:
                out[m.group(4)] = (int(m.group(2)), int(m.group(3)), m.group(1))
        return out

    @classmethod
    def load(cls, path: Path) -> "Md5Cache":
        return cls(cls.parse(_read(Path(path)) or b""))

    def md5(self, card_path: str, p: Path) -> str:
        st = os.stat(p)
        size, mtime = st.st_size, st.st_mtime_ns // 100 * 100
        e = self.old.get(card_path)
        if e is not None and e[0] == size and e[1] == mtime:
            md5 = e[2]
        else:
            md5 = _md5(p)
            self.reads.append(card_path)
        self.new[card_path] = (size, mtime, md5)
        return md5

    def data(self) -> bytes | None:
        """The file's bytes; None when it holds nothing."""
        if not self.new:
            return None
        return "".join([CACHE_HEAD + "\n"] + ["%s %d %d %s\n" % (v[2], v[0], v[1], k)
                                               for k, v in sorted(self.new.items())]).encode("ascii")


def _child(card: Path, name: str) -> Path | None:
    try:
        return next((p for p in card.iterdir() if p.is_dir() and p.name.lower() == name.lower()), None)
    except OSError:
        return None


def is_aether(card: Path) -> bool:
    return (Path(card) / "aether").is_dir()


def path_of(card: Path) -> Path:
    """/aether/ONLINE.MAN on an Aether card, else /ONLINE.MAN at the root."""
    card = Path(card)
    return card / "aether" / NAME if is_aether(card) else card / NAME


def cache_path_of(card: Path) -> Path:
    """ONLINE.MD5, beside ONLINE.MAN."""
    return path_of(card).with_name(CACHE_NAME)


def _card_path(card: Path, p: Path) -> str:
    s = "/" + Path(os.path.relpath(p, card)).as_posix()
    if not all(" " <= c <= "~" for c in s):
        raise ManifestError("%s: not a printable-ASCII path (ONLINE.MAN holds ASCII paths): rename it" % s)
    return s


def cues(folder: Path) -> list[Path]:
    """The .cue files below folder, sorted, leaving out hidden folders: a folder whose name starts with "." and all
    below it (card swaps' backups, "/AetherOnlineGames/.Saturn Bomberman (USA).bak-20261203": 2026-12-10). ONLINE.IDX
    (online_idx.entries) and ONLINE.MAN list the same discs."""
    return [c for c in sorted(Path(folder).rglob("*.cue"))
            if not any(part.startswith(".") for part in c.relative_to(folder).parts[:-1])]


def discs(card: Path, manifest: dict, log=None, cache: Md5Cache | None = None) -> list[dict]:
    """The card's switchboard discs with front (None: not known), sorted as written. cache: the md5s of unchanged Track
    01s (none: every one is read)."""
    card = Path(card)
    cache = Md5Cache() if cache is None else cache
    folder = _child(card, AETHER_FOLDER if is_aether(card) else SB_FOLDER)
    if folder is None:
        return []
    sb = _reader()
    by_id = {}
    for d in manifest.get("discs", []):
        if isinstance(d.get("match_id"), str):
            by_id.setdefault(d["match_id"].upper(), d)
    out = []
    for cue in cues(folder):
        got = sb.read_disc(str(cue))
        if not got:
            continue
        mid = "%08X" % got[0]
        e = by_id.get(mid)
        if e is None:
            if log:
                log("%s: match id %s is not in switchboard's games.json at %s, left out of %s" % (
                    _card_path(card, cue), mid, sbvendor.short(), NAME))
            continue
        t1 = sb._cue_track1(str(cue))
        if not t1 or not os.path.isfile(t1):
            continue
        tp = _card_path(card, Path(t1))         # refused before anything is cached
        md5 = cache.md5(tp, Path(t1))
        front = sbmanifest.front_of(e, md5)
        same = front is not None and (e.get("track01_md5") or "").lower() == (e.get("track01_md5_aether") or "").lower()
        out.append({"disc": e["disc"], "match_id": mid, "track01": tp, "track01_md5": md5,
                    "_front": None if same else front, "_either": same})
    # by disc, then Track 01 path (component by component, case-folded: OnlineIndex.ComparePaths)
    out.sort(key=lambda d: (d["disc"], [c.lower() for c in d["track01"].split("/")]))
    return out


def built_from(manifest: dict) -> str | None:
    """The commit games.json says its discs were built from (its own commit is the one after: it cannot name itself)."""
    sb = manifest.get("switchboard")
    c = sb.get("commit") if isinstance(sb, dict) else None
    return c if isinstance(c, str) and re.fullmatch(r"[0-9a-f]{7,40}", c) else None


def front_of(found: list[dict]) -> str:
    known = {d["_front"] for d in found if d["_front"]}
    if len(known) > 1:
        sw = ", ".join(d["disc"] for d in found if d["_front"] == "switchboard")
        ae = ", ".join(d["disc"] for d in found if d["_front"] == "aether")
        raise ManifestError("the discs were built with different fronts (switchboard: %s; aether: %s): make them again "
                            "with one" % (sw, ae))
    if not known and any(d.get("_either") for d in found):
        return "switchboard"        # only discs both fronts make alike (SBLINK): either front's md5 is theirs
    if not known:
        raise ManifestError("no disc's Track 01 is one switchboard's games.json at %s lists (%s): make them again at the "
                            "pin" % (sbvendor.short(), ", ".join(d["disc"] for d in found)))
    return known.pop()


def build(card: Path, now: datetime | None = None, manifest: dict | None = None, aether: str | None = None,
          commit: str | None = None, log=None, cache: Md5Cache | None = None) -> bytes | None:
    """The file's bytes; None when the card has no switchboard discs. ManifestError when refused. cache: as discs."""
    if manifest is None:
        manifest = sbmanifest.taken(json.loads(sbmanifest.KEPT.read_text(encoding="utf-8")))
    found = discs(card, manifest, log, cache)
    if not found:
        return None
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    doc = {
        "format": FORMAT,
        "front": front_of(found),
        "aether_build": aether or aether_build(card),
        "switchboard_commit": commit or built_from(manifest) or sbvendor.short(),
        "games_json_schema": manifest["schema"],
        "written": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "discs": [{k: d[k] for k in ("disc", "match_id", "track01", "track01_md5")} for d in found],
    }
    data = json.dumps(doc, separators=(",", ":")).encode("ascii")
    if len(data) > MAX:
        raise ManifestError("%s would be %d bytes, over the %d the disc reads (%d discs): not written" % (
            NAME, len(data), MAX, len(found)))
    return data


def describes(card: Path, old: bytes | None, cache: Md5Cache) -> bool:
    """old (an ONLINE.MAN's bytes) lists exactly the card's switchboard discs now: every disc read_disc reads, whatever
    its match id, by Track 01 path and md5 (cache: as discs). False for a file that does not parse."""
    try:
        listed = {(d["track01"], d["track01_md5"].lower()) for d in json.loads(old)["discs"]}
    except (TypeError, ValueError, KeyError, AttributeError):
        return False
    card = Path(card)
    folder = _child(card, AETHER_FOLDER if is_aether(card) else SB_FOLDER)
    if folder is None:
        return False
    sb = _reader()
    now = set()
    try:
        for cue in cues(folder):
            if not sb.read_disc(str(cue)):
                continue
            t1 = sb._cue_track1(str(cue))
            if not t1 or not os.path.isfile(t1):
                continue
            tp = _card_path(card, Path(t1))
            now.add((tp, cache.md5(tp, Path(t1))))
    except ManifestError:
        return False
    return bool(listed) and listed == now


def _replace(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".omsat-new")
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


_WRITTEN = re.compile(rb'"written":"[^"]*"')


def same(old: bytes | None, new: bytes) -> bool:
    """new is old but for its written time."""
    m = _WRITTEN.search(old) if old else None
    return m is not None and _WRITTEN.sub(lambda _: m.group(0), new, count=1) == old


def _read(p: Path) -> bytes | None:
    try:
        return p.read_bytes()
    except OSError:
        return None


def save_cache(card: Path, cache: Md5Cache) -> None:
    """Writes ONLINE.MD5 when it changed; removes it when it holds nothing."""
    p = cache_path_of(card)
    data = cache.data()
    if data is None:
        if p.is_file():
            p.unlink()
    elif _read(p) != data:
        _replace(p, data)


def write(card: Path, now: datetime | None = None, manifest: dict | None = None, log=None, force: bool = False,
          rehash: bool = False) -> bytes | None:
    """Writes (or, with no discs, removes) the card's ONLINE.MAN, and its ONLINE.MD5; a refusal removes an older
    ONLINE.MAN (one that still describes the card is kept), then raises. An ONLINE.MAN that differs only in its written time is left as it is, unless force. rehash:
    ONLINE.MD5 is not read (every Track 01 is read again)."""
    out = path_of(card)
    cache = Md5Cache() if rehash else Md5Cache.load(cache_path_of(card))
    try:
        data = build(card, now, manifest, log=log, cache=cache)
    except ManifestError:
        keep = describes(card, _read(out), cache)
        save_cache(card, cache)
        if out.is_file() and not keep:
            out.unlink()
        raise
    save_cache(card, cache)
    if data is None:
        if out.is_file():
            out.unlink()
        return None
    if force or not same(_read(out), data):
        _replace(out, data)
    elif log:
        log("%s is as it was (the same discs): not written again" % out)
    return data


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m omsat online-man", description=__doc__.split("\n\n")[0])
    ap.add_argument("card", type=Path)
    ap.add_argument("--dry-run", action="store_true", help="print it, write nothing")
    ap.add_argument("--rehash", action="store_true", help="read every Track 01 again, not the md5s kept in " + CACHE_NAME)
    a = ap.parse_args(argv)
    if not a.card.is_dir():
        print("error: %s: not a folder" % a.card, file=sys.stderr)
        return 1
    note = lambda s: print("note: " + s)
    try:
        if a.dry_run:
            data = build(a.card, log=note, cache=Md5Cache() if a.rehash else Md5Cache.load(cache_path_of(a.card)))
        else:
            data = write(a.card, log=note, force=True, rehash=a.rehash)
    except (ManifestError, sbmanifest.SchemaError) as e:
        print("error: %s not written: %s" % (NAME, e), file=sys.stderr)
        return 1
    if data is None:
        print("no switchboard discs: no %s" % NAME)
    else:
        print(data.decode("ascii"))
        if not a.dry_run:
            print("wrote %s (%d B)" % (path_of(a.card), len(data)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
