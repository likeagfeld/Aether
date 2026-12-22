"""menu/host-tests/gen_libupd.py OUT [CARDS_DIR] -- test_libupd's cards and the LIBRARY.IDX the card builders write.

contract/fixtures/scan_tree.json is the base card; each variant adds or removes root names, and may carry a
USEREDIT.INI ([DISCSETS] user disc sets, [MATCH] keys). The expected index is tools/omsat's scan (the Card Manager's
CardScanner is a port of it, pinned to the same goldens) with the Card Manager's rebuild applied as CardRebuilder.Run
does: [MATCH] keys (ForcedKeys), DiscSets.Resolve/Apply (user sets, then discsets.assign over the rest; ported below
from DiscSets.cs and DiscSetOverrides.cs), the user's titles by path, build date 0 (the menu has no clock to write).
With CARDS_DIR, each variant is also written there as a card folder (IP.BIN headers, cue sheets, aether/USEREDIT.INI)
and its expected index as <name>.idx, for a check against the Card Manager itself. Also contract/fixtures/discsets.json
as C, for the Assign port."""
import copy
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from omsat import discsets  # noqa: E402
from omsat.cardscan import TreeSource, scan  # noqa: E402
from omsat.gamesdb import read_gamesdb  # noqa: E402
from omsat.libidx import write_libidx  # noqa: E402

FIX = ROOT / "contract" / "fixtures"
TITLES = {"Racing/Sega Rally/rally.iso": "My Rally", "RPG/Grandia/disc1.cue": "Grandia Remix",
          "RPG/Grandia/disc2.cue": "Grandia Remix", "Homebrew/a.iso": "Alpha",
          "Classic Online/USA/Duke Nukem 3D/duke.iso": "Duke Classic"}


def c(s):
    """gen_cases.py's: octal escapes outside printable ASCII, and "?" escaped too (no trigraphs)"""
    if s is None:
        return "NULL"
    out = []
    for b in s.encode("utf-8"):
        if b in (0x22, 0x5C, 0x3F):
            out.append("\\" + chr(b))
        elif 0x20 <= b < 0x7F:
            out.append(chr(b))
        else:
            out.append("\\%03o" % b)
    return '"' + "".join(out) + '"'


