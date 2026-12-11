import pytest
from omsat import binfmt as bf
import struct

from omsat.gamesdb import (REC, VERSION, GameRecord, ascii_fold, gamesdb_version, periph_flags_from, read_gamesdb,
                           region_flags_from, to_v2, write_gamesdb)

RECS = [GameRecord(key="T-8113H", title_en="Alien Trilogy", genre=1, region_flags=region_flags_from("U"),
                   players=1, peripherals=periph_flags_from("J"), year=1996, date=19960101),
        GameRecord(key="GS-9001", title_en="Daytona USA", title_rom="Daytona USA", maker="SEGA",
                   genre=0, region_flags=region_flags_from("JTUE"), players=1)]
GENRES = ["Racing", "First Person Shooter"]


def test_roundtrip_sorted_by_key():
    data = write_gamesdb(RECS, GENRES, {"610-6342": "GS-9001"}, 20261117)
    recs, genres, aliases = read_gamesdb(data)
    assert [r.key for r in recs] == ["GS-9001", "T-8113H"]
    assert recs[0].title_en == "Daytona USA" and recs[0].maker == "SEGA"
    assert recs[1].year == 1996 and recs[1].genre == 1
    assert genres == GENRES and aliases == {"610-6342": "GS-9001"}


def test_layout_record_is_44_bytes_aligned_and_big_endian():
    """SPEC §5.3.1: format version 2, 44 B records, every u32 at a multiple of 4."""
    data = write_gamesdb(RECS, GENRES, {}, 20261117)
    h = bf.validate_common(data, bf.MAGIC_GDB, (VERSION,))
    assert h.version == 2 and REC == 44
    assert h.count == 2 and h.table_size == 88 and h.table_off % 4 == 0
    rec0 = data[h.table_off:h.table_off + REC]
    assert rec0[0:16] == bf.key_bytes("GS-9001")
    pool = data[h.data_off:]
    assert pool[struct.unpack_from(">I", rec0, 0x10)[0]:].startswith(b"Daytona USA\0")
    assert pool[struct.unpack_from(">I", rec0, 0x14)[0]:].startswith(b"SEGA\0")
    assert rec0[0x22] == 0                                    # genre id
    assert rec0[0x23] == 0b1111                               # J T U E
    assert rec0[0x24] == 1                                    # players
    assert rec0[0x29:0x2C] == b"\0\0\0"                     # reserved
    rec1 = data[h.table_off + REC:h.table_off + 2 * REC]
    assert struct.unpack_from(">I", rec1, 0x18)[0] == 19960101   # date
    assert struct.unpack_from(">H", rec1, 0x20)[0] == 1          # periph J
    assert data[h.data_off] == 0                              # pool byte 0 is NUL


def test_year_folds_into_the_date():
    """SPEC §5.3.1: v2 has no year; a year that is not the date's own is written as year * 10000 (the year alone)."""
    recs = [GameRecord("A-1", "A", year=1997), GameRecord("B-1", "B", year=1999, date=19960101),
            GameRecord("C-1", "C", year=1996, date=19960101), GameRecord("D-1", "D")]
    got = {r.key: r for r in read_gamesdb(write_gamesdb(recs, [], {}, 20261203))[0]}
    assert (got["A-1"].year, got["A-1"].date) == (1997, 19970000)
    assert (got["B-1"].year, got["B-1"].date) == (1999, 19990000)
    assert (got["C-1"].year, got["C-1"].date) == (1996, 19960101)
    assert (got["D-1"].year, got["D-1"].date) == (0, 0)


