"""CHEATS.PAK (contract/SPEC.md §5.15): format, checks, the card-update merge and the card writers."""
from __future__ import annotations

import struct
from pathlib import Path

import pytest

from omsat import cheatpak as cp
from omsat.binfmt import FormatError, crc32
from omsat.check import check_bytes

FIX = Path(__file__).resolve().parents[2] / "contract" / "fixtures"


def rec(*cheats, loc=0x06002800):
    return cp.Record(0x06000914, 0xC305, cp.G_MASTER | cp.G_CWX, loc, 39, list(cheats))


def kai(name, on=False, codes=((0x06010000, 1, 1),)):
    return cp.Cheat(name, cp.C_ON if on else 0, list(codes))


def user(name, codes=((0x06030000, 7, 3),)):
    return cp.Cheat(name, cp.C_ON | cp.C_USER, list(codes))


def test_fixture_reads_back():
    recs = cp.read_pak((FIX / "tiny.cheats.pak").read_bytes())
    assert sorted(recs) == ["GS-9001", "T-8113H", "T-8113H-50"]
    a = recs["GS-9001"]
    assert [(c.name, c.flags) for c in a.cheats] == [("PLAYER 1", cp.C_HEADER), ("UNLIMITED LIVES", 0),
                                                     ("MAX MONEY", cp.C_ON), ("MY CODE", cp.C_ON | cp.C_USER)]
    assert recs["T-8113H-50"] == a
    assert check_bytes((FIX / "tiny.cheats.pak").read_bytes()) == []


def test_round_trip_and_sharing():
    a, b = rec(kai("A", True), kai("B")), rec(kai("C"), loc=0x060FF000)
    data = cp.write_pak({"K2": a, "K1": a, "K3": b})
    idx = cp.read_index(data)
    assert [k for k, _, _ in idx] == ["K1", "K2", "K3"]              # sorted by key bytes
    assert idx[0][1] == idx[1][1] != idx[2][1]                       # identical records stored once
    assert cp.read_pak(data) == {"K1": a, "K2": a, "K3": b}
    assert all(o % 4 == 0 and n % 4 == 0 for _, o, n in idx)


def test_rejects():
    data = bytearray(cp.write_pak({"K1": rec(kai("A")), "K2": rec(kai("B"))}))
    assert check_bytes(bytes(data)) == []
    bad = bytearray(data); bad[-6] ^= 1
    assert "record CRC" in check_bytes(bytes(bad))[0]
    bad = bytearray(data); bad[64 + 3] ^= 1
    assert "table CRC" in check_bytes(bytes(bad))[0]
    assert check_bytes(bytes(data[:-8]))                             # truncated
    assert check_bytes(bytes(data[:100]))
    bad = bytearray(data); bad[64:88], bad[88:112] = data[88:112], data[64:88]
    struct.pack_into(">I", bad, 0x24, crc32(bytes(bad[64:112])))
    assert "sorted" in check_bytes(bytes(bad))[0]                   # an unsorted index
    with pytest.raises(FormatError):
        cp.encode_record(rec(cp.Cheat("H", cp.C_HEADER | cp.C_ON)))  # a header row may not be on
    with pytest.raises(FormatError):
        cp.encode_record(rec(cp.Cheat("x" * 31, 0, [(0, 0, 0)])))
    with pytest.raises(FormatError):
        cp.encode_record(rec(*[kai(f"C{i}") for i in range(256)]))
    big = cp.write_pak({f"K{i:05d}": rec(cp.Cheat(f"N{i}", 0, [(i, 0, 0)] * 255)) for i in range(60)})
    assert len(big) > 0x1C000 and len(cp.read_pak(big)) == 60     # 0.2: past 0.1's 114,688 B cap


def test_merge_keeps_the_users_choices():
    old = cp.write_pak({"K1": rec(kai("Lives", True), kai("Lives", False), kai("Gone", True), user("Mine")),
                        "OLDONLY": rec(user("Kept"))})
    new = cp.write_pak({"K1": rec(cp.Cheat("Group", cp.C_HEADER), kai("Lives"), kai("Lives", True),
                                  kai("Fresh", True)),
                        "NEWONLY": rec(kai("X"))})
    out, rep = cp.merge(old, new)
    r = cp.read_pak(out)
    k1 = r["K1"]
    # the first "Lives" was on, the second off, by position among same-named Kai cheats; new cheats keep Kai's default
    assert [(c.name, bool(c.flags & cp.C_ON)) for c in k1.cheats] == [
        ("Group", False), ("Lives", True), ("Lives", False), ("Fresh", True), ("Mine", True)]
    assert k1.cheats[-1].flags & cp.C_USER
    assert r["OLDONLY"].cheats[0].name == "Kept"                     # a game only on the card is kept
    assert "NEWONLY" in r
    assert rep["merged"] == 1 and rep["kept_card_only"] == 1
    again, _ = cp.merge(out, new)
    assert again == out                                             # merging again changes nothing
    twice, _ = cp.merge(out, out)
    assert cp.read_pak(twice) == r                                  # user cheats are never doubled


