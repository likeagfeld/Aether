#!/usr/bin/env python3
"""prove_fail.py: each mutation of the lobby disc's code must make lobby/tests/run.sh fail. PROVE_ONLY: names to run."""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SB = HERE.parent.parent
ROWS, PAGES, MAIN, PANEL, SCREEN = "lobby/rows.h", "lobby/pages.h", "lobby/main.c", "panel/panel.c", "aether/screen.c"
PADS, PANEL_H = "lobby/pads.h", "panel/panel.h"

MUTANTS = [
    ("New room sets a game", PANEL, "static int one_game(const panel_t* p) { return p->host->only_game != 0; }", "static int one_game(const panel_t* p) { (void)p; return 1; }"),
    ("Y does nothing", ROWS, "    if (pk & PANEL_Y) {", "    if (0) {"),
    ("Y never ends a game", ROWS, "r.kind = room_playing(p) ? R_END : R_RGAME;", "r.kind = R_RGAME;"),
    ("Start without a game says nothing", ROWS, "if ((pk & PANEL_START) && !p->room.game) {", "if (0) {"),
    ("the start is not shown", ROWS, "    if (starting(p) && !leaving(p)) { start_view(p, v); return; }", ""),
    ("the host cannot cancel a start", ROWS, "if ((pk & PANEL_B) && host) {", "if (0) {"),
    ("no choices again while it waits", ROWS, "prompt(p, PANEL_P_STUCK, 0);", "(void)0;"),
    ("a waiting player is not told to put the disc in", ROWS, "    if (waiting && put_in) {", "    if (waiting && put_in && !host && host) {"),
    ("news hidden by a game", ROWS, "if (room_playing(p) && news_up(p) && !p->lmove)", "if (0)"),
    ("a guest's leave question hidden by the count", PANEL, "#define leaving(p) ((p)->ldl == PANEL_LDL_LEAVE)", "#define leaving(p) 0"),
    ("rooms show the wrong game", ROWS, "e->game ? panel_title(p, e->game) : PANEL_NO_GAME, 0);\n        }", "panel_title(p, BMX), 0);\n        }".replace("BMX", "p->rooms.room[0].game")),
    ("the join choice's lines are lost", ROWS, "        if (selectable(p, i)) opt++;", "        if (selectable(p, i)) opt = -1;"),
    ("why a room is closed is not said", ROWS, "        else if (opt < 0 && (my_room(p)", "        else if (0 && (my_room(p)"),
    ("the cursor's row scrolls away", ROWS, "        if (used <= room || top >= cur) break;", "        if (1) break;"),
    ("tags lost", ROWS, 'set_text(o->tag, sizeof(o->tag), "FREE", 0);', "(void)0;"),
    ("the games are not under More", PANEL, "    if (p->online && p->rooms_on && !lobby_off(p)) games_links(p);", ""),
    ("no question before a warning", ROWS, "p->prompt == PANEL_P_INVITE && my_room(p);", "0;"),
    ("titles stay in capitals", PANEL, "p->host->nice && i < p->games.n; i++)", "p->host->nice && i < 0; i++)"),
    ("the old window for the pages", SCREEN, "    if (s_lpage) { s_lpage = 0; end_lpage(); return; }", ""),
    ("a long row runs on", PAGES, "        s_clip = right - ax;\n        tx(F_BODY, r->a,", "        tx(F_BODY, r->a,"),
    ("a long second line runs on", PAGES, "        s_clip = right - ax;\n        tx(F_SMALL, r->b,", "        tx(F_SMALL, r->b,"),
    ("a dialog's title is cut", PAGES, "face = tw(F_TITLE, v->title, 0) <= 200 ? F_TITLE : F_BODY,", "face = F_TITLE,"),
    ("a dialog's line runs on", PAGES, "        s_clip = 200;\n        tx(F_SMALL, v->line[i], 60,", "        tx(F_SMALL, v->line[i], 60,"),
    ("choices never stack", PAGES, "    column = tot > 200;", "    column = tot > 2000;"),
    ("the join choice's title runs on", PAGES, "    s_clip = 176;\n    tx(F_TITLE, l->dl_title,", "    tx(F_TITLE, l->dl_title,"),
    ("the start's title runs on", PAGES, "    s_clip = 200;\n    tx(F_TITLE, r->game, 60, 80,", "    tx(F_TITLE, r->game, 60, 80,"),
    ("the news loses its end", SCREEN, 'const char* end = strstr(s, " needs ");', "const char* end = 0;"),
    ("the seconds are lost", SCREEN, "end = strrchr(s, '(');", "end = 0;"),
    ("the news runs on", SCREEN, "    s_al = right;\n    s_clip = w;\n", "    s_al = right;\n"),
    ("four actions in a box for three", SCREEN, "320 - x, y + 22 + 16 * r->n_opt, f, edge);     /*", "320 - x, y + 16 + 16 * r->n_opt, f, edge);     /*"),
    ("a long ping runs into its bars", SCREEN, "    int n = !known(ms) || ms < 100 ? 2 : ms < 1000 ? 3 : 4;", "    int n = !known(ms) || ms < 1000 ? 2 : 2;"),
    ("a four digit ping runs into its bars", SCREEN, "ms < 1000 ? 3 : 4;", "3;"),
    ("a seat's dot stays under the bars", SCREEN, "rect(x1 - w - 5 + near, mid - 2, x1 - w - 2 + near, mid + 1,", "rect(x1 - A_PING_W - 5, mid - 2, x1 - A_PING_W - 2, mid + 1,"),
    ("a seat's name runs under the dot", SCREEN, "x1 - x0 - w - (near ?", "x1 - x0 - (near ?"),
    ("a six-letter name loses a letter", SCREEN, "(near ? (conn_text(c->conn) ? 3 : 5) : 8) -", "8 -"),
    ("two columns keep the bars", SCREEN, "    return two_columns(r) && c->taken", "    return 0 && c->taken"),
    ("one column loses its bars", SCREEN, "    return two_columns(r) && c->taken", "    return r->seats > 0 && c->taken"),
    ("a slow number in the wrong colour", SCREEN, "c->ping <= WAY_FAIR ? C_AMB : C_RED, bg", "C_AMB, bg"),
    ("a name moves when its player is Ready", SCREEN, "(near ? (conn_text(c->conn) ? 3 : 5) : 8)", "(c->dot > PANEL_DOT_PLAIN ? 14 : 8)"),
    ("the chips reach ROOM", SCREEN, "#define CHIP_PAD 11 ", "#define CHIP_PAD 12 "),
    ("a place's name runs under the bars", SCREEN, "    s_clip = w - 4 - e - ping_w(m->ping) - 1;", "    s_clip = w - 4 - e - A_PING_W - 1;"),
    ("rows too close", "lobby/page.h", "#define LP_SHORT 16", "#define LP_SHORT 9"),
    ("the title is Aether's menu's", MAIN, '#define TITLE   "AETHER ONLINE"', '#define TITLE   "AETHER"'),
    ("no pings", MAIN, "(SB_CAPS | PANEL_CAPS | SB_CAP_PINGS)", "(SB_CAPS | PANEL_CAPS)"),
    ("it says it loads discs", MAIN, "(SB_CAPS | PANEL_CAPS | SB_CAP_PINGS)", "(SB_CAPS | PANEL_CAPS | SB_CAP_PINGS | SB_CAP_LOADS_DISCS)"),
    ("the row back without a Satiator", MAIN, "    if (!satiator_here()) return;", "    (void)satiator_here();"),
    ("asked every time", MAIN, "    g_sat_asked = true;\n    if (!satiator_here())", "    if (!satiator_here())"),
    ("asked where the helper loads discs", MAIN, " || (sbc_helper_caps & SB_CAP_LAUNCH) || !(SATC_HIRQ", " || !(SATC_HIRQ"),
    ("asked in the lobby", MAIN, "    if (P.screen != PANEL_S_MORE && (P.screen != PANEL_S_LOBBY || P.online)) return;\n", ""),
    ("asked before the page is drawn", MAIN, "g_sat_asked || P.dirty ||", "g_sat_asked ||"),
    ("a long knock", MAIN, "#define KNOCK_FIELDS 30u ", "#define KNOCK_FIELDS 90u "),
    ("a long way back", MAIN, "#define LEAVE_FIELDS 15u ", "#define LEAVE_FIELDS 60u "),
    ("a slow Satiator left out of CD mode", MAIN, "    SATC_HIRQ = (uint16_t)~SATC_MPED;\n", "    if (!here) return false;\n    SATC_HIRQ = (uint16_t)~SATC_MPED;\n"),
    ("the join question counts the room's 12 seats", PANEL, '#ifdef SB_LOBBY_DISC\n        else ps(&s, "  Takes a seat if one is open");', '#ifdef SB_LOBBY_DISC\n        else { ps(&s, "  Takes an open seat - "); pnum(&s, (unsigned)(e->seats - e->taken)); }'),
    ("the rooms' own seats are not asked for", PANEL_H, "#define PANEL_CAPS (SB_CAP_ROOMS | SB_CAP_ROOM_SEATS)", "#define PANEL_CAPS SB_CAP_ROOMS"),
    ("the seats' line has no room", PAGES, "    if (l->dl_seats) y += 11;\n", ""),
    ("the seats over who is in the room", PAGES, "l->dl_seats ? 101 : 90", "90"),
    ("10/10 runs into the bars", SCREEN, 'r->seats > 9 && tw(F_SMALL, t, 0) > 94 ? " " : " \\x7F "', '" \\x7F "'),
    ("a private room's seats as free ones", PANEL, "    else if (shut) ps(&s, priv);", "    else if (0 && shut) ps(&s, priv);"),
    ("nobody named who lacks the game", PANEL, "sbc_error == SB_E_NOT_IN_GAME && lack_text(p, lack, sizeof(lack))", "0 && lack_text(p, lack, sizeof(lack))"),
    ("the seats beside the host's name", ROWS, "    pnum(&s, e->members ? e->members : e->n_idx);", "    pnum(&s, e->seats);"),
    ("a way back only a MiSTer has", PANEL, 'return "To come back: A+B+C+Start";     /*', 'return "To come back: OSD > Reset";     /*'),
    ("called again: the players box", PANEL, "(p->want_kind == R_CALL || p->want_kind == R_EXIT)", "p->want_kind == R_EXIT"),
    ("back from the Satiator's row: the players box", PANEL, "(p->want_kind == R_CALL || p->want_kind == R_EXIT)", "p->want_kind == R_CALL"),
    ("the old page stays while the call ends", MAIN, '    say("Back to the Satiator menu...");\n', ""),
    ("the reset does not wait for the buttons", MAIN, "before(end) && (g_held & PAD_ABCS) == PAD_ABCS;) next_frame();", "before(end) && !g_held;) next_frame();"),
    ("RIGHT goes to More again", PANEL, "    pressed = lobby_columns(p, pressed);", ""),
    ("LEFT forgets the room", ROWS, "        p->left_arg = r->arg;", "        p->left_arg = 0;"),
    ("LEFT is stuck once the room closed", ROWS, "        if (to < 0) to = find_row(p, R_CREATE);", ""),
    ("a poll takes the cursor back", ROWS, "        p->want_kind = p->row[to].kind;", ""),
    ("RIGHT pages in the players box", ROWS, "    return pk & ~(unsigned)(PANEL_LEFT | PANEL_RIGHT);", "    return to >= 0 ? pk & ~(unsigned)(PANEL_LEFT | PANEL_RIGHT) : pk;"),
    ("the combination's first button acts", PADS, "#define HOLD_FIELDS 4u", "#define HOLD_FIELDS 1u"),
    ("the buttons are slow", PADS, "#define HOLD_FIELDS 4u", "#define HOLD_FIELDS 5u"),
    ("a short press waits its time out", PADS, "(g_press[i].button & up) || ", ""),
    ("the combination is four presses", PADS, "if (!g_press[i].go) press_take(i);", "(void)0;"),
    ("the combination takes a press that was made", PADS, "if (!g_press[i].go) press_take(i);", "if (g_press[i].button & PAD_ABCS) press_take(i);"),
    ("a direction overtakes A", PADS, "    for (int i = 0; i < 8; i++) if (down & once[i]) press_add(once[i], 1);",
     "    for (int i = 0; i < 8; i++) if (down & once[i]) { press_add(once[i], 1); memmove(&g_press[1], &g_press[0], sizeof(g_press[0]) * (size_t)(g_presses - 1)); g_press[0].button = once[i]; g_press[0].go = 1; }"),
    ("a direction waits behind A", PADS, "        if (g_press[i].go || ", "        if ("),
    ("one press of two is lost", PADS, "        ev = panel_input(p, b);", "        while (g_presses && g_press[0].go) { b |= panel_button(g_press[0].button); press_take(0); }\n        ev = panel_input(p, b);"),
    ("a held direction moves on before A acts", PADS, "else if (!any && ", "else if ((any || 1) && "),
    ("no repeat", PADS, "    return again ? panel_input(p, again) : ev;", "    (void)again; return ev;"),
    ("a card's presses act on the page after it", PADS, "static void pad_forget(void) { g_presses = 0; }", "static void pad_forget(void) {}"),
    ("a held direction runs on in a question", PADS, " && !(g_dir_wait & k_dirs[i])", ""),
    ("a direction pressed for a question waits too", PADS, "(uint16_t)(g_held & ~presses_waiting())", "g_held"),
    ("a direction down as a question came by itself moves it", PADS, "if (g_press[i].button & old) press_take(i);", "(void)old;"),
    ("a direction never counts again", "dirhold.h", "g_dir_wait &= now;", "(void)now;"),
    ("any drive is a Satiator", MAIN, " && (SATC_CR(2) & 0xFF) == 2;", ";"),
]


def run(sb):
    env = dict(os.environ, SB=str(sb), OUT=str(sb / "out"), NO_SWITCH="1")
    return subprocess.run(["sh", str(HERE / "run.sh")], env=env, capture_output=True, text=True, errors="replace")


def main():
    only, missed, ran = os.environ.get("PROVE_ONLY"), 0, 0
    with tempfile.TemporaryDirectory() as d:
        sb = Path(d) / "sb"
        shutil.copytree(SB, sb, ignore=shutil.ignore_patterns("build"))
        r = run(sb)
        if r.returncode:
            sys.exit("the unmutated lobby fails:\n" + r.stdout + r.stderr)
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
            print("%s  %s  (%s)" % ("caught" if caught else "MISSED", name, last))
    print("%d mutations, %d missed" % (ran, missed))
    sys.exit(1 if missed else 0)


if __name__ == "__main__":
    main()
