/* menu/host-tests/test_onload.c -- Aether Online's link: the helper's LOAD, a launch, and a call lost meanwhile.
 * BSD-3-Clause. */
#include "fake_onnet.h"

/* a switchboard disc launched from the library while online (ONLINE.IDX knows its id): no "Disconnect to play this?",
 * LOADING with its id and the call left up for the helper's --keep-line; a classic disc (no id) still asks */
static void library_launch(void)
{
    uint32_t game = 0;
    reset("WARY");
    go_online();
    CHECK_INT(om_glue_launch_kind(&g, OM_LK_NORMAL, 0), OM_LK_NORMAL);   /* classic: the question */
    CHECK_INT(om_onui_launch(&u, OM_LK_NORMAL), 0); CHECK_INT(u.dl, OM_DL_DISCONNECT_TO_PLAY);
    u.dl = OM_DL_NONE;
    CHECK_INT(om_glue_launch_kind(&g, OM_LK_NORMAL, 0xCAFEF00Du), OM_LK_ROOM);
    CHECK_INT(om_onui_launch(&u, OM_LK_ROOM), 1); CHECK_INT(u.dl, OM_DL_NONE);
    CHECK_INT(om_glue_prelaunch(&g, &game), 1);
    CHECK_INT(game, 0xCAFEF00Du); CHECK_INT(loading_game(), 0xCAFEF00Du); CHECK_INT(s_loading[4], 0);
    CHECK_INT(s_loadings_at_handover, 1); CHECK_INT(s_hangups, 0); CHECK_INT(s_byes, 0);
    reset("WARY");                                                 /* offline: nothing to keep */
    CHECK_INT(om_glue_launch_kind(&g, OM_LK_NORMAL, 0xCAFEF00Du), OM_LK_NORMAL);
    CHECK_INT(g.load.game, 0);
}
/* the same while the helper has us in a room (joined on its web page: the menu's own screens leave it first): off to
 * another game is out of the room, told before LOADING; the room's own game keeps the seat */
static void library_launch_in_a_room(void)
{
    static const struct { uint32_t id; int leaves; } k[] = { { 0xCAFEF00Du, 1 }, { 0xAABBCCDDu, 0 }, { 0, 0 } };
    unsigned i;
    for (i = 0; i < sizeof k / sizeof k[0]; i++) {
        int n;
        reset("WARY");
        go_online();
        s_in_room = 1; s_room_gen++;
        frames(120);
        CHECK_INT(g.room_handle, 5);
        g.room_game = 0xAABBCCDDu;
        n = s_dos;
        CHECK_INT(om_glue_launch_kind(&g, OM_LK_NORMAL, k[i].id), k[i].id ? OM_LK_ROOM : OM_LK_NORMAL);
        CHECK_INT(s_dos - n, k[i].leaves);                         /* a classic disc asks first: its Disconnect leaves */
        if (k[i].leaves) CHECK_INT(s_do[n][0], SB_RO_LEAVE);
        CHECK_INT(s_loadings, 0);
    }
    reset("WARY");                                                 /* the room's start: the helper's LOAD, no leave */
    go_online();
    s_in_room = 1; s_room_gen++;
    s_load = 1;
    frames(120);
    CHECK_INT(om_glue_launch_kind(&g, OM_LK_ROOM, 0xCAFEF00Du), OM_LK_ROOM);
    CHECK_INT(s_dos, 0);
    /* a Leave that got no answer holds no room, and the helper still has us in it: the launch sends the LEAVE too
     * (any game, the left room's own as well) */
    for (i = 0; i < 2; i++) {
        in_rudgers_room();
        g.room_game = 0xAABBCCDDu;
        s_drop_do = 3;
        press_leave();
        CHECK_INT(s_dos, 0); CHECK_INT(s_in_room, 1);
        CHECK_INT(om_glue_launch_kind(&g, OM_LK_NORMAL, k[i].id), OM_LK_ROOM);
        CHECK_INT(s_dos, 1); CHECK_INT(s_do[0][0], SB_RO_LEAVE); CHECK_INT(s_in_room, 0);
    }
    in_rudgers_room();                                             /* answered: none at the launch */
    press_leave();
    CHECK_INT(s_dos, 1);
    CHECK_INT(om_glue_launch_kind(&g, OM_LK_NORMAL, 0xCAFEF00Du), OM_LK_ROOM);
    CHECK_INT(s_dos, 1);
}

