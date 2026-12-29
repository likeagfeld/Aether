/* menu/host-tests/test_onpoll.c -- Aether Online's link: its polls: how often, how long, and what waits for them.
 * BSD-3-Clause. */
#include "fake_onnet.h"

/* the overlay reads the card only while no reply is due (between POLLs): a POLL unanswered is not quiet */
static void quiet(void)
{
    int k;
    reset("WARY");
    CHECK_INT(om_glue_quiet(&g), 1);                               /* offline */
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);
    frames(1);
    CHECK_INT(om_glue_quiet(&g), 0);                               /* the modem, the call */
    frames(20);
    CHECK_INT(g.stage, OM_GS_ONLINE); CHECK_INT(om_glue_quiet(&g), 1);
    s_silent = 1;
    for (k = 0; k < 200 && om_glue_quiet(&g); k++) frames(1);
    CHECK_INT(om_glue_quiet(&g), 0);                               /* a POLL's try unanswered: its reply is due */
    s_silent = 0;
    for (k = 0; k < 200 && !om_glue_quiet(&g); k++) frames(1);
    CHECK_INT(om_glue_quiet(&g), 1); CHECK_INT(g.stage, OM_GS_ONLINE);
}

/* the helper calls a player idle after 120 s of POLLs that say touched 0. A press (onnet.c n_press sets g.touched)
 * rides the next POLL, once */
static void touched_poll(void)
{
    uint32_t p0;
    reset("WARY");
    go_online();
    frames(120);
    CHECK_INT(s_touched, 0);                                       /* no press: not touched */
    g.touched = 1;
    p0 = (uint32_t)s_polls;
    while ((uint32_t)s_polls == p0) frames(1);
    CHECK_INT(s_touched, 1);                                       /* the next POLL carries it */
    p0 = (uint32_t)s_polls;
    while ((uint32_t)s_polls == p0) frames(1);
    CHECK_INT(s_touched, 0);                                       /* and only that one */
    CHECK_INT(g.touched, 0);
}

/* no SD command, neither the music's refill (om_audio_hold) nor art's (om_art_hold), while a helper reply is due;
 * when the helper answers, the hold goes */
static void sd_hold(void)
{
    int k, held = 0;
    reset("WARY");
    go_online();
    frames(60);
    CHECK_INT(om_glue_sd_hold(&g), 0);                             /* quiet between POLLs: the music may read */
    s_silent = 1;                                                  /* a POLL goes unanswered: due from that frame */
    for (k = 0; k < 120 && !g.due; k++) frames(1);
    CHECK_INT(g.due, 1);
    CHECK_INT(om_glue_sd_hold(&g), 1);
    for (k = 0; k < 30 && g.due; k++) held += om_glue_sd_hold(&g), frames(1);
    s_silent = 0;
    for (k = 0; k < 120 && g.due; k++) frames(1);
    CHECK_INT(g.due, 0);
    CHECK_INT(om_glue_sd_hold(&g), 0);                             /* answered: the music refills again */
    CHECK(held > 0);
    om_glue_init(&g);
    CHECK_INT(om_glue_sd_hold(&g), 0);                             /* offline: never held */
}

/* A real line, its answers 15 frames away and in pieces: the lobby is read all the same, and no frame of the menu
 * waits for them. A press in the middle goes out at once and its room shows */
static void poll_never_waits(void)
{
    int k, n, worst = 0, polls;
    reset("WARY");
    go_online();
    frames(200);
    polls = s_polls;
    s_lag = 15;
    memset(&g.state, 0, sizeof g.state);
    for (k = 0; k < 600; k++) if ((n = step_frames()) > worst) worst = n;
    CHECK(worst <= 3);
    CHECK(s_polls - polls >= 4);
    CHECK_INT(g.misses, 0);
    CHECK_INT(u.sess.st, OM_SS_ONLINE);
    CHECK(g.state.n > 0);
    CHECK(g.rtt >= 15 && g.rtt < 40);
    for (k = 0; k < 200 && !g.due; k++) frames(1);
    CHECK_INT(g.due, 1);
    n = s_dos;
    u.act.kind = OM_LA_CREATE; u.act.a = 0; u.act.b = 0xFFFF;
    frames(1);
    CHECK_INT(s_dos, n + 1);
    frames(200);
    CHECK_INT(u.sess.st, OM_SS_ONLINE);
    CHECK_INT(g.misses, 0);
    s_lag = s_lag_from = 0;
}

/* A modem that sends on while the UART's FIFO is full: an answer read once a frame loses all but 16 bytes. The next try
 * waits for it, and so does every later POLL of that call; a new call starts without waiting again */
