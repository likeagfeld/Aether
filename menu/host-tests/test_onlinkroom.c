/* menu/host-tests/test_onlinkroom.c -- Aether Online's link: our room as the helper tells it: its rows, news and
 * game. BSD-3-Clause. */
#include "fake_onnet.h"

static void rooms(void)
{
    static const om_ongame card[] = { { "Sega Rally Plus", 1, { 2, 2, 1 }, { 0 } } };
    static const uint32_t ids[] = { 0x12345678u };
    int i;
    reset("WARY");
    om_onui_set_card(card, 1);
    om_glue_set_games(&g, ids, 1);
    go_online();
    s_invited = 1; s_rooms_gen++;                                  /* RUDGER invites */
    frames(120);
    CHECK_INT(u.badge, 1); CHECK_INT(u.dl, OM_DL_INVITE); CHECK_STR(u.inv, "RUDGER");
    frames(240);
    CHECK_INT(u.badge, 1);                                         /* announced once */
    om_onui_press(&u, OM_PK_A);                                    /* Accept */
    frames(1);
    CHECK(s_dos >= 1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_ANSWER); CHECK_INT(s_do[s_dos - 1][1], 5); CHECK_INT(s_do[s_dos - 1][5], 1);
    s_in_room = 1; s_room_gen++;
    frames(120);
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.sess.in_room, 1); CHECK_INT(u.is_host, 0);
    CHECK_STR(om_room_host(&u.room), "RUDGER");
    i = om_room_find(&u.room, "WARY");
    CHECK(i >= 0); CHECK_INT(u.room.m[i].role, OM_RM_WATCHER); CHECK_INT(u.room.m[i].queue, 1);
    i = om_room_find(&u.room, "MAYU");
    CHECK(i >= 0); CHECK_INT(om_member_seat(&u.room.m[i]), 2);
    CHECK_INT(u.room.g.seats, 2);
    u.sel = (uint8_t)(u.room.g.seats + 0); om_onui_press(&u, OM_PK_A);   /* our place (in the line): its one action
                                                                   * at once, Watch instead (ROOM_DO 18) */
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_UNWAIT);
    om_onui_press(&u, OM_PK_A);                                    /* Join the wait line (17) */
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_WAIT);
    om_onui_press(&u, OM_PK_B); om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);   /* Leave */
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_LEAVE);
    s_in_room = 0; s_room_gen++;
    frames(120);
    u.sel = 0; u.hl.kind = OM_HL_CREATE; om_onui_press(&u, OM_PK_A);   /* New room: CREATE alone, no game */
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_CREATE); CHECK_INT(s_do[s_dos - 1][1], 0);
    CHECK_INT(u.nogame, 1);
    u.act.kind = OM_LA_CREATE; u.act.b = 0;                       /* a card row's game (Host online): CREATE, GAME */
    frames(1);
    CHECK_INT(s_do[s_dos - 2][0], SB_RO_CREATE);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_GAME);
    CHECK_INT(s_do[s_dos - 1][2], 0x12); CHECK_INT(s_do[s_dos - 1][5], 0x78);   /* the game's id */
    u.nogame = 0;                                                  /* (this fake helper sends no ROOM for it) */
    u.act.kind = OM_LA_DELAY; u.act.a = OM_DM_BREAKS;              /* the host's Input delay: ROOM_DO 16 */
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_DELAY); CHECK_INT(s_do[s_dos - 1][1], SB_DM_BREAKS);
    u.sel = 1; om_onui_press(&u, OM_PK_A);                         /* P2 open: A Take seat P2: SEAT 1, us */
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_SEAT); CHECK_INT(s_do[s_dos - 1][1], 1); CHECK_INT(s_do[s_dos - 1][5], 0);
    om_onui_press(&u, OM_PK_ST);
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_START);
    u.act.kind = OM_LA_INVITE; u.act.a = 0; u.act.b = 9;           /* the player's peer idx goes as it is */
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_INVITE); CHECK_INT(s_do[s_dos - 1][1], 9);
    u.act.kind = OM_LA_JOIN; u.act.a = 3; u.act.b = 1;             /* join room 3 to watch: one JOIN with b 1 (the
                                                                   * audit's B2: a JOIN, then SEAT none, was seated) */
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_JOIN); CHECK_INT(s_do[s_dos - 1][1], 3); CHECK_INT(s_do[s_dos - 1][5], 1);
    s_load = 1;                                                    /* the helper: mount it */
    frames(120);
    CHECK_INT(g.load.game, 0x12345678); CHECK_STR(g.load.title, "SEGA RALLY");
}

