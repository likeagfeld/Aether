"""PSKai v6.545's cheat database, converted once (contract/SPEC.md §5.15).

tools/data/cheats/kai_cheats_2024.txt (the full source tree's tables, 2024/01/13: 447 games) and kai_cheats.txt (the
public release's SatCom_src_20240114.7z, SHA-256 28675b8d..., 2016/08/02: 122 games) are the only copies of the data
in the repo; CHEATS.PAK takes each product from the 2024 set first, then the 2016 one (kaicheats.PAK_LAYERS).
Nothing reads the upstream files. Set OMSAT_KAI_SRC / OMSAT_KAI_SRC_2024 to a directory holding them
(cheats_full_data_{defs.h,ram.c,rom.c}) to re-check a conversion."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path

import pytest

from omsat import cheatpak as cp, kaicheats as kc

ROOT = Path(__file__).resolve().parents[2]
GAMESDB_PATH = ROOT / "build" / "db" / "GAMES.DB"
# sha256 of the converted file: a change to it is a change to the cheat data, and must be deliberate
SOURCE_SHA256 = "1b7def83e435091370cac28130aab845c1b64b8d54d5d8b2517c05f9aef6842b"
SOURCE_2024_SHA256 = "373c4b16f871cab004fdee2882d6f62d3cf4819c2295ece8a9488eb6e8ba4978"


@pytest.fixture(scope="module")
def db():
    return kc.load_db()


@pytest.fixture(scope="module")
def db24():
    return kc.load_db(kc.SOURCE_2024_PATH)


def test_2024_counts_pinned_and_round_trip(db24):
    assert (len(db24.games), len(db24.cheats), len(db24.codes)) == (447, 2287, 2988)
    text = kc.SOURCE_2024_PATH.read_text(encoding="ascii")
    assert hashlib.sha256(text.encode("ascii")).hexdigest() == SOURCE_2024_SHA256
    assert kc.dump_text(db24, "2024/01/13") == text
    for g in db24.games:
        cheats = db24.cheats_for(g)
        assert kc.fits_om_ch_file(cheats, sum(c.num_codes for c in cheats)), g.name
    assert all(bool(c.flags & kc.CT_PARAM_BF_GREYOUT) == (c.num_codes == 0) for c in db24.cheats)


@pytest.mark.skipif(not os.environ.get("OMSAT_KAI_SRC_2024"), reason="OMSAT_KAI_SRC_2024 (PSKai's 2024 tables) not set")
def test_2024_source_matches_upstream_tables(db24):
    assert kc.load_c_tables(Path(os.environ["OMSAT_KAI_SRC_2024"])) == db24


def test_counts(db):
    assert len(db.games) == 122
    assert len(db.cheats) == 428
    assert len(db.codes) == 502


def test_source_is_pinned_and_round_trips(db):
    text = kc.SOURCE_PATH.read_text(encoding="ascii")
    assert hashlib.sha256(text.encode("ascii")).hexdigest() == SOURCE_SHA256
    assert kc.dump_text(db, "2016/08/02") == text                # the text format loses nothing it carries


@pytest.mark.skipif(not os.environ.get("OMSAT_KAI_SRC"), reason="OMSAT_KAI_SRC (PSKai's CodeGen tables) not set")
def test_source_matches_upstream_tables(db):
    """The conversion check: the committed text equals PSKai's own tables, field for field."""
    assert kc.load_c_tables(Path(os.environ["OMSAT_KAI_SRC"])) == db


def test_parse_text_is_strict():
    with pytest.raises(ValueError):
        kc.parse_text("[game]\nname=x\nbogus=1\n")
    with pytest.raises(ValueError):
        kc.parse_text("[game]\nname=x\ncode=06000000:0001:01\n")      # a code before any cheat
    with pytest.raises(ValueError):
        kc.parse_text("name=x\n")                                      # a key before any [game]


def test_every_game_cheats_and_codes_are_contiguous_and_in_range(db):
    for g in db.games:
        assert 0 <= g.first_cheat
        assert g.first_cheat + g.num_cheats <= len(db.cheats)
        for c in db.cheats_for(g):
            assert 0 <= c.first_code
            assert c.first_code + c.num_codes <= len(db.codes)


def test_per_game_fits_om_ch_file(db):
    """Every game fits menu/src/cheatpak.h's OM_CH_MAX_CHEATS/OM_CH_MAX_CODES (64/256), header rows included."""
    for g in db.games:
        cheats = db.cheats_for(g)
        assert kc.fits_om_ch_file(cheats, sum(c.num_codes for c in cheats)), g.name


