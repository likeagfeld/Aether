/* menu/host-tests/test_onnet.c -- Aether Online's link: the call: its steps, its loss, a redial and what goes over
 * the line. BSD-3-Clause. */
#include "fake_onnet.h"

static void connect(void)
{
    static const uint8_t hello[] = { SB_VERSION, 0x02, 0x08, 0x43, 0x5F, 0, 0, 0, 0, 6, 'A', 'E', 'T', 'H', 'E', 'R' };
    reset("WARY");
    go_online();
    CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(u.sess.st, OM_SS_ONLINE);
    CHECK_INT(g.stage, OM_GS_ONLINE); CHECK_INT(s_dials, 1);
    CHECK_INT(s_hello_n, (int)sizeof hello); CHECK(!memcmp(s_hello, hello, sizeof hello));   /* caps 0x208435F (PINGS, ROSTER, LINKS), AETHER */
    CHECK_INT(s_name_n, 5); CHECK(!memcmp(s_name, "\x04WARY", 5));
    CHECK_INT(om_glue_players(&g), 4);                            /* the 3 others in STATE, and us */
    {   /* a POLL at least every 2 s (120 frames at 60 Hz) */
        int i, worst = 0;
        frames(1200);
        CHECK(s_polls >= 10);
        for (i = 1; i < s_polls; i++)
            if ((int)(s_poll_at[i] - s_poll_at[i - 1]) > worst) worst = (int)(s_poll_at[i] - s_poll_at[i - 1]);
        CHECK(worst <= 100);
    }
    om_onui_press(&u, OM_PK_C); om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);   /* Disconnect */
    frames(1);
    CHECK_INT(s_byes, 1); CHECK_INT(s_hangups, 1); CHECK_INT(g.stage, OM_GS_OFF);
    CHECK_INT(u.sess.st, OM_SS_OFF);
    {   /* offline: nothing goes out */
        int p = s_polls;
        frames(300);
        CHECK_INT(s_polls, p);
    }
}

static void failures(void)
{
    reset("WARY"); s_modem = 0;                                    /* no modem */
    go_online();
    CHECK_INT(u.sc, OM_SC_CONNECT); CHECK_INT(om_call_step(), OM_STEP_MODEM); CHECK_INT(u.sess.st, OM_SS_OFF);
    CHECK_INT(g.stage, OM_GS_OFF);
    reset("WARY"); s_call = 0;                                     /* the call failed */
    go_online();
    CHECK_INT(om_call_step(), OM_STEP_PC); CHECK_INT(u.sess.st, OM_SS_OFF); CHECK(s_hangups >= 1);
    reset("WARY"); s_silent = 1;                                   /* nobody answers HELLO */
    go_online();
    frames(600);
    CHECK_INT(om_call_step(), OM_STEP_LOBBY); CHECK_INT(u.sess.st, OM_SS_OFF);
    reset("WARY"); s_caps = SB_CAPS | SB_CAP_MENU;                 /* a helper with no rooms: too old */
    go_online();
    CHECK_INT(om_call_step(), OM_STEP_LOBBY); CHECK_INT(u.sess.st, OM_SS_OFF);
    reset("WARY"); s_taken = 1;                                    /* the name is taken: the name step */
    go_online();
    CHECK_INT(u.sc, OM_SC_NAME); CHECK_INT(u.dl, OM_DL_NAME_TAKEN); CHECK_INT(g.stage, OM_GS_NAME);
    CHECK_STR(u.edit, "WARY"); CHECK_INT(u.cur, 4);                /* the keyboard starts from the taken name */
    om_onui_press(&u, OM_PK_A);
    s_taken = 0;
    strcpy(u.me, "WARY2");
    u.act.kind = OM_LA_NAME;                                       /* the name step's OK */
    frames(2);
    CHECK_INT(s_name_n, 6); CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(u.sess.st, OM_SS_ONLINE);
    CHECK_INT(g.stage, OM_GS_ONLINE);
}

