"""online/tools/test_no_boot_library.py -- every lockstep disc builds from a checkout with no boot library at all and
is the feed's disc.

The build needs nothing but the player's retail image, our switchboard, loader and hooks: no folder of old boot files,
no variable naming one, no patch step option for one. With AETHER_SOURCES (a JSON file {"DISC": "retail.cue", ...})
each listed lockstep disc is built by mkonline.py into a temporary folder with no library anywhere and its Track 01
md5 compared with the feed's target (slow: minutes per disc; the release check)."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ONLINE = HERE.parent
REPO = ONLINE.parent
sys.path.insert(0, str(HERE))
import mkonline  # noqa: E402

LOCKSTEP = [n for n, g in mkonline.GAMES.items() if "--mailbox" in g.args]
OLD_VAR = "SB_" + "X" + "BAND_LIB"      # the old library folder variable (in parts, so this file is not a hit)


def tracked(*paths):
    out = subprocess.run(["git", "-C", str(REPO), "ls-files", "--"] + list(paths), stdout=subprocess.PIPE, check=True)
    return [REPO / p for p in out.stdout.decode().split()]


class NoLibraryInput(unittest.TestCase):
    def test_mkonline_takes_no_library(self):
        src = (HERE / "mkonline.py").read_text(encoding="utf-8")
        for word in ("BOOT_LIB", "BOOT_FILES", "--lib", "{lib}"):
            self.assertNotIn(word, src)
        for name in LOCKSTEP:
            self.assertFalse(any("{lib}" in a or "LOADER.BIN" in a for a in (mkonline.GAMES[name].patch or (0, 0, []))[2]),
                             name)

    def test_no_patch_step_has_a_library_option(self):
        steps = [p for p in tracked("online/patches") if re.fullmatch(r"mk\w+\.py", p.name) or p.name == "front.py"]
        self.assertGreater(len(steps), 20)
        for p in steps:
            src = p.read_text(encoding="utf-8")
            self.assertNotIn('"--lib"', src, p)
            self.assertNotIn("a.lib", src, p)

    def test_no_variable_or_document_names_a_library_folder(self):
        hits = [str(p) for p in tracked() if p.is_file() and p.suffix in (".py", ".sh", ".md", ".ps1", ".yml", ".cs")
                and OLD_VAR.encode() in p.read_bytes()]
        self.assertEqual(hits, [])


@unittest.skipUnless(os.environ.get("AETHER_SOURCES"), "AETHER_SOURCES: the retail images to build from")
class EveryLockstepDiscIsTheFeeds(unittest.TestCase):
    def test_built_with_no_library_matches_the_feed(self):
        sources = json.loads(Path(os.environ["AETHER_SOURCES"]).read_text())
        feed = {g["disc"]: g for g in json.loads((ONLINE / "aether" / "games.json").read_text())["games"]}
        env = dict(os.environ, **{OLD_VAR: str(Path(tempfile.gettempdir()) / "no-such-library")})
        env.pop("SB_WC2_RC2", None)
        built = 0
        for name in LOCKSTEP:
            if name not in sources or name not in feed:
                continue
            with tempfile.TemporaryDirectory() as out:
                args = [sys.executable, str(HERE / "mkonline.py"), name, sources[name], out]
                if name == "SBWC2":
                    if "SBWC2_RC2" not in sources:
                        continue
                    args += ["--rc2", sources["SBWC2_RC2"]]
                r = subprocess.run(args, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                self.assertEqual(r.returncode, 0, (name, r.stdout.decode()[-2000:]))
                cue = mkonline.disc_cue(Path(out) / mkonline.CARD_DIR, name)
                self.assertEqual(mkonline.track01_md5(cue), feed[name]["target"]["track01_md5"], name)
                built += 1
        self.assertGreater(built, 0)


if __name__ == "__main__":
    unittest.main()
