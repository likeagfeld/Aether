"""omsat.archeats: the public Action Replay lists (libretro-database cht/Sega - Saturn, CC-BY-SA-4.0) into CHEATS.PAK."""
from __future__ import annotations

import json

import pytest

from omsat import archeats as ar, cheatpak as cp, kaicheats as kc
from omsat.dbextra import DatGame
from omsat.gamesdb import GameRecord


def test_parse_and_tokens():
    rows = ar.parse_cht('cheats = 2\n\ncheat0_desc = "Master Code"\ncheat0_code = "F6000914+C305+B6002800+0000"\n'
                        'cheat0_enable = false\n\ncheat1_desc = "Lives"\ncheat1_code = "160be50a000a"\n')
    assert rows == [("Master Code", "F6000914+C305+B6002800+0000"), ("Lives", "160be50a000a")]
    assert ar.tokens("160BE50A000A") == [("160BE50A", "000A")]
    assert ar.tokens("1607EAAE+0318+36070000+0005") == [("1607EAAE", "0318"), ("36070000", "0005")]
    assert ar.tokens("160CE42+0001") is None and ar.tokens("") is None and ar.tokens("16070730+0000.00") is None


def test_convert_types_and_drops():
    c = ar.convert([("Master Code", "F6000914+C305+B6002800+0000"),
                    ("Energy", "1607EAAE+0318"),
                    ("Byte", "36070001+0063"),
                    ("Cond", "D60723A2+0200+160723A2+0080"),    # AR's "if equal, the next code": not Kai's 0x0D
                    ("Pick", "1607886A+000?"),
                    ("Typo", "06048072+0005"),                  # no such cart type (a typo of 1? cannot be told)
                    ("Big byte", "36070001+0163"),
                    ("Odd", "16070001+0001"),                  # the editor's rule: 16-bit needs an even address
                    ("Boot area", "16001000+0001"),            # the editor's rule: BIOS/boot area (0.2: below 0x06002D48)
                    ("A name much longer than thirty characters", "16070010+0001")])
    assert c.master == (0x06000914, 0xC305) and c.location == 0x06002800
    assert [(x.name, x.codes) for x in c.cheats] == [("Energy", [(0x0607EAAE, 0x0318, 1)]),
                                                     ("Byte", [(0x06070001, 0x63, 3)]),
                                                     ("A name much longer than thirty", [(0x06070010, 1, 1)])]
    assert c.dropped == {"conditional": 1, "placeholder": 1, "type 0": 1, "8-bit value over FF": 1, "editor:odd": 1,
                         "editor:guard": 1}
    assert c.cut_names == 1


def test_code_ok_mirrors_the_editor():
    assert ar.code_ok(0x06070000, 1) is None and ar.code_ok(0x00200000, 1) is None
    assert ar.code_ok(0x06070001, 3) is None and ar.code_ok(0x06070001, 1) == "odd"
    assert ar.code_ok(0x06002600, 1) == "blob" and ar.code_ok(0x06001000, 1) == "guard"
    assert ar.code_ok(0x02000000, 1) == "range" and ar.code_ok(0x06070000, 2) == "cmd"


def _dat(*rows):
    return [DatGame(n, a, s, None) for n, a, s in rows]


def test_map_is_strict_by_region():
    recs = [GameRecord("81200", "Daytona USA", region_flags=4), GameRecord("81606", "Daytona USA", region_flags=4),
            GameRecord("T-1G", "Gex", region_flags=4), GameRecord("T-1G-50", "Gex", region_flags=8),
            GameRecord("81036", "CK2", region_flags=4)]
    dat = _dat(("Daytona USA (USA)", "U", "81200"), ("Daytona USA (USA) (Rev A)", "U", "81606"),
               ("Gex (USA)", "U", "T-1G"), ("Gex (Europe)", "E", "T-1G-50"),
               ("Horde, The (USA)", "U", "T-9H"), ("Clockwork Knight 2 (USA, Brazil)", "UB", "81036"))
    km = ar.map_files(["Daytona USA (USA).cht", "Gex (USA).cht", "Gex.cht", "Horde The (USA).cht",
                       "Clockwork Knight 2 (USA).cht"], dat, recs, {})["files"]
    assert km["Gex (USA).cht"]["key"] == "T-1G"                       # only the USA disc, never the EUR one
    assert km["Daytona USA (USA).cht"]["key"] is None                 # two USA discs: which one is not said
    assert km["Gex.cht"]["key"] is None                               # no region named: not mapped
    assert km["Horde The (USA).cht"]["key"] is None and "names no GAMES.DB game" in km["Horde The (USA).cht"]["why"]
    assert km["Clockwork Knight 2 (USA).cht"]["key"] == "81036"       # the USA disc is the (USA, Brazil) one