def test_greyout_rows_are_exactly_the_codeless_ones(db):
    assert all(bool(c.flags & kc.CT_PARAM_BF_GREYOUT) == (c.num_codes == 0) for c in db.cheats)


def test_command_bytes_match_task2_research(db):
    """docs/research/m6-research.md §6: Kai's in-RAM handler acts on 0x00/0x01/0x03/0x0D."""
    from collections import Counter
    assert Counter(c.cmd for c in db.codes) == {0x01: 357, 0x03: 83, 0x00: 52, 0x0D: 10}   # S4 §2's counts


# --- the committed CHEATS.PAK ---------------------------------------------------------------------------------

def test_committed_pak_is_built_from_the_committed_source():
    """tools/data/cheats/CHEATS.PAK: every Kai product's record is pack(PAK_LAYERS)'s, on a fresh clone too (no GAMES.DB,
    no network); the public AR lists then add only games no Kai layer has (test_archeats checks the whole file)."""
    data = kc.PAK_PATH.read_bytes()
    kai = cp.read_pak(cp.build_from_layers())
    recs = cp.read_pak(data)
    synth = set(cp.load_required()["games"]) - set(cp.layered_records(kc.PAK_LAYERS)[0])
    for k, r in kai.items():                         # Kai's record first; the public lists add cheats after it
        q = recs[k]
        if k in synth:                               # 0.2: a required row's game no Kai layer has (its header may
            assert q.cheats[:1] == r.cheats[:1], k   # come from a public list): the required row first in both
            continue
        assert (q.master_addr, q.master_value, q.flags, q.location, q.cache4) ==             (r.master_addr, r.master_value, r.flags, r.location, r.cache4), k
        assert q.cheats[:len(r.cheats)] == r.cheats, k
    ar_keys = {r["key"] for n in ("ar_keymap.json", "gh_keymap.json", "er_keymap.json", "cm_keymap.json")
        if (kc.ROOT / "tools" / "data" / "cheats" / n).is_file() for r in json.loads(
        (kc.ROOT / "tools" / "data" / "cheats" / n).read_text(encoding="utf-8"))["files"].values() if r["key"]}
    assert set(recs) - set(kai) <= ar_keys
    assert cp.check_pak(data) == []
    assert len(data) <= cp.MAX_FILE                    # 0.2: no total cap for the user's own (the console appends)


def test_committed_pak_holds_every_matched_product(db, db24):
    recs = cp.read_pak(kc.PAK_PATH.read_bytes())
    want = {}
    for kdb, (_, kmp) in zip((db24, db), kc.PAK_LAYERS):
        by_name = {g.name: g for g in kdb.games}
        for row in json.loads(kmp.read_text(encoding="utf-8"))["games"]:
            if row["how"] != "unmatched":
                for k in row["products"]:
                    want.setdefault(k, (kdb, by_name[row["kai_name"]], row))     # the first layer wins
    assert set(want) <= set(recs)                       # the rest: games only the public AR lists have
    places = cp.load_jhl_places()["games"]             # 0.2: the sweep's measured places replace Kai's location
    req = cp.load_required()["games"]
    for k, (db, g, row) in want.items():
        r = recs[k]
        loc, c4 = g.cfg_location, g.cache_4_capacity
        if places.get(k, {}).get("result") == "measured":
            loc, c4 = int(places[k]["location"], 16), max(c4, cp.DEF_CACHE4)
        assert (r.master_addr, r.master_value, r.location, r.cache4) == (g.master_addr, g.master_opc, loc, c4), k
        assert bool(r.flags & cp.G_JHL) == row["jhl_only"], k
        kai = cp.Record(cheats=[cp.Cheat(c.name[:30], cp.C_ON if c.flags & kc.CT_PARAM_BF_DEFAULT_ON else 0,
                                         [(x.addr, x.value, x.cmd) for x in db.codes_for(c)]) for c in db.cheats_for(g)])
        if k in req:                       # 0.2: a required row first, in place of the source's own copy
            kai = cp.apply_required(kai, req[k])
        n = len(kai.cheats)                # a later layer's cheats for the same CRC may follow (test_layers_*)
        assert [c.name for c in r.cheats[:n]] == [c.name for c in kai.cheats], k
        assert [c.codes for c in r.cheats[:n]] == [c.codes for c in kai.cheats], k
        assert [c.flags & (cp.C_ON | cp.C_REQ) for c in r.cheats[:n]] == [c.flags for c in kai.cheats], k
        # after them: a later Kai layer's cheats for the same CRC (test_layers_*), then the public lists' (test_archeats)