def _v1(recs, genres, aliases, build_date):
    """A version-1 file (SPEC §5.3, 64 B records), as every writer made before §5.3.1."""
    rec1 = struct.Struct(">16sBBBBHHIIIIIHBBIBB10s")
    pool, idx, table = bytearray(b"\0"), {"": 0}, bytearray()

    def add(s):
        if s not in idx:
            idx[s] = len(pool)
            pool.extend(s.encode() + b"\0")
        return idx[s]
    for r in sorted(recs, key=lambda r: bf.key_bytes(r.key)):
        table += rec1.pack(bf.key_bytes(r.key), r.disc_count, r.genre, r.region_flags, r.players, r.peripherals,
                           r.year, r.date, add(r.title_en), add(r.title_rom or r.title_en), add(r.maker), 0, 0,
                           r.loader_hint, r.compat_flags, add(r.compat_note), r.compat_regions, r.user_flags, bytes(10))
    gsec = struct.pack(">H", len(genres)) + b"".join(g.encode() + b"\0" for g in genres)
    asec = b"".join(bf.key_bytes(a) + bf.key_bytes(c) for a, c in sorted(aliases.items()))
    go = 64 + len(table)
    ao, po = go + len(gsec), go + len(gsec) + len(asec)
    h = bf.Header(magic=bf.MAGIC_GDB, count=len(recs), table_off=64, table_size=len(table), data_off=po,
                  data_size=len(pool), build_date=build_date, table_crc=bf.crc32(bytes(table)),
                  sections=((go, len(gsec)), (ao, len(asec)), (po, len(pool))), version=1)
    return bf.pack_header(h) + bytes(table) + gsec + asec + bytes(pool)


def test_reads_version_1_and_rewrites_it_as_version_2():
    """SPEC §5.3.1: an old card's version-1 file still reads (converted in memory), and to_v2 rewrites it; the same
    records written directly give the same bytes."""
    recs = [GameRecord("T-8113H", "Alien Trilogy", maker="Acclaim", genre=1, region_flags=4, players=1, year=1996,
                       date=19960101, loader_hint=1, compat_flags=3, compat_note="Use a standard pad", compat_regions=4,
                       user_flags=1), GameRecord("GS-9001", "Daytona USA", year=1995)]
    v1 = _v1(recs, GENRES, {"610-6342": "GS-9001"}, 20261117)
    assert gamesdb_version(v1) == 1
    got, genres, aliases = read_gamesdb(v1)
    assert {r.key: (r.year, r.date, r.compat_note, r.user_flags) for r in got} == {
        "GS-9001": (1995, 0, "", 0), "T-8113H": (1996, 19960101, "Use a standard pad", 1)}
    assert genres == GENRES and aliases == {"610-6342": "GS-9001"}
    v2 = to_v2(v1)
    assert gamesdb_version(v2) == 2 and to_v2(v2) is v2
    assert v2 == write_gamesdb(recs, GENRES, {"610-6342": "GS-9001"}, 20261117)
    assert len(v2) < len(v1)


def test_flags():
    assert region_flags_from("JTUE") == 0b1111
    assert region_flags_from("E") == 0b1000
    assert periph_flags_from("JAM") == 0b111


def test_ascii_fold():
    assert ascii_fold("Pokémon") == "Pokemon"
    assert ascii_fold("森高") == "??"


def test_rejects_duplicate_keys():
    with pytest.raises(ValueError, match="duplicate"):
        write_gamesdb([RECS[0], RECS[0]], GENRES, {}, 20261117)


def test_compat_fields_round_trip():
    """SPEC §5.3 amendment, bytes 0x2E-0x3F: loader hint, compat flags, note and region mask survive
    a write/read round trip; a record without them reads back all-zero/empty."""
    recs = [GameRecord(key="T-8113H", title_en="Alien Trilogy", loader_hint=1, compat_flags=0x03,
                       compat_note="Use a standard pad", compat_regions=0x04),
            GameRecord(key="GS-9001", title_en="Daytona USA")]
    data = write_gamesdb(recs, [], {}, 20261117)
    got = {r.key: r for r in read_gamesdb(data)[0]}
    assert got["T-8113H"].loader_hint == 1 and got["T-8113H"].compat_flags == 0x03
    assert got["T-8113H"].compat_note == "Use a standard pad" and got["T-8113H"].compat_regions == 0x04
    assert got["GS-9001"].loader_hint == 0 and got["GS-9001"].compat_flags == 0
    assert got["GS-9001"].compat_note == "" and got["GS-9001"].compat_regions == 0


def test_user_title_flag_round_trip():
    recs = [GameRecord(key="T-8113H", title_en="My Alien", user_flags=0x01), GameRecord(key="GS-9001", title_en="D")]
    data = write_gamesdb(recs, [], {}, 20261123)
    h = bf.validate_common(data, bf.MAGIC_GDB, (VERSION,))
    assert data[h.table_off + REC + 0x28] == 0x01 and data[h.table_off + 0x28] == 0   # sorted: GS-9001 first
    got = {r.key: r for r in read_gamesdb(data)[0]}
    assert got["T-8113H"].user_flags == 0x01 and got["GS-9001"].user_flags == 0
