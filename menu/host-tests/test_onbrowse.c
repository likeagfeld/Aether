/* menu/host-tests/test_onbrowse.c -- Aether Online's link: the room list seen from our room, and the lobby's roster
 * in pages. BSD-3-Clause. */
#include "fake_onnet.h"

/* --- the lobby roster gen (SB_CAP_ROSTER) --------------------------------------------- */
static const uint16_t k_steps[8] = { 50, 120, 250, 500, 1000, 2000, 65534, 50 };

static void rows_set(int n, uint8_t gen)
{
    int i;
    s_nrows = n; s_rgen = gen;
    for (i = 0; i < n; i++) { snprintf(s_rname[i], sizeof s_rname[i], "P%02d", i); s_rping[i] = k_steps[i % 8]; }
}

/* om_glue lists every row with the helper's name and ping */
static int rows_shown(int n)
{
    om_glue_row r;
    int i, ok = om_glue_players(&g) == n + 1;
    for (i = 0; i < n; i++)
        ok = ok && om_glue_peer(&g, u.me, 0, i + 1, &r) && !strcmp(r.name, s_rname[i]) && r.ping == s_rping[i];
    return ok;
}

/* frames until POLL number `from` has come; returns it */
static int next_poll(int from)
{
    int k;
    for (k = 0; k < 300 && s_polls <= from; k++) frames(1);
    return from;
}

static void roster_held(void)
{
    int p;
    reset("WARY"); rows_set(3, 7);                                 /* (a) a roster helper, one page */
    go_online();
    CHECK_INT(s_poll_n[0], 3);
    CHECK_INT(s_poll_b[0][0], 0); CHECK_INT(s_poll_b[0][2], 0);   /* the first POLL holds no gen */
    CHECK_INT(s_last_rows, 3); CHECK(rows_shown(3));               /* stepped pings, read without a count */
    p = next_poll(s_polls);
    CHECK_INT(s_poll_n[p], 3); CHECK_INT(s_poll_b[p][0], 0); CHECK_INT(s_poll_b[p][2], 7);
    CHECK_INT(s_last_rows, 0);                                     /* the gen stood: no rows, start 0 */
    CHECK(rows_shown(3)); CHECK_INT(om_glue_players(&g), 4);
    CHECK(s_poll_at[p] - s_poll_at[p - 1] >= OM_GLUE_POLL);
    snprintf(s_rname[1], sizeof s_rname[1], "MAYU"); s_rping[1] = 2000; s_rgen = 8;   /* a change: read in full */
    p = next_poll(s_polls);
    CHECK_INT(s_poll_b[p][2], 7); CHECK_INT(s_last_rows, 3); CHECK(rows_shown(3));
    p = next_poll(s_polls);
    CHECK_INT(s_poll_b[p][2], 8); CHECK_INT(s_last_rows, 0);
    u.act.kind = OM_LA_DISCONNECT; frames(1);                      /* (c) a new call: its first POLL offers 0 */
    CHECK_INT(g.state.roster_gen, 8);                              /* still held in the state, from the old call */
    om_onui_init(&u, "WARY");
    p = s_polls;
    go_online();
    CHECK(s_polls > p); CHECK_INT(s_poll_n[p], 3); CHECK_INT(s_poll_b[p][2], 0);
    CHECK_INT(s_last_rows, 3); CHECK(rows_shown(3));
}

static void roster_old_helper(void)
{
    int p;
    reset("WARY"); rows_set(4, 7);                                 /* (b) a helper without the cap: the old exchange */
    s_caps = (SB_CAPS & ~SB_CAP_ROSTER) | SB_CAP_MENU | SB_CAP_ROOMS | SB_CAP_ROOM_STATUS;
    go_online();
    CHECK((s_hello[1] << 24 | s_hello[2] << 16 | s_hello[3] << 8 | s_hello[4]) & SB_CAP_ROSTER);   /* we still say it */
    CHECK_INT(s_poll_n[0], 2); CHECK_INT(s_last_rows, 4);
    CHECK(rows_shown(4));                                          /* pings after their count */
    p = next_poll(s_polls);
    CHECK_INT(s_poll_n[p], 2); CHECK_INT(s_last_rows, 4); CHECK(rows_shown(4));
}

