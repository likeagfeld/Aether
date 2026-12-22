"""online/tools/test_no_old_file_patched.py -- the X1 rule (the user, 2026-12-21): no online path runs, hooks into or uses
as patch space a retail disc's old network program, library or kernel. Gate 3: no feed patch writes into a file that
oldbytes flags as an old network file in the retail source (a run of the old files' bytes, kind "old").

written_old_files() compares a retail Track 01 with the built one over every "old" run oldbytes finds in the retail
image (run level: retail programs link the same SDK code, so a file is never judged whole): a run whose bytes changed
is written, unless its file moved (to another place, or under a folder by its name, as a patch step's game folder
holds the retail root files) and the run is unchanged at the same place in it. It also checks by NAME: the retail
tree's old network files (oldnet.old_network_paths: the old description, the files it names, the front-end folder,
oldnet.EXTRA) may not change, whatever their bytes match; and every RAM site a hook writes (oldnet.ram_sites) may not
land in such a file or in an old run. oldnet.EXCEPTIONS is the one list of discs allowed to break the rule. With
AETHER_SOURCES and AETHER_OLD_FILES (never committed) every feed disc is checked (slow); AETHER_GATE=1 (the release
gate) makes their absence a failure, not a skip."""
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
import mkdisc  # noqa: E402
import mkonline  # noqa: E402
from test_no_added_old_bytes import OLD_NAMES  # noqa: E402
import oldnet  # noqa: E402

