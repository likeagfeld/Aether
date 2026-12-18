"""0.2 (large IPs, 2026-11-30): under JHL, does a game's IP leave room for the in-game reset and the cheats?

The JHL hook is staged per boot by the launcher (menu/launcher/igrcheck.c om_igr_place, mirrored here byte for byte):
a window in IP bytes that are zero, or past the IP's end, at IP offset 0xF00 or above and below the eraser's home
OM_IGR_ERASE; the eraser zeroes the window again before the BIOS read, and itself stays, so when the IP reaches the
eraser's home that tail must be zero with no long of the IP's code pointing near it (OM_IGR_NEAR). The hook (at most
HOOK bytes, launcher.ld's ASSERT) always; the stub and guard images (IMG) for the in-game reset; Kai's block and its guard (CHK,
OM_CHK_MAX + OM_CHK_GUARD) for cheats. The menu cannot read a whole IP before the launch, so the fit of each game with
a cheat record is shipped: `python -m omsat.igrfit <image dir>` writes tools/data/cheats/jhl_fit.json (games that are
not "both"), which cheatpak.apply_jhl_fit stamps into CHEATS.PAK's record flags (G_JNOCH, G_JONE, the pair G_JNOIGR).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

IP, ERASE, END, AIP, STUB_END, NEAR = 0x06002000, 0x06009FA0, 0x0600A000, 0xF00, 0xD48, 0x1000   # igr.h
HOOK, IMG, CHK = 0x110, 0x548 + 0x40, 400 + 76        # launcher.ld's hook cap; stub + guard; OM_CHK_MAX + _GUARD
FIT_PATH = Path(__file__).resolve().parents[1] / "data" / "cheats" / "jhl_fit.json"
_SYNC = b"\x00" + b"\xff" * 10 + b"\x00"


def _be32(b: bytes, o: int) -> int:
    return int.from_bytes(b[o:o + 4], "big")


def place(ip: bytes, need: int, avoid: tuple[int, int] = (0, 0)) -> int:
    """om_igr_place: the window's first address for `need` bytes in this IP (0x8000 bytes), 0 = none"""
    need = (need + 3) & ~3
    size = _be32(ip, 0xE0)
    if not need or size < STUB_END or size > 0x8000:
        return 0
    top = ERASE - IP
    if size > top:
        end = size
        while end > 0 and not ip[end - 1]:
            end -= 1
        if end > top:
            return 0
        lo = max(IP + end, ERASE - NEAR)
        for o in range(0x100, min(end, 0x8000 - 3), 2):       # every long with a content byte
            if lo <= (_be32(ip, o) & ~0x20000000) < END:
                return 0
    run = 0
    for o in range(top - 1, AIP - 1, -1):
        a = IP + o
        if (o < size and ip[o]) or avoid[0] <= a < avoid[1]:
            run = 0
        else:
            run += 1
            if run >= need and not o & 3:
                return a
    return 0


def fit(ip: bytes) -> str:
    """"both", "either" (the in-game reset or the cheats, not both: the cheats win when on), "cheats" (the in-game
    reset never fits) or "none" (the cheats never arm under JHL)"""
    if place(ip, HOOK + IMG + CHK):
        return "both"
    igr, ch = place(ip, HOOK + IMG), place(ip, HOOK + CHK)
    return "either" if igr and ch else "cheats" if ch else "none"


_RANK = {"none": 0, "cheats": 1, "either": 2, "both": 3}


def read_ip(path: Path) -> bytes:
    """the first 16 sectors' user data (the launcher's read), from an .iso or a .cue's first track"""
    if path.suffix.lower() == ".cue":
        from .iphdr import _first_track_file
        path = _first_track_file(path)
    with path.open("rb") as fh:
        head = fh.read(2352)
        if head[:12] == _SYNC:
            off = 16 if head[15] == 1 else 24
            fh.seek(0)
            return b"".join(fh.read(2352)[off:off + 2048] for _ in range(16))
        fh.seek(0)
        return fh.read(0x8000).ljust(0x8000, b"\x00")


def scan(root: Path, gamesdb: bytes, keys: set[str]) -> tuple[dict, int]:
    """each image under root whose IP matches a key in `keys` (a cheat record): {key: {name, ip_size, fit}} for those
    that are not "both" (a key's worst disc), and the number of Saturn images read"""
    from .gamesdb import read_gamesdb
    from .match import Matcher
    recs, _, aliases = read_gamesdb(gamesdb)
    m = Matcher([r.key for r in recs], aliases)
    out: dict[str, dict] = {}
    n = 0
    for p in sorted(root.rglob("*")):
        if p.suffix.lower() not in (".cue", ".iso") or not p.is_file():
            continue
        try:
            ip = read_ip(p)
        except OSError:
            continue
        if ip[:16] != b"SEGA SEGASATURN ":
            continue
        n += 1
        key = m.match(ip[0x20:0x2A].decode("ascii", "replace").strip(), ip[0x40:0x50].decode("ascii", "replace")).key
        if not key or key not in keys:
            continue
        f = fit(ip)
        if f != "both" and (key not in out or _RANK[f] < _RANK[out[key]["fit"]]):
            out[key] = {"name": p.stem, "ip_size": f"{_be32(ip, 0xE0):04X}", "fit": f}
    return dict(sorted(out.items())), n


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("root", help="a folder of disc images (.cue / .iso), read only")
    ap.add_argument("--gamesdb", default=str(Path(__file__).resolve().parents[2] / "build" / "db" / "GAMES.DB"))
    ap.add_argument("--out", default=str(FIT_PATH))
    a = ap.parse_args(argv)
    from .cheatpak import read_pak
    from .kaicheats import PAK_PATH
    games, n = scan(Path(a.root), Path(a.gamesdb).read_bytes(), set(read_pak(PAK_PATH.read_bytes())))
    doc = {"version": 1,
           "about": "Under JHL, the games with a cheat record whose IP leaves no room for both the in-game reset and "
                    "the cheats (omsat.igrfit, mirroring menu/launcher/igrcheck.c om_igr_place; measured from each "
                    "disc's IP, a key's worst disc). fit: either = the in-game reset or the cheats, the cheats win "
                    "when on; cheats = the in-game reset never fits; none = the cheats never arm under JHL. "
                    f"Measured over {n} Saturn images. Every other game: both.",
           "games": games}
    Path(a.out).write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{a.out}: {len(games)} games not 'both' of {n} images", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
