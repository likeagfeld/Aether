#!/usr/bin/env python3
"""mkrooms.py: the helper's list of room programs (sbhelper.py's ROOM_PROGRAMS), written from the feed (aether/games.json).

    python3 mkrooms.py write                  sbhelper.py's table from the feed
    python3 mkrooms.py check                  the feed's room programs, and the helper's table against them (also a test)
    python3 mkrooms.py retire ID [DISC ...]   that room program retired for these games (default: every game that has it),
                                              then write; the newest retired: the last one before it that is fine is newest
    python3 mkrooms.py program VERSION FILE   a new room program (sb/build/switchboard.bin) in the feed: its file kept beside
                                              the feed as rooms/<id>.bin, and its entry in "room_programs"
    python3 mkrooms.py add DISC CUE           that finished disc's row, read from the disc, in the feed as DISC's newest (the
                                              newest until now is fine), then write; after its entry and its room program

The feed:
  "room_programs": [{"id", "version", "file", "sha256"}]   each room program: its CRC-32 (8 hex digits; roomdisc.py's
        program_id), its version in words ("1.2") and its file beside the feed. What is not here cannot be newest.
  a game's "rooms": [{"id", "game", "data", "build", "body", "state"}]   its discs, oldest first: the room program's id, the
        game's version ("v0.9"), the two checksums that disc sends (8 hex digits), the md5 of the disc but for its room program
        (roomdisc.py's body_md5, lower case: the Card Manager knows an updated disc by it), and newest, fine or retired.
A game with no "rooms" (every one so far) is not on the helper's list and nothing is checked for it."""

import argparse
import hashlib
import json
import os
import re
import sys
import zlib

ONLINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FEED = os.path.join(ONLINE, "aether", "games.json")
HELPER = os.path.join(ONLINE, "helper", "sbhelper.py")
STATES = ("newest", "fine", "retired")
TABLE = re.compile(r"(?m)^ROOM_PROGRAMS = \{(?:\}|\n(?:    .*\n)*\})$")
HEX8 = re.compile(r"^[0-9A-F]{8}$")
MD5 = re.compile(r"^[0-9a-f]{32}$")
WORDS = re.compile(r"^[ -!#-\[\]-~]{1,12}$")      # printable, no quote or backslash: it goes into Python source


class ListError(Exception):
    pass


def load(path=None):
    with open(path or FEED, encoding="utf-8") as f:
        return json.load(f)


def _programs(feed):
    return {p.get("id"): p for p in feed.get("room_programs", [])}


def feed_problems(feed, folder=None):
    """[what is wrong with the feed's room programs]; folder: where their files are (the feed's own)."""
    out, folder = [], folder or os.path.dirname(FEED)
    programs = _programs(feed)
    if len(programs) != len(feed.get("room_programs", [])):
        out.append("room_programs: an id is there twice")
    for pid, p in programs.items():
        if not HEX8.match(pid or "") or not WORDS.match(p.get("version") or ""):
            out.append("room_programs: %r: a bad id or version" % (pid,))
            continue
        try:
            with open(os.path.join(folder, p.get("file") or ""), "rb") as f:
                data = f.read()
        except OSError:
            out.append("room program %s: its file %r is not there" % (pid, p.get("file")))
            continue
        if hashlib.sha256(data).hexdigest() != p.get("sha256"):
            out.append("room program %s: %s is not the file its sha256 names" % (pid, p["file"]))
        crc = "%08X" % (zlib.crc32(data + bytes(-len(data) % 4)) & 0xFFFFFFFF)      # zero-filled as on a disc
        if crc != pid:
            out.append("room program %s: %s has the id %s" % (pid, p["file"], crc))
    seen = set()
    for e in feed["games"]:
        rows = e.get("rooms")
        if rows is None:
            continue
        name = e["disc"]
        if e["match_id"] in seen:
            out.append("%s: its match id has another list" % name)
        seen.add(e["match_id"])
        bad = [r for r in rows if not (all(HEX8.match(r.get(k) or "") and int(r[k], 16) for k in ("id", "data", "build"))
                                       and MD5.match(r.get("body") or "") and WORDS.match(r.get("game") or "")
                                       and r.get("state") in STATES)]
        if bad or not rows:
            out.append("%s: a bad row in rooms: %r" % (name, bad))
            continue
        if len({(r["data"], r["build"]) for r in rows}) != len(rows):
            out.append("%s: two rows are the same disc" % name)
        newest = [r for r in rows if r["state"] == "newest"]
        if len(newest) != 1:
            out.append("%s: %d room programs are newest, not 1" % (name, len(newest)))
        out += ["%s: its newest room program %s is not in the feed" % (name, r["id"]) for r in newest
                if r["id"] not in programs]
        out += ["%s: room program %s has no version in the feed" % (name, r["id"]) for r in rows
                if r["state"] != "newest" and r["id"] not in programs]
    return out