static void roster_pages(void)
{
    int p;
    reset("WARY"); rows_set(8, 3); s_rgen_after_p0 = 4;            /* (d) the gen moved between the pass's pages */
    go_online();
    CHECK_INT(s_polls, 2); CHECK_INT(s_poll_b[1][0], 5); CHECK_INT(s_poll_n[1], 3);
    CHECK_INT(s_poll_b[1][2], 0);                                  /* later pages offer no gen */
    p = next_poll(s_polls);
    CHECK_INT(s_poll_b[p][0], 0); CHECK_INT(s_poll_b[p][2], 0);   /* the pass saw 3 then 4: none held */
    frames(2);
    CHECK_INT(s_polls, p + 2); CHECK_INT(s_last_rows, 3); CHECK(rows_shown(8));
    p = next_poll(s_polls);
    CHECK_INT(s_poll_b[p][2], 4); CHECK_INT(s_last_rows, 0);       /* a pass of 4 on both pages: held */
    frames(2);
    CHECK_INT(s_polls, p + 1);                                     /* one POLL for the whole lobby */
    {   /* sbc_poll itself: a held gen is offered on page 0 only */
        sb_start_t st;
        sb_load_t ld;
        uint8_t nx;
        p = s_polls;
        CHECK_INT(sbc_poll_menu(&g.state, &st, &ld, 5, false, &nx), 1);
        CHECK_INT(s_poll_n[p], 3); CHECK_INT(s_poll_b[p][0], 5); CHECK_INT(s_poll_b[p][2], 0);
        CHECK_INT(g.state.roster_gen, 4);
    }
    snprintf(s_rname[6], sizeof s_rname[6], "RT12"); s_rgen = 5;   /* (e) a change; page 1's POLL gets a LOAD */
    s_load_page1 = 1;
    p = next_poll(s_polls);
    CHECK_INT(s_poll_b[p][2], 4); CHECK_INT(s_last_rows, 5);       /* page 0 read, page 1 not */
    frames(2);
    CHECK_INT(s_polls, p + 2); CHECK_INT(g.state.roster_gen, 0);
    p = next_poll(s_polls);
    CHECK_INT(s_poll_b[p][0], 0); CHECK_INT(s_poll_b[p][2], 0);   /* the half pass held nothing: read in full */
    frames(2);
    CHECK_INT(s_polls, p + 2); CHECK_INT(s_last_rows, 3); CHECK(rows_shown(8));
    p = next_poll(s_polls);
    CHECK_INT(s_poll_b[p][2], 5); CHECK_INT(s_last_rows, 0);
}

static void roster_five_rows(void)
{
    reset("WARY"); rows_set(5, 1);                                 /* (f) gen 1, a full page: five pings, 126 bytes */
    go_online();
    CHECK_INT(s_last_rows, 5); CHECK(rows_shown(5));
    CHECK_INT(g.state.peer[4].ping, 1000);
}

/* --- the room list seen from inside our room (Z): the helper's news reaches us there as in the room ------------ */
static void browsing(void)
{
    in_rudgers_room();
    om_onui_press(&u, OM_PK_Z);
    frames(120);
    CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(u.sess.in_room, 1); CHECK_INT(g.room_handle, 5);
}
static void redialled(void)
{
    int k;
    s_dcd = 0; s_silent = 1;
    for (k = 0; k < 600 && g.stage == OM_GS_ONLINE; k++) frames(1);
    CHECK(g.stage != OM_GS_ONLINE); CHECK_INT(u.sess.in_room, 1);
    hl(OM_HL_ROOM, 9, 0, "LEO");                                   /* no call: still only looking */
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.dl, OM_DL_CANT_JOIN);
    om_onui_press(&u, OM_PK_A);
    frames(1);
    s_dcd = 1; s_silent = 0; s_room_gen++;
    for (k = 0; k < 2000 && g.stage != OM_GS_ONLINE; k++) frames(1);
    CHECK_INT(g.stage, OM_GS_ONLINE);
}