def variants():
    base = json.loads((FIX / "scan_tree.json").read_text(encoding="utf-8"))
    add = copy.deepcopy(base)
    add["tree"][""]["dirs"] += ["Lunar", "Zed Game"]
    add["tree"][""]["files"] += ["new.iso"]
    add["tree"]["Lunar"] = {"dirs": [], "files": ["Lunar (Disc 1).iso", "Lunar (Disc 2).iso"]}
    add["tree"]["Zed Game"] = {"dirs": [], "files": ["zed.iso"]}
    add["sysids"]["Lunar/Lunar (Disc 1).iso"] = {"product": "T-27901G", "area": "J", "device": "CD-1/2", "title": "LUNAR"}
    add["sysids"]["Lunar/Lunar (Disc 2).iso"] = {"product": "T-27901G", "area": "J", "device": "CD-2/2", "title": "LUNAR"}
    add["sysids"]["Zed Game/zed.iso"] = {"product": "T-9999X", "area": "U", "device": "CD-1/1", "title": "ZED"}
    add["sysids"]["new.iso"] = {"product": "HB-0009", "area": "JTUE", "device": "CD-1/1", "title": "NEW"}
    rem = copy.deepcopy(base)
    drop(rem, "Homebrew")
    rem["tree"][""]["files"].remove("loose.iso")
    del rem["sysids"]["loose.iso"]
    both = copy.deepcopy(add)
    drop(both, "RPG")
    drop(both, "Racing")
    # a new disc that joins a game whose other disc is already on the card (its own folder, as Redump names them)
    j1 = copy.deepcopy(base)
    j1["tree"][""]["dirs"] += ["Lunar (Disc 1)"]
    j1["tree"]["Lunar (Disc 1)"] = {"dirs": [], "files": ["lunar.iso"]}
    j1["sysids"]["Lunar (Disc 1)/lunar.iso"] = {"product": "T-27901G", "area": "J", "device": "CD-1/2", "title": "LUNAR"}
    j2 = copy.deepcopy(j1)
    j2["tree"][""]["dirs"] += ["Lunar (Disc 2)"]
    j2["tree"]["Lunar (Disc 2)"] = {"dirs": [], "files": ["lunar.iso"]}
    j2["sysids"]["Lunar (Disc 2)/lunar.iso"] = {"product": "T-27901G", "area": "J", "device": "CD-2/2", "title": "LUNAR"}
    # the user's sets and keys: a pair made of two single discs, Grandia's disc 2 split off, a set of one disc (no
    # set), and a new game's key chosen by hand
    u1 = copy.deepcopy(j1)
    u1["useredit"] = USEREDIT
    u2 = copy.deepcopy(j2)
    for k in ("Zed Game",):
        u2["tree"][""]["dirs"].append(k)
    u2["tree"]["Zed Game"] = {"dirs": [], "files": ["zed.iso"]}
    u2["sysids"]["Zed Game/zed.iso"] = {"product": "T-9999X", "area": "U", "device": "CD-1/1", "title": "ZED"}
    u2["useredit"] = USEREDIT
    # games added and removed inside folders the index lists (no root name changes): a nested online bucket, Homebrew
    # (a renamed game in it), Racing (one game gone)
    n1 = copy.deepcopy(base)
    n1["tree"][""]["dirs"] += ["Classic Online"]
    n1["tree"]["Classic Online"] = {"dirs": ["Japan", "USA"], "files": []}
    n1["tree"]["Classic Online/Japan"] = {"dirs": ["Keriotosse"], "files": []}
    n1["tree"]["Classic Online/Japan/Keriotosse"] = {"dirs": [], "files": ["k.iso"]}
    n1["tree"]["Classic Online/USA"] = {"dirs": ["Saturn Bomberman", "Duke Nukem 3D"], "files": []}
    n1["tree"]["Classic Online/USA/Saturn Bomberman"] = {"dirs": [], "files": ["sb.iso"]}
    n1["tree"]["Classic Online/USA/Duke Nukem 3D"] = {"dirs": [], "files": ["duke.iso"]}
    n1["sysids"]["Classic Online/Japan/Keriotosse/k.iso"] = {"product": "T-30306G", "area": "J", "device": "CD-1/1",
                                                              "title": "KERIOTOSSE"}
    n1["sysids"]["Classic Online/USA/Saturn Bomberman/sb.iso"] = {"product": "MK-81070", "area": "U",
                                                                   "device": "CD-1/1", "title": "BOMBERMAN"}
    n1["sysids"]["Classic Online/USA/Duke Nukem 3D/duke.iso"] = {"product": "T-12520H", "area": "U",
                                                                  "device": "CD-1/1", "title": "DUKE"}
    n2 = copy.deepcopy(n1)
    n2["tree"]["Classic Online/USA"]["dirs"].append("Daytona CCE")
    n2["tree"]["Classic Online/USA/Daytona CCE"] = {"dirs": [], "files": ["d.iso"]}
    n2["sysids"]["Classic Online/USA/Daytona CCE/d.iso"] = {"product": "MK-81024", "area": "U", "device": "CD-1/1",
                                                             "title": "DAYTONA CCE"}
    n2["tree"]["Homebrew"]["files"].append("c.iso")
    n2["sysids"]["Homebrew/c.iso"] = {"product": "HB-0010", "area": "JTUE", "device": "CD-1/1", "title": "C"}
    n2["tree"]["Racing"]["dirs"].remove("Sega Rally")
    del n2["tree"]["Racing/Sega Rally"]
    del n2["sysids"]["Racing/Sega Rally/rally.iso"]
    # 2026-12-10 (the AETHER card): a disc added to the AetherOnlineGames bucket (SBLINK) waited for the round robin's
    # turn of that row (~32 late start-ups); O2 is O1 with it
    o1 = copy.deepcopy(n1)
    o1["tree"][""]["dirs"] += ["AetherOnlineGames"]
    o1["tree"]["AetherOnlineGames"] = {"dirs": ["SBBOMB"], "files": []}
    o1["tree"]["AetherOnlineGames/SBBOMB"] = {"dirs": [], "files": ["SBBOMB.iso"]}
    o1["sysids"]["AetherOnlineGames/SBBOMB/SBBOMB.iso"] = {"product": "SB-BOMB", "area": "JTUE", "device": "CD-1/1",
                                                          "title": "SATURN BOMBERMAN"}
    o2 = copy.deepcopy(o1)
    o2["tree"]["AetherOnlineGames"]["dirs"].append("SBLINK")
    o2["tree"]["AetherOnlineGames/SBLINK"] = {"dirs": [], "files": ["SBLINK.iso"]}
    o2["sysids"]["AetherOnlineGames/SBLINK/SBLINK.iso"] = {"product": "SB-LINK", "area": "JTUE", "device": "CD-1/1",
                                                          "title": "LINK TEST"}
    # 2026-12-18: a disc added by hand to a subfolder of a bucket waited for that row's turn just the same; O3 is O1 with it
    o3 = copy.deepcopy(o1)
    o3["tree"]["Classic Online/USA"]["dirs"].append("Daytona CCE")
    o3["tree"]["Classic Online/USA/Daytona CCE"] = {"dirs": [], "files": ["d.iso"]}
    o3["sysids"]["Classic Online/USA/Daytona CCE/d.iso"] = {"product": "MK-81024", "area": "U", "device": "CD-1/1",
                                                             "title": "DAYTONA CCE"}
    return [("BASE", base), ("ADD", add), ("REM", rem), ("BOTH", both), ("J1", j1), ("J2", j2), ("U1", u1), ("U2", u2),
            ("N1", n1), ("N2", n2), ("O1", o1), ("O2", o2), ("O3", o3)]


