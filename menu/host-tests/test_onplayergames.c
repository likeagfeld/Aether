/* menu/host-tests/test_onplayergames.c -- the games on a player's card, read from the helper round the cursor while the
 * screen draws on, and the player you share no game with. BSD-3-Clause. */
#include "fake_onnet.h"

static void lobby_of(int n)
{
    int i;
    for (i = 0; i < n; i++) { sprintf(s_rname[i], "PLAYER%d", i); s_rping[i] = 40; }
    s_nrows = n;
}

static void card_open(uint8_t peer)
{
    reset("WARY");
    s_caps |= SB_CAP_PLAYER_GAMES;
    lobby_of(3);
    go_online();
    u.sc = OM_SC_LOBBY;
    memset(&u.hl, 0, sizeof u.hl);
    u.hl.kind = OM_HL_PEER; u.hl.id = peer; strcpy(u.hl.name, "PLAYER1");
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.sc, OM_SC_PLAYER);
}

static int shown_right(int cursor)
{   /* the rows the card shows: each there, with its own title and whether you have it */
    int i, top = cursor >= OM_CG_SHOWN ? cursor - OM_CG_SHOWN + 1 : 0;
    char want[25];
    for (i = top; i < top + OM_CG_SHOWN && i < g.card_games.total; i++) {
        int slot = om_cardgames_slot(&g.card_games, i);
        pg_title(want, s_pg_gen, i);
        if (slot < 0 || strcmp(g.card_games.row[slot].title, want) || g.card_games.row[slot].who != (i < s_pg_shared ? OM_CG_SHARED : i == s_pg_shared ? OM_CG_OTHER_DISC : OM_CG_THEIRS)) return 0;
    }
    return 1;
}

static void whole_list(void)
{   /* down a list of 200 and up again, a row every 8 frames: the rows showing are there, and a game is asked for about once */
    int i, blank = 0;
    card_open(11);
    s_pg_n = 200; s_pg_shared = 30;
    frames(30);
    CHECK_INT(g.card_games.state, OM_CG_READ); CHECK_INT(g.card_games.total, 200); CHECK_INT(s_pg_who, 11);
    CHECK(shown_right(0));
    for (i = 1; i < 200; i++) { u.sel = (uint8_t)(1 + i); frames(8); blank += !shown_right(i); }
    CHECK_INT(blank, 0);
    CHECK(s_pg_asks < 200 / 3);
    for (i = 199; i >= 0; i--) { u.sel = (uint8_t)(1 + i); frames(8); blank += !shown_right(i); }
    CHECK_INT(blank, 0);
    CHECK(s_pg_asks < 2 * 200 / 3);
    i = s_pg_asks; frames(300);
    CHECK_INT(s_pg_asks, i);                                       /* all there: nothing more is asked */
}

static void real_line(void)
{   /* an answer 15 frames away, 16 bytes a frame: no step waits for it, the card (the drive) is left alone
     * meanwhile, and the POLLs go on */
    int i, k, worst = 0, polls;
    card_open(11);
    s_pg_n = 60; s_pg_shared = 60;
    s_lag = 15;
    polls = s_polls;
    for (i = 0; i < 400; i++) {
        u.sel = (uint8_t)(1 + i / 20);
        if ((k = step_frames()) > worst) worst = k;
        if (g.games_asked) CHECK_INT(om_glue_quiet(&g), 0);
    }
    CHECK(worst < 15);                                             /* only the answer's own bytes, 16 a frame */
    CHECK(s_polls - polls >= 3);
    CHECK(shown_right(19));
    CHECK_INT(g.stage, OM_GS_ONLINE);
    s_lag = s_lag_from = 0;
}

