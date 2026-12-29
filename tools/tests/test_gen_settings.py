"""contract/settings.json, and both programs' tables made from it."""
import copy
import re

import pytest

from omsat import fakecard, gen_settings
from omsat.gen_settings import ROOT, SettingsError, field

LIST = gen_settings.load()


@pytest.mark.parametrize("path", gen_settings.make(), ids=lambda p: p.name)
def test_the_committed_table_is_what_the_list_gives(path):
    assert path.read_text(encoding="utf-8") == gen_settings.make()[path], "run `cd tools && python -m omsat.gen_settings`"


def broken(which, words):
    data = copy.deepcopy(LIST)
    next(s for s in data["settings"] if s["key"] == which).update(words)
    return data


@pytest.mark.parametrize("key, words, why", [
    ("sort", {"default": "size"}, "default"),
    ("sort", {"constants": "OM_SORT: AZ GENRE"}, "constants"),
    ("sort", {"key": "music"}, "twice"),
    ("igr", {"unknown": "ignored"}, "unknown"),
    ("igr", {"tipp": "x"}, "tipp"),
    ("igr", {"manager": {"section": "Sound", "label": "x"}}, "section"),
    ("music_vol", {"default": "11"}, "limits"),
    ("pad_ok", {"default": "B"}, "order"),
])
def test_a_mistake_in_the_list_is_named(key, words, why):
    with pytest.raises(SettingsError, match=why):
        gen_settings.check(broken(key, words))


def test_the_list_says_rightly_what_the_menu_shows_under_settings():
    src = (ROOT / "menu" / "views" / "ovdraw.c").read_text(encoding="utf-8")
    shown = re.search(r"\*setting_value\(.*?\n}", src, re.S).group(0)
    in_place_of_saves = {"saves_other"}
    for s in LIST["settings"]:
        drawn = bool(re.search(rf"set->{field(s)}\b|\b{s['key']}_name\b", shown))
        assert drawn == (s.get("menu") == "Settings" and s["key"] not in in_place_of_saves), s["key"]


def test_the_fake_cards_settings_are_in_the_list():
    values = {s["key"]: [c["value"] for c in gen_settings.choices(s)] for s in LIST["settings"] if s["kind"] in ("switch", "choice")}
    lines = [line.split("=") for line in fakecard.build()["aether/SETTINGS.INI"].decode().splitlines()]
    assert {k for k, _ in lines} <= {s["key"] for s in LIST["settings"]}
    assert all(v in values.get(k, [v]) for k, v in lines)