/* the menu's way out while online: a helper with CAP_KEEP_LINE gets BYE 2, no ATH0, the call left up; the next boot
 * finds it (DCD) and re-attaches with no dial. An older helper: nothing sent, as before */
static void keep_on_exit(void)
{
    reset("WARY");
    s_caps |= SB_CAP_KEEP_LINE;
    go_online();
    CHECK_INT(om_glue_exit(&g), 1);
    CHECK_INT(s_byes, 1); CHECK_INT(s_bye_reason, SB_BYE_KEEP); CHECK_INT(s_hangups, 0); CHECK_INT(s_handovers, 1);
    CHECK_INT(g.stage, OM_GS_OFF);
    CHECK_INT(om_glue_exit(&g), 0); CHECK_INT(s_byes, 1);          /* once */
    s_held = 1;                                                    /* the next boot: ONLINE.INI ret=1, DCD up */
    s_hello_any = s_a5 = 0;
    om_glue_init(&g);
    om_onui_init(&u, "WARY");
    om_glue_back(&g, &u, g_frames);
    go_online();
    frames((int)(g_fps * OM_GLUE_BACK_HOLD_S) + 120);
    CHECK_INT(g.stage, OM_GS_ONLINE); CHECK_INT(s_dials, 1); CHECK_INT(s_hangups, 0);   /* the one dial is the first boot's */
    CHECK(s_a5 >= 8);
    reset("WARY");
    go_online();
    CHECK_INT(om_glue_exit(&g), 0);
    CHECK_INT(s_byes, 0); CHECK_INT(s_handovers, 0); CHECK_INT(g.stage, OM_GS_ONLINE);
}

/* the helper's LOAD outside a room: ours (why 1, `sbhelper.py ctl load`) is taken with no count; a room's (why 2,
 * resent until the helper has our LEAVE) is not */
static void pick_lobby_outside_room(void)
{   /* the helper's own LOAD of SB_PICK_LOBBY (its lobby disc) outside a room is never ours to mount: no load kept,
     * nothing launched; our own pick of a game right after is taken as before */
    reset("WARY");
    go_online();
    s_load = 1; s_load_why = OM_GLUE_LOAD_OWN; s_load_game = SB_PICK_LOBBY;
    frames(120);
    CHECK_INT(g.load.game, 0); CHECK_INT(g.load_outside, 0); CHECK_INT(u.sess.in_room, 0);
    s_load = 1; s_load_game = 0x12345678u;
    frames(120);
    CHECK_INT(g.load.game, 0x12345678u); CHECK_INT(g.load_outside, 1);
}