def test_merge_dedupes_and_keeps_kai_records():
    kai = cp.Record(0x06000914, 0xC305, cp.G_MASTER | cp.G_CWX, 0x06002800, 39,
                    [cp.Cheat("Kai Lives", 0, [(0x06070000, 3, 1)])])
    files = {"A (USA).cht": 'cheat0_desc = "Lives"\ncheat0_code = "16070000+0003"\n'
                            'cheat1_desc = "Time"\ncheat1_code = "16070010+0063"\n',
             "B (USA).cht": 'cheat0_desc = "M"\ncheat0_code = "F6000924+C305"\ncheat1_desc = "X"\ncheat1_code = '
                            '"16070020+0001"\n',
             "C (USA).cht": 'cheat0_desc = "X"\ncheat0_code = "16070030+0001"\n'}
    km = {"files": {"A (USA).cht": {"key": "KA"}, "B (USA).cht": {"key": "KB"}, "C (USA).cht": {"key": "KC"}}}
    recs = {"KA": kai}
    rep = ar.merge_into(recs, files, km)
    assert [c.name for c in recs["KA"].cheats] == ["Kai Lives", "Time"]          # the same code lines: once
    assert (recs["KA"].master_addr, recs["KA"].location) == (0x06000914, 0x06002800)
    assert (recs["KB"].master_addr, recs["KB"].master_value, recs["KB"].flags) == (0x06000924, 0xC305,
                                                                                    cp.G_MASTER | cp.G_CWX)
    assert recs["KC"].flags == 0 and rep["no_master"] == ["KC"]                  # no master in the list
    assert rep["cheats_dup"] == 1 and rep["keys_new"] == 2 and rep["keys_added_to"] == 1
    recs = {"KA": cp.Record(0x06000914, 0xC305, cp.G_MASTER, 0x06002800, 39, [cp.Cheat("K", 0, [(0x06070000, 3, 1)])])}
    ar.merge_into(recs, files, km, only_new=True)
    assert [c.name for c in recs["KA"].cheats] == ["K"] and set(recs) == {"KA", "KB", "KC"}


def test_sources_are_pinned():
    src = ar.load_sources()
    assert src["commit"] == ar.COMMIT and src["dir"] == ar.SUBDIR
    assert len(src["files"]) == 192 and all(len(f["sha256"]) == 64 for f in src["files"])
    km = json.loads(ar.KEYMAP_PATH.read_text(encoding="utf-8"))
    assert set(km["files"]) == {f["name"] for f in src["files"]}
    assert all(r["key"] or r["why"] for r in km["files"].values())


def test_committed_pak_is_kai_then_the_public_lists():
    files = ar.cached_files()
    if files is None:
        pytest.skip("the public AR files are not cached here (python -m omsat.archeats fetch)")
    km = json.loads(ar.KEYMAP_PATH.read_text(encoding="utf-8"))
    recs = cp.read_pak(kc.PAK_PATH.read_bytes())
    kai = cp.layered_records(kc.PAK_LAYERS)[0]
    req = cp.load_required()["games"]
    for k, r in kai.items():                            # Kai's own list first, as Kai shows it (never grouped)
        if k in req:                                    # 0.2: but a required row first, in place of its own copy
            r = cp.apply_required(r, req[k])
        assert recs[k].cheats[:len(r.cheats)] == r.cheats, k
    base = cp.read_pak(cp.build_from_layers(kc.PAK_LAYERS, files, km, kc.PAK_AR_ONLY_NEW))

    def lines(r):                                       # every code set a record arms: its cheats' and variants'
        out = set()
        for c in r.cheats:
            out.add(tuple(c.codes))
            for _, fs in c.variants or []:
                out.add(tuple((a, v, cmd) for (a, v), (_, _, cmd) in zip(fs, c.codes)))
        return out
    for k, r in base.items():                           # the libretro lists' cheats are all in (as cheats or variants)
        if k not in cp.BUILD_REPORT["dropped"]:
            assert lines(r) <= lines(recs[k]), k


def test_shipped_records_leave_room_for_the_users_own():
    recs = cp.read_pak(kc.PAK_PATH.read_bytes())
    assert all(len(r.cheats) <= ar.SHIP_MAX_CHEATS and sum(len(c.codes) for c in r.cheats) <= ar.SHIP_MAX_CODES
               for r in recs.values())


def test_a_zero_modifier_is_a_placeholder():
    c = ar.convert([("Experience Modifier", "30202D3A+0000"), ("Level Modifier", "160366B2+0063"),
                    ("Infinite HP", "16070000+0000")])
    assert [x.name for x in c.cheats] == ["Level Modifier", "Infinite HP"] and c.dropped == {"zero modifier": 1}


def test_names_are_cleaned_and_a_stated_zero_is_kept():
    c = ar.convert([("Infinite HP \t(Hero)", "16070000+0063"), ("Damage Modifier (0)", "16070002+0000"),
                    ("Speed Modifier (00-03)", "16070004+0000"), ("Café ‘Max’", "16070006+0001")])
    assert [x.name for x in c.cheats] == ["Infinite HP (Hero)", "Damage Modifier (0)", "Cafe 'Max'"]
    assert c.dropped == {"zero modifier": 1} and c.cleaned_names == 2   # a range is a choice: still a placeholder