/* after a room's game (onnet.c sets back when Aether boots from it): Online opens on our room, not the lobby; not in a
 * room any more: the lobby; back is used once */
static void back_to_room(void)
{
    int i;
    reset("WARY");
    s_in_room = 1; s_room_gen++;
    g.back = 1;
    go_online();
    frames(120);
    CHECK_INT(u.sess.in_room, 1); CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(g.back, 0);
    reset("WARY");                                                 /* a plain redial in a room the helper held: asked,
                                                                    * never dropped in */
    s_in_room = 1; s_room_gen++;
    go_online();
    frames(120);
    CHECK_INT(u.sess.in_room, 1); CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(u.dl, OM_DL_REJOIN);
    om_onui_press(&u, OM_PK_A);                                    /* Rejoin */
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.dl, OM_DL_NONE);
    reset("WARY");
    s_in_room = 1; s_room_gen++;
    go_online();
    frames(120);
    CHECK_INT(u.dl, OM_DL_REJOIN);
    om_onui_press(&u, OM_PK_RIGHT); om_onui_press(&u, OM_PK_A);     /* Leave it: the room left, the next one hosts */
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_LEAVE); CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY);
    s_in_room = 0; s_room_gen++;
    frames(60);
    reset("WARY");                                                 /* back after a start that ended: the room, and the
                                                                    * helper's news that says why */
    s_in_room = 1; s_room_gen++; s_news = "Cancelled by the host";
    g.back = 1;
    go_online();
    frames(120);
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "Cancelled by the host");
    s_news = ""; s_room_gen++;                                     /* the helper's news runs out behind the open box */
    frames(120);
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "Cancelled by the host");
    s_silent = 1;                                                  /* nor does a redial take them */
    for (i = 0; i < 3600 && u.sess.st == OM_SS_ONLINE; i++) frames(1);
    CHECK_INT(u.sess.st, OM_SS_RECONNECTING);
    s_silent = 0;
    frames(20 * 60);
    CHECK_INT(u.sess.st, OM_SS_ONLINE); CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "Cancelled by the host");
    s_news = "Cancelled by the host";
    om_onui_press(&u, OM_PK_A);
    reset("WARY");                                                 /* the same, an invite already waiting: the news
                                                                    * first, then the invite */
    s_in_room = 1; s_room_gen++; s_invited = 1; s_rooms_gen++;
    g.back = 1;
    go_online();
    frames(120);
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "Cancelled by the host");
    CHECK_INT(u.badge, 1);
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.dl, OM_DL_INVITE); CHECK_STR(u.dl_line, "RUDGER");
    om_onui_press(&u, OM_PK_B);                                    /* Decline */
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.badge, 0);
    s_invited = 0; s_rooms_gen++;
    s_news = "";
    reset("WARY");                                                 /* back, but the room is gone: the lobby */
    s_room_gen++;
    g.back = 1;
    go_online();
    frames(120);
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(g.back, 0);
}

/* the room's news while we are in it (host changed, start cancelled, someone left): on the room's head for
 * OM_GLUE_NEWS_S, each new one (news_seq) once, never a dialog; back from a game with a dialog open: on the head */
