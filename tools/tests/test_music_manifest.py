"""manager/release/music_manifest.py: the menu music's pin and its pieces, cut from a folder and checked (made-up bytes only)."""
import hashlib
import importlib.util
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "manager" / "release" / "music_manifest.py"
spec = importlib.util.spec_from_file_location("music_manifest", TOOL)
mm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mm)

GOOD = {"version": 2, "music_version": 1, "base_url": mm.MAIN + "1/",
        "files": [{"name": "BGM.MUS", "card_path": "aether/MUSIC/BGM.MUS", "size": 70000000, "sha256": "a" * 64}],
        "pieces": [{"piece": "BGM.MUS.001", "bytes": 41943040, "piece_sha256": "b" * 64},
                   {"piece": "BGM.MUS.002", "bytes": 28056960, "piece_sha256": "c" * 64}]}


def _with(**change):
    m = json.loads(json.dumps(GOOD))
    for k, v in change.items():
        if k in m:
            m[k] = v
        elif k in ("piece", "bytes", "piece_sha256"):
            m["pieces"][1][k] = v
        else:
            m["files"][0][k] = v
    return json.dumps(m)


def test_a_pinned_manifest_has_no_problems():
    assert mm.problems(json.dumps(GOOD)) == []


@pytest.mark.parametrize("text", [
    _with(files=[]), _with(sha256=""), _with(sha256="A" * 64), _with(sha256="a" * 63), _with(size=0), _with(size=True),
    _with(name="MIX.MUS"), _with(card_path="aether/BGM.MUS"), _with(files=GOOD["files"] * 2), _with(version=1),
    _with(base_url="https://example.com/music/1/"), _with(base_url="https://github.com/likeagfeld/Aether/releases/download/music-1/"),
    _with(base_url=mm.MAIN + "2/"), _with(music_version=0), _with(music_version=True), _with(music_version=2),
    _with(pieces=[]), _with(piece="BGM.MUS.003"), _with(pieces=GOOD["pieces"][::-1]), _with(bytes=28056961), _with(bytes=0),
    _with(size=70000000 + mm.MAX_PIECE, bytes=28056960 + mm.MAX_PIECE), _with(piece_sha256="c" * 63), _with(pieces=GOOD["pieces"][:1]),
    "[]", "not json",
])
def test_anything_less_is_not_a_pin(text):
    assert mm.problems(text)


def test_a_piece_stays_under_the_size_github_warns_about():
    # GitHub warns about a file over 50 MiB in a push and takes none over 100 MiB
    assert mm.PIECE <= mm.MAX_PIECE == 50 * 1024 * 1024


def test_the_committed_manifest_is_empty_or_pinned_never_half_filled():
    bad = mm.problems(mm.DEFAULT.read_text(encoding="utf-8"))
    assert bad == [] or bad == ["no file is listed (the release cut fills it in: manager/release/music_manifest.py)"]


def test_the_committed_manifest_is_pinned():
    # from the release that moved the music out of the packages on, a build with no pin offers no music at all
    assert mm.problems(mm.DEFAULT.read_text(encoding="utf-8")) == []


def test_the_pieces_in_the_tree_are_the_manifests_or_none_are_there_yet():
    # music/<music version>/ comes with the release push (945 MB: never on a review branch). Once it is in the tree it
    # holds exactly the manifest's pieces, and no folder of another music version is left beside it
    m = json.loads(mm.DEFAULT.read_text(encoding="utf-8"))
    if not mm.PIECES.is_dir():
        return
    assert sorted(p.name for p in mm.PIECES.iterdir()) == [str(m["music_version"])]
    assert mm.main(["check", str(mm.DEFAULT), "--pieces", str(mm.PIECES)]) == 0


def test_the_pieces_are_binary_to_git_and_in_no_source_archive():
    # no line-ending conversion ever touches a piece, git does not try to pack one against another, and package.ps1's clean export (git archive) does not copy 945 MB
    lines = (ROOT / ".gitattributes").read_text(encoding="utf-8").splitlines()
    assert "music/** binary -delta export-ignore" in lines
    assert lines.index("music/** binary -delta export-ignore") > lines.index("* text=auto eol=lf")


def test_the_mac_workflow_publishes_with_the_pin_required():
    # .github/workflows/macos.yml publishes by itself, not through package.ps1: the same refusal of an empty pin
    t = (ROOT / ".github" / "workflows" / "macos.yml").read_text(encoding="utf-8")
    cmds = re.findall(r"^ *dotnet publish (?:.*\\\n)*.*$", t, flags=re.M)
    assert len(cmds) == 2 and t.count("dotnet publish") == 3, cmds     # the two commands and the step's name
    for c in cmds:
        assert " -p:AetherMusicPin=required " in c, c


def test_the_mac_workflow_names_no_release_by_itself():
    # it replaces files in an existing release (gh release upload --clobber): started with nothing typed in, it must
    # stop, not overwrite a published release's Mac files
    t = (ROOT / ".github" / "workflows" / "macos.yml").read_text(encoding="utf-8")
    inputs = t[t.index("    inputs:"):t.index("\npermissions:")]
    assert inputs.count("required: true") == 2 and "default:" not in inputs, inputs


