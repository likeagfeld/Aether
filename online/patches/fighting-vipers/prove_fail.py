#!/usr/bin/env python3
"""Break hook.c, fvsave.h and mkfv.py one way at a time, in a copy, and check test_mkfv.py fails each time.

  /usr/bin/python3 prove_fail.py      (after ./build.sh; FV_CUE as for test_mkfv add the disc ones)"""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
DISC = bool(os.environ.get("FV_CUE"))
BUILT = (HERE / "build" / "hook.sym").exists()

MUTATIONS = [   # (name, file, old, new, needs the disc; "build": its tests read the built hook, build/hook.sym)
    ("save: any file written in a session", "fvsave.h", "    if (op == LS_B_WRITE && LS_SAVE_ON())",
     "    if (0)", False),
    ("save: the name compared one byte short", "fvsave.h", "i < (int)sizeof(want); i++",
     "i < (int)sizeof(want) - 1; i++", False),
    ("save: GetDate answered from the session", "fvsave.h", "    if (op == FV_B_GETDATE)\n        return LS_SAVE_REAL",
     "    if (0)\n        return LS_SAVE_REAL", False),
    ("save: another name than mkfv.py's", "fvsave.h", '"FVIPER_ON"', '"FVIPER_OM"', False),
    ("hook: a vblank literal left out", "hook.c", "0x06042A58,\n", "\n", False),
    ("hook: a pad record literal left out", "hook.c", "0x06042EF4, ", "", False),
    ("hook: the soft reset's bra one short", "hook.c", "0xA03E,", "0xA03D,", False),
    ("hook: the title's bra elsewhere", "hook.c", "{ 0xA017,", "{ 0xA018,", False),
    ("hook: slSynch's call restored wrong", "hook.c", "0xB064,", "0xB062,", False),
    ("hook: the session copy over the staff roll", "hook.c", "#define LS_SAVE_AT   0x0609E000",
     "#define LS_SAVE_AT   0x060A3800", False),
    ("hook: staged elsewhere", "hook.c", "((struct ls_save *)0x002FC000)", "((struct ls_save *)0x002FD000)", False),
    ("leave: the vblank list keeps the play-time callback", "mkfv.py",
     '    (0x06022B90, 0x0603109C, "_hook_vbl"),          # the boot\'s vblank list entry: the play-time callback\n', "", "build"),
    ("leave: hook_vbl watches outside a session", "hook.c", "    if (S.armed)\n        ls_leave_field(", "    ls_leave_field(", "build"),
    ("leave: hook_vbl reads the step's pad", "hook.c", "ls_leave_field((local_pad() & LS_LEAVE) == LS_LEAVE);",
     "ls_leave_field((S.local & LS_LEAVE) == LS_LEAVE);", "build"),
    ("leave: the play time dropped", "hook.c", "        ls_leave_field((local_pad() & LS_LEAVE) == LS_LEAVE);\n    PLAY_TIME();",
     "        ls_leave_field((local_pad() & LS_LEAVE) == LS_LEAVE);", "build"),
    ("leave: the play time only in a session", "hook.c", "    if (S.armed)\n        ls_leave_field((local_pad() & LS_LEAVE) == LS_LEAVE);\n    PLAY_TIME();",
     "    if (S.armed) {\n        ls_leave_field((local_pad() & LS_LEAVE) == LS_LEAVE);\n    PLAY_TIME(); }", "build"),
    ("leave: the step does not start the quiet fields", "hook.c", "    ls_leave_step((S.local & LS_LEAVE) == LS_LEAVE);",
     "    ls_leave_watch((S.local & LS_LEAVE) == LS_LEAVE);", "build"),
    ("leave: with no shared save the BIOS's table, outside the hold", "hook.c",
     "    hook_bup_tbl = S.seats || LS_SAVE_ON() ?", "    hook_bup_tbl = LS_SAVE_ON() ?", "build"),
    ("save: past the session's end the BIOS's own table", "hook.c",
     "    hook_bup_tbl = S.seats || LS_SAVE_ON() ?", "    hook_bup_tbl = S.seats ?", "build"),
    ("leave: the save code before lsnet.h, no hold", "hook.c", '#include "lsnet.h"\n', '#include "lssave.h"\n#include "lsnet.h"\n', "build"),
    ("leave: the step does not watch", "hook.c", "    ls_leave_step((S.local & LS_LEAVE) == LS_LEAVE);\n", "", "build"),
    ("leave: quiet fields past a short press", "hook.c", "#define LS_LEAVE_QUIET 20 ", "#define LS_LEAVE_QUIET 60 ", "build"),
    ("leave: quiet fields inside a slow frame", "hook.c", "#define LS_LEAVE_QUIET 20 ", "#define LS_LEAVE_QUIET 4 ", "build"),
    ("leave: local_pad reads the session's record", "hook.c", "const volatile unsigned char *r = SGL_PER;", "const volatile unsigned char *r = (void *)FAKE_PER;", "build"),
    ("walls: P2's half left out", "mkfv.py", "6C73 B025 6D83 B020 0009", "6C73 B025 6D83 0009 0009", False),
    ("walls: r13 not P2 in P1's half", "mkfv.py", "6C73 B025 6D83", "6C73 B025 0009", False),
    ("walls: r12 and r13 left as P2's half has them", "mkfv.py", "2DCA 2CDA 2DCA 0009 0009", "0009 0009 0009 0009 0009", False),
    ("walls: the job posted as on the retail disc", "mkfv.py", '"6C73 B025 6D83 B020 0009 2DCA 2CDA 2DCA 0009 0009"',
     '"C612 E130 D20E 1010 1021 700C C212 6C73 B01E 6D83"', False),
    ("spheres: P2's left out", "mkfv.py", "8012 BF81 0009", "8012 0009 0009", False),
    ("spheres: P1's function for P2", "mkfv.py", "8012 BF81 0009", "8012 BF84 0009", False),
    ("spheres: from the master's old cache", "mkfv.py", "E1A4 4108 E011 8012 BF81", "0009 0009 0009 0009 BF81", False),
    ("spheres: the job posted as on the retail disc", "mkfv.py", "E1A4 4108 E011 8012 BF81 0009 0009",
     "C612 E130 D246 1010 1021 700C C212", False),
    ("cache: P2's step from the slave's old lines", "mkfv.py", '8BFB", "E1A4 4108 E011 8012"', '8BFB", "0009 0009 0009 0009"', False),
    ("hits: the master reads the slave's rows", "mkfv.py", '"DB0D ED50"', '"DB0D ED54"', False),
    ("hits: the slave reads the master's rows", "mkfv.py", '"DB0F ED54"', '"DB0F ED50"', False),
    ("hits: the master's rows by the wrong bit", "mkfv.py", '"00200000", "00100000"', '"00200000", "00200000"', False),
    ("hits: the slave's rows by the wrong bit", "mkfv.py", '"00100000", "00200000"', '"00100000", "00100000"', False),
    ("hits: the columns not made whole", "mkfv.py", "D00D 400B 0009", "D00D 0009 D10D", False),
    ("hits: a sphere with no radius counted", "../common/fightcode.py", "2008 890A", "2008 0009", False),
    ("apart: a span left out", "mkfv.py", "(0x560, 0x570), ", "", False),
    ("apart: the own copies of the other left out", "mkfv.py", ", (0x1DB0, 0x1E10)", "", False),
    ("apart: the slave still reads player 1 himself", "mkfv.py", "0x0600C800, 0x0600C82C,", "0x0600C800, 0x0600C800,", False),
    ("apart: two copies in one place", "mkfv.py", "0x0606A70C, 0x0606A80C", "0x0606A70C, 0x0606A7FC", False),
    ("apart: no wait for the other step", "../common/apart.py", "  bt wait\n", "  nop\n", False),
    ("apart: nothing carried over", "../common/apart.py", "cmp/eq r1,r2", "cmp/eq r1,r1", False),
    ("check: player 2 left out", "hook.c", " + 3 * FIGHTER(FIGHTER_2)", "", False),
    ("check: in every mode", "hook.c", "    if (MODE == FIGHT_MODE)\n", "", False),
    ("random: slRandom left alone", "mkfv.py", ' + own_random(0x06057D04, 0x06057ED0, sym["_G"])', "", False),
    ("random: another state than the seed", "mkfv.py", 'sym["_G"]', 'sym["_G"] + 4', False),
    ("random: the state through the cache", "../common/fightcode.py", "(state + 0x20000000)", "state", False),
    ("mkfv: the stock check checks nothing", "mkfv.py", "            bad.append(at)", "            pass", False),
    ("mkfv: B.M. left locked", "mkfv.py", 'bytes.fromhex("87FF")', 'bytes.fromhex("07FF")', True),
    ("mkfv: the 300 count left out", "mkfv.py", '(0xAF0, bytes(2), (300).to_bytes(2, "big"))',
     '(0xAF0, bytes(2), bytes(2))', True),
    ("mkfv: the retail save name kept", "mkfv.py",
     "    onlinesave.rename(game, SAVE_NAME_AT - GAME_BASE, RETAIL_SAVE, SAVE_NAME)\n", "", True),
    ("mkfv: the game's files before the library's entries", "mkfv.py",
     '["0"] + ours + stock', '["0"] + stock + ours', True),
    ("mkfv: FV/ one sector long", "../common/disclayout.py", "        self.root = root\n",
     "        self.root = root\n        write_at(t1, stock_lba + 1, bytes(stock_size - USER))\n", True),
]


