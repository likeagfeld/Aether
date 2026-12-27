import io
import struct
from pathlib import Path

import pytest
from PIL import Image

from omsat import artpak, coverpack, fulldisc

SEC = 2048


def _iso(extra=0):
    """a root directory of one sector, as genisoimage lays it out"""
    d = bytearray(SEC * 20)
    like = bytes(18) + b"\x7e\x0c\x18\x05\x0c\x00\x00" + b"\0\0\0" + b"\x01\0\0\x01"
    recs = [fulldisc._record(b"\0", 18, SEC, like), fulldisc._record(b"\1", 18, SEC, like),
            fulldisc._record(b"0.BIN;1", 19, 5, like)]
    recs += [fulldisc._record(b"F%05d.BIN;1" % i, 19, 5, like) for i in range(extra)]
    d[16 * SEC:16 * SEC + 6] = b"\x01CD001"
    d[16 * SEC + 156:16 * SEC + 156 + 34] = fulldisc._record(b"\0", 18, SEC, like)
    b = b"".join(recs)
    d[18 * SEC:18 * SEC + len(b)] = b
    d[19 * SEC:19 * SEC + 5] = b"HELLO"
    return bytes(d)


def _files(iso):
    out, p = {}, 18 * SEC
    while p < 19 * SEC and iso[p]:
        name = iso[p + 33:p + 33 + iso[p + 32]]
        lba, size = struct.unpack_from(">I", iso, p + 6)[0], struct.unpack_from(">I", iso, p + 14)[0]
        assert struct.unpack_from("<I", iso, p + 2)[0] == lba
        out[name] = iso[lba * SEC:lba * SEC + size]
        p += iso[p]
    return out


def test_the_files_are_added_and_nothing_else_moves():
    iso = _iso()
    out = fulldisc.add_files(iso, {"ART.PAK": b"a" * 5000, "GAMES.DB": b"g"})
    f = _files(out)
    assert list(f) == [b"\0", b"\1", b"0.BIN;1", b"ART.PAK;1", b"GAMES.DB;1"]
    assert f[b"0.BIN;1"] == b"HELLO" and f[b"ART.PAK;1"] == b"a" * 5000 and f[b"GAMES.DB;1"] == b"g"
    assert len(out) % SEC == 0 and struct.unpack_from(">I", out, 16 * SEC + 84)[0] == len(out) // SEC
    assert out[19 * SEC:20 * SEC] == iso[19 * SEC:]


def test_a_file_twice_a_full_directory_and_no_image_are_refused():
    with pytest.raises(SystemExit):
        fulldisc.add_files(_iso(), {"0.BIN": b""})
    with pytest.raises(SystemExit):
        fulldisc.add_files(_iso(41), {"ART.PAK": b"", "GAMES.DB": b"", "VRTILES.BIN": b""})
    with pytest.raises(SystemExit):
        fulldisc.add_files(b"x" * SEC * 20, {})


def test_every_game_with_a_cover_in_the_pack_gets_one():
    fix = Path(__file__).resolve().parents[2] / "contract" / "fixtures" / "tiny.games.db"
    b = io.BytesIO()
    Image.new("RGB", (100, 160), (255, 0, 0)).save(b, "PNG")
    e = coverpack.CoverEntry("GS-9001", "libretro", b.getvalue(), "png", 100, 160)
    other = coverpack.CoverEntry("NOT-HERE", "libretro", b.getvalue(), "png", 100, 160)
    pak, n = fulldisc.covers(fix.read_bytes(), coverpack.write_coverpack([e, other], 20260101), 20260101)
    rows = artpak.read_artpak(pak)
    assert n == 1 and [r["key"] for r in rows] == ["GS-9001"]
    assert (rows[0]["hero_w"], rows[0]["hero_h"]) == (128, 200)
