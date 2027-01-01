"""Without P2LINK the online room's programs are what they were before the WiFi adapter.
The first test needs nothing: none of the adapter's names or words are left in what the compiler gets. The second builds the programs of BASE and
of this tree and compares them byte for byte: it needs the SH-2 toolchain (SATURN_SDK_ROOT, /opt/saturn-sdk) and SATURN_LIBS, as sb/build.sh.
Whoever changes the room itself takes their own commit as BASE, once the second test has passed on the one before it."""
import io
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path

ONLINE = Path(__file__).resolve().parents[1]
BASE = "d659ab54cc30"
SOURCES = ("sb/main.c", "sb/lobby/main.c", "sb/launch.c", "sb/launcher.c", "sb/igrkeep.c", "sb/smpcpad.c", "sb/smpcpad.h")
PROGRAMS = ("switchboard.bin", "lobby.bin", "linktest.bin", "loader.bin")
FREE = {"p2bus_choose", "p2bus_on", "p2bus_asks", "p2bus_waits", "p2bus_end", "p2bus_unused", "p2bus_older",     # p2bus.h, p2dial.h: nothing without P2LINK
        "p2dial_late", "p2dial_begin", "p2dial_field", "p2dial_ms", "p2dial_end", "p2dial_again"}
SDK = Path(os.environ.get("SATURN_SDK_ROOT", "/opt/saturn-sdk"))
LIBS = Path(os.environ.get("SATURN_LIBS", "/libs"))


def plain(text):
    """text without its comments and what is there with SB_P2LINK alone."""
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    out, stack = [], []         # per #if: None, or whether this part is in
    for line in text.split("\n"):
        w = line.split()
        if w and w[0] in ("#if", "#ifdef", "#ifndef"):
            stack.append({"#ifdef": False, "#ifndef": True}.get(w[0]) if w[1:2] == ["SB_P2LINK"] else None)
        elif w and w[0] == "#else" and stack[-1] is not None:
            stack[-1] = not stack[-1]
        elif w and w[0] == "#endif":
            stack.pop()
        elif False not in stack:
            out.append(line)
    return "\n".join(out)


def left(text):
    return sorted({n for n in re.findall(r"\b[pP]2\w+", plain(text)) if n not in FREE} |
                  set(re.findall(r'"[^"\n]*(?:WiFi|adapter)[^"\n]*"', plain(text))))


class Plain(unittest.TestCase):
    def test_no_name_and_no_word_of_the_adapter_is_left(self):
        for name in SOURCES:
            text = re.sub(r'#include "p2\w+\.h"', "", (ONLINE / name).read_text(encoding="utf-8"))
            self.assertEqual(left(text), [], name)

    def test_the_first_test_sees_one(self):
        self.assertEqual(left('#ifdef SB_P2LINK\nint p2x;\n#else\nint p2y;\n#endif\nf("WiFi adapter");'), ['"WiFi adapter"', "p2y"])

    def test_the_programs_are_byte_for_byte_those_of_before(self):
        if not (SDK / "bin/sh-elf-gcc").exists() or not (LIBS / "saturn-io").is_dir():
            self.skipTest("needs the SH-2 toolchain and SATURN_LIBS")
        got = subprocess.run(["git", "-C", str(ONLINE), "archive", BASE, "."], capture_output=True)
        if got.returncode:
            self.skipTest("needs the history back to " + BASE)
        with tempfile.TemporaryDirectory() as tmp:
            old, new = Path(tmp) / "old", Path(tmp) / "new"
            tarfile.open(fileobj=io.BytesIO(got.stdout)).extractall(old)
            shutil.copytree(ONLINE, new, ignore=shutil.ignore_patterns("build", "__pycache__"))
            for tree in (old, new):
                run = subprocess.run(["make", "-C", str(tree / "sb"), "all", "P2LINK=", "LOBBY_VERSION=test", "LT_COMMIT=test",
                                      "SATURN_SDK_ROOT=%s" % SDK, "SATURN_LIBS=%s" % LIBS], capture_output=True, text=True)
                self.assertEqual(run.returncode, 0, run.stderr[-2000:])
            for name in PROGRAMS:
                a, b = [(tree / "sb/build" / name).read_bytes() for tree in (old, new)]
                at = next((i for i in range(min(len(a), len(b))) if a[i] != b[i]), None)
                self.assertTrue(a == b, "%s: %d bytes, %d before, the first other one at %s" % (name, len(b), len(a), at))


if __name__ == "__main__":
    unittest.main()
