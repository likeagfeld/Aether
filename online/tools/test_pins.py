"""online/tools/test_pins.py -- a hook never changes under an unchanged match id: tools/pins.json has, beside each lockstep game's id, a sum
of the hook's sources and its disc's game-data CRC. No disc image, no built hook and no compiler needed; rebuild.py compares the built disc."""
import json
import shutil
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mkonline  # noqa: E402
import pins  # noqa: E402

LOCKSTEP = [d for d, g in mkonline.GAMES.items() if "--mailbox" in g.args]


class Pins(unittest.TestCase):
    def test_every_lockstep_game_has_its_id_here(self):
        self.assertEqual({d: r["id"] for d, r in pins.load().items()}, {d: mkonline.pinned_id(d) for d in LOCKSTEP})

    def test_no_hook_changed_under_its_id(self):
        self.assertEqual([p for d in LOCKSTEP for p in pins.source_problems(d)], [])

    def test_the_discs_for_both_modems(self):
        table = pins.load(adapter=True)
        self.assertEqual({d: r["id"] for d, r in table.items()}, mkonline.ADAPTER_IDS)
        self.assertEqual([p for d in table for p in pins.source_problems(d, adapter=True)], [])

    def test_an_id_outlives_one_change_that_moves_nothing_in_the_step(self):
        """Two games, both discs: from the data named in KEPT_IDS to other data, once; any change after that needs a new id."""
        kept = ("SBTDD3", "SBWH4")
        self.assertEqual(sorted(pins.KEPT_IDS), sorted(ids[d] for ids in (mkonline.MODEM_IDS, mkonline.ADAPTER_IDS) for d in kept))
        for adapter, disc in ((a, d) for a in (False, True) for d in kept):
            row = pins.load(adapter)[disc]
            self.assertNotEqual(row["data"], pins.KEPT_IDS[row["id"]])
            self.assertEqual(pins.disc_problems(dict(row, data=pins.KEPT_IDS[row["id"]]), row["id"], row["data"]), [])
            self.assertEqual(len(pins.disc_problems(row, row["id"], "00000001")), 1)

    def test_no_newest_id_is_held_to_fewer_seats(self):
        sys.path.insert(0, str(HERE.parent / "helper"))
        import sbhelper
        self.assertEqual([d for d in LOCKSTEP if int(mkonline.pinned_id(d), 16) in sbhelper.ROOM_ID_SEATS], [])


