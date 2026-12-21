"""online/tools/test_no_old_file_patched.py -- the X1 rule (the user, 2026-12-21): no online path runs, hooks into or uses
as patch space a retail disc's old network program, library or kernel. Gate 3: no feed patch writes into a file that
oldbytes flags as an old network file in the retail source (a run of the old files' bytes, kind "old").

written_old_files() compares a retail Track 01 with the built one over every file oldbytes flags in the retail image,
by the file's path: a flagged file whose bytes (or extent) changed, or that moved, is written. ALLOWED names the discs
that still break the rule while their re-port is in progress; it is emptied as each lands. With AETHER_SOURCES and
AETHER_OLD_FILES (never committed) every feed disc is checked (slow)."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ONLINE = HERE.parent
sys.path.insert(0, str(HERE))
import oldbytes  # noqa: E402
import mkonline  # noqa: E402
from test_no_added_old_bytes import OLD_NAMES  # noqa: E402

# discs built on a retail disc's old network code (2026-12-21): each is re-ported on its offline mode, then removed here
ALLOWED = {
    "SBWC2": "re-port in progress: the user's own build's glue rides in the game's old library segment",
    "SBTDD3": "re-port in progress: built from the user's old network port",
    "SBKER4": "re-port in progress: built from the user's old network port",
    "SBBOMB": "the hook is appended to Hudson's old network library (H2HLIBUS.BIN), whose init the game still calls: "
              "needs its own re-port (reported 2026-12-21)",
}


def old_files(stream, refs, idx, runtime):
    """{path: (start, end)} of the files in a user-data stream holding an "old" run of the old files."""
    files = oldbytes.iso_files(stream)
    out = {}
    for ds, ref, rs, n in oldbytes.find_runs(stream, refs, idx):
        if oldbytes.classify(stream[ds:ds + n], runtime) != "old":
            continue
        for s, e, p in files:
            if s < ds + n and ds < e:
                out[p.upper()] = (s, e)
    return out


def written_old_files(src, built, refs, idx, runtime=()):
    """The retail image's old network files (oldbytes) that the built image changed: [(path, why)]."""
    out = []
    flagged = old_files(src, refs, idx, list(runtime))
    built_files = {p.upper(): (s, e) for s, e, p in oldbytes.iso_files(built)}
    for p, (s, e) in sorted(flagged.items()):
        if p not in built_files:
            continue                                        # dropped from the tree: not used, not written
        bs, be = built_files[p]
        if (bs, be) != (s, e):
            out.append((p, "moved or resized"))
        elif built[bs:be] != src[s:e]:
            out.append((p, "bytes changed"))
    return out


class Gate(unittest.TestCase):
    def iso(self, files, size=24):
        d = bytearray(size * 2048)
        d[16 * 2048 + 1:16 * 2048 + 6] = b"CD001"
        rec = b""
        for name, lba, n in files:
            nm = name.encode()
            r = bytearray(33 + len(nm) + (len(nm) + 1) % 2)
            r[0], r[2:6], r[10:14], r[32] = len(r), lba.to_bytes(4, "little"), n.to_bytes(4, "little"), len(nm)
            r[33:33 + len(nm)] = nm
            rec += bytes(r)
        root = bytearray(34)
        root[0], root[2:6], root[10:14], root[25], root[32] = 34, (18).to_bytes(4, "little"), \
            (2048).to_bytes(4, "little"), 2, 1
        d[16 * 2048 + 156:16 * 2048 + 190] = root
        d[18 * 2048:18 * 2048 + len(rec)] = rec
        return d

    def setUp(self):
        self.ref = bytes((i * 37 + 11) % 251 for i in range(4096))
        self.refs = {"OLD.BIN": self.ref}
        self.idx = oldbytes.index_refs(self.refs)
        self.src = self.iso([("GAME.BIN", 19, 2048), ("NET.BIN", 20, 2048)])
        self.src[20 * 2048:21 * 2048] = self.ref[:2048]                 # the retail disc's own old network file

    def test_an_untouched_old_file_passes(self):
        built = bytearray(self.src)
        built[19 * 2048:19 * 2048 + 4] = b"HOOK"                       # our patch writes the game's own program
        self.assertEqual(written_old_files(bytes(self.src), bytes(built), self.refs, self.idx), [])

    def test_a_planted_write_into_the_old_file_fails(self):
        built = bytearray(self.src)
        built[20 * 2048 + 100:20 * 2048 + 104] = b"HOOK"
        self.assertEqual(written_old_files(bytes(self.src), bytes(built), self.refs, self.idx),
                         [("/NET.BIN", "bytes changed")])

    def test_a_grown_old_file_fails(self):
        built = self.iso([("GAME.BIN", 19, 2048), ("NET.BIN", 20, 3000)])
        built[20 * 2048:21 * 2048] = self.ref[:2048]
        self.assertEqual(written_old_files(bytes(self.src), bytes(built), self.refs, self.idx),
                         [("/NET.BIN", "moved or resized")])

    def test_the_allow_list_only_names_feed_discs(self):
        self.assertLessEqual(set(ALLOWED), set(mkonline.GAMES))


@unittest.skipUnless(os.environ.get("AETHER_SOURCES") and os.environ.get("AETHER_OLD_FILES"),
                     "AETHER_SOURCES and AETHER_OLD_FILES: the retail images and the old files to compare with")
class EveryFeedDisc(unittest.TestCase):
    def test_no_feed_disc_writes_an_old_network_file(self):
        sources = json.loads(Path(os.environ["AETHER_SOURCES"]).read_text())
        refs = {n: (Path(os.environ["AETHER_OLD_FILES"]) / n).read_bytes() for n in OLD_NAMES}
        idx = oldbytes.index_refs(refs)
        runtime = [Path(p).read_bytes() for p in os.environ.get("AETHER_RUNTIME", "").split(os.pathsep) if p]
        bad = {}
        for e in json.loads((ONLINE / "aether" / "games.json").read_text())["games"]:
            cue = sources.get(e["disc"])
            if not cue:
                continue
            t1 = Path(cue).parent / mkonline.cue_sheet(Path(cue))[1][0]["name"]
            src = oldbytes.streams(str(t1))[0][1]
            with tempfile.TemporaryDirectory() as t:
                out = Path(t, "t1.bin")
                out.write_bytes(oldbytes.bps_apply(t1.read_bytes(), (ONLINE / "aether" / e["target"]["bps"]).read_bytes()))
                built = oldbytes.streams(str(out))[0][1]
            w = written_old_files(src, built, refs, idx, runtime)
            if w:
                bad[e["disc"]] = w
        self.assertEqual({d: w for d, w in bad.items() if d not in ALLOWED}, {})


if __name__ == "__main__":
    unittest.main()