def table(feed):
    """ROOM_PROGRAMS' source text."""
    programs, out = _programs(feed), []
    for e in sorted(feed["games"], key=lambda e: e["match_id"] or ""):
        if e.get("rooms"):
            rows = ["(0x%s, 0x%s, 0x%s, \"%s\", \"%s\", \"%s\")" % (r["data"], r["build"], r["id"], r["state"], r["game"],
                                                                    programs[r["id"]]["version"]) for r in e["rooms"]]
            out.append("    0x%s: (%s,),\n" % (e["match_id"], (",\n" + " " * 17).join(rows)))
    return "ROOM_PROGRAMS = {%s}" % ("\n" + "".join(out) if out else "")


def problems(feed=None, helper=None, folder=None):
    feed = load() if feed is None else feed
    out = feed_problems(feed, folder)
    if not out:
        with open(helper or HELPER, encoding="utf-8") as f:
            m = TABLE.search(f.read())
        if not m or m.group(0) != table(feed):
            out.append("sbhelper.py's ROOM_PROGRAMS is not the feed's: run mkrooms.py write")
    return out


def write(feed=None, helper=None, folder=None):
    feed, helper = load() if feed is None else feed, helper or HELPER
    bad = feed_problems(feed, folder)
    if bad:
        raise ListError("; ".join(bad))
    with open(helper, encoding="utf-8") as f:
        text = f.read()
    new, n = TABLE.subn(lambda m: table(feed), text)
    if n != 1:
        raise ListError("%s has %d ROOM_PROGRAMS tables" % (helper, n))
    if new != text:
        with open(helper, "w", encoding="utf-8", newline="\n") as f:
            f.write(new)


def retire(feed, pid, discs=(), folder=None):
    """feed with room program pid retired (in place); ListError, and nothing changed, unless each game keeps a newest one
    that is in the feed."""
    todo = []
    for e in feed["games"]:
        rows = e.get("rooms") or []
        if not any(r["id"] == pid for r in rows) or (discs and e["disc"] not in discs):
            continue
        states = ["retired" if r["id"] == pid else r["state"] for r in rows]
        if "newest" not in states:
            i = max((i for i, s in enumerate(states) if s == "fine"), default=None)
            if i is None:
                raise ListError("%s: no other room program is left to be newest" % e["disc"])
            states[i] = "newest"
        todo.append((rows, states))
    if not todo:
        raise ListError("no game has room program %s" % pid)
    was = [[r["state"] for r in rows] for rows, _ in todo]
    for rows, states in todo:
        for r, s in zip(rows, states):
            r["state"] = s
    bad = feed_problems(feed, folder)
    if bad:
        for (rows, _), states in zip(todo, was):
            for r, s in zip(rows, states):
                r["state"] = s
        raise ListError("; ".join(bad))


def _tools():
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    import mkdisc
    import roomdisc
    return mkdisc, roomdisc


