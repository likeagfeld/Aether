#!/usr/bin/env python3
"""What each lockstep game's match id was given for: pins.json has, beside the id, the CRC of the disc's own game data (roomdisc.py's
stamp: the hook, and a sum over the rest of the disc) and a sum of the sources the hook and the disc's changes are made from.

  pins.py record DISC BUILT.cue ...   the row of a disc rebuild.py built; refused when its game data changed and its id did not

mkonline.py builds a disc with its pinned id whatever the hook is, so two copies with other hooks could meet in a room and desync.
rebuild.py compares a built disc with its row; test_pins.py compares the sources, with no disc and no compiler.
The discs for both modems (mkonline.py ADAPTER_IDS) have theirs in pins_adapter.json, with the adapter's module in the sum:
  pins.py record --adapter DISC BUILT.cue ...
DISC - instead of a cue: a disc nobody has built yet. Its row has no data; the first build's is recorded.
A hook changed: give the game a new id in mkonline.py (NEXT_IDS; the old one to RETIRED_IDS) and helper/sbhelper.py, rebuild, record.
Nothing in the shared step changed: KEPT_IDS, with the reason, and the old and the new disc played against each other.
Sources changed but the disc did not: record alone."""
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mkonline  # noqa: E402

PATCHES, FILE = HERE.parent / "patches", HERE / "pins.json"
ADAPTER_FILE, MODULE = HERE / "pins_adapter.json", ("common/p2mod/p2mod.c", "common/p2mod/p2mod.ld")
C_TOKENS = re.compile(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|/\*.*?\*/|//[^\n]*', re.S)


# Game data that may change under its id, with the reason: nothing in the shared step moves, so a copy from before plays in step with one from after.
KEPT_IDS = {
    # Three Dirty Dwarves: its hook reads the modem behind the game's V-BLANK-OUT routine, no longer before it. Only the time of that read moved.
    "9E1A2E02": "DC541FA7",
    "69E5D321": "ED7B82B4",
    # Winter Heat: in a wait its hook holds back the VDP2's registers. Only when a picture is shown moved.
    "C8377E6E": "8B326CAE",
    "7D2AEB53": "88B108A2",
}


def plain_c(text):
    """C, assembler or a linker script without comments, blank lines and spacing."""
    text = C_TOKENS.sub(lambda m: m.group() if m.group()[0] in "\"'" else " ", text)
    return "\n".join(x for x in (" ".join(line.split()) for line in text.split("\n")) if x)


def plain_script(text):
    """Python or make without whole-line comments and blank lines."""
    return "\n".join(x.rstrip() for x in text.split("\n") if x.strip() and not x.lstrip().startswith("#"))


def sources(disc, root=PATCHES, adapter=False):
    """The files under root that DISC's hook and patch step are made from: the folder's C, assembler, linker script and Makefile,
    its mk*.py, and all they include or import from root. adapter: and the adapter's module."""
    script = root / mkonline.GAMES[disc].patch[0]
    folder, common = script.parent, root / "common"
    todo = [script, folder / "Makefile"] + sorted(
        p for d in (folder, folder / "glue", folder / "game") if d.is_dir() for p in d.iterdir()
        if p.suffix in (".c", ".S", ".ld") and not p.name.startswith("host_"))
    todo += [root / m for m in MODULE] if adapter else []
    done = {}
    while todo:
        p = todo.pop()
        if p in done:
            continue
        text = done[p] = p.read_bytes().decode("utf-8").replace("\r", "")
        if p.suffix == ".py":
            names = [n + ".py" for n in re.findall(r"^\s*(?:import|from)\s+(\w+)", text, re.M)]
        elif p.name == "Makefile" or p.suffix == ".mk":
            names = re.findall(r"^include\s+(\S+)", text, re.M)
        else:
            names = re.findall(r'^\s*#\s*include\s+"([^"]+)"', text, re.M)
        for n in names:
            at = next((q for d in (p.parent, folder, folder / "glue", folder / "game", common) for q in [(d / n).resolve()] if q.is_file()), None)
            if at:
                todo.append(at)
            elif p.suffix != ".py" and "host" not in n:        # a host test's own header (CDB_HOST): never in a hook
                raise SystemExit("%s: %s names %s, not found" % (disc, p.name, n))
    return done


def source_sum(disc, root=PATCHES, adapter=False):
    h = hashlib.md5(repr([str(a) for a in mkonline.GAMES[disc].args if not Path(str(a)).is_absolute()]).encode())
    if adapter:                                             # its place and its visits, and how the jumps are put in
        import adapterfile
        head, rest = (HERE / "adapterfile.py").read_bytes().decode("utf-8").replace("\r", "").split("\nGAMES = {\n")
        row = adapterfile.GAMES.get(mkonline.GAMES[disc].patch[0].split("/")[0])        # not the other games' rows
        h.update(plain_script(head + rest.split("\n}\n", 1)[1] + "\n" + repr(row and tuple(row))).encode("utf-8"))
    root = Path(root).resolve()
    for p, text in sorted((p.resolve().relative_to(root).as_posix(), t) for p, t in sources(disc, root, adapter).items()):
        plain = plain_script if p.endswith((".py", ".mk", "Makefile")) else plain_c
        h.update(("\0%s\0%s" % (p, plain(text))).encode("utf-8"))
    return h.hexdigest()


def load(adapter=False):
    return json.loads((ADAPTER_FILE if adapter else FILE).read_text(encoding="utf-8"))


def text(table):
    return "{\n" + ",\n".join(" %s: %s" % (json.dumps(d), json.dumps(table[d], sort_keys=True)) for d in sorted(table)) + "\n}\n"


def source_problems(disc, adapter=False):
    row = load(adapter).get(disc)
    if row and row["sources"] == source_sum(disc, adapter=adapter):
        return []
    return ["%s: the hook's sources are not the ones id %s was given for: rebuild the disc; if its game data changed, a new id; then pins.py "
            "record" % (disc, row["id"] if row else "?")]


def disc_problems(row, match_id, data):
    """A built disc's game data under an id that was given for other data. A new id has no row until it is recorded (test_pins.py)."""
    if row and row["id"] == match_id and row["data"] not in (None, data, KEPT_IDS.get(match_id)):
        return ["the game data changed (%s, was %s) under the unchanged id %s: it needs a new match id" % (data, row["data"], match_id)]
    return []


def put(table, disc, match_id, data, source):
    bad = disc_problems(table.get(disc), match_id, data)
    if bad:
        raise SystemExit("%s: %s" % (disc, bad[0]))
    table[disc] = {"id": match_id, "data": data, "sources": source}


def disc_ids(track1):
    """(match id, game-data CRC) in a disc's stamp, checked against the disc."""
    import mkdisc
    import roomdisc
    track = mkdisc.Track(track1)
    roomdisc.check_disc(track)
    ids = roomdisc.parse_stamp(roomdisc.read_stamp(track) or b"")
    if not ids:
        raise SystemExit("%s: no ids in sector 16" % track1)
    return "%08X" % ids.match_id, "%08X" % ids.data_crc


def main(argv):
    mkonline.ADAPTER = adapter = "--adapter" in argv
    argv, file = [a for a in argv if a != "--adapter"], ADAPTER_FILE if adapter else FILE
    if len(argv) < 3 or argv[0] != "record" or len(argv) % 2 == 0:
        sys.exit(__doc__)
    table = load(adapter) if file.is_file() else {}
    for disc, cue in zip(argv[1::2], argv[2::2]):
        match_id, data = (mkonline.pinned_id(disc), None) if cue == "-" else disc_ids(mkonline.first_file(Path(cue)))
        if match_id != mkonline.pinned_id(disc):
            sys.exit("%s: the disc's id is %s, the pinned one %s" % (disc, match_id, mkonline.pinned_id(disc)))
        put(table, disc, match_id, data, source_sum(disc, adapter=adapter))
        print(disc, table[disc])
    file.write_bytes(text(table).encode("utf-8"))


if __name__ == "__main__":
    main(sys.argv[1:])
