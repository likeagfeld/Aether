/* menu/host-tests/test_onleave.c -- Aether Online's link: a Leave that got no answer, and a new room asked for
 * meanwhile. BSD-3-Clause. */
#include "fake_onnet.h"

/* The player presses Leave and none of its 3 tries reaches the helper, which still has them in the room: that room
 * must not be shown or loaded as ours again, and the LEAVE is sent again */
static void leave_unanswered(void)
{
    int n, p;
    in_rudgers_room();
    s_drop_do = 1000;                                              /* the line loses every ROOM_DO from here */
    press_leave();
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(s_dos, 0);
    CHECK_INT(s_drop_do, 997);                                     /* its 3 tries, no fourth in the same frame */
    CHECK(g.left != 0);
    s_room_gen++;                                                  /* someone readies: the helper's room, us in it */
    frames(100);
    CHECK(s_drop_do < 997);                                        /* sent again before the next POLL (and lost) */
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(u.dl, OM_DL_NONE);
    CHECK_INT(g.room_handle, 0);
    s_drop_do = 1000;                                              /* still lost; the room starts */
    s_phase = SB_PH_LOADING; s_room_gen++; s_load = s_load_sticky = 1;
    p = s_cnt[SB_T_POLL];
    frames(600);
    CHECK_INT(g.load.game, 0); CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.count, 0);
    CHECK_INT(u.dl, OM_DL_NONE);
    n = 1000 - s_drop_do;
    CHECK(n >= 5 && n >= s_cnt[SB_T_POLL] - p - 1 && n <= s_cnt[SB_T_POLL] - p + 1);   /* one LEAVE a POLL */
    s_drop_do = 0;                                                 /* the line carries it: out, on the helper's side */
    frames(100);
    CHECK_INT(leaves(), 1); CHECK_INT(s_in_room, 0);
    s_load = s_load_sticky = 0; s_phase = SB_PH_IDLE;
    frames(1200);
    CHECK_INT(leaves(), 1);                                        /* answered: never sent again */
    CHECK_INT(g.load.game, 0); CHECK_INT(u.sess.in_room, 0);
    /* out of it: a room joined later is ours as ever, and its start loads us */
    s_in_room = 1; s_room_gen++;
    frames(120);
    CHECK_INT(u.sess.in_room, 1);
    s_load = 1;
    frames(120);
    CHECK_INT(g.load.game, 0x12345678u);
}

/* the answer that ends it may be the helper's "no room" (it had the first LEAVE, only its OK was lost): no dialog */
static void leave_ok_lost(void)
{
    in_rudgers_room();
    s_silent = 1;                                                  /* the helper hears nothing for the 3 tries */
    press_leave();
    s_silent = 0;
    s_in_room = 0;                                                 /* (as if it had: out of the room there) */
    CHECK(g.left != 0); CHECK_INT(u.sess.in_room, 0);
    frames(200);
    CHECK_INT(leaves(), 1);                                        /* asked once more: NO_ROOM, and that is all */
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_LOBBY);
    frames(600);
    CHECK_INT(leaves(), 1);
}

/* the Leave unanswered, then the call itself is given up and dialled again: the helper held the room and its game is
 * loading. Never "Rejoin?", never loaded; the LEAVE goes out on the new call */
static void leave_unanswered_then_redial(void)
{
    int k;
    in_rudgers_room();
    s_silent = 1;
    press_leave();
    CHECK_INT(u.sess.in_room, 0);
    for (k = 0; k < 2000 && g.stage == OM_GS_ONLINE; k++) frames(1);   /* the helper stays silent, the line up: the
                                                                     * POLLs' misses still end the call */
    CHECK(g.stage != OM_GS_ONLINE);
    s_silent = 0;
    s_drop_do = 2;                                                 /* the new call loses it twice more */
    s_phase = SB_PH_LOADING; s_room_gen++;
    for (k = 0; k < 2000 && g.stage != OM_GS_ONLINE; k++) frames(1);
    CHECK_INT(g.stage, OM_GS_ONLINE);
    frames(30);                                                    /* the call's first POLL and ROOM: we are in it there */
    CHECK_INT(u.sess.in_room, 0); CHECK(u.dl != OM_DL_REJOIN);
    s_load = s_load_sticky = 1;                                    /* then its LOAD, on every POLL */
    frames(120);
    CHECK_INT(u.sess.in_room, 0); CHECK(u.dl != OM_DL_REJOIN); CHECK_INT(g.load.game, 0);
    frames(300);
    CHECK_INT(s_in_room, 0); CHECK_INT(leaves(), 1);
    CHECK_INT(u.sess.in_room, 0); CHECK(u.dl != OM_DL_REJOIN); CHECK_INT(g.load.game, 0);
    s_load = s_load_sticky = 0; s_phase = SB_PH_IDLE;
}

