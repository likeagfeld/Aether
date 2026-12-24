#!/usr/bin/env python3
"""feedcheck.py: the release check of the feed's room program rows (aether/games.json): every disc with rows has its
newest build added.

    python3 feedcheck.py           each game with rows: its newest row is the disc its entry makes, by the game's
                                   version (needs no disc; also a test, test_feedcheck.py)
    python3 feedcheck.py DISCS     and against the finished discs in DISCS (mkonline.py's folder for each): a disc is
                                   its entry's target, and its own ids and body are its game's newest row

Why: mkaether.py make carries a game's rows over to its new entry, so a rebuilt game whose `mkrooms.py add DISC CUE`
was forgotten still says the disc before it is the newest. A player with that older disc is then offered no update,
and the new disc has no row. mkrooms.py check has no disc and no version to tell.
make gives a changed disc a higher version and add writes the entry's version into its row, so the newest row's
"game" is the entry's version exactly when add ran after the last make. With DISCS the row is compared with the disc.
"""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FEED = os.path.join(os.path.dirname(HERE), "aether", "games.json")


def problems(feed):
    """[what is wrong]: a game with rows whose newest row is not for its entry's version."""
    out = []
    for e in feed["games"]:
        rows = e.get("rooms")
        if not rows:
            continue
        newest = [r for r in rows if r.get("state") == "newest"]
        if len(newest) != 1:
            out.append("%s: %d rows are newest, not 1" % (e["disc"], len(newest)))
        elif newest[0].get("game") != e.get("version"):
            out.append("%s: its newest row is the disc of %s, its entry makes %s: run mkrooms.py add %s CUE" % (
                e["disc"], newest[0].get("game"), e.get("version"), e["disc"]))
    return out


def disc_problems(feed, cues):
    """[what is wrong] for the finished discs cues: {disc: its .cue}. A disc that is not there is not looked at; a disc
    whose game has no rows is only compared with its entry's target."""
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import mkdisc
    import roomdisc
    out = []
    for e in feed["games"]:
        cue = cues.get(e["disc"])
        if cue is None or not os.path.isfile(str(cue)):
            continue
        d = e["disc"]
        try:
            track = mkdisc.Track(os.path.join(os.path.dirname(os.path.abspath(str(cue))), mkdisc.parse_cue(str(cue))[0]))
            if hashlib.md5(track.data).hexdigest() != e["target"]["track01_md5"]:
                out.append("%s: %s is not the disc its entry makes" % (d, cue))
                continue
            rows = e.get("rooms")
            if not rows:
                continue
            body = roomdisc.check_disc(track)[0]
            ids = roomdisc.parse_stamp(roomdisc.read_stamp(track) or b"")
        except (OSError, SystemExit) as x:
            out.append("%s: %s" % (d, x))
            continue
        if ids is None:
            out.append("%s: %s carries no ids" % (d, cue))
            continue
        mine = {"id": "%08X" % ids.room_id, "data": "%08X" % ids.data_crc, "build": "%08X" % ids.whole_crc, "body": body}
        newest = [r for r in rows if r.get("state") == "newest"]
        if len(newest) != 1 or {k: newest[0].get(k) for k in mine} != mine:
            out.append("%s: its newest row is not this disc (%s): run mkrooms.py add %s CUE" % (
                d, ", ".join("%s %s" % kv for kv in sorted(mine.items()) if kv[0] != "body"), d))
    return out


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) > 1 or (argv and argv[0].startswith("-")):
        print(__doc__)
        return 2
    with open(FEED, encoding="utf-8") as f:
        feed = json.load(f)
    bad, seen = problems(feed), None
    if argv:
        import mkonline
        cues = {e["disc"]: mkonline.disc_cue(argv[0], e["disc"]) for e in feed["games"]}
        seen = sorted(d for d, c in cues.items() if c.is_file())
        if not seen:
            bad.append("%s holds no disc of the feed" % argv[0])
        bad += disc_problems(feed, cues)
    for b in bad:
        print(b)
    with_rows = sum(1 for e in feed["games"] if e.get("rooms"))
    print("room program rows: %s (%d games with rows%s)" % (
        "OK" if not bad else "%d problems" % len(bad), with_rows, "" if seen is None else ", %d discs read" % len(seen)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