USEREDIT = """[GS-9047]
title=Sega Rally Championship

[DISCSETS]
Homebrew/a.iso=1 Homebrew Pair
Homebrew/b.iso=2 homebrew pair
RPG/Grandia/disc2.cue=0
Racing/Sega Rally/rally.iso=1a Lonely
Homebrew/a.iso=2 Ignored
bad line
Homebrew/openmenu/game.iso=x Not A Number

[MATCH]
Zed Game/zed.iso=GS-9001
"""


def parse_discsets(text):
    """DiscSetOverrides.Parse: [{name, split, members: [(path, disc, alt)]}] in the file's order"""
    sets, by_name, split, seen, insec = [], {}, None, set(), False
    for raw in text.replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if not line or line[0] == "#":
            continue
        if line[0] == "[" and line.endswith("]"):
            insec = line[1:-1].strip() == "DISCSETS"
            continue
        if not insec:
            continue
        eq = line.rfind("=")
        if eq <= 0:
            continue
        path, v = line[:eq].strip(), line[eq + 1:].strip()
        if not path or path in seen:
            continue
        seen.add(path)
        if v == "0":
            if split is None:
                split = {"name": "", "split": True, "members": []}
                sets.append(split)
            split["members"].append((path, 0, False))
            continue
        sp = v.find(" ")
        if sp < 0:
            seen.discard(path)
            continue
        num, name = v[:sp], "".join(ch for ch in v[sp + 1:] if ch >= " " and ch not in "=\x7f").strip()
        alt = num.endswith("a")
        if alt:
            num = num[:-1]
        if not name or not num.isdigit() or not num.isascii() or not 1 <= int(num) <= 9:
            seen.discard(path)
            continue
        key = name.lower()
        if key not in by_name:
            by_name[key] = {"name": name, "split": False, "members": []}
            sets.append(by_name[key])
        by_name[key]["members"].append((path, int(num), alt))
    return sets


def parse_match(text):
    o, insec = {}, False
    for raw in text.replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if not line or line[0] == "#":
            continue
        if line[0] == "[" and line.endswith("]"):
            insec = line[1:-1].strip() == "MATCH"
            continue
        if not insec:
            continue
        eq = line.rfind("=")
        if eq < 0:
            continue
        path, key = line[:eq].strip(), line[eq + 1:].strip()
        if path and key:
            o[path] = key
    return o


def resolve(items, edits):
    """DiscSets.Resolve: [(user, [(index, disc, alt)])] in LIBRARY.IDX order of their first image, at most 4,095"""
    idx = {}
    for i, it in enumerate(items):
        idx.setdefault(it[0], i)
    taken, user = set(), []
    for e in edits:
        present = [m for m in e["members"] if m[0] in idx and idx[m[0]] not in taken]
        for m in present:
            taken.add(idx[m[0]])
        if e["split"]:
            continue
        groups = {}
        for m in present:
            if 1 <= m[1] <= 9:
                groups.setdefault(m[1], []).append(m)
        ms = []
        for d, lst in groups.items():
            lead = next((k for k, m in enumerate(lst) if not m[2]), 0)
            ms += [(idx[m[0]], d, k != lead) for k, m in enumerate(lst)]
        if len({m[1] for m in ms}) >= 2:
            user.append((True, ms))
    rest = [i for i in range(len(items)) if i not in taken]
    flags = discsets.assign([items[i] for i in rest])
    det = {}
    for k, i in enumerate(rest):
        if flags[k] >> 4:
            det.setdefault(flags[k] >> 4, []).append((i, items[i][2], bool(flags[k] & 4)))
    out = user + [(False, ms) for ms in det.values()]
    out.sort(key=lambda r: min(m[0] for m in r[1]))
    return out[:4095]


def drop(v, top):
    v["tree"][""]["dirs"].remove(top)
    for k in [k for k in v["tree"] if k == top or k.startswith(top + "/")]:
        del v["tree"][k]
    for d in ("sysids", "cues"):
        for k in [k for k in v[d] if k.startswith(top + "/")]:
            del v[d][k]


