"""online/tools/test_no_added_old_bytes.py -- the rule (the user, 2026-12-21): a retail disc's own old network files may
stay and may be changed by our patch, but no disc may gain old boot, library or kernel bytes its retail disc did not
already hold, and no file the retail tree lacks may carry any.

violations() reads oldbytes.scan_image's result (Rudger's independent scanner, on the built image). With
AETHER_SOURCES (a JSON file {"DISC": "retail.cue", ...}) and AETHER_OLD_FILES (a folder of the old files to compare
with; never committed), every listed disc's feed patch is applied to its retail Track 01 and the result scanned with
the retail image as the source (slow: minutes per disc; the release check)."""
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

OLD_NAMES = ("LOADER.BIN", "FLD_KNL.BIN", "XBLIBUS.BIN", "XBAND.BIN", "XBAND.DAT", "DRAMDB.BIN")


def violations(res, retail_paths, src=None, built=None, files=None):
    """Why a scanned image breaks the rule: old bytes the source does not hold, or an old run in a file the retail tree
    lacks (a file of ours carrying the retail disc's own old bytes counts too), unless the run is the retail disc's own
    bytes at their own place: in place (src and built: the two user-data streams; a retail file under a second name),
    or at the same place in a retail file of the same name that a patch step moved (and grew) under a folder. files:
    {"src": [(start, end, path)], "built": [...]} (oldbytes.iso_files), read from the streams when not given. [] when
    it keeps it."""
    out = []
    if res["added"]:
        out.append("%d B of old files not in the retail image" % res["added"])
    if src is not None and built is not None and files is None:
        files = {"src": oldbytes.iso_files(src), "built": oldbytes.iso_files(built)}
    for r in res["runs"]:
        if r["kind"] != "old" or r["file"] == "-":
            continue
        o, n = r["offset"], r["length"]
        if src is not None and built is not None and src[o:o + n] == built[o:o + n]:
            continue
        if files and _own_moved(o, n, src, built, files):
            continue
        for p in r["file"].split(","):
            if p.upper() not in retail_paths:
                out.append("%d B of %s in %s, a file the retail disc does not have" % (r["length"], r["ref"], p))
    return out


def _own_moved(o, n, src, built, files):
    """The built bytes [o, o+n) are a retail file's own bytes at the same place in that file, found by its name."""
    for bs, be, bp in files["built"]:
        if not bs <= o < be:
            continue
        name = bp.upper().rsplit("/", 1)[-1]
        for ss, se, sp in files["src"]:
            k = ss + (o - bs)
            if sp.upper().rsplit("/", 1)[-1] == name and k + n <= se and src[k:k + n] == built[o:o + n]:
                return True
    return False


def retail_paths(cue):
    return {p.upper() for _, data, _, _ in oldbytes.streams(str(cue)) for _, _, p in oldbytes.iso_files(data)}


