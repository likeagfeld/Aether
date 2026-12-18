"""omsat.ercheats: the erings emulator's per-product Saturn cheat lists into CHEATS.PAK."""
import json

import pytest

from omsat import archeats as ar, cheatpak as cp, ercheats as er, kaicheats as kc
from omsat.gamesdb import GameRecord


def test_to_cht_and_convert():
    txt = json.dumps({"serial": "T-8103H", "master_code": "F6000914 C305\nB6002800 0000", "cheats": [
        {"name": "Infinite Health P1", "code": "160BDB70 00A1"},
        {"name": "25% Energy P1", "code": "D60BDB70 00A6\n160BDB70 0029"},       # a conditional: dropped, counted
        {"name": "Pick", "code": "160BDB70 00??"}]})                           # a placeholder: dropped, counted
    c = ar.convert(ar.parse_cht(er.to_cht(txt)))
    assert c.master == (0x06000914, 0xC305) and c.location == 0x06002800
    assert [(x.name, x.codes) for x in c.cheats] == [("Infinite Health P1", [(0x060BDB70, 0x00A1, 1)])]
    assert c.dropped == {"conditional": 1, "placeholder": 1}


def test_map_is_strict():
    recs = [GameRecord("T-8103H", "Mortal Kombat II", region_flags=4),
            GameRecord("T-11502H-50", "3D Lemmings", region_flags=8)]
    raw = {"T-8103H.json": json.dumps({"serial": "T-8103H"}), "T-11502H-5.json": json.dumps({"serial": "T-11502H-5"}),
           "T-8103.json": json.dumps({"serial": "T-8103"})}
    km = er.map_files(raw, recs, {})["files"]
    assert km["T-8103H.json"]["key"] == "T-8103H"                   # the disc's own product: its own key
    assert km["T-11502H-5.json"]["key"] == "T-11502H-50"             # the IP.BIN field's 10-character cut of the key
    assert km["T-8103.json"]["key"] is None                         # a prefix: another region's disc, not mapped


def test_sources_are_pinned():
    src = er.load_sources()
    assert src["commit"] == er.COMMIT and len(src["files"]) == 377
    km = json.loads(er.KEYMAP_PATH.read_text(encoding="utf-8"))
    assert set(km["files"]) == {f["name"] for f in src["files"]}


def test_committed_pak_has_every_public_source():
    a, extra = ar.cached_files(), kc.extra_sources()
    if a is None or extra is None:
        pytest.skip("the public lists are not cached here (omsat.archeats / ghcheats / ercheats fetch)")
    data = cp.build_from_layers(kc.PAK_LAYERS, a, json.loads(ar.KEYMAP_PATH.read_text(encoding="utf-8")),
                                kc.PAK_AR_ONLY_NEW, extra=extra)
    assert kc.PAK_PATH.read_bytes() == data