/* a new room asked for while the LEAVE is still unanswered: the LEAVE goes first, then the room is ours as ever */
static void leave_unanswered_then_join(void)
{
    in_rudgers_room();
    s_drop_do = 3;
    press_leave();
    CHECK_INT(s_dos, 0);
    u.act.kind = OM_LA_JOIN; u.act.a = 5; u.sess.in_room = 1;      /* onui's join: in at once */
    frames(1);
    CHECK_INT(s_dos, 2); CHECK_INT(s_do[0][0], SB_RO_LEAVE); CHECK_INT(s_do[1][0], SB_RO_JOIN);
    s_in_room = 1; s_room_gen++;
    frames(120);
    CHECK_INT(u.sess.in_room, 1); CHECK_INT(g.room_handle, 5); CHECK_INT(leaves(), 1);
    s_load = 1;
    frames(120);
    CHECK_INT(g.load.game, 0x12345678u);
}
/* the helper's side of a room that is starting: its LOAD on every POLL for as long as it has us in the room */
static void run_room(int n, int starting)
{
    while (n-- > 0) {
        s_load = s_load_sticky = (uint8_t)(starting && s_in_room);
        frames(1);
    }
    s_load = s_load_sticky = 0;
}
/* Leave gets no answer, then another room's JOIN is lost too, and the helper still has the player in the old room.
 * redial 0: the line then carries again; 1: the call is redialled. starting: the old room's game starts */
static void left_then_lost_join(int redial, int starting)
{
    int k;
    in_rudgers_room();
    if (redial) s_silent = 1;
    else s_drop_do = 9;                                            /* Leave's 3 tries, the LEAVE before the JOIN's, the JOIN's */
    press_leave();
    CHECK_INT(u.sess.in_room, 0);
    press_join(6, "MAYU");
    /* the screen after the JOIN nobody answered: not the room onui showed at once -- the lobby, and said */
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY);
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "Not possible right now");
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.dl, OM_DL_NONE);
    if (redial) {
        for (k = 0; k < 2000 && g.stage == OM_GS_ONLINE; k++) frames(1);
        CHECK(g.stage != OM_GS_ONLINE);
        s_silent = 0;
    }
    if (starting) s_phase = SB_PH_LOADING;
    s_room_gen++;                                                  /* (idle: someone readies) */
    for (k = 0; k < 2000 && g.stage != OM_GS_ONLINE; k++) frames(1);
    CHECK_INT(g.stage, OM_GS_ONLINE);
    run_room(600, starting);
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(u.dl, OM_DL_NONE);
    CHECK_INT(g.load.game, 0); CHECK_INT(u.count, 0);
    CHECK_INT(g.room_handle, 0);
    CHECK_INT(leaves(), 1); CHECK_INT(s_in_room, 0);
    s_phase = SB_PH_IDLE;
    frames(1200);
    CHECK_INT(leaves(), 1); CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.dl, OM_DL_NONE);
}
static void left_then_lost_join_rows(void)
{
    left_then_lost_join(0, 0);
    left_then_lost_join(0, 1);
    left_then_lost_join(1, 0);
    left_then_lost_join(1, 1);
}

/* ... the same with a New room (CREATE) for the JOIN, and the old room starting */
static void left_then_lost_create(void)
{
    in_rudgers_room();
    s_drop_do = 9;
    press_leave();
    u.hl.kind = OM_HL_CREATE; u.sel = 0; u.sc = OM_SC_LOBBY;
    om_onui_press(&u, OM_PK_A);                                    /* New room */
    frames(1);
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(u.is_host, 0);
    CHECK_STR(u.dl_title, "Not possible right now");
    om_onui_press(&u, OM_PK_A);
    s_phase = SB_PH_LOADING; s_room_gen++;
    run_room(600, 1);
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(g.load.game, 0); CHECK_INT(leaves(), 1); CHECK_INT(s_in_room, 0);
    s_phase = SB_PH_IDLE;
}

