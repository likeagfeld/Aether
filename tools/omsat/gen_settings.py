"""`python -m omsat.gen_settings` checks contract/settings.json, the list of both programs' settings."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "contract" / "settings.json"

BUTTONS = "ABCXYZLR"            # remap.h OM_BTN_*
KINDS = ("text", "switch", "choice", "number", "regions", "button")
WORDS = {"key", "field", "kind", "default", "min", "max", "choices", "constants", "unknown", "written", "what", "menu",
         "manager", "by_hand"}
ON_OFF = [{"value": "off", "menu": "Off"}, {"value": "on", "menu": "On"}]
KEY_MAX = 15                    # settings.h bad_key
WIDTH = 120


class SettingsError(ValueError):
    pass


def load(path: Path = SOURCE) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    check(data)
    return data


def check(data: dict) -> None:
    sections = [s["title"] for s in data["sections"]]
    keys = [s["key"] for s in data["settings"]]
    buttons = [s["default"] for s in data["settings"] if s["kind"] == "button"]
    if len(set(keys)) != len(keys):
        raise SettingsError("a key is listed twice")
    if "".join(buttons) != BUTTONS:
        raise SettingsError(f"the button settings' defaults must be {BUTTONS} in this order (remap.c relabels by it)")
    for s in data["settings"]:
        why = wrong(s, sections)
        if why:
            raise SettingsError(f"{s['key']}: {why}")


def wrong(s: dict, sections: list[str]) -> str:
    kind = s["kind"]
    if s.keys() - WORDS:
        return f"unknown words {sorted(s.keys() - WORDS)}"
    if kind not in KINDS:
        return f"kind {kind!r} is none of {', '.join(KINDS)}"
    if len(s["key"]) > KEY_MAX:
        return f"a key has at most {KEY_MAX} letters"
    if s.get("unknown") not in ((None,) if kind in ("text", "regions") else ("kept", "reported", "by hand")):
        return "'unknown' must be kept, reported or by hand, and is not for text or regions"
    if s.get("written", "when on") != "when on" or ("written" in s and kind != "switch"):
        return "'written' can only be \"when on\", for a switch"
    if kind == "choice" and "choices" not in s:
        return "a choice needs its choices"
    if kind in ("choice", "switch") and s["default"] not in [c["value"] for c in choices(s)]:
        return "the default is none of the choices"
    if kind == "number" and not 0 <= s["min"] <= int(s["default"]) <= s["max"] <= 99:
        return "the limits must be 0..99 around the default"
    if "constants" in s and len(constants(s)) != len(choices(s)):
        return "'constants' must name every choice"
    if s.get("manager", {}).get("section", sections[0]) not in sections:
        return "no such section"
    return ""


def choices(s: dict) -> list[dict]:
    return s.get("choices", ON_OFF)


def number(s: dict, value: str) -> int:
    """What the code keeps for a value of a switch, a choice, a number or a button."""
    if s["kind"] == "number":
        return int(value)
    if s["kind"] == "button":
        return BUTTONS.index(value)
    if s["kind"] in ("text", "regions"):
        return 0
    return next(c.get("number", i) for i, c in enumerate(choices(s)) if c["value"] == value)


def constants(s: dict) -> list[str]:
    """["OM_SORT_AZ", ...], or [] for a setting whose choices have no names."""
    if "constants" not in s:
        return []
    prefix, names = s["constants"].split(": ")
    return [f"{prefix}_{n}" for n in names.split()]


def field(s: dict) -> str:
    return s.get("field", s["key"])


def quoted(text: str | None) -> str:
    return "NULL" if text is None else json.dumps(text)


if __name__ == "__main__":
    print(f"{SOURCE.relative_to(ROOT)}: {len(load()['settings'])} settings, no mistakes")