def test_merge_matches_names_without_case():
    """0.1's names were upper case; the 2024 data's are mixed: the user's on/off still carries over"""
    old = cp.write_pak({"K1": rec(kai("INFINITE MONEY", True), kai("MAX LIVES", False), kai("MAX LIVES", True))})
    new = cp.write_pak({"K1": rec(kai("Infinite Money"), kai("Max Lives", True), kai("Max lives"))})
    r = cp.read_pak(cp.merge(old, new)[0])["K1"]
    assert [(c.name, bool(c.flags & cp.C_ON)) for c in r.cheats] == [
        ("Infinite Money", True), ("Max Lives", False), ("Max lives", True)]


def test_merge_matches_a_renamed_cheat_by_its_codes():
    old = cp.write_pak({"K1": rec(kai("INFINITE ENERGY", True, ((0x06050000, 0x80, 1),)), kai("Other", True))})
    new = cp.write_pak({"K1": rec(kai("Unl Energy", False, ((0x06050000, 0x80, 1),)),
                                  kai("Unl Lives", False, ((0x06050010, 3, 1),)))})
    r = cp.read_pak(cp.merge(old, new)[0])["K1"]
    assert [(c.name, bool(c.flags & cp.C_ON)) for c in r.cheats] == [("Unl Energy", True), ("Unl Lives", False)]


def test_merge_of_the_01_pak_keeps_its_on_cheats():
    """the 0.1 file, every Kai cheat switched on, merged into the shipped one: each cheat whose name (any case) or code
    lines survive is still on"""
    import subprocess
    root = Path(__file__).resolve().parents[2]
    old = subprocess.run(["git", "show", "b17c037:tools/data/cheats/CHEATS.PAK"], cwd=root, capture_output=True).stdout
    if not old:
        pytest.skip("no git history here")
    recs = cp.read_pak(old)
    for r in recs.values():
        for c in r.cheats:
            if not c.flags & cp.C_HEADER:
                c.flags |= cp.C_ON
    shipped = (root / "tools" / "data" / "cheats" / "CHEATS.PAK").read_bytes()
    out = cp.read_pak(cp.merge(cp.write_pak(recs), shipped)[0])
    kept = 0
    for k, r in recs.items():
        if k not in out:
            continue
        names = {c.name.upper() for c in r.cheats}
        codes = {tuple(c.codes) for c in r.cheats if c.codes}
        for c in out[k].cheats:
            if (c.name.upper() in names or tuple(c.codes) in codes) and not c.flags & (cp.C_HEADER | cp.C_REQ):
                assert c.flags & cp.C_ON, (k, c.name)
                kept += 1
    assert kept > 150                          # 218 at aeef40d's data


def test_merge_with_no_or_a_corrupt_card_copy():
    new = (FIX / "tiny.cheats.pak").read_bytes()
    assert cp.merge(None, new)[0] == new
    out, rep = cp.merge(b"OMSATCHT garbage", new)
    assert out == new and rep["old_error"]


def test_merge_that_does_not_fit_keeps_the_card_record():
    old = cp.write_pak({"K1": rec(*[user(f"U{i}") for i in range(200)])})
    new = cp.write_pak({"K1": rec(*[kai(f"C{i}") for i in range(60)])})
    out, rep = cp.merge(old, new)
    assert rep["kept_unfitted"] == ["K1"]
    assert cp.read_pak(out) == cp.read_pak(old)


def test_install_writes_then_replaces(tmp_path):
    vm = tmp_path / "aether"
    new = (FIX / "tiny.cheats.pak").read_bytes()
    rep = cp.install(vm, new)
    assert (vm / "CHEATS.PAK").read_bytes() == new and not (vm / "CHEATS.PAK.NEW").exists()
    assert rep["games"] == 3
    recs = cp.read_pak(new)
    recs["T-8113H"].cheats[0].flags |= cp.C_ON                       # the user turns a cheat on, on the console
    (vm / "CHEATS.PAK").write_bytes(cp.write_pak(recs))
    cp.install(vm, new)
    assert cp.read_pak((vm / "CHEATS.PAK").read_bytes())["T-8113H"].cheats[0].flags & cp.C_ON
    # an interrupted console replace: CHEATS.PAK gone, .NEW holds the latest -- it is the copy merged from
    (vm / "CHEATS.PAK").rename(vm / "CHEATS.PAK.NEW")
    cp.install(vm, new)
    assert cp.read_pak((vm / "CHEATS.PAK").read_bytes())["T-8113H"].cheats[0].flags & cp.C_ON
    (vm / "CHEATS.PAK").write_bytes(b"not a pak")
    rep = cp.install(vm, new)
    assert rep["old_error"] and (vm / "CHEATS.BAK").read_bytes() == b"not a pak"
    assert (vm / "CHEATS.PAK").read_bytes() == new


