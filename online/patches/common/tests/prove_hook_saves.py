#!/usr/bin/env python3
"""Break a hook's save rules one way at a time, build it, and check test_hook_saves.py fails each time (about 5 s each,
docker). prove_hook_saves.py [GAME ...]"""

import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PATCHES = os.path.dirname(os.path.dirname(HERE))
SEATS = '#include "lssave.h"', '#define LS_SAVE_ON() (S.seats && LS_SAVE->magic == LS_SAVE_MAGIC)\n#include "lssave.h"'

LSSAVE = "../common/lssave.h"
MUTATIONS = [   # (game, name, file, old, new)
    ("death-tank", "a Delete reaches the console's own file", LSSAVE, "            LS_SAVE->len = 0;",
     "            { LS_SAVE->len = 0; LS_SAVE_REAL(op, a, b, c, d); }"),
    ("death-tank", "a Delete reaches the host's own file", LSSAVE, "            LS_SAVE->len = 0;",
     "            { LS_SAVE->len = 0; if (LS_SAVE->own) LS_SAVE_REAL(op, a, b, c, d); }"),
    ("death-tank", "the console's cartridge answers in a session", LSSAVE, "    if (a)\n        return LS_BUP_NON;",
     "    if (a)\n        return LS_SAVE_REAL(op, a, b, c, d);"),
    ("blast-chamber", "the save ends with the session", "hook.c", *SEATS),
    ("blast-chamber", "a solo boot takes a session's save", "hook.c", '    if (!S.seats || LS_SAVE->len > LS_SAVE_MAX)\n',
     '    if (LS_SAVE->len > LS_SAVE_MAX)\n'),
    ("burning-rangers", "the save ends with the session", "hook.c", *SEATS),
    ("burning-rangers", "a solo boot takes a session's save", "hook.c", '    if (!S.seats || ((struct',
     '    if (((struct'),
    ("guardian-heroes", "the save ends with the session", "hook.c", *SEATS),
    ("guardian-heroes", "a solo boot takes a session's save", "hook.c", '    else\n        LS_SAVE->magic = 0;',
     '    else\n        ;'),
    ("megamix", "the save ends with the session", "hook.c", *SEATS),
    ("megamix", "a solo boot takes a session's save", "hook.c", '    else\n        LS_SAVE->magic = 0;',
     '    else\n        ;'),
    ("radiant-silvergun", "the save ends with the session", "rsg_save.h", *SEATS),
    ("radiant-silvergun", "a solo boot takes a session's save", "rsg_save.h", '    if (!session || stage->magic',
     '    if (stage->magic'),
    ("radiant-silvergun", "a failed Read's fresh save goes over the host's", "rsg_save.h", "LS_SAVE_GONE() (LS_SAVE->own = 0)",
     "LS_SAVE_GONE() ((void)0)"),
    ("radiant-silvergun", "a Read of another device or name lets the data go", "rsg_save.h", "    if (op == LS_B_READ && !r)", "    if (op == LS_B_READ)"),
    ("radiant-silvergun", "any Read that fails ends the host's writes", "rsg_save.h", "    if (op == LS_B_READ && !r)",
     "    if (op == LS_B_READ && r && LS_SAVE->len)\n        LS_SAVE->own = 0;\n    if (op == LS_B_READ && !r)"),
    ("radiant-silvergun", "a fresh save written where the game loads", "rsg_save.h", "    if (LS_SAVE->len) ", "    if (1) "),
    ("death-tank", "the save ends with the session", "hook.c", *SEATS),
    ("death-tank", "a solo boot takes a session's save", "hook.c", '    if (!S.seats || LS_SAVE->len > LS_SAVE_MAX)\n',
     '    if (LS_SAVE->len > LS_SAVE_MAX)\n'),
    ("winter-heat", "the save ends with the session", "hook.c", *SEATS),
    ("winter-heat", "a solo boot takes a session's save", "hook.c", '    if (S.seats && SAVE_STAGE->magic',
     '    if (SAVE_STAGE->magic'),
    ("fighting-vipers", "the save ends with the session", "hook.c", *SEATS),
    ("fighting-vipers", "a solo boot takes a session's save", "hook.c", '    if (S.seats && SAVE_STAGE->magic',
     '    if (SAVE_STAGE->magic'),
    ("battle-garegga", "the save ends with the session", "hook.c", *SEATS),
    ("battle-garegga", "a solo boot takes a session's save", "hook.c", '    if (S.seats && SAVE_STAGE->magic',
     '    if (SAVE_STAGE->magic'),
    ("battle-garegga", "a failed Read's fresh save goes over the host's", "hook.c", "LS_SAVE_GONE() (LS_SAVE->own = 0)",
     "LS_SAVE_GONE() ((void)0)"),
    ("battle-garegga", "a Read of another device or name lets the data go", "hook.c", "    if (op == LS_B_READ && !r)", "    if (op == LS_B_READ)"),
    ("battle-garegga", "any Read that fails ends the host's writes", "hook.c", "    if (op == LS_B_READ && !r)",
     "    if (op == LS_B_READ && r && LS_SAVE->len)\n        LS_SAVE->own = 0;\n    if (op == LS_B_READ && !r)"),
    ("battle-garegga", "a fresh save written where the game loads", "hook.c", "        if (LS_SAVE->len) ", "        if (1) "),
    ("dodonpachi", "the save ends with the session", "hook.c", *SEATS),
    ("dodonpachi", "a solo boot takes a session's save", "hook.c", '    if (S.seats && SAVE_STAGE->magic',
     '    if (SAVE_STAGE->magic'),
    ("guardian-force", "the save ends with the session", "hook.c", *SEATS),
    ("guardian-force", "a solo boot takes a session's save", "hook.c", '    if (S.seats && SAVE_STAGE->magic',
     '    if (SAVE_STAGE->magic'),
]


