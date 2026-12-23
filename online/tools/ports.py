#!/usr/bin/env python3
"""Each online game described once, and every hand-kept list that repeats those facts checked against it.

  ports.py check        every list made from the descriptions, compared with today's; exit 1 with each difference
  ports.py show GAME    GAME's description (disc code or patches/ folder) and its rows in every list

A lockstep game's description is patches/<game>/port.json; patches/relay.json holds the relay discs (relay), the discs
with no game (utility) and titles only the helper still knows (withdrawn). Every fact is in SCHEMA below; `?` marks an
optional one, and a flag is `true` or left out. The meanings that are not plain:
  retired_ids     older discs' match ids, oldest first; pad_bytes only where that disc's pads were another width
  pad_bytes       a seat's bytes a run: 1, 2, 4 (3D pad), 12 (the game's own messages)
  program         the file with the game's main code. where: "disc" (its words are changed in the built disc's copy) or
                  "ram" (the file stays retail; the hook writes them once it is loaded). A file the game reloads while
                  it runs has to be "disc" (Guardian Force's KERNEL.BIN, at every title)
  ip              the patched IP's name on the disc, and the offset of the literal its last jump goes through
  hook            where the code that runs in play is, and its first byte past; own_file: read from HOOK.BIN
  mailbox         where START's seed goes (mkdisc.py --mailbox); the session seed is the 4 bytes before it
  save            the online save: where the room program leaves the host's copy, and its largest size
  old_files       the retail disc's own network files, kept unread (paths; a folder ends in /)
  id_only         the helper knows it by match id alone: a relay disc has the same title
  start_at_title  its title waits for START
  lab_step        the lab session's step that plays it
Not here, because one list alone needs it: release state (versions, notes, hardware, checksums of built discs), next and
unbuilt discs, the order of the lists, and the words each patch changes (they name hook symbols: mk*.py, hook.c)."""

import argparse
import importlib.util
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ONLINE = HERE.parent
ROOT = ONLINE.parent
PATCHES = ONLINE / "patches"
MANAGER = ROOT / "manager" / "VibeMenuCardManager.Core"
START_DELAY = 6                 # every lockstep game's input delay before the room's delay mode moves it
DIALS = ("#199#", "#099#")      # every lockstep disc's --dial and --wait
SUFFIX = re.compile(r", (Redump|retail)$")

# --- the descriptions -------------------------------------------------------------------------------------------------
KINDS = {
    "disc": r"SB[A-Z0-9]{2,6}", "text": r"\S(.*\S)?", "title": r"[ -~]{1,24}", "id": r"[0-9A-F]{8}",
    "md5": r"[0-9a-f]{32}", "address": r"[0-9A-F]{8}", "hex": r"[1-9A-F][0-9A-F]*", "date": r"\d{4}-\d\d-\d\d",
    "area": r"[JTUBKAEL]{1,8}", "save": r"[!-~]{1,11}", "where": r"disc|ram", "script": r"mk\w+\.py", "dial": r"#\d{3}#",
}
RETAIL = {"image": "text", "product": "text", "region": "area", "tracks": [("md5", "count")]}
SEATS = {"seats": "count", "min_players": "count", "players_per_console": "count"}
RETIRED = [{"id": "id", "version?": "text", "pad_bytes?": "pad"}]
LOCKSTEP = dict(
    {"disc": "disc", "name": "text", "title": "title", "match_id": "id", "retired_ids": RETIRED, "pad_bytes": "pad",
     "retail": RETAIL,
     "program": {"file": "text", "address": "address", "md5?": "md5", "where": "where"},
     "ip": {"file": "text", "jump": "hex"},
     "hook": {"home": "address", "limit": "address", "own_file?": "flag"},
     "mailbox": "address", "save?": {"name": "save", "address": "address", "size": "hex"}, "script": "script",
     "kit_hook": "text", "old_files?": ["text"], "aether_ready?": "flag", "lite?": "flag", "played?": "date",
     "id_only?": "flag", "start_at_title?": "flag", "fixed_delay?": "count", "lab_step?": "count"}, **SEATS)
RELAY = dict({"disc": "disc", "name": "text", "title": "title", "match_id": "id", "retail": RETAIL, "dial": "dial",
              "wait": "dial"}, **SEATS)