def test_nothing_reads_the_removed_upstream_files():
    """Decision (b): PSKai's upstream files are no longer in the repo, and no tracked file points at their old home."""
    out = subprocess.run(["git", "grep", "-l", "third_party" + "/pskai_cheats", "--", "tools", "menu", "contract",
                          "README.md", "CREDITS.md"], cwd=ROOT, capture_output=True, text=True)
    assert out.returncode == 1 and out.stdout == "", out.stdout
    assert not (ROOT / "third_party" / "pskai_cheats").exists()


# --- the keymap (needs build/db/GAMES.DB) ---------------------------------------------------------------------

@pytest.mark.skipif(not GAMESDB_PATH.is_file(), reason="build/db/GAMES.DB not built on this machine")
def test_keymap_covers_every_game(db):
    km = kc.build_keymap(db, GAMESDB_PATH.read_bytes(), kc.load_loader_compat(), kc.load_crc_discs())
    assert len(km["games"]) == 122
    assert {row["kai_name"] for row in km["games"]} == {g.name for g in db.games}
    collision_losers = {row["kai_name"] for row in km["games"] if row["how"] != "unmatched" and not row["products"]}
    for name in collision_losers:
        assert any(name in {c["kai_name"] for c in coll["claims"]} and coll["resolved"] != name
                   for coll in km["collisions"].values()), name
    for row in km["games"]:
        if row["how"] == "unmatched":
            assert row["products"] == []
        elif row["kai_name"] not in collision_losers:
            assert row["products"], row


@pytest.mark.skipif(not GAMESDB_PATH.is_file(), reason="build/db/GAMES.DB not built on this machine")
def test_committed_keymap_is_up_to_date(db):
    """Re-running `map` from the current GAMES.DB must reproduce the committed, hand-reviewed keymap."""
    fresh = kc.build_keymap(db, GAMESDB_PATH.read_bytes(), kc.load_loader_compat(), kc.load_crc_discs())
    assert fresh == json.loads(kc.KEYMAP_PATH.read_text(encoding="utf-8"))


@pytest.mark.skipif(not GAMESDB_PATH.is_file(), reason="build/db/GAMES.DB not built on this machine")
def test_committed_2024_keymap_is_up_to_date(db24):
    fresh = kc.build_keymap(db24, GAMESDB_PATH.read_bytes(), kc.load_loader_compat(), kc.load_crc_discs())
    assert len(fresh["games"]) == 447
    assert fresh == json.loads(kc.KEYMAP_2024_PATH.read_text(encoding="utf-8"))
    assert fresh["counts"]["collisions_unresolved"] == 0


def test_guardian_heroes_takes_each_regions_own_build(db24):
    """Kai's 2024 data has a USA build (CRC B3519B59, the owner's MK-81035 V1.002 disc) and a different EUR build
    (5830CD3F); 0.1's 2016 entry carried the USA CRC under a "UK" name with the EUR codes."""
    recs = cp.read_pak(kc.PAK_PATH.read_bytes())
    g = {x.name: x for x in db24.games}
    usa, eur = g["GUARDIAN HEROES - USA"], g["GUARDIAN HEROES - EUR"]
    assert usa.ip_crc[0] == 0xB3519B59 and eur.ip_crc[0] == 0x5830CD3F
    req = cp.load_required()["games"]                 # 0.2: the enable code is the required row, first

    def names(gm, k):
        return [c.name for c in cp.apply_required(cp.Record(cheats=[cp.Cheat(c.name, 0, [(x.addr, x.value, x.cmd)
                for x in db24.codes_for(c)]) for c in db24.cheats_for(gm)]), req[k]).cheats]
    usa_names = names(usa, "81035")
    assert usa_names[0] == "Required: enable code" and "Enable Code" not in usa_names
    assert [c.name for c in recs["81035"].cheats][:len(usa_names)] == usa_names
    # then the 2016 entry's cheats for the same CRC whose codes the 2024 data has nowhere (the P2 ones)
    codes24 = {tuple((x.addr, x.value, x.cmd) for x in db24.codes_for(c)) for c in db24.cheats}
    extra = recs["81035"].cheats[len(usa_names):]
    assert [c.name for c in extra[:4]] == ["INFINITE MAGIC PLAYER 2", "INFINITE HEALTH PLAYER 2", "PLAYER 2 GOOD LEVELS",
                                           "PLAYER 2 MEGA LEVELS"]      # (then the public AR list's, test_archeats)
    assert not any(tuple(c.codes) in codes24 for c in extra[:4])
    eur_names = names(eur, "MK81035-50")
    assert [c.name for c in recs["MK81035-50"].cheats][:len(eur_names)] == eur_names    # then the public lists' own