static void link_lost(void)
{
    int k, c;
    reset("WARY");
    c = s_connects;
    go_online();
    CHECK_INT(s_connects - c, 1);                                  /* the press: onui's one CONNECT request */
    c = s_connects;
    s_silent = 1;                                                  /* OM_GLUE_MISSES POLLs go unanswered */
    for (k = 0; k < 2000 && u.sess.st != OM_SS_RECONNECTING; k++) frames(1);
    CHECK_INT(u.sess.st, OM_SS_RECONNECTING); CHECK_INT(u.sc, OM_SC_LOBBY);   /* the screen is kept */
    CHECK_INT(s_hangups, 1);
    s_silent = 0;
    frames(60);
    CHECK_INT(u.sess.st, OM_SS_ONLINE); CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(g.stage, OM_GS_ONLINE);
    CHECK_INT(s_dials, 2);
    s_dcd = 0; s_silent = 1;                                       /* the call drops (DCD), and redials fail */
    s_call = 0;
    frames(1200);
    s_dcd = 1; s_silent = 0;
    CHECK_INT(u.sess.st, OM_SS_OFF); CHECK_INT(u.sc, OM_SC_LIBRARY); CHECK_INT(g.stage, OM_GS_OFF);
    k = s_dials;
    frames(300);
    CHECK_INT(s_dials, k);                                         /* no more redials */
    CHECK_INT(k, 2 + OM_RECONNECT_TRIES);
    CHECK_INT(s_connects - c, 0);                                  /* ... none of them a CONNECT request: my_connect
                                                                    * gives a player's connect the card's free try */
}

static void stepping(void)
{
    int k, worst = 0, n;
    reset("WARY"); s_silent = 1;
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);       /* "Go online?" A */
    for (k = 0; k < 20 && g.stage != OM_GS_HELLO; k++) frames(1);    /* the modem, the call */
    CHECK_INT(g.stage, OM_GS_HELLO);
    s_nsent = 0;
    for (k = 0; k < 3; k++) {                                      /* HELLO's tries 1-3: one a frame */
        if ((n = step_frames()) > worst) worst = n;
        CHECK_INT(g.stage, OM_GS_HELLO); CHECK_INT(u.sess.st, OM_SS_CONNECTING);
    }
    if ((n = step_frames()) > worst) worst = n;                    /* the 4th: the step fails */
    CHECK_INT(worst, (int)g_fps + 1);
    CHECK_INT(om_call_step(), OM_STEP_LOBBY); CHECK_INT(u.sess.st, OM_SS_OFF); CHECK_INT(g.stage, OM_GS_OFF);
    CHECK_INT(s_nsent, 4);
    for (k = 0; k < s_nsent; k++) {
        CHECK_INT(s_sent[k][0], SB_T_HELLO); CHECK_INT(s_sent[k][1], s_sent[0][1]);   /* one seq */
    }
    /* online, then the helper falls silent: each POLL try a frame, resent with its seq; a POLL whose tries all go
     * unanswered is one miss, OM_GLUE_MISSES of them the link lost; the rest of the screen ran in between */
    reset("WARY");
    go_online();
    CHECK_INT(g.stage, OM_GS_ONLINE);
    s_silent = 1; s_nsent = 0; worst = 0;
    for (k = 0; k < 400 && u.sess.st == OM_SS_ONLINE; k++)
        if ((n = step_frames()) > worst) worst = n;
    CHECK_INT(u.sess.st, OM_SS_RECONNECTING);
    CHECK(worst <= 3);                                             /* a POLL never holds the screen */
    CHECK_INT(s_nsent, 2 * (int)OM_GLUE_MISSES);
    for (k = 0; k + 1 < s_nsent; k += 2) {
        CHECK_INT(s_sent[k][0], SB_T_POLL); CHECK_INT(s_sent[k + 1][1], s_sent[k][1]);   /* a try resent: its seq */
        if (k) CHECK(s_sent[k][1] != s_sent[k - 1][1]);                                  /* a new POLL: a new seq */
    }
    s_silent = 0;
}