static void room_news(void)
{
    reset("WARY");
    s_in_room = 1; s_room_gen++;
    g.back = 1;                                                    /* on the room at once */
    go_online();
    frames(120);
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.news_n, 0); CHECK_INT(u.dl, OM_DL_NONE);
    s_news = "R11 left - BOT6 is host now"; s_news_seq = 2; s_room_gen++;
    frames(91);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK(u.news_n > 0); CHECK_STR(u.news, "R11 left - BOT6 is host now");
    frames((int)(g_fps * OM_GLUE_NEWS_S));
    CHECK_INT(u.news_n, 0);                                        /* gone after its seconds */
    s_room_gen++;                                                  /* the same news again: not shown again */
    frames(91);
    CHECK_INT(u.news_n, 0);
    s_news = "R11 left - BOT6 is host now"; s_news_seq = 3; s_room_gen++;   /* the same words, a new event: shown */
    frames(91);
    CHECK(u.news_n > 0);
    u.dl = OM_DL_HELP;                                             /* over a dialog: the head, the dialog kept */
    s_news = "Cancelled by the host"; s_news_seq = 4; s_room_gen++;
    frames(91);
    CHECK_INT(u.dl, OM_DL_HELP); CHECK_STR(u.news, "Cancelled by the host");
    u.dl = OM_DL_NONE;
    reset("WARY");                                                 /* back from a game with a dialog open: not lost */
    s_in_room = 1; s_room_gen++;
    g.back = 1;
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);       /* go_online's presses, a dialog open before its reads */
    u.dl = OM_DL_HELP;
    frames(140);
    CHECK_INT(u.dl, OM_DL_HELP); CHECK(u.news_n > 0); CHECK_STR(u.news, "Cancelled by the host");
    s_news = ""; s_in_room = 0; s_room_gen++;                      /* out of that room: its news isn't the next one's */
    frames(91);
    CHECK_INT(u.news_n, 0); CHECK_STR(u.news, "");
    u.dl = OM_DL_NONE;
    s_news_seq = 1;
}

/* an idle player (SB_W_IDLE: in the lobby, untouched 2 min) is in the lobby, not in a room */
static void idle_is_in_the_lobby(void)
{
    om_glue_row r;
    int i, lobby = 0;
    reset("WARY");
    go_online();
    g.state.n = 1;
    g.state.peer[0].idx = 5; strcpy(g.state.peer[0].name, "RT12"); g.state.peer[0].where = SB_W_IDLE;
    CHECK_INT(om_glue_peer(&g, u.me, 0, 1, &r), 1);
    CHECK_STR(r.name, "RT12");
    CHECK_INT(r.where, OM_HLP_LOBBY);                              /* idle: in the lobby */
    for (i = 0; i < 30; i++) lobby += om_glue_peer(&g, u.me, 0, i, &r) && r.where == OM_HLP_LOBBY;
    CHECK_INT(lobby, om_glue_players(&g));                         /* nobody in a room: every counted player listed */
}

/* every where the helper sends has its own place; a gone peer is not listed, an offline one is but is not counted */
static void every_where_has_its_place(void)
{
    static const struct { uint8_t where; int place; } want[] = {
        { SB_W_CONNECTING, OM_HLP_LOBBY }, { SB_W_MENU, OM_HLP_LOBBY }, { SB_W_IDLE, OM_HLP_LOBBY },
        { SB_W_WITH_ME, OM_HLP_PLAYING }, { SB_W_WITH_OTHER, OM_HLP_PLAYING }, { SB_W_AWAY, OM_HLP_OFFLINE },
        { SB_W_SWITCHING, OM_HLP_LOADING }, { SB_W_LOADING, OM_HLP_LOADING }, { SB_W_RETURNING, OM_HLP_RETURNING },
        { SB_W_RECONNECTING, OM_HLP_RECONNECTING }, { SB_W_OFFLINE, OM_HLP_OFFLINE }, { SB_W_LOST, OM_HLP_OFFLINE },
        { SB_W_IN_ROOM, OM_HLP_ROOM },
    };
    om_glue_row r;
    unsigned k;
    int i, listed;
    for (k = 0; k < sizeof want / sizeof want[0]; k++) {
        reset("WARY");
        go_online();
        g.state.n = 1;
        g.state.peer[0].idx = 5; strcpy(g.state.peer[0].name, "RT12"); g.state.peer[0].where = want[k].where;
        CHECK_INT(om_glue_peer(&g, u.me, 0, 1, &r), 1);
        CHECK_INT(r.where, want[k].place);
    }
    reset("WARY");
    go_online();
    g.state.n = 3;                                                 /* one offline, one gone, one in the lobby */
    g.state.peer[0].idx = 5; strcpy(g.state.peer[0].name, "OFF"); g.state.peer[0].where = SB_W_OFFLINE;
    g.state.peer[1].idx = 6; strcpy(g.state.peer[1].name, "GONE"); g.state.peer[1].where = SB_W_GONE;
    g.state.peer[2].idx = 7; strcpy(g.state.peer[2].name, "RT12"); g.state.peer[2].where = SB_W_MENU;
    CHECK_INT(om_glue_peer(&g, u.me, 0, 1, &r), 1);
    CHECK_STR(r.name, "OFF"); CHECK_INT(r.where, OM_HLP_OFFLINE);
    CHECK_INT(om_glue_peer(&g, u.me, 0, 2, &r), 1);
    CHECK_STR(r.name, "RT12");
    CHECK_INT(om_glue_peer(&g, u.me, 0, 3, &r), 0);
    for (i = listed = 0; i < 30; i++) listed += om_glue_peer(&g, u.me, 0, i, &r);
    CHECK_INT(listed, 3);
    CHECK_INT(om_glue_players(&g), 2);                             /* "Online · 2": us and RT12 */
    g.rooms.n = 1;                                                 /* in a room: its host named from ROOMS (handle) */
    g.rooms.room[0].handle = 9; strcpy(g.rooms.room[0].host_name, "RUDGER");
    g.state.peer[2].where = SB_W_IN_ROOM; g.state.peer[2].game = 9;
    CHECK_INT(om_glue_peer(&g, u.me, 0, 2, &r), 1);
    CHECK_INT(r.where, OM_HLP_ROOM); CHECK_STR(r.host ? r.host : "", "RUDGER"); CHECK_INT(r.game, 0);
}