def test_version_pairs_resolve_to_the_subset_build(db24):
    """One product key, two builds: the build whose codes the other also carries wins (GS-9101, T-3111G)."""
    recs = cp.read_pak(kc.PAK_PATH.read_bytes())
    g = {x.name: x for x in db24.games}
    for k, n in (("GS-9101", "Fighting Vipers [v1.013] - JPN"), ("T-3111G", "Metal Slug [v1.005]")):
        want = [c.name for c in db24.cheats_for(g[n])]          # (then the public lists' cheats, if any)
        assert [c.name for c in recs[k].cheats][:len(want)] == want, k


# --- spot checks, made by hand against PSKai's 2016 C tables (cheats_full_data_ram.c / _rom.c) ------------------

def test_spot_check_astal_jap(db):
    """The first record of _ct_games_data: "ASTAL - JAP", 060B6C12:C305, 2 cheats, location 060FF000, 500/4."""
    g = db.games[0]
    assert g.name == "ASTAL - JAP"
    assert (g.master_addr, g.master_opc, g.num_cheats, g.cfg_location, g.cache_4_capacity, g.first_cheat) ==         (0x060B6C12, 0xC305, 2, 0x060FF000, 125, 0)
    assert [(c.name, c.num_codes) for c in db.cheats_for(g)] == [("UNLIMITED LIVES", 1), ("UNLIMITED ENERGY", 1)]
    c0 = db.codes[0]
    assert (c0.addr, c0.value, c0.cmd) == (0x060DBCAA, 0x0003, 0x03)


def test_spot_check_shining_wisdom_usa(db):
    """SPEC §5.15's old example game: 06000914:C305, location 06002800, 156/4, cheats at 411; codes 484 and 485."""
    g = next(x for x in db.games if x.name == "SHINING WISDOM - USA")
    assert (g.master_addr, g.master_opc, g.cfg_location, g.cache_4_capacity, g.first_cheat) ==         (0x06000914, 0xC305, 0x06002800, 39, 411)
    cheats = db.cheats_for(g)
    assert [c.name for c in cheats] == ["INFINITE MONEY", "HAVE MONKEY SUIT"]
    assert [(c.addr, c.value, c.cmd) for c in db.codes_for(cheats[0]) + db.codes_for(cheats[1])] ==         [(0x06006114, 0x2500, 0x01), (0x06006142, 0x0001, 0x03)]


# --- product-key collisions never put one game's codes on another --------------------------------------------

def _synthetic_collision_db(name_a="Widget Deluxe", name_b="WIDGET DELUXE"):
    game_a = kc.KaiGame(name_a, [0x11111111], 0x06000914, 0xC305, 1, 0x06002800, 0, 39, 0)
    game_b = kc.KaiGame(name_b, [0x22222222], 0x06000914, 0xC305, 1, 0x06002800, 0, 39, 1)
    db = kc.KaiDB([game_a, game_b], [kc.KaiCheat("Cheat A", 0, 1, 0), kc.KaiCheat("Cheat B", 1, 1, 0)],
                  [kc.KaiCode(0x06010000, 0x0001, 0x01), kc.KaiCode(0x06020000, 0x0002, 0x01)])
    from omsat.gamesdb import GameRecord, write_gamesdb
    gamesdb = write_gamesdb([GameRecord("T-99999G", "Widget Deluxe", region_flags=0)], ["Misc"], {}, 20261120)
    return db, gamesdb


def test_collision_is_detected_and_never_silently_packed():
    """Two Kai games with the same normalized title both match T-99999G: a tie, so neither keeps it."""
    db, gamesdb = _synthetic_collision_db()
    km = kc.build_keymap(db, gamesdb)
    assert {c["kai_name"] for c in km["collisions"]["T-99999G"]["claims"]} == {"Widget Deluxe", "WIDGET DELUXE"}
    assert km["collisions"]["T-99999G"]["resolved"] is None
    assert all("T-99999G" not in row["products"] for row in km["games"])
    assert "T-99999G" not in cp.build_records(db, km)


def test_collision_resolves_to_the_higher_ranked_claim():
    db, gamesdb = _synthetic_collision_db(name_a="Widget Deluxe", name_b="Widget Deluxe Plus")
    km = kc.build_keymap(db, gamesdb)
    assert km["games"][0]["how"] == "exact" and km["games"][1]["how"].startswith("fuzzy:")
    assert km["collisions"]["T-99999G"]["resolved"] == "Widget Deluxe"
    recs = cp.build_records(db, km)
    assert [c.name for c in recs["T-99999G"].cheats] == ["Cheat A"]       # the winner's codes, never the loser's


