/* menu/host-tests/test_onui.c -- Aether Online: the screen flow against the canvas. BSD-3-Clause. */
#include "th.h"
#include "onui.h"
#include "onlink.h"
#include "onlink_fake.h"

static void ev(om_onui *u, uint8_t kind, uint8_t step)
{
    om_lev e;
    memset(&e, 0, sizeof e);
    e.kind = kind; e.step = step;
    om_onui_event(u, &e);
}

static const om_ongame k_card[] = {
    { "Bomberman", 1, { 10, 2, 1 }, { 0 } },
    { "Sega Rally Plus", 2, { 2, 2, 1 }, { "USA", "Japan", 0 } },
};

static void go_online(void)
{
    om_onui u;
    om_onui_init(&u, "");                                         /* first time: no name yet */
    CHECK_INT(u.sc, OM_SC_LIBRARY); CHECK_INT(u.sel, 0);          /* F1.1: the Online row is first */
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.dl, OM_DL_GO_ONLINE);                             /* F1.2 "Go online?" */
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.sc, OM_SC_CONNECT); CHECK_INT(u.sess.st, OM_SS_CONNECTING);
    ev(&u, OM_LE_STEP_OK, OM_STEP_MODEM); ev(&u, OM_LE_STEP_OK, OM_STEP_PC); ev(&u, OM_LE_STEP_OK, OM_STEP_LOBBY);
    CHECK_INT(u.sc, OM_SC_NAME);                                  /* F1.4: first time only */
    ev(&u, OM_LE_NAME_TAKEN, 0);
    CHECK_INT(u.dl, OM_DL_NAME_TAKEN);
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_NAME);
    ev(&u, OM_LE_STEP_OK, OM_STEP_NAME);
    CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(u.sess.st, OM_SS_ONLINE);   /* F1.5 */
    om_onui_press(&u, OM_PK_B);
    CHECK_INT(u.sc, OM_SC_LIBRARY); CHECK_INT(u.sess.st, OM_SS_ONLINE); /* F2.b5: B = library, still online */
    CHECK_INT(om_onui_launch(&u, OM_LK_NORMAL), 0);
    CHECK_INT(u.dl, OM_DL_DISCONNECT_TO_PLAY);                    /* F2.b8 */
    om_onui_press(&u, OM_PK_B);                                    /* Cancel */
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sess.st, OM_SS_ONLINE);
    u.sel = 0; om_onui_press(&u, OM_PK_A);                         /* the Online row while online: the Lobby */
    CHECK_INT(u.sc, OM_SC_LOBBY);
    memset(&u.act, 0, sizeof u.act);
    om_onui_press(&u, OM_PK_C);
    CHECK_INT(u.dl, OM_DL_DISCONNECT);                            /* F2.b6 */
    CHECK_INT(u.dl_sel, 1);                                       /* on Cancel: A keeps you online */
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sess.st, OM_SS_ONLINE); CHECK_INT(u.act.kind, OM_LA_NONE);
    om_onui_press(&u, OM_PK_C); om_onui_press(&u, OM_PK_LEFT);
    CHECK_INT(u.dl_sel, 0);
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.sc, OM_SC_LIBRARY); CHECK_INT(u.sess.st, OM_SS_OFF);    /* F2.b7 */
    om_onui_init(&u, "GARY");                                     /* named: no name step; a failed step */
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);
    ev(&u, OM_LE_STEP_OK, OM_STEP_MODEM); ev(&u, OM_LE_STEP_FAIL, OM_STEP_PC);
    CHECK_INT(u.sc, OM_SC_CONNECT); CHECK_INT(u.check_step, OM_STEP_PC); CHECK_INT(u.sess.st, OM_SS_OFF);
    om_onui_press(&u, OM_PK_B);
    CHECK_INT(u.sc, OM_SC_LIBRARY);                               /* F1.b2: back, offline */
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_B);  /* cancel while connecting */
    CHECK_INT(u.sc, OM_SC_LIBRARY); CHECK_INT(u.sess.st, OM_SS_OFF);    /* F1.b3 */
    CHECK_INT(om_onui_launch(&u, OM_LK_CLASSIC), 1);              /* offline: a classic game launches */
}

