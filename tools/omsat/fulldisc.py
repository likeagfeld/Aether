"""Aether's full disc, for a console with no Satiator (MiSTer, an emulator): the menu's autoboot.iso with the game database,
the folder pictures and, from a cover pack on this computer, every game's cover. The covers are the player's own Card
Manager's (covers/COVERS.PAK); a disc made with them is for that player, not for handing out.
From tools/: python -m omsat.fulldisc autoboot.iso GAMES.DB OUT.iso [--covers COVERS.PAK]"""
from __future__ import annotations

import argparse
import io
import struct
from pathlib import Path

from . import artpak, binfmt as bf, coverpack, discdb
from .gamesdb import read_gamesdb

SEC = 2048
VRTILES = Path(__file__).resolve().parents[2] / "menu" / "app" / "assets" / "VRTILES.BIN"
MAX_SECTORS = 333_000    # a 74-minute disc


def _both(v: int) -> bytes:
    return struct.pack("<I", v) + struct.pack(">I", v)


def _record(name: bytes, lba: int, size: int, like: bytes) -> bytes:
    n = 33 + len(name) + (len(name) + 1) % 2
    return (bytes([n, 0]) + _both(lba) + _both(size) + like[18:25] + b"\0\0\0" + like[28:32]
            + bytes([len(name)]) + name).ljust(n, b"\0")


def add_files(iso: bytes, files: dict[str, bytes]) -> bytes:
    """The files go behind the image, their names into its root directory's own sectors."""
    if len(iso) % SEC or iso[16 * SEC:16 * SEC + 6] != b"\x01CD001":
        raise SystemExit("fulldisc: not a disc image of 2,048-byte sectors")
    out = bytearray(iso)
    pvd = 16 * SEC
    root, size = struct.unpack_from(">I", out, pvd + 156 + 6)[0], struct.unpack_from(">I", out, pvd + 156 + 14)[0]
    recs, p = [], root * SEC
    while p < root * SEC + size:
        n = out[p]
        if not n:
            p = (p // SEC + 1) * SEC
            continue
        recs.append(bytes(out[p:p + n]))
        p += n
    names = {r[33:33 + r[32]] for r in recs}
    for name, data in files.items():
        key = name.encode("ascii") + b";1"
        if key in names or name.encode("ascii") in names:
            raise SystemExit(f"fulldisc: {name} is on the disc already")
        recs.append(_record(key if any(b";" in x for x in names) else name.encode("ascii"), len(out) // SEC, len(data), recs[-1]))
        out += data + b"\0" * (-len(data) % SEC)
    recs[2:] = sorted(recs[2:], key=lambda r: r[33:33 + r[32]])
    room, at = bytearray(), 0
    for r in recs:
        if len(room) % SEC + len(r) > SEC:
            room += b"\0" * (-len(room) % SEC)
        room += r
    if len(room) > size:
        raise SystemExit("fulldisc: no room for the names in the root directory")
    out[root * SEC:root * SEC + size] = room.ljust(size, b"\0")
    if len(out) // SEC > MAX_SECTORS:
        raise SystemExit(f"fulldisc: {len(out) // SEC} sectors do not fit on a CD")
    out[pvd + 80:pvd + 88] = _both(len(out) // SEC)
    return bytes(out)


def covers(gamesdb: bytes, pack: bytes, build_date: int) -> tuple[bytes, int]:
    """ART.PAK with a cover for every game of the database the pack has one for."""
    from PIL import Image
    index = coverpack.read_coverpack(pack)
    ents = []
    for r in read_gamesdb(gamesdb)[0]:
        have = {e["source"] for e in index["codes"].get(r.key, [])}
        src = next((s for s in coverpack.SOURCES if s in have), None)
        if src is None:
            continue
        img = Image.open(io.BytesIO(coverpack.read_cover(pack, index, r.key, src)))
        ents.append(artpak.ArtEntry(r.key, 0, img, img, None, 0))
    return artpak.write_artpak(ents, build_date), len(ents)


def build(iso: bytes, gamesdb: bytes, pack: bytes | None = None) -> bytes:
    files = {"GAMES.DB": discdb.for_disc(gamesdb), "VRTILES.BIN": VRTILES.read_bytes()}
    if pack is not None:
        files["ART.PAK"], n = covers(gamesdb, pack, bf.validate_common(gamesdb, bf.MAGIC_GDB, (1, 2)).build_date)
        print(f"fulldisc: {n} covers, {len(files['ART.PAK'])} bytes")
    return add_files(iso, files)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("iso", type=Path)
    ap.add_argument("gamesdb", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--covers", type=Path)
    a = ap.parse_args()
    a.out.write_bytes(build(a.iso.read_bytes(), a.gamesdb.read_bytes(), a.covers.read_bytes() if a.covers else None))
    print(a.out, a.out.stat().st_size)
