# menu/host-tests/prove_fail_menu.py -- each mutation removes one fix line of the Online card and room code; the named
# host test must then fail. Run from anywhere: python3 prove_fail_menu.py [index,index...]. Exit 1 if any is not caught.
import subprocess, sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
M = [
 ("F1 our_room ignores our unanswered LEAVE", "menu/app/onglue.c", "        if (s->handle) { g->rhandle = 0; g->rgame = 0; return; }   /* the room the helper still has us in is not ours */\n", "", "test_onnet"),
 ("F1 no LEAVE sent again", "menu/app/onglue.c", "        leave_again(g, frame);\n    sbc_nowait = true;", "        (void)0;\n    sbc_nowait = true;", "test_onnet"),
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
 ("R1 the JOIN's answer not kept", "menu/app/onglue.c", "    case OM_LA_JOIN: in = room_do_game(g, SB_RO_JOIN, a.a, a.b ? 1u : 0u, a.a, room_game(g, a.a)) >= 0; break;", "    case OM_LA_JOIN: room_do_game(g, SB_RO_JOIN, a.a, a.b ? 1u : 0u, a.a, room_game(g, a.a)); break;", "test_onnet"),
 ("R1 the CREATE's answer not kept", "menu/app/onglue.c", "        if ((in = h >= 0) != 0) {", "        if (h >= 0) {", "test_onnet"),
 ("R4 a taken room does not end the 10 s", "menu/app/onglue.c", "    if (in > 0) g->left = 0;", "    if (in > 0 && g->left == OM_GLUE_LEFT_DUE) { g->left = 1; g->left_at = frame; }", "test_onnet"),
 ("R4 Ask to join's answer not kept", "menu/app/onglue.c", "            in = room_do_game(g, SB_RO_JOIN, g->rooms.room[i].handle, 0, g->rooms.room[i].handle,\n                              g->rooms.room[i].game) >= 0;", "            room_do_game(g, SB_RO_JOIN, g->rooms.room[i].handle, 0, g->rooms.room[i].handle, g->rooms.room[i].game);", "test_onnet"),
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
 ("G1 onnet.c gives the glue no call to send a stamp with", "menu/app/onnet.c", "#define DISC_SEND sbc_room_do_disc", "#define DISC_SEND 0", "test_hang1"),
 ("G1 the capability not looked at", "menu/app/onglue.c", "g->disc_do && (sbc_helper_caps & SB_CAP_DISC_REPORT);", "g->disc_do;", "test_onnet"),
 ("G3 a join with no game known sends the six bytes alone", "menu/app/onglue.c", "        om_stamp_trailer(t, OM_DS_ABSENT, 0, 0);\n        return g->disc_do(op, a, b, t);\n", "        return sbc_room_do(op, a, b);\n", "test_onnet"),
 ("G3 the not-known trailer names the game", "menu/app/onglue.c", "om_stamp_trailer(t, OM_DS_ABSENT, 0, 0);", "om_stamp_trailer(t, OM_DS_ABSENT, game, 0);", "test_onnet"),
 ("G3 the not-known trailer says the card did not answer", "menu/app/onglue.c", "om_stamp_trailer(t, OM_DS_ABSENT, 0, 0);", "om_stamp_trailer(t, OM_DS_SILENT, 0, 0);", "test_onnet"),
 ("G3 a not-known join noted as the game told", "menu/app/onglue.c", "        om_stamp_trailer(t, OM_DS_ABSENT, 0, 0);\n", "        om_stamp_trailer(t, OM_DS_ABSENT, 0, 0);\n        g->dk_h = handle; g->dk_told = game;\n", "test_onnet"),
 ("G3 a declined invite carries a trailer", "menu/app/onglue.c", ": sbc_room_do(SB_RO_ANSWER, g->inv_handle, 0);", ": room_do_game(g, SB_RO_ANSWER, g->inv_handle, 0, g->inv_handle, 0);", "test_onnet"),
 ("G4 a silent card is never asked again", "menu/app/onglue.c", "        if (!room || g->dk_ts != OM_DS_SILENT) return;\n", "        return;\n", "test_onnet"),
 ("G4 the status told at a join not kept", "menu/app/onglue.c", "g->dk_told = game; g->dk_ts = g->dk_st; }", "g->dk_told = game; }", "test_onnet"),
 ("G4 the status told by op 22 not kept", "menu/app/onglue.c", "    g->dk_ts = room ? g->dk_st : 0;\n", "    g->dk_ts = 0;\n", "test_onnet"),
 ("G4 a card still silent told again at every POLL", "menu/app/onglue.c", " || g->dk_st == OM_DS_SILENT) return;", ") return;", "test_onnet"),
 ("G4 any answer asked again, not only a silent card", "menu/app/onglue.c", "        if (!room || g->dk_ts != OM_DS_SILENT) return;\n", "        if (!room) return;\n", "test_onnet"),
 ("G4 the card asked again as a press", "menu/app/onglue.c", "        if (!disc_of(g, g->rgame, 0, t) || g->dk_st", "        if (!disc_of(g, g->rgame, 1, t) || g->dk_st", "test_onnet"),
 ("G5 refusal 28 has no words of its own (onui)", "menu/src/onui.c", " : c == 28 ? OM_ONUI_DISC :", " :", "test_onui"),
 ("G5 refusal 28 has no words of its own (the link)", "menu/src/onui.c", " : c == 28 ? OM_ONUI_DISC :", " :", "test_onnet"),
 ("G5 another number takes 28's words", "menu/src/onui.c", " : c == 28 ? OM_ONUI_DISC :", " : c >= 24 ? OM_ONUI_DISC :", "test_onui"),
 ("G5 another wording", "menu/src/onui.h", "\"This room needs matching discs\"", "\"This room needs the same discs\"", "test_onui"),
 ("G5 a wording too wide for the dialog", "menu/src/onui.h", "\"This room needs matching discs\"", "\"This room needs matching discs for every seat in it\"", "test_ongeom"),
 ('M12 the question opens on Remove', 'menu/src/onui.c', ' ||\n                                                dl == OM_DL_REMOVE; }', '; }', 'test_onui'),
 ('M12 a guest is asked', 'menu/src/onui.c', 'u->dl != OM_DL_NONE || !u->is_host || !u->sess.in_room) return;', 'u->dl != OM_DL_NONE || !u->sess.in_room) return;', 'test_onui'),
 ('M12 the question replaces an open box', 'menu/src/onui.c', 'if (u->sc != OM_SC_CHANGE_GAME || u->dl != OM_DL_NONE || !u->is_host', 'if (u->sc != OM_SC_CHANGE_GAME || !u->is_host', 'test_onui'),
 ('M12 asked with no game to name', 'menu/src/onui.c', 'strlen(who) > OM_NAME_MAX || !game) return;', 'strlen(who) > OM_NAME_MAX) return;', 'test_onui'),
 ('M12 Remove asks the link for nothing', 'menu/src/onui.c', '        request(u, OM_LA_SETGAME, 1, u->rm_game);\n', '', 'test_onui'),
 ('M12 the game asked for again after a refused KICK', 'menu/app/onglue.c', '            if (sbc_room_do(SB_RO_KICK, g->ridx[m], 0) < 0) break;\n', '            (void)sbc_room_do(SB_RO_KICK, g->ridx[m], 0);\n', 'test_onnet'),
 ('D1 the answered refusal said after the removal went through', 'menu/app/onglue.c', '            sbc_error = 0;                                 /* that refusal is answered: only what follows is said */\n', '', 'test_onnet'),
 ('M12 no game asked for after the removal', 'menu/app/onglue.c', '            room_do_game(g, SB_RO_GAME, 0, a.b, g->rhandle, a.b);\n            break;', '            break;', 'test_onnet'),
 ("D1 a player removed whatever the game's refusal was", 'menu/app/onglue.c', ' >= 0 || sbc_error != SB_E_NOT_IN_GAME) break;', ' >= 0) break;', 'test_onnet'),
 ('D1 the one other member removed whoever it is', 'menu/app/onglue.c', ' || strcmp(u->room.m[m].name, u->rm) || g->ridx[m] == 0xFFu) break;', ' || g->ridx[m] == 0xFFu) break;', 'test_onnet'),
 ('D1 the named player removed from a room of three', 'menu/app/onglue.c', '            m = sole_other(u);\n            if (m < 0 || m >= OM_ROOM_SLOTS', '            m = om_room_find(&u->room, u->rm);\n            if (m < 0 || m >= OM_ROOM_SLOTS', 'test_onnet'),
 ('D1 asked about a member the flags were not read with', 'menu/app/onglue.c', ' || strcmp(u->room.m[m].name, g->lwho)) return 0;', ') return 0;', 'test_onnet'),
 ('M12 Remove with no game sends one', 'menu/app/onglue.c', '            if (!a.b) break;\n', '', 'test_onnet'),
 ('M12 asked about one of two others', 'menu/app/onglue.c', '        if (m >= 0) return -1;                             /* two others: one of them, or both */\n', '        if (m >= 0) continue;\n', 'test_onnet'),
 ('M12 asked although someone else has the game', 'menu/app/onglue.c', 'k >= g->nnot || ((g->nthr >> k) & 1u)) return 0;', 'k >= g->nnot) return 0;', 'test_onnet'),
 ('M12 the invited counted as in the room', 'menu/app/onglue.c', ' || u->room.m[i].role == OM_RM_INVITED) continue;\n        if (m >= 0) return -1;', ') continue;\n        if (m >= 0) return -1;', 'test_onnet'),
 ('M12 a guest told who to remove', 'menu/app/onglue.c', 'if (!u->is_host || k < 0 || k >= g->nnot', 'if (k < 0 || k >= g->nnot', 'test_onnet'),
 ("M12 Change game's A never asks", 'menu/app/onnet.c', '    const char *who = om_glue_lacker(&s_g, &s_u, k);\n', '    const char *who = 0;\n', 'test_onnet'),
 ("M12 the question's title never read", 'menu/app/onnet.c', '{ s_rt_pick = s_g.nid[k]; s_rt_miss = 1; }', '{ }', 'test_onnet'),
 ("M12 the question's title not given to the draw", 'menu/app/onnet.c', 's_l.pick = s_u.dl == OM_DL_REMOVE ? title_of(s_u.rm_game, 0) : 0;', 's_l.pick = 0;', 'test_onnet'),
 ('M12 the question without the name', 'menu/views/ondraw.c', 'cat(cat(cat(t, OM_ONUI_REMOVE_1), u->rm), OM_ONUI_REMOVE_2);', 'cat(cat(t, OM_ONUI_REMOVE_1), OM_ONUI_REMOVE_2);', 'test_ongeom'),
 ('M12 the title before the name', 'menu/views/ondraw.c', 'catn(cat(cat(t2, u->rm), OM_ONUI_LACKS), l->pick && *l->pick ? l->pick : OM_ONUI_LACKS_IT, TITLE_SHOWN);', 'cat(cat(catn(t2, l->pick && *l->pick ? l->pick : OM_ONUI_LACKS_IT, TITLE_SHOWN), OM_ONUI_LACKS), u->rm);', 'test_ongeom'),
 ("M21 the helper's 12 places shown as the game's seats", 'menu/app/onnet.c', 'r->seats = sbc_helper_caps & OM_GLUE_CAP_SEATS ? e->seats : 0;', 'r->seats = e->seats;', 'test_onnet'),
 ('a card without music is shown as an error', 'menu/src/sndfmt.c', '    if (what || (rc != -104 && rc != -105)) {', '    if (1) {', 'test_sndfmt'),
 ('a card with no music folder is shown as an error', 'menu/src/sndfmt.c', '(rc != -104 && rc != -105)', '(rc != -104)', 'test_sndfmt'),
 ('M21 seats not known reads as a full room', 'menu/views/ondraw.c', '        else if (!rm->seats) sub[0] = OM_ONUI_PLAY_ANY;', '        else if (0) sub[0] = OM_ONUI_PLAY_ANY;', 'test_ongeom'),
 ("a poll holds the screen until its answer is in", "menu/app/onglue.c", "    sbc_nowait = true; ", "    sbc_nowait = false;", "test_onnet"),
 ("a silent helper's next poll waits half a second more", "menu/app/onglue.c", "sbc_error == SB_E_NO_ANSWER ? 1u : 30u", "30u", "test_onnet"),
 ("an answer in pieces is not read on", "online/sbc.c", "if (before(sbc_sent + g_fps)) { s_pend_out = true; return", "if (before(sbc_sent + g_fps)) { return", "test_onnet"),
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
