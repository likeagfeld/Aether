"""omsat.mkpatches: the BPS patches of the Aether Online games list."""
import hashlib
import json
import os
import random
import struct
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from omsat import mkpatches as M  # noqa: E402

SEC, USER = M.SECTOR, M.USER


def disc(n, seed):
    r = random.Random(seed)
    return b"".join(M.mode1_sector(k, r.randbytes(USER)) for k in range(n))


def users(d):
    return [d[k * SEC + 16:k * SEC + 16 + USER] for k in range(len(d) // SEC)]


def relocated(src, frm, to):
    """The source's sector frm as it is when a file moves to lba to (new header, EDC, ECC)."""
    return M.mode1_sector(to, users(src)[frm])


def round_trip(src, tgt):
    p = M.encode(src, tgt)
    assert M.apply(src, p) == tgt
    assert M.encode(src, tgt) == p                       # deterministic
    h = M.header(p)
    assert (h["source_size"], h["target_size"], h["source_crc"], h["target_crc"]) == \
        (len(src), len(tgt), M.crc32(src), M.crc32(tgt))
    return p


def test_numbers_are_beat_varints():
    for x, b in ((0, b"\x80"), (1, b"\x81"), (127, b"\xff"), (128, b"\x00\x80"), (16511, b"\x7f\xff"), (16512, b"\x00\x00\x80")):
        assert M._num(x) == b
        assert M._read_num(b, 0, len(b)) == (x, len(b))


def test_round_trip_unchanged_and_empty():
    src = disc(20, 1)
    assert len(round_trip(src, src)) < 32               # one SourceRead
    round_trip(src, b"")
    round_trip(b"", src[:SEC * 3])


def test_round_trip_a_built_disc():
    """What the builds do: files moved (new header/ECC), sectors patched in place, a front end over a file, zero
    sectors, new sectors past the retail end, a target that is not whole sectors."""
    src = disc(64, 2)
    s = list(src[k * SEC:(k + 1) * SEC] for k in range(64))
    t = list(s)
    for k in range(10, 20):                              # a file moved up by 30 sectors
        t[k + 30] = relocated(src, k, k + 30)
    u = bytearray(users(src)[5])
    u[100:104] = b"\x06\x0f\xc1\x00"                     # a word patched in place
    t[5] = M.mode1_sector(5, bytes(u))
    t[7] = M.mode1_sector(7, bytes(USER))                # zeroed user data
    t[8] = bytes(SEC)                                    # an all-zero sector
    r = random.Random(3)
    t += [M.mode1_sector(64 + k, r.randbytes(USER)) for k in range(4)]      # new sectors
    t += [bytes(SEC)] * 3
    tgt = b"".join(t) + b"\x01\x02\x03"
    p = round_trip(src, tgt)
    assert len(p) < 4 * SEC + 10 * 320 + 2400           # moved sectors cost their header, EDC and ECC only
    round_trip(tgt, src)                                 # and back: a shorter target


def test_target_copy_repeats_what_it_writes():
    """TargetCopy reads what it has just written (Bps.cs copies a byte at a time): a run of a 3-byte pattern."""
    src = b"\x00" * 4
    tgt = b"abc" * 5
    body = b"BPS1" + M._num(4) + M._num(15) + M._num(0)
    body += M._num(((3 - 1) << 2) | 1) + b"abc" + M._num(((12 - 1) << 2) | 3) + M._num(0)
    body += struct.pack("<II", M.crc32(src), M.crc32(tgt))
    p = body + struct.pack("<I", M.crc32(body))
    assert M.apply(src, p) == tgt


def test_apply_refuses_what_bps_cs_refuses():
    src = disc(4, 4)
    tgt = src[:SEC] + relocated(src, 0, 3) + src[2 * SEC:]
    p = M.encode(src, tgt)
    with pytest.raises(M.PatchError, match="CRC32 is"):
        M.apply(src[:-1] + b"\x00", p)
    with pytest.raises(M.PatchError, match="the source is"):
        M.apply(src[:-1], p)
    bad = bytearray(p)
    bad[10] ^= 1
    with pytest.raises(M.PatchError, match="damaged|CRC32"):
        M.apply(src, bytes(bad))
    with pytest.raises(M.PatchError, match="not a BPS"):
        M.header(b"UPS1" + p[4:])


def test_mode1_sectors_match_r11s_mkcue():
    cases = ((0, bytes(USER), "f1763c7f872304e73caf73a881c34988"),
             (16, bytes(range(256)) * 8, "f2340b3f777df8908075c61c66933b58"),
             (262365, bytes((i * 7 + 3) & 255 for i in range(USER)), "04c52f8c6ee1deea0db5e89355d397ee"))
    for lba, u, md5 in cases:
        assert hashlib.md5(M.mode1_sector(lba, u)).hexdigest() == md5


def test_tracks_cut_a_single_file_image_where_redump_does(tmp_path):
    t1, t2, t3 = b"\x01" * SEC * 3, b"\x00" * SEC * 2 + b"\x02" * SEC * 2, b"\x00" * SEC + b"\x03" * SEC
    (tmp_path / "one.bin").write_bytes(t1 + t2 + t3)
    (tmp_path / "one.cue").write_text('FILE "one.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n'
                                      '  TRACK 02 AUDIO\n    INDEX 00 00:00:03\n    INDEX 01 00:00:05\n'
                                      '  TRACK 03 AUDIO\n    INDEX 00 00:00:07\n    INDEX 01 00:00:08\n')
    for n, b in (("a", t1), ("b", t2), ("c", t3)):
        (tmp_path / (n + ".bin")).write_bytes(b)
    (tmp_path / "split.cue").write_text('FILE "a.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n'
                                        'FILE "b.bin" BINARY\n  TRACK 02 AUDIO\n    INDEX 00 00:00:00\n    INDEX 01 00:00:02\n'
                                        'FILE "c.bin" BINARY\n  TRACK 03 AUDIO\n    INDEX 00 00:00:00\n    INDEX 01 00:00:01\n')
    one, split = M.tracks(tmp_path / "one.cue"), M.tracks(tmp_path / "split.cue")
    assert [(t["no"], t["mode"]) for t in one] == [(1, "MODE1/2352"), (2, "AUDIO"), (3, "AUDIO")]
    assert [M.read_track(t) for t in one] == [M.read_track(t) for t in split] == [t1, t2, t3]
    assert [M.track_crc(t) for t in one] == [M.crc32(b) for b in (t1, t2, t3)]


def iso(files, extra):
    def rec(name, lba, size, d=False):
        n = 33 + len(name) + (len(name) + 1) % 2
        r = bytearray(n)
        r[0] = n
        r[2:10] = struct.pack("<I", lba) + struct.pack(">I", lba)
        r[10:18] = struct.pack("<I", size) + struct.pack(">I", size)
        r[25] = 2 if d else 0
        r[32] = len(name)
        r[33:33 + len(name)] = name
        return bytes(r)
    root = rec(b"\x00", 19, USER, True) + rec(b"\x01", 19, USER, True) + rec(b"GAME.BIN;1", 22, USER) + rec(b"XBAND", 20, USER, True)
    xb = rec(b"\x00", 20, USER, True) + rec(b"\x01", 19, USER, True) + rec(b"XBAND.BIN;1", 23, USER) + rec(b"XBAND.DAT;1", 21, USER)
    pvd = bytearray(USER)
    pvd[0], pvd[1:6] = 1, b"CD001"
    pvd[132:136] = struct.pack("<I", 10)
    pvd[140:144] = struct.pack("<I", 18)
    pvd[156:156 + 34] = rec(b"\x00", 19, USER, True)
    term = bytearray(USER)
    term[0], term[1:6] = 255, b"CD001"
    user = [bytes(USER)] * 16 + [bytes(pvd), bytes(term), b"\x01\x00" + bytes(USER - 2),
                                 root.ljust(USER, b"\x00"), xb.ljust(USER, b"\x00"),
                                 files["XBAND.DAT"], files["GAME.BIN"], files["XBAND.BIN"]] + extra
    return b"".join(M.mode1_sector(k, u) for k, u in enumerate(user))


def test_the_xband_interface_is_found_and_scrubbed():
    game, xos, front, ui = b"G" * USER, b"X" * USER, b"F" * USER, b"U" * USER
    retail = iso({"XBAND.DAT": bytes(USER), "XBAND.BIN": bytes(USER), "GAME.BIN": game}, [])
    built = iso({"XBAND.DAT": ui, "XBAND.BIN": front, "GAME.BIN": game}, [xos, bytes(USER)])
    files, used = M.iso_extents(built)
    assert files == {"GAME.BIN": (22, USER), "XBAND/XBAND.BIN": (23, USER), "XBAND/XBAND.DAT": (21, USER)}
    assert {16, 17, 18, 19, 20, 21, 22, 23} <= used and 24 not in used
    assert M.interface_added(retail, built) == {"XBAND/XBAND.DAT": 1, "(no file)": 1}
    clean, done = M.scrub(retail, built)
    assert done == {"XBAND/XBAND.DAT": 1, "(no file)": 1}
    assert M.interface_added(retail, clean) == {}
    assert M._user(clean, 21) == M._user(clean, 24) == bytes(USER)
    assert M._user(clean, 23) == front and M._user(clean, 22) == game          # the front end and the game stay
    assert clean[21 * SEC:22 * SEC] == M.mode1_sector(21, bytes(USER))          # fresh EDC/ECC
    # an interface file the retail disc already has (Saturn Bomberman's own XBAND/) is not the patch's
    assert M.interface_added(built, built) == {}


def test_a_sector_another_file_names_is_not_interface():
    """mkbomb.py moves the library and hook into XBAND/THEME00/XBANDSET.BMP's extent: scrubbing that would break it."""
    t = bytearray(iso({"XBAND.DAT": b"U" * USER, "XBAND.BIN": b"F" * USER, "GAME.BIN": b"G" * USER}, []))
    sec = bytearray(M._user(t, 20))                  # XBAND/XBAND.BIN's record now points at XBAND.DAT's extent
    at = sec.index(b"XBAND.BIN;1") - 33
    sec[at + 2:at + 10] = struct.pack("<I", 21) + struct.pack(">I", 21)
    t[20 * SEC:21 * SEC] = M.mode1_sector(20, bytes(sec))
    assert 21 not in M.interface_sectors(bytes(t))


def test_only_the_old_xband_os_tail_is_unused_interface():
    t = bytearray(iso({"XBAND.DAT": b"U" * USER, "XBAND.BIN": b"F" * USER, "GAME.BIN": b"G" * USER},
                      [b"X" * USER, b"Y" * USER]))
    pvd = bytearray(M._user(t, 16))
    pvd[140:144] = bytes(4)                          # no path table: sector 18 is used by nothing
    t[16 * SEC:17 * SEC] = M.mode1_sector(16, bytes(pvd))
    t[18 * SEC:19 * SEC] = M.mode1_sector(18, b"\x01CD001" + bytes(USER - 6))
    files, used = M.iso_extents(bytes(t))
    assert 18 not in used and 24 not in used and 25 not in used
    sec = M.interface_sectors(bytes(t))
    assert sec.get(24) == sec.get(25) == "(no file)" and 18 not in sec


def test_the_lists_patches_are_the_files_beside_it():
    doc = M.load_json(M.JSON)
    assert M.check(doc, M.PATCHES) == []
    for g in doc["games"]:
        for p in g.get("patches", []):
            assert p["file"] == g["folder"] + " (Track 01).bin"
            assert p["url"] == "patches/" + M.slug(g["title"]) + ".bps"


def test_check_names_a_patch_that_is_not_what_the_list_says(tmp_path):
    src, tgt = disc(3, 5), disc(4, 6)
    p = M.encode(src, tgt)
    game = {"title": "X GAME", "folder": "X Game (USA)"}
    entry = M.patch_entry(game, p, src, tgt)
    (tmp_path / "x-game.bps").write_bytes(p)
    doc = M.stamp({"games": [dict(game, patches=[entry])]}, "29591a0")
    assert M.check(doc, tmp_path) == []
    entry["target"]["crc32"] = "00000000"
    assert len(M.check(doc, tmp_path)) == 1
    (tmp_path / "x-game.bps").unlink()
    assert "missing" in M.check(doc, tmp_path)[0]


GAMESDB = Path(__file__).resolve().parents[2] / "build" / "db" / "GAMES.DB"     # the builder's output (package.ps1)


@pytest.mark.skipif(not GAMESDB.is_file(), reason="build/db/GAMES.DB not built on this machine")
def test_every_base_is_a_gamesdb_game():
    from omsat.gamesdb import read_gamesdb
    from omsat.match import Matcher
    recs, _, aliases = read_gamesdb(GAMESDB.read_bytes())
    by = {r.key: r for r in recs}
    m = Matcher(by.keys(), aliases)
    for g in M.load_json(M.JSON)["games"]:
        assert g["base"], g["title"]
        for b in g["base"]:
            r = m.match(b["product"], b["region"])
            assert r.key in by and by[r.key].title_en, (g["title"], b["product"], r)


def test_the_json_keeps_its_format():
    text = M.JSON.read_text(encoding="utf-8")
    assert json.dumps(json.loads(text), indent=2) + "\n" == text


@pytest.mark.skipif(not (os.environ.get("MKPATCHES_BASE") and os.environ.get("MKPATCHES_BUILT")),
                    reason="MKPATCHES_BASE / MKPATCHES_BUILT: a retail Track 01 and a built Aether Online Track 01")
def test_real_disc_round_trip():
    src = Path(os.environ["MKPATCHES_BASE"]).read_bytes()
    tgt = Path(os.environ["MKPATCHES_BUILT"]).read_bytes()
    p = M.encode(src, tgt)
    assert M.apply(src, p) == tgt


def test_stamp_writes_a_newer_revision_and_the_pin_and_check_wants_both():
    d = M.stamp({"version": 1, "games": []}, "29591a0", now=0)
    assert list(d) == ["version", "revision", "switchboard", "games"]
    assert d["revision"] == 197001010000
    later = M.stamp(d, now=0)                                  # never older than the last, even with the clock behind
    assert later["revision"] == d["revision"] + 1 and later["switchboard"] == "29591a0"
    assert M.stamp(d, "abcdef1")["switchboard"] == "abcdef1"
    with pytest.raises(M.PatchError):
        M.stamp(d, "main")
    assert len(M.check({"games": []}, Path("."))) == 2
