"""CHEATS.PAK version 3's variant cheats (omsat.cheatvar, cheatpak's pool): a family or ladder of public cheats as one
cheat with its variants, the chosen one armed; round trips, 0.1 / v2 files, the card-update merge, the ship caps."""
from __future__ import annotations

import struct

import pytest

from omsat import cheatpak as cp
from omsat import cheatvar as cv
from omsat.binfmt import FormatError, crc32

GENERALS = ["Fiina", "Goldark", "Wein", "Leon", "Gilbert", "Teiris", "Mikhal", "Junon"]


def rec(*cheats):
    return cp.Record(0x06000914, 0xC305, cp.G_MASTER | cp.G_CWX, 0x06002800, 39, list(cheats))


def c(name, codes, flags=0):
    return cp.Cheat(name, flags, list(codes))


def dragon_force():
    """Dragon Force's shape: one name per general, an address each; erings names the general for the same codes"""
    cheats = [c("Unl Awards", [(0x002084E8, 1, 1), (0x002EA13E, 1, 1)])]
    aliases = {}
    for i, g in enumerate(GENERALS):
        codes = [(0x00202A18 + 0x50 * i, 9, 3)]
        cheats.append(c("Infinite Archer's", codes))
        aliases[tuple(codes)] = [f"Unlimited Archers for {g}"]
    for i in range(len(GENERALS)):
        cheats.append(c("Infinite HP", [(0x0020110C + 0x54 * i, 0x3E7, 1), (0x0020110E + 0x54 * i, 0x3E7, 1)]))
    return rec(*cheats), aliases


def test_dragon_force_groups_with_its_generals_named_and_round_trips():
    r, aliases = dragon_force()
    g = cv.group_record(r, aliases)
    assert [x.name for x in g.cheats] == ["Unl Awards", "Unlimited Archers", "Infinite HP"]
    arch = g.cheats[1]
    assert [lb for lb, _ in arch.variants] == GENERALS                 # the names erings gives, not made up
    assert arch.ticks == [False] * 8 and arch.codes == [(0x00202A18, 9, 3)]
    hp = g.cheats[2]
    assert [lb for lb, _ in hp.variants] == [None] * 8                 # nothing tells them apart: numbered 1..8
    data = cp.write_pak({"T-12703H": g})
    assert struct.unpack_from(">H", data, 8)[0] == 3
    back = cp.read_pak(data)["T-12703H"]
    assert back == g
    assert back.cheats[2].variants[5][1] == [(0x0020110C + 0x54 * 5, 0x3E7), (0x0020110E + 0x54 * 5, 0x3E7)]


def test_a_ladder_is_one_cheat_and_ticked_variants_arm_their_codes():
    r = rec(c("Player 1 is Ryu", [(0x0604F626, 0x0000, 1)]), c("Unl Money", [(0x0602F0AE, 0xFFFF, 1)]),
            c("Player 1 is Ken", [(0x0604F626, 0x0100, 1)]), c("Player 1 is Sagat", [(0x0604F626, 0x0B00, 1)], cp.C_ON))
    g = cv.group_record(r)
    assert [x.name for x in g.cheats] == ["Player 1", "Unl Money"]
    p1 = g.cheats[0]
    assert [lb for lb, _ in p1.variants] == ["Ryu", "Ken", "Sagat"]
    assert p1.flags & cp.C_ON and p1.ticks == [False, False, True] and p1.codes == [(0x0604F626, 0, 1)]
    assert cp.armed_codes(p1) == [(0x0604F626, 0x0B00, 1)]           # the one that was on
    cp.tick(p1, 1, True)
    assert cp.armed_codes(p1) == [(0x0604F626, 0x0100, 1), (0x0604F626, 0x0B00, 1)]
    back = cp.read_pak(cp.write_pak({"K": g}))["K"]
    assert back.cheats[0].ticks == [False, True, True] and back.cheats[0].codes == [(0x0604F626, 0, 1)]
    cp.tick(back.cheats[0], 1, False)
    cp.tick(back.cheats[0], 2, False)
    assert not back.cheats[0].flags & cp.C_ON and cp.armed_codes(back.cheats[0]) == []


