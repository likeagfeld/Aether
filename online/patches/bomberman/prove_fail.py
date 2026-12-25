#!/usr/bin/env python3
"""Break mkbomb.py / bomb_sites.h / mkdisc.py one way at a time (rule 1) and check test_mkbomb fails each time; and
hook.c's movie, its run's pad, the lost UART and the drive's questions one way at a time (test_host).

  BOMB_CUE="Saturn Bomberman (USA) (1S).cue" /usr/bin/python3 prove_fail.py      (after ./build.sh; a few minutes)
  /usr/bin/python3 prove_fail.py host                                            (test_host's alone: a host cc is enough)
"""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ONLINE = HERE.parent.parent

MUTATIONS = [
    ("patches/bomberman/mkbomb.py", "the loader written over the retail launcher",
     '    disc.close()\n', '    disc.close()\n    write_at(t1, names["0"][2], loader)\n'),
    ("patches/bomberman/mkbomb.py", "the retail launcher dropped from the tree",
     '(old_dir, [retail["0"]])', "(old_dir, [])"),
    ("patches/bomberman/mkbomb.py", "a root file id moves",
     "(root, kept + ours)", "(root, ours + kept)"),
    ("patches/bomberman/mkbomb.py", "HOOK.BIN's CRC not in BOMBIP.BIN",
     "    struct.pack_into(\">III\", k, t2 - IP_BASE + d, hook_lba, hook_size, hook_crc)",
     "    struct.pack_into(\">III\", k, t2 - IP_BASE + d, hook_lba, hook_size, 0)"),
    ("patches/bomberman/bomb_sites.h", "a library literal left naming the old table",
     "    KP(0x06058E6C, 4, 0x06002F3C, LIB(0x3C)),\n", ""),
    ("patches/bomberman/bomb_sites.h", "a site's retail value wrong",
     "    KP(0x060070D0, 4, 0x06029364, hook_step),", "    KP(0x060070D0, 4, 0x06029366, hook_step),"),
    # mkbomb.py names no library and mkdisc.py never loads one: each layer alone is test_mkdisc_ownboot's
    ("tools/mkdisc.py", "mkdisc names the kept library again",
     '                 lib=None, launcher=None)     # no library is loaded; the launcher is always ours',
     '                 lib=desc["lib"] if keep else None, launcher=None)', "../../tools/test_mkdisc_ownboot.py"),
    ("tools/mkdisc.py", "mkdisc loads the kept library again",
     "        disc_files = b\"AOF1\" + struct.pack(\">6I\", ip_rec[2], len(ip), 0, 0, 0, 0)",
     "        disc_files = b\"AOF1\" + struct.pack(\">6I\", ip_rec[2], len(ip), *(lib_rec[2:4] if lib_rec and a.keep_retail else (0, 0)), 0, 0)",
     "../../tools/test_mkdisc_ownboot.py"),
]