static void rooms(void)
{
    om_onui u;
    om_onui_set_card(k_card, 2);
    om_onui_init(&u, "GARY");
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);
    ev(&u, OM_LE_STEP_OK, OM_STEP_MODEM); ev(&u, OM_LE_STEP_OK, OM_STEP_PC); ev(&u, OM_LE_STEP_OK, OM_STEP_LOBBY);
    CHECK_INT(u.sc, OM_SC_LOBBY);
    u.sel = 0; om_onui_press(&u, OM_PK_A);                         /* "Create a room": the Rooms list (F3.1) */
    CHECK_INT(u.sc, OM_SC_ROOMS); CHECK_INT(u.sel, 0);
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.sc, OM_SC_PICK_GAME);
    om_onui_press(&u, OM_PK_A);                                    /* a game with one version: no version step */
    CHECK_INT(u.sc, OM_SC_ROOM_SETTINGS);
    om_onui_press(&u, OM_PK_B);
    CHECK_INT(u.sc, OM_SC_PICK_GAME);
    u.sel = 1; om_onui_press(&u, OM_PK_A);                         /* row 1: two versions on the test card, no version
                                                                   * step (one online version a game: ONLINE.IDX) */
    CHECK_INT(u.sc, OM_SC_ROOM_SETTINGS);
    om_onui_press(&u, OM_PK_ST);                                   /* Start = open the room */
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.is_host, 1); CHECK_INT(u.sess.in_room, 1);
    CHECK_STR(om_room_host(&u.room), "GARY");
    om_onui_press(&u, OM_PK_X);
    CHECK_INT(u.sc, OM_SC_PLAYERS);                                /* host X = Invite: the player list */
    om_onui_press(&u, OM_PK_B);
    CHECK_INT(u.sc, OM_SC_ROOM);
    om_onui_press(&u, OM_PK_B);
    CHECK_INT(u.dl, OM_DL_LEAVE_ROOM); CHECK_INT(u.dl_sel, 1);    /* F3.b3: on Stay */
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.dl, OM_DL_NONE);     /* stayed */
    om_onui_press(&u, OM_PK_B); om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(u.sess.in_room, 0);
}

static void events(void)
{
    om_onui u;
    om_lev e;
    om_onui_init(&u, "GARY");
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);
    ev(&u, OM_LE_STEP_OK, OM_STEP_MODEM); ev(&u, OM_LE_STEP_OK, OM_STEP_PC); ev(&u, OM_LE_STEP_OK, OM_STEP_LOBBY);
    om_onui_press(&u, OM_PK_B);                                    /* in the library, online */
    memset(&e, 0, sizeof e); e.kind = OM_LE_INVITE; strcpy(e.who, "RUDGER"); strcpy(e.room, "RUDGER");
    om_onui_event(&u, &e);
    CHECK_INT(u.badge, 1); CHECK_INT(u.sc, OM_SC_LIBRARY); CHECK_INT(u.dl, OM_DL_NONE);   /* F6.1: toast + badge only */
    u.sel = 0; om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.dl, OM_DL_INVITE);                                 /* F6.2 from the Online row */
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.badge, 0); CHECK_INT(u.is_host, 0);
    om_onui_press(&u, OM_PK_R);
    CHECK_INT(u.dl, OM_DL_HELP); CHECK(u.dl_line != 0);           /* Glossary G.1: the term (its line: TERMS.TXT's) */
    CHECK_STR(u.dl_title, "Seat");                                 /* a guest not ready: its seat */
    om_onui_press(&u, OM_PK_R);
    CHECK_INT(u.dl, OM_DL_NONE);
    ev(&u, OM_LE_LINK_LOST, 0);
    CHECK_INT(u.sess.st, OM_SS_RECONNECTING); CHECK_INT(u.sc, OM_SC_ROOM);   /* F9.b2: seat held */
    ev(&u, OM_LE_RECONNECTED, 0);
    CHECK_INT(u.sess.st, OM_SS_ONLINE);
    ev(&u, OM_LE_LINK_LOST, 0);
    { int k; for (k = 0; k < OM_RECONNECT_TRIES; k++) ev(&u, OM_LE_STEP_FAIL, OM_STEP_LOBBY); }
    CHECK_INT(u.sess.st, OM_SS_OFF); CHECK_INT(u.sc, OM_SC_LIBRARY);   /* F9.b3: offline, main menu */
    CHECK_INT(u.dl, OM_DL_RECONNECT_FAILED);                       /* audit B9: and it says so */
    om_onui_press(&u, OM_PK_RIGHT); om_onui_press(&u, OM_PK_A);     /* Stay offline */
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sess.st, OM_SS_OFF);
}

static void fake_link(void)
{
    om_lfake f;
    om_lev e, out;
    int k;
    om_lfake_init(&f);
    CHECK_INT(om_lfake_pop(&f, &out), 0);                         /* empty */
    memset(&e, 0, sizeof e);
    for (k = 0; k < OM_LFAKE_MAX; k++) { e.step = (uint8_t)k; CHECK_INT(om_lfake_push(&f, &e), 0); }
    CHECK_INT(om_lfake_push(&f, &e), -1);                          /* full */
    CHECK_INT(om_lfake_pop(&f, &out), 1);
    CHECK_INT(out.step, 0);                                        /* first in, first out */
    CHECK_INT(om_lfake_push(&f, &e), 0);                           /* wraps */
    for (k = 1; k < OM_LFAKE_MAX; k++) { om_lfake_pop(&f, &out); CHECK_INT(out.step, k); }
}

/* plan (Saturn) Task 5: each press that means a link request leaves it in u.act (one slot, taken by the glue) */
static void act_is(om_onui *u, uint8_t kind, uint8_t a, uint32_t b)
{
    CHECK_INT(u->act.kind, kind); CHECK_INT(u->act.a, a); CHECK_INT(u->act.b, b);
    memset(&u->act, 0, sizeof u->act);
}

