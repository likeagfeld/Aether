/* menu/host-tests/test_onremove.c -- Aether Online's link: Change game when a player lacks it: "Remove NAME and play
 * it?". BSD-3-Clause. */
#include "fake_onnet.h"

/* the host picks a game a player lacks: the host is asked, nobody is moved unasked. Who lacks it is known only when
 * the helper's flags leave no doubt; Remove is KICK then GAME, the member found again by name */
static const char *lacker(int k) { const char *w = om_glue_lacker(&g, &u, k); return w ? w : "(none)"; }
static void two_room(void)
{
    reset("WARY");
    go_online();
    s_two = s_ben = 1; s_in_room = 1; s_room_gen++; s_game_real = 1; s_lack_game = 0xAAAA0002u;
    frames(120);
    CHECK_INT(u.is_host, 1); CHECK_INT(u.room.n, 2); CHECK_INT(g.room_game, 0x12345678u);
    u.sc = OM_SC_CHANGE_GAME; u.act.kind = OM_LA_GAMES;
    frames(1);
    CHECK_INT(g.n_not_all, 2); CHECK_INT(g.not_all_id[0], 0xAAAA0002u); CHECK_INT(g.someone_has, 2);
}
static void remove_and_play(void)
{
    int n0;
    two_room();
    CHECK_STR(lacker(0), "BEN");                                   /* Winter Heat: nobody else has it, BEN the only other */
    CHECK_STR(lacker(1), "(none)");                                /* Death Tank: someone else has it -- not known who */
    CHECK_STR(lacker(-1), "(none)"); CHECK_STR(lacker(2), "(none)");   /* not one of the helper's rows */
    u.is_host = 0; CHECK_STR(lacker(0), "(none)"); u.is_host = 1;  /* a guest picks no game */
    strcpy(u.room.m[2].name, "KAZ"); u.room.m[2].role = OM_RM_INVITED; u.room.n = 3;
    CHECK_STR(lacker(0), "BEN");                                   /* the invited are not in the room yet */
    u.room.m[2].role = OM_RM_WATCHER;
    CHECK_STR(lacker(0), "(none)");                                /* a third member, watching: which of the two? */
    u.room.n = 2;
    n0 = s_dos;                                                    /* asked (onnet.c missing): nothing sent */
    om_onui_remove_q(&u, lacker(0), g.not_all_id[0]);
    CHECK_INT(u.dl, OM_DL_REMOVE);
    frames(2);
    CHECK_INT(s_dos, n0);
    om_onui_press(&u, OM_PK_A);                                    /* Cancel (where the box opens): nothing sent */
    frames(2);
    CHECK_INT(s_dos, n0); CHECK_INT(s_ben, 1); CHECK_INT(u.dl, OM_DL_NONE);
    u.sc = OM_SC_CHANGE_GAME;
    om_onui_remove_q(&u, lacker(0), g.not_all_id[0]);
    om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);     /* Remove */
    frames(1);
    CHECK_INT(s_dos, n0 + 3);                                      /* the game first; refused with 23 and BEN still
                                                                    * the only other: BEN out, then the game again */
    CHECK_INT(s_do[n0][0], SB_RO_GAME); CHECK_INT(s_do[n0][5], 0x02);
    CHECK_INT(s_do[n0 + 1][0], SB_RO_KICK); CHECK_INT(s_do[n0 + 1][1], 7);
    CHECK_INT(s_do[n0 + 2][0], SB_RO_GAME);
    CHECK_INT(s_do[n0 + 2][2], 0xAA); CHECK_INT(s_do[n0 + 2][3], 0xAA); CHECK_INT(s_do[n0 + 2][5], 0x02);
    CHECK_INT(u.dl, OM_DL_NONE);                                   /* taken: nothing to say */
    frames(120);
    CHECK_INT(g.room_game, 0xAAAA0002u); CHECK_INT(u.room.n, 1); CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.sess.in_room, 1);
    s_in_room = 0; s_room_gen++;
    frames(60);
}
static void remove_gone_already(void)
{   /* BEN left by himself while the host read the question: the game alone, taken */
    int n0;
    two_room();
    om_onui_remove_q(&u, lacker(0), g.not_all_id[0]);
    s_ben = 0; s_room_gen++;
    frames(120);
    CHECK_INT(u.room.n, 1); CHECK_INT(u.dl, OM_DL_REMOVE);
    n0 = s_dos;
    om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);
    frames(1);
    CHECK_INT(s_dos, n0 + 1); CHECK_INT(s_do[n0][0], SB_RO_GAME); CHECK_INT(s_do[n0][5], 0x02);
    frames(120);
    CHECK_INT(g.room_game, 0xAAAA0002u);
    s_in_room = 0; s_room_gen++;
    frames(60);
}
static void remove_replaced(void)
{   /* who has what is read once, when Change game opens, and the room moves on: BEN (lacks Winter Heat) leaves, CAL
     * (has it) comes in. CAL is never asked about and never removed, not even by a question already on the screen */
    int n0;
    two_room();                                                    /* the helper's flags, read with BEN in the room */
    s_other = "CAL"; s_other_idx = 9; s_lack_game = 0; s_room_gen++;
    frames(120);
    CHECK_INT(u.room.n, 2); CHECK(om_room_find(&u.room, "CAL") >= 0); CHECK(om_room_find(&u.room, "BEN") < 0);
    CHECK_STR(lacker(0), "(none)");
    u.sc = OM_SC_CHANGE_GAME;
    om_onui_remove_q(&u, "CAL", g.not_all_id[0]);                         /* the question as the stale flags made it */
    CHECK_INT(u.dl, OM_DL_REMOVE);
    n0 = s_dos;
    om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);     /* Remove */
    frames(1);
    CHECK_INT(s_dos, n0 + 1);
    CHECK_INT(s_do[n0][0], SB_RO_GAME); CHECK_INT(s_do[n0][5], 0x02);
    CHECK_INT(u.dl, OM_DL_NONE);
    frames(120);
    CHECK_INT(g.room_game, 0xAAAA0002u); CHECK_INT(u.room.n, 2); CHECK(om_room_find(&u.room, "CAL") >= 0);
    /* the question names BEN, CAL took his place and lacks the game too: the helper refuses, and nobody is removed
     * (the name asked about is not in the room) */
    s_lack_game = 0xAAAA0004u;
    u.sc = OM_SC_CHANGE_GAME;
    om_onui_remove_q(&u, "BEN", g.not_all_id[1]);
    n0 = s_dos;
    om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);
    frames(1);
    CHECK_INT(s_dos, n0 + 1); CHECK_INT(s_do[n0][0], SB_RO_GAME); CHECK_INT(s_do[n0][5], 0x04);
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "Not everyone here has the game");
    CHECK_INT(s_ben, 1);
    om_onui_press(&u, OM_PK_A);
    s_in_room = 0; s_room_gen++;
    frames(60);
}
static void remove_refused(void)
{   /* the helper does not take BEN out (a game began): said, and the game is not asked for again. Refused for another
     * reason, or a third member by now: nobody removed. BEN out and still refused: the helper's refusal is shown */
    int n0;
    two_room();
    om_onui_remove_q(&u, lacker(0), g.not_all_id[0]);
    s_refuse = SB_E_PLAYING; s_refuse_op = SB_RO_KICK;
    n0 = s_dos;
    om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);
    frames(1);
    CHECK_INT(s_dos, n0 + 2); CHECK_INT(s_do[n0][0], SB_RO_GAME); CHECK_INT(s_do[n0 + 1][0], SB_RO_KICK);
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "That room is playing a game");
    CHECK_INT(s_ben, 1); CHECK_INT(g.room_game, 0x12345678u);
    om_onui_press(&u, OM_PK_A);
    s_refuse = 0; s_refuse_op = 0;
    frames(120);
    u.sc = OM_SC_CHANGE_GAME;
    om_onui_remove_q(&u, lacker(0), g.not_all_id[0]);
    s_refuse = SB_E_NOT_HOST; s_refuse_op = SB_RO_GAME;            /* not 23: no reason to remove anyone */
    n0 = s_dos;
    om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);
    frames(1);
    CHECK_INT(s_dos, n0 + 1); CHECK_INT(s_do[n0][0], SB_RO_GAME);
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "Only the host can do that"); CHECK_INT(s_ben, 1);
    om_onui_press(&u, OM_PK_A);
    s_refuse = 0; s_refuse_op = 0;
    frames(120);
    u.sc = OM_SC_CHANGE_GAME;
    om_onui_remove_q(&u, lacker(0), g.not_all_id[0]);
    strcpy(u.room.m[2].name, "KAZ"); u.room.m[2].role = OM_RM_WATCHER; u.room.n = 3;   /* KAZ came in under the question */
    n0 = s_dos;
    om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);
    frames(1);
    CHECK_INT(s_dos, n0 + 1); CHECK_INT(s_do[n0][0], SB_RO_GAME);  /* refused (BEN lacks it): which of the two? nobody */
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "Not everyone here has the game"); CHECK_INT(s_ben, 1);
    om_onui_press(&u, OM_PK_A);
    frames(120);
    CHECK_INT(u.room.n, 2);
    u.sc = OM_SC_CHANGE_GAME;
    om_onui_remove_q(&u, lacker(0), g.not_all_id[0]);
    s_refuse = SB_E_NOT_IN_GAME; s_refuse_op = SB_RO_GAME;
    n0 = s_dos;
    om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);
    frames(1);
    CHECK_INT(s_dos, n0 + 3);
    CHECK_INT(s_do[n0][0], SB_RO_GAME); CHECK_INT(s_do[n0 + 1][0], SB_RO_KICK); CHECK_INT(s_do[n0 + 2][0], SB_RO_GAME);
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "Not everyone here has the game");
    om_onui_press(&u, OM_PK_A);
    s_refuse = 0; s_refuse_op = 0;
    n0 = s_dos;                                                    /* a request with no game: nothing sent */
    u.act.kind = OM_LA_SETGAME; u.act.a = 1; u.act.b = 0;
    frames(1);
    CHECK_INT(s_dos, n0);
    s_in_room = 0; s_room_gen++;
    frames(60);
}

