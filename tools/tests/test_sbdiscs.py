"""omsat.sbdiscs: Aether Online discs are switchboard's own (online/), made by its mkonline.py."""
import hashlib
import json

import pytest

from omsat import sbdiscs


def test_the_list_names_every_disc_and_the_image_it_needs():
    lines = sbdiscs.listing()
    assert any(ln.startswith("SBDHL ") and "72081C65" in ln and "cf92e7e4283e4b00a74855d5ec98a35f" in ln for ln in lines)
    assert not any(ln.startswith(("SBLOBBY", "SBLINK")) for ln in lines)


def test_the_kit_builds_with_the_pinned_games_jsons_version_and_commit(tmp_path):
    """build.sh's git defaults would read this checkout (the kit's copy is inside it): SBLINK would carry Aether's commit."""
    env = sbdiscs._env(tmp_path, None)
    sb = sbdiscs.manifest()["switchboard"]
    assert (env["LOBBY_VERSION"], env["LT_COMMIT"]) == (sb["version"], sb["commit"]) == ("261231", "807eea8")


def test_make_reads_each_disc_where_mkonline_writes_it_with_mkmanifests_own_reader(tmp_path, monkeypatch):
    """switchboard 1b52444: mkonline.py writes OUT/AetherOnlineGames/<Title> (Aether)/ and mkmanifest.py reads a disc with
    read() (entry() and its FRONT=aether md5 are gone); a disc is the pin's by its one track01_md5."""
    import ast
    import re
    import subprocess
    assert sbdiscs.ONLINE == sbdiscs.ROOT / "online" and sbdiscs.MANIFEST == sbdiscs.ONLINE / "games.json"
    tools = sbdiscs.ONLINE / "tools"
    defs = {n.name for n in ast.parse((tools / "mkmanifest.py").read_text(encoding="utf-8")).body
            if isinstance(n, ast.FunctionDef)}
    card_dir = re.search(r'(?m)^CARD_DIR = "([^"]+)"', (tools / "mkonline.py").read_text(encoding="utf-8")).group(1)
    work = tmp_path / "work"
    (work / "online" / "sb" / "build").mkdir(parents=True)
    (work / "online" / "sb" / "build" / "switchboard.bin").write_bytes(b"x")
    monkeypatch.setattr(sbdiscs, "copy_tree", lambda w: w / "online")
    ran = []
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: ran.append(a[0]) or subprocess.CompletedProcess(a, 0, "made", None))
    want = sbdiscs.entry_of("SBGH")
    calls, md5s = [], [want["track01_md5"]]

    def py(sb, code, *args):
        calls.append((code, args))
        return json.dumps({k: want[k] for k in ("disc", "match_id", "method", "disc_title")} | {"track01_md5": md5s[0]})
    monkeypatch.setattr(sbdiscs, "_py", py)
    made = sbdiscs.make([("SBGH", tmp_path / "gh.cue")], tmp_path / "out", work=work)
    assert [d["track01_md5"] for d in made] == [want["track01_md5"]] and "front" not in made[0]
    code, args = calls[0]
    fn = re.search(r"mkmanifest\.(\w+)\(", code).group(1)
    assert fn in defs, "mkmanifest.%s is not in online/tools/mkmanifest.py" % fn
    assert args == (str(tmp_path / "out" / card_dir), "SBGH")
    assert ran[0][-1] == "--adapter"                   # the disc games.json lists is the one for both modems
    monkeypatch.setattr(sbdiscs, "both_modems", lambda disc: False)
    sbdiscs.make([("SBGH", tmp_path / "gh.cue")], tmp_path / "out", work=work)
    assert "--adapter" not in ran[1]
    md5s[0] = "0" * 32                                 # not the pin's: refused
    with pytest.raises(sbdiscs.DiscError, match="track01_md5"):
        sbdiscs.make([("SBGH", tmp_path / "gh.cue")], tmp_path / "out2", work=work)


def test_which_discs_are_for_both_modems():
    """by games.json's own id: a game's disc for the NetLink only, listed still, is made without --adapter"""
    import ast
    import re
    text = (sbdiscs.ONLINE / "tools" / "mkonline.py").read_text(encoding="utf-8")
    table = ast.literal_eval(re.search(r"(?ms)^ADAPTER_IDS = (\{.*?\})", text).group(1))
    for d in sbdiscs.manifest()["discs"]:
        assert sbdiscs.both_modems(d["disc"]) == (d["match_id"] is not None and d["match_id"] == table.get(d["disc"])), d["disc"]
    assert sbdiscs.both_modems("SBGH") and not sbdiscs.both_modems("SBLINK")


def test_the_kit_copies_the_switchboards_build_and_tools_and_nothing_of_aethers(tmp_path):
    dest = sbdiscs.copy_tree(tmp_path)
    assert dest == tmp_path / "online"
    for p in ("sb/build.sh", "sb/main.c", "patches/common/lsnet.h", "patches/bomberman/build.sh", "tools/mkonline.py",
              "helper/sbhelper.py", "games.json", "aether/games.json", "rig/lsharness.py", "LICENSE"):
        assert (dest / p).is_file(), p
    for p in ("service", "dreampi", "front", "sbc.c"):
        assert not (dest / p).exists(), p