static void prelaunch(void)
{
    uint32_t game = 1;
    /* online, in the lobby, no LOAD: no LOADING, the call kept up */
    reset("WARY");
    go_online();
    CHECK_INT(om_glue_prelaunch(&g, &game), 1);
    CHECK_INT(game, 0); CHECK_INT(s_loadings, 0); CHECK_INT(s_handovers, 1); CHECK_INT(g.stage, OM_GS_OFF);
    CHECK_INT(s_hangups, 0);                                       /* the call is the game's now */
    frames(300);
    CHECK_INT(s_polls, 1);                                         /* the link is off: no POLL after it */
    /* in a room, no LOAD: its game is not loading */
    reset("WARY");
    go_online();
    s_in_room = 1; s_room_gen++;
    frames(120);
    CHECK_INT(g.room_handle, 5);
    g.room_game = 0xAABBCCDDu;
    CHECK_INT(om_glue_prelaunch(&g, &game), 1);
    CHECK_INT(game, 0); CHECK_INT(s_loadings, 0); CHECK_INT(s_handovers, 1);
    /* the helper's LOAD wins over the room's game */
    reset("WARY");
    go_online();
    s_in_room = 1; s_room_gen++;
    frames(120);
    g.room_game = 0xAABBCCDDu;
    s_load = 1;
    frames(120);
    CHECK_INT(g.load.game, 0x12345678u);
    CHECK_INT(om_glue_prelaunch(&g, &game), 1);
    CHECK_INT(game, 0x12345678u); CHECK_INT(loading_game(), 0x12345678u);
    CHECK_INT(s_loading[4], 0);                                    /* loading, not failed */
    CHECK_INT(s_loadings_at_handover, 1);                          /* LOADING went out before the UART was let go */
    /* offline: nothing sent, nothing to hand over */
    reset("WARY");
    CHECK_INT(om_glue_prelaunch(&g, &game), 0);
    CHECK_INT(s_loadings, 0); CHECK_INT(s_handovers, 0);
}

/* a call a disc left up is re-attached with quiet, eight 0xA5 and HELLO, no hang-up and no dial. The quiet is over
 * the helper's 1.0 s, or a HELLO on a relay call goes to the peer as game data. No answer: hung up and dialled */
static void reattach(void)
{
    int k;
    reset("WARY");
    s_held = 1;
    go_online();
    frames(100);
    CHECK_INT(u.sess.st, OM_SS_ONLINE); CHECK_INT(g.stage, OM_GS_ONLINE); CHECK_INT(u.sc, OM_SC_LOBBY);
    CHECK_INT(s_dials, 0); CHECK_INT(s_hangups, 0);                /* the call kept: no ATH0, no dial */
    CHECK(s_a5 >= 8);                                              /* the marker before HELLO */
    CHECK(OM_GLUE_REATTACH_QUIET_MS >= 1000u + 200u);              /* the helper's 1.0 s and a margin */
    CHECK((int)(s_a5_at - s_modem_at) >= (int)(g_fps * OM_GLUE_REATTACH_QUIET_MS / 1000u));
    CHECK((int)(s_a5_at - s_modem_at) <= (int)(g_fps * OM_GLUE_REATTACH_QUIET_MS / 1000u) + 1);   /* and no more */
    CHECK_INT(s_hello_n, 16); CHECK(!memcmp(s_hello + 10, "AETHER", 6));
    /* nobody answers the re-attach: hung up, then the dial */
    reset("WARY");
    s_held = 1; s_silent = 1;
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);
    for (k = 0; k < 400 && !s_hangups; k++) frames(1);
    CHECK_INT(s_hangups, 1); CHECK_INT(s_dials, 0); CHECK_INT(u.sess.st, OM_SS_CONNECTING);
    s_silent = 0;
    frames(60);
    CHECK_INT(s_dials, 1); CHECK_INT(g.stage, OM_GS_ONLINE); CHECK_INT(u.sess.st, OM_SS_ONLINE);
}

/* back from a room's game: the return's picture stays (om_glue_coming_back) from the modem to the first room read, only over
 * the kept call; a wait over 5 s says what it waits for; lost, the new call is called that */
static int frames_coming_back(const char **wait)
{
    int k;
    om_glue_back(&g, &u, g_frames);
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);
    for (k = 0; k < 2000 && (!k || om_glue_coming_back(&g, g_frames, wait)); k++) frames(1);
    return k;
}