/* the room's place of a member (om_onui_room_at), -1 none */
static int place(const om_onui *u, const char *name)
{
    uint8_t r, seat;
    int m;
    for (r = 0; r < om_onui_room_rows(u); r++)
        if ((m = om_onui_room_at(u, r, &seat)) >= 0 && !strcmp(u->room.m[m].name, name)) return r;
    return -1;
}
/* A on place row, then the action ra from its popup (a place with one action takes it at once, 2026-12-03) */
static void choose(om_onui *u, int row, uint8_t ra)
{
    uint8_t k;
    u->sel = (uint8_t)row;
    u->n_acts = 0;
    om_onui_press(u, OM_PK_A);
    if (u->n_acts == 1) { CHECK_INT(u->dl, OM_DL_NONE); CHECK_INT(u->acts[0], ra); return; }
    CHECK_INT(u->dl, OM_DL_ROOM_ACT);
    for (k = 0; k < u->n_acts && u->acts[k] != ra; k++) om_onui_press(u, OM_PK_DOWN);
    CHECK_INT(u->acts[u->dl_sel], ra);
    om_onui_press(u, OM_PK_A);
}

static void actions(void)
{
    om_onui u;
    om_lev e;
    om_onui_set_card(k_card, 2);
    om_onui_init(&u, "GARY");
    CHECK_INT(u.act.kind, OM_LA_NONE);
    om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_NONE, 0, 0);     /* "Go online?" only */
    om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_CONNECT, 0, 0);
    om_onui_press(&u, OM_PK_B); act_is(&u, OM_LA_DISCONNECT, 0, 0);   /* cancel while connecting */
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_CONNECT, 0, 0);
    ev(&u, OM_LE_STEP_OK, OM_STEP_MODEM); ev(&u, OM_LE_STEP_OK, OM_STEP_PC); ev(&u, OM_LE_STEP_OK, OM_STEP_LOBBY);
    CHECK_INT(u.sc, OM_SC_LOBBY);
    u.sel = 0; om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_NONE, 0, 0);   /* the Rooms list */
    om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_NONE, 0, 0);     /* Create: the game list */
    om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_NONE, 0, 0);     /* Bomberman: its settings */
    om_onui_press(&u, OM_PK_ST); act_is(&u, OM_LA_CREATE, 0, 0);  /* the room opens: card row 0, public */
    om_onui_press(&u, OM_PK_ST); act_is(&u, OM_LA_START, 0, 0);   /* host Start */
    {   /* the host on a guest: Move to a seat (then A on an open seat), Move to watching, Remove from room */
        int j;
        om_room_join(&u.room, "ORIN", 0);
        j = om_room_find(&u.room, "ORIN");
        memset(&u.act, 0, sizeof u.act);
        choose(&u, place(&u, "ORIN"), OM_RA_MOVE);
        CHECK_INT(u.mv, j + 1); CHECK_INT(u.act.kind, OM_LA_NONE);
        u.sel = 5; om_onui_press(&u, OM_PK_A);                     /* P6, open */
        act_is(&u, OM_LA_MOVE, 5, (uint32_t)j); CHECK_INT(u.mv, 0);
        CHECK_INT(om_member_seat(&u.room.m[j]), 6);
        choose(&u, place(&u, "ORIN"), OM_RA_MOVE); om_onui_press(&u, OM_PK_B);   /* B: the move canceled */
        CHECK_INT(u.mv, 0); CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.dl, OM_DL_NONE);
        choose(&u, place(&u, "ORIN"), OM_RA_BENCH); act_is(&u, OM_LA_MOVE, OM_LA_SEAT_NONE, (uint32_t)j);
        choose(&u, place(&u, "ORIN"), OM_RA_KICK); act_is(&u, OM_LA_KICK, 0, (uint32_t)j);
    }
    om_onui_press(&u, OM_PK_B); om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_LEAVE, 0, 0);
    CHECK_INT(u.sc, OM_SC_LOBBY);
    memset(&e, 0, sizeof e); e.kind = OM_LE_INVITE; strcpy(e.who, "RUDGER"); strcpy(e.room, "RUDGER");
    om_onui_event(&u, &e);
    CHECK_INT(u.dl, OM_DL_INVITE);
    om_onui_press(&u, OM_PK_B); act_is(&u, OM_LA_ANSWER, 0, 0);   /* Decline */
    om_onui_event(&u, &e);
    om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_ANSWER, 0, 1);   /* Accept: a guest in RUDGER's room */
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.is_host, 0);
    /* hardware 2026-12-02: the D-pad picks a place, A its actions (no Y Seat) */
    choose(&u, place(&u, "GARY"), OM_RA_WATCH); act_is(&u, OM_LA_SEAT, OM_LA_SEAT_NONE, 0);   /* Watch */
    choose(&u, 1, OM_RA_TAKE); act_is(&u, OM_LA_SEAT, 1, 0);      /* an open seat, P2 (0-based 1): Take this seat */
    CHECK_INT(om_member_seat(&u.room.m[om_room_find(&u.room, "GARY")]), 2);
    choose(&u, place(&u, "GARY"), OM_RA_WATCH);
    u.room.g.seats = 2;                                            /* a 2-seat game (OM_LE_ROOM sets the rules) */
    om_room_join(&u.room, "MAYU", 0);                              /* both seats taken now */
    CHECK_INT(om_room_free_seat(&u.room), 0);
    memset(&u.act, 0, sizeof u.act);
    choose(&u, place(&u, "GARY"), OM_RA_WAIT); act_is(&u, OM_LA_WAIT, 0, 0);     /* the wait line (ROOM_DO 17) */
    choose(&u, place(&u, "GARY"), OM_RA_UNWAIT); act_is(&u, OM_LA_UNWAIT, 0, 0); /* out of it (18) */
    {   /* a guest on another player: only their card, opened at once */
        u.sel = (uint8_t)place(&u, "MAYU"); om_onui_press(&u, OM_PK_A);
        CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.n_acts, 1); CHECK_INT(u.acts[0], OM_RA_CARD);
        CHECK_INT(u.sc, OM_SC_PLAYER);
        om_onui_press(&u, OM_PK_B); CHECK_INT(u.sc, OM_SC_ROOM);
    }
    om_onui_press(&u, OM_PK_B); om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_LEAVE, 0, 0);
    om_onui_press(&u, OM_PK_C); om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);
    act_is(&u, OM_LA_DISCONNECT, 0, 0);
    CHECK_INT(u.sess.st, OM_SS_OFF);
}