def failed(game, build):
    r = subprocess.run([sys.executable, "-m", "unittest", "test_hook_saves"], cwd=HERE, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, env=dict(os.environ, SAVES_ONLY=game, HOOK_BUILDS=build))
    assert b"skipped" not in r.stdout and b"Ran 0 tests" not in r.stdout, r.stdout.decode()
    return r.returncode != 0


def main():
    survived = 0
    for game in dict.fromkeys(m[0] for m in MUTATIONS if not sys.argv[1:] or m[0] in sys.argv[1:]):
        for _, name, path, old, new in [(game, "as it is", "hook.c", "", "")] + [m for m in MUTATIONS if m[0] == game]:
            tmp = tempfile.mkdtemp(prefix="hook-saves-")
            try:
                for d in (game, "common"):
                    shutil.copytree(os.path.join(PATCHES, d), os.path.join(tmp, "p", d), ignore=shutil.ignore_patterns("build*/"))
                src = os.path.join(tmp, "p", game, path)
                with open(src) as f:
                    text = f.read()
                assert not old or text.count(old) == 1, (game, name)
                with open(src, "w") as f:
                    f.write(text.replace(old, new) if old else text)
                if old:                         # a broken copy may be a few bytes longer than the disc's room: only the test runs it
                    ld = os.path.join(tmp, "p", game, "hook.ld")
                    with open(ld) as f:
                        rules = f.read()
                    with open(ld, "w") as f:
                        f.write("".join(x + "\n" for x in rules.split("\n") if not x.startswith("ASSERT(")))
                r = subprocess.run(["bash", os.path.join(tmp, "p", "common", "build-hook.sh"), os.path.join(tmp, "p", game)],
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                assert r.returncode == 0, r.stdout.decode()
                shutil.copytree(os.path.join(tmp, "p", game, "build"), os.path.join(tmp, "b", game))
                bad = failed(game, os.path.join(tmp, "b"))
                if not old:
                    assert not bad, "%s fails with no mutation" % game
                    continue
                print("%s  %s: %s" % ("caught  " if bad else "SURVIVED", game, name), flush=True)
                survived += not bad
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
    sys.exit(1 if survived else 0)


if __name__ == "__main__":
    main()