/* a room row's status byte sets its member's state, so its seat's dot */
static void go_online_again(void)
{
    reset("ANNA");                                                 /* (every cap) */
    s_phase = SB_PH_PLAYING;
    go_online();
    s_in_room = 1; s_room_gen++;
    frames(120);
}
static void room_rows_carry_state(void)
{
    static const struct { uint8_t where; int st; } want[] = {
        { SB_W_OFFLINE, OM_ST_OFFLINE }, { SB_W_LOST, OM_ST_OFFLINE }, { SB_W_AWAY, OM_ST_OFFLINE },
        { SB_W_LOADING, OM_ST_LOADING }, { SB_W_SWITCHING, OM_ST_LOADING }, { SB_W_RETURNING, OM_ST_RETURNING },
        { SB_W_IN_ROOM, OM_ST_NOT_READY }, { SB_W_WITH_OTHER, OM_ST_PLAYING } };
    int i;
    reset("ANNA");
    go_online();
    s_mayu_where = SB_W_RECONNECTING | SB_W_UPDATE | SB_W_CANT_START;
    s_in_room = 1; s_room_gen++;
    frames(120);
    CHECK_INT(u.sess.in_room, 1);
    i = om_room_find(&u.room, "MAYU");
    CHECK_INT(i >= 0, 1);
    if (i >= 0) CHECK_INT(u.room.m[i].st, OM_ST_RECONNECTING);
    for (unsigned k = 0; k < sizeof want / sizeof want[0]; k++) {
        for (int bit = 0; bit <= 0xC0; bit += 0x40) {    /* the reserved status bits change nothing */
            s_mayu_where = (uint8_t)(want[k].where | bit); s_room_gen++;
            frames(120);
            if (i >= 0) CHECK_INT(u.room.m[i].st, want[k].st);
        }
    }
    reset("ANNA");                                                 /* an older helper: read as ever, no status */
    s_caps &= ~SB_CAP_ROOM_STATUS;
    s_mayu_where = SB_W_OFFLINE;
    go_online();
    s_in_room = 1; s_room_gen++;
    frames(120);
    CHECK_INT(u.room.n, 3);
    i = om_room_find(&u.room, "MAYU");
    CHECK_INT(i >= 0, 1);
    if (i >= 0) { CHECK_INT(u.room.m[i].st, OM_ST_NOT_READY); CHECK_INT(u.room.m[i].seats, 2); }
    s_phase = SB_PH_PLAYING; s_room_gen++;
    frames(120);
    if (i >= 0) CHECK_INT(u.room.m[i].st, OM_ST_PLAYING);          /* the room plays: so does its seat */
    s_caps |= SB_CAP_ROOM_STATUS; s_mayu_where = SB_W_IN_ROOM;     /* a new one says who does not */
    go_online_again();
    if (i >= 0) CHECK_INT(u.room.m[i].st, OM_ST_NOT_READY);
    s_phase = SB_PH_IDLE;
    s_mayu_where = SB_W_IN_ROOM;
}