ALLOWED = oldnet.EXCEPTIONS             # the one list (relay discs, named)
GAME_OF = {g.patch[0].split("/")[0]: d for d, g in mkonline.GAMES.items() if g.patch}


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
    is unchanged when its bytes are at the same place, or at the same place in its file if the file moved. A file renamed
    in place, or named at its path with another size, is still that file (oldnet.judged)."""
    out = []
    sfiles = oldbytes.iso_files(src)
    bfiles = oldbytes.iso_files(built)
    for a, b in old_runs(src, refs, idx, list(runtime)):
        if built[a:b] == src[a:b]:
            continue
        f = next(((s, e, p) for s, e, p in sfiles if s <= a and b <= e), None)
        if not f:
            continue                                        # in no retail file: nothing runs it (gate 1 checks what
                                                            # new files there hold)
        # the file where the disc still names it, or moved under a folder (a patch step's game folder): by its name and
        # a size at least the retail one (a patch step may append a hook; a smaller file of ours that only shares the
        # name, as our loader `0` shares Duke Nukem 3D's /DUKE/0's, is not it)
        at, must = oldnet.judged(src, built, f, bfiles)
        at = [(bs, be) for bs, be in at if must or be - bs >= f[1] - f[0]]
        same = [bs + (b - f[0]) <= be and built[bs + a - f[0]:bs + b - f[0]] == src[a:b] for bs, be in at]
        if not at or (all(same) if must else any(same)):
            continue                                        # unchanged; or it left the tree: nothing runs it (gate 1
                                                            # checks what new files in its sectors hold)
        out.append((f[2], a, b - a))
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

    def test_a_dropped_file_whose_sectors_are_reused_is_not_written(self):
        """Death Tank's disc drops Duke Nukem 3D's program from the tree and reuses its sectors: nothing runs it, so
        its runs are not written; what the new file holds is gate 1's (no old bytes added)."""
        src = self.iso([("GAME.BIN", 19, 2048), ("NET.BIN", 20, 2048)])
        src[20 * 2048:21 * 2048] = self.ref[:2048]
        built = self.iso([("GAME.BIN", 19, 2048), ("OURS.BIN", 20, 2048)])
        built[20 * 2048:21 * 2048] = b"OURS" * 512
        self.assertEqual(written_old_files(bytes(src), bytes(built), self.refs, self.idx), [])

    def test_a_dropped_file_named_like_our_loader_and_bytes_in_no_file_are_not_written(self):
        """Death Tank drops Duke Nukem 3D's /DUKE/0 while the root's /0 is our loader (same name, another file), and
        reuses sectors no retail file named: neither is a retail old network file that runs."""
        src = self.iso([("GAME.BIN", 19, 2048), ("0", 20, 2048)], size=26)
        src[20 * 2048:21 * 2048] = self.ref[:2048]
        src[23 * 2048:24 * 2048] = self.ref[2048:4096]                  # old bytes in no file of the retail tree
        built = self.iso([("GAME.BIN", 19, 2048), ("0", 21, 512)], size=26)
        built[21 * 2048:21 * 2048 + 512] = b"LOAD" * 128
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

    def both(self, src, built, name):
        """(by runs, by name) for one old file: the paths each check reports."""
        src, built = bytes(src), bytes(built)
        sf, bf = oldbytes.iso_files(src), oldbytes.iso_files(built)
        return ([w[0] for w in written_old_files(src, built, self.refs, self.idx)],
                [w[0] for w in oldnet.written_named(src, built, sf, bf, {name})])

    def test_a_hook_in_an_old_file_renamed_in_place_fails(self):
        built = self.iso([("GAME.BIN", 19, 2048), ("OURS.BIN", 20, 2048)])
        built[20 * 2048:21 * 2048] = self.ref[:2048]
        self.assertEqual(self.both(self.src, built, "/NET.BIN"), ([], []))      # renamed, its bytes as they were
        built[20 * 2048 + 100:20 * 2048 + 104] = b"HOOK"
        self.assertEqual(self.both(self.src, built, "/NET.BIN"), (["/NET.BIN"], ["/NET.BIN"]))

    def test_a_hook_in_an_old_file_with_a_smaller_directory_size_fails(self):
        built = self.iso([("GAME.BIN", 19, 2048), ("NET.BIN", 20, 2044)])
        built[20 * 2048:21 * 2048] = self.ref[:2048]
        built[20 * 2048 + 100:20 * 2048 + 104] = b"HOOK"
        self.assertEqual(self.both(self.src, built, "/NET.BIN"), (["/NET.BIN"], ["/NET.BIN"]))

    def test_a_hooked_old_file_is_not_excused_by_a_clean_copy_elsewhere(self):
        built = self.iso([("NET.BIN", 20, 2048), ("COPY", 22, 2048, "dir")], size=26, sub=(22, [("NET.BIN", 23, 2048)]))
        built[20 * 2048:21 * 2048] = built[23 * 2048:24 * 2048] = self.ref[:2048]
        self.assertEqual(self.both(self.src, built, "/NET.BIN"), ([], []))
        built[20 * 2048 + 100:20 * 2048 + 104] = b"HOOK"
        self.assertEqual(self.both(self.src, built, "/NET.BIN"), (["/NET.BIN"], ["/NET.BIN"]))

    def test_our_loader_over_the_old_first_file_passes(self):
        """The root's `0` is our loader's place (mkdisc.put_loader): other bytes at the old path are not a hook in it;
        the old `0` with a hook in it is."""
        src = self.iso([("0", 20, 2048)])
        src[20 * 2048:21 * 2048] = self.ref[:2048]
        built = self.iso([("0", 20, 512)])
        built[20 * 2048:21 * 2048] = (b"LOAD" * 128).ljust(2048, b"\0")
        self.assertEqual(self.both(src, built, "/0"), ([], []))
        built = bytearray(src)
        built[20 * 2048 + 100:20 * 2048 + 104] = b"HOOK"
        self.assertEqual(self.both(src, built, "/0"), (["/0"], ["/0"]))

    def test_the_allow_list_only_names_feed_discs(self):
        self.assertLessEqual(set(ALLOWED), set(mkonline.GAMES))

    def test_one_list_names_every_relay_disc_and_the_kept_patches(self):
        relay = {d for d, g in mkonline.GAMES.items() if "--mailbox" not in g.args}
        self.assertLessEqual(relay, set(ALLOWED))
        self.assertLessEqual(set(oldnet.KEPT_PATCHES), relay)
        import mkaether
        self.assertIs(mkaether.KEPT, oldnet.KEPT_PATCHES)
        self.assertNotIn("SBKER4", ALLOWED)
        self.assertNotIn("SBTDD3", ALLOWED)
        self.assertNotIn("SBBOMB", ALLOWED)                          # re-ported: its own hook file and RAM sites

    def test_a_named_old_network_file_is_checked_whatever_its_bytes(self):
        """Another publisher's library shares no bytes with the US kit's: it is found by its path in the retail tree."""
        files = [(19 * 2048, 20 * 2048, "/GAME.BIN"), (21 * 2048, 22 * 2048, "/XBAND/H2HLIBUS.BIN"),
                 (22 * 2048, 22 * 2048 + 68, "/XBMAP.BIN")]
        named = oldnet.old_network_paths(files, "SBBOMB")
        self.assertEqual(named, {"/XBAND/H2HLIBUS.BIN", "/XBMAP.BIN"})
        src = bytes(range(256)) * 8 * 24
        built = bytearray(src)
        self.assertEqual(oldnet.written_named(src, bytes(built), files, files, named), [])
        built[21 * 2048 + 10:21 * 2048 + 14] = b"HOOK"                 # a hook appended into the library
        self.assertEqual(oldnet.written_named(src, bytes(built), files, files, named),
                         [("/XBAND/H2HLIBUS.BIN", "bytes changed")])
        self.assertEqual(oldnet.written_named(src, bytes(built), files, files[:1], named), [])   # dropped: unused

    def test_a_ram_site_in_an_old_network_file_or_run_fails(self):
        files = [(19 * 2048, 21 * 2048, "/GAME.BIN"), (21 * 2048, 22 * 2048, "/XBAND/LIB.BIN")]
        named = {"/XBAND/LIB.BIN"}
        runs = [(19 * 2048 + 1000, 19 * 2048 + 1100)]
        site = lambda f, a: [("g", f, 0x06010000, a, 4)]
        self.assertEqual(oldnet.site_violations(site("GAME.BIN", 0x06010010), b"", files, named, runs), [])
        self.assertEqual(oldnet.site_violations(site("GAME.BIN", 0x06010000 + 1040), b"", files, named, runs),
                         [("GAME.BIN", 0x06010000 + 1040, "in an old network run")])
        self.assertEqual(oldnet.site_violations(site("LIB.BIN", 0x06010010), b"", files, named, runs),
                         [("LIB.BIN", 0x06010010, "in an old network file")])

    def test_every_hook_site_table_has_a_load_address(self):
        sites = oldnet.ram_sites()
        self.assertGreater(len(sites), 50)                           # Keriotosse's and Three Dirty Dwarves' tables
        self.assertEqual([s for s in sites if s[2] is None], [])