class Sources(unittest.TestCase):
    """What the sum covers, on a copy of patches/."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "patches"
        shutil.copytree(str(pins.PATCHES), str(self.root), ignore=shutil.ignore_patterns("build*", "__pycache__"))

    def edit(self, name, a, b):
        p = self.root / name
        t = p.read_bytes().decode("utf-8")
        self.assertIn(a, t)
        p.write_bytes(t.replace(a, b, 1).encode("utf-8"))

    def moved(self, name, a, b):
        was = {d: pins.source_sum(d, self.root) for d in LOCKSTEP}
        self.edit(name, a, b)
        return [d for d in LOCKSTEP if pins.source_sum(d, self.root) != was[d]]

    def test_code_the_hook_is_made_of_moves_it(self):
        self.assertEqual(self.moved("blast-chamber/bc_logic.h", "BC_SYNC   0xFFFF", "BC_SYNC   0xFFFD"), ["SBBLAST"])
        self.assertEqual(self.moved("blast-chamber/hook.ld", "SECTIONS", "SECTIONS /**/ X"), ["SBBLAST"])
        self.assertEqual(self.moved("blast-chamber/mkbc.py", "import", "import os\nimport"), ["SBBLAST"])
        self.assertEqual(self.moved("blast-chamber/Makefile", "TEXT2 = 1", "TEXT2 = 2"), ["SBBLAST"])
        self.assertEqual(self.moved("warcraft-ii/glue/lockstep.c", "\n#include", "\nint more;\n#include"), ["SBWC2"])
        self.assertGreater(len(self.moved("common/lsnet.h", "#endif", "int more;\n#endif")), 20)

    def test_a_games_row_moves_only_its_own_disc(self):
        import adapterfile
        both = {d: pins.source_sum(d, self.root, adapter=True) for d in mkonline.ADAPTER_IDS}
        with mock.patch.dict(adapterfile.GAMES, {"dodonpachi": adapterfile.GAMES["dodonpachi"]._replace(padw=1)}):
            self.assertEqual([d for d in both if pins.source_sum(d, self.root, adapter=True) != both[d]], ["SBDDP"])

    def test_the_adapters_module_moves_the_discs_that_have_it(self):
        def sums(adapter):
            return {d: pins.source_sum(d, self.root, adapter=adapter) for d in mkonline.ADAPTER_IDS}
        for name, a, b in (("common/p2link.h", "#endif", "int more;\n#endif"), ("common/p2hook.h", "#endif", "int more;\n#endif"),
                           ("common/p2mod/p2mod.c", "\n#include", "\nint more;\n#include"), ("common/p2mod/p2mod.ld", "SECTIONS", "SECTIONS X")):
            plain, both = sums(False), sums(True)
            self.edit(name, a, b)
            self.assertEqual(sums(False), plain, name)
            self.assertEqual([d for d in both if sums(True)[d] == both[d]], [], name)

    def test_what_is_not_in_the_disc_does_not(self):
        self.assertEqual(self.moved("blast-chamber/hook.c", "\n#include", "\n/* a \"note\" */   // another\n\n#include"), [])
        self.assertEqual(self.moved("blast-chamber/mkbc.py", "\nimport", "\n# a note\n\nimport"), [])
        self.assertEqual(self.moved("blast-chamber/host_test.c", "#include", "int more;\n#include"), [])
        for p in self.root.rglob("*.h"):
            p.write_bytes(p.read_bytes().replace(b"\r", b"").replace(b"\n", b"\r\n"))
        self.assertEqual([d for d in LOCKSTEP if pins.source_sum(d, self.root) != pins.source_sum(d)], [])

    def test_a_comment_mark_in_a_string_is_no_comment(self):
        self.assertEqual(pins.plain_c('a = "/* x */ // y";  b;\n// z\nc'), 'a = "/* x */ // y"; b;\nc')


class Built(unittest.TestCase):
    ROW = {"id": "00000001", "data": "0000000A", "sources": "s"}

    def test_the_built_discs_data(self):
        self.assertEqual(pins.disc_problems(self.ROW, "00000001", "0000000A"), [])
        self.assertIn("under the unchanged id 00000001", pins.disc_problems(self.ROW, "00000001", "0000000B")[0])
        self.assertEqual(pins.disc_problems(self.ROW, "00000002", "0000000B"), [])

    def test_record_refuses_new_data_under_the_old_id(self):
        table = {"SBX": dict(self.ROW)}
        with self.assertRaises(SystemExit):
            pins.put(table, "SBX", "00000001", "0000000B", "t")
        self.assertEqual(table["SBX"], self.ROW)
        pins.put(table, "SBX", "00000001", "0000000A", "t")             # other sources, the same disc
        self.assertEqual(table["SBX"]["sources"], "t")
        pins.put(table, "SBX", "00000002", "0000000B", "u")
        self.assertEqual(table["SBX"], {"id": "00000002", "data": "0000000B", "sources": "u"})

    def test_a_disc_nobody_has_built_yet(self):
        """Its id and its sources are there, its data comes with the first build; from then on it is held to that."""
        table = {}
        pins.put(table, "SBX", "00000001", None, "s")
        self.assertEqual(pins.disc_problems(table["SBX"], "00000001", "0000000A"), [])
        pins.put(table, "SBX", "00000001", "0000000A", "s")
        self.assertEqual(table["SBX"], self.ROW)
        with self.assertRaises(SystemExit):
            pins.put(table, "SBX", "00000001", None, "s")

    def test_the_file_is_as_record_writes_it(self):
        self.assertEqual(pins.FILE.read_bytes().replace(b"\r", b"").decode(), pins.text(json.loads(pins.FILE.read_text(encoding="utf-8"))))


if __name__ == "__main__":
    unittest.main()