static void browse_sends_nothing(void)
{
    static const uint8_t kinds[] = { OM_HL_ROOM, OM_HL_CREATE };
    int i, host;
    for (host = 0; host < 2; host++) {
        browsing();
        u.is_host = (uint8_t)host;
        for (i = 0; i < 2; i++) {
            hl(kinds[i], 9, 0, "LEO");
            om_onui_press(&u, OM_PK_A); frames(1);
            CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "Leave your room first");
            om_onui_press(&u, OM_PK_A); frames(1);
            CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_LOBBY);
        }
        hl(OM_HL_PEER, 9, OM_HLP_ROOM, "LEO");                     /* a player's card: no Ask to join, no New room */
        om_onui_press(&u, OM_PK_A);
        CHECK_INT(u.sc, OM_SC_PLAYER); CHECK_INT(u.sel, host);     /* the host's: on "Invite to my room" */
        u.sel = 0;
        om_onui_press(&u, OM_PK_A); frames(1);
        CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "Leave your room first");
        om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_B);
        CHECK_INT(u.sc, OM_SC_LOBBY);
        frames(120);
        CHECK_INT(s_dos, 0); CHECK_INT(u.sess.in_room, 1); CHECK_INT(u.inv_after, 0);
    }
}

static void browse_then_leave_unanswered(void)
{
    browsing();
    om_onui_press(&u, OM_PK_B);
    CHECK_INT(u.sc, OM_SC_ROOM);
    s_drop_do = 1000;
    press_leave();
    CHECK_INT(g.left, OM_GLUE_LEFT_DUE); CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY);
    s_room_gen++;
    frames(100);
    om_onui_press(&u, OM_PK_Z);                                    /* no room of ours to go back to, though the helper */
    CHECK_INT(u.sc, OM_SC_LOBBY);                                  /* still lists the old one as ours */
    hl(OM_HL_ROOM, 5, OM_HLF_MINE, "RUDGER");
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.dl, OM_DL_JOINQ);
    om_onui_press(&u, OM_PK_B);
    s_phase = SB_PH_LOADING; s_room_gen++; s_load = s_load_sticky = 1;
    frames(300);
    CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(u.count, 0); CHECK_INT(g.load.game, 0);
    s_drop_do = 0; s_load = s_load_sticky = 0;
    frames(100);
    CHECK_INT(leaves(), 1); CHECK_INT(s_in_room, 0); CHECK_INT(u.dl, OM_DL_NONE);
    s_phase = SB_PH_IDLE;
    press_join(5, "RUDGER");                                       /* in again, and browsing again */
    s_in_room = 1; s_room_gen++;
    frames(120);
    om_onui_press(&u, OM_PK_Z);
    frames(120);
    CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(u.sess.in_room, 1); CHECK_INT(leaves(), 1);
}

static void browse_then_call_lost(void)
{
    browsing(); redialled();                                       /* the helper held the room, nothing starting */
    frames(120);
    CHECK_INT(u.sess.in_room, 1); CHECK_INT(u.dl, OM_DL_REJOIN); CHECK_INT(s_dos, 0);
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.dl, OM_DL_NONE);
    browsing(); redialled();
    frames(120);
    om_onui_press(&u, OM_PK_RIGHT); om_onui_press(&u, OM_PK_A);    /* Leave it */
    frames(120);
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(leaves(), 1); CHECK_INT(s_dos, 1);
    browsing(); s_phase = SB_PH_LOADING; s_ready_tail = 1; s_ms = 0; redialled();   /* its game starting */
    s_load = s_load_sticky = 1;
    frames(300);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.sess.in_room, 1);
    CHECK_INT(g.load.game, 0x12345678u); CHECK_INT(s_dos, 0);
    s_load = s_load_sticky = 0; s_phase = SB_PH_IDLE; s_ready_tail = 0; s_ms = -1;
    browsing(); s_in_room = 0; redialled();                        /* the new call's helper has no room for us */
    frames(120);
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(u.dl, OM_DL_NONE);
    hl(OM_HL_ROOM, 9, 0, "LEO");
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.dl, OM_DL_JOINQ);
}