SCHEMA = {
    "port.json": LOCKSTEP,
    "relay.json": {"relay": [RELAY],
                   "utility": [{"disc": "disc", "name": "text", "title?": "text", "match_id?": "id"}],
                   "withdrawn": [{"title": "title", "disc?": "disc", "seats": "count", "pad_bytes": "pad",
                                  "retired_ids": RETIRED}]},
}


def wrong(v, kind):
    """Why v is not a `kind`, or None."""
    if kind == "flag":
        return None if v is True else "is %r: a flag is true or left out" % (v,)
    if kind in ("count", "pad"):
        ok = type(v) is int and (v in (1, 2, 4, 12) if kind == "pad" else v > 0)
    else:
        ok = isinstance(v, str) and re.fullmatch(KINDS[kind], v)
    return None if ok else "%r is not a valid %s" % (v, kind)


def errors(v, schema, at=""):
    """[(field, why)] where v does not fit schema."""
    if isinstance(schema, str):
        why = wrong(v, schema)
        return [(at, why)] if why else []
    if isinstance(schema, dict):
        if not isinstance(v, dict):
            return [(at, "is not an object")]
        dot = at + "." if at else ""
        known = {k.rstrip("?"): (k, s) for k, s in schema.items()}
        out = [(dot + k, "unknown field") for k in v if k not in known]
        for k, (key, s) in known.items():
            if k in v:
                out += errors(v[k], s, dot + k)
            elif key == k:
                out.append((dot + k, "missing"))
        return out
    if not isinstance(v, list) or isinstance(schema, tuple) and len(v) != len(schema):
        return [(at, "is not a list%s" % (" of %d" % len(schema) if isinstance(schema, tuple) else ""))]
    each = schema if isinstance(schema, tuple) else schema * len(v)
    return [e for i, (x, s) in enumerate(zip(v, each)) for e in errors(x, s, "%s[%d]" % (at, i))]


def repeated(xs):
    return sorted({x for x in xs if xs.count(x) > 1})


def no_repeats(pairs):
    twice = repeated([k for k, _ in pairs])
    if twice:
        raise ValueError("%s is there twice" % ", ".join(twice))
    return dict(pairs)


class Ports:
    """Every description, checked on its own. problems: ["file: field: why"]; use the rest only when it is empty."""

    def __init__(self, patches=PATCHES):
        self.problems, self.lockstep, self.folder = [], [], {}
        for d in sorted({p.parent for p in patches.glob("*/mk*.py")}):
            g = self._read(d / "port.json", "port.json")
            if g is not None:
                self.lockstep.append(g)
                self.folder[g["disc"]] = d
        rest = self._read(patches / "relay.json", "relay.json") or {}
        self.relay, self.utility, self.withdrawn = (rest.get(k, []) for k in ("relay", "utility", "withdrawn"))
        self.games = self.lockstep + self.relay
        if not self.problems:
            self._together()

    def _read(self, path, kind):
        name = "%s/%s" % (path.parent.name, path.name)
        try:
            v = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=no_repeats)
        except (OSError, ValueError) as e:
            self.problems.append("%s: %s" % (name, "no such file" if isinstance(e, FileNotFoundError) else e))
            return None
        bad = ["%s: %s: %s" % (name, f, why) for f, why in errors(v, SCHEMA[kind])]
        self.problems += bad
        return None if bad else v

    def _together(self):
        for field in ("disc", "title", "name"):
            seen = [g[field] for g in self.games + self.utility + self.withdrawn if field in g]
            self.problems += ["%s: %r is in two descriptions" % (field, x) for x in repeated(seen)]
        ids = [i for g in self.games + self.utility + self.withdrawn for i, _ in all_ids(g)]
        self.problems += ["match id %s is in two places" % i for i in repeated(ids)]
        for g in self.lockstep:
            if g["hook"]["home"] >= g["hook"]["limit"]:
                self.problems.append("%s: hook.limit: %s is not past hook.home" % (g["disc"], g["hook"]["limit"]))

    def find(self, name):
        for g in self.games + self.utility:
            if name.upper() == g["disc"] or g["disc"] in self.folder and name.lower() == self.folder[g["disc"]].name:
                return g
        raise SystemExit("no description of %s" % name)


def all_ids(g):
    """[(match id, pad bytes)], oldest first."""
    pad = g.get("pad_bytes")
    return ([(r["id"], r.get("pad_bytes", pad)) for r in g.get("retired_ids", [])] +
            ([(g["match_id"], pad)] if "match_id" in g else []))