def test_build_records_fails_loud_on_an_unresolved_collision():
    """Defense in depth: a keymap that still gives one product to two games is refused, not first-wins."""
    db, _ = _synthetic_collision_db()
    km = {"games": [{"kai_name": "Widget Deluxe", "products": ["T-99999G"], "how": "exact", "jhl_only": False},
                    {"kai_name": "WIDGET DELUXE", "products": ["T-99999G"], "how": "exact", "jhl_only": False}]}
    with pytest.raises(Exception, match="T-99999G"):
        cp.build_records(db, km)


def test_a_crc_match_adds_its_key_and_outranks_a_title_claim():
    """Kai matches its tables by IP CRC: a disc with game B's CRC gives B its key, even over A's exact title claim."""
    db, gamesdb = _synthetic_collision_db(name_a="Widget Deluxe", name_b="Qqzz")
    discs = {"discs": [{"crc": "22222222", "product": "T-99999G", "area": "J"}]}
    km = kc.build_keymap(db, gamesdb, crc_discs=discs)
    a, b = km["games"]
    assert b["how"] == "crc" and b["crc_keys"] == ["T-99999G"] and b["products"] == ["T-99999G"]
    assert a["how"] == "exact" and a["products"] == []
    assert km["collisions"]["T-99999G"]["resolved"] == "Qqzz"


def test_crc_deny_keeps_a_shared_key_out():
    db, gamesdb = _synthetic_collision_db(name_a="Widget Deluxe", name_b="Qqzz")
    discs = {"discs": [{"crc": "22222222", "product": "T-99999G", "area": "J"}]}
    kc.CRC_DENY["T-99999G"] = "test"
    try:
        km = kc.build_keymap(db, gamesdb, crc_discs=discs)
    finally:
        del kc.CRC_DENY["T-99999G"]
    assert km["games"][1]["how"] == "unmatched" and "crc_keys" not in km["games"][1]


def test_layers_first_wins(tmp_path, db):
    """A product both layers map takes the first layer's record; one only the second maps is carried."""
    src = tmp_path / "a.txt"
    src.write_text(kc.dump_text(db, "x"), encoding="ascii")
    g0, g1 = db.games[0].name, db.games[1].name
    rows = lambda name, keys: {"games": [{"kai_name": name, "products": keys, "how": "exact", "jhl_only": False}]}
    (tmp_path / "k1.json").write_text(json.dumps(rows(g0, ["T-1G"])), encoding="utf-8")
    (tmp_path / "k2.json").write_text(json.dumps(rows(g1, ["T-1G", "T-2G"])), encoding="utf-8")
    recs, origin = cp.layered_records([(src, tmp_path / "k1.json"), (src, tmp_path / "k2.json")])
    assert origin == {"T-1G": 0, "T-2G": 1}
    assert recs["T-1G"] == cp.record_from_kai(db, db.games[0], False)


def test_strict_a_proved_game_keeps_only_its_proved_keys():
    """every CRC proved by a disc: the title's other keys (other builds, other regions) are dropped"""
    db, gamesdb = _synthetic_collision_db(name_a="Widget Deluxe", name_b="Qqzz")
    from omsat.gamesdb import GameRecord, write_gamesdb
    gamesdb = write_gamesdb([GameRecord("T-99999G", "Widget Deluxe", region_flags=1),
                             GameRecord("T-99999H", "Widget Deluxe", region_flags=4)], ["Misc"], {}, 20261120)
    km = kc.build_keymap(db, gamesdb, crc_discs={"discs": [{"crc": "11111111", "product": "T-99999H", "area": "U"}]})
    a = km["games"][0]
    assert a["products"] == ["T-99999H"] and a["dropped_title_keys"] == ["T-99999G"]


def test_strict_no_more_title_keys_than_unproved_crcs():
    db, _ = _synthetic_collision_db(name_a="Widget Deluxe", name_b="Qqzz")
    from omsat.gamesdb import GameRecord, write_gamesdb
    gamesdb = write_gamesdb([GameRecord("T-99999G", "Widget Deluxe", region_flags=1),
                             GameRecord("T-99999H", "Widget Deluxe", region_flags=4)], ["Misc"], {}, 20261120)
    a = kc.build_keymap(db, gamesdb)["games"][0]                  # one CRC, two title keys: neither is proved
    assert a["how"] == "unmatched" and a["products"] == [] and a["dropped_title_keys"] == ["T-99999G", "T-99999H"]