static void lobby_self_and_ready(void)
{
    om_glue_row r;
    int i, n = 0;
    reset("WARY");
    go_online();
    CHECK_INT(om_glue_peer(&g, u.me, 0, 0, &r), 1);
    CHECK_STR(r.name, "WARY"); CHECK_INT(r.where, OM_HLP_LOBBY); CHECK_INT(r.idx, 0);   /* we come first */
    g.state.n = 2;
    g.state.peer[0].idx = 4; strcpy(g.state.peer[0].name, "JOE"); g.state.peer[0].where = SB_W_MENU;
    g.state.peer[1].idx = 7; strcpy(g.state.peer[1].name, "MAYU"); g.state.peer[1].where = SB_W_LOADING;
    for (i = 0; i < 30; i++) n += om_glue_peer(&g, u.me, 1, i, &r);
    CHECK_INT(n, om_glue_players(&g));                             /* the rows agree with the count */
    om_glue_peer(&g, u.me, 1, 0, &r); CHECK_INT(r.where, OM_HLP_ROOM);
    om_glue_peer(&g, u.me, 1, 2, &r); CHECK_STR(r.name, "MAYU"); CHECK_INT(r.where, OM_HLP_LOADING); CHECK_INT(r.idx, 7);
    s_in_room = 1; s_room_gen++;                                   /* in RUDGER's room: MAYU on P2 */
    frames(120);
    CHECK_INT(u.sess.in_room, 1);
    i = om_room_find(&u.room, "MAYU");
    om_room_set_ready(&u.room, "MAYU", 1);
    CHECK_INT(u.room.m[i].st, OM_ST_READY);
    s_room_gen++;                                                  /* the room again from the helper */
    frames(120);
    i = om_room_find(&u.room, "MAYU");
    CHECK(i >= 0); CHECK_INT(u.room.m[i].st, OM_ST_READY);         /* still ready */
    om_room_set_ready(&u.room, "MAYU", 0);
    s_room_gen++;
    frames(120);
    CHECK_INT(u.room.m[om_room_find(&u.room, "MAYU")].st, OM_ST_NOT_READY);
}

/* a room we were taken out of is left, and a refusal is said */
static void left_and_refused(void)
{
    reset("WARY");
    go_online();
    s_in_room = 1; s_room_gen++;                                   /* in RUDGER's room */
    frames(120);
    CHECK_INT(u.sess.in_room, 1);
    u.sc = OM_SC_ROOM; u.sel = 0;                                  /* on its screen */
    s_in_room = 0; s_room_gen++;                                   /* removed, or the room closed: no room now */
    frames(120);
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY);
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "You're no longer in the room");
    om_onui_press(&u, OM_PK_A);
    s_note = SB_E_PRIVATE;                                         /* a JOIN, refused by the host */
    u.sel = 1; u.hl.kind = OM_HL_ROOM; u.hl.id = 5; strcpy(u.hl.name, "RUDGER"); u.sc = OM_SC_LOBBY;
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);        /* Play */
    CHECK_INT(u.sess.in_room, 1);
    s_room_gen++;
    frames(120);
    CHECK_INT(u.sess.in_room, 0); CHECK_STR(u.dl_title, "That room is by invite only");
    om_onui_press(&u, OM_PK_A);
    s_room_gen++;                                                  /* the same note again (kept 10 s): no second dialog */
    frames(60);
    CHECK_INT(u.dl, OM_DL_NONE);
    s_note = 0;
    s_in_room = 1; s_room_gen++;
    frames(120);
    CHECK_INT(u.sess.in_room, 1);                                  /* (the ROOM put us in) */
    u.sc = OM_SC_ROOM; u.is_host = 1;
    s_refuse = SB_E_NOBODY;                                        /* Start refused */
    om_onui_press(&u, OM_PK_ST);
    frames(2);
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "Not enough players have the game");
    om_onui_press(&u, OM_PK_A);
    frames(2);
    u.sc = OM_SC_ROOM; u.is_host = 1;
    s_refuse = SB_E_NOT_IN_GAME;                                   /* a seat without the game */
    om_onui_press(&u, OM_PK_ST);
    frames(2);
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "Not everyone here has the game");
    s_refuse = 0;
    om_onui_press(&u, OM_PK_A);
    /* a Per player start with a member whose DreamPi or PC is too old (the helper's code 29): its own words, and the
     * room's news, which names the player, is still there to read after a box left open longer than the news' seconds */
    frames(2);
    u.sc = OM_SC_ROOM; u.is_host = 1;
    s_refuse = 29;
    om_onui_press(&u, OM_PK_ST);
    frames(2);
    CHECK_INT(u.dl, OM_DL_CANT_JOIN);
    CHECK_STR(u.dl_title, OM_ONUI_OLD_HELPER); CHECK_STR(u.dl_line, OM_ONUI_OLD_HELPER_2);
    s_refuse = 0;
    s_news = "Per player: update BOT6's helper"; s_news_seq = 77; s_room_gen++;
    frames(91 + 2 * (int)(g_fps * OM_GLUE_NEWS_S));
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.news, "Per player: update BOT6's helper");
    CHECK(u.news_n + 2u >= g_fps * OM_GLUE_NEWS_S);               /* not run out behind the box */
    om_onui_press(&u, OM_PK_A);                                    /* OK */
    CHECK_INT(u.dl, OM_DL_NONE);
    frames(30);
    CHECK(u.news_n > 0);
    frames((int)(g_fps * OM_GLUE_NEWS_S));
    CHECK_INT(u.news_n, 0);                                        /* and gone after its seconds, as any news */
    s_news = ""; s_news_seq = 1;
    s_in_room = 0; s_room_gen++;
    frames(60);
}