static void presses(om_onui *u, uint16_t pk, int n) { while (n--) om_onui_press(u, pk); }

/* Task 6: the name editor (Up / Down letter, Left / Right move, A asks "Use GARY?": Yes takes it, Edit goes back to it),
 * Try again after a failed step, and A on the
 * room settings' "Open the room" row */
static void editor(void)
{
    om_onui u;
    om_onui_set_card(k_card, 2);
    om_onui_init(&u, "");
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);
    ev(&u, OM_LE_STEP_OK, OM_STEP_MODEM); ev(&u, OM_LE_STEP_OK, OM_STEP_PC); ev(&u, OM_LE_STEP_OK, OM_STEP_LOBBY);
    CHECK_INT(u.sc, OM_SC_NAME); CHECK_STR(u.edit, "A"); CHECK_INT(u.cur, 0);
    u.act.kind = OM_LA_NONE;
    presses(&u, OM_PK_UP, 6);                                     /* A -> G */
    om_onui_press(&u, OM_PK_RIGHT); CHECK_STR(u.edit, "G "); CHECK_INT(u.cur, 1);
    om_onui_press(&u, OM_PK_UP); CHECK_STR(u.edit, "GA");         /* the blank, then A */
    om_onui_press(&u, OM_PK_RIGHT); presses(&u, OM_PK_UP, 18); CHECK_STR(u.edit, "GAR");
    om_onui_press(&u, OM_PK_RIGHT); presses(&u, OM_PK_DOWN, 13); CHECK_STR(u.edit, "GARY");   /* down: _, 9..0, Z, Y */
    om_onui_press(&u, OM_PK_RIGHT); CHECK_STR(u.edit, "GARY "); CHECK_INT(u.cur, 4);
    om_onui_press(&u, OM_PK_LEFT); CHECK_STR(u.edit, "GARY"); CHECK_INT(u.cur, 3);   /* a trailing blank dropped */
    om_onui_press(&u, OM_PK_LEFT); CHECK_STR(u.edit, "GARY"); CHECK_INT(u.cur, 2);   /* a letter stays */
    CHECK_INT(u.act.kind, OM_LA_NONE);
    om_onui_press(&u, OM_PK_ST); CHECK_INT(u.dl, OM_DL_NONE); CHECK_STR(u.edit, "GARY"); CHECK_INT(u.cur, 2);   /* Start:
                                                                   * nothing (the old way back: A, with a confirm step) */
    om_onui_press(&u, OM_PK_RIGHT); om_onui_press(&u, OM_PK_RIGHT); CHECK_STR(u.edit, "GARY ");   /* a trailing blank */
    om_onui_press(&u, OM_PK_A);                                   /* A: "Use GARY?" (hardware test 1: A took a
                                                                   * one-letter "G" at once) */
    CHECK_INT(u.dl, OM_DL_NAME_OK); CHECK_INT(u.dl_sel, 0); CHECK_STR(u.me, ""); CHECK_INT(u.act.kind, OM_LA_NONE);
    om_onui_press(&u, OM_PK_RIGHT); om_onui_press(&u, OM_PK_A);  /* Edit: back to the editor as it was */
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_NAME); CHECK_STR(u.edit, "GARY "); CHECK_INT(u.cur, 4);
    CHECK_STR(u.me, ""); CHECK_INT(u.act.kind, OM_LA_NONE);
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_B);      /* B: Edit too */
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_NAME); CHECK_STR(u.me, "");
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);      /* Yes: the name as entered, the blank dropped */
    CHECK_INT(u.dl, OM_DL_NONE);
    CHECK_STR(u.me, "GARY"); CHECK_INT(u.act.kind, OM_LA_NAME);
    ev(&u, OM_LE_STEP_OK, OM_STEP_NAME);
    CHECK_INT(u.sc, OM_SC_LOBBY);
    om_onui_init(&u, "");                                         /* a blank first place: A refuses it */
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);
    ev(&u, OM_LE_STEP_OK, OM_STEP_MODEM); ev(&u, OM_LE_STEP_OK, OM_STEP_PC); ev(&u, OM_LE_STEP_OK, OM_STEP_LOBBY);
    u.act.kind = OM_LA_NONE;
    om_onui_press(&u, OM_PK_DOWN); CHECK_STR(u.edit, " ");
    om_onui_press(&u, OM_PK_A); CHECK_INT(u.dl, OM_DL_NONE); CHECK_STR(u.me, ""); CHECK_INT(u.act.kind, OM_LA_NONE);
    presses(&u, OM_PK_RIGHT, 20); CHECK_INT((int)strlen(u.edit), 12);   /* 12 places at most */
    om_onui_init(&u, "GARY");                                     /* a failed step: A tries again */
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);
    ev(&u, OM_LE_STEP_FAIL, OM_STEP_MODEM);
    CHECK_INT(u.sc, OM_SC_CONNECT); CHECK_INT(u.sess.st, OM_SS_OFF);
    u.act.kind = OM_LA_NONE;
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.sess.st, OM_SS_CONNECTING); CHECK_INT(u.act.kind, OM_LA_CONNECT); CHECK_INT(u.check_step, OM_STEP_MODEM);
    om_onui_press(&u, OM_PK_A);                                   /* while connecting A does nothing */
    CHECK_INT(u.sess.st, OM_SS_CONNECTING);
    ev(&u, OM_LE_STEP_OK, OM_STEP_MODEM); ev(&u, OM_LE_STEP_OK, OM_STEP_PC); ev(&u, OM_LE_STEP_OK, OM_STEP_LOBBY);
    u.sel = 0; om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);   /* Rooms, Create,
                                                                   * Bomberman */
    CHECK_INT(u.sc, OM_SC_ROOM_SETTINGS);
    u.sel = 1; om_onui_press(&u, OM_PK_A); CHECK_INT(u.sc, OM_SC_ROOM_SETTINGS);
    CHECK_INT(u.dmode, OM_DM_FIXED);                               /* Input delay: Adaptive -> Fixed -> At breaks */
    om_onui_press(&u, OM_PK_R); CHECK_STR(u.dl_title, "Fixed delay"); om_onui_press(&u, OM_PK_R);
    om_onui_press(&u, OM_PK_A); CHECK_INT(u.dmode, OM_DM_BREAKS); CHECK_STR(om_onui_dmode_name(u.dmode), "At breaks");
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A); CHECK_INT(u.dmode, OM_DM_FIXED);
    u.sel = 2; om_onui_press(&u, OM_PK_A);                        /* "Open the room" */
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.is_host, 1);
    CHECK_INT(u.room.dmode, OM_DM_FIXED);                          /* the room keeps it */
}

