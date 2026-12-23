# menu/host-tests/prove_fail_menu.py -- each mutation removes one fix line of the Online card and room code; the named
# host test must then fail. Run from anywhere: python3 prove_fail_menu.py [index,index...]. Exit 1 if any is not caught.
import subprocess, sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
M = [
 ("F1 our_room ignores our unanswered LEAVE", "menu/app/onglue.c", "        if (s->handle) { g->rhandle = 0; g->rgame = 0; return; }   /* the room the helper still has us in is not ours */\n", "", "test_onnet"),
 ("F1 no LEAVE sent again", "menu/app/onglue.c", "        leave_again(g, frame);\n    r = sbc_poll_menu(", "        (void)0;\n    r = sbc_poll_menu(", "test_onnet"),
 ("F1 a lost call forgets the unanswered LEAVE", "menu/app/onglue.c", "    if (g->left != OM_GLUE_LEFT_DUE) g->left = 0;", "    g->left = 0;", "test_onnet"),
 ("F1 the LEAVE tried between a POLL's own tries", "menu/app/onglue.c", "g->left == OM_GLUE_LEFT_DUE && !g->due && !g->misses && frame != g->left_at", "g->left == OM_GLUE_LEFT_DUE && !g->misses && frame != g->left_at", "test_onnet"),
 ("F1 a fourth try in the Leave's own frame", "menu/app/onglue.c", "g->left == OM_GLUE_LEFT_DUE && !g->due && !g->misses && frame != g->left_at", "g->left == OM_GLUE_LEFT_DUE && !g->due && !g->misses", "test_onnet"),
 ("F1 an unanswered LEAVE counted as left", "menu/app/onglue.c", "g->left = sbc_room_do(SB_RO_LEAVE, 0, 0) < 0 && sbc_error >= SB_E_NO_ANSWER ? OM_GLUE_LEFT_DUE : 1;", "sbc_room_do(SB_RO_LEAVE, 0, 0); g->left = 1;", "test_onnet"),
 ("F1 a new room asked for sends no LEAVE first", "menu/app/onglue.c", "(a.kind == OM_LA_ANSWER && a.b)))\n        leave_again(g, frame);", "(a.kind == OM_LA_ANSWER && a.b)))\n        (void)0;", "test_onnet"),
 ("F2 a room's LOAD with no room held is dropped", "menu/app/onglue.c", "if (load.why != OM_GLUE_LOAD_ROOM || g->left == OM_GLUE_LEFT_DUE || !room_read(g, u, frame)) return;", "return;", "test_onnet"),
 ("F2 the leaver's LOAD has ROOM read too", "menu/app/onglue.c", "if (load.why != OM_GLUE_LOAD_ROOM || g->left == OM_GLUE_LEFT_DUE || !room_read(g, u, frame)) return;", "if (load.why != OM_GLUE_LOAD_ROOM || !room_read(g, u, frame)) return;", "test_onnet"),
 ("F2 the LOAD's ROOM read skips the first-read step", "menu/app/onglue.c", "            if (g->first) first_read(g, u, 1);\n", "", "test_onnet"),
 ("F3 a starting room is not told to onui (ROOM)", "menu/app/onglue.c", "first_read(g, u, r == 2);", "first_read(g, u, 0);", "test_onnet"),
 ("F3 a starting room is not told to onui (LOAD)", "menu/app/onglue.c", "            if (g->first) first_read(g, u, 1);\n", "            if (g->first) first_read(g, u, 0);\n", "test_onnet"),
 ("F3 a waiting room asks", "menu/app/onglue.c", "room.phase == SB_PH_LOADING || room.phase == SB_PH_WAITING ||", "room.phase == SB_PH_LOADING ||", "test_onnet"),
 ("F3 starting given to a player not in the room", "menu/app/onglue.c", "starting && u->sess.in_room ? OM_RET_STARTING", "starting ? OM_RET_STARTING", "test_onnet"),
 ("F3 onui: starting shows the news dialog as a return does", "menu/src/onui.c", "if (back == OM_RET_BACK && news && *news)", "if (news && *news)", "test_onui"),
 ("F4a the cache marked read whatever happened", "menu/app/onnet.c", "s_cok = s_diag.tmo == t;", "s_cok = 1; (void)t;", "test_hang1"),
 ("F4b the tail recorded after the waits", "menu/lib/satiator/satiator.c", "    if (dir) trace_up(buf, len);\n    rc = exec_cmd(cmd, HIRQ_EHST);\n    if (rc < 0)\n        return rc;\n", "    rc = exec_cmd(cmd, HIRQ_EHST);\n    if (dir) trace_up(buf, len);\n    if (rc < 0)\n        return rc;\n", "test_hang1"),
 ("F4b exec_cmd clears the upload's row", "menu/lib/satiator/satiator.c", "if ((cr[0] >> 8) != c_write_buffer) s_cmdlog.path", "s_cmdlog.path", "test_hang1"),
 ("F4b the tail written to the current row", "menu/lib/satiator/satiator.c", "s_cmdlog.path[(s_cmdlog.at + 1u) & (S_CMDLOG_N - 1u)];", "s_cmdlog.path[s_cmdlog.at];", "test_hang1"),
 ("R1 the LEAVE before a new room unanswered: the old room ours again (a69aa7f)", "menu/app/onglue.c", "(a.kind == OM_LA_ANSWER && a.b)))\n        leave_again(g, frame);", "(a.kind == OM_LA_ANSWER && a.b)) && !leave_again(g, frame))\n        g->left = 1;", "test_onnet"),
 ("R1 a refused new room ends the owed LEAVE", "menu/app/onglue.c", "    if (in > 0) g->left = 0;", "    if (in >= 0) g->left = 0;", "test_onnet"),
 ("R1 a taken new room leaves the LEAVE owed", "menu/app/onglue.c", "    if (in > 0) g->left = 0;", "    if (in > 0 && g->left != OM_GLUE_LEFT_DUE) g->left = 0;", "test_onnet"),
 ("R1 onui left in the room it showed at once", "menu/app/onglue.c", "    if (!in && (!g->rhandle || g->left == OM_GLUE_LEFT_DUE)) emit(u, OM_LE_LEFT, 0, 0);", "", "test_onnet"),
 ("R1 onui taken out only when no LEAVE is owed", "menu/app/onglue.c", "    if (!in && (!g->rhandle || g->left == OM_GLUE_LEFT_DUE)) emit(u, OM_LE_LEFT, 0, 0);", "    if (!in && !g->rhandle) emit(u, OM_LE_LEFT, 0, 0);", "test_onnet"),
 ("R1 an unanswered room request not said, not read", "menu/app/onglue.c", "(sbc_error < SB_E_NO_ANSWER || !in)) {", "(sbc_error < SB_E_NO_ANSWER)) {", "test_onnet"),
 ("R1 the JOIN's answer not kept", "menu/app/onglue.c", "    case OM_LA_JOIN: in = sbc_room_do(SB_RO_JOIN, a.a, a.b ? 1u : 0u) >= 0; break;", "    case OM_LA_JOIN: sbc_room_do(SB_RO_JOIN, a.a, a.b ? 1u : 0u); break;", "test_onnet"),
 ("R1 the CREATE's answer not kept", "menu/app/onglue.c", "        if ((in = sbc_room_do(SB_RO_CREATE, a.a, 0) >= 0) != 0) {", "        if (sbc_room_do(SB_RO_CREATE, a.a, 0) >= 0) {", "test_onnet"),
 ("R4 a taken room does not end the 10 s", "menu/app/onglue.c", "    if (in > 0) g->left = 0;", "    if (in > 0 && g->left == OM_GLUE_LEFT_DUE) { g->left = 1; g->left_at = frame; }", "test_onnet"),
 ("R4 Ask to join's answer not kept", "menu/app/onglue.c", "        if (i < g->rooms.n) in = sbc_room_do(SB_RO_JOIN, g->rooms.room[i].handle, 0) >= 0;", "        if (i < g->rooms.n) sbc_room_do(SB_RO_JOIN, g->rooms.room[i].handle, 0);", "test_onnet"),
 ("R4 an answered INVITE does not end the 10 s", "menu/app/onglue.c", "        if (rc >= 0 && g->left != OM_GLUE_LEFT_DUE) g->left = 0;   /* (from no room: the helper makes ours for it) */\n", "", "test_onnet"),
 ("R4 an accepted invite's answer not kept", "menu/app/onglue.c", "        if (a.b) in = rc >= 0;", "        (void)rc;", "test_onnet"),
 ("R3 the owed LEAVE tried on a dead line", "menu/app/onglue.c", "!g->due && !g->misses && frame != g->left_at", "!g->due && frame != g->left_at", "test_onnet"),
 ("R3 the old call's misses kept for the new call", "menu/app/onglue.c", "g->tries = g->no_reattach = g->misses = 0;", "g->tries = g->no_reattach = 0;", "test_onnet"),
 ("R1 an unanswered decline said as a room not got", "menu/app/onglue.c", "        if (a.b) in = rc >= 0;", "        in = rc >= 0;", "test_onnet"),
 ("R2 the cache read on every quiet frame", "menu/app/onnet.c", "    if (!s_cok && !idx_hold()) cache_read();", "    if (!s_cok) cache_read();", "test_hang1"),
 ("R2 a cover looked up while the card is held", "menu/app/onnet.c", "    if (s_cok || idx_hold()) return lib_cached(id);", "    if (s_cok) return lib_cached(id);", "test_hang1"),
 ("R2 the wait counted from before the command", "menu/app/onnet.c", "    s_iwait = s_diag.ok + 1u;", "    s_iwait = s_diag.ok;", "test_hang1"),
 ("R2 no cap on the commands a half-working card leaves unanswered", "menu/app/onnet.c", "return s_itries >= OM_IDX_TRIES || idx_silent()", "return idx_silent()", "test_hang1"),
 ("R2 the unanswered commands not counted", "menu/app/onnet.c", "    if (!s_iplayer && s_itries < OM_IDX_TRIES) s_itries++;\n", "", "test_hang1"),
 ("R2 no gap between the tries", "menu/app/onnet.c", " || (s_iwait && (int32_t)(g_frames - s_inext) < 0);", ";", "test_hang1"),
 ("R2 the gap does not grow", "menu/app/onnet.c", "(s_itries ? s_itries : 1u) * OM_IDX_GAP_S", "1u * OM_IDX_GAP_S", "test_hang1"),
 ("R6 a read asked of a silent card", "menu/app/onnet.c", "    int r;\n    if (idx_silent()) return -1;\n", "    int r;\n", "test_hang1"),
 ("R6 the size asked of a silent card", "menu/app/onnet.c", "    s_isize = 0;\n    if (idx_silent()) return;\n", "    s_isize = 0;\n", "test_hang1"),
 ("R6 an unanswered open not noted", "menu/app/onnet.c", "{ idx_asked(t); return -1; }", "{ return -1; }", "test_hang1"),
 ("R6 an unanswered size not noted", "menu/app/onnet.c", "s_isize = 0;\n    idx_asked(t);", "s_isize = 0;\n    (void)t;", "test_hang1"),
 ("R6 an unanswered read not noted", "menu/app/onnet.c", "? -1 : 0;\n    idx_asked(t);", "? -1 : 0;", "test_hang1"),
 ("R6 the titles read whenever one is missing", "menu/app/onnet.c", "    if (idx_hold()) return;                               /* the card is not answering: asked again once it does */\n", "", "test_hang1"),
 ("R6 titles an unanswered read blanked stay blank", "menu/app/onnet.c", "    if (s_diag.tmo != t) s_nrt = 0;", "    (void)t;", "test_hang1"),
 ("R8 the titles' unanswered read judged by the card's state after it", "menu/app/onnet.c", "    if (s_diag.tmo != t) s_nrt = 0;", "    (void)t;\n    if (idx_silent()) s_nrt = 0;", "test_hang1"),
 ("R2 never read again once a command went unanswered", "menu/app/onnet.c", "return s_itries >= OM_IDX_TRIES || idx_silent()", "return s_itries > 0 || idx_silent()", "test_hang1"),
 ("R6 asking nothing counted as the games read", "menu/app/onnet.c", "    if (idx_silent()) return;                              /* (asking nothing is not an answer) */\n", "", "test_hang1"),
 ("R7 the dialog raised on any screen", "menu/src/onui.c", "    if (u->sc != OM_SC_CHANGE_GAME) return;\n    to(u, OM_SC_ROOM, u->act_seat);", "    to(u, OM_SC_ROOM, u->act_seat);", "test_onui"),
 ("R7 Change game stays open under the dialog", "menu/src/onui.c", "    to(u, OM_SC_ROOM, u->act_seat);\n    dialog(u, OM_DL_CANT_JOIN, OM_ONUI_NO_CARD", "    dialog(u, OM_DL_CANT_JOIN, OM_ONUI_NO_CARD", "test_onui"),
 ("R7 back on the room with no word", "menu/src/onui.c", "    dialog(u, OM_DL_CANT_JOIN, OM_ONUI_NO_CARD, \"\");\n", "", "test_onui"),
 ("R7 another wording", "menu/src/onui.h", "\"The SD card isn't answering\"", "\"The SD card is not answering at the moment\"", "test_ongeom"),
 ("R9 a player's ask held by what the card did before", "menu/app/onnet.c", "static void idx_ask(void) { s_iwait = 0; s_iplayer = 1;", "static void idx_ask(void) { s_iplayer = 1;", "test_hang1"),
 ("R9 a player's unanswered read counted among the three", "menu/app/onnet.c", "    if (!s_iplayer && s_itries < OM_IDX_TRIES) s_itries++;", "    if (s_itries < OM_IDX_TRIES) s_itries++;", "test_hang1"),
 ("R9 a player's answered read does not start the count again", "menu/app/onnet.c", "    if (s_diag.tmo != s_it) return 0;\n    s_itries = 0;\n", "    if (s_diag.tmo != s_it) return 0;\n", "test_hang1"),
 ("R9 an unanswered ask ends as answered", "menu/app/onnet.c", "    if (s_diag.tmo != s_it) return 0;\n", "", "test_hang1"),
 ("R9 no gap after a player's unanswered read", "menu/app/onnet.c", "(s_itries ? s_itries : 1u) * OM_IDX_GAP_S", "s_itries * OM_IDX_GAP_S", "test_hang1"),
 ("R9 the same LOAD a new ask each time", "menu/app/onnet.c", "    return again ? idx_scan(each, ctx) : idx_ask_scan(each, ctx);", "    (void)again; return idx_ask_scan(each, ctx);", "test_hang1"),
 ("R9 the same LOAD never a new ask again", "menu/app/onnet.c", "key == s_once_key && (int32_t)(g_frames - s_once_end) < 0;", "key == s_once_key;", "test_hang1"),
 ("R9 the LOAD's minute counted from its first time", "menu/app/onnet.c", "    s_once_key = key;\n    s_once_end = g_frames + OM_IDX_ONCE_S * g_fps;", "    if (!again) s_once_end = g_frames + OM_IDX_ONCE_S * g_fps;\n    s_once_key = key;", "test_hang1"),
 ("R9 Change game's read held like the unasked ones", "menu/app/onnet.c", "    if (!s_cok) { idx_ask(); cache_read(); idx_ask_end(); }", "    if (!s_cok && !idx_hold()) cache_read();", "test_hang1"),
 ("R9 Change game's read not the player's", "menu/app/onnet.c", "    if (!s_cok) { idx_ask(); cache_read(); idx_ask_end(); }", "    if (!s_cok) cache_read();", "test_hang1"),
 ("R9 Change game reads again a list already read", "menu/app/onnet.c", "    if (!s_cok) { idx_ask(); cache_read(); idx_ask_end(); }", "    { idx_ask(); cache_read(); idx_ask_end(); }", "test_hang1"),
 ("R9 MY_GAMES no free try at the player's connect", "menu/app/onnet.c", "        if (s_mg_free) { s_mg_free = 0; idx_ask(); }", "        s_mg_free = 0;", "test_hang1"),
 ("R9 MY_GAMES a free try at every connect", "menu/app/onnet.c", "        if (s_mg_free) { s_mg_free = 0; idx_ask(); }", "        idx_ask();", "test_hang1"),
 ("R9 the free try kept for the next redial", "menu/app/onnet.c", "        if (s_mg_free) { s_mg_free = 0; idx_ask(); }", "        if (s_mg_free) { idx_ask(); }", "test_hang1"),
]
only = sys.argv[1].split(",") if len(sys.argv) > 1 else None
bad = 0
for i, (name, f, a, b, t) in enumerate(M):
    if only and str(i) not in only: continue
    p = os.path.join(ROOT, f)
    s = open(p, encoding="utf-8", newline="").read()
    if s.count(a) != 1:
        print("MUT %d %s: PATTERN x%d (invalid)" % (i, name, s.count(a)), flush=True); bad += 1; continue
    try:
        open(p, "w", encoding="utf-8", newline="").write(s.replace(a, b))
        mk = subprocess.run(["make", "../../build/host-tests/" + t], cwd=HERE, capture_output=True, text=True)
        if mk.returncode:
            print("MUT %d %s: does not build (%s)" % (i, name, (mk.stdout + mk.stderr).strip().splitlines()[-3:]), flush=True)
            bad += 1; continue
        r = subprocess.run(["../../build/host-tests/" + t], cwd=HERE, capture_output=True, text=True)
        fails = [l for l in r.stdout.splitlines() if l.startswith("FAIL")]
        ok = bool(r.returncode and fails)
        print("MUT %d %s [%s]: %s, %d checks fail%s" % (i, name, t, "caught" if ok else "NOT CAUGHT", len(fails),
                                                         (": " + fails[0][5:90]) if fails else ""), flush=True)
        bad += not ok
    finally:
        open(p, "w", encoding="utf-8", newline="").write(s)
print("MUTDONE not caught or invalid:", bad, flush=True)
sys.exit(1 if bad else 0)