static void coming_back(void)
{
    const char *wait = 0;
    int k;
    reset("WARY");
    CHECK_INT(om_glue_coming_back(&g, g_frames, &wait), 0);        /* an ordinary start */
    s_held = 1; s_in_room = 1; s_room_gen++;
    k = frames_coming_back(&wait);
    CHECK(k > 60 && k < 300);
    CHECK_INT(s_dials, 0); CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.sess.in_room, 1);   /* no lobby in between */
    CHECK_STR(wait, "");
    reset("WARY");                                                 /* the room is gone: the lobby, with its news */
    s_held = 1;
    frames_coming_back(&wait);
    CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(u.sess.in_room, 0);
    reset("WARY");                                                 /* the call is gone: at once the connect screen */
    k = frames_coming_back(&wait);
    CHECK(k <= 3);
    CHECK_INT(u.sc, OM_SC_CONNECT); CHECK_INT(g.kept, 0); CHECK_INT(g.back, 1);
    reset("WARY");                                                 /* kept, no answer on it: a new call, and the picture never again */
    s_held = 1; s_silent = 1;
    frames_coming_back(&wait);
    s_silent = 0;
    for (k = 0; k < 200; k++) { CHECK_INT(om_glue_coming_back(&g, g_frames, &wait), 0); frames(1); }
    CHECK_INT(s_dials, 1); CHECK_INT(u.sess.st, OM_SS_ONLINE);
    reset("WARY");                                                 /* kept, and the helper does not answer */
    s_held = 1; s_silent = 1;
    om_glue_back(&g, &u, g_frames);
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);
    g.stage = OM_GS_HELLO; g.kept = 1;
    CHECK_INT(om_glue_coming_back(&g, g_frames + 4u * g_fps, &wait), 1); CHECK_STR(wait, "");
    CHECK_INT(om_glue_coming_back(&g, g_frames + 6u * g_fps, &wait), 1); CHECK(strstr(wait, "DreamPi") != 0);
    g.stage = OM_GS_ONLINE; g.first = 1;
    CHECK_INT(om_glue_coming_back(&g, g_frames + 6u * g_fps, &wait), 1); CHECK(strstr(wait, "room") != 0);
    s_silent = 0; s_held = 0; s_in_room = 0;
}

/* the 4 MB RAM cartridge: a bit of HELLO's caps (its first long after the version), only when it is in */
static uint32_t hello_said(void)
{
    return (uint32_t)s_hello[1] << 24 | (uint32_t)s_hello[2] << 16 | (uint32_t)s_hello[3] << 8 | s_hello[4];
}

static void ram_cartridge(void)
{
    uint32_t without;
    reset("WARY"); go_online();
    without = hello_said();
    CHECK_INT(without & SB_CAP_RAM4, 0); CHECK(without & SB_CAP_ROOMS);
    reset("WARY"); g.ram4 = 1; go_online();
    CHECK_INT(hello_said(), without | SB_CAP_RAM4);
}

/* the game's default delay mode, one byte after the ping limit: kept beside the room's own; an older helper sends none */
static void default_mode(void)
{
    uint32_t caps = s_caps;
    reset("WARY");
    s_caps |= SB_CAP_LINKS;
    s_ready_tail = 1; s_ms = 0; s_in_room = 1; s_room_gen++;
    go_online();
    frames(120);
    CHECK_INT(u.room.dmode, OM_DM_ADAPTIVE); CHECK_INT(u.room.dmode_def, 0xFF);
    s_default = OM_DM_EDGE; s_room_gen++;
    frames(120);
    CHECK_INT(u.room.dmode, OM_DM_ADAPTIVE); CHECK_INT(u.room.dmode_def, OM_DM_EDGE);
    CHECK_INT(u.room.dmode_fix, OM_FIX_NONE);
    s_fix = 12; s_room_gen++;
    frames(120);
    CHECK_INT(u.room.dmode_fix, 12);
    u.act.kind = OM_LA_DELAY; u.act.a = OM_DM_FIXED; u.act.b = 14;    /* the host's choice goes out with its number */
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_DELAY); CHECK_INT(s_do[s_dos - 1][1], OM_DM_FIXED); CHECK_INT(s_do[s_dos - 1][5], 14);
    s_fix = -1;
    s_default = 0xFF; s_room_gen++;
    frames(120);
    CHECK_INT(u.room.dmode_def, 0xFF);
    s_default = -1; s_ready_tail = 0; s_ms = -1; s_in_room = 0;
    s_caps = caps;
}

