"""0.2: required cheats (cheatpak.C_REQ, tools/data/cheats/required.json): Panzer Dragoon Saga's cartridge-check bypass
ships as a row the launcher arms first whenever any other cheat of the game is on (menu/launcher/chkai.c), never on its
own and never the user's to switch. The editor's rule (om_chk_code_ok) now refuses only up to the IGR stub's end
(0x06002D48): the IP's own code past it is the game's."""
from pathlib import Path

import pytest

from omsat import archeats as ar
from omsat import cheatpak as cp
from omsat.binfmt import FormatError

PAK = Path(__file__).resolve().parents[1] / "data" / "cheats" / "CHEATS.PAK"
PDS = {"81307": 0x06002EB0, "MK81307-50": 0x06002EB0, "GS-9076": 0x06002ED0}
# the "enable code (must be on)" rows (the user's decision (a), 2026-11-30): key -> the required row's codes
GH, NHL, OWI, WING, VG = (0x06033C60, 0x270F, 0x0D), (0x06043888, 0x414E, 0x0D), (0x0602A83C, 0x9881, 0x0D),     (0x06010004, 0xDF27, 0x0D), (0x0600BC4E, 0x0009, 0x00)
ENABLE = {
    "81035": [GH], "MK81035-50": [GH], "81102": [NHL], "MK81102-50": [NHL], "T-15908H": [OWI],
    "T-5017H": [(0x06010048, 0x0000, 0x0D)], "T-31505G": [(0x06020000, 0x68F6, 0x0D)],
    "MK81062-50": [(0x06040000, 0x6242, 0x0D)],
    "610-6166-25": [(0x060FEF58, 0x0608, 0x0D), (0x060FEF54, 0x0000, 0x03)],
    "MK610-6288G": [(0x060FEF5C, 0x0608, 0x0D), (0x060FEF58, 0x0000, 0x03)],
    "T-14423G": [(0x06006000, 0x19D5, 0x0D)], "T-32502G": [(0x0606AF82, 0xFF7F, 0x0D)],
    "81105": [VG], "GS-9002": [VG], "MK81024-50": [WING], "GS-9038": [WING], "81005": [(0x0601EDCE, 0x0009, 0x00)],
}


def test_code_ok_refuses_only_ours_and_the_bios():
    assert ar.code_ok(0x06002D46, 1) == "blob" and ar.code_ok(0x06002D47, 3) == "blob"
    assert ar.code_ok(0x06002D48, 1) is None and ar.code_ok(0x06002EB0, 1) is None
    assert ar.code_ok(0x06002ED0, 1) is None and ar.code_ok(0x06003FFE, 1) is None
    assert ar.code_ok(0x06001000, 1) == "guard" and ar.code_ok(0x06000914, 1) == "guard"


def _rec(*cheats):
    return cp.Record(0x06000914, 0xC305, cp.G_MASTER | cp.G_CWX, 0x06002800, 8, list(cheats))


ENTRY = {"name": "Required: bypass check", "codes": [["06002EB0", "0009", "01"]], "drop": [["06002ED0", "0009", "01"]]}


def test_apply_puts_it_first_and_drops_the_source_rows():
    r = _rec(cp.Cheat("Infinite HP", 0, [(0x0604A6CC, 0x270F, 1)]),
             cp.Cheat("Bypass Error Message for USA/", 0, [(0x06002EB0, 9, 1)]),
             cp.Cheat("Bypass Error Message for JAP ", 0, [(0x06002ED0, 9, 1)]))
    g = cp.apply_required(r, ENTRY)
    assert [(c.name, c.flags, c.codes) for c in g.cheats] == [
        ("Required: bypass check", cp.C_REQ, [(0x06002EB0, 9, 1)]), ("Infinite HP", 0, [(0x0604A6CC, 0x270F, 1)])]
    assert cp.apply_required(g, ENTRY) == g                      # again: no change
    assert cp.decode_record(cp.encode_record(g)) == g


