"""omsat.igrfit: under JHL, does a game's IP leave room for the in-game reset and the cheats (menu/launcher/igrcheck.c
om_igr_place, mirrored), and the shipped per-game fact (tools/data/cheats/jhl_fit.json -> CHEATS.PAK record flags)
the menu's Launch Options read before the launch. Shapes from the 81 large IPs on the sample card (see the commit)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from omsat import cheatpak as cp  # noqa: E402
from omsat import igrfit as f  # noqa: E402
from omsat import kaicheats as kc  # noqa: E402

IP = 0x06002000


def ip(size, content_end, zero=()):
    b = bytearray(0x8000)
    for i in range(0x100, content_end):
        b[i] = 0x11 + (i & 0x3F)
    for lo, hi in zero:
        b[lo:hi] = bytes(hi - lo)
    b[0:16] = b"SEGA SEGASATURN "
    b[0xE0:0xE4] = size.to_bytes(4, "big")
    b[0x270:0x274] = (0x06000284).to_bytes(4, "big")
    return bytes(b)


def test_place_mirrors_the_launcher():
    both = f.HOOK + f.IMG + f.CHK
    assert f.place(ip(0x1800, 0x1800), both) == f.ERASE - both
    padded = ip(0x8000, 0xE4A)                                       # Mr. Bones
    assert f.place(padded, both) == f.ERASE - both
    ptr = bytearray(padded)
    ptr[0xF40:0xF44] = (0x26009000).to_bytes(4, "big")              # a long into the tail: the eraser may not stay
    assert f.place(bytes(ptr), both) == 0
    ptr[0xF40:0xF44] = (0x06003000).to_bytes(4, "big")              # Daytona's jump to its 1st Read File: fine
    assert f.place(bytes(ptr), both) == f.ERASE - both
    grandia = ip(0x7F00, 0x7F00, [(0x4DC0, 0x7010)])
    b = f.place(grandia, both)
    assert b == IP + 0x7010 - both
    assert f.place(grandia, both, (b, b + 4)) + both <= b
    gungriffon = ip(0x7C00, 0x7C00, [(0x673C, 0x673C + 580)])
    assert f.place(gungriffon, f.HOOK + f.CHK) == f.ERASE - (f.HOOK + f.CHK)
    assert f.place(gungriffon, f.HOOK + f.IMG) == 0
    assert f.place(ip(0x8000, 0x8000), f.HOOK + f.CHK) == 0          # World Series Baseball
    assert f.place(ip(0, 0xF0A), f.HOOK + f.CHK) == 0                # Rise 2: IP size 0


def test_fit_says_both_either_cheats_or_none():
    assert f.fit(ip(0x1800, 0x1800)) == "both"
    assert f.fit(ip(0x8000, 0xE4A)) == "both"
    assert f.fit(ip(0x7F00, 0x7F00, [(0x4DC0, 0x7010)])) == "both"
    assert f.fit(ip(0x7C00, 0x7C00, [(0x673C, 0x673C + 580)])) == "cheats"     # Gungriffon: the stub never fits
    assert f.fit(ip(0x7F00, 0x7F00, [(0x7000, 0x7000 + 0x700)])) == "either"  # room for one, not both
    assert f.fit(ip(0x8000, 0x8000)) == "none"
    assert f.fit(ip(0, 0xF0A)) == "none"


def test_stamp_sets_the_record_flags():
    def rec():
        return cp.Record(0x06000914, 0xC305, cp.G_MASTER | cp.G_CWX, 0, 8, [cp.Cheat("Unl", 0, [(0x06001000, 1, 1)])])
    recs = {"A": rec(), "B": rec(), "C": rec(), "D": rec(), "E": rec(), "F": rec()}
    cp.apply_jhl_fit(recs, {"games": {"A": {"fit": "none"}, "B": {"fit": "either"}, "C": {"fit": "cheats"},
                                      "D": {"fit": "both"}, "F": {"fit": "either"}, "Z": {"fit": "none"}}},
                     {"games": {"E": {"result": "vector-gone"}, "F": {"result": "vector-gone"}}})
    jhl = cp.G_JNOCH | cp.G_JONE
    assert cp.G_JNOIGR == jhl                                        # the reserved pair: no spare bit is left
    assert recs["A"].flags & jhl == cp.G_JNOCH
    assert recs["B"].flags & jhl == cp.G_JONE                        # either / or: the cheats win when on
    assert recs["C"].flags & jhl == cp.G_JNOIGR                      # the in-game reset never fits, the cheats do
    assert not recs["D"].flags & jhl
    assert recs["E"].flags & jhl == cp.G_JNOCH                       # the game resets the vectors: inert under JHL
    assert recs["F"].flags & jhl == cp.G_JNOCH                       # never read as the pair
    assert "Z" not in recs


def test_the_committed_fit_and_pak_agree():
    """every game jhl_fit.json says "none" (and every vector-gone game of jhl_places.json) carries G_JNOCH in the
    committed CHEATS.PAK, every "either" game G_JONE, every "cheats" game the pair G_JNOIGR (Gungriffon), and no other
    record either flag"""
    fit = json.loads(f.FIT_PATH.read_text(encoding="utf-8"))["games"]
    places = json.loads(cp.JHL_PLACES_PATH.read_text(encoding="utf-8"))["games"]
    recs = cp.read_pak(kc.PAK_PATH.read_bytes())
    noch = {k for k, g in fit.items() if g["fit"] == "none"} | {k for k, g in places.items()
                                                                  if g["result"] == "vector-gone"}
    one = {k for k, g in fit.items() if g["fit"] == "either"}
    noigr = {k for k, g in fit.items() if g["fit"] == "cheats"}
    jhl = cp.G_JNOCH | cp.G_JONE
    assert {k for k, r in recs.items() if r.flags & jhl == cp.G_JNOCH} == noch & set(recs)
    assert {k for k, r in recs.items() if r.flags & jhl == cp.G_JONE} == one & set(recs)
    assert {k for k, r in recs.items() if r.flags & jhl == cp.G_JNOIGR} == noigr & set(recs) == {"81046"}
    assert not set(fit) - set(recs), "a fit row with no record"


def test_measured_cwx_failures_carry_nocwx():
    """2026-11-30 (user): Saturn Bomberman (USA) 81070 and Worldwide Soccer (USA) 81105 show "CHEATS NOT SUPPORTED FOR
    THIS GAME": JHL cannot arm them (the game resets the vectors / no room in the IP) and the CWX sweep measured the
    cheats failing with a clean no-cheats control (tools/data/cheats/cwx_nocheat.json). G_NOCWX, with G_JNOCH, is
    what menu/src/cheatpak.c om_cp_notice reads as not supported on any loader."""
    def rec():
        return cp.Record(0x06000914, 0xC305, cp.G_MASTER | cp.G_CWX, 0, 8, [cp.Cheat("Unl", 0, [(0x06001000, 1, 1)])])
    recs = {"A": rec(), "B": rec()}
    cp.apply_cwx_nocheat(recs, {"games": {"A": {}, "Z": {}}})
    assert recs["A"].flags & cp.G_NOCWX and not recs["B"].flags & cp.G_NOCWX and "Z" not in recs
    pak = cp.read_pak((Path(__file__).resolve().parents[1] / "data" / "cheats" / "CHEATS.PAK").read_bytes())
    marked = {k for k, r in pak.items() if r.flags & cp.G_NOCWX}
    assert marked == {"81070", "81105"}
    assert all(pak[k].flags & cp.G_JNOCH for k in marked)