def test_headers_and_user_cheats_are_never_grouped():
    r = rec(c("P1", [], cp.C_HEADER), c("Max HP", [(0x06010000, 99, 1)]), c("P2", [], cp.C_HEADER),
            c("Max HP", [(0x06010100, 99, 1)]),
            c("Mine", [(0x06030000, 1, 1)], cp.C_USER), c("Mine", [(0x06030002, 1, 1)], cp.C_USER))
    g = cv.group_record(r)
    assert [(x.name, x.variants is None) for x in g.cheats] == [("P1", True), ("Max HP", True), ("P2", True),
                                                                ("Max HP", True), ("Mine", True), ("Mine", True)]


def test_old_files_still_read_and_a_v3_file_without_variants_is_v2_shaped():
    plain = rec(c("A", [(0x06010000, 1, 1)], cp.C_ON))
    v3 = cp.write_pak({"K": plain})
    for ver in (1, 2):
        old = bytearray(v3)
        struct.pack_into(">H", old, 8, ver)
        assert cp.read_pak(bytes(old)) == {"K": plain}
    assert cp.encode_record(plain)[10] & cp.G_VAR == 0                 # the record itself is unchanged


def test_rejects_a_bad_pool():
    g = cv.group_record(rec(c("Player 1 is Ryu", [(0x0604F626, 0, 1)]), c("Player 1 is Ken", [(0x0604F626, 1, 1)])))
    blob = bytearray(cp.encode_record(g))

    def fix(b):
        struct.pack_into(">I", b, 0, crc32(bytes(b[4:])))
        return bytes(b)
    cp.decode_record(fix(bytearray(blob)))
    pool = cp.REC_HDR + 3 + len(g.cheats[0].name) + 8 + 2           # the pool, after the code table and its length
    lab = pool + 2 + sum(1 + len(lb) for lb in ("Ryu", "Ken"))
    tk = lab + 1 + 1 + 1                                            # nvar, kind, one mask, then the ticks byte
    assert blob[lab] == 2
    bad = bytearray(blob); bad[tk] = 0x04                           # a tick past the 2 variants
    with pytest.raises(FormatError):
        cp.decode_record(fix(bad))
    bad = bytearray(blob); bad[tk] = 0x01                           # ticked, but the row says off
    with pytest.raises(FormatError):
        cp.decode_record(fix(bad))
    bad = bytearray(blob); bad[10] &= ~cp.G_VAR                    # a variant cheat without the pool flag
    with pytest.raises(FormatError):
        cp.decode_record(fix(bad))
    with pytest.raises(FormatError):                               # a user cheat may not have variants
        u = cp.Cheat("Mine", cp.C_USER, [(0x06030000, 1, 1)])
        u.variants, u.ticks = [(None, [(0x06030000, 1)]), (None, [(0x06030002, 1)])], [False, False]
        cp.encode_record(rec(u))
    with pytest.raises(FormatError):                               # its codes must be its first variant's
        g.cheats[0].codes = [(0x0604F626, 7, 1)]
        cp.encode_record(g)