def flagged(games, field):
    return {g["disc"] for g in games if g.get(field)}


# --- every list, made from the descriptions --------------------------------------------------------------------------
def make(p):
    """{list: what the descriptions say it holds}, each in its own file's shape (a set where its order means nothing)."""
    import oldnet
    import sbhelper as sb
    games, lock = p.games, p.lockstep
    script = {g["disc"]: "%s/%s" % (p.folder[g["disc"]].name, g["script"]) for g in lock}

    def args(g):
        if g["disc"] not in script:
            return ["--dial", g["dial"], "--wait", g["wait"]]
        s = g.get("save")
        return (["--dial", DIALS[0], "--wait", DIALS[1], "--mailbox", g["mailbox"]] +
                (["--save", "%(name)s:%(address)s:%(size)s" % s] if s else []))

    def published(g):
        return {"disc": g["disc"], "match_id": g["match_id"], "seats": g["seats"], "min_players": g["min_players"],
                "players_per_saturn": g["players_per_console"]}

    def feed(g):
        r = g["retail"]
        e = dict(published(g), title=g["title"], display_name=g["name"], aether_ready=bool(g.get("aether_ready")),
                 lite=bool(g.get("lite")), aether_compat=2 if g["disc"] in script else 1,
                 source={"release": SUFFIX.sub("", r["image"]), "product": r["product"], "region": r["region"],
                         "tracks": [{"track": n, "md5": m, "size": s} for n, (m, s) in enumerate(r["tracks"], 1)]})
        return dict(e, played=g["played"]) if "played" in g else e

    manifest = {g["disc"]: dict(published(g), name=g["name"], disc_title=g["title"],
                                method="lockstep" if g["disc"] in script else "relay",
                                source={"image": g["retail"]["image"], "track01_md5": g["retail"]["tracks"][0][0]})
                for g in games}
    for g in p.utility:
        manifest[g["disc"]] = dict(disc=g["disc"], match_id=g.get("match_id"), name=g["name"],
                                   disc_title=g.get("title"), method="none", seats=None, min_players=None,
                                   players_per_saturn=None, source=None)
    rows, id_pad = {}, {}
    for g in lock + p.withdrawn:
        ids = all_ids(g)
        base = ids[0][1] if ids else g["pad_bytes"]     # the title's row is its first disc's; wider ones go by id
        rows[g["title"]] = {"seats": g["seats"], "kind": sb.K_LOCKSTEP, "pad": base, "delay": START_DELAY}
        id_pad.update((int(i, 16), w) for i, w in ids if w != base)
    steps = {g["lab_step"]: g["disc"] for g in lock if "lab_step" in g}
    return {
        "mkonline GAMES": {g["disc"]: {
            "name": g["name"], "source": g["retail"]["image"], "md5": g["retail"]["tracks"][0][0], "args": args(g),
            "patch": (script[g["disc"]], g["kit_hook"], []) if g["disc"] in script else None} for g in games},
        "mkonline MATCH_IDS": {g["disc"]: g["match_id"] for g in lock},
        "mkonline TITLES": {g["disc"]: g["title"] for g in games},
        "mkonline RETIRED_IDS": {" ".join(filter(None, (g["disc"], r.get("version")))): r["id"]
                                 for g in lock + p.withdrawn for r in g["retired_ids"]},
        "mkonline RETAIL_BOOT": {script[g["disc"]] for g in lock if "old_files" in g},
        "mkonline UTILITY": {g["disc"] for g in p.utility},
        "mkaether DISPLAY_NAMES": {g["disc"]: g["name"] for g in games + p.utility},
        "mkaether AETHER_READY": flagged(lock, "aether_ready"),
        "mkaether AETHER_LITE": flagged(lock, "lite"),
        "mkaether PLAYED": {g["disc"]: g["played"] for g in lock if "played" in g},
        "mkmanifest MIN_PLAYERS, PER_SATURN": {g["disc"]: {k: g[k] for k in ("min_players", "players_per_console")}
                                               for g in games},
        "oldnet EXCEPTIONS": {g["disc"]: oldnet.RELAY for g in p.relay},
        "oldnet EXTRA": {g["disc"]: g["old_files"] for g in lock if "old_files" in g},
        "games.json": manifest,
        "aether/games.json": {g["disc"]: feed(g) for g in games},
        "sbhelper ROOM_GAMES": rows,
        "sbhelper ROOM_GAME_IDS": {int(i, 16): g["title"] for g in lock + p.withdrawn for i, _ in all_ids(g)},
        "sbhelper ROOM_ID_PAD": id_pad,
        "sbhelper ROOM_ID_ONLY": {g["title"] for g in lock if g.get("id_only")},
        "sbhelper TITLE_START": {g["title"] for g in lock if g.get("start_at_title")},
        "sbhelper GAME_FIXED_DELAY": {g["title"]: g["fixed_delay"] for g in lock if "fixed_delay" in g},
        "sbhelper LT_MATCH": {"SBLINK": next(g.get("match_id") for g in p.utility if g["disc"] == "SBLINK")},
        "lab_matrix GAMES": steps,
        "lab_matrix RECORDINGS": steps,
        "lab_gate REQUIRED": {"SBLINK"} | set(steps.values()),
        "labsd.c s_plan": {"SBLINK"} | set(steps.values()),
        "OnlineRetired.cs Table": {g["disc"]: [r["id"] for r in g["retired_ids"]]
                                   for g in lock + p.withdrawn if "disc" in g},
    }