static void load_outside_room(void)
{
    uint32_t game = 0;
    reset("WARY");
    go_online();
    s_load = 1; s_load_why = 2;
    frames(120);
    CHECK_INT(g.load.game, 0); CHECK_INT(g.load_outside, 0);
    s_load = 1; s_load_why = 1;
    frames(120);
    CHECK_INT(g.load.game, 0x12345678u); CHECK_INT(g.load_outside, 1); CHECK_INT(u.count, 0); CHECK_INT(g.counting, 0);
    CHECK_INT(u.sess.in_room, 0);
    CHECK_INT(om_glue_prelaunch(&g, &game), 1);
    CHECK_INT(game, 0x12345678u); CHECK_INT(loading_game(), 0x12345678u); CHECK_INT(s_hangups, 0);
    CHECK_INT(g.load_outside, 0);
    /* just out of a room: even an unasked why-1 LOAD is the left room's for OM_GLUE_LEFT_S, then ours again */
    reset("WARY");
    go_online();
    s_in_room = 1; s_room_gen++;
    frames(120);
    CHECK_INT(u.sess.in_room, 1);
    u.act.kind = OM_LA_LEAVE;
    s_in_room = 0; s_room_gen++;
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_LEAVE);
    s_load = 1; s_load_why = 1;
    frames(120);
    CHECK_INT(g.load.game, 0); CHECK_INT(u.sess.in_room, 0);
    frames((int)(g_fps * OM_GLUE_LEFT_S));
    s_load = 1;
    frames(120);
    CHECK_INT(g.load.game, 0x12345678u); CHECK_INT(g.load_outside, 1);
    /* removed from the room by the helper (no LEAVE of ours): the same */
    reset("WARY");
    go_online();
    s_in_room = 1; s_room_gen++;
    frames(120);
    s_in_room = 0; s_room_gen++;
    frames(120);
    CHECK_INT(u.sess.in_room, 0);
    s_load = 1; s_load_why = 1;
    frames(120);
    CHECK_INT(g.load.game, 0);
}

/* a menu just booted dials back in while its room's game loads: it reads ROOM itself for a LOAD that comes on every
 * POLL; a helper that answers the call's first POLL with STATE has ROOM read at once, also when its answer is lost */
static void redial_while_the_room_loads(void)
{
    int lost;
    reset("WARY");
    s_in_room = 1; s_room_gen++; s_phase = SB_PH_LOADING; s_ready_tail = 1; s_ms = 0;
    s_load = s_load_sticky = 1; s_load_why = 2;
    go_online();
    frames(3600);
    CHECK_INT(s_room_qs, 1); CHECK_INT(u.sess.in_room, 1); CHECK_INT(g.load.game, 0x12345678u);
    for (lost = 0; lost < 3; lost++) {
        reset("WARY");
        s_in_room = 1; s_room_gen++; s_phase = SB_PH_LOADING; s_ms = 0;   /* (reset() clears these and the sticky LOAD) */
        s_load = s_load_sticky = 1; s_load_why = 2;
        s_state_first = 1; s_room_lost = lost;
        go_online();
        frames(120 + 600 * lost);
        CHECK_INT(u.sess.in_room, 1); CHECK_INT(g.load.game, 0x12345678u); CHECK_INT(g.load_outside, 0);
        CHECK_INT(u.count, 0);                                     /* onnet.c's load_check launches it now */
    }
    s_load = s_load_sticky = 0; s_phase = SB_PH_IDLE; s_ready_tail = 0; s_ms = -1;
}

/* the helper restarted while we were in a room, the call dropped and was redialled: the room went with the old call,
 * so our own LOAD right after the reconnect (sent once) is taken, not ignored as an old room's */
static void lost_call_in_room_then_load(void)
{
    int k;
    reset("WARY");
    g.debug = 1;
    go_online();
    s_in_room = 1; s_room_gen++;                                   /* in RUDGER's room */
    frames(120);
    CHECK_INT(u.sess.in_room, 1);
    s_dcd = 0; s_silent = 1;                                       /* the helper restarts: the call drops */
    for (k = 0; k < 600 && g.stage == OM_GS_ONLINE; k++) frames(1);
    CHECK(g.stage != OM_GS_ONLINE);
    s_dcd = 1; s_silent = 0;
    s_in_room = 0; s_room_gen++;                                   /* the new helper: no room */
    for (k = 0; k < 600 && g.stage != OM_GS_ONLINE; k++) frames(1);
    CHECK_INT(g.stage, OM_GS_ONLINE);
    frames(120);                                                   /* its first ROOM read */
    CHECK_INT(u.sess.in_room, 0);
    CHECK_INT(g.left, 0);
    s_load = 1; s_load_why = 1;                                    /* ctl load: sent once */
    frames(120);
    CHECK_INT(g.load.game, 0x12345678u); CHECK_INT(g.load_outside, 1);
}