def test_the_card_path_is_the_menus():
    assert f'#define OM_PATH_MUSIC     "/{mm.CARD_PATH}"' in (ROOT / "menu" / "app" / "audio.h").read_text(encoding="utf-8")


def _made(tmp_path, body, piece=30000):
    (tmp_path / "in").mkdir()
    (tmp_path / "in" / "BGM.MUS").write_bytes(body)
    out = tmp_path / "music-manifest.json"
    assert mm.main(["make", str(tmp_path / "in"), "--pieces", str(tmp_path / "music"), "--piece-size", str(piece), "--out", str(out)]) == 0
    return out


def test_make_cuts_the_pieces_and_writes_a_pin_and_check_holds_a_folder_and_the_pieces_to_it(tmp_path, capsys):
    body = bytes(range(256)) * 300                                            # 76,800 B: two whole pieces and a rest
    out = _made(tmp_path, body)
    raw = out.read_bytes()
    assert b"\r" not in raw and raw.endswith(b"}\n")
    m = json.loads(raw)
    cut = [body[0:30000], body[30000:60000], body[60000:]]
    assert m == {"version": 2, "music_version": 1, "base_url": mm.MAIN + "1/",
                 "files": [{"name": "BGM.MUS", "card_path": "aether/MUSIC/BGM.MUS", "size": len(body), "sha256": hashlib.sha256(body).hexdigest()}],
                 "pieces": [{"piece": f"BGM.MUS.{i + 1:03d}", "bytes": len(c), "piece_sha256": hashlib.sha256(c).hexdigest()} for i, c in enumerate(cut)]}
    at = tmp_path / "music" / "1"
    assert sorted(p.name for p in at.iterdir()) == ["BGM.MUS.001", "BGM.MUS.002", "BGM.MUS.003"]
    assert b"".join((at / f"BGM.MUS.{i:03d}").read_bytes() for i in (1, 2, 3)) == body
    assert mm.main(["check", str(out)]) == 0
    assert mm.main(["check", str(out), str(tmp_path / "in"), "--pieces", str(tmp_path / "music")]) == 0
    (tmp_path / "in" / "BGM.MUS").write_bytes(body[::-1])                     # another mix of the same size
    assert mm.main(["check", str(out), str(tmp_path / "in")]) == 1
    assert "the manifest pins" in capsys.readouterr().err
    (tmp_path / "in" / "BGM.MUS").write_bytes(body[:-1])
    assert mm.main(["check", str(out), str(tmp_path / "in")]) == 1


def test_a_file_that_ends_on_a_piece_has_no_empty_last_piece(tmp_path):
    out = _made(tmp_path, bytes(60000))
    assert [p["bytes"] for p in json.loads(out.read_text())["pieces"]] == [30000, 30000]
    assert len(list((tmp_path / "music" / "1").iterdir())) == 2


@pytest.mark.parametrize("spoil", ["changed", "missing", "extra", "short"])
def test_check_refuses_pieces_that_are_not_the_manifests(tmp_path, spoil):
    out = _made(tmp_path, bytes(range(256)) * 300)
    at = tmp_path / "music" / "1"
    if spoil == "changed":
        (at / "BGM.MUS.002").write_bytes(bytes(30000))
    elif spoil == "missing":
        (at / "BGM.MUS.003").unlink()
    elif spoil == "extra":
        (at / "BGM.MUS.004").write_bytes(b"x")
    else:
        (at / "BGM.MUS.003").write_bytes((at / "BGM.MUS.003").read_bytes()[:-1])
    assert mm.main(["check", str(out), "--pieces", str(tmp_path / "music")]) == 1


def test_make_refuses_a_folder_without_the_file_a_piece_too_large_and_pieces_already_there(tmp_path):
    with pytest.raises(SystemExit):
        mm.main(["make", str(tmp_path), "--pieces", str(tmp_path / "music"), "--out", str(tmp_path / "m.json")])
    (tmp_path / "BGM.MUS").write_bytes(b"x" * 10)
    with pytest.raises(SystemExit):
        mm.main(["make", str(tmp_path), "--pieces", str(tmp_path / "music"), "--piece-size", str(mm.MAX_PIECE + 1), "--out", str(tmp_path / "m.json")])
    assert not (tmp_path / "m.json").exists()
    assert mm.main(["make", str(tmp_path), "--pieces", str(tmp_path / "music"), "--out", str(tmp_path / "m.json")]) == 0
    with pytest.raises(SystemExit):                                           # a new music is a new version, never over the old pieces
        mm.main(["make", str(tmp_path), "--pieces", str(tmp_path / "music"), "--out", str(tmp_path / "m2.json")])
    assert mm.main(["make", str(tmp_path), "--pieces", str(tmp_path / "music"), "--music-version", "2", "--out", str(tmp_path / "m2.json")]) == 0
    assert json.loads((tmp_path / "m2.json").read_text())["base_url"] == mm.MAIN + "2/"


def test_an_empty_manifest_fails_check(tmp_path):
    f = tmp_path / "m.json"
    f.write_text(_with(files=[]))
    assert mm.main(["check", str(f)]) == 1