/* the screens the room list leads to, each with our room's game starting or our place in it gone */
static void browse_to(int i)
{
    static const uint8_t sc[] = { OM_SC_LOBBY, OM_SC_LOBBY, OM_SC_PLAYERS, OM_SC_PLAYER, OM_SC_SETTINGS, OM_SC_TERMS };
    browsing();
    hl(i == 3 ? OM_HL_PEER : OM_HL_ROOM, 9, 0, "LEO");
    if (i == 1 || i == 3) om_onui_press(&u, OM_PK_A);              /* 1: "Leave your room first" up */
    if (i == 2) om_onui_press(&u, OM_PK_X);
    if (i >= 4) om_onui_press(&u, OM_PK_ST);
    if (i == 5) { u.sel = 5; om_onui_press(&u, OM_PK_A); }
    CHECK_INT(u.sc, sc[i]);
}
#define BROWSE_N 6
static void browse_then_start(void)
{
    int i;
    for (i = 0; i < BROWSE_N; i++) {
        browse_to(i);                                              /* the helper's count */
        s_ready_tail = 1; s_ms = 5000; s_room_gen++;
        frames(120);
        CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.dl, OM_DL_COUNT); CHECK(u.count > 0);
        s_ms = 0; s_room_gen++;                                    /* called off */
        frames(120);
        CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.count, 0); CHECK_INT(g.load.game, 0);
        om_onui_press(&u, OM_PK_Z);
        s_ms = 5000; s_room_gen++;                                 /* again, to its LOAD */
        frames(120);
        s_ms = 0; s_phase = SB_PH_LOADING; s_room_gen++; s_load = s_load_sticky = 1;
        frames(120);
        CHECK_INT(g.load.game, 0x12345678u); CHECK_INT(u.sess.in_room, 1); CHECK_INT(u.count, 0);
        s_load = s_load_sticky = 0; s_ready_tail = 0; s_ms = -1; s_phase = SB_PH_IDLE;
        browse_to(i);                                              /* a helper that sends no ms: the LOAD counts */
        s_load = 1;
        frames(120);
        CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.dl, OM_DL_COUNT); CHECK_INT(g.load.game, 0x12345678u);
        CHECK_INT(s_dos, 0);
    }
}

static void browse_then_out_of_the_room(void)
{
    int i;
    for (i = 0; i < BROWSE_N; i++) {
        browse_to(i);
        s_in_room = 0; s_room_gen++;                               /* removed by the host, or the room closed */
        frames(120);
        CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.is_host, 0); CHECK_INT(g.room_handle, 0);
        CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "You're no longer in the room");
        om_onui_press(&u, OM_PK_A);
        while (u.sc != OM_SC_LOBBY && i >= 4) om_onui_press(&u, OM_PK_B);
        CHECK_INT(u.sc, OM_SC_LOBBY);
        om_onui_press(&u, OM_PK_Z);
        CHECK_INT(u.sc, OM_SC_LOBBY);                              /* Z has no room to go to */
        hl(OM_HL_ROOM, 9, 0, "LEO");
        om_onui_press(&u, OM_PK_A);
        CHECK_INT(u.dl, OM_DL_JOINQ);                              /* and another room may be joined */
        CHECK_INT(s_dos, 0);
    }
}

/* the Classic Online row from the room list: the library, the room still ours, and its start finds us there */
static void browse_then_classic(void)
{
    int k;
    for (k = 0; k < 2; k++) {
        browsing();
        hl(OM_HL_CLASSIC, 0, 0, "");
        om_onui_press(&u, OM_PK_A);
        frames(120);
        CHECK_INT(u.sc, OM_SC_LIBRARY); CHECK_INT(u.classic, 1); CHECK_INT(u.dl, OM_DL_NONE);
        CHECK_INT(u.sess.in_room, 1); CHECK_INT(g.room_handle, 5); CHECK_INT(s_dos, 0);
        if (k) {                                                   /* the Online row, then back to the room */
            u.sel = 0;
            om_onui_press(&u, OM_PK_A);
            CHECK_INT(u.sc, OM_SC_LOBBY);
            om_onui_press(&u, OM_PK_B);
        } else {                                                   /* the room's game starts */
            s_load = 1;
            frames(120);
            CHECK_INT(u.dl, OM_DL_COUNT); CHECK_INT(g.load.game, 0x12345678u);
        }
        CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.sess.in_room, 1); CHECK_INT(s_dos, 0);
    }
}

int main(void)
{
    browse_then_classic();
    browse_sends_nothing();
    browse_then_leave_unanswered();
    browse_then_call_lost();
    browse_then_start();
    browse_then_out_of_the_room();
    roster_held();
    roster_old_helper();
    roster_pages();
    roster_five_rows();
    return th_done("test_onbrowse");
}