def test_cardbuild_copies_and_merges(tmp_path):
    """`python -m omsat.cardbuild` puts the repo's CHEATS.PAK in --out, merged with the one already there."""
    from omsat import cardbuild, kaicheats as kc
    from omsat.gamesdb import GameRecord, region_flags_from, write_gamesdb
    from omsat.iphdr import make_system_id

    card = tmp_path / "card"
    (card / "Action" / "Alien").mkdir(parents=True)
    (card / "Action" / "Alien" / "game.iso").write_bytes(
        make_system_id(product="T-8113H", version="V1.000", device="CD-1/1", area="U", title="ALIEN") + b"\0" * 2048)
    gamesdb = write_gamesdb([GameRecord("T-8113H", "Alien", genre=0, region_flags=region_flags_from("U"))],
                            ["Action"], {}, 20261120)
    out = tmp_path / "out"
    rep = cardbuild.build(card, gamesdb, {}, None, None, False, out, 20261120, compat=False)
    shipped = kc.PAK_PATH.read_bytes()
    assert (out / "CHEATS.PAK").read_bytes() == shipped and rep["check_errors"] == {}
    recs = cp.read_pak(shipped)
    key = sorted(recs)[0]
    recs[key].cheats.append(user("My own"))
    (out / "CHEATS.PAK").write_bytes(cp.write_pak(recs))
    rep = cardbuild.build(card, gamesdb, {}, None, None, False, out, 20261120, compat=False)
    assert cp.read_pak((out / "CHEATS.PAK").read_bytes())[key].cheats[-1].name == "My own"
    assert rep["cheats"]["merged"] == len(recs)
    rep = cardbuild.build(card, gamesdb, {}, None, None, False, tmp_path / "o2", 20261120, compat=False, cheats=False)
    assert not (tmp_path / "o2" / "CHEATS.PAK").exists() and "cheats" not in rep


def test_install_merges_the_card_copy(tmp_path):
    """omsat.install (and so cardput) puts CHEATS.PAK in its transactional plan merged, never copied over."""
    from omsat import install as inst
    import shutil
    data = tmp_path / "data"
    data.mkdir()
    for n in ("GAMES.DB", "ART.PAK", "LIBRARY.IDX"):
        shutil.copy(FIX / {"GAMES.DB": "tiny.games.db", "ART.PAK": "tiny.art.pak", "LIBRARY.IDX": "tiny.library.idx"}[n],
                    data / n)
    target = tmp_path / "sd"
    (target / "aether").mkdir(parents=True)
    new = (FIX / "tiny.cheats.pak").read_bytes()
    recs = cp.read_pak(new)
    recs["T-8113H"].cheats.append(user("Card only"))
    (target / "aether" / "CHEATS.PAK").write_bytes(cp.write_pak(recs))
    pak = tmp_path / "CHEATS.PAK"
    pak.write_bytes(new)
    launcher = Path(inst.__file__).resolve().parents[2] / "menu" / "launcher" / "out" / "LAUNCHER.BIN"
    if not launcher.is_file():
        pytest.skip("menu/launcher/out/LAUNCHER.BIN not built")
    iso = tmp_path / "autoboot.iso"
    iso.write_bytes(b"\0" * 2048)
    rep = inst.install(target, iso, launcher, data, cheats=pak)
    assert "CHEATS.PAK" in rep["copied"]
    got = cp.read_pak((target / "aether" / "CHEATS.PAK").read_bytes())
    assert got["T-8113H"].cheats[-1].name == "Card only"


# --- version 2: the console's appended tail -------------------------------------------------------------------

