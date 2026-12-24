#!/usr/bin/env python3
"""Every mutation script (online/**/prove_*.py) runs its tests on the unchanged source first and stops when they fail
there: tests that fail by themselves would report every mutation as caught. The rule is read from the script's text:
its exit, assert or print for that case says "unchanged", "nothing changed", "no mutation" or "unmutated"."""

import ast
import re
import unittest
from pathlib import Path

ONLINE = Path(__file__).resolve().parent.parent
WORDS = re.compile(r"unchanged|nothing changed|no mutation|unmutated")


def says_it(source):
    """The script has an exit, a SystemExit, an assert message or a print with the words."""
    def texts(node):
        return [c.value for c in ast.walk(node) if isinstance(c, ast.Constant) and isinstance(c.value, str)]

    for node in ast.walk(ast.parse(source)):
        said = []
        if isinstance(node, ast.Call):
            f = node.func
            name = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ""
            if name in ("exit", "SystemExit", "print"):
                said = [t for a in node.args for t in texts(a)]
        elif isinstance(node, ast.Assert) and node.msg is not None:
            said = texts(node.msg)
        if any(WORDS.search(t) for t in said):
            return True
    return False


class UnchangedFirst(unittest.TestCase):
    def test_every_mutation_script_runs_the_unchanged_source_first(self):
        scripts = sorted(ONLINE.glob("**/prove_*.py"))
        self.assertGreaterEqual(len(scripts), 25)
        lacking = [str(p.relative_to(ONLINE)).replace("\\", "/") for p in scripts
                   if not says_it(p.read_text(encoding="utf-8"))]
        self.assertEqual(lacking, [])

    def test_the_rule_can_fail(self):
        self.assertFalse(says_it('M = [("unchanged pad never repeated", "a", "b")]\nprint("caught")\n'))
        self.assertFalse(says_it('import sys\nsys.exit(1 if survived else 0)\n'))
        self.assertTrue(says_it('import sys\nif bad:\n    sys.exit("the tests fail on the unchanged source:\\n" + out)\n'))
        self.assertTrue(says_it('assert not fails(m, src), "%s fails with no mutation" % m\n'))
        self.assertTrue(says_it('raise SystemExit("test_x fails on the unchanged copy")\n'))


if __name__ == "__main__":
    unittest.main()