/* the helper restarted but the call stayed up, and the new helper has no room for us: the room went with the old
 * call, so a clean start, no "no longer in the room" dialog, and the next LOAD is taken */
static void helper_restart_call_kept_room_gone(void)
{
    int k;
    reset("WARY");
    g.debug = 1;
    go_online();
    s_in_room = 1; s_room_gen++;
    frames(120);
    CHECK_INT(u.sess.in_room, 1);
    u.sc = OM_SC_ROOM; u.sel = 0;                                  /* on its screen */
    s_silent = 1;                                                  /* the helper restarts; the line stays up */
    for (k = 0; k < 2000 && g.stage == OM_GS_ONLINE; k++) frames(1);
    CHECK(g.stage != OM_GS_ONLINE);
    s_silent = 0;
    s_in_room = 0; s_room_gen++;                                   /* the new helper: our room is not ours */
    for (k = 0; k < 2000 && g.stage != OM_GS_ONLINE; k++) frames(1);
    CHECK_INT(g.stage, OM_GS_ONLINE);
    frames(120);
    CHECK_INT(u.sess.in_room, 0);
    CHECK(u.dl != OM_DL_CANT_JOIN);
    CHECK_INT(u.sc, OM_SC_LOBBY);                                  /* not left on a room screen with no room */
    CHECK_INT(g.left, 0);
    s_load = 1; s_load_why = 1;
    frames(120);
    CHECK_INT(g.load.game, 0x12345678u); CHECK_INT(g.load_outside, 1);
}

/* never lose a room the helper still holds for us: a lost call, a redial, and the same room comes back in
 * the first ROOM read -- asked "Rejoin?" as any redial in a held room (back_to_room), never "no longer in the room" */
static void lost_call_room_held(void)
{
    int k;
    reset("WARY");
    go_online();
    s_in_room = 1; s_room_gen++;
    frames(120);
    CHECK_INT(u.sess.in_room, 1);
    s_dcd = 0; s_silent = 1;
    for (k = 0; k < 600 && g.stage == OM_GS_ONLINE; k++) frames(1);
    CHECK(g.stage != OM_GS_ONLINE);
    s_dcd = 1; s_silent = 0;
    s_room_gen++;                                                  /* the helper held our seat: same room */
    for (k = 0; k < 2000 && g.stage != OM_GS_ONLINE; k++) frames(1);
    CHECK_INT(g.stage, OM_GS_ONLINE);
    frames(120);
    CHECK_INT(u.sess.in_room, 1); CHECK_INT(u.dl, OM_DL_REJOIN);
    om_onui_press(&u, OM_PK_A);                                    /* Rejoin */
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.dl, OM_DL_NONE);
}

/* --- a LOAD for a room we do not hold ---------------------------------------------------------------------- */
/* The call's first ROOM answer is lost (both tries) and the room's load stands before the next POLL: the helper then
 * answers every POLL with LOAD, never a STATE, so the LOAD itself must have the ROOM read */
static void load_without_room(void)
{
    int k, q, p;
    reset("WARY");
    s_in_room = 1; s_room_gen++; s_phase = SB_PH_LOADING;
    s_drop_room = 2;
    go_online();
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(s_drop_room, 1);
    s_load = s_load_sticky = 1;
    q = s_cnt[SB_T_ROOM_Q]; p = s_cnt[SB_T_POLL];
    for (k = 0; k < 3600 && !g.load.game; k++) frames(1);
    CHECK_INT(g.load.game, 0x12345678u); CHECK_INT(g.load_outside, 0);
    CHECK_INT(u.sess.in_room, 1); CHECK_INT(g.room_handle, 5);
    CHECK(k < 300);
    CHECK_INT(s_cnt[SB_T_ROOM_Q] - q, 2);                          /* the lost one and the one that came: one a POLL */
    CHECK_INT(s_cnt[SB_T_POLL] - p, 2);
    frames(600);
    CHECK_INT(s_cnt[SB_T_ROOM_Q] - q, 2);                          /* held now: no more reads */
    s_load = s_load_sticky = 0; s_phase = SB_PH_IDLE;
    /* no room there either (a stray room LOAD in the lobby): one ROOM read a POLL, nothing loaded, nothing shown */
    reset("WARY");
    go_online();
    s_load = s_load_sticky = 1;
    q = s_cnt[SB_T_ROOM_Q]; p = s_cnt[SB_T_POLL];
    frames(600);
    CHECK_INT(g.load.game, 0); CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_LOBBY);
    CHECK_INT(s_cnt[SB_T_ROOM_Q] - q, s_cnt[SB_T_POLL] - p);
    s_load = s_load_sticky = 0;
}

