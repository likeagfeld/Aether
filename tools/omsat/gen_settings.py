"""`python -m omsat.gen_settings` makes both programs' tables of the settings from contract/settings.json."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "contract" / "settings.json"
C_HEADER = ROOT / "menu" / "src" / "settings_list.h"
C_TABLE = ROOT / "menu" / "src" / "settings_list.c"
CS_TABLE = ROOT / "manager" / "VibeMenuCardManager.Core" / "Formats" / "MenuSettings.List.cs"

GENERATED = "GENERATED from contract/settings.json by `cd tools && python -m omsat.gen_settings`; do not edit."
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


# --- the menu ---------------------------------------------------------------------------------------------------------
def c_id(s: dict) -> str:
    return "OM_SET_" + s["key"].upper()


def c_enum(names: list[str]) -> list[str]:
    """An enum, wrapped at WIDTH."""
    lines, line = [], "enum { "
    for i, n in enumerate(names):
        word = n + (" };" if i + 1 == len(names) else ",")
        if len(line) + len(word) > WIDTH:
            lines.append(line.rstrip())
            line = "       "
        line += word + " "
    return [*lines, line.rstrip()]


def c_field(s: dict) -> str:
    kind = f"char {field(s)}[{s['max'] + 1}];" if s["kind"] == "text" else f"uint8_t {field(s)};"
    return f"    {kind:<24}/* {s['what']} */"


def c_header(data: dict) -> str:
    settings = data["settings"]
    out = [f"/* {GENERATED} */", "#ifndef OM_SETTINGS_LIST_H", "#define OM_SETTINGS_LIST_H",
           "/* a setting's place in om_setting_list */", *c_enum([c_id(s) for s in settings] + ["OM_SET_COUNT"]), ""]
    for s in settings:
        if constants(s):
            out += c_enum([*constants(s), s["constants"].split(": ")[0] + "_COUNT"])
    fields = [c_field(s) for s in settings if s["kind"] != "button"]
    wide = max(map(len, fields)) + 1
    out += ["", "/* om_settings' fields for these settings; the buttons are its pad */", f"{'#define OM_SETTINGS_FIELDS':<{wide}}\\",
            *[f"{f:<{wide}}\\" for f in fields[:-1]], fields[-1], "#endif"]
    return "\n".join(out) + "\n"


def c_choices(s: dict) -> tuple[str, list[str]]:
    """The name of a setting's choices, and their definition."""
    if s["kind"] == "text":
        return f"k_{s['key']}", [f"static const om_choice k_{s['key']}[] = {{ {{ {quoted(s['default'])}, NULL, 0 }} }};"]
    if s["kind"] not in ("choice", "switch"):
        return "NULL", []
    if "choices" not in s:
        return "k_switch", []
    kept = constants(s) or [str(number(s, c["value"])) for c in choices(s)]
    rows = [f"    {{ {quoted(c['value'])}, {quoted(c.get('menu'))}, {n} }}," for c, n in zip(choices(s), kept)]
    return f"k_{s['key']}", [f"static const om_choice k_{s['key']}[] = {{", *rows, "};"]


def c_row(s: dict) -> str:
    at = f"pad.btn[OM_ACT_{s['key'].removeprefix('pad_').upper()}]" if s["kind"] == "button" else field(s)
    low = s.get("min", 0)
    high = s["max"] if "max" in s else len(choices(s)) if s["kind"] in ("choice", "switch") else 0
    flags = [f for f, on in (("OM_SETF_REPORT", s.get("unknown") == "reported"), ("OM_SETF_WHEN_ON", "written" in s)) if on]
    return (f"    [{c_id(s)}] = {{ {quoted(s['key'])}, {c_choices(s)[0]}, OM_KIND_{s['kind'].upper()}, "
            f"offsetof(om_settings, {at}),\n        {number(s, s['default'])}, {low}, {high}, {' | '.join(flags) or 0} }},")