def test_update_carries_every_on_cheat_into_ticks_with_no_narrowing():
    # a 0.2 v2 card: the individual cheats, Ken AND Sagat on, and one of the user's own
    old_v2 = cp.write_pak({"K": rec(c("Player 1 is Ryu", [(0x0604F626, 0, 1)]),
                                    c("Player 1 is Ken", [(0x0604F626, 0x100, 1)], cp.C_ON),
                                    c("Player 1 is Sagat", [(0x0604F626, 0xB00, 1)], cp.C_ON),
                                    c("Mine", [(0x06030000, 1, 1)], cp.C_ON | cp.C_USER))})
    shipped = cv.group_record(rec(c("Player 1 is Ryu", [(0x0604F626, 0, 1)]),
                                  c("Player 1 is Ken", [(0x0604F626, 0x100, 1)]),
                                  c("Player 1 is Sagat", [(0x0604F626, 0xB00, 1)])))
    out, rep = cp.merge(old_v2, cp.write_pak({"K": shipped}))
    r = cp.read_pak(out)["K"]
    assert [(x.name, bool(x.flags & cp.C_ON)) for x in r.cheats] == [("Player 1", True), ("Mine", True)]
    assert r.cheats[0].ticks == [False, True, True] and rep["narrowed"] == 0
    # a v3 card; the next list reorders the variants: the same two stay ticked (by their codes)
    card = cp.write_pak({"K": r})
    nxt = cv.group_record(rec(c("Player 1 is Sagat", [(0x0604F626, 0xB00, 1)]),
                              c("Player 1 is Ryu", [(0x0604F626, 0, 1)]),
                              c("Player 1 is Ken", [(0x0604F626, 0x100, 1)])))
    out, rep = cp.merge(card, cp.write_pak({"K": nxt}))
    r2 = cp.read_pak(out)["K"]
    assert r2.cheats[0].ticks == [True, False, True] and rep["narrowed"] == 0
    out2, _ = cp.merge(out, cp.write_pak({"K": nxt}))              # merging again changes nothing
    assert cp.read_pak(out2) == cp.read_pak(out)


def test_upgrading_the_shipped_list_narrows_nothing():
    """every game of the repo's CHEATS.PAK as a v2 card would have had it -- each public cheat its own row, all on --
    updated to the v3 list: every one of those cheats is still armed (narrowed 0)"""
    from omsat import kaicheats as kc
    v3 = cp.read_pak(kc.PAK_PATH.read_bytes())
    total = 0
    for k, r in v3.items():
        flat = []
        for x in r.cheats:
            if x.variants:
                flat += [cp.Cheat(f"V{j}", cp.C_ON, cp.var_codes(x, j)) for j in range(len(x.variants))]
            elif x.codes:                                           # a required row stays one (0.2)
                flat.append(cp.Cheat(x.name, x.flags if x.flags & cp.C_REQ else cp.C_ON, list(x.codes)))
        o = cp.Record(r.master_addr, r.master_value, r.flags, r.location, r.cache4, flat)
        m, fitted = cp.merge_record(o, r)
        assert fitted, k
        assert cp.narrowed(o, m) == 0, k
        total += sum(1 for x in m.cheats if x.variants and all(x.ticks))
    assert total > 400                                              # every family fully ticked again


def test_ship_cap_keeps_room_for_50_of_the_users_cheats():
    r = rec(*[c(f"Distinct {i} {'xyz' * (i % 5)}"[:30], [(0x06010000 + 4 * i, i, 1)]) for i in range(300)])
    for i, x in enumerate(r.cheats):
        x.name = f"Item {chr(65 + i % 26)}{chr(65 + i // 26 % 26)} {'Q' * (i % 7)}".strip()
    shipped, dropped = cv.ship_cap(r)
    assert len(shipped.cheats) == cp.MAX_CHEATS - 50 and dropped == 300 - (cp.MAX_CHEATS - 50)
    for i in range(50):                                                # the user's 50, each with a code
        shipped.cheats.append(cp.Cheat("x" * 30, cp.C_USER, [(0x06070000 + 2 * i, i, 1)]))
    cp.encode_record(shipped)


def test_the_limits_agree_with_the_console_and_the_card_manager():
    """cheatpak.py, menu/src/cheatpak.h and the Card Manager's CheatPak.cs say the same limits and version"""
    import re
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    h = (root / "menu/src/cheatpak.h").read_text(encoding="utf-8")
    cs = (root / "manager/VibeMenuCardManager.Core/Formats/CheatPak.cs").read_text(encoding="utf-8")

    def c(name):
        return int(re.search(rf"#define {name}\s+(\d+)u", h).group(1))

    def s(name):
        return int(re.search(rf"\b{name} = (\d+)", cs).group(1))
    assert (c("OM_CH_MAX_CHEATS"), c("OM_CH_MAX_CODES"), c("OM_CH_MAX_POOL"), c("OM_CP_MAX_REC"), c("OM_CP_VERSION")) == \
        (cp.MAX_CHEATS, cp.MAX_CODES, cp.MAX_POOL, cp.MAX_REC, cp.VERSION)
    assert (s("MaxCheats"), s("MaxCodes"), s("MaxPool"), s("MaxRec"), s("Version")) == \
        (cp.MAX_CHEATS, cp.MAX_CODES, cp.MAX_POOL, cp.MAX_REC, cp.VERSION)