def test_tail_appends_win_and_a_torn_one_is_ignored():
    base = cp.write_pak({"K1": rec(kai("A")), "K2": rec(kai("B"))})
    assert cp.read_tail(base) == []
    d = cp.append(base, "K1", rec(kai("A", True), user("Mine")))
    d = cp.append(d, "K3", rec(user("New game")))
    d = cp.append(d, "K2", None)                                     # the user removed every cheat of K2
    r = cp.read_pak(d)
    assert set(r) == {"K1", "K3"} and [c.name for c in r["K1"].cheats] == ["A", "Mine"] and r["K1"].cheats[0].flags & cp.C_ON
    assert cp.check_pak(d) == []
    torn = cp.append(d, "K1", rec(kai("Z")))[:-5]                    # a power cut during the append
    assert cp.read_pak(torn) == r
    bad = bytearray(cp.append(d, "K1", rec(kai("Z")))); bad[-6] ^= 1  # a bad CRC: ignored, as is all after it
    assert cp.read_pak(bytes(bad) + cp.tail_entry("K3", None)) == r


def test_a_01_file_reads_and_compaction_is_lossless():
    v1 = bytearray(cp.write_pak({"K1": rec(kai("A"))}))
    struct.pack_into(">H", v1, 8, 1)                                 # a 0.1 card's file: version 1, no tail
    assert cp.read_pak(bytes(v1))["K1"].cheats[0].name == "A"
    d = bytes(v1)
    d = cp.write_pak(cp.read_pak(d))
    for i in range(50):                                              # 50 of the user's own cheats on one game
        r = cp.read_pak(d)["K1"]
        r.cheats.append(user(f"Mine {i}", ((0x06070000 + 2 * i, i, 1),)))
        d = cp.append(d, "K1", r)
    before = cp.read_pak(d)
    assert len(before["K1"].cheats) == 51
    after = cp.write_pak(before)                                     # Save changes / Update: the tail folded in
    assert cp.read_pak(after) == before and cp.read_tail(after) == []


def test_update_keeps_the_users_appended_cheats():
    card = cp.append(cp.write_pak({"K1": rec(kai("A"))}), "K1", rec(kai("A", True), user("Mine")))
    shipped = cp.write_pak({"K1": rec(kai("A"), kai("New", False, ((0x06020000, 5, 1),))), "K2": rec(kai("B"))})
    out, rep = cp.merge(card, shipped)
    r = cp.read_pak(out)
    assert [(c.name, bool(c.flags & cp.C_ON)) for c in r["K1"].cheats] == [("A", True), ("New", False), ("Mine", True)]
    assert cp.read_tail(out) == [] and "K2" in r


def test_a_legacy_v3_card_reads_and_an_update_keeps_its_ticks(tmp_path):
    """A card built on 2026-11-28 (version 3 before the variant blocks' kind byte, commit 5960014) and edited by that
    console: its base and its appended record read (they did not: 'variant cheat'), and a card update carries the
    tick into the current layout instead of keeping the whole file aside as CHEATS.BAK."""
    old = (FIX / "tiny.cheats.legacy.pak").read_bytes()
    recs = cp.read_pak(old)
    shot = recs["81022"].cheats[0]
    assert shot.name == "Shot" and [lb for lb, _ in shot.variants] == ["5 Way", "3 Way", "Graviton", "Homing"]
    assert shot.ticks == [False, False, True, False] and shot.flags & cp.C_ON and shot.amounts is None
    base = cp.read_base(old)["81022"].cheats[0]
    assert base.ticks == [False] * 4 and not base.flags & cp.C_ON
    new = (Path(__file__).resolve().parents[1] / "data" / "cheats" / "CHEATS.PAK").read_bytes()
    data, rep = cp.merge(old, new)
    assert rep["old_error"] is None and rep["merged"] == 1 and rep["narrowed"] == 0
    m = cp.read_pak(data)["81022"].cheats[0]
    assert m.name == "Shot" and m.ticks == [False, False, True, False] and m.flags & cp.C_ON
    # a write is always the current layout: the merged record decodes without the fallback
    blob = cp.encode_record(cp.read_pak(data)["81022"])
    assert cp.encode_record(cp.decode_record(blob)) == blob
    (tmp_path / "CHEATS.PAK").write_bytes(old)
    cp.install(tmp_path, new)
    assert not (tmp_path / "CHEATS.BAK").exists()


def test_the_legacy_block_is_only_a_fallback():
    """each shipped record reads one way only: the current layout, never the legacy one"""
    real = cp.decode_pool
    for k, o, n in cp.read_index(new := (Path(__file__).resolve().parents[1] / "data" / "cheats" / "CHEATS.PAK")
                                 .read_bytes()):
        blob = new[o:o + n]
        if not blob[10] & cp.G_VAR:
            continue
        cp.decode_pool = lambda b, cheats, legacy=False: real(b, cheats, legacy=True)
        try:
            with pytest.raises(FormatError):
                cp.decode_record(blob)
        finally:
            cp.decode_pool = real