# --- today's lists ----------------------------------------------------------------------------------------------------
# Lists only the Card Manager has: a test disc's id, never published (OnlineRetired.cs says so).
TEST_DISC_IDS = {"FEAB2D56"}


def text(path):
    return Path(path).read_text(encoding="utf-8-sig")


def body(src, start, end):
    """src between the first `start` and the next `end`."""
    at = src.index(start) + len(start)
    return src[at:src.index(end, at)]


def entries(path, key, drop):
    return no_repeats([(e["disc"], {k: v for k, v in e.items() if k not in drop}) for e in json.loads(text(path))[key]])


def today(p):
    """{list: what its file holds now}, in make()'s shapes."""
    import lab_gate
    import lab_matrix
    import mkaether
    import mkmanifest
    import mkonline
    import oldnet
    import sbhelper as sb
    games = {}
    for d, g in mkonline.GAMES.items():
        games[d] = {k: v for k, v in g._asdict().items() if k not in ("ref", "retail")}
    table = body(text(MANAGER / "Online/OnlineRetired.cs"), " Table =", "};")
    return {
        "mkonline GAMES": games,
        "mkonline MATCH_IDS": mkonline.MATCH_IDS,
        "mkonline TITLES": mkonline.TITLES,
        "mkonline RETIRED_IDS": mkonline.RETIRED_IDS,
        "mkonline RETAIL_BOOT": set(mkonline.RETAIL_BOOT),
        "mkonline UTILITY": set(mkonline.UTILITY),
        "mkaether DISPLAY_NAMES": mkaether.DISPLAY_NAMES,
        "mkaether AETHER_READY": mkaether.AETHER_READY,
        "mkaether AETHER_LITE": mkaether.AETHER_LITE,
        "mkaether PLAYED": mkaether.PLAYED,
        "mkmanifest MIN_PLAYERS, PER_SATURN": {g["disc"]: {"min_players": mkmanifest.MIN_PLAYERS,
                                                           "players_per_console": mkmanifest.PER_SATURN}
                                               for g in p.games},
        "oldnet EXCEPTIONS": oldnet.EXCEPTIONS,
        "oldnet EXTRA": oldnet.EXTRA,
        "games.json": entries(ONLINE / "games.json", "discs", ("track01_md5",)),
        "aether/games.json": entries(ONLINE / "aether" / "games.json", "games",
                                     ("target", "hardware", "notes", "version", "changes")),
        "sbhelper ROOM_GAMES": no_repeats([(g[0], dict(zip(("seats", "kind", "pad", "delay"), g[1:])))
                                            for g in sb.ROOM_GAMES]),
        "sbhelper ROOM_GAME_IDS": sb.ROOM_GAME_IDS,
        "sbhelper ROOM_ID_PAD": sb.ROOM_ID_PAD,
        "sbhelper ROOM_ID_ONLY": set(sb.ROOM_ID_ONLY),
        "sbhelper TITLE_START": set(sb.TITLE_START),
        "sbhelper GAME_FIXED_DELAY": sb.GAME_FIXED_DELAY,
        "sbhelper LT_MATCH": {"SBLINK": "%08X" % sb.LT_MATCH},
        "lab_matrix GAMES": lab_matrix.GAMES,
        "lab_matrix RECORDINGS": lab_matrix.RECORDINGS,
        "lab_gate REQUIRED": set(lab_gate.REQUIRED),
        "labsd.c s_plan": set(re.findall(r'"(\w+)"', body(text(ONLINE / "sb/linktest/labsd.c"), "s_plan[] =", ";"))),
        "OnlineRetired.cs Table": {d: [i for i in re.findall(r"0x([0-9A-F]{8})", ids) if i not in TEST_DISC_IDS]
                                   for d, ids in re.findall(r'\["(\w+)"\] = \[([^\]]*)\]', table)},
    }