def add_program(feed, version, path, folder=None):
    """The room program at path as version: its file and its entry (feed in place); its id. ListError, and nothing
    written, unless it is a bare room program whose id and version the feed does not have."""
    folder, roomdisc = folder or os.path.dirname(FEED), _tools()[1]
    try:
        with open(path, "rb") as f:
            data = f.read()
        roomdisc.check_program(data)
    except (OSError, SystemExit) as x:
        raise ListError("%s: %s" % (path, x))
    if not WORDS.match(version):
        raise ListError("%r: a version is 1 to 12 printable characters" % version)
    pid, was = "%08X" % roomdisc.program_id(data), feed.get("room_programs", [])
    for p in was:
        if pid == p.get("id") or version == p.get("version"):
            raise ListError("the feed already has room program %s, version %s" % (p.get("id"), p.get("version")))
    name = "rooms/%s.bin" % pid
    os.makedirs(os.path.join(folder, "rooms"), exist_ok=True)
    with open(os.path.join(folder, *name.split("/")), "wb") as f:
        f.write(data)
    feed["room_programs"] = was + [{"id": pid, "version": version, "file": name, "sha256": hashlib.sha256(data).hexdigest()}]
    return pid


def add(feed, disc, cue, folder=None):
    """The disc at cue as disc's newest row, every value read from the disc, the newest until now fine (feed in place);
    ListError, and nothing changed, unless it is the disc of the feed's entry, as built, with its ids."""
    mkdisc, roomdisc = _tools()
    e = next((e for e in feed["games"] if e["disc"] == disc), None)
    if e is None:
        raise ListError("%s is not in the feed" % disc)
    try:
        track = mkdisc.Track(os.path.join(os.path.dirname(os.path.abspath(cue)), mkdisc.parse_cue(cue)[0]))
        if hashlib.md5(track.data).hexdigest() != e["target"]["track01_md5"]:
            raise ListError("%s: %s is not the disc its entry in the feed makes" % (disc, cue))
        body = roomdisc.check_disc(track)[0]
        ids = roomdisc.parse_stamp(roomdisc.read_stamp(track) or b"")
    except (OSError, SystemExit) as x:
        raise ListError("%s: %s" % (disc, x))
    if ids is None or "%08X" % ids.match_id != e["match_id"]:
        raise ListError("%s: %s has no ids of this game" % (disc, cue))
    new = {"id": "%08X" % ids.room_id, "game": e["version"], "data": "%08X" % ids.data_crc,
           "build": "%08X" % ids.whole_crc, "body": body, "state": "newest"}
    was = e.get("rooms")
    if any((r["data"], r["build"]) == (new["data"], new["build"]) for r in was or []):
        raise ListError("%s: this disc already has its row" % disc)
    e["rooms"] = [dict(r, state="fine") if r["state"] == "newest" else r for r in was or []] + [new]
    bad = feed_problems(feed, folder)
    if bad:
        if was is None:
            del e["rooms"]
        else:
            e["rooms"] = was
        raise ListError("; ".join(bad))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("write")
    sub.add_parser("check")
    r = sub.add_parser("retire")
    r.add_argument("id")
    r.add_argument("discs", nargs="*")
    p = sub.add_parser("program")
    p.add_argument("version")
    p.add_argument("file")
    n = sub.add_parser("add")
    n.add_argument("disc")
    n.add_argument("cue")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "write":
            write()
        elif a.cmd in ("retire", "add", "program"):
            feed = load()
            if a.cmd == "add":
                add(feed, a.disc, a.cue)
            elif a.cmd == "program":
                print("room program %s, version %s" % (add_program(feed, a.version, a.file), a.version))
            else:
                retire(feed, a.id.upper(), a.discs)
            with open(FEED, "w", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(feed, indent=1) + "\n")
            write(feed)
        elif a.cmd != "check":
            ap.print_help()
            return 2
        bad = problems()
    except ListError as x:
        bad = [str(x)]
    for b in bad:
        print("mkrooms: %s" % b, file=sys.stderr)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
