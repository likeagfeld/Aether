"""sbhelper.py is what join.py makes of parts/, and join.py --back takes edits of it back into them."""
import ast
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import join  # noqa: E402


class Parts(unittest.TestCase):
    def test_sbhelper_is_up_to_date(self):
        self.assertEqual(join.problems(), [])
        self.assertTrue(join.read(join.JOINED) == join.joined(), "run online/helper/join.py and commit sbhelper.py with parts/")


class Options(unittest.TestCase):
    """an option read from the command line (a.state_file) is one the parser has; check_names.py can't tell"""

    @staticmethod
    def dests(fn):
        for call in ast.walk(fn):
            if isinstance(call, ast.Call) and getattr(call.func, "attr", "") == "add_argument":
                named = [ast.literal_eval(k.value) for k in call.keywords if k.arg == "dest"]
                flags = [ast.literal_eval(x) for x in call.args]
                flag = next((f for f in flags if f.startswith("--")), flags[0])
                yield named[0] if named else flag.lstrip("-").replace("-", "_")

    def unknown(self, text):
        fns = {f.name: f for f in ast.parse(text).body if isinstance(f, ast.FunctionDef)}
        out = []
        for reader, parser in (("main", "build_parser"), ("ctl_main", "ctl_main")):
            has = set(self.dests(fns[parser]))
            self.assertIn("state_file", has)
            out += [x.attr for x in ast.walk(fns[reader]) if isinstance(x, ast.Attribute) and
                    isinstance(x.value, ast.Name) and x.value.id == "a" and x.attr not in has]
        return out

    def test_every_option_read_is_one_the_parser_has(self):
        text = join.read(join.JOINED)
        self.assertEqual(self.unknown(text), [])
        broken = text.replace("state = a.state_file or os.path.join(", "state = a.known.file or os.path.join(", 1)
        self.assertEqual(self.unknown(broken), ["known"])       # as it was once broken


class Back(unittest.TestCase):
    """on a copy: an edit made in sbhelper.py ends up in the part it belongs to"""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.was = join.PARTS, join.JOINED
        self.addCleanup(lambda: (setattr(join, "PARTS", self.was[0]), setattr(join, "JOINED", self.was[1])))
        shutil.copytree(join.PARTS, os.path.join(self.dir, "parts"))
        shutil.copyfile(join.JOINED, os.path.join(self.dir, "sbhelper.py"))
        join.PARTS, join.JOINED = os.path.join(self.dir, "parts"), os.path.join(self.dir, "sbhelper.py")

    def edit(self, old, new):
        text = join.read(join.JOINED)
        self.assertEqual(text.count(old), 1, old)
        join.write(join.JOINED, text.replace(old, new))

    def changed(self):
        before = {n: join.read(join.path(n)) for n in join.ORDER}
        after = join.back()
        self.assertEqual("".join(after[n] for n in join.ORDER), join.read(join.JOINED))
        return {n: after[n] for n in join.ORDER if after[n] != before[n]}

    def test_a_changed_an_added_and_a_removed_line(self):
        self.edit("\nVERSION = 8  ", "\nVERSION = 9  ")
        self.edit("class LinkTest:\n", "NEW_LINE = 1\n\n\nclass LinkTest:\n")
        self.edit("import zlib\n", "")
        changed = self.changed()
        self.assertEqual(sorted(changed), ["intro", "link_test", "wire_saturn"])
        self.assertIn("NEW_LINE = 1\n", changed["link_test"])

    def test_nothing_edited(self):
        self.assertEqual(self.changed(), {})

    def test_a_file_the_order_does_not_have(self):
        join.write(join.path("extra"), "")
        self.assertEqual(join.problems(), ["parts/extra.py is not in join.py's ORDER"])


if __name__ == "__main__":
    unittest.main()
