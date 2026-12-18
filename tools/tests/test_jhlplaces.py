"""omsat.cheatpak's JHL places (tools/data/cheats/jhl_places.json, the emulator sweep's verdicts): a Kai spot verified
under JHL gets G_LOCJHL; a measured spot becomes the record's location with G_LOCJHL (and Kai's default master when
the record has none, as the console's om_chk_default_master would give it); guard-only and default games are left
as they are; a spot the launcher's place rule refuses is an error, never shipped."""
import json

import pytest

from omsat import cheatpak as cp
from omsat import kaicheats as kc
from omsat.binfmt import FormatError


def rec(loc=0x06002800, master=0x06000914, flags=cp.G_MASTER | cp.G_CWX, cache4=4):
    return cp.Record(master, 0xC305, flags, loc, cache4, [cp.Cheat("A", 0, [(0x06070000, 1, 1)])])


def places(**games):
    return {"version": 1, "games": games}


def test_each_result_kind():
    recs = {"K1": rec(0x06000B00), "K2": rec(0), "K3": rec(0, master=0, flags=0, cache4=0), "K4": rec(0),
            "K5": rec(0x06002800)}
    cp.apply_jhl_places(recs, places(
        K1={"result": "kai-spot", "location": "06000B00"},
        K2={"result": "measured", "location": "060C1000"},
        K3={"result": "measured", "location": "060A2000"},
        K4={"result": "guard-only"},
        K5={"result": "default-ok"},
        K9={"result": "measured", "location": "060C1000"}))          # no such record (an AR-only build): skipped
    assert (recs["K1"].location, recs["K1"].flags) == (0x06000B00, cp.G_MASTER | cp.G_CWX | cp.G_LOCJHL)
    assert (recs["K2"].location, recs["K2"].flags, recs["K2"].cache4) == (
        0x060C1000, cp.G_MASTER | cp.G_CWX | cp.G_LOCJHL, 8)          # 400 B verified: room for the 30 codes
    assert (recs["K3"].master_addr, recs["K3"].master_value, recs["K3"].location, recs["K3"].flags,
            recs["K3"].cache4) == (0x06000914, 0xC305, 0x060A2000, cp.G_MASTER | cp.G_CWX | cp.G_LOCJHL, 8)
    assert (recs["K4"].location, recs["K4"].flags) == (0, cp.G_MASTER | cp.G_CWX)
    assert (recs["K5"].location, recs["K5"].flags) == (0x06002800, cp.G_MASTER | cp.G_CWX)


@pytest.mark.parametrize("loc", ["06002800", "06009800", "060FFF00", "06030002", "00240000", "06000300", "06000880",
                                 "0606FF00"])
def test_a_spot_the_launcher_refuses_is_an_error(loc):
    # the stub, the hook's staging, past HWRAM, unaligned, LWRAM, the vectors, over the master word, over a code
    with pytest.raises(FormatError):
        cp.apply_jhl_places({"K": rec(0)}, places(K={"result": "measured", "location": loc}))


def test_a_kai_spot_that_is_not_the_records_is_an_error():
    with pytest.raises(FormatError):
        cp.apply_jhl_places({"K": rec(0x06000B00)}, places(K={"result": "kai-spot", "location": "06072000"}))


def test_a_game_code_master_takes_a_place_too():
    """0.2: under JHL the arm is 0x06000914 / trapa #7 whatever the record's master; CWX keeps the record's"""
    recs = {"K": rec(0, master=0x060B6C12)}
    cp.apply_jhl_places(recs, places(K={"result": "measured", "location": "060C1000"}))
    assert (recs["K"].master_addr, recs["K"].location) == (0x060B6C12, 0x060C1000)


def test_the_committed_pak_carries_every_stamp():
    """the repo's CHEATS.PAK, rebuilt by `python -m omsat.kaicheats pak`, has each jhl_places.json spot"""
    data = json.loads(cp.JHL_PLACES_PATH.read_text(encoding="utf-8"))
    recs = cp.read_pak(kc.PAK_PATH.read_bytes())
    stamped = {k for k, r in recs.items() if r.flags & cp.G_LOCJHL}
    want = {k for k, g in data["games"].items() if g["result"] in ("kai-spot", "measured")}
    assert stamped == want
    for k in want:
        assert recs[k].location == int(data["games"][k]["location"], 16), k


def test_a_card_update_carries_the_stamp():
    """merge: the shipped record's location and flags win over the card's older copy (the user's ticks carry)"""
    old = {"K": rec(0)}
    old["K"].cheats[0].flags |= cp.C_ON
    new = {"K": rec(0)}
    cp.apply_jhl_places(new, places(K={"result": "measured", "location": "060C1000"}))
    merged = cp.read_pak(cp.merge(cp.write_pak(old), cp.write_pak(new))[0])["K"]
    assert (merged.location, merged.flags & cp.G_LOCJHL, merged.cheats[0].flags & cp.C_ON) == (0x060C1000,
                                                                                               cp.G_LOCJHL, cp.C_ON)