/* The helper's side is the same twice (us in the room, LOAD on every POLL); our own leave tells them apart. First the
 * leaver whose LEAVE is lost: never loaded. Then the same player joins again, the ROOM answer lost: loaded */
static void leaver_and_lost_room(void)
{
    int k, q;
    in_rudgers_room();
    s_invited = 1; s_rooms_gen++;                                  /* (the room in the list, for Ask to join) */
    frames(120);
    om_onui_press(&u, OM_PK_B);                                    /* (its invite: declined) */
    frames(1);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.sess.in_room, 1);
    s_drop_do = 1000;
    press_leave();
    s_phase = SB_PH_LOADING; s_room_gen++; s_load = s_load_sticky = 1;
    q = s_cnt[SB_T_ROOM_Q];
    frames(900);
    CHECK_INT(g.load.game, 0); CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.dl, OM_DL_NONE);
    CHECK_INT(s_cnt[SB_T_ROOM_Q], q);
    s_drop_do = 0;
    frames(100);
    CHECK_INT(s_in_room, 0); CHECK_INT(leaves(), 1);               /* out on the helper's side */
    s_load = s_load_sticky = 0; s_phase = SB_PH_IDLE;
    frames((int)(g_fps * (OM_GLUE_LEFT_S + 2u)));
    CHECK_INT(g.load.game, 0); CHECK_INT(u.sess.in_room, 0);
    u.act.kind = OM_LA_ASKJOIN; u.act.b = 3;                       /* RUDGER's room, by its host */
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_JOIN); CHECK_INT(leaves(), 1);
    s_in_room = 1; s_room_gen++;                                   /* in it there; the ROOM that says so is lost, */
    s_drop_room = 1;
    s_phase = SB_PH_LOADING; s_load = s_load_sticky = 1;           /* and the room starts */
    for (k = 0; k < 3600 && !g.load.game; k++) frames(1);
    CHECK_INT(g.load.game, 0x12345678u); CHECK_INT(u.sess.in_room, 1);
    CHECK(k < 300);
    s_load = s_load_sticky = 0; s_phase = SB_PH_IDLE;
}
static void rejoin_only_when_idle(void)
{
    static const om_ongame card[] = { { "Sega Rally Plus", 1, { 2, 2, 1 }, { 0 } } };
    static const uint32_t ids[] = { 0x12345678u };
    int k;
    redial(SB_PH_LOADING, 0);                                      /* loading, the helper's count over */
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_ROOM);
    CHECK_INT(g.load.game, 0);
    s_load = s_load_sticky = 1;
    frames(100);
    CHECK_INT(g.load.game, 0x12345678u); CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_ROOM);
    CHECK_INT(u.count, 0);
    redial(SB_PH_WAITING, 0);                                      /* loaded by some, the host deciding */
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_ROOM);
    redial(SB_PH_IDLE, 3000);                                      /* the host's Start counting: its count, the room */
    CHECK_INT(u.dl, OM_DL_COUNT); CHECK_INT(u.sc, OM_SC_ROOM);
    redial(SB_PH_LOADING, -1);                                     /* an older helper (no ms): our own count */
    CHECK_INT(u.dl, OM_DL_COUNT); CHECK_INT(u.sc, OM_SC_ROOM);
    redial(SB_PH_IDLE, 0);                                         /* nothing starting: asked */
    CHECK_INT(u.dl, OM_DL_REJOIN); CHECK_INT(u.sc, OM_SC_LOBBY);
    redial(SB_PH_IDLE, -1);
    CHECK_INT(u.dl, OM_DL_REJOIN); CHECK_INT(u.sc, OM_SC_LOBBY);
    redial(SB_PH_PLAYING, 0);                                      /* already in play: asked */
    CHECK_INT(u.dl, OM_DL_REJOIN); CHECK_INT(u.sc, OM_SC_LOBBY);
    om_onui_press(&u, OM_PK_RIGHT); om_onui_press(&u, OM_PK_A);     /* "Leave it" still leaves */
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_LEAVE); CHECK_INT(u.sess.in_room, 0);
    /* the first ROOM answer lost and the LOAD standing (load_without_room): the room, the load, no question */
    reset("WARY");
    s_in_room = 1; s_room_gen++; s_phase = SB_PH_LOADING; s_ready_tail = 1; s_ms = 0;
    s_drop_room = 2;
    go_online();
    s_load = s_load_sticky = 1;
    for (k = 0; k < 600 && !g.load.game; k++) frames(1);
    CHECK_INT(g.load.game, 0x12345678u); CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_ROOM);
    CHECK_INT(u.sync, 0); CHECK_INT(g.first, 0);
    /* a Leave that did not get through wins: the starting room held for us is not ours -- no room, no load */
    in_rudgers_room();
    s_ready_tail = 1; s_ms = 0;
    s_silent = 1;
    press_leave();
    for (k = 0; k < 2000 && g.stage == OM_GS_ONLINE; k++) frames(1);
    s_silent = 0;
    s_drop_do = 1000;
    s_phase = SB_PH_LOADING; s_room_gen++;
    for (k = 0; k < 2000 && g.stage != OM_GS_ONLINE; k++) frames(1);
    frames(30);
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY); CHECK(u.dl != OM_DL_REJOIN);
    s_load = s_load_sticky = 1;
    frames(600);
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(g.load.game, 0); CHECK_INT(u.count, 0);
    s_load = s_load_sticky = 0; s_phase = SB_PH_IDLE;
    /* ... and is no room at all to onui: a New room held through that redial is made (the LEAVE first), as from the
     * lobby -- not dropped as it is for a room that is starting with us in it */
    in_rudgers_room();
    om_onui_set_card(card, 1);
    om_glue_set_games(&g, ids, 1);
    s_silent = 1;
    press_leave();
    for (k = 0; k < 2000 && u.sess.st != OM_SS_RECONNECTING; k++) frames(1);
    CHECK_INT(u.sess.st, OM_SS_RECONNECTING);
    u.sc = OM_SC_LIBRARY;
    om_onui_host(&u, 0);                                           /* Launch Options' Aether Online, held */
    s_silent = 0;
    s_drop_do = 1;                                                 /* the new call's first LEAVE lost as well */
    s_phase = SB_PH_LOADING; s_room_gen++;
    frames(200);
    CHECK_INT(u.sess.st, OM_SS_ONLINE); CHECK(u.dl != OM_DL_REJOIN);
    CHECK_INT(s_dos, 3); CHECK_INT(s_do[0][0], SB_RO_LEAVE); CHECK_INT(s_do[1][0], SB_RO_CREATE);       /* (and its game) */
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.is_host, 1); CHECK_INT(g.load.game, 0);
    s_phase = SB_PH_IDLE; s_ready_tail = 0; s_ms = -1;
}

int main(void)
{
    library_launch();
    library_launch_in_a_room();
    keep_on_exit();
    load_outside_room();
    redial_while_the_room_loads();
    pick_lobby_outside_room();
    lost_call_in_room_then_load();
    helper_restart_call_kept_room_gone();
    lost_call_room_held();
    load_without_room();
    leaver_and_lost_room();
    rejoin_only_when_idle();
    return th_done("test_onload");
}