static void online(om_onui *u)
{
    om_onui_set_card(k_card, 2);
    om_onui_init(u, "GARY");
    om_onui_press(u, OM_PK_A); om_onui_press(u, OM_PK_A);
    ev(u, OM_LE_STEP_OK, OM_STEP_MODEM); ev(u, OM_LE_STEP_OK, OM_STEP_PC); ev(u, OM_LE_STEP_OK, OM_STEP_LOBBY);
    memset(&u->act, 0, sizeof u->act);
}

static void hl(om_onui *u, uint8_t kind, uint8_t id, uint8_t flags, const char *name)
{
    u->hl.kind = kind; u->hl.id = id; u->hl.flags = flags; strcpy(u->hl.name, name);
}

/* 2026-12-02: the Rooms list, a player's card, Online settings and terms, the classic folder; help by the item */
static void screens(void)
{
    om_onui u;
    uint8_t r[3];
    online(&u);
    u.sel = 2; hl(&u, OM_HL_ROOM, 7, 0, "RUDGER");                /* the Lobby's second room */
    om_onui_press(&u, OM_PK_R);
    CHECK_INT(u.dl, OM_DL_HELP); CHECK_STR(u.dl_title, "Room");   /* R: the highlighted item's term */
    om_onui_press(&u, OM_PK_B);
    om_onui_press(&u, OM_PK_A);                                    /* 2026-12-03: A on a room: Play, Watch, Cancel */
    CHECK_INT(u.dl, OM_DL_JOINQ); CHECK_INT(u.dl_sel, 0);
    om_onui_press(&u, OM_PK_DOWN); om_onui_press(&u, OM_PK_DOWN); om_onui_press(&u, OM_PK_DOWN);
    CHECK_INT(u.dl_sel, 2);
    om_onui_press(&u, OM_PK_A);                                    /* Cancel: nothing asked */
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.act.kind, OM_LA_NONE); CHECK_INT(u.sc, OM_SC_LOBBY);
    u.sc = OM_SC_ROOMS;                                            /* the Rooms list, the same room highlighted */
    hl(&u, OM_HL_ROOM, 7, OM_HLF_PRIVATE, "");
    om_onui_press(&u, OM_PK_R); CHECK_STR(u.dl_title, "Private"); om_onui_press(&u, OM_PK_R);
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);         /* Play */
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_INT(u.act.kind, OM_LA_NONE);   /* F5.b1: by invite only */
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_ROOMS);
    hl(&u, OM_HL_ROOM, 7, 0, "RUDGER");
    om_onui_press(&u, OM_PK_X);                                    /* Watch: in as a watcher */
    act_is(&u, OM_LA_JOIN, 7, 1);
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.is_host, 0); CHECK_STR(om_room_host(&u.room), "RUDGER");
    CHECK_INT(u.room.m[om_room_find(&u.room, "GARY")].role, OM_RM_WATCHER);
    om_onui_press(&u, OM_PK_R); CHECK_STR(u.dl_title, "Watching"); om_onui_press(&u, OM_PK_R);
    om_onui_press(&u, OM_PK_B); om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);
    act_is(&u, OM_LA_LEAVE, 0, 0);
    hl(&u, OM_HL_ROOM, 3, 0, "LEO"); u.sel = 1;
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_JOIN, 3, 0);   /* Rooms, Join */
    CHECK_INT(u.room.m[om_room_find(&u.room, "GARY")].role, OM_RM_PLAYER);
    om_onui_press(&u, OM_PK_B); om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);
    memset(&u.act, 0, sizeof u.act);
    /* a player's card from the Lobby: not in a room, they're in the lobby (F2.3) */
    u.sel = 5; hl(&u, OM_HL_PEER, 9, OM_HLP_LOBBY, "ORIN");
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.sc, OM_SC_PLAYER); CHECK_STR(u.card.name, "ORIN");
    CHECK_INT(om_onui_card_rows(&u, r), 1); CHECK_INT(r[0], OM_PR_NEW);
    om_onui_press(&u, OM_PK_R); CHECK_STR(u.dl_title, "Ping"); om_onui_press(&u, OM_PK_B);
    om_onui_press(&u, OM_PK_A); CHECK_INT(u.sc, OM_SC_PICK_GAME);  /* Invite to a new room: the game (F2.4) */
    CHECK_INT(u.inv_after, 10);                                    /* then ORIN invited (B6) */
    om_onui_press(&u, OM_PK_B); CHECK_INT(u.inv_after, 0);         /* no room: no invite */
    om_onui_press(&u, OM_PK_B); CHECK_INT(u.sc, OM_SC_LOBBY);
    hl(&u, OM_HL_PEER, 4, OM_HLP_ROOM, "LEO");                    /* F2.b2: they're in a room: Ask to join first */
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(om_onui_card_rows(&u, r), 2); CHECK_INT(r[0], OM_PR_ASK); CHECK_INT(r[1], OM_PR_NEW);
    om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_ASKJOIN, 0, 4);   /* Ask to join: their room (audit B6) */
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_STR(om_room_host(&u.room), "LEO");
    om_onui_press(&u, OM_PK_B); om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);
    memset(&u.act, 0, sizeof u.act);
    /* in our own room: Invite to my room (F2.b1), and the invite list's A (F3.5) */
    u.sel = 0; hl(&u, OM_HL_CREATE, 0, 0, "");
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_ST);
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.is_host, 1);
    om_onui_press(&u, OM_PK_R); CHECK_STR(u.dl_title, "Host"); om_onui_press(&u, OM_PK_R);
    memset(&u.act, 0, sizeof u.act);
    om_onui_press(&u, OM_PK_X); CHECK_INT(u.sc, OM_SC_PLAYERS);
    hl(&u, OM_HL_PEER, 11, OM_HLP_LOBBY, "SAM");
    om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_INVITE, 0, 11);  /* the link's peer idx, not the row */
    CHECK_INT(u.room.m[om_room_find(&u.room, "SAM")].role, OM_RM_INVITED);
    u.card = u.hl; u.back = OM_SC_PLAYERS; u.sc = OM_SC_PLAYER; u.sel = 1;
    CHECK_INT(om_onui_card_rows(&u, r), 2); CHECK_INT(r[1], OM_PR_MINE);
    om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_INVITE, 0, 11); CHECK_INT(u.sc, OM_SC_ROOM);
    u.back = OM_SC_ROOM;                                           /* a member's card, opened in the room: no "Invite
                                                                   * to my room" (audit B5) */
    CHECK_INT(om_onui_card_rows(&u, r), 1); CHECK_INT(r[0], OM_PR_NEW);
    u.is_host = 0; u.back = OM_SC_PLAYERS;                         /* a guest: none either (B4) */
    CHECK_INT(om_onui_card_rows(&u, r), 1);
    u.sc = OM_SC_PLAYERS; hl(&u, OM_HL_PEER, 12, OM_HLP_LOBBY, "KAZ");
    memset(&u.act, 0, sizeof u.act);
    om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_NONE, 0, 0); CHECK_INT(u.sc, OM_SC_PLAYER);   /* the card, no invite */
    u.is_host = 1; u.sc = OM_SC_ROOM;
    {   /* B6: Invite to a new room: the room made, then the invite (inv_after, sent by the glue with CREATE) */
        u.sc = OM_SC_PLAYER; u.sess.in_room = 0; u.back = OM_SC_LOBBY;
        u.card.kind = OM_HL_PEER; u.card.id = 12; strcpy(u.card.name, "KAZ"); u.card.flags = OM_HLP_LOBBY;
        u.sel = 0; om_onui_press(&u, OM_PK_A);
        CHECK_INT(u.sc, OM_SC_PICK_GAME); CHECK_INT(u.inv_after, 13);
        u.sel = 0; om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_ST);
        act_is(&u, OM_LA_CREATE, 0, 0); CHECK_INT(u.inv_after, 13);
        CHECK_INT(u.room.m[om_room_find(&u.room, "KAZ")].role, OM_RM_INVITED);
        u.inv_after = 0; memset(&u.act, 0, sizeof u.act);
        u.sc = OM_SC_ROOM;
    }
    {   /* Change game (2026-12-03, the user's two-Saturn test): on the host's own place; the link's list (OM_LE_GAMES,
         * row 0 the room's own) opens the library's game list (OM_SC_CHANGE_GAME, onnet.c); its A sets sel and presses
         * A here: the row's ROOM_DO GAME, back on the room; the room's own game or B: nothing sent */
        om_lev ge;
        int k, found = -1;
        u.sel = 0; om_onui_press(&u, OM_PK_A);                      /* P1: ours */
        for (k = 0; k < u.n_acts; k++) if (u.acts[k] == OM_RA_GAME) found = k;
        CHECK(found >= 0); CHECK_STR(om_onui_ra_name(OM_RA_GAME), "Change game\xE2\x80\xA6");
        u.dl_sel = (uint8_t)found; memset(&u.act, 0, sizeof u.act);
        om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_GAMES, 0, 0);
        memset(&ge, 0, sizeof ge); ge.kind = OM_LE_GAMES; ge.step = 3;
        u.sel = 1;                                                   /* the cursor moved on meanwhile */
        om_onui_event(&u, &ge);
        CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_CHANGE_GAME); CHECK_INT(u.n_games, 3);
        om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_NONE, 0, 0);    /* an A before the list is read: nothing sent */
        CHECK_INT(u.sc, OM_SC_ROOM); om_onui_event(&u, &ge);
        u.sel = 2; om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_SETGAME, 0, 2);   /* the last of three */
        CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.sel, 0);           /* back on our place */
        om_onui_event(&u, &ge);
        u.sel = 0; memset(&u.act, 0, sizeof u.act);
        om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_NONE, 0, 0); CHECK_INT(u.sc, OM_SC_ROOM);   /* the room's own */
        om_onui_event(&u, &ge);
        u.sel = 3; om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_NONE, 0, 0);   /* past the list: nothing */
        om_onui_event(&u, &ge);
        u.sel = 1; om_onui_press(&u, OM_PK_B); act_is(&u, OM_LA_NONE, 0, 0); CHECK_INT(u.sc, OM_SC_ROOM);
        ge.step = 0; om_onui_event(&u, &ge);                         /* not read: said so */
        CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_INT(u.sc, OM_SC_ROOM); om_onui_press(&u, OM_PK_A);
        ge.step = 2; u.dl = OM_DL_HELP; om_onui_event(&u, &ge);      /* over a dialog: not opened */
        CHECK_INT(u.sc, OM_SC_ROOM); u.dl = OM_DL_NONE;
        u.sc = OM_SC_CHANGE_GAME; u.sess.in_room = 1;                /* removed while choosing: the Lobby */
        memset(&ge, 0, sizeof ge); ge.kind = OM_LE_LEFT; om_onui_event(&u, &ge);
        CHECK_INT(u.sc, OM_SC_LOBBY); om_onui_press(&u, OM_PK_A);
        u.sess.in_room = 1; u.is_host = 1; u.sc = OM_SC_ROOM;
        memset(&u.act, 0, sizeof u.act);
    }
    om_onui_press(&u, OM_PK_B); om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);
    memset(&u.act, 0, sizeof u.act);
    /* Online settings (Start in the Lobby), the name, the terms, Disconnect */
    om_onui_press(&u, OM_PK_ST); CHECK_INT(u.sc, OM_SC_SETTINGS);
    CHECK(om_onui_term(&u) == 0);
    om_onui_press(&u, OM_PK_A); CHECK_INT(u.at_start, 1);         /* Go online at start: On */
    u.sel = 2; om_onui_press(&u, OM_PK_A); CHECK_INT(u.pop_all, 0);   /* Invites pop up: in Online only */
    u.sel = 3; om_onui_press(&u, OM_PK_A); CHECK_INT(u.dl, OM_DL_CONNTEST);   /* Connection test: its dialog */
    om_onui_press(&u, OM_PK_A); CHECK_INT(u.dl, OM_DL_NONE);
    u.sel = 1; om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.sc, OM_SC_NAME); CHECK_STR(u.edit, "GARY"); CHECK_INT(u.cur, 3);
    om_onui_press(&u, OM_PK_RIGHT); om_onui_press(&u, OM_PK_UP); om_onui_press(&u, OM_PK_A);   /* GARYA, */
    CHECK_INT(u.dl, OM_DL_NAME_OK); om_onui_press(&u, OM_PK_A);   /* Yes */
    CHECK_STR(u.me, "GARYA"); act_is(&u, OM_LA_NAME, 0, 0);
    CHECK_INT(u.sc, OM_SC_SETTINGS); CHECK_INT(u.sel, 1); CHECK_INT(u.sess.st, OM_SS_ONLINE);
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_B);      /* Cancel: back, still online */
    CHECK_INT(u.sc, OM_SC_SETTINGS); CHECK_INT(u.sess.st, OM_SS_ONLINE); CHECK_INT(u.act.kind, OM_LA_NONE);
    u.sel = 4; om_onui_press(&u, OM_PK_A); CHECK_INT(u.sc, OM_SC_TERMS);
    om_onui_press(&u, OM_PK_B); CHECK_INT(u.sc, OM_SC_SETTINGS); CHECK_INT(u.sel, 4);
    u.sel = 5; om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.dl, OM_DL_DISCONNECT); CHECK_INT(u.dl_sel, 1);
    om_onui_press(&u, OM_PK_B); om_onui_press(&u, OM_PK_B); CHECK_INT(u.sc, OM_SC_LOBBY);
    /* the classic link: the library's XBAND & NetLink folder (no list of its own), still online */
    u.sel = 9; hl(&u, OM_HL_CLASSIC, 0, 0, "");
    om_onui_press(&u, OM_PK_R); CHECK_STR(u.dl_title, "Classic games"); om_onui_press(&u, OM_PK_R);
    om_onui_press(&u, OM_PK_A); CHECK_INT(u.sc, OM_SC_LIBRARY); CHECK_INT(u.xband, 1);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sess.st, OM_SS_ONLINE);
}