# --- each game's own script and hook ----------------------------------------------------------------------------------
# The names the scripts give each fact; the first a script has with a value of the right type counts.
SCRIPT_NAMES = {
    "title": ("TITLE",),
    "retail.tracks[0]": ("T1_MD5", "RETAIL_MD5", "SRC_T1_MD5", "VANILLA_MD5"),
    "program.file": ("KRNL", "KERNEL_FILE", "EXE", "BIOS_FILE", "GAME_FILE"),
    "program.address": ("KRNL_BASE", "KERNEL_BASE", "EXE_BASE", "BIOS_BASE", "EXE", "GAME_BASE"),
    "program.md5": ("KRNL_MD5", "KERNEL_MD5", "EXE_MD5", "BOOT_MD5", "BIOS_MD5", "GAME_MD5"),
    "ip.file": ("NEW_IP", "IP_FILE", "IP_NAME"),
    "ip.jump": ("IP_JUMP_LIT", "IP_JSR_LIT", "AIP_JUMP_LIT"),
    "hook.home": ("HOOK_BASE", "HOME"),
    "hook.limit": ("HOOK_MAX",),
    "hook.own_file": ("HOOK_NAME",),
    "mailbox": ("MAILBOX",),
    "save.name": ("SAVE_NAME", "ONLINE_SAVE"),
    "save.address": ("SAVE_STAGE",),
    "save.size": ("SAVE_MAX",),
}
NUMBERS = ("program.address", "ip.jump", "hook.home", "hook.limit", "mailbox", "save.address", "save.size")
# Facts no list and no hook repeats: a script that stops stating one (a renamed constant) is an error.
SCRIPT_ONLY = ("program.file", "program.address", "program.md5", "ip.file", "ip.jump")


def described(g):
    """A lockstep game's facts as its script and hook state them: {field: value}, numbers as ints."""
    save, prog = g.get("save", {}), g["program"]
    out = {"title": g["title"], "retail.tracks[0]": g["retail"]["tracks"][0][0], "seats": g["seats"],
           "pad_bytes": g["pad_bytes"], "mailbox": int(g["mailbox"], 16), "hook.own_file": bool(g["hook"].get("own_file"))}
    out.update(("program." + k, prog.get(k)) for k in ("file", "address", "md5", "where"))
    out.update(("ip." + k, v) for k, v in g["ip"].items())
    out.update(("hook." + k, g["hook"][k]) for k in ("home", "limit"))
    out.update(("save." + k, save.get(k)) for k in ("name", "address", "size"))
    return {k: int(v, 16) if k in NUMBERS and isinstance(v, str) else v for k, v in out.items()}


