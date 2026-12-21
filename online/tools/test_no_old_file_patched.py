"""online/tools/test_no_old_file_patched.py -- the X1 rule (the user, 2026-12-21): no online path runs, hooks into or uses
as patch space a retail disc's old network program, library or kernel. Gate 3: no feed patch writes into a file that
oldbytes flags as an old network file in the retail source (a run of the old files' bytes, kind "old").

written_old_files() compares a retail Track 01 with the built one over every "old" run oldbytes finds in the retail
image (run level: retail programs link the same SDK code, so a file is never judged whole): a run whose bytes changed
is written, unless its file moved (to another place, or under a folder by its name, as a patch step's game folder
holds the retail root files) and the run is unchanged at the same place in it. ALLOWED names the discs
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
    "SBWC2": "built on the user's own build whose glue rides in the game's old library segment; WarCraft II has no local "
             "multiplayer mode to re-port onto: the user decides",
    "SBBOMB": "the hook is appended to Hudson's old network library (H2HLIBUS.BIN), whose init the game still calls: "
              "needs its own re-port (reported 2026-12-21)",
}


def old_runs(stream, refs, idx, runtime):
    """[(start, end)] of the "old" runs (oldbytes) in a user-data stream, overlapping ones joined."""
    out = []
    for a, b in sorted((ds, ds + n) for ds, ref, rs, n in oldbytes.find_runs(stream, refs, idx)
                       if oldbytes.classify(stream[ds:ds + n], runtime) == "old"):
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def written_old_files(src, built, refs, idx, runtime=()):
    """The retail image's old runs (oldbytes) that the built image changed: [(path, offset, length)]. Run level: a
    retail program that merely links the same SDK code is not written unless a write lands inside such a run. A run
    is unchanged when its bytes are at the same place, or at the same place in its file if the file moved."""
    out = []
    sfiles = oldbytes.iso_files(src)
    bfiles = oldbytes.iso_files(built)
    for a, b in old_runs(src, refs, idx, list(runtime)):
        if built[a:b] == src[a:b]:
            continue
        f = next(((s, e, p) for s, e, p in sfiles if s <= a and b <= e), None)
        if f:
            # the file at its path, or moved under a folder (a patch step's game folder) by its name
            name = f[2].upper().rsplit("/", 1)[-1]
            same = [(bs, be) for bs, be, bp in bfiles if bp.upper() == f[2].upper() or
                    bp.upper().rsplit("/", 1)[-1] == name]
            if any(bs + (b - f[0]) <= be and built[bs + a - f[0]:bs + b - f[0]] == src[a:b] for bs, be in same):
                continue
            if not same and not any(built[a:b]):
                continue                                    # the file left the tree and its sectors were zeroed
        out.append((f[2] if f else "-", a, b - a))
    return out


class Gate(unittest.TestCase):
    @staticmethod
    def recs(files):
        rec = b""
        for name, lba, n, *flags in files:
            nm = name.encode()
            r = bytearray(33 + len(nm) + (len(nm) + 1) % 2)
            r[0], r[2:6], r[10:14], r[32] = len(r), lba.to_bytes(4, "little"), n.to_bytes(4, "little"), len(nm)
            r[25] = 2 if flags else 0
            r[33:33 + len(nm)] = nm
            rec += bytes(r)
        return rec

    def iso(self, files, size=24, sub=None):
        """files: (name, lba, size[, dir]); sub: (lba, files) a directory's records at lba."""
        d = bytearray(size * 2048)
        d[16 * 2048 + 1:16 * 2048 + 6] = b"CD001"
        rec = self.recs(files)
        if sub:
            r2 = self.recs(sub[1])
            d[sub[0] * 2048:sub[0] * 2048 + len(r2)] = r2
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
                         [("/NET.BIN", 20 * 2048, 2048)])

    def test_a_moved_old_file_unchanged_passes_and_a_write_outside_the_runs_passes(self):
        built = self.iso([("GAME.BIN", 19, 2048), ("NET.BIN", 21, 2048)], size=24)
        built[21 * 2048:22 * 2048] = self.ref[:2048]                   # moved whole, bytes as they were
        self.assertEqual(written_old_files(bytes(self.src), bytes(built), self.refs, self.idx), [])
        src = bytearray(self.src)
        src[20 * 2048 + 1500:20 * 2048 + 1600] = bytes(100)             # a retail file: SDK code and its own bytes
        built = bytearray(src)
        built[20 * 2048 + 1520:20 * 2048 + 1524] = b"HOOK"              # a write in its own bytes, not in a run
        self.assertEqual(written_old_files(bytes(src), bytes(built), self.refs, self.idx), [])

    def test_an_old_file_moved_under_the_game_folder_is_followed(self):
        """A patch step puts our loader in the root's file and the retail one under the game's folder (Keriotosse's
        /0 -> /KERI/0): the run is found there; a write into it there fails."""
        src = self.iso([("0", 20, 2048), ("GAME.BIN", 19, 2048)], size=26)
        src[20 * 2048:21 * 2048] = self.ref[:2048]
        built = self.iso([("0", 20, 512), ("KERI", 22, 2048, "dir")], size=26,
                         sub=(22, [("0", 23, 2048), ("GAME.BIN", 19, 2048)]))
        built[20 * 2048:21 * 2048] = b"LOAD" * 512                     # our loader in the root's 0
        built[23 * 2048:24 * 2048] = self.ref[:2048]
        self.assertEqual(written_old_files(bytes(src), bytes(built), self.refs, self.idx), [])
        built[23 * 2048 + 300:23 * 2048 + 304] = b"HOOK"
        self.assertEqual([w[0] for w in written_old_files(bytes(src), bytes(built), self.refs, self.idx)], ["/0"])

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
