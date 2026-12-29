/* menu/host-tests/test_oncount.c -- Aether Online's link: a start's countdown, and Ready. BSD-3-Clause. */
#include "fake_onnet.h"

/* the helper's Ready (ROOM_DO 19 / 20): every member's is the ROOM's (a switchboard player's still shows); Aether
 * sends none */
static void ready_op(void)
{
    int i;
    reset("WARY");
    go_online();
    s_ready_tail = 1; s_mayu_ready = 1;
    s_in_room = 1; s_room_gen++;
    frames(120);
    i = om_room_find(&u.room, "MAYU");
    CHECK(i >= 0); CHECK_INT(u.room.m[i].st, OM_ST_READY);         /* MAYU's Ready, from her helper */
    s_mayu_ready = 0; s_room_gen++;
    frames(120);
    CHECK_INT(u.room.m[om_room_find(&u.room, "MAYU")].st, OM_ST_NOT_READY);
    u.act.kind = OM_LA_PRIVATE; u.act.a = 1;               /* the host's Make private: ROOM_DO 7, a 1 */
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_PRIVATE); CHECK_INT(s_do[s_dos - 1][1], 1);
    u.act.kind = OM_LA_PRIVATE; u.act.a = 0;
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_PRIVATE); CHECK_INT(s_do[s_dos - 1][1], 0);
    s_ready_tail = 0;
}

/* the boot after a room's game goes straight to the modem and the call: no press, no "B Stay offline" hold, then the
 * room within a few frames */
static void back_no_hold(void)
{
    reset("WARY");
    om_glue_back(&g, &u, g_frames);
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);       /* the AUTO press's "Go online?" A, yes */
    frames(2);
    CHECK_INT(u.ret, 0); CHECK_INT(s_dials, 1);                    /* the modem at once: no 3 s hold */
    frames(20);
    CHECK_INT(g.stage, OM_GS_ONLINE);
}

/* the start's countdown (OM_DL_COUNT) shows over any screen or dialog of the room while its phase is LOADING; the
 * host's B cancels it (ROOM_DO 12), a guest's B leaves the room (ROOM_DO 3), and it ends by itself */
static void countdown(void)
{
    reset("WARY");
    go_online();
    s_in_room = 1; s_room_gen++;
    frames(120);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.count, 0);
    s_phase = SB_PH_LOADING; s_room_gen++;
    frames(91);                                                    /* the next POLL brings the ROOM */
    CHECK_INT(u.dl, OM_DL_COUNT); CHECK(u.count >= 4 && u.count <= OM_GLUE_COUNT_S);
    frames((int)g_fps * 2);
    CHECK(u.count >= 2 && u.count <= 3);                           /* two seconds on */
    om_onui_press(&u, OM_PK_A);                                    /* a guest's A: nothing */
    frames(1);
    CHECK_INT(u.dl, OM_DL_COUNT);
    frames((int)g_fps * 4);
    CHECK_INT(u.count, 0); CHECK_INT(u.dl, OM_DL_NONE);            /* over: on to the launch */
    s_phase = SB_PH_IDLE; s_room_gen++;                            /* the start over */
    frames(120);
    u.sc = OM_SC_PLAYERS; u.dl = OM_DL_LEAVE_ROOM;                 /* a new start over another screen and a dialog: */
    s_phase = SB_PH_LOADING; s_room_gen++;
    frames(91);
    CHECK_INT(u.dl, OM_DL_COUNT); CHECK_INT(u.sc, OM_SC_ROOM);     /* the count, on the room */
    om_onui_press(&u, OM_PK_B);                                    /* a guest's B: out of the room, as Leave's */
    frames(1);
    CHECK_INT(s_dos ? s_do[s_dos - 1][0] : 0, SB_RO_LEAVE); CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.count, 0); CHECK_INT(g.count_end, 0);
    s_load = 1;                                                    /* the helper's LOAD, before it has our LEAVE */
    frames(120);
    CHECK_INT(g.load.game, 0); CHECK_INT(g.counting, 0); CHECK_INT(u.count, 0);
    frames((int)g_fps * 6);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.count, 0);            /* never shown again in the lobby */
    s_in_room = 0; s_phase = SB_PH_IDLE; s_room_gen++;
    frames(120);
    s_in_room = 1; s_room_gen++;                                   /* back in, a new start, and we host it */
    frames(120);
    s_phase = SB_PH_LOADING; s_room_gen++;
    frames(91);
    CHECK_INT(u.dl, OM_DL_COUNT);
    u.is_host = 1;
    om_onui_press(&u, OM_PK_B);
    frames(1);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.count, 0);
    CHECK(s_dos > 0 && s_do[s_dos - 1][0] == SB_RO_DECIDE && s_do[s_dos - 1][1] == SB_DEC_CANCEL);
    s_phase = SB_PH_IDLE;
}