def need_sources(case):
    """The whole-feed check needs the retail images and the old files: skipped without them, failed in the gate run."""
    if not (os.environ.get("AETHER_SOURCES") and os.environ.get("AETHER_OLD_FILES")):
        if os.environ.get("AETHER_GATE"):
            case.fail("AETHER_GATE: AETHER_SOURCES and AETHER_OLD_FILES are needed")
        case.skipTest("AETHER_SOURCES and AETHER_OLD_FILES: the retail images and the old files to compare with")


def check_disc(e, cue, refs, idx, runtime, sites):
    """Gate 3's findings for one feed disc: runs, named files, RAM sites; a lockstep disc names no library."""
    t1 = Path(cue).parent / mkonline.cue_sheet(Path(cue))[1][0]["name"]
    src = oldbytes.streams(str(t1))[0][1]
    with tempfile.TemporaryDirectory() as t:
        out = Path(t, "t1.bin")
        out.write_bytes(oldbytes.bps_apply(t1.read_bytes(), (ONLINE / "aether" / e["target"]["bps"]).read_bytes()))
        built = oldbytes.streams(str(out))[0][1]
        lib = oldnet.names_a_library(mkdisc.Track(out)) if "--mailbox" in mkonline.GAMES[e["disc"]].args else []
    sf, bf = oldbytes.iso_files(src), oldbytes.iso_files(built)
    named = oldnet.old_network_paths(sf, e["disc"])
    found = lib + written_old_files(src, built, refs, idx, runtime) + oldnet.written_named(src, built, sf, bf, named)
    mine = [s for s in sites if GAME_OF.get(s[0]) == e["disc"]]
    found += oldnet.site_violations(mine, src, sf, named, old_runs(src, refs, idx, runtime))
    return found


class EveryFeedDisc(unittest.TestCase):
    def test_no_feed_disc_writes_an_old_network_file(self):
        need_sources(self)
        sources = json.loads(Path(os.environ["AETHER_SOURCES"]).read_text())
        refs = {n: (Path(os.environ["AETHER_OLD_FILES"]) / n).read_bytes() for n in OLD_NAMES}
        idx = oldbytes.index_refs(refs)
        runtime = [Path(p).read_bytes() for p in os.environ.get("AETHER_RUNTIME", "").split(os.pathsep) if p]
        sites = oldnet.ram_sites()
        bad, done = {}, 0
        for e in json.loads((ONLINE / "aether" / "games.json").read_text())["games"]:
            if e["disc"] not in sources:
                continue
            w = check_disc(e, sources[e["disc"]], refs, idx, runtime, sites)
            if w:
                bad[e["disc"]] = w
            done += 1
        self.assertGreater(done, 0)
        self.assertEqual({d: w for d, w in bad.items() if d not in ALLOWED}, {})


if __name__ == "__main__":
    unittest.main()