def test_apply_keeps_an_effect_cheat_that_writes_the_gates_word():
    """Guardian Heroes (USA): the enable code waits on 06033C60 (0D) and "Max HP" writes that word (01): only a row
    with the required row's very code (address, value and command) is the source's copy"""
    entry = {"name": "Required: enable code", "codes": [["06033C60", "270F", "0D"]]}
    r = _rec(cp.Cheat("Enable Code", cp.C_ON, [GH]), cp.Cheat("Max HP", 0, [(0x06033C60, 0x270F, 1)]),
             cp.Cheat("Unl HP for P1", 0, [(0x06033C5E, 0x270F, 1), (0x06033C60, 0x270F, 1)]))
    g = cp.apply_required(r, entry)
    assert [(c.name, c.flags) for c in g.cheats] == [("Required: enable code", cp.C_REQ), ("Max HP", 0),
                                                     ("Unl HP for P1", 0)]


def test_a_required_row_is_never_the_users_or_a_heading():
    for bad in (cp.C_REQ | cp.C_USER, cp.C_REQ | cp.C_HEADER):
        with pytest.raises(FormatError):
            cp.encode_record(_rec(cp.Cheat("R", bad, [(0x06002EB0, 9, 1)] if not bad & cp.C_HEADER else [])))


def test_merge_keeps_it_required_and_off():
    new = cp.apply_required(_rec(cp.Cheat("Infinite HP", 0, [(0x0604A6CC, 0x270F, 1)])), ENTRY)
    old = _rec(cp.Cheat("Required: bypass check", cp.C_ON, [(0x06002EB0, 9, 1)]),
               cp.Cheat("Infinite HP", cp.C_ON, [(0x0604A6CC, 0x270F, 1)]),
               cp.Cheat("MY BYPASS", cp.C_USER | cp.C_ON, [(0x06002EB0, 9, 1)]))
    m, fitted = cp.merge_record(old, new)
    assert fitted
    assert [(c.name, c.flags) for c in m.cheats] == [("Required: bypass check", cp.C_REQ), ("Infinite HP", cp.C_ON),
                                                     ("MY BYPASS", cp.C_USER | cp.C_ON)]


def test_the_shipped_file_names_each_pds_region_and_each_enable_code():
    req = cp.load_required()["games"]
    assert set(req) == set(PDS) | set(ENABLE)
    for k, a in PDS.items():
        assert [int(x[0], 16) for x in req[k]["codes"]] == [a]
    for k, codes in ENABLE.items():
        assert req[k]["name"] == "Required: enable code"
        assert [tuple(int(x, 16) for x in row) for row in req[k]["codes"]] == codes
        assert all(ar.code_ok(a, cmd) is None for a, _, cmd in codes)


def test_an_update_turns_the_cards_enable_code_into_the_required_row():
    """the card's Kai row ("Enable Code", 0D, on by default) gives way to the required row, off; nothing else moves"""
    old = _rec(cp.Cheat("Enable Code", cp.C_ON, [GH]), cp.Cheat("Infinite HP", cp.C_ON, [(0x0604A6CC, 0x270F, 1)]))
    new = cp.apply_required(_rec(cp.Cheat("Enable Code", cp.C_ON, [GH]),
                                 cp.Cheat("Infinite HP", 0, [(0x0604A6CC, 0x270F, 1)])),
                            {"name": "Required: enable code", "codes": [["06033C60", "270F", "0D"]]})
    m, fitted = cp.merge_record(old, new)
    assert fitted
    assert [(c.name, c.flags, c.codes) for c in m.cheats] == [("Required: enable code", cp.C_REQ, [GH]),
                                                              ("Infinite HP", cp.C_ON, [(0x0604A6CC, 0x270F, 1)])]


def test_the_repo_pak_ships_them():
    recs = cp.read_pak(PAK.read_bytes())
    for k, codes in ENABLE.items():
        r = recs[k]
        assert (r.cheats[0].name, r.cheats[0].flags, r.cheats[0].codes) == ("Required: enable code", cp.C_REQ, codes)
        assert not any(x in codes for c in r.cheats[1:] for x in c.codes)
    for k, a in PDS.items():
        r = recs[k]
        assert (r.cheats[0].name, r.cheats[0].flags, r.cheats[0].codes) == ("Required: bypass check", cp.C_REQ,
                                                                            [(a, 9, 1)])
        assert r.flags & cp.G_MASTER
        assert not any(x[0] in (0x06002EB0, 0x06002ED0) for c in r.cheats[1:] for x in c.codes)
    assert sorted(k for k, r in recs.items() if any(c.flags & cp.C_REQ for c in r.cheats)) == sorted({**PDS, **ENABLE})
