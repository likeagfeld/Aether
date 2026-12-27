#!/usr/bin/env python3
"""prove_pages.py: each mutation of a game disc's pages must make pages.sh fail. PROVE_ONLY: names."""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SB = HERE.parent.parent
PANEL, SCREEN = "panel/panel.c", "aether/screen.c"

MUTANTS = [
    ("a guest's leave question hidden by the count", PANEL, "#define leaving(p) ((p)->ldl == PANEL_LDL_LEAVE)", "#define leaving(p) 0"),
    ("four actions in a box for three", SCREEN, "320 - x, y + 22 + 16 * r->n_opt, f, edge);", "320 - x, y + 16 + 16 * r->n_opt, f, edge);"),
    ("the late players' question in the 8x8 list", PANEL, "(lite_room(p) || lite_stuck(p))", "lite_room(p)"),
    ("the count's names run on", SCREEN, "        s_clip = 200;\n        tx(F_SMALL, r->count[0],", "        tx(F_SMALL, r->count[0],"),
    ("the count's second line runs on", SCREEN, "        s_clip = 200;\n        tx(F_SMALL, r->count[1],", "        tx(F_SMALL, r->count[1],"),
    ("a long ping runs into its bars", SCREEN, "    int n = !known(ms) || ms < 100 ? 2 : ms < 1000 ? 3 : 4;", "    int n = 2 + 0 * known(ms);"),
    ("a four digit ping runs into its bars", SCREEN, "ms < 1000 ? 3 : 4;", "3;"),
    ("the list room's ping runs into its bars", SCREEN, "xb = x1 - ping_w(ms) + 2, yb = y + 7;", "xb = x1 - 24 + 2, yb = y + 7;"),
    ("the list room's text runs into the bars", SCREEN, "tx = right - ping_w(row->ping) - 4;", "tx = right - 24 - 4;"),
    ("the chips reach ROOM", SCREEN, "#define CHIP_PAD 11 ", "#define CHIP_PAD 12 "),
    ("a six-letter name loses a letter", SCREEN, "(near ? (conn_text(c->conn) ? 3 : 5) : 8) -", "8 -"),
    ("... by the column's width", SCREEN, "(two_columns(r) ? 2 : 0);", "0;"),
    ("... by the seat's width", SCREEN, "(cols == 2 ? 3 : 4)", "4"),
    ("... by its left edge", SCREEN, "    x0 += 4 - two;", "    x0 += 4 + 0 * two;"),
    ("a seat's name runs under the dot", SCREEN, "    s_clip = x1 - x0 - w - (near ? (conn_text(c->conn) ? 3 : 5) : 8)", "    s_clip = x1 - x0 - 2"),
    ("a dot under the bars", SCREEN, "rect(x1 - w - 5 + near, mid - 2, x1 - w - 2 + near, mid + 1,", "rect(x1 - w + 2, mid - 2, x1 - w + 5, mid + 1,"),
    ("the limit row on the delay's", SCREEN, '"PING LIMIT", ms, 87);', '"PING LIMIT", ms, 80);'),
    ("the limit has no number", SCREEN, "if (r->ping_max) { number(ms, r->ping_max);", "if (0) { number(ms, r->ping_max);"),
    ("a count cut to one digit", PANEL, '"Wait, or start anyway?"', '"Wait, or start without them?"'),
    ("a guest's count cut", PANEL, '"Some players didn\'t load"', '"Some players did not load"'),
    ("the news loses its end", SCREEN, 'const char* end = strstr(s, " needs ");', "const char* end = 0;"),
    ("the seconds are lost", SCREEN, "end = strrchr(s, '(');", "end = 0;"),
    ("the lobby's news loses its end", SCREEN, "    end_line(l->status, 308, 45, 170, 1, C_DIM);", "    s_al = 1; s_clip = 170; tx(F_SMALL, l->status, 308, 45, C_DIM, bgat(40));"),
    ("the news runs on", SCREEN, "    s_al = right;\n    s_clip = w;\n", "    s_al = right;\n"),
    ("the retry's button cut", SCREEN, "if (b && text_w(F_BODY, status) > iw) {", "if (0 && b) {"),
    ("whose room we leave is cut", PANEL, 'ps(&s, "You leave ");', 'ps(&s, "You\'ll leave ");'),
    ("a swap's end cut", PANEL, '" (swap ")', '" (swap with ")'),
    ("the pad line hides the mark", SCREEN, "    if (s_note) { top -= 4; bot += 2; } ", ""),
    ("no pad line on the cards", SCREEN, "    if (s_note) { txt[n] = s_note; kind[n++] = L_NOTE; }\n", ""),
    ("no pad line in the room", SCREEN, "    if (s_note && rows < 4) {", "    if (0 && rows < 4) {"),
    ("no pad line under a question", SCREEN, "        page_note(190);\n", ""),
    ("no pad line in the windows", SCREEN, "    list_note(card_at(s_box.y + s_box.h / 2));\n", ""),
    ("no pad line in the list room", SCREEN, "    list_note(fill);\n", ""),
    ("the pad line over a list's last row", PANEL, "return PANEL_LIST_ROWS - p->pad_line;", "return PANEL_LIST_ROWS - 0 * p->pad_line;"),
    ("the pad line over the keys", SCREEN, "up = s_note ? 6 : 0; ", "up = 0; "),
    ("the pad line over the More row", SCREEN, "        int base = s_note ? 183 : 188; ", "        int base = 188; "),
    ("the pad line over the More bar", SCREEN, "box(12, s_note ? 172 : 175, 308, s_note ? 185 : 194,", "box(12, 175, 308, 194,"),
    ("a player's connection covers the name", "aether/screen.c", "- (!two && conn_w(c->conn) ? conn_w(c->conn) + 3 : 0)", ""),
    ("nobody's connection is shown", "aether/screen.c", "    if (!w) return 0;\n    rect(x1 - w + 1", "    return 0;\n    rect(x1 - w + 1"),
    ("the pad line comes with the next page", PANEL, "    p->pad_line = on != 0;\n    p->dirty = 1;", "    p->pad_line = on != 0;"),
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
