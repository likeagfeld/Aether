#!/usr/bin/env python3
"""prove_pages.py: each mutation of a game disc's pages must make pages.sh fail. PROVE_ONLY: names."""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SB = HERE.parent.parent
PANEL, SCREEN = "panel/panel.c", "aether/screen.c"

MUTANTS = [
    ("a guest's leave question hidden by the count", PANEL, "#define leaving(p) ((p)->ldl == PANEL_LDL_LEAVE)", "#define leaving(p) 0"),
    ("four actions in a box for three", SCREEN, "57 + 32 + 16 * r->n_opt, f, edge);", "57 + 26 + 16 * r->n_opt, f, edge);"),
    ("the count's names run on", SCREEN, "        s_clip = 200;\n        tx(F_SMALL, r->count[0],", "        tx(F_SMALL, r->count[0],"),
    ("the count's second line runs on", SCREEN, "        s_clip = 200;\n        tx(F_SMALL, r->count[1],", "        tx(F_SMALL, r->count[1],"),
    ("a long ping runs into its bars", SCREEN, "    int n = !known(ms) || ms < 100 ? 2 : ms < 1000 ? 3 : 4;", "    int n = 2 + 0 * known(ms);"),
    ("a four digit ping runs into its bars", SCREEN, "ms < 1000 ? 3 : 4;", "3;"),
    ("the list room's ping runs into its bars", SCREEN, "xb = x1 - ping_w(ms) + 2, yb = y + 7;", "xb = x1 - 24 + 2, yb = y + 7;"),
    ("the list room's text runs into the bars", SCREEN, "tx = right - ping_w(row->ping) - 4;", "tx = right - 24 - 4;"),
    ("a six-letter name loses a letter", SCREEN, "(near ? 5 : 8);", "8;"),
    ("... by the column's width", SCREEN, "(two_columns(r) ? 2 : 0);", "0;"),
    ("... by the seat's width", SCREEN, "(cols == 2 ? 3 : 4)", "4"),
    ("... by its left edge", SCREEN, "    x0 += 4 - two;", "    x0 += 4 + 0 * two;"),
    ("a seat's name runs under the dot", SCREEN, "    s_clip = x1 - x0 - w - (near ? 5 : 8);", "    s_clip = x1 - x0 - 2;"),
    ("a dot under the bars", SCREEN, "rect(x1 - w - 5 + near, mid - 2, x1 - w - 2 + near, mid + 1,", "rect(x1 - w + 2, mid - 2, x1 - w + 5, mid + 1,"),
    ("a count cut to one digit", PANEL, '"Wait, or start anyway?"', '"Wait, or start without them?"'),
    ("a guest's count cut", PANEL, '"Some players didn\'t load"', '"Some players did not load"'),
    ("the news loses its end", SCREEN, 'const char* end = strstr(s, " needs ");', "const char* end = 0;"),
    ("the seconds are lost", SCREEN, "end = strrchr(s, '(');", "end = 0;"),
    ("the lobby's news loses its end", SCREEN, "    end_line(l->status, 308, 45, 170, 1, C_DIM);", "    s_al = 1; s_clip = 170; tx(F_SMALL, l->status, 308, 45, C_DIM, bgat(40));"),
    ("the news runs on", SCREEN, "    s_al = right;\n    s_clip = w;\n", "    s_al = right;\n"),
    ("the retry's button cut", SCREEN, "if (b && text_w(F_BODY, status) > iw) {", "if (0 && b) {"),
    ("whose room we leave is cut", PANEL, 'ps(&s, "You leave ");', 'ps(&s, "You\'ll leave ");'),
    ("a swap's end cut", PANEL, '" (swap ")', '" (swap with ")'),
]


def run(sb):
    env = dict(os.environ, SB=str(sb), OUT=str(sb / "out"))
    return subprocess.run(["sh", str(HERE / "pages.sh")], env=env, capture_output=True, text=True, errors="replace")


def main():
    only, missed, ran = os.environ.get("PROVE_ONLY"), 0, 0
    with tempfile.TemporaryDirectory() as d:
        sb = Path(d) / "sb"
        shutil.copytree(SB, sb, ignore=shutil.ignore_patterns("build"))
        r = run(sb)
        if r.returncode:
            sys.exit("the unmutated pages fail:\n" + r.stdout + r.stderr)
        for name, path, old, new in MUTANTS:
            if only and not any(o in name for o in only.split(",")):
                continue
            src = (SB / path).read_text()
            if src.count(old) != 1:
                sys.exit("mutation '%s': %d matches" % (name, src.count(old)))
            (sb / path).write_text(src.replace(old, new))
            r = run(sb)
            (sb / path).write_text(src)
            last = (r.stdout.strip().splitlines() or ["(build failed)"])[-1]
            caught = r.returncode != 0 and "checks," in last and ", 0 failed" not in last    # one that does not build is no catch
            missed, ran = missed + (not caught), ran + 1
            print("%s  %s  (%s)" % ("caught" if caught else "MISSED", name, last), flush=True)
    print("%d mutations, %d missed" % (ran, missed))
    sys.exit(1 if missed else 0)


if __name__ == "__main__":
    main()