/* hardware 2026-12-02: our own row in the Lobby's players (onglue.c om_glue_peer, row 0): A on it does nothing */
static void own_row(void)
{
    om_onui u;
    om_onui_init(&u, "GARY");
    u.sess.st = OM_SS_ONLINE; u.sc = OM_SC_LOBBY; u.sel = 1;
    hl(&u, OM_HL_PEER, 0, OM_HLP_LOBBY, "GARY");
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(u.act.kind, OM_LA_NONE); CHECK_INT(u.dl, OM_DL_NONE);
    u.sc = OM_SC_PLAYERS;
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.sc, OM_SC_PLAYERS); CHECK_INT(u.act.kind, OM_LA_NONE);
    hl(&u, OM_HL_PEER, 4, OM_HLP_LOBBY, "ORIN");                  /* another player still opens */
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.sc, OM_SC_PLAYER);
}

/* hardware 2026-12-02: Ready is Y in the room (in a seat, not the host), one press each way; A's list keeps it */
static void ready_key(void)
{
    static const om_game_rules g4 = { 4, 2, 1 };
    om_onui u;
    int i;
    om_onui_init(&u, "GARY");
    u.sess.st = OM_SS_ONLINE; u.sess.in_room = 1; u.sc = OM_SC_ROOM;
    om_room_init(&u.room, "RUDGER", &g4, 0);
    om_room_join(&u.room, "GARY", 0);
    i = om_room_find(&u.room, "GARY");
    CHECK_INT(u.room.m[i].role, OM_RM_PLAYER); CHECK_INT(u.room.m[i].st, OM_ST_NOT_READY);
    om_onui_press(&u, OM_PK_Y); CHECK_INT(u.room.m[i].st, OM_ST_READY); CHECK_INT(u.dl, OM_DL_NONE);
    CHECK_INT(u.act.kind, OM_LA_READY); CHECK_INT(u.act.a, 1);    /* to the helper: ROOM_DO 19 */
    u.act.kind = OM_LA_NONE;
    om_onui_press(&u, OM_PK_Y); CHECK_INT(u.room.m[i].st, OM_ST_NOT_READY);
    u.is_host = 1;                                                /* the host starts instead */
    om_onui_press(&u, OM_PK_Y); CHECK_INT(u.room.m[i].st, OM_ST_NOT_READY);
}

int main(void)
{
    ready_key();
    own_row();
    screens();
    editor();
    fake_link();
    go_online();
    rooms();
    events();
    actions();
    return th_done("test_onui");
}