# --- review 2026-11-28 ----------------------------------------------------------------------------------------


def test_a_short_pool_is_a_format_error_not_a_crash():
    g = cv.group_record(rec(c("Player 1 is Ryu", [(0x0604F626, 0, 1)]), c("Player 1 is Ken", [(0x0604F626, 1, 1)])))
    blob = bytearray(cp.encode_record(g))
    n = len(blob)
    p = cp.REC_HDR + 3 + len(g.cheats[0].name) + 1 + 8          # the pool's u16 length, after the one code
    struct.pack_into(">H", blob, p, 2)                            # 2 bytes: the label count alone, no variant block
    blob = blob[:p + 4] + bytes(-(p + 4) % 4)
    struct.pack_into(">I", blob, 0, crc32(bytes(blob[4:])))
    assert n != len(blob)
    with pytest.raises(FormatError):
        cp.decode_record(bytes(blob))
    from omsat.binfmt import key_bytes
    data = cp.write_pak({"K": rec(c("A", [(0x06010000, 1, 1)]))})
    card = data + b"OMCT" + key_bytes("K") + struct.pack(">II", len(blob), crc32(bytes(blob))) + bytes(blob)
    out, rep = cp.merge(card, data)                               # the card update reads past it, never crashes
    assert rep["old_error"] is None and cp.read_tail(card) == [] and cp.read_pak(out) == cp.read_pak(data)


def test_a_merge_too_big_in_bytes_keeps_the_card_record():
    old = rec(*[cp.Cheat(f"MINE {i:03d} " + "X" * 20, cp.C_USER, [(0x06070000 + 2 * i, i, 1)]) for i in range(200)])
    big = cp.Cheat("Fam", 0, [(0x06010000, 0, 1)] * 2)
    big.variants = [(f"L{i:028d}", [(0x06010000 + 4 * i, i), (0x06020000 + 4 * i, i)]) for i in range(255)]
    big.ticks, big.codes = [False] * 255, [(0x06010000, 0, 1), (0x06020000, 0, 1)]
    new = rec(big)
    m, fitted = cp.merge_record(old, new)
    assert not fitted and m is old                                # over MAX_REC: the card's record as it was


def test_a_repeated_label_does_not_move_the_choice():
    v = cp.Cheat("Infinite Health", 0, [(0x06010000, 1, 1)])
    v.variants = [("Level 2", [(0x06010000, 1)]), ("Level 3", [(0x06010004, 1)]), ("Level 2", [(0x06010008, 1)])]
    v.ticks = [False] * 3
    cp.tick(v, 2, True)
    card = cp.write_pak({"K": rec(v)})
    out, _ = cp.merge(card, card)
    assert cp.read_pak(out)["K"].cheats[0].ticks == [False, False, True]   # the codes win over the first "Level 2"


def test_an_update_keeps_every_on_cheat_of_a_family():
    old = cp.write_pak({"K": rec(*[c(f"Turret {i} Invincible", [(0x06010000 + 4 * i, 1, 1)], cp.C_ON) for i in range(3)])})
    new = cp.write_pak({"K": cv.group_record(rec(*[c(f"Turret {i} Invincible", [(0x06010000 + 4 * i, 1, 1)])
                                                  for i in range(3)]))})
    out, rep = cp.merge(old, new)
    r = cp.read_pak(out)["K"]
    assert len(r.cheats) == 1 and r.cheats[0].ticks == [True, True, True] and rep["narrowed"] == 0
    assert len(cp.armed_codes(r.cheats[0])) == 3                  # all three turrets run


