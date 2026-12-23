#!/usr/bin/env python3
"""No hook build keeps anything in Aether's in-game-reset stub (0x06002800-0x06002D47) or guard (0x060003C0-0x060003FF):
its code, bss, text2 and tail and every symbol of its own from each build's hook.sym, and its shared save (SAVE or
LS_SAVE_AT) from hook.c. Every port is covered: each patches/<game>/ with a hook.ld. The rig's HARNESS mailboxes (LS_MB
0x26002800) are not in hook.sym; they are rig only.
  /usr/bin/python3 -m unittest -v test_igr_ranges      (after every patches/<game>/build.sh)
A port with no release build fails, unless IGR_ONLY=game[,game] names the ports to check. With no build of any port
the test skips (a checkout without the toolchain); IGR_FULL=1 makes that fail too."""

import os
import re
import unittest

PATCHES = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GAMES = tuple(sorted(d for d in os.listdir(PATCHES) if os.path.exists(os.path.join(PATCHES, d, "hook.ld"))))
AETHER = ((0x06002800, 0x06002D48), (0x060003C0, 0x06000400))
REGIONS = (("_hook_start", "_hook_end"), ("_bss_start", "_bss_end"), ("_text2", "_text2_end"), ("_tail", "_tail_end"))


def ranges(game, build):
    path = os.path.join(PATCHES, game, build, "hook.sym")
    if not os.path.exists(path):
        return None
    with open(path) as f:
        rows = [l.split() for l in f]
    rows = [w for w in rows if len(w) == 3]
    sym = dict((w[2], int(w[0], 16)) for w in rows)
    out = [(s, e, sym[s], sym[e]) for s, e in REGIONS if s in sym and e in sym]
    ends = set(e for _, e in REGIONS)           # an end may be the stub's first byte; hook.ld's limits are absolute (A)
    out += [(w[2], "", sym[w[2]], sym[w[2]] + 1) for w in rows if w[1] not in "Aa" and w[2] not in ends]
    hook_c = os.path.join(PATCHES, game, "hook.c")        # WarCraft II's hook is link.c and boot.c: no save
    src = open(hook_c).read() if os.path.exists(hook_c) else ""
    for at, size in ((r"#define SAVE \(\(struct shared_save \*\)(0x[0-9A-Fa-f]+)\)", r"#define SAVE_MAX\s+(\w+)"),
                     (r"#define LS_SAVE_AT\s+(0x[0-9A-Fa-f]+)", r"#define LS_SAVE_MAX\s+(\w+)")):     # lssave.h
        save = re.search(at, src)
        if save:
            n = 0 if re.search(r"#define LS_SAVE_DATA\b", src) else int(re.search(size, src).group(1), 0)   # the header only
            out.append(("SAVE", "", int(save.group(1), 16), int(save.group(1), 16) + 8 + 36 + n))
    return out


class Ranges(unittest.TestCase):
    def test_no_hook_build_overlaps_the_stub_or_the_guard(self):
        only = [g for g in os.environ.get("IGR_ONLY", "").split(",") if g]
        self.assertEqual([], [g for g in only if g not in GAMES], "no such port")
        built = [g for g in GAMES if os.path.exists(os.path.join(PATCHES, g, "build", "hook.sym"))]
        if not built and not only and not os.environ.get("IGR_FULL"):
            self.skipTest("no hook builds")
        for game in only or GAMES:
            with self.subTest(game):
                self.assertIn(game, built, "no release build (build.sh), so not checked")
            for build in ("build", "build-harness", "build-probe"):
                for name, _, lo, hi in ranges(game, build) or ():
                    with self.subTest(game, build=build, region=name):
                        for a, b in AETHER:
                            self.assertFalse(lo < b and a < hi, "%s %s %s %08X-%08X overlaps %08X-%08X" %
                                             (game, build, name, lo, hi, a, b))


if __name__ == "__main__":
    unittest.main()