/* Change game: the link's list is the room's games everyone has, row 0 the room's own; picking a row sends ROOM_DO
 * GAME with its id, picking the room's own sends nothing, and the room stays */
static void change_game(void)
{
    int n0;
    reset("WARY");
    go_online();
    s_in_room = 1; s_room_gen++;
    frames(120);
    CHECK_INT(g.room_game, 0x12345678u);                                 /* the room plays Sega Rally */
    u.sc = OM_SC_CHANGE_GAME; u.is_host = 1;                       /* onnet.c asks GAMES with the list shown */
    u.act.kind = OM_LA_GAMES;
    n0 = g.games_gen;
    frames(1);
    CHECK_INT(g.games_gen, n0 + 1);
    CHECK_INT(g.n_games, 3);                                        /* not Winter Heat: not everyone has it */
    CHECK_INT(g.game_id[0], 0x12345678u); CHECK_INT(g.game_id[1], 0xAAAA0001u); CHECK_INT(g.game_id[2], 0xAAAA0003u);
    CHECK_INT(u.sc, OM_SC_CHANGE_GAME); CHECK_INT(u.n_games, 3); CHECK_INT(u.dl, OM_DL_NONE);
    CHECK_INT(g.n_not_all, 2); CHECK_INT(g.not_all_id[0], 0xAAAA0002u); CHECK_INT(g.not_all_id[1], 0xAAAA0004u);   /* ours, not everyone's */
    CHECK_INT(g.someone_has, 2);                                          /* Death Tank: someone else has it */
    {   /* who lacks it: Winter Heat, nobody else (the room's RUDGER and MAYU); Death Tank, not said who; not listed */
        char t[64];
        CHECK_STR(om_glue_missing(&g, &u, 0, t, sizeof t), "RUDGER, MAYU don't have this game");
        CHECK_STR(om_glue_missing(&g, &u, 1, t, sizeof t), "Not everyone here has this game");
        CHECK_STR(om_glue_missing(&g, &u, -1, t, sizeof t), "Not available online");   /* not in the helper's list */
        CHECK_STR(om_glue_missing(&g, &u, 2, t, sizeof t), "Not available online");
        CHECK_STR(om_glue_missing(&g, &u, 0, t, 32), "Not everyone here has this game");   /* no room for the names */
        CHECK(om_glue_lacker(&g, &u, 0) == 0);                     /* two others lack it: nobody to ask about (the
                                                                    * helper names them only in its news) */
        CHECK(om_glue_lacker(&g, &u, 1) == 0);
    }
    n0 = s_dos;
    u.sel = 2; om_onui_press(&u, OM_PK_A);                          /* the library's A on Bomberman (onnet.c room_pick) */
    frames(1);
    CHECK_INT(s_dos, n0 + 1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_GAME);
    CHECK_INT(s_do[s_dos - 1][2], 0xAA); CHECK_INT(s_do[s_dos - 1][5], 0x03);   /* Bomberman's id */
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.sess.in_room, 1);
    u.sc = OM_SC_CHANGE_GAME; u.act.kind = OM_LA_GAMES;
    frames(1);
    n0 = s_dos;
    u.sel = 0; om_onui_press(&u, OM_PK_A);                          /* the room's own: nothing sent */
    frames(1);
    CHECK_INT(s_dos, n0); CHECK_INT(u.sc, OM_SC_ROOM);
    u.act.kind = OM_LA_SETGAME; u.act.b = 0;                          /* row 0 from the link's side too */
    frames(1);
    CHECK_INT(s_dos, n0);
    s_in_room = 0; s_room_gen++;
    frames(60);
}