static void cut_answers(void)
{
    int k, n, worst, polls, cuts;
    reset("WARY");
    go_online();
    CHECK(!sbc_waits());
    frames(200);
    s_lag = 15; s_cut = 1; s_cuts = 0;
    polls = s_polls;
    for (k = 0; k < 300 && s_polls < polls + 2; k++) frames(1);
    CHECK_INT(s_cuts, 1); CHECK(sbc_waits());                      /* Connection test says so */
    CHECK_INT(g.misses, 0); CHECK_INT(g.stage, OM_GS_ONLINE);
    CHECK(g.rtt >= 15 && g.rtt < 40);                              /* from the try that was answered */
    cuts = s_cuts; polls = s_polls;
    for (worst = k = 0; k < 600; k++) if ((n = step_frames()) > worst) worst = n;
    CHECK(s_polls - polls >= 4);
    CHECK_INT(s_cuts, cuts);                                       /* no answer cut again */
    CHECK(worst >= 15 && worst < 40);                              /* they wait */
    CHECK_INT(g.misses, 0); CHECK_INT(u.sess.st, OM_SS_ONLINE);
    s_cut = 0; s_lag = s_lag_from = 0;
    s_silent = 1;
    for (k = 0; k < 3000 && g.stage == OM_GS_ONLINE; k++) frames(1);
    s_silent = 0;
    for (k = 0; k < 3000 && g.stage != OM_GS_ONLINE; k++) frames(1);
    CHECK_INT(g.stage, OM_GS_ONLINE);
    frames(200);
    s_lag = 15;
    for (worst = k = 0; k < 600; k++) if ((n = step_frames()) > worst) worst = n;
    CHECK(worst <= 3);
    s_lag = s_lag_from = 0;
}

/* The line dies as Leave is pressed: giving the call up takes no longer than without the LEAVE, as it is sent again
 * only while POLLs are answered; on the new call it goes at once, before the first POLL */
static void dead_line_redial(void)
{
    int k, p;
    uint32_t f0;
    in_rudgers_room();
    s_silent = 1;
    f0 = g_frames;
    press_leave();
    for (k = 1; k < 3000 && g.stage == OM_GS_ONLINE; k++) frames(1);
    printf("DBG Leave on a dead line: the call given up %u frames after the press\n", (unsigned)(g_frames - f0));
    CHECK_INT((int)(g_frames - f0), 549);
    s_silent = 0;
    p = s_cnt[SB_T_POLL];
    for (k = 0; k < 3000 && !leaves(); k++) frames(1);
    CHECK_INT(leaves(), 1); CHECK_INT(s_leave_polls - p, 0);
    CHECK_INT(s_in_room, 0);
    frames(300);
    CHECK_INT(leaves(), 1); CHECK_INT(u.sess.in_room, 0); CHECK(u.dl != OM_DL_REJOIN);
}

/* what the fixes add to the line: nothing on an ordinary connect, room visit and answered Leave */
static void ordinary_traffic(void)
{
    reset("WARY");
    s_leave_real = 1;
    go_online();
    frames(1200);
    CHECK_INT(s_cnt[SB_T_HELLO], 1); CHECK_INT(s_cnt[SB_T_ROOM_Q], 1); CHECK_INT(s_cnt[SB_T_ROOMS_Q], 1);
    CHECK_INT(s_cnt[SB_T_ROOM_DO], 0); CHECK(s_cnt[SB_T_POLL] >= 13 && s_cnt[SB_T_POLL] <= 15);
    s_in_room = 1; s_room_gen++;                                   /* in a room: its one read */
    frames(600);
    CHECK_INT(s_cnt[SB_T_ROOM_Q], 2); CHECK_INT(s_cnt[SB_T_ROOM_DO], 0);
    u.sc = OM_SC_ROOM; u.sel = 0;
    press_leave();                                                 /* answered: one LEAVE, the read that shows us out */
    frames(1200);
    CHECK_INT(s_cnt[SB_T_ROOM_DO], 1); CHECK_INT(s_cnt[SB_T_ROOM_Q], 3); CHECK_INT(s_cnt[SB_T_ROOMS_Q], 1);
    CHECK(s_cnt[SB_T_POLL] >= 33 && s_cnt[SB_T_POLL] <= 36);
}

int main(void)
{
    sd_hold();
    touched_poll();
    quiet();
    poll_never_waits();
    cut_answers();
    dead_line_redial();
    ordinary_traffic();
    return th_done("test_onpoll");
}
