"""omsat.cheatjhlset: which JHL-run games have cheats the immediate JHL arm (c39b14a) cannot serve."""
from omsat import cheatpak as cp
from omsat import cheatjhlset as cj


def rec(master, *codes):
    return cp.Record(master, 0xC305, cp.G_MASTER | cp.G_CWX, 0x06002800, 39,
                     [cp.Cheat(f"C{i}", 0, [c]) for i, c in enumerate(codes)])


def test_the_three_cases():
    recs = {"T-1G": rec(0x060B6C12, (0x06070000, 1, 1), (0x06070004, 2, 0)),   # JHL-required, a one-shot: listed
            "T-2G": rec(0x06000914, (0x06070000, 1, 1)),         # multi-disc, dispatcher master, no one-shot: not
            "T-3G": rec(0x060B6C12, (0x06070000, 1, 1)),         # CWX-only game, game-code master: not (runs CWX)
            "T-4G": rec(0x06000914, (0x06070000, 9, 0), (0x06070002, 1, 1))}   # multi-disc, one one-shot: listed
    out = cj.classify(recs, jhl_required={"T-1G"}, multi_disc={"T-2G", "T-4G"}, cwx_rows={"T-3G"}, pergame_jhl=set())
    assert out["denominator"] == {"records": 4, "jhl_run_games": 3}
    assert [(r["key"], r["why"]) for r in out["need_deferred"]] == [("T-1G", "one-shot 00 x 1"),
                                                                    ("T-4G", "one-shot 00 x 1")]
    assert out["immediate_ok"] == 1


def test_a_multi_disc_set_with_an_explicit_cwx_row_runs_cwx():
    recs = {"T-5G": rec(0x060B6C12, (0x06070000, 1, 1))}
    out = cj.classify(recs, jhl_required=set(), multi_disc={"T-5G"}, cwx_rows={"T-5G"}, pergame_jhl=set())
    assert out["denominator"]["jhl_run_games"] == 0 and out["need_deferred"] == []


def test_a_users_pergame_jhl_choice_counts():
    recs = {"T-6G": rec(0x060B6C12, (0x06070000, 9, 0))}
    out = cj.classify(recs, jhl_required=set(), multi_disc=set(), cwx_rows=set(), pergame_jhl={"T-6G"})
    assert [r["key"] for r in out["need_deferred"]] == ["T-6G"]


def test_a_game_code_master_runs_under_jhl():
    """0.2: the JHL arm takes 0x06000914 and trapa #7 for every record (chkai.h OM_CHK_JHL_*)"""
    out = cj.classify({"T-8G": rec(0x060B6C12, (0x06070000, 1, 1))}, jhl_required={"T-8G"}, multi_disc=set(),
                      cwx_rows=set(), pergame_jhl=set())
    assert out["need_deferred"] == [] and out["immediate_ok"] == 1


def test_no_master_uses_the_default_one_in_the_dispatcher():
    r = cp.Record(0, 0, 0, 0, 0, [cp.Cheat("U", 0, [(0x06070000, 1, 1)])])
    out = cj.classify({"T-7G": r}, jhl_required={"T-7G"}, multi_disc=set(), cwx_rows=set(), pergame_jhl=set())
    assert out["need_deferred"] == [] and out["immediate_ok"] == 1
