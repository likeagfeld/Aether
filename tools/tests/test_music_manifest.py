"""manager/release/music_manifest.py: the menu music's pin, made from a folder and checked (made-up bytes only)."""
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "manager" / "release" / "music_manifest.py"
spec = importlib.util.spec_from_file_location("music_manifest", TOOL)
mm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mm)

GOOD = {"version": 1, "base_url": mm.REPO + "music-1/",
        "files": [{"name": "BGM.MUS", "card_path": "aether/MUSIC/BGM.MUS", "size": 991250432, "sha256": "a" * 64}]}


def _with(**change):
    m = json.loads(json.dumps(GOOD))
    for k, v in change.items():
        if k in m:
            m[k] = v
        else:
            m["files"][0][k] = v
    return json.dumps(m)


def test_a_pinned_manifest_has_no_problems():
    assert mm.problems(json.dumps(GOOD)) == []


@pytest.mark.parametrize("text", [
    _with(files=[]), _with(sha256=""), _with(sha256="A" * 64), _with(sha256="a" * 63), _with(size=0), _with(size=True),
    _with(name="MIX.MUS"), _with(card_path="aether/BGM.MUS"), _with(files=GOOD["files"] * 2), _with(version=2),
    _with(base_url="https://example.com/music/"), _with(base_url="http://github.com/likeagfeld/Aether/releases/download/music-1/"),
    "[]", "not json",
])
def test_anything_less_is_not_a_pin(text):
    assert mm.problems(text)


def test_the_committed_manifest_is_empty_or_pinned_never_half_filled():
    bad = mm.problems(mm.DEFAULT.read_text(encoding="utf-8"))
    assert bad == [] or bad == ["no file is listed (the release cut fills it in: manager/release/music_manifest.py)"]


def test_the_card_path_is_the_menus():
    assert f'#define OM_PATH_MUSIC     "/{mm.CARD_PATH}"' in (ROOT / "menu" / "app" / "audio.h").read_text(encoding="utf-8")


def test_make_writes_a_pin_from_a_folder_and_check_holds_a_folder_to_it(tmp_path, capsys):
    body = bytes(range(256)) * 300
    (tmp_path / "music").mkdir()
    (tmp_path / "music" / "BGM.MUS").write_bytes(body)
    out = tmp_path / "music-manifest.json"
    assert mm.main(["make", str(tmp_path / "music"), "--tag", "music-1", "--out", str(out)]) == 0
    raw = out.read_bytes()
    assert b"\r" not in raw and raw.endswith(b"}\n")
    m = json.loads(raw)
    assert m == {"version": 1, "base_url": mm.REPO + "music-1/",
                 "files": [{"name": "BGM.MUS", "card_path": "aether/MUSIC/BGM.MUS", "size": len(body), "sha256": hashlib.sha256(body).hexdigest()}]}
    assert mm.main(["check", str(out)]) == 0
    assert mm.main(["check", str(out), str(tmp_path / "music")]) == 0
    (tmp_path / "music" / "BGM.MUS").write_bytes(body[::-1])                  # another mix of the same size
    assert mm.main(["check", str(out), str(tmp_path / "music")]) == 1
    assert "the manifest pins" in capsys.readouterr().err
    (tmp_path / "music" / "BGM.MUS").write_bytes(body[:-1])
    assert mm.main(["check", str(out), str(tmp_path / "music")]) == 1


def test_make_refuses_a_folder_without_the_file_and_an_odd_tag(tmp_path):
    with pytest.raises(SystemExit):
        mm.main(["make", str(tmp_path), "--tag", "music-1", "--out", str(tmp_path / "m.json")])
    (tmp_path / "BGM.MUS").write_bytes(b"x" * 10)
    with pytest.raises(SystemExit):
        mm.main(["make", str(tmp_path), "--tag", "music/1", "--out", str(tmp_path / "m.json")])
    assert not (tmp_path / "m.json").exists()


def test_an_empty_manifest_fails_check(tmp_path):
    f = tmp_path / "m.json"
    f.write_text(_with(files=[]))
    assert mm.main(["check", str(f)]) == 1