static void list_not_in_yet(void)
{   /* the helper waits for that player's list: asked again each second, then shown; another list later replaces the rows */
    int asks;
    card_open(12);
    s_pg_flags = SB_F_GAMES_BUSY;
    frames(200);
    CHECK_INT(g.card_games.state, OM_CG_READING);
    CHECK(s_pg_asks >= 3 && s_pg_asks <= 5);
    s_pg_flags = 0; s_pg_n = 200; s_pg_shared = 0;
    frames(70);
    CHECK_INT(g.card_games.state, OM_CG_READ); CHECK(shown_right(0));
    s_pg_gen = 2;
    u.sel = 1 + 34; frames(60);                                    /* rows of the old list and the next page, the new one's */
    CHECK(shown_right(34));
    asks = s_pg_asks;
    u.sc = OM_SC_LOBBY; frames(200);
    CHECK_INT(s_pg_asks, asks); CHECK_INT(g.card_games.state, OM_CG_UNTOLD);
}

static void nothing_to_tell(void)
{   /* an older helper is never asked; a player with no games is asked once */
    card_open(11);
    sbc_helper_caps &= ~SB_CAP_PLAYER_GAMES;
    frames(200);
    CHECK_INT(s_pg_asks, 0); CHECK_INT(g.card_games.state, OM_CG_UNTOLD);
    card_open(11);
    frames(200);
    CHECK_INT(s_pg_asks, 1); CHECK_INT(g.card_games.state, OM_CG_READ); CHECK_INT(g.card_games.total, 0);
}

static void silent_helper(void)
{   /* no answer: the lobby's POLL finds the line dead as ever, the card asks at most once a second */
    card_open(11);
    s_pg_n = 20;
    s_silent = 1;
    frames(1500);
    CHECK(g.stage != OM_GS_ONLINE);
    s_silent = 0;
}

static void no_game_in_common(void)
{   /* STATE's bit reaches the rows; no invite from the card or the players' list goes out, the reason is said */
    om_glue_row row;
    int k, i;
    uint8_t rows[3];
    reset("WARY");
    lobby_of(3);
    s_rflags[1] = SB_R_NO_SHARED | SB_R_THEY_ASKED; s_rflags[2] = SB_R_DECLINED;
    go_online();
    for (i = 1; i <= 3; i++) { CHECK_INT(om_glue_peer(&g, "WARY", 0, i, &row), 1); CHECK_INT(row.no_shared, i == 2); }
    for (k = 0; k < 4; k++) {   /* in no room, and the host's: a new room, our room, the players' list */
        u.sess.in_room = u.is_host = (uint8_t)(k > 0);
        u.dl = OM_DL_NONE; u.back = OM_SC_LOBBY; u.sc = k == 3 ? OM_SC_PLAYERS : OM_SC_PLAYER;
        u.sel = (uint8_t)(k == 2);
        memset(&u.card, 0, sizeof u.card);
        u.card.kind = OM_HL_PEER; u.card.id = 11; u.card.no_shared = 1; strcpy(u.card.name, "PLAYER1");
        u.hl = u.card;
        memset(&u.act, 0, sizeof u.act);
        om_onui_press(&u, OM_PK_A);
        CHECK_INT(u.act.kind, OM_LA_NONE); CHECK_INT(u.inv_after, 0);
        CHECK_STR(u.dl_title, "You have no game in common");
        CHECK(u.sc != OM_SC_ROOM);
    }
    u.sess.in_room = u.is_host = 0;                                /* their room can still be joined, to watch */
    u.dl = OM_DL_NONE; u.sc = OM_SC_PLAYER; u.sel = 0; u.card.flags = OM_HLP_ROOM;
    om_onui_card_rows(&u, rows); CHECK_INT(rows[0], OM_PR_ASK);
    om_onui_press(&u, OM_PK_A); CHECK_INT(u.act.kind, OM_LA_ASKJOIN);
}

int main(void)
{
    whole_list();
    real_line();
    list_not_in_yet();
    nothing_to_tell();
    silent_helper();
    no_game_in_common();
    return th_done("test_onplayergames");
}