def test_groups_and_labels_use_the_whole_source_name():
    from omsat import archeats as ar
    conv = ar.convert([("Street Fighter II - Player 1 is Ryu", "1602AC90+0000"),
                       ("Street Fighter II - Player 1 is Ken", "1602AC90+0001"),
                       ("Street Fighter II - Player 1 is Chun-Li", "1602AC90+0002"),
                       ("Race ?? Laps", "1602B000+0000")])
    assert conv.dropped == {"placeholder name": 1}
    g = cv.group_record(rec(*conv.cheats))
    assert len(g.cheats) == 1 and [lb for lb, _ in g.cheats[0].variants] == ["Ryu", "Ken", "Chun-Li"]
    assert len(g.cheats[0].name) <= cp.MAX_NAME


def test_a_label_that_repeats_the_cheat_name_is_dropped():
    r = rec(c("Unl Energy for P1", [(0x0604C7BC, 0x90, 1)]), c("No Energy for P1", [(0x0604C7BC, 0, 1)]))
    g = cv.group_record(r)
    assert all(lb is None or lb.lower() != g.cheats[0].name.lower() for lb, _ in g.cheats[0].variants)


def test_an_item_list_is_one_cheat_whatever_its_names():
    """Panzer Dragoon Saga's shape: one-code cheats of one list writing 0x32 to their own item's place, close together"""
    names = ["Berserk Maxis", "Full Elixir", "Revive", "Antidote", "Ambrosia", "Armor Chip"]
    items = [cp.Cheat(n, 0, [(0x0604A670 + i, 0x32, 3)], src="1") for i, n in enumerate(names)]
    other = [cp.Cheat("Max Dyne", 0, [(0x0604A680, 0x63, 3)], src="1"),          # another value
             cp.Cheat("Far Item", 0, [(0x0604B000, 0x32, 3)], src="1"),          # 256 B and more away
             cp.Cheat("Other List", 0, [(0x0604A676, 0x32, 3)], src="2"),        # another list
             cp.Cheat("Two Codes", 0, [(0x0604A677, 0x32, 3), (0x0604A678, 0x32, 3)], src="1")]
    g = cv.group_record(rec(*(items + other)))
    assert [x.name for x in g.cheats] == ["Each sets 50", "Max Dyne", "Far Item", "Other List", "Two Codes"]
    v = g.cheats[0]
    assert [lb for lb, _ in v.variants] == names and v.ticks == [False] * 6
    few = cv.group_record(rec(*items[:4]))                         # 4: below the list's minimum
    assert len(few.cheats) == 4 and not any(x.variants for x in few.cheats)
    p1p2 = cv.group_record(rec(cp.Cheat("Infinite HP P1", 0, [(0x06010000, 0x63, 1)], src="1"),
                               cp.Cheat("Infinite HP P2", 0, [(0x06010010, 0x63, 1)], src="1")))
    assert len(p1p2.cheats) == 2                                   # a P1/P2 pair stays two cheats
    pl = [cp.Cheat(f"Infinite Health P{i}", 0, [(0x06010000 + 2 * i, 0x63, 1)], src="1") for i in range(1, 5)]
    pl.append(cp.Cheat("Infinite Bombs", 0, [(0x06010010, 0x63, 1)], src="1"))
    assert not any(x.name.startswith("Each sets") for x in cv.group_record(rec(*pl)).cheats)   # players' never


# --- review of the ticks, 2026-11-28 --------------------------------------------------------------------------


def _family(name, n, ticked=()):
    v = cp.Cheat(name, 0, [(0x06010000, 1, 1)])
    v.variants = [(f"L{k}", [(0x06010000 + 4 * k, 1)]) for k in range(n)]
    v.ticks = [False] * n
    for k in ticked:
        cp.tick(v, k, True)
    return v


def _armed(r):
    return sorted(x for c in r.cheats for x in cp.armed_codes(c))