/* the helper's countdown. Its ms in every ROOM re-anchor the count (the phase stays IDLE meanwhile); 0 with
 * the phase IDLE is a cancel, 0 with LOADING the load begun; the helper's LOAD never starts a local 5 s count then */
static void helper_countdown(void)
{
    reset("WARY");
    go_online();
    s_ready_tail = 1; s_ms = 0;
    s_in_room = 1; s_room_gen++;
    frames(120);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.count, 0);
    s_ms = 3000; s_room_gen++;                                     /* the host pressed Start: 3 s left */
    frames(91);
    CHECK_INT(u.dl, OM_DL_COUNT); CHECK(u.count >= 1 && u.count <= 3);
    s_ms = 4500; s_room_gen++;                                     /* re-anchored to the helper's clock */
    frames(91);
    CHECK(u.count >= 3 && u.count <= 5);
    s_ms = 0; s_room_gen++;                                        /* the host cancelled: back to the room */
    frames(91);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.count, 0);
    s_ms = 1; s_room_gen++;                                        /* again, due now */
    frames(91);
    CHECK_INT(u.dl, OM_DL_COUNT);
    s_ms = 0; s_phase = SB_PH_LOADING; s_room_gen++;               /* the load began */
    frames(91);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.count, 0);
    s_load = 1;                                                    /* its LOAD: no local count after it */
    frames(120);
    CHECK_INT(u.count, 0); CHECK_INT(g.load.game, 0x12345678u);
    s_ms = -1; s_ready_tail = 0; s_phase = SB_PH_IDLE;
}

/* the helper sends its LOAD on every POLL, ahead of any STATE, until we say LOADING: so the LOAD must end the count
 * by itself, as no ROOM can come to end it. And the other order: the ROOM says the load began, then the LOAD */
static void load_ends_count(void)
{
    int i;
    reset("WARY");
    go_online();
    s_ready_tail = 1; s_ms = 0;
    s_in_room = 1; s_room_gen++;
    frames(120);
    s_ms = 1; s_room_gen++;                                        /* the host's Start, due now */
    frames(91);
    CHECK_INT(u.dl, OM_DL_COUNT); CHECK_INT(u.count, 1);
    s_load = 1; s_load_sticky = 1;                                 /* LOAD on every POLL, no ROOM gen after it */
    for (i = 0; i < 300 && u.count; i++) frames(1);
    CHECK_INT(u.count, 0); CHECK_INT(u.dl, OM_DL_NONE);
    CHECK_INT(g.load.game, 0x12345678u);
    s_load = s_load_sticky = 0;
    /* the other order: the ROOM (phase LOADING, no ms) first, then the LOAD */
    s_ms = 1; s_phase = SB_PH_IDLE; s_room_gen++;
    frames(91);
    CHECK_INT(u.count, 1);
    s_ms = 0; s_phase = SB_PH_LOADING; s_room_gen++;
    frames(91);
    CHECK_INT(u.count, 0);
    s_load = 1;
    frames(60);
    CHECK_INT(u.count, 0); CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(g.load.game, 0x12345678u);
    s_ms = -1; s_ready_tail = 0; s_phase = SB_PH_IDLE; s_load = 0;
}

int main(void)
{
    load_ends_count();
    helper_countdown();
    countdown();
    back_no_hold();
    ready_op();
    return th_done("test_oncount");
}