class Rule(unittest.TestCase):
    def run_(self, **kw):
        r = {"kind": "old", "file": "/GAME/X.BIN", "length": 64, "ref": "LIB", "offset": 0}
        r.update(kw)
        return r

    def test_a_disc_with_only_its_own_old_files_keeps_the_rule(self):
        res = {"added": 0, "runs": [self.run_(file="/AETHER/FLD_KNL.BIN"), self.run_(kind="filler", file="/NEW.BIN"),
                                    self.run_(kind="runtime", file="/AETHER/SB.BIN"), self.run_(file="-")]}
        self.assertEqual(violations(res, {"/AETHER/FLD_KNL.BIN"}), [])

    def test_added_bytes_or_a_new_file_with_old_bytes_break_it(self):
        self.assertTrue(violations({"added": 32, "runs": []}, set()))
        res = {"added": 0, "runs": [self.run_(file="/AETHER/SB.BIN", offset=4096)]}   # the retail disc's own, in ours
        self.assertEqual(violations(res, {"/GAME/X.BIN"}), ["64 B of LIB in /AETHER/SB.BIN, a file the retail disc "
                                                            "does not have"])
        src = bytes(range(256)) * 32
        self.assertEqual(violations(res, {"/GAME/X.BIN"}, src, src), [])     # in place: a retail file's second name
        moved = src[:4096] + bytes(64) + src[4160:]
        self.assertTrue(violations(res, {"/GAME/X.BIN"}, moved, src))

    def test_a_retail_file_moved_and_grown_keeps_its_own_runs(self):
        """A patch step moves a retail program under the game's folder and appends a hook (Cotton Boomerang's A00.BIN,
        Burning Rangers' 0.BIN): its own SDK runs at the same place in the file are not a new copy; a run of old bytes
        that is not at its place in the retail file still is."""
        src = bytes(range(256)) * 40                                           # A00.BIN at 2048 in the retail stream
        built = bytes(8192) + src[2048:6144] + b"HOOK" * 64                    # /COTTON/A00.BIN at 8192, grown
        res = {"added": 0, "runs": [self.run_(file="/COTTON/A00.BIN", offset=8192 + 100, length=64)]}
        files = {"src": [(2048, 6144, "/A00.BIN")], "built": [(8192, 8192 + 4096 + 256, "/COTTON/A00.BIN")]}
        self.assertEqual(violations(res, {"/A00.BIN"}, src, built, files), [])
        res = {"added": 0, "runs": [self.run_(file="/COTTON/A00.BIN", offset=8192 + 4096 + 8, length=64)]}
        self.assertTrue(violations(res, {"/A00.BIN"}, src, built, files))     # in the hook: not the retail file's

    def test_a_planted_copy_is_found_and_the_untouched_image_is_not(self):
        """oldbytes on two synthetic ISO images: one copies an old file's bytes into a new file, one does not."""
        ref = bytes((i * 37 + 11) % 251 for i in range(4096))
        refs = {"OLD.BIN": ref}
        idx = oldbytes.index_refs(refs)
        base = bytearray(20 * 2048)
        base[16 * 2048 + 1:16 * 2048 + 6] = b"CD001"

        def iso(files):
            d = bytearray(base)
            rec = b""
            for name, lba, size in files:
                n = name.encode()
                r = bytearray(33 + len(n) + (len(n) + 1) % 2)
                r[0], r[2:6], r[10:14], r[32] = len(r), lba.to_bytes(4, "little"), size.to_bytes(4, "little"), len(n)
                r[33:33 + len(n)] = n
                rec += bytes(r)
            root = bytearray(34)
            root[0], root[2:6], root[10:14], root[25], root[32] = 34, (18).to_bytes(4, "little"), \
                (2048).to_bytes(4, "little"), 2, 1
            d[16 * 2048 + 156:16 * 2048 + 190] = root
            d[18 * 2048:18 * 2048 + len(rec)] = rec
            return d

        with tempfile.TemporaryDirectory() as t:
            clean = iso([("GAME.BIN", 19, 2048)])
            planted = iso([("GAME.BIN", 19, 2048), ("NEW.BIN", 20, 512)]) + bytes(2048)
            planted[20 * 2048:20 * 2048 + 512] = ref[1000:1512]
            pc, pp = Path(t, "clean.iso"), Path(t, "planted.iso")
            pc.write_bytes(bytes(clean))
            pp.write_bytes(bytes(planted))
            res = oldbytes.scan_image(str(pp), refs, idx, [], source=str(pc))
            self.assertTrue(violations(res, retail_paths(pc)))
            res = oldbytes.scan_image(str(pc), refs, idx, [], source=str(pc))
            self.assertEqual(violations(res, retail_paths(pc)), [])


class EveryFeedDisc(unittest.TestCase):
    def test_no_feed_disc_gains_old_bytes(self):
        if not (os.environ.get("AETHER_SOURCES") and os.environ.get("AETHER_OLD_FILES")):
            if os.environ.get("AETHER_GATE"):           # the release gate: never a silent skip
                self.fail("AETHER_GATE: AETHER_SOURCES and AETHER_OLD_FILES are needed")
            self.skipTest("AETHER_SOURCES and AETHER_OLD_FILES: the retail images and the old files to compare with")
        sources = json.loads(Path(os.environ["AETHER_SOURCES"]).read_text())
        refs = {n: (Path(os.environ["AETHER_OLD_FILES"]) / n).read_bytes() for n in OLD_NAMES}
        idx = oldbytes.index_refs(refs)
        runtime = [Path(p).read_bytes() for p in os.environ.get("AETHER_RUNTIME", "").split(os.pathsep) if p]
        feed = json.loads((ONLINE / "aether" / "games.json").read_text())["games"]
        done = 0
        for e in feed:
            cue = sources.get(e["disc"])
            if not cue:
                continue
            src_t1 = Path(cue).parent / mkonline.cue_sheet(Path(cue))[1][0]["name"]    # a Redump split cue's Track 01
            with tempfile.TemporaryDirectory() as t:
                out = Path(t, "t1.bin")
                out.write_bytes(oldbytes.bps_apply(src_t1.read_bytes(), (ONLINE / "aether" / e["target"]["bps"]).read_bytes()))
                res = oldbytes.scan_image(str(out), refs, idx, runtime, source=str(src_t1))
                v = violations(res, retail_paths(src_t1), oldbytes.streams(str(src_t1))[0][1],
                               oldbytes.streams(str(out))[0][1])
                self.assertEqual(v, [], e["disc"])
            done += 1
        self.assertGreater(done, 0)


if __name__ == "__main__":
    unittest.main()