def test_a_regrouped_list_ticks_only_what_the_user_had_on():
    card = cp.write_pak({"K": rec(_family("Unl HP", 4, [3]))})
    want = [(0x0601000C, 1, 1)]
    # S1: the next list adds a 5th variant; S2: renames the family; S3: splits it into cheats of their own
    s1 = _family("Unl HP", 5)
    s2 = _family("Infinite HP", 4)
    s3 = rec(*[cp.Cheat(f"HP {k}", 0, [(0x06010000 + 4 * k, 1, 1)]) for k in range(4)])
    for new in (rec(s1), rec(s2), s3):
        out, rep = cp.merge(card, cp.write_pak({"K": new}))
        assert _armed(cp.read_pak(out)["K"]) == want and rep["narrowed"] == 0


def test_an_item_list_of_zeros_is_not_made_and_labels_take_the_longer_source_name():
    zeros = [cp.Cheat(n, 0, [(0x06010000 + 2 * k, 0, 1)], src="1")
             for k, n in enumerate(["Bodychecks", "Breakaways", "Goals", "Assists", "Shots", "Saves"])]
    assert not any(c.variants for c in cv.group_record(rec(*zeros)).cheats)   # value 0: a placeholder written as 0
    names = ["Bayman", "Gen Fu", "Hayabusa", "Jann-Lee", "Kasumi"]
    items = [cp.Cheat(n, 0, [(0x06020000 + k, 9, 3)], src="1") for k, n in enumerate(names)]
    r = rec(*items)
    r.aliases = {(tuple(items[1].codes)): ["Gen Fu Extra Costumes Enabled"]}
    g = cv.group_record(r, r.aliases)
    assert [lb for lb, _ in g.cheats[0].variants][1] == "Gen Fu Extra Costumes Enabled"


def test_an_item_lists_shared_words_name_it():
    names = ["Bayman", "Gen Fu", "Hayabusa", "Jann-Lee", "Kasumi"]
    items = [cp.Cheat(n, 0, [(0x06020000 + k, 9, 3)], src="1") for k, n in enumerate(names)]
    r = rec(*items)
    r.aliases = {tuple(c.codes): [c.name + " Extra Costumes Enabled"] for c in items}
    g = cv.group_record(r, r.aliases)
    assert g.cheats[0].name == "Extra Costumes Enabled" and [lb for lb, _ in g.cheats[0].variants] == names


# --- amounts (the checklist's "x 50") -----------------------------------------------------------------------------


def _items(cmd=3, value=0x32, n=6):
    v = cp.Cheat("Have items", 0, [(0x0604A670, value, cmd)])
    v.variants = [(f"Item {k}", [(0x0604A670 + k * (1 if cmd == 3 else 2), value)]) for k in range(n)]
    v.ticks, v.amounts = [False] * n, [0] * n
    return v


def test_an_amount_round_trips_and_the_launch_writes_it():
    v = _items()
    cp.tick(v, 1, True)
    cp.tick(v, 4, True)
    v.amounts[4] = cp.AMOUNTS.index(99)
    back = cp.read_pak(cp.write_pak({"K": rec(v)}))["K"].cheats[0]
    assert back.amounts == [0, 0, 0, 0, 4, 0] and back.ticks == [False, True, False, False, True, False]
    assert cp.armed_codes(back) == [(0x0604A671, 0x32, 3), (0x0604A674, 99, 3)]   # the source's 50, then x 99