def copy_tree(tmp):
    (tmp / "tools").mkdir()
    for f in ("mkonline.py", "mkaether.py", "mkrooms.py", "oldnet.py", "mkdisc.py", "mkdesc.py", "mkcue.py"):
        shutil.copy(REPO / "tools" / f, tmp / "tools" / f)
    loader = Path("sb", "build", "loader.bin")          # the online layout's test needs it (sb/build.sh)
    if (REPO / loader).exists():
        (tmp / loader).parent.mkdir(parents=True)
        shutil.copy(REPO / loader, tmp / loader)
    for d in ("common", "bomberman", "guardian-heroes", "fighting-vipers"):
        shutil.copytree(REPO / "patches" / d, tmp / "patches" / d, ignore=shutil.ignore_patterns("__pycache__"))


def main():
    survived = []
    for name, f, old, new, disc in [("the copy as it is", None, "", "", False)] + MUTATIONS:
        if disc == "build" and not BUILT:       # test_mkfv.LeaveInLoads skips itself: nothing would be proved
            print("%-48s skipped (needs ./build.sh)" % name)
            continue
        if disc is True and not DISC:
            print("%-48s skipped (needs FV_CUE)" % name)
            continue
        tmp = Path(tempfile.mkdtemp(prefix="fv-prove-"))
        try:
            copy_tree(tmp)
            path = tmp / "patches" / "fighting-vipers" / (f or "mkfv.py")
            src = path.read_text()
            if f:
                assert src.count(old) == 1, name
                path.write_text(src.replace(old, new))
            r = subprocess.run([sys.executable, "-m", "unittest", "test_mkfv"], cwd=str(tmp / "patches" / "fighting-vipers"),
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
            if not f:                                   # every "caught" below means nothing unless this passes
                if r.returncode:
                    print(r.stdout)
                    sys.exit("the copy fails with no mutation")
                continue
            print("%-48s %s" % (name, "caught" if r.returncode else "SURVIVED"))
            if not r.returncode:
                survived.append(name)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    sys.exit(1 if survived else 0)


if __name__ == "__main__":
    main()