/* a call left up is re-attached at the speed read for it, then at 14400: never faster, the second try with its own quiet
 * and marker; no second try once the call ended. A call we dialled that answers nothing is told to the dial (c) */
static void reattach_divisor(void)
{
    int k;
    reset("GARY");                                                 /* right: one try, no re-open */
    s_held = 1; s_hint = 4; s_lock = 4;
    go_online(); frames(100);
    CHECK_INT(g.stage, OM_GS_ONLINE); CHECK_INT(s_redivs, 0); CHECK_INT(s_report_tries, 1); CHECK_INT(s_reports, 1);
    CHECK_INT(s_dials, 0); CHECK_INT(s_hangups, 0); CHECK_INT(s_drops, 0);
    reset("GARY");                                                 /* a stale 4 on a call at 8: try 2 at 8 */
    s_held = 1; s_hint = 4; s_lock = 8;
    go_online();
    for (k = 0; k < 400 && g.stage != OM_GS_ONLINE; k++) frames(1);
    CHECK_INT(g.stage, OM_GS_ONLINE); CHECK_INT(s_redivs, 1); CHECK_INT(s_redived[0], 8); CHECK_INT(s_report_tries, 2);
    CHECK_INT(s_dials, 0); CHECK_INT(s_hangups, 0); CHECK_INT(s_drops, 0);
    CHECK(s_a5 >= 8);                                              /* the marker again, at 8 */
    CHECK((int)(s_a5_at - s_redived_at) >= (int)(g_fps * OM_GLUE_REATTACH_QUIET_MS / 1000u));
    reset("GARY");                                                 /* 8 on a call at 4: never tried faster */
    s_held = 1; s_hint = 8; s_lock = 4;
    go_online();
    for (k = 0; k < 400 && !s_hangups; k++) frames(1);
    CHECK_INT(s_redivs, 0); CHECK_INT(s_drops, 1); CHECK_INT(s_hangups, 1); CHECK_INT(s_dials, 0);
    frames(60);
    CHECK_INT(s_dials, 1); CHECK_INT(g.stage, OM_GS_ONLINE); CHECK_INT(s_report_tries, 0);   /* dialled here */
    reset("GARY");                                                 /* nobody answers at either: one re-open */
    s_held = 1; s_hint = 4; s_silent = 1;
    go_online();
    for (k = 0; k < 600 && !s_hangups; k++) frames(1);
    CHECK_INT(s_redivs, 1); CHECK_INT(s_drops, 1); CHECK_INT(s_hangups, 1); CHECK_INT(s_reports, 0);
    CHECK_INT(s_silents, 0);
    for (k = 0; k < 600 && !s_silents; k++) frames(1);             /* the dialled call answers nothing either */
    CHECK_INT(s_dials, 1); CHECK_INT(s_silents, 1); CHECK_INT(s_reports, 0);
    s_silent = 0;
    reset("GARY");                                                 /* the call ended under the first try: no re-open */
    s_held = 1; s_hint = 4; s_lock = 8;
    go_online();
    s_dcd = 0;
    for (k = 0; k < 400 && !s_hangups; k++) frames(1);
    CHECK_INT(s_redivs, 0); CHECK_INT(s_hangups, 1);
    s_dcd = 1;
}