def test_an_amount_is_clamped_to_an_8_bit_code_and_refused_where_it_cannot_be():
    v = _items(value=0x05)
    for k in range(6):
        cp.tick(v, k, True)
    v.amounts = [0, 1, 2, 3, 4, 0]
    assert [x[1] for x in cp.armed_codes(v)] == [5, 1, 10, 50, 99, 5]
    assert all(x[1] <= 0xFF for x in cp.armed_codes(v))
    two = cp.Cheat("Max EXP", 0, [(0x06010000, 0xFFFF, 1), (0x06010002, 0xFFFF, 1)])
    two.variants = [(None, [(0x06010000, 0xFFFF), (0x06010002, 0xFFFF)]), (None, [(0x06010010, 0xFFFF), (0x06010012, 0xFFFF)])]
    two.ticks, two.amounts = [False, False], [0, 0]
    with pytest.raises(FormatError):                            # a two-code variant: no amounts
        cp.encode_record(rec(two))
    blob = bytearray(cp.encode_record(rec(_items())))
    i = blob.index(bytes([6, cp.K_AMOUNTS]))                    # nvar 6, kind: amounts
    blob[i + 1 + 1 + 1 + 1] = 0x05                              # past masks + ticks: an amount index 5
    struct.pack_into(">I", blob, 0, crc32(bytes(blob[4:])))
    with pytest.raises(FormatError):
        cp.decode_record(bytes(blob))


def test_an_update_carries_each_ticks_amount():
    v = _items()
    cp.tick(v, 2, True)
    v.amounts[2] = 4
    card = cp.write_pak({"K": rec(v)})
    nxt = _items()                                              # reordered: the same codes, elsewhere in the list
    nxt.variants = list(reversed(nxt.variants))
    nxt.codes = [(nxt.variants[0][1][0][0], 0x32, 3)]
    out, rep = cp.merge(card, cp.write_pak({"K": rec(nxt)}))
    m = cp.read_pak(out)["K"].cheats[0]
    assert m.ticks == [False, False, False, True, False, False] and m.amounts[3] == 4 and rep["narrowed"] == 0
    assert cp.armed_codes(m) == [(0x0604A672, 99, 3)]


def test_item_lists_of_counts_offer_amounts():
    names = ["Berserk Maxis", "Full Elixir", "Revive", "Antidote", "Ambrosia", "Armor Chip"]
    g = cv.group_record(rec(*[cp.Cheat(n, 0, [(0x0604A670 + i, 0x32, 3)], src="1") for i, n in enumerate(names)]))
    assert g.cheats[0].amounts == [0] * 6
    hp = cv.group_record(rec(*[cp.Cheat(n, 0, [(0x06010000 + 2 * i, 9999, 1)], src="1")
                               for i, n in enumerate(["Infinite Health", "Max Health", "Infinite Magic", "Max Magic", "Max Spd"])]))
    assert hp.cheats[0].amounts is None                         # 9999: not a count
    sw = cv.group_record(rec(*[cp.Cheat(n + " Extra Costumes Enabled", 0, [(0x06020000 + i, 9, 3)], src="1")
                               for i, n in enumerate(["Bayman", "Gen Fu", "Hayabusa", "Jann-Lee", "Kasumi"])]))
    assert sw.cheats[0].variants and sw.cheats[0].amounts is None   # a switch's value: no amounts


def test_a_held_one_of_or_a_stat_offers_no_amounts():
    keys = cv.group_record(rec(*[cp.Cheat(n, 0, [(0x06030000 + i, 1, 3)], src="1")
                                 for i, n in enumerate(["Meat", "Captain's Key", "Chocolate", "Mural Key", "Rope"])]))
    assert keys.cheats[0].variants and keys.cheats[0].amounts is None          # value 1: a one-of held, a flag
    stats = cv.group_record(rec(*[cp.Cheat(n, 0, [(0x06040000 + i, 99, 3)], src="1")
                                  for i, n in enumerate(["Max AGI", "Max INT", "Max LUC", "Max STR", "Max DEF"])]))
    assert stats.cheats[0].variants and stats.cheats[0].amounts is None        # a stat set to 99
    items = cv.group_record(rec(*[cp.Cheat(n, 0, [(0x06050000 + i, 99, 3)], src="1")
                                  for i, n in enumerate(["Have 99 Herb", "Have 99 HP Potion", "Have 99 Ankh",
                                                         "Have 99 Seed", "Have 99 Ring"])]))
    assert items.cheats[0].amounts == [0] * 5                                   # one "HP" label: still items