def load_script(path):
    for d in (path.parent, PATCHES / "common"):
        if str(d) not in sys.path:
            sys.path.insert(0, str(d))
    spec = importlib.util.spec_from_file_location("ports_" + path.stem, str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def script_facts(g, folder):
    """{field: value} for every fact the game's script has as a constant."""
    mod, out = load_script(folder / g["script"]), {}
    for field, names in SCRIPT_NAMES.items():
        for v in (getattr(mod, n, None) for n in names):
            v = v.decode() if isinstance(v, bytes) else v
            if type(v) is (int if field in NUMBERS else str):
                out[field] = v
                break
    if "mailbox" in out and g["disc"] != "SBWC2":           # the seeds' first word; WarCraft II's is START's
        out["mailbox"] += 4
    out["hook.own_file"] = out.get("hook.own_file") == "HOOK.BIN"
    src = text(folder / g["script"])
    if "program.file" not in out and '"%s"' % g["program"]["file"] in src:
        out["program.file"] = g["program"]["file"]
    sums = getattr(mod, "FILES_MD5", {})
    if "program.md5" not in out and g["program"]["file"] in sums:
        out["program.md5"] = sums[g["program"]["file"]]
    for _, _, new in getattr(mod, "SAVES", ()):             # The Legend of Oasis: two saves, the play data shared
        if new.decode() == g.get("save", {}).get("name"):
            out["save.name"] = new.decode()
    return out


def defines(folder):
    """The hook's #defines, its host tests left out: {name: text}, the first of each."""
    out = {}
    for f in sorted(folder.glob("*.[ch]")):
        if "host" not in f.name:
            for name, v in re.findall(r"^[ \t]*#define[ \t]+(\w+)[ \t]+([^\n]+)", text(f), re.M):
                out.setdefault(name, re.sub(r"/\*.*", "", v).strip())
    return out


def number(defs, *names):
    """The first of names with a number in its #define, through one name to the next; None when none has."""
    for n in names:
        v = defs.get(n, "")
        if re.fullmatch(r"[A-Za-z_]\w*", v):
            v = str(number(defs, v))
        m = re.search(r"\b(0x[0-9A-Fa-f]+|\d+)(?=[uUlL]*\b)", v)
        if m:
            return int(m.group(1), 0)
    return None


def value(expr, syms):
    """A linker script's NAME, number, or one + or - of two; a ?: takes its last (the release) side."""
    total, sign = 0, 1
    for w in re.findall(r"\w+|[-+]", expr.split(":")[-1]):
        if w in "+-":
            sign = -1 if w == "-" else 1
        else:
            total += sign * (int(w, 0) if w[0].isdigit() else value(syms[w], syms))
    return total


def linked(folder):
    """(home, limit, symbols) from the hook's linker script. Burning Rangers' code in play is .text2; its start is only
    hook_boot."""
    src = re.sub(r"/\*.*?\*/", "", text(next(folder.glob("*.ld"))), flags=re.S)
    syms = dict(re.findall(r"^(\w+) = ([^;]+);", src, re.M))
    end, home = "_hook_end", r"(?:\s\. = |\.guard )(\w+)"
    if folder.name == "burning-rangers":
        end, home = "_text2_end", r"\.text2 (\w+)"
    return (value(re.search(home, src).group(1), syms),
            value(re.search(r"ASSERT\(%s <= ([^,]+)," % end, src).group(1), syms), syms)


def hook_facts(g, folder):
    defs = defines(folder)
    home, limit, syms = linked(folder)
    seeds = number(defs, "MAILBOX", "MAILBOX_IP")
    out = {"seats": number(defs, "LS_SEATS"), "pad_bytes": number(defs, "LS_PADW"), "hook.home": home, "hook.limit": limit,
           "mailbox": value(syms["_bomb_seed"], syms) if "_bomb_seed" in syms else seeds and seeds + 4}
    tables = "".join(text(h) for h in folder.glob("*.h"))
    in_ram = {f.rsplit("/", 1)[-1] for f in re.findall(r"/\* @table \w+ (\S+)", tables)}
    out["program.where"] = "ram" if g["program"]["file"] in in_ram else "disc"
    out["save.address"] = number(defs, "SAVE_FROM", "SAVE_STAGE", "LS_SAVE_AT", "SAVE")
    out["save.size"] = number(defs, "LS_SAVE_MAX", "SAVE_MAX")
    return out


# --- comparing --------------------------------------------------------------------------------------------------------
def flat(v, path=()):
    """{path: leaf} of nested dicts, lists and sets."""
    if isinstance(v, (set, frozenset)):
        return {path + (x,): "listed" for x in v}
    if isinstance(v, (list, tuple)):
        v = dict(enumerate(v))
    if isinstance(v, dict):
        return {k: x for key, w in v.items() for k, x in flat(w, path + (key,)).items()}
    return {path: v}


NOTHING = "nothing"


def say(v, field=""):
    return "%X" % v if field in NUMBERS and type(v) is int else v if v in (NOTHING, "listed") else repr(v)


def who(p):
    """A list's own key (a title or a match id) -> the disc it is of."""
    out = {}
    for g in p.games + p.utility + p.withdrawn:
        d = g.get("disc", g.get("title"))
        out[g.get("title")] = d
        out.update((int(i, 16), d) for i, _ in all_ids(g))
    return out


def where(path, names):
    key = "%08X" % path[0] if type(path[0]) is int and path[0] > 0xFFFF else str(path[0])
    d = names.get(path[0])
    return " ".join([key] + (["(%s)" % d] if d and d != key else []) + [".".join(str(x) for x in path[1:])]).rstrip()


def differences(name, made, now, names=None):
    a, b = flat(made), flat(now)
    return ["%s: %s: the description says %s, the list has %s" % (name, where(k, names or {}), say(a.get(k, NOTHING)),
                                                                 say(b.get(k, NOTHING)))
            for k in sorted(set(a) | set(b), key=str) if a.get(k, NOTHING) != b.get(k, NOTHING)]


def check_source(g, facts, want, src, needed):
    out = []
    for f in [f for f in want if f in facts or f in needed and want[f] is not None]:
        if f not in facts:
            out.append("%s: %s: %s no longer states it by a name in SCRIPT_NAMES" % (g["disc"], f, src))
        elif facts[f] != want[f]:
            out.append("%s: %s: the description says %s, %s has %s" % (g["disc"], f, say(want[f], f), src,
                                                                       say(facts[f], f)))
    return out


def check_rules(p):
    """The Card Manager's and omsat's own seat rows, used without a feed: by part of a title, so only what they do list."""
    out = []
    rows = r'\(?"([A-Z0-9 ]+)"[,:] \(?(\d+), (\d+), (\d+)\)'
    for name, src in (("OnlineIndex.cs Rules", body(text(MANAGER / "Card/OnlineIndex.cs"), " Rules =", "];")),
                      ("online_idx.py RULES", body(text(ROOT / "tools/omsat/online_idx.py"), "RULES = {", "\n}"))):
        for key, *n in re.findall(rows, src):
            for g in p.games:
                want = [g["seats"], g["min_players"], g["players_per_console"]]
                if key in g["title"] and [int(x) for x in n] != want:
                    out.append("%s: %s (%s) seats: the description says %s, the row %s" % (name, key, g["disc"], want, n))
    lite = re.findall(r'"(\w+)"', body(text(MANAGER / "Online/OnlineLite.cs"), "FallbackDiscs =", ";"))
    return out + ["OnlineLite.cs FallbackDiscs: %s lite: the description does not say so" % d for d in lite
                  if d not in flagged(p.lockstep, "lite")]


def check(p):
    """([difference], [what was compared])."""
    names, out, done = who(p), [], []
    now = today(p)
    for name, made in make(p).items():
        out += differences(name, made, now[name], names)
        done.append("%-36s %d facts" % (name, len(flat(made))))
    n = 0
    for g in p.lockstep:
        folder, want = p.folder[g["disc"]], described(g)
        for facts, src, needed in ((script_facts(g, folder), g["script"], SCRIPT_ONLY),
                                   (hook_facts(g, folder), folder.name + "'s hook", ())):
            out += check_source(g, facts, want, src, needed)
            n += len(set(facts) & set(want))
    out += check_rules(p)
    return out, done + ["%-36s %d facts in %d games" % ("their scripts and hooks", n, len(p.lockstep))]


def show(p, g):
    print(json.dumps(g, indent=2, ensure_ascii=False))
    names, mine = who(p), {g["disc"], g.get("title")}
    for name, made in make(p).items():
        rows = [(k, v) for k, v in flat(made).items() if mine & {k[0], names.get(k[0]), v, str(k[0]).split()[0]}]
        if rows:
            print("\n" + name)
        for k, v in rows:
            print("  %s = %s" % (where(k, names), say(v)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=("check", "show"))
    ap.add_argument("game", nargs="?")
    a = ap.parse_args()
    if (a.what == "show") != bool(a.game):
        ap.error("show GAME, or check")
    sys.path[:0] = [str(HERE), str(ONLINE / "helper"), str(PATCHES / "common")]
    p = Ports()
    if p.problems:
        print("\n".join(p.problems))
        sys.exit(1)
    if a.what == "show":
        return show(p, p.find(a.game))
    try:
        out, done = check(p)
    except ValueError as e:         # a list with the same game twice, or one whose text no longer parses
        raise SystemExit("ports.py: %s" % e)
    print("\n".join(out or done))
    print("%d games, %d differences" % (len(p.games), len(out)))
    sys.exit(1 if out else 0)


if __name__ == "__main__":
    main()