/* library entries 100 and 101 are the helper's first and second not-everyone game, any other none of them */
static void library_set(void)
{
    static om_sortctx s_empty;
    static om_browse s_list = { .sort = &s_empty };
    om_onpick_set(0, 0);
    om_onpick_fill(&s_list);
    g_not_all_lib[0] = 100;
    g_not_all_lib[1] = 101;
}

static void asks_the_host(void)
{
    int n0;
    library_set();
    two_room();
    n0 = s_dos;
    s_toast[0] = 0; g_title_asked = 0; g_title_missing = 0;
    CHECK_INT(pick_refused(100), 1);                                    /* Winter Heat: BEN alone lacks it -- asked */
    CHECK_INT(u.dl, OM_DL_REMOVE); CHECK_STR(u.rm, "BEN"); CHECK_INT(u.rm_game, 0xAAAA0002u);
    CHECK_STR(s_toast, ""); CHECK_INT(u.sc, OM_SC_ROOM);
    CHECK_INT(g_title_asked, 0xAAAA0002u); CHECK_INT(g_title_missing, 1);    /* its title: read once, on a quiet frame */
    frames(2);
    CHECK_INT(s_dos, n0);                                          /* nothing sent by asking */
    om_onui_press(&u, OM_PK_A);                                    /* Cancel */
    CHECK_INT(u.dl, OM_DL_NONE);
    u.sc = OM_SC_CHANGE_GAME; g_title_asked = 0; g_title_missing = 0;
    CHECK_INT(pick_refused(101), 0);                                    /* Death Tank: someone else has it -- the line, as before */
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_STR(s_toast, "Not everyone here has this game");
    CHECK_INT(u.sc, OM_SC_CHANGE_GAME); CHECK_INT(g_title_missing, 0);
    s_toast[0] = 0;
    CHECK_INT(pick_refused(7), 0); CHECK_STR(s_toast, "Not available online"); CHECK_INT(u.dl, OM_DL_NONE);
    g.not_all_id[0] = 0x12345678u;                                        /* a game whose title is known: no read asked */
    CHECK_INT(pick_refused(100), 1); CHECK_INT(u.dl, OM_DL_REMOVE); CHECK_INT(g_title_missing, 0); CHECK_INT(g_title_asked, 0);
    om_onui_press(&u, OM_PK_A);
    u.sc = OM_SC_CHANGE_GAME; u.is_host = 0; s_toast[0] = 0;       /* not the host: the line */
    CHECK_INT(pick_refused(100), 0); CHECK_INT(u.dl, OM_DL_NONE); CHECK_STR(s_toast, "BEN doesn't have this game");
    s_in_room = 0; s_room_gen++;
    frames(60);
}

int main(void)
{
    remove_and_play();
    remove_gone_already();
    remove_replaced();
    remove_refused();
    asks_the_host();
    return th_done("test_onremove");
}