/* the JOIN is answered, the LEAVE before it is not. Refused: the helper still has the player in the old room, so the
 * LEAVE stays owed. Taken: the helper left the old room for it, so the new room is ours and no LEAVE follows */
static void left_then_join_answered(void)
{
    in_rudgers_room();
    s_drop_do = 1000; s_drop_op = SB_RO_LEAVE;                     /* every LEAVE lost, the rest carried */
    s_refuse = SB_E_PRIVATE; s_refuse_op = SB_RO_JOIN;
    press_leave();
    press_join(6, "MAYU");
    CHECK_INT(s_dos, 1); CHECK_INT(s_do[0][0], SB_RO_JOIN);
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY);
    CHECK_STR(u.dl_title, "That room is by invite only");
    om_onui_press(&u, OM_PK_A);
    s_phase = SB_PH_LOADING; s_room_gen++;
    run_room(600, 1);
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(g.load.game, 0); CHECK_INT(u.dl, OM_DL_NONE);
    CHECK_INT(leaves(), 0); CHECK_INT(s_in_room, 1);
    s_drop_do = 0;
    run_room(100, 1);
    CHECK_INT(leaves(), 1); CHECK_INT(s_in_room, 0);
    s_phase = SB_PH_IDLE;
    /* taken */
    in_rudgers_room();
    s_drop_do = 1000; s_drop_op = SB_RO_LEAVE;
    press_leave();
    press_join(6, "MAYU");
    CHECK_INT(s_dos, 1); CHECK_INT(s_do[0][0], SB_RO_JOIN);
    CHECK_INT(u.sess.in_room, 1); CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.dl, OM_DL_NONE);
    s_drop_do = 0;
    s_room_gen++;                                                  /* MAYU's room, us in it */
    frames(600);
    CHECK_INT(leaves(), 0);                                        /* no LEAVE after it: it would take us out of MAYU's */
    CHECK_INT(u.sess.in_room, 1); CHECK_INT(g.room_handle, 5);
    s_load = 1;
    frames(120);
    CHECK_INT(g.load.game, 0x12345678u);
}

/* a JOIN from the lobby that gets no answer, or is refused at once, though onui already shows the room: one ROOM read
 * tells whether the helper took nothing (out) or took it and only its answers were lost (the room) */
static void join_unanswered(void)
{
    int q;
    reset("WARY");
    go_online();
    frames(120);
    q = s_cnt[SB_T_ROOM_Q];
    s_drop_do = 3;
    press_join(5, "RUDGER");
    CHECK_INT(s_dos, 0); CHECK_INT(s_drop_do, 0);
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY);
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "Not possible right now");
    frames(300);
    CHECK_INT(s_cnt[SB_T_ROOM_Q] - q, 1); CHECK_INT(u.sess.in_room, 0); CHECK_INT(s_dos, 0);
    om_onui_press(&u, OM_PK_A);
    reset("WARY");                                                 /* refused at once: that room is gone */
    go_online();
    frames(120);
    s_refuse = SB_E_NO_ROOM;
    press_join(5, "RUDGER");
    CHECK_INT(s_dos, 1);
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY);
    CHECK_STR(u.dl_title, "That room is gone");
    s_refuse = 0;
    reset("WARY");                                                 /* taken, its three answers lost */
    go_online();
    frames(120);
    s_mute_do = 3;
    press_join(5, "RUDGER");
    CHECK_INT(s_dos, 3); CHECK_INT(s_mute_do, 0);
    s_in_room = 1; s_room_gen++;                                   /* the host let us in */
    frames(300);
    CHECK_INT(u.sess.in_room, 1); CHECK_INT(g.room_handle, 5);         /* as the helper has it */
    CHECK_STR(u.dl_title, "Not possible right now");
    reset("WARY");                                                 /* an invite accepted, no answer: the same */
    go_online();
    frames(120);
    s_drop_do = 3;
    u.act.kind = OM_LA_ANSWER; u.act.b = 1; u.sess.in_room = 1; u.sc = OM_SC_ROOM;   /* onui's accept: in at once */
    frames(1);
    CHECK_INT(s_dos, 0); CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY);
    CHECK_STR(u.dl_title, "Not possible right now");
    om_onui_press(&u, OM_PK_A);
    s_drop_do = 3;                                                 /* declined, no answer: nothing to take back or say */
    u.act.kind = OM_LA_ANSWER; u.act.b = 0;
    frames(1);
    CHECK_INT(s_dos, 0); CHECK_INT(s_drop_do, 0); CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_LOBBY);
    /* answered: no frame more than before -- the JOIN, and the read its gen asks for */
    reset("WARY");
    go_online();
    frames(120);
    q = s_cnt[SB_T_ROOM_Q];
    press_join(5, "RUDGER");
    s_in_room = 1; s_room_gen++;
    frames(600);
    CHECK_INT(s_cnt[SB_T_ROOM_DO], 1); CHECK_INT(s_cnt[SB_T_ROOM_Q] - q, 1);
    CHECK_INT(u.sess.in_room, 1); CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.dl, OM_DL_NONE);
}