static void translate(void)
{
    sb_room_t s;
    om_room r;
    memset(&s, 0, sizeof s);
    memset(&r, 0, sizeof r);
    r.g.min_players = 3; r.g.per_saturn = 2;
    s.handle = 2; s.seats = 4; s.flags = SB_RF_PRIVATE; s.phase = SB_PH_PLAYING; s.n = 5;
    s.row[0].seat = 0; s.row[0].flags = SB_M_HOST; strcpy(s.row[0].name, "AL"); s.row[0].ping = 24;
    s.row[1].seat = 1; strcpy(s.row[1].name, "BO"); s.row[1].idx = 7;
    s.row[2].seat = 2; strcpy(s.row[2].name, "BO");               /* a second seat, the same Saturn */
    s.row[3].seat = SB_SEAT_NONE; s.row[3].line = 2; strcpy(s.row[3].name, "CY");
    s.row[4].seat = SB_SEAT_INVITED; strcpy(s.row[4].name, "DI");
    om_glue_room_of(&s, &r);
    CHECK_INT(r.n, 4); CHECK_INT(r.g.seats, 4); CHECK_INT(r.g.min_players, 3); CHECK_INT(r.g.per_saturn, 2);
    CHECK_INT(r.priv, 1); CHECK_INT(r.phase, OM_PH_PLAYING); CHECK_STR(om_room_host(&r), "AL");
    CHECK_INT(r.m[0].role, OM_RM_PLAYER); CHECK_INT(om_member_seat(&r.m[0]), 1);
    CHECK_INT(r.m[1].role, OM_RM_PLAYER); CHECK_INT(r.m[1].seats, 6); CHECK_INT(om_member_seat_count(&r.m[1]), 2);
    CHECK_INT(r.m[2].role, OM_RM_WATCHER); CHECK_INT(r.m[2].queue, 2);
    CHECK_INT(r.m[3].role, OM_RM_INVITED);
    CHECK_INT(r.m[0].st, OM_ST_PLAYING);
    CHECK_INT(r.m[0].ping, 24);                                    /* the helper's ping for the row */
    CHECK_INT(r.m[1].peer, 7);
    s.dmode = SB_DM_NONE; om_glue_room_of(&s, &r); CHECK_INT(r.dmode, OM_DM_ADAPTIVE);   /* an older helper's: adaptive */
    s.dmode = SB_DM_FIXED; om_glue_room_of(&s, &r); CHECK_INT(r.dmode, OM_DM_FIXED);
    s.dmode = SB_DM_EDGE; om_glue_room_of(&s, &r); CHECK_INT(r.dmode, OM_DM_EDGE);   /* Per player, as the page's */
    s.seats = 12; s.used = 10; om_glue_room_of(&s, &r);           /* a Bomberman room is 12, */
    CHECK_INT(r.g.seats, 10);                                      /* its game 10 seats (the rest watch or wait) */
    {   /* the head's host (its peer idx; 0 is us) names the host, whichever row comes first and whatever the rows'
         * flags say */
        sb_room_t e;
        om_room q;
        memset(&e, 0, sizeof e); memset(&q, 0, sizeof q);
        e.seats = 2; e.n = 2; e.host = 5;
        e.row[0].idx = 0; e.row[0].seat = 0; strcpy(e.row[0].name, "WARY");
        e.row[1].idx = 5; e.row[1].seat = 1; strcpy(e.row[1].name, "EMUSAT");
        om_glue_room_of(&e, &q);
        CHECK_STR(om_room_host(&q), "EMUSAT");
        e.host = 0xFF; e.row[1].flags = SB_M_HOST;                 /* the host's idx unknown: its row's flag */
        om_glue_room_of(&e, &q);
        CHECK_STR(om_room_host(&q), "EMUSAT");
        e.host = 0; e.row[1].flags = 0;                            /* we host */
        om_glue_room_of(&e, &q);
        CHECK_STR(om_room_host(&q), "WARY");
    }
}

/* a modem slow to answer AT (just hung up or powered): the connect waits on the dial step, then dials once */
static void at_waits(void)
{
    int k;
    reset("WARY");
    s_at_wait = 40;
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);
    for (k = 0; k < 30; k++) frames(1);
    CHECK_INT(g.stage, OM_GS_DIAL); CHECK_INT(s_dials, 0); CHECK_INT(u.sess.st, OM_SS_CONNECTING);
    frames(40);
    CHECK_INT(s_dials, 1); CHECK_INT(g.stage, OM_GS_ONLINE); CHECK_INT(u.sess.st, OM_SS_ONLINE);
}

/* DEBUG.INI: HELLO says SB_CAP_DEBUG, a failed step is dialled again forever, and the helper's PAD is held for its
 * fields in SGL's bit order. Without it: caps 0x208435F, and the first failure ends the connect */
