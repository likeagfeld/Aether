#!/usr/bin/env python3
"""prove_fail.py's list against the tree as it is: every pattern is there once, and as the line it claims to be.
A mutation that fails either has tested nothing since its line changed (it would be STALE or INSIDE in a run)."""
import importlib.util
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


def load():
    spec = importlib.util.spec_from_file_location("prove_fail_list", os.path.join(HERE, "prove_fail.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class List(unittest.TestCase):
    def test_every_pattern_is_in_its_file_once_and_as_its_own_line(self):
        pf, src, bad = load(), {}, []
        for path, what, old, new in pf.MUTATIONS:
            if path not in src:
                with open(path) as f:
                    src[path] = f.read()
            why = pf.unusable(what, old, src[path])
            if why:
                bad.append(why)
        self.assertEqual(bad, [])

    def test_a_pattern_found_inside_a_deeper_line_is_refused(self):
        pf = load()
        deep = "def f(x):\n    if x:\n        g()\n        return\n    h()\n"
        self.assertIn("INSIDE", pf.unusable("moved under an if", "    g()", deep))         # 4 spaces, the line has 8
        self.assertIsNone(pf.unusable("the line itself", "        g()", deep))
        self.assertIsNone(pf.unusable("part of a line", " x:", deep))                      # no line start claimed
        self.assertIsNone(pf.unusable("from mid-line on", "g()\n        return", deep))
        self.assertIn("STALE", pf.unusable("gone", "    k()", deep))
        self.assertIn("found 2 times", pf.unusable("twice", "g()\n", deep + "g()\n"))


if __name__ == "__main__":
    unittest.main()