/* Out of a room and into it again within the 10 s a left room's LOAD is ignored, the ROOM answer lost, and its game
 * starts: the helper's answer to the JOIN ends the wait, as it has had our LEAVE by then */
static int rejoin_load_frames(int kind)
{
    int k;
    uint32_t f0;
    in_rudgers_room();
    press_leave();
    CHECK_INT(leaves(), 1); CHECK_INT(s_in_room, 0);
    frames(30);
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(g.left, 1);
    if (kind == OM_LA_JOIN) press_join(5, "RUDGER");
    else {
        if (kind == OM_LA_ASKJOIN) { s_invited = 1; s_rooms_gen++; frames(120); om_onui_press(&u, OM_PK_B); frames(1); }   /* the room listed (its invite: declined) */
        u.act.kind = (uint8_t)kind;
        u.act.a = 0; u.act.b = kind == OM_LA_ANSWER ? 1 : 3;
        if (kind == OM_LA_CREATE || kind == OM_LA_ANSWER) u.sess.in_room = 1;   /* onui: in at once */
        frames(1);
    }
    s_in_room = 1; s_room_gen++;                                   /* in it there; the ROOM that says so is lost, */
    s_drop_room = 1;
    s_phase = SB_PH_LOADING; s_load = s_load_sticky = 1;           /* and the room starts */
    f0 = g_frames;
    for (k = 0; k < 3600 && !g.load.game; k++) frames(1);
    CHECK_INT(g.load.game, 0x12345678u); CHECK_INT(u.sess.in_room, 1);
    s_load = s_load_sticky = 0; s_phase = SB_PH_IDLE;
    return (int)(g_frames - f0);
}
static void rejoin_within_window(void)
{
    static const uint8_t kinds[5] = { OM_LA_ASKJOIN, OM_LA_JOIN, OM_LA_CREATE, OM_LA_ANSWER, OM_LA_INVITE };
    int i, k;
    for (i = 0; i < 5; i++) {                                      /* (an INVITE from no room: the helper makes ours) */
        k = rejoin_load_frames(kinds[i]);
        printf("DBG rejoin within 10 s (request %d), the ROOM answer lost: loaded %d frames after the LOAD stood\n", kinds[i], k);
        CHECK(k < 300);                                            /* well under the 10 s wait */
    }
    /* a refused JOIN ends nothing: the left room's LOAD is still ignored for its 10 s */
    in_rudgers_room();
    press_leave();
    frames(30);
    s_refuse = SB_E_PRIVATE;
    press_join(5, "RUDGER");
    s_refuse = 0;
    CHECK_INT(g.left, 1);
    s_load = s_load_sticky = 1;
    frames(300);
    CHECK_INT(g.load.game, 0); CHECK_INT(u.sess.in_room, 0);
    s_load = s_load_sticky = 0;
}

int main(void)
{
    leave_unanswered();
    leave_ok_lost();
    leave_unanswered_then_redial();
    leave_unanswered_then_join();
    left_then_lost_join_rows();
    left_then_lost_create();
    left_then_join_answered();
    join_unanswered();
    rejoin_within_window();
    return th_done("test_onleave");
}