def c_table(data: dict) -> str:
    settings = data["settings"]
    out = [f"/* {GENERATED} */", "#include <stddef.h>", '#include "settings.h"', "",
           "static const om_choice k_switch[] = { "
           + ", ".join(f"{{ {quoted(c['value'])}, {quoted(c['menu'])}, {i} }}" for i, c in enumerate(ON_OFF)) + " };"]
    for s in settings:
        out += c_choices(s)[1]
    out += ["", "/* key, choices, kind, its field, default, min, max, flags */",
            "const om_setting om_setting_list[OM_SET_COUNT] = {", *map(c_row, settings), "};", "",
            "const char *const om_button_label[OM_ACT_COUNT] = {",
            *[f"    {quoted(s['manager']['label'])}," for s in settings if s["kind"] == "button"], "};"]
    return "\n".join(out) + "\n"


# --- the Card Manager -------------------------------------------------------------------------------------------------
def cs_name(s: dict) -> str:
    return "".join(w.capitalize() for w in field(s).split("_"))


def cs_property(s: dict) -> str:
    value = number(s, s["default"])
    kind, start = {"text": ("string", quoted(s["default"])), "switch": ("bool", "true" if value else "false")}.get(
        s["kind"], ("int", str(value)))
    return f"    /// <summary>{s['what'][0].upper()}{s['what'][1:]}.</summary>\n    public {kind} {cs_name(s)} {{ get; init; }} = {start};"


def cs_row(s: dict, button: int) -> str:
    name, kind = cs_name(s), s["kind"]
    get, put = {"switch": (f"s => s.{name} ? 1 : 0", f"{name} = v != 0"),
                "button": (f"s => Buttons.IndexOf(s.Pad[{button}])", f"Pad = WithButton(s.Pad, {button}, v)")}.get(
        kind, (f"s => s.{name}", f"{name} = v"))
    parts = [f"Default = {number(s, s['default'])}"] if kind != "text" else []
    parts += [f"{w.capitalize()} = {s[w]}" for w in ("min", "max") if w in s]
    parts += ["Reported = true"] if s.get("unknown") == "reported" else []
    parts += ["OnlyWhenOn = true"] if "written" in s else []
    parts += [f"{w.capitalize()} = {quoted(s['manager'][w])}" for w in ("section", "label", "tip") if w in s["manager"]]
    head = f'        new("{s["key"]}", SettingKind.{kind.capitalize()}, {get}, (s, v) => s with {{ {put} }})'
    body = "            { " + ", ".join(parts)
    if "choices" in s:
        rows = [f"new({quoted(c['value'])}, {number(s, c['value'])}, {quoted(c.get('manager')).replace('NULL', 'null')})"
                for c in choices(s)]
        body += ",\n              Choices = [" + ", ".join(rows) + "]"
    return f"{head}\n{body} }},"


def cs_table(data: dict) -> str:
    known = [s for s in data["settings"] if "manager" in s]
    pad = [s for s in known if s["kind"] == "button"]
    out = [f"// {GENERATED}", "// Aether Card Manager, GPL-3.0-or-later.", "namespace VibeMenuCardManager.Core.Formats;", "",
           "public sealed partial record MenuSettings", "{"]
    out += [cs_property(s) for s in known if s["kind"] != "button"]
    out += ["", "    /// <summary>The settings window's sections, with the text under a title.</summary>",
            "    public static readonly IReadOnlyList<(string Title, string? Text)> Sections =", "    [",
            *[f"        ({quoted(s['title'])}, {quoted(s.get('text')).replace('NULL', 'null')})," for s in data["sections"]],
            "    ];", "", "    /// <summary>Every setting, in the order the file is written.</summary>",
            "    public static readonly IReadOnlyList<Setting> All =", "    ["]
    out += [cs_row(s, pad.index(s) if s in pad else -1) for s in known]
    return "\n".join([*out, "    ];", "}"]) + "\n"


def make(data: dict | None = None) -> dict[Path, str]:
    data = data or load()
    return {C_HEADER: c_header(data), C_TABLE: c_table(data), CS_TABLE: cs_table(data)}


if __name__ == "__main__":
    for path, text in make().items():
        path.write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {path.relative_to(ROOT)}")
