#!/usr/bin/env python3
"""Break hook.c one way at a time and check that test_hook.py's named source rule fails each time."""

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_hook as t  # noqa: E402

ASK = "test_a_movie_asks_for_its_bundle"
READ = "test_a_background_read_returns_with_the_library_done"
MUTATIONS = [
    (READ, "        } while (mode);", "        } while (mode != 0 && !(mode == 1 && got >= bytes));"),
    (READ, "        } while (mode);", "        } while (0);"),
    (READ, "    if (S.armed) {\n        do {", "    if (1) {\n        do {"),
    (ASK, "if (!ls_ask(++G.fields))", "if (!ls_have())"),
    (ASK, "if (!ls_ask(++G.fields))", "if (!ls_ask(S.run))"),
    (ASK, "if (!ls_ask(++G.fields))", "if (!ls_ask(G.fields))"),
    (ASK, "        next_bundle(0);\n", "        next_bundle(1);\n"),
    (ASK, "#define LS_MOVIE\n", ""),
]


def fails(method, src):
    t.HOOK_SRC = src
    r = unittest.TestResult()
    t.Source(method).run(r)
    return not r.wasSuccessful()


def main():
    src = (HERE / "hook.c").read_text().replace("\r\n", "\n")
    survived = 0
    for method, old, new in MUTATIONS:
        assert not fails(method, src), "%s fails on the unchanged hook.c" % method
        assert src.count(old) == 1, old
        caught = fails(method, src.replace(old, new))
        survived += not caught
        print("%-36s %-40s %s" % (method, " ".join(old.split()), "caught" if caught else "SURVIVED"))
    print("%d mutations, %d survived" % (len(MUTATIONS), survived))
    sys.exit(1 if survived else 0)


if __name__ == "__main__":
    main()