static void lists_from_the_helper(void)
{
    in_rudgers_room();
    g.state.n = 1;
    g.state.peer[0].idx = 7; strcpy(g.state.peer[0].name, "BEN");
    g.state.peer[0].where = SB_W_IN_ROOM; g.state.peer[0].game = 9;
    g.rooms.n = 2;
    memset(g.rooms.room, 0, 2 * sizeof g.rooms.room[0]);
    g.rooms.room[0].handle = 5; g.rooms.room[0].flags = SB_RF_MINE; strcpy(g.rooms.room[0].host_name, "RUDGER");
    g.rooms.room[1].handle = 9; g.rooms.room[1].flags = SB_RF_PLAYING; strcpy(g.rooms.room[1].host_name, "CARA");
    lobby_fill();
    CHECK_INT(g_on_lobby.nr, 2); CHECK_INT(g_on_lobby.np, 2);
    CHECK_INT(g_on_lobby.r[0].flags, OM_ODR_MINE); CHECK_INT(g_on_lobby.r[1].flags, OM_ODR_PLAYING);   /* ours marked, theirs not */
    CHECK_STR(g_on_lobby.p[0].host ? g_on_lobby.p[0].host : "", "RUDGER");
    CHECK_STR(g_on_lobby.p[1].name, "BEN"); CHECK_INT(g_on_lobby.p[1].where, OM_ODP_ROOM);
    CHECK_STR(g_on_lobby.p[1].host ? g_on_lobby.p[1].host : "", "CARA");
    /* the helper gives every room 12 places and tells a game's own seats only for our own room: other rooms' seats
     * read 0, "not known", unless its WELCOME says ROOMS has the game's (OM_GLUE_CAP_SEATS, a stand-in bit) */
    g.rooms.room[1].seats = 12; g.rooms.room[1].taken = 3;
    lobby_fill();
    CHECK_INT(g_on_lobby.r[1].seats, 0); CHECK_INT(g_on_lobby.r[1].taken, 0);
    sbc_helper_caps |= OM_GLUE_CAP_SEATS;
    g.rooms.room[1].seats = 4; g.rooms.room[1].taken = 3;
    lobby_fill();
    CHECK_INT(g_on_lobby.r[1].seats, 4); CHECK_INT(g_on_lobby.r[1].taken, 3);
    sbc_helper_caps &= ~OM_GLUE_CAP_SEATS;
    CHECK(g_on_lobby.pick == 0);                                          /* no question open: no title asked for */
    u.dl = OM_DL_REMOVE; u.rm_game = 0x12345678u;                  /* the host's question: its game's title */
    lobby_fill();
    CHECK_STR(g_on_lobby.pick ? g_on_lobby.pick : "(null)", "Sega Rally");
    u.dl = OM_DL_NONE;
}

int main(void)
{
    lists_from_the_helper();
    change_game();
    left_and_refused();
    lobby_self_and_ready();
    idle_is_in_the_lobby();
    every_where_has_its_place();
    room_rows_carry_state();
    rooms();
    back_to_room();
    room_news();
    return th_done("test_onlinkroom");
}
