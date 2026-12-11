#!/usr/bin/env python3
import os
import re
import sys
import unittest

FRONT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CODE, OLD = b"7926", b"199469"


def track01(cue):
    """Track 01's file of a .cue (its first FILE), or the path itself when it is not a .cue."""
    if not cue.lower().endswith(".cue"):
        return cue
    m = re.search(r'FILE\s+"([^"]+)"', open(cue, encoding="latin-1").read())
    if not m:
        raise ValueError("%s: no FILE line" % cue)
    return os.path.join(os.path.dirname(cue), m.group(1))


def problems(data, what):
    out = []
    if data.count(CODE) == 0:
        out.append("%s: no %s (the helper's number)" % (what, CODE.decode()))
    if data.count(OLD):
        out.append("%s: holds %s %d time(s) (no DreamPi routes it to the helper now)" % (what, OLD.decode(),
                                                                                         data.count(OLD)))
    return out


class DialCode(unittest.TestCase):
    def test_one_define_and_it_is_7926(self):
        src = open(os.path.join(FRONT, "sbc.h"), encoding="utf-8").read()
        self.assertEqual(re.findall(r'#define\s+SB_HELPER_CODE\s+"(\d+)"', src), ["7926"])

    def test_no_other_literal_in_the_sources(self):
        for name in sorted(os.listdir(FRONT)):
            if not name.endswith((".c", ".h", ".S")):
                continue
            text = open(os.path.join(FRONT, name), encoding="utf-8", errors="replace").read()
            n = text.count("7926") - (1 if name == "sbc.h" else 0)
            self.assertEqual((name, n, text.count("199469")), (name, 0, 0))

    def test_the_checker_fails_a_wrong_track(self):
        self.assertEqual(problems(b"..ATDT7926..", "ok"), [])
        self.assertEqual(len(problems(b"..ATDT199469..", "old")), 2)      # no 7926, and 199469
        self.assertEqual(len(problems(b"..7926..199469", "both")), 1)
        self.assertEqual(len(problems(b"", "empty")), 1)

    def test_the_built_image(self):
        path = os.path.join(FRONT, "build", "switchboard.bin")
        if not os.path.exists(path):
            self.skipTest("build/switchboard.bin not built (build.sh): NOT checked")
        self.assertEqual(problems(open(path, "rb").read(), path), [])


def main(argv):
    r = unittest.main(argv=[argv[0]], exit=False, verbosity=1).result
    bad = list(r.failures) + list(r.errors)
    for cue in argv[1:]:
        path = track01(cue)
        p = problems(open(path, "rb").read(), path)
        print("%s: %s" % (path, "ok (%d x 7926)" % open(path, "rb").read().count(CODE) if not p else "; ".join(p)))
        bad += p
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