HOST = [
    ("a movie's lost bundle not asked for", "        G.asking = held = !ls_ask(G.field);", "        G.asking = held = !ls_have();"),
    ("the ask's clock stands still in a hold", "    G.field++;\n", "    if (!G.asking)\n        G.field++;\n"),
    ("the ask goes on after its bundle", "(G.asking || !ls_have());", "1;"),
    ("the closing packet never sent", "(G.asking || !ls_have());", "!ls_have();"),
    ("a held field counts a tick", "!tick_wanted() || held) {", "!tick_wanted()) {"),
    ("a press in a hold lost", "    if (S.up_run != S.run) {\n        S.local =", "    {\n        S.local ="),
    ("a press sent twice", "        G.local = G.now;\n    }\n}", "    }\n}"),
    ("the pad taken after the ask", "        run_pad();\n        G.asking", "        G.asking"),
    ("a wait in the pad read sends an older pad", "        run_pad();                          /*", "        /*"),
    ("a late vblank-in finds the scroll to copy", "        SCROLL_DUE = 0;\n", ""),
    ("the scroll copy a late wait held is lost", "        SCROLL_DUE = G.due;\n", ""),
    ("the held request over the game's newer one", "        if (G.due > SCROLL_DUE) ", "        "),
    ("the held request given back only to an empty word", "        if (G.due > SCROLL_DUE) ", "        if (!SCROLL_DUE) "),
    ("a request given back again and again", "            SCROLL_DUE = G.due;\n        G.due = 0;\n", "            SCROLL_DUE = G.due;\n"),
    ("every wait holds the scroll copy", "SCU_IST & 2 && SCROLL_DUE", "SCROLL_DUE"),
    ("the step's wait lets the late copy through", "        wait_run();                         /* a lost", "        ls_wait();                         /* a lost"),
    ("the pad read's wait lets the late copy through", "        wait_run();                         /* only", "        ls_wait();                         /* only"),
    ("a UART that reads 0xFF not a lost call", "#define LS_LSR_GONE 120 ", "/* */"),
    ("a question answered by this console's drive alone", "    G.wait = W_ASK;\n", "    if (!busy)\n        return 0;\n    G.wait = W_ASK;\n"),
    ("ready said before its own drive is done", "    if (!busy)\n        G.ready = 1;\n    return 1;", "    G.ready = 1;\n    return 1;"),
    ("a question no step puts stays open", "(G.go || !G.asked))", "G.go)"),
    ("a question put once counts as put for good", "    G.asked = 0;\n", ""),
    ("the ready flag outlives a question given up", "    G.wait = G.ready = G.go = 0;\n    G.strict", "    G.wait = G.go = 0;\n    G.strict"),
    ("the release outlives a question given up", "    G.wait = G.ready = G.go = 0;\n    G.strict", "    G.wait = G.ready = 0;\n    G.strict"),
    ("ready pads on the way count for the next wait", "#define OLD_PADS 64", "#define OLD_PADS 0"),
    ("a stream's wait takes a given up question's pads", "    G.strict = 1;\n", ""),
    ("an answered question stays answered", "(G.go || !G.asked))", "!G.asked)"),
    ("only the first to ask in a step is answered", "    if (G.go)\n        return 0;\n", "    if (G.go) {\n        drop_wait();\n        return 0;\n    }\n"),
    ("a question takes the pads of the wait before it", "((G.wait == W_STREAM && !G.strict) ||", "(!G.strict ||"),
    ("the run a question was given up at not kept", "    G.strict = 1;\n    G.ended = S.run;\n", "    G.strict = 1;\n"),
    ("the run a wait was released at not kept", "        G.ended = S.run;\n", ""),
    ("every wait counts the old pads out", "((G.wait == W_STREAM && !G.strict) || S.run", "(S.run"),
    ("a stream's wait keeps an open question's state", "    if (G.wait)\n        drop_wait(); ", "    if (0)\n        drop_wait(); "),
    ("a question takes over a stream's wait", "    if (G.wait == W_STREAM) ", "    if (0) "),
    ("a question holds a console released early", "        if (G.wait == W_STREAM && !G.ready)", "        if (!G.ready)"),
    ("a stream's wait does not hold it", "        if (G.wait == W_STREAM && !G.ready)", "        if (0)"),
    ("no session: a question waits", "    if (!S.seats)\n        return busy;\n", ""),
    ("a movie's leftovers stay", "        movie_clear();\n", "        ;\n"),
    ("cleared before the movie", "    movie_body(file, mask, &G.skipw);\n    G.movie = 0;\n    hook_streamwait();\n    if (S.seats)\n        movie_clear();\n",
     "    if (S.seats)\n        movie_clear();\n    movie_body(file, mask, &G.skipw);\n    G.movie = 0;\n    hook_streamwait();\n"),
    ("cleared before the player's last write", "    hook_streamwait();\n    if (S.seats)\n        movie_clear();\n", "    if (S.seats)\n        movie_clear();\n    hook_streamwait();\n"),
    ("cleared outside a session", "    if (S.seats)\n        movie_clear();\n", "    movie_clear();\n"),
    ("the random numbers cleared too", "{ 0x060C341C, 0x060E8C9C }", "{ 0x060BF400, 0x060E8C9C }"),
    ("the menus' state behind the ring cleared too", "{ 0x060C341C, 0x060E8C9C }", "{ 0x060C341C, 0x060F041C }"),
    ("the object table left out", "{ 0x060C341C, 0x060E8C9C }", "{ 0x060C341C, 0x060D5F30 }"),
    ("a playing track reads as over", "ask(*stat == 3) ? 3 : 1", "ask(*stat != 3) ? 3 : 1"),
]
MUTATIONS += [("patches/bomberman/hook.c", n, a, b, "test_host.py") for n, a, b in HOST]


def main():
    global MUTATIONS
    bad = 0
    if sys.argv[1:] == ["host"]:
        MUTATIONS = MUTATIONS[-len(HOST):]
    plain = [(m[0], "", "", "", *m[4:]) for m in {tuple(m[4:]): m for m in MUTATIONS}.values()]   # one per test file
    for path, name, old, new, *test in plain + MUTATIONS:
        with tempfile.TemporaryDirectory() as t:
            root = Path(t) / "online"
            shutil.copytree(str(ONLINE / "tools"), str(root / "tools"), ignore=shutil.ignore_patterns("__pycache__"))
            shutil.copytree(str(ONLINE / "patches"), str(root / "patches"), ignore=shutil.ignore_patterns("__pycache__"))
            shutil.copytree(str(ONLINE / "helper"), str(root / "helper"), ignore=shutil.ignore_patterns("__pycache__"))
            if sys.argv[1:] != ["host"]:
                shutil.copytree(str(ONLINE / "sb" / "build"), str(root / "sb" / "build"))
            f = root / path
            src = f.read_text()
            if name and src.count(old) != 1:
                print("STALE   %s (%s)" % (name, path))
                bad += 1
                continue
            if name:
                f.write_text(src.replace(old, new))
            r = subprocess.run([sys.executable, "-m"] + (["unittest", "test_host"] if test == ["test_host.py"] else
                                ["pytest", "-q", "-x", (test or ["test_mkbomb.py"])[0]]),
                               cwd=str(root / "patches" / "bomberman"), stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, universal_newlines=True, env=dict(os.environ))
            if not name:                        # tests that fail by themselves would catch every mutation
                if r.returncode:
                    sys.exit("%s fails on the unchanged copy:\n%s" % ((test or ["test_mkbomb.py"])[0], r.stdout))
                continue
            print("%-7s %s" % ("caught" if r.returncode else "MISSED", name), flush=True)
            bad += not r.returncode
    print("%d of %d mutations caught" % (len(MUTATIONS) - bad, len(MUTATIONS)))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