# --- an update never drops the user's cheats wholesale --------------------------------------------------------

def _one_bad(good, bad_key="K2"):
    """A card file whose record `bad_key` fails its record CRC (one byte flipped inside it), the table still good."""
    data = bytearray(cp.write_pak({"K1": good, bad_key: rec(kai("Other"), kai("Different", True))}))
    (_, o, n), = [r for r in cp.read_index(bytes(data)) if r[0] == bad_key]
    data[o + 8] ^= 0xFF
    return bytes(data)


def _card_k1():
    return rec(kai("Lives"), kai("Ammo", True), user("Mine"))       # a user tick (Ammo, off in Kai's) and a user cheat


SHIPPED = cp.write_pak({"K1": rec(kai("Lives", True), kai("Ammo")), "K2": rec(kai("Shipped"))})


def test_one_unreadable_record_is_set_aside_and_the_rest_merged():
    old = _one_bad(_card_k1())
    with pytest.raises(FormatError):
        cp.read_pak(old)                                            # what used to send the whole file to CHEATS.BAK
    out, rep = cp.merge(old, SHIPPED)
    assert rep["old_error"] is None and rep["unreadable"] == ["K2"] and rep["merged"] == 1
    r = cp.read_pak(out)
    assert [(c.name, bool(c.flags & cp.C_ON)) for c in r["K1"].cheats] == [("Lives", False), ("Ammo", True), ("Mine", True)]
    assert r["K1"].cheats[-1].flags & cp.C_USER
    assert r["K2"] == cp.read_pak(SHIPPED)["K2"]                     # the unreadable game gets the shipped record
    # a card-only game that does not read is left out (it is in the set-aside copy)
    out2, rep2 = cp.merge(_one_bad(_card_k1(), "ONLYCARD"), SHIPPED)
    assert rep2["unreadable"] == ["ONLYCARD"] and "ONLYCARD" not in cp.read_pak(out2)


def test_a_good_appended_record_or_a_removal_supersedes_an_unreadable_base_one():
    old = cp.append(_one_bad(_card_k1()), "K2", rec(kai("Shipped", True)))
    out, rep = cp.merge(old, SHIPPED)
    assert rep["unreadable"] == [] and cp.read_pak(out)["K2"].cheats[0].flags & cp.C_ON
    _, rep = cp.merge(cp.append(_one_bad(_card_k1()), "K2", None), SHIPPED)
    assert rep["unreadable"] == []


def test_install_sets_aside_under_a_new_name_and_never_over_an_earlier_bak(tmp_path):
    old = _one_bad(_card_k1())
    (tmp_path / "CHEATS.PAK").write_bytes(old)
    (tmp_path / "CHEATS.BAK").write_bytes(b"an earlier set-aside")
    rep = cp.install(tmp_path, SHIPPED)
    assert rep["unreadable"] == ["K2"] and rep["old_kept_as"] == "CHEATS2.BAK"
    assert (tmp_path / "CHEATS.BAK").read_bytes() == b"an earlier set-aside"
    assert (tmp_path / "CHEATS2.BAK").read_bytes() == old
    r = cp.read_pak((tmp_path / "CHEATS.PAK").read_bytes())
    assert r["K1"].cheats[-1].name == "Mine" and r["K1"].cheats[1].flags & cp.C_ON
    rep = cp.install(tmp_path, SHIPPED)                              # the card's file reads now: nothing more set aside
    assert rep["unreadable"] == [] and "old_kept_as" not in rep
    assert sorted(p.name for p in tmp_path.iterdir()) == ["CHEATS.BAK", "CHEATS.PAK", "CHEATS2.BAK"]
    (tmp_path / "CHEATS.PAK").write_bytes(b"not a pak")              # a file whose index does not read: all of it aside
    rep = cp.install(tmp_path, SHIPPED)
    assert rep["old_error"] and rep["old_kept_as"] == "CHEATS3.BAK" and (tmp_path / "CHEATS3.BAK").read_bytes() == b"not a pak"
    assert (tmp_path / "CHEATS2.BAK").read_bytes() == old


def test_merged_for_can_plan_without_setting_aside(tmp_path):
    (tmp_path / "CHEATS.PAK").write_bytes(_one_bad(_card_k1()))
    data, rep = cp.merged_for(tmp_path, SHIPPED, keep_bak=False)
    assert rep["unreadable"] == ["K2"] and "old_kept_as" not in rep
    assert sorted(p.name for p in tmp_path.iterdir()) == ["CHEATS.PAK"]
    assert data == cp.merged_for(tmp_path, SHIPPED)[0]