def index(v, keys, aliases, titles):
    """CardRebuilder.Run's LIBRARY.IDX for the card v: scan with ForcedKeys, DiscSets.Apply with the user's sets, titles"""
    r = scan(TreeSource(v["tree"], v["sysids"], v["cues"]), keys, aliases, 0)
    text = v.get("useredit", "")
    for e in r.entries:
        e.key = parse_match(text).get(e.path, e.key)
    items = [(e.path, r.products.get(e.path, ""), e.disc, e.disc_total) for e in r.entries]
    for s, (is_user, ms) in enumerate(resolve(items, parse_discsets(text))):
        total = max(m[1] for m in ms)
        for i, disc, alt in ms:
            r.entries[i].sets = (s + 1) << 4 | (discsets.FLAG_ALT if alt else 0)
            if is_user:
                r.entries[i].disc, r.entries[i].disc_total = disc, total
    for e in r.entries:
        e.title_override = titles.get(e.path, "")
    return write_libidx(r.entries, r.folders, r.fingerprint, 0)


def blob(name, b):
    return f"static const uint8_t {name}[{len(b)}] = {{ " + ", ".join(str(x) for x in b) + " };\n"


def write_card(root, v):
    """the card v as folders: as test_libupd.c's card() writes it (IP.BIN headers from omsat.iphdr, cue FILE lines)"""
    import shutil
    from omsat.iphdr import make_system_id
    if root.exists():
        shutil.rmtree(root)
    for path, node in v["tree"].items():
        d = root / path
        d.mkdir(parents=True, exist_ok=True)
        for f in node["files"]:
            (d / f).write_bytes(b"x")
    for path, f in v["sysids"].items():
        ip = make_system_id(**f).ljust(2048, b"\0")
        if path.endswith(".cue"):
            names = v["cues"].get(path) or [Path(path).stem + ".bin"]
            text = "".join(f'FILE "{n}" BINARY\r\n' for n in names) + "  TRACK 01 MODE1/2048\r\n"
            (root / path).write_bytes(text.encode())
            (root / path).parent.joinpath(names[0]).write_bytes(ip)
        else:
            (root / path).write_bytes(ip)
    (root / "aether").mkdir(exist_ok=True)
    if v.get("useredit"):
        (root / "aether" / "USEREDIT.INI").write_text(v["useredit"], encoding="utf-8")


def main(out, cards=None):
    recs, _, aliases = read_gamesdb((FIX / "tiny.games.db").read_bytes())
    keys = [r.key for r in recs]
    o = ["/* generated by menu/host-tests/gen_libupd.py -- do not edit */\n"]
    names = []
    for name, v in variants():
        for i, (path, node) in enumerate(v["tree"].items()):
            o.append(f"static const char *const {name}_D{i}[] = {{ " + ", ".join(c(x) for x in node["dirs"] + [None]) + " };\n")
            o.append(f"static const char *const {name}_F{i}[] = {{ " + ", ".join(c(x) for x in node["files"] + [None]) + " };\n")
        o.append(f"static const lu_dir {name}_DIRS[] = {{\n")
        for i, path in enumerate(v["tree"]):
            o.append(f"  {{ {c(path)}, {name}_D{i}, {name}_F{i} }},\n")
        o.append("  { NULL, NULL, NULL } };\n")
        o.append(f"static const lu_sys {name}_SYS[] = {{\n")
        for p, f in v["sysids"].items():
            cue = v["cues"].get(p)
            o.append(f"  {{ {c(p)}, {c(f['product'])}, {c(f['area'])}, {c(f['device'])}, {c(f['title'])}, "
                     f"{c('|'.join(cue) if cue else None)} }},\n")
        o.append("  { NULL, NULL, NULL, NULL, NULL, NULL } };\n")
        o.append(blob(f"{name}_CM", index(v, keys, aliases, TITLES)))      # the Card Manager's, with the titles
        o.append(blob(f"{name}_SCAN", index(v, keys, aliases, {})))        # a card with no index: no titles
        o.append(f"static const char {name}_UE[] = {c(v.get('useredit', ''))};\n")
        names.append(name)
        if cards:
            write_card(Path(cards) / name, v)
            (Path(cards) / f"{name}.idx").write_bytes(index(v, keys, aliases, TITLES))
    ds = json.loads((FIX / "discsets.json").read_text(encoding="utf-8"))["cases"]
    o.append("static const struct { const char *path, *product; unsigned disc, total, set, alt; } DS[] = {\n")
    for x in ds:
        o.append(f"  {{ {c(x['path'])}, {c(x['product'])}, {x['disc']}u, {x['total']}u, {x['set']}u, {int(x['alt'])}u }},\n")
    o.append("};\n")
    o.append(f"#define DS_N {len(ds)}u\n")
    Path(out).write_text("".join(o), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