static void debug_mode(void)
{
    int k;
    reset("WARY");
    g.debug = 1;
    s_call = 0;                                                    /* the call fails, again and again */
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);
    for (k = 0; k < 600; k++) frames(1);
    CHECK(s_dials > OM_RECONNECT_TRIES); CHECK_INT(u.sess.st, OM_SS_CONNECTING);
    s_call = 1;
    frames(60);
    CHECK_INT(g.stage, OM_GS_ONLINE); CHECK_INT(u.sess.st, OM_SS_ONLINE);
    CHECK_INT(s_hello[1] << 24 | s_hello[2] << 16 | s_hello[3] << 8 | s_hello[4], OM_GLUE_CAPS | SB_CAP_DEBUG | SB_CAP_UNATTENDED);
    CHECK_INT(SB_CAP_UNATTENDED, 0x00040000);                      /* the helper's CAP_UNATTENDED: never idled out */
    s_pad[0] = 1; s_pad[1] = 0x00; s_pad[2] = 0x0C; s_pad[3] = 10;   /* A+START for 10 fields */
    s_pad_due = 1;                                                 /* a helper without CAP_DEBUG: not taken */
    frames(120);
    CHECK_INT(om_glue_pad(g_frames), 0);
    s_caps |= SB_CAP_DEBUG;
    om_call_goes_over(OM_VIA_PICKED);
    u.act.kind = OM_LA_DISCONNECT; frames(1);
    CHECK_INT(om_call_via(), OM_VIA_NETLINK);                          /* the next call asks for the WiFi adapter first again */
    om_onui_init(&u, "WARY");
    go_online();
    CHECK_INT(g.stage, OM_GS_ONLINE);
    s_pad[0] = 2; s_pad_due = 1;
    for (k = 0; k < 120 && !om_glue_pad(g_frames); k++) frames(1);
    CHECK_INT(om_glue_pad(g_frames), 0x0400 | 0x0800);             /* PER_DGT_TA | PER_DGT_ST */
    frames(5);
    CHECK_INT(om_glue_pad(g_frames), 0x0C00);
    frames(6);
    CHECK_INT(om_glue_pad(g_frames), 0);                           /* its 10 fields are over */
    s_pad[0] = 3; s_pad[1] = 0x88; s_pad[2] = 0x81; s_pad[3] = 20; s_pad_due = 1;   /* R L RIGHT B */
    for (k = 0; k < 120 && !om_glue_pad(g_frames); k++) frames(1);
    CHECK_INT(om_glue_pad(g_frames), 0x0080 | 0x0008 | 0x8000 | 0x0100);   /* TR TL KR TB */
    reset("WARY");                                                 /* no DEBUG.INI */
    go_online();
    CHECK_INT(s_hello[1] << 24 | s_hello[2] << 16 | s_hello[3] << 8 | s_hello[4], OM_GLUE_CAPS);
    reset("WARY"); s_call = 0;
    go_online();
    CHECK_INT(u.sess.st, OM_SS_OFF); CHECK_INT(s_dials, 1);
}

/* a menu that loads no discs itself: HELLO says so, and no list of games goes out (the helper has its own folder) */
static void no_drive_hello(void)
{
    reset("GARY");
    g.nodrive = 1;
    om_glue_set_my_games(&g, 0, NULL);
    go_online();
    CHECK_INT(g.stage, OM_GS_ONLINE);
    CHECK_INT(s_hello[1] << 24 | s_hello[2] << 16 | s_hello[3] << 8 | s_hello[4], OM_GLUE_CAPS & ~SB_CAP_LOADS_DISCS);
    frames(1200);
    CHECK_INT(s_cnt[SB_T_MY_GAMES], 0);
}

int main(void)
{
    CHECK_STR(OM_GLUE_CODE, "7926");                               /* the helper's number: room -1, shared with switchboard */
    at_waits();
    translate();
    connect();
    failures();
    link_lost();
    stepping();
    prelaunch();
    reattach();
    coming_back();
    default_mode();
    ram_cartridge();
    reattach_divisor();
    debug_mode();
    no_drive_hello();
    return th_done("test_onnet");
}
