/* menu/host-tests/test_onui.c -- Aether Online: the screen flow against the canvas. BSD-3-Clause. */
#include "th.h"
#include "onui.h"
#include "onlink.h"
#include "onlink_fake.h"
#include "onhint.h"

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
    om_onui_init(&u, "WARY");                                     /* named: no name step; a failed step */
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);
    ev(&u, OM_LE_STEP_OK, OM_STEP_MODEM); ev(&u, OM_LE_STEP_FAIL, OM_STEP_PC);
    CHECK_INT(u.sc, OM_SC_CONNECT); CHECK_INT(om_call_step(), OM_STEP_PC); CHECK_INT(u.sess.st, OM_SS_OFF);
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
    om_onui_init(&u, "WARY");
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);
    ev(&u, OM_LE_STEP_OK, OM_STEP_MODEM); ev(&u, OM_LE_STEP_OK, OM_STEP_PC); ev(&u, OM_LE_STEP_OK, OM_STEP_LOBBY);
    CHECK_INT(u.sc, OM_SC_LOBBY);
    u.sel = 0; u.hl.kind = OM_HL_CREATE; om_onui_press(&u, OM_PK_A);   /* "New room": open at once, no game yet */
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.is_host, 1); CHECK_INT(u.sess.in_room, 1); CHECK_INT(u.nogame, 1);
    CHECK_INT(u.act.kind, OM_LA_CREATE); CHECK_INT(u.act.a, 0); CHECK_INT(u.act.b, OM_ONUI_NOGAME);
    CHECK_STR(om_room_host(&u.room), "WARY");
    memset(&u.act, 0, sizeof u.act);
    om_onui_press(&u, OM_PK_ST);                                   /* Start waits for a game */
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "Pick a game first"); CHECK_INT(u.act.kind, OM_LA_NONE);
    om_onui_press(&u, OM_PK_A);
    u.sel = OM_RROW_DELAY; om_onui_press(&u, OM_PK_A);            /* the Delay row: its choices, the next one */
    om_onui_press(&u, OM_PK_DOWN); om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.room.dmode, OM_DM_FIXED);
    CHECK_INT(u.act.kind, OM_LA_DELAY); CHECK_INT(u.act.a, OM_DM_FIXED);
    memset(&u.act, 0, sizeof u.act);
    u.sel = 0; om_onui_press(&u, OM_PK_Y);                         /* Pick a game: the list at once, and alone in */
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_CHANGE_GAME);   /* the room nothing asked of the helper */
    CHECK_INT(u.act.kind, OM_LA_NONE);
    om_onui_press(&u, OM_PK_B); CHECK_INT(u.sc, OM_SC_ROOM);
    u.nogame = 0;                                                  /* the helper's ROOM now has a game */
    om_onui_press(&u, OM_PK_ST);
    CHECK_INT(u.act.kind, OM_LA_START);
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

/* the invite toast: a 12-character name fits whole (40 bytes took 11 and 12 a byte or two past the end) */
static void invite_toast(void)
{
    om_onui u;
    char t[OM_INVITE_TOAST + 4];
    om_onui_init(&u, "WARY");
    strcpy(u.inv, "ABCDEFGHIJKL");
    memset(t, 0x55, sizeof t);
    om_onui_invite_toast(&u, t, OM_INVITE_TOAST);
    CHECK_STR(t, "ABCDEFGHIJKL invites you \xC2\xB7 Aether Online");
    CHECK_INT(t[OM_INVITE_TOAST], 0x55);
    memset(t, 0x55, sizeof t);
    om_onui_invite_toast(&u, t, 40);                               /* the old buffer: cut, never past it */
    CHECK_INT(strlen(t), 39); CHECK_INT(t[40], 0x55);
    memset(u.inv, 'Z', sizeof u.inv);                              /* no terminator: the name's 12 only */
    om_onui_invite_toast(&u, t, OM_INVITE_TOAST);
    CHECK_INT(strlen(t), OM_NAME_MAX + 29);
}

static void events(void)
{
    om_onui u;
    om_lev e;
    om_onui_init(&u, "WARY");
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);
    ev(&u, OM_LE_STEP_OK, OM_STEP_MODEM); ev(&u, OM_LE_STEP_OK, OM_STEP_PC); ev(&u, OM_LE_STEP_OK, OM_STEP_LOBBY);
    om_onui_press(&u, OM_PK_B);                                    /* in the library, online */
    ev(&u, OM_LE_START, 0);                                        /* a start or LOAD: nothing to say */
    CHECK_INT(u.dl, OM_DL_NONE);
    ev(&u, OM_LE_START, 1);                                        /* its game is not on this card: said */
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "You don't have this room's game");
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.dl, OM_DL_NONE);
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
    CHECK_INT(u.dl, OM_DL_RECONNECT_FAILED);                       /* and it says so */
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

/* each press that means a link request leaves it in u.act (one slot, taken by the glue) */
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
/* A on place row, then the action ra from its popup (a place with one action takes it at once) */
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
    om_onui_init(&u, "WARY");
    CHECK_INT(u.act.kind, OM_LA_NONE);
    om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_NONE, 0, 0);     /* "Go online?" only */
    om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_CONNECT, 0, 0);
    om_onui_press(&u, OM_PK_B); act_is(&u, OM_LA_DISCONNECT, 0, 0);   /* cancel while connecting */
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_CONNECT, 0, 0);
    ev(&u, OM_LE_STEP_OK, OM_STEP_MODEM); ev(&u, OM_LE_STEP_OK, OM_STEP_PC); ev(&u, OM_LE_STEP_OK, OM_STEP_LOBBY);
    CHECK_INT(u.sc, OM_SC_LOBBY);
    u.sel = 0; u.hl.kind = OM_HL_CREATE;
    om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_CREATE, 0, OM_ONUI_NOGAME);   /* New room: open, public, no game */
    CHECK_INT(u.room.g.seats, OM_SEATS_MAX);                       /* as the helper's ROOM will have it */
    om_onui_press(&u, OM_PK_ST); act_is(&u, OM_LA_NONE, 0, 0);    /* no game: no Start */
    om_onui_press(&u, OM_PK_A);
    u.nogame = 0; u.room.g = k_card[0].g;                          /* the helper's ROOM: Bomberman picked */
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
    /* the D-pad picks a place, A its actions (no Y Seat) */
    choose(&u, place(&u, "WARY"), OM_RA_WATCH); act_is(&u, OM_LA_SEAT, OM_LA_SEAT_NONE, 0);   /* Watch */
    choose(&u, 1, OM_RA_TAKE); act_is(&u, OM_LA_SEAT, 1, 0);      /* an open seat, P2 (0-based 1): Take this seat */
    CHECK_INT(om_member_seat(&u.room.m[om_room_find(&u.room, "WARY")]), 2);
    choose(&u, place(&u, "WARY"), OM_RA_WATCH);
    u.room.g.seats = 2;                                            /* a 2-seat game (OM_LE_ROOM sets the rules) */
    om_room_join(&u.room, "MAYU", 0);                              /* both seats taken now */
    CHECK_INT(om_room_free_seat(&u.room), 0);
    memset(&u.act, 0, sizeof u.act);
    choose(&u, place(&u, "WARY"), OM_RA_WAIT); act_is(&u, OM_LA_WAIT, 0, 0);     /* the wait line (ROOM_DO 17) */
    choose(&u, place(&u, "WARY"), OM_RA_UNWAIT); act_is(&u, OM_LA_UNWAIT, 0, 0); /* out of it (18) */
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

/* the name keyboard: A types at the cursor or does the key's job, B deletes before the cursor (on an empty name:
 * cancel), C cancels, Start is Done, which does nothing on an empty name. Then Try again after a failed step */
static void key_to(om_onui *u, char ch)
{   /* the highlighted key onto ch: down the rows from 1, then along */
    const char *at = strchr(om_onui_keys, ch);
    int k = (int)(at - om_onui_keys), r = k / 10, c = k % 10, i;
    presses(u, OM_PK_UP, 5); presses(u, OM_PK_LEFT, 10);
    for (i = 0; i < r; i++) om_onui_press(u, OM_PK_DOWN);
    for (i = 0; i < c; i++) om_onui_press(u, OM_PK_RIGHT);
    CHECK_INT(u->key, k);
}
static void type(om_onui *u, const char *s) { while (*s) { key_to(u, *s++); om_onui_press(u, OM_PK_A); } }

static void editor(void)
{
    om_onui u;
    int i;
    om_onui_set_card(k_card, 2);
    om_onui_init(&u, "");
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);
    ev(&u, OM_LE_STEP_OK, OM_STEP_MODEM); ev(&u, OM_LE_STEP_OK, OM_STEP_PC); ev(&u, OM_LE_STEP_OK, OM_STEP_LOBBY);
    CHECK_INT(u.sc, OM_SC_NAME); CHECK_STR(u.edit, ""); CHECK_INT(u.cur, 0);
    CHECK_INT(u.key, 10); CHECK_INT(om_onui_keys[u.key], 'A');     /* the first time: empty, on A */
    u.act.kind = OM_LA_NONE;
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_ST);       /* A types A; Start is Done */
    CHECK_STR(u.me, "A"); act_is(&u, OM_LA_NAME, 0, 0);
    u.me[0] = 0; u.edit[0] = 0; u.cur = 0;
    type(&u, "WRY");
    CHECK_STR(u.edit, "WRY"); CHECK_INT(u.cur, 3);
    presses(&u, OM_PK_DOWN, 4); CHECK_INT(u.key, OM_KEY_DEL);      /* from Y (col 4 of U-_): Delete, and no further */
    presses(&u, OM_PK_LEFT, 3); CHECK_INT(u.key, OM_KEY_LT);
    om_onui_press(&u, OM_PK_A); CHECK_INT(u.cur, 2);               /* < moves the cursor */
    om_onui_press(&u, OM_PK_UP); CHECK_INT(u.key, 30);             /* < goes up to U */
    key_to(&u, 'A'); om_onui_press(&u, OM_PK_A);
    CHECK_STR(u.edit, "WRAY"); CHECK_INT(u.cur, 3);                /* typed at the cursor */
    om_onui_press(&u, OM_PK_B); CHECK_STR(u.edit, "WRY"); CHECK_INT(u.cur, 2);   /* B: the letter before it */
    om_onui_press(&u, OM_PK_B); CHECK_STR(u.edit, "WY"); CHECK_INT(u.cur, 1);
    key_to(&u, 'A'); om_onui_press(&u, OM_PK_A); key_to(&u, 'R'); om_onui_press(&u, OM_PK_A);
    CHECK_STR(u.edit, "WARY"); CHECK_INT(u.cur, 3);
    presses(&u, OM_PK_DOWN, 5); presses(&u, OM_PK_LEFT, 3); om_onui_press(&u, OM_PK_RIGHT);   /* > */
    CHECK_INT(u.key, OM_KEY_GT); presses(&u, OM_PK_A, 3); CHECK_INT(u.cur, 4);   /* stops at the end */
    om_onui_press(&u, OM_PK_RIGHT); om_onui_press(&u, OM_PK_A);    /* Delete */
    CHECK_STR(u.edit, "WAR"); CHECK_INT(u.cur, 3);
    om_onui_press(&u, OM_PK_UP); CHECK_INT(u.key, 32);             /* Delete goes up to W */
    om_onui_press(&u, OM_PK_DOWN); om_onui_press(&u, OM_PK_RIGHT); CHECK_INT(u.key, OM_KEY_DONE);
    om_onui_press(&u, OM_PK_UP); CHECK_INT(u.key, 36);             /* Done goes up to _ */
    key_to(&u, 'Y'); om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.act.kind, OM_LA_NONE); CHECK_STR(u.me, "");        /* typing sends nothing */
    om_onui_press(&u, OM_PK_DOWN); om_onui_press(&u, OM_PK_RIGHT); om_onui_press(&u, OM_PK_A);   /* Done */
    CHECK_STR(u.me, "WARY"); act_is(&u, OM_LA_NAME, 0, 0); CHECK_INT(u.sc, OM_SC_NAME);   /* the lobby's answer next */
    ev(&u, OM_LE_STEP_OK, OM_STEP_NAME);
    CHECK_INT(u.sc, OM_SC_LOBBY);
    om_onui_init(&u, "");                                         /* empty: Done does nothing, B cancels, 12 at most */
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);
    ev(&u, OM_LE_STEP_OK, OM_STEP_MODEM); ev(&u, OM_LE_STEP_OK, OM_STEP_PC); ev(&u, OM_LE_STEP_OK, OM_STEP_LOBBY);
    u.act.kind = OM_LA_NONE;
    om_onui_press(&u, OM_PK_ST); CHECK_STR(u.me, ""); CHECK_INT(u.act.kind, OM_LA_NONE); CHECK_INT(u.sc, OM_SC_NAME);
    presses(&u, OM_PK_A, 20); CHECK_INT((int)strlen(u.edit), 12); CHECK_INT(u.cur, 12);
    presses(&u, OM_PK_B, 12); CHECK_STR(u.edit, ""); CHECK_INT(u.sc, OM_SC_NAME);
    om_onui_press(&u, OM_PK_B);                                    /* B on an empty name: cancel, the call hung up */
    CHECK_INT(u.sc, OM_SC_LIBRARY); CHECK_INT(u.sess.st, OM_SS_OFF); act_is(&u, OM_LA_DISCONNECT, 0, 0);
    om_onui_init(&u, "");                                         /* X cancels with a name typed too; C does nothing */
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);
    ev(&u, OM_LE_STEP_OK, OM_STEP_MODEM); ev(&u, OM_LE_STEP_OK, OM_STEP_PC); ev(&u, OM_LE_STEP_OK, OM_STEP_LOBBY);
    om_onui_press(&u, OM_PK_A); memset(&u.act, 0, sizeof u.act); om_onui_press(&u, OM_PK_C);
    CHECK_INT(u.sc, OM_SC_NAME); CHECK_STR(u.edit, "A"); CHECK_INT(u.act.kind, OM_LA_NONE);
    om_onui_press(&u, OM_PK_X);
    CHECK_INT(u.sc, OM_SC_LIBRARY); CHECK_INT(u.sess.st, OM_SS_OFF);
    om_onui_init(&u, "WARY");                                     /* a failed step: A tries again */
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);
    ev(&u, OM_LE_STEP_FAIL, OM_STEP_MODEM);
    CHECK_INT(u.sc, OM_SC_CONNECT); CHECK_INT(u.sess.st, OM_SS_OFF);
    u.act.kind = OM_LA_NONE;
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.sess.st, OM_SS_CONNECTING); CHECK_INT(u.act.kind, OM_LA_CONNECT); CHECK_INT(om_call_step(), OM_STEP_MODEM);
    {   /* X Use the modem: only after a failed step over an adapter with a NetLink beside it; B forgets the choice */
        uint8_t via;
        for (via = OM_VIA_NETLINK; via <= OM_VIA_OLD; via++) {
            om_call_goes_over(via);
            u.act.kind = OM_LA_NONE;
            om_onui_press(&u, OM_PK_X); CHECK_INT(u.act.kind, OM_LA_NONE); CHECK_INT(om_call_via(), via);  /* still calling */
            u.sess.st = OM_SS_OFF;
            om_onui_press(&u, OM_PK_X);
            CHECK_INT(u.act.kind, via == OM_VIA_BOTH ? OM_LA_CONNECT : OM_LA_NONE);
            CHECK_INT(om_call_via(), via == OM_VIA_BOTH ? OM_VIA_PICKED : via);
            u.sess.st = OM_SS_CONNECTING;
        }
    }
    om_onui_press(&u, OM_PK_A);                                   /* while connecting A does nothing */
    CHECK_INT(u.sess.st, OM_SS_CONNECTING);
    ev(&u, OM_LE_STEP_OK, OM_STEP_MODEM); ev(&u, OM_LE_STEP_OK, OM_STEP_PC); ev(&u, OM_LE_STEP_OK, OM_STEP_LOBBY);
    u.sel = 0; u.hl.kind = OM_HL_CREATE; om_onui_press(&u, OM_PK_A);   /* New room */
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.is_host, 1);
    u.sel = OM_RROW_DELAY;                                         /* the Delay row: A opens the choices, in the list's order */
    for (i = 1; i < OM_DM_COUNT; i++) {
        static const char *const k_name[] = { "Adaptive", "Fixed", "At breaks", "Per player" };
        static const char *const k_term[] = { "", "Fixed delay", "Delay at breaks", "Per player delay" };
        om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_DOWN); om_onui_press(&u, OM_PK_A);
        CHECK_INT(u.room.dmode, i); act_is(&u, OM_LA_DELAY, (uint8_t)i, 0);
        CHECK_STR(om_onui_dmode_name(u.room.dmode), k_name[i]);
        CHECK_STR(om_onui_term(&u), k_term[i]);                    /* R on the row: its mode's term */
    }
    om_onui_press(&u, OM_PK_B); CHECK_INT(u.dl, OM_DL_LEAVE_ROOM);   /* B there leaves, as anywhere in the room */
    om_onui_press(&u, OM_PK_B); CHECK_INT(u.dl, OM_DL_NONE);
}

/* Host online (Launch Options' Aether Online): offline, the call with no "Go online?", the name step the first time,
 * then the room with its game; in the lobby at once; in a room, "Leave your room?" first (Stay: nothing) */
static void online(om_onui *u);
static void host_online(void)
{
    om_onui u;
    om_onui_set_card(k_card, 2);
    om_onui_init(&u, "");
    om_onui_host(&u, 1);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_CONNECT); act_is(&u, OM_LA_CONNECT, 0, 0);
    ev(&u, OM_LE_STEP_OK, OM_STEP_MODEM); ev(&u, OM_LE_STEP_OK, OM_STEP_PC); ev(&u, OM_LE_STEP_OK, OM_STEP_LOBBY);
    CHECK_INT(u.sc, OM_SC_NAME); CHECK_INT(u.act.kind, OM_LA_NONE);   /* first time: the name, then the room */
    strcpy(u.me, "WARY");
    ev(&u, OM_LE_STEP_OK, OM_STEP_NAME);
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.is_host, 1); CHECK_INT(u.nogame, 0); CHECK_INT(u.host, 0);
    CHECK_INT(u.room.g.seats, 2);                                   /* Sega Rally's rules */
    act_is(&u, OM_LA_CREATE, 0, 1);
    u.sc = OM_SC_LIBRARY;
    om_onui_host(&u, 0);                                           /* in a room: asked first, its own dialog */
    CHECK_INT(u.dl, OM_DL_HOST_LEAVE); CHECK_INT(u.dl_sel, 1); CHECK_INT(u.act.kind, OM_LA_NONE);
    om_onui_press(&u, OM_PK_A);                                    /* Stay */
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.host, 0); CHECK_INT(u.act.kind, OM_LA_NONE); CHECK_INT(u.sc, OM_SC_LIBRARY);
    om_onui_host(&u, 0);
    om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);     /* Leave */
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.room.g.seats, 10); act_is(&u, OM_LA_CREATE, 0, 0);
    u.sess.in_room = 0; u.sc = OM_SC_LIBRARY;                      /* online, in no room: at once */
    om_onui_host(&u, 1);
    CHECK_INT(u.sc, OM_SC_ROOM); act_is(&u, OM_LA_CREATE, 0, 1);
    om_onui_init(&u, "WARY");                                      /* offline, named: a failed call, then B */
    om_onui_host(&u, 0);
    ev(&u, OM_LE_STEP_FAIL, OM_STEP_PC);
    om_onui_press(&u, OM_PK_B);
    CHECK_INT(u.sc, OM_SC_LIBRARY); CHECK_INT(u.host, 0);
    /* the call's first room read due (sync): New room and Host online wait for it; held by the helper, "Rejoin?" */
    online(&u);
    u.sync = 1;
    om_onui_press(&u, OM_PK_A);                                    /* New room */
    CHECK_INT(u.act.kind, OM_LA_NONE); CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(u.host, 1);
    om_onui_returned(&u, 0, "");                                   /* no room held: now */
    CHECK_INT(u.sync, 0); CHECK_INT(u.sc, OM_SC_ROOM); act_is(&u, OM_LA_CREATE, 0, OM_ONUI_NOGAME);
    online(&u);
    u.sync = 1;
    om_onui_host(&u, 1);
    CHECK_INT(u.act.kind, OM_LA_NONE);
    u.sess.in_room = 1;                                            /* the helper held a room for us */
    om_onui_returned(&u, 0, "");
    CHECK_INT(u.dl, OM_DL_REJOIN); CHECK_INT(u.act.kind, OM_LA_NONE);
    om_onui_press(&u, OM_PK_A);                                    /* Rejoin: the held press is dropped */
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.host, 0); CHECK_INT(u.act.kind, OM_LA_NONE);
    online(&u);
    u.sync = 1;
    om_onui_host(&u, 1);
    u.sess.in_room = 1;
    om_onui_returned(&u, 0, "");
    om_onui_press(&u, OM_PK_RIGHT); om_onui_press(&u, OM_PK_A);     /* Leave it: then our room (CREATE leaves) */
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.is_host, 1); act_is(&u, OM_LA_CREATE, 0, 1);
    online(&u);
    u.sync = 1;
    om_onui_host(&u, 1);
    u.dl = OM_DL_CANT_JOIN;                                        /* a notice up at the read: dropped, not kept */
    om_onui_returned(&u, 0, "");
    CHECK_INT(u.host, 0); CHECK_INT(u.act.kind, OM_LA_NONE);
    /* the held room's game is already starting: no "Rejoin?", straight to the room (the load follows from there); a
     * held New room is dropped; the room's news is no dialog here */
    online(&u);
    u.sync = 1;
    om_onui_host(&u, 1);
    u.sess.in_room = 1;
    om_onui_returned(&u, OM_RET_STARTING, "Cancelled by the host");
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.sync, 0);
    CHECK_INT(u.host, 0); CHECK_INT(u.act.kind, OM_LA_NONE); CHECK_INT(u.sess.in_room, 1);
    online(&u);                                                    /* no game starting: asked, as before */
    u.sync = 1;
    u.sess.in_room = 1;
    om_onui_returned(&u, 0, "");
    CHECK_INT(u.dl, OM_DL_REJOIN); CHECK_INT(u.sc, OM_SC_LOBBY);
    online(&u);                                                    /* back from the room's own game: the room, its news */
    u.sync = 1;
    u.sess.in_room = 1;
    om_onui_returned(&u, OM_RET_BACK, "Cancelled by the host");
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_INT(u.sc, OM_SC_ROOM);
}

static void online(om_onui *u)
{
    om_onui_set_card(k_card, 2);
    om_onui_init(u, "WARY");
    om_onui_press(u, OM_PK_A); om_onui_press(u, OM_PK_A);
    ev(u, OM_LE_STEP_OK, OM_STEP_MODEM); ev(u, OM_LE_STEP_OK, OM_STEP_PC); ev(u, OM_LE_STEP_OK, OM_STEP_LOBBY);
    memset(&u->act, 0, sizeof u->act);
}

static void hl(om_onui *u, uint8_t kind, uint8_t id, uint8_t flags, const char *name)
{
    u->hl.kind = kind; u->hl.id = id; u->hl.flags = flags; strcpy(u->hl.name, name);
}

/* the Rooms list, a player's card, Online settings and terms, the classic folder; help by the item */
static void screens(void)
{
    om_onui u;
    uint8_t r[3];
    online(&u);
    u.sel = 2; hl(&u, OM_HL_ROOM, 7, 0, "RUDGER");                /* the Lobby's second room */
    om_onui_press(&u, OM_PK_R);
    CHECK_INT(u.dl, OM_DL_HELP); CHECK_STR(u.dl_title, "Room");   /* R: the highlighted item's term */
    om_onui_press(&u, OM_PK_B);
    om_onui_press(&u, OM_PK_A);                                    /* A on a room: Play, Watch, Cancel */
    CHECK_INT(u.dl, OM_DL_JOINQ); CHECK_INT(u.dl_sel, 0);
    om_onui_press(&u, OM_PK_DOWN); om_onui_press(&u, OM_PK_DOWN); om_onui_press(&u, OM_PK_DOWN);
    CHECK_INT(u.dl_sel, 0);                                        /* a fresh press wraps at the end */
    om_onui_press(&u, OM_PK_UP); CHECK_INT(u.dl_sel, 2);           /* ... and at the top */
    om_onui_press(&u, OM_PK_DOWN | OM_PK_REP); CHECK_INT(u.dl_sel, 2);   /* a held repeat stops there */
    om_onui_press(&u, OM_PK_A);                                    /* Cancel: nothing asked */
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.act.kind, OM_LA_NONE); CHECK_INT(u.sc, OM_SC_LOBBY);
    hl(&u, OM_HL_ROOM, 7, OM_HLF_PRIVATE, "");                    /* a private room */
    om_onui_press(&u, OM_PK_R); CHECK_STR(u.dl_title, "Private"); om_onui_press(&u, OM_PK_R);
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);         /* Play */
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_INT(u.act.kind, OM_LA_NONE);   /* F5.b1: by invite only */
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_LOBBY);
    hl(&u, OM_HL_ROOM, 7, 0, "RUDGER");
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_DOWN); om_onui_press(&u, OM_PK_A);   /* Watch: in as a watcher */
    act_is(&u, OM_LA_JOIN, 7, 1);
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.is_host, 0); CHECK_STR(om_room_host(&u.room), "RUDGER");
    CHECK_INT(u.room.m[om_room_find(&u.room, "WARY")].role, OM_RM_WATCHER);
    om_onui_press(&u, OM_PK_R); CHECK_STR(u.dl_title, "Watching"); om_onui_press(&u, OM_PK_R);
    om_onui_press(&u, OM_PK_B); om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);
    act_is(&u, OM_LA_LEAVE, 0, 0);
    hl(&u, OM_HL_ROOM, 3, 0, "LEO"); u.sel = 1;
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_JOIN, 3, 0);   /* Play */
    CHECK_INT(u.room.m[om_room_find(&u.room, "WARY")].role, OM_RM_PLAYER);
    om_onui_press(&u, OM_PK_B); om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);
    memset(&u.act, 0, sizeof u.act);
    /* a player's card from the Lobby: not in a room, they're in the lobby (F2.3) */
    u.sel = 5; hl(&u, OM_HL_PEER, 9, OM_HLP_LOBBY, "ORIN");
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.sc, OM_SC_PLAYER); CHECK_STR(u.card.name, "ORIN");
    CHECK_INT(om_onui_card_rows(&u, r), 1); CHECK_INT(r[0], OM_PR_NEW);
    om_onui_press(&u, OM_PK_R); CHECK_STR(u.dl_title, "Ping"); om_onui_press(&u, OM_PK_B);
    om_onui_press(&u, OM_PK_A); CHECK_INT(u.sc, OM_SC_ROOM);      /* Invite to a new room: the room at once */
    CHECK_INT(u.inv_after, 10); act_is(&u, OM_LA_CREATE, 0, OM_ONUI_NOGAME);   /* then ORIN invited (B6) */
    CHECK_INT(u.room.m[om_room_find(&u.room, "ORIN")].role, OM_RM_INVITED);
    u.inv_after = 0;
    om_onui_press(&u, OM_PK_B); om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.sc, OM_SC_LOBBY); memset(&u.act, 0, sizeof u.act);
    hl(&u, OM_HL_PEER, 4, OM_HLP_ROOM, "LEO");                    /* F2.b2: they're in a room: Ask to join first */
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(om_onui_card_rows(&u, r), 2); CHECK_INT(r[0], OM_PR_ASK); CHECK_INT(r[1], OM_PR_NEW);
    om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_ASKJOIN, 0, 4);   /* Ask to join: their room */
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_STR(om_room_host(&u.room), "LEO");
    om_onui_press(&u, OM_PK_B); om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);
    memset(&u.act, 0, sizeof u.act);
    /* in our own room: Invite to my room (F2.b1), and the invite list's A (F3.5) */
    u.sel = 0; hl(&u, OM_HL_CREATE, 0, 0, "");
    om_onui_press(&u, OM_PK_A);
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
                                                                   * to my room" */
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
        CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.inv_after, 13);
        act_is(&u, OM_LA_CREATE, 0, OM_ONUI_NOGAME); CHECK_INT(u.inv_after, 13);
        CHECK_INT(u.room.m[om_room_find(&u.room, "KAZ")].role, OM_RM_INVITED);
        u.inv_after = 0; memset(&u.act, 0, sizeof u.act);
        u.sc = OM_SC_ROOM;
    }
    {   /* Change game on the host's own place: the link's list (row 0 the room's own) opens as the library's game
         * list; its A sets sel and presses A here: the row's ROOM_DO GAME. The room's own game or B: nothing sent */
        om_lev ge;
        int k;
        u.nogame = 0;                                                /* the room has a game (the helper's ROOM) */
        u.sel = 0; u.n_acts = 0; om_onui_press(&u, OM_PK_A);         /* P1, ours: Watch at once, no Change game */
        CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.n_acts, 1); CHECK_INT(u.acts[0], OM_RA_WATCH);
        act_is(&u, OM_LA_SEAT, OM_LA_SEAT_NONE, 0);
        CHECK_INT(om_room_take_seat(&u.room, u.me, 1), OM_RR_OK);
        for (k = 0; k < 8; k++) CHECK(strcmp(om_onui_ra_name((uint8_t)k), "Change game\xE2\x80\xA6"));
        u.sel = 0; memset(&u.act, 0, sizeof u.act);
        om_onui_press(&u, OM_PK_Y);                                  /* Y: the list at once; the helper asked (others in) */
        CHECK_INT(u.sc, OM_SC_CHANGE_GAME); CHECK_INT(u.rm_game, 0);
        CHECK_INT(om_room_in_room(&u.room), 1); CHECK_INT(u.room.n, 2);   /* us, and KAZ invited: */
        act_is(&u, OM_LA_GAMES, 0, 0);                               /* not alone (the invited count) */
        u.sel = 1; om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_NONE, 0, 0);   /* an A before the list is made: nothing */
        CHECK_INT(u.sc, OM_SC_ROOM);
        u.sc = OM_SC_CHANGE_GAME; u.rm_game = 0xAAAA0003u;           /* onpicker.c pick_take names it */
        om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_SETGAME, 0, 0xAAAA0003u);
        CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.sel, 0);           /* back on our place */
        u.sc = OM_SC_CHANGE_GAME;
        u.rm_game = 0; memset(&u.act, 0, sizeof u.act);
        om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_NONE, 0, 0); CHECK_INT(u.sc, OM_SC_ROOM);   /* the room's own */
        u.sc = OM_SC_CHANGE_GAME;
        u.rm_game = 5; om_onui_press(&u, OM_PK_B); act_is(&u, OM_LA_NONE, 0, 0); CHECK_INT(u.sc, OM_SC_ROOM);
        /* the card's games unread and the card not answering (onpicker.c pick_list): the list never comes. Said, and
         * back on the room (it stayed on Change game with no list; A or B went back, no word why) */
        om_onui_no_card(&u);
        CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.dl, OM_DL_NONE);    /* not on Change game: nothing */
        u.sc = OM_SC_CHANGE_GAME; u.sel = 1;
        om_onui_no_card(&u);
        CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.sel, 0); CHECK_INT(u.dl, OM_DL_CANT_JOIN);
        CHECK_STR(u.dl_title, "The SD card isn't answering"); CHECK_STR(u.dl_line, "");
        om_onui_press(&u, OM_PK_A);                                  /* OK */
        CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_ROOM); act_is(&u, OM_LA_NONE, 0, 0);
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
    u.at_start = OM_AT_ALWAYS; om_onui_press(&u, OM_PK_A); CHECK_INT(u.at_start, OM_AT_ALWAYS);   /* no card: no choice */
    u.at_start = 1;
    u.sel = 2; om_onui_press(&u, OM_PK_A); CHECK_INT(u.pop_all, 0);   /* Invites pop up: in Online only */
    CHECK_INT(OM_ONUI_SET_ROWS, 7);
    u.sel = 3; CHECK_INT(u.modem, 0);                              /* Modem speed: Auto, 14400, 28800, Auto */
    om_onui_press(&u, OM_PK_A); CHECK_INT(u.modem, 8);
    om_onui_press(&u, OM_PK_A); CHECK_INT(u.modem, 4);
    om_onui_press(&u, OM_PK_A); CHECK_INT(u.modem, 0); CHECK_INT(u.dl, OM_DL_NONE);
    u.sel = 4; om_onui_press(&u, OM_PK_A); CHECK_INT(u.dl, OM_DL_CONNTEST);   /* Connection test: its dialog */
    om_onui_press(&u, OM_PK_A); CHECK_INT(u.dl, OM_DL_NONE);
    u.sel = 1; om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.sc, OM_SC_NAME); CHECK_STR(u.edit, "WARY"); CHECK_INT(u.cur, 4);   /* renaming: from the name, at its end */
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_ST);       /* WARYA, Done */
    CHECK_STR(u.me, "WARYA"); act_is(&u, OM_LA_NAME, 0, 0);
    CHECK_INT(u.sc, OM_SC_SETTINGS); CHECK_INT(u.sel, 1); CHECK_INT(u.sess.st, OM_SS_ONLINE);
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_X);   /* X: back, still online */
    CHECK_INT(u.sc, OM_SC_SETTINGS); CHECK_INT(u.sess.st, OM_SS_ONLINE); CHECK_INT(u.act.kind, OM_LA_NONE);
    CHECK_STR(u.me, "WARYA");
    om_onui_press(&u, OM_PK_A); presses(&u, OM_PK_B, 6);           /* B to empty, then once more: back too */
    CHECK_INT(u.sc, OM_SC_SETTINGS); CHECK_INT(u.sess.st, OM_SS_ONLINE); CHECK_STR(u.me, "WARYA");
    u.sel = 5; om_onui_press(&u, OM_PK_A); CHECK_INT(u.sc, OM_SC_TERMS);
    om_onui_press(&u, OM_PK_B); CHECK_INT(u.sc, OM_SC_SETTINGS); CHECK_INT(u.sel, 5);
    u.sel = 6; om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.dl, OM_DL_DISCONNECT); CHECK_INT(u.dl_sel, 1);
    om_onui_press(&u, OM_PK_B); om_onui_press(&u, OM_PK_B); CHECK_INT(u.sc, OM_SC_LOBBY);
    /* the classic link: the library's Classic Online folder (no list of its own), still online */
    u.sel = 9; hl(&u, OM_HL_CLASSIC, 0, 0, "");
    om_onui_press(&u, OM_PK_R); CHECK_STR(u.dl_title, "Classic games"); om_onui_press(&u, OM_PK_R);
    om_onui_press(&u, OM_PK_A); CHECK_INT(u.sc, OM_SC_LIBRARY); CHECK_INT(u.classic, 1);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sess.st, OM_SS_ONLINE);
}

/* our own row in the Lobby's players (ongluerooms.c om_glue_peer, row 0): A on it does nothing */
static void own_row(void)
{
    om_onui u;
    om_onui_init(&u, "WARY");
    u.sess.st = OM_SS_ONLINE; u.sc = OM_SC_LOBBY; u.sel = 1;
    hl(&u, OM_HL_PEER, 0, OM_HLP_LOBBY, "WARY");
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(u.act.kind, OM_LA_NONE); CHECK_INT(u.dl, OM_DL_NONE);
    u.sc = OM_SC_PLAYERS;
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.sc, OM_SC_PLAYERS); CHECK_INT(u.act.kind, OM_LA_NONE);
    hl(&u, OM_HL_PEER, 4, OM_HLP_LOBBY, "ORIN");                  /* another player still opens */
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.sc, OM_SC_PLAYER);
}

/* no Ready: Y in a seat sends nothing, A on our seat offers none, the bar has none; the host's Start needs only the
 * game's players */
static void no_ready(void)
{
    static const om_game_rules g4 = { 4, 2, 1 };
    om_onui u;
    om_hint h[7];
    int i, k, n;
    om_onui_init(&u, "WARY");
    u.sess.st = OM_SS_ONLINE; u.sess.in_room = 1; u.sc = OM_SC_ROOM;
    om_room_init(&u.room, "RUDGER", &g4, 0);
    om_room_join(&u.room, "WARY", 0);
    i = om_room_find(&u.room, "WARY");
    CHECK_INT(u.room.m[i].role, OM_RM_PLAYER);
    om_onui_press(&u, OM_PK_Y);
    CHECK_INT(u.act.kind, OM_LA_NONE); CHECK_INT(u.room.m[i].st, OM_ST_NOT_READY); CHECK_INT(u.dl, OM_DL_NONE);
    u.sel = 1;                                                    /* our seat, P2: Watch only (one action: done at once) */
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.act.kind, OM_LA_SEAT); CHECK_INT(u.act.a, OM_LA_SEAT_NONE);
    om_onui_init(&u, "WARY");
    u.sess.st = OM_SS_ONLINE; u.sess.in_room = 1; u.sc = OM_SC_ROOM;
    om_room_init(&u.room, "RUDGER", &g4, 0);
    om_room_join(&u.room, "WARY", 0);
    u.sel = 1;
    n = om_hints(&u, h);
    for (k = 0; k < n; k++) CHECK(strcmp(h[k].label, "Ready") && strcmp(h[k].label, "Not ready"));
    om_room_init(&u.room, "WARY", &g4, 0);                        /* we host: Start with a guest not ready */
    om_room_join(&u.room, "ORIN", 0);
    u.is_host = 1;
    om_onui_press(&u, OM_PK_ST);
    CHECK_INT(u.act.kind, OM_LA_START); CHECK_INT(u.room.phase, OM_PH_PLAYING);
    u.act.kind = OM_LA_NONE; u.room.phase = OM_PH_ROOM; u.sel = 2;  /* the host's Y: Change game, back on this row */
    om_onui_press(&u, OM_PK_Y);
    CHECK_INT(u.act.kind, OM_LA_GAMES); CHECK_INT(u.act_seat, 2); CHECK_INT(u.sc, OM_SC_CHANGE_GAME);
    u.act.kind = OM_LA_NONE; u.is_host = 0; u.sc = OM_SC_ROOM;    /* a guest's Y: nothing */
    om_onui_press(&u, OM_PK_Y);
    CHECK_INT(u.act.kind, OM_LA_NONE);
}

/* the host's Room and Delay are rows on the room screen, reached by the cursor seated or watching and changed with A,
 * Left or Right; no popup on the host's own seat; guests only read them */
static void room_settings(void)
{
    static const om_game_rules g4 = { 4, 2, 1 }, g10 = { 10, 2, 1 };
    om_onui u;
    char v[16];
    int i;
    om_onui_init(&u, "WARY");
    u.sess.st = OM_SS_ONLINE; u.sess.in_room = 1; u.sc = OM_SC_ROOM; u.is_host = 1;
    om_room_init(&u.room, "WARY", &g4, 0);
    u.sel = 0;
    u.sel = om_onui_room_nav(&u, OM_PK_UP); CHECK_INT(u.sel, OM_RROW_PING);    /* up from the seats */
    om_onui_press(&u, OM_PK_RIGHT); om_onui_press(&u, OM_PK_LEFT);  /* nothing by accident: only A opens the choices */
    CHECK_INT(u.room.ping_max, 0); CHECK_INT(u.act.kind, OM_LA_NONE); CHECK_INT(u.dl, OM_DL_NONE);
    om_onui_press(&u, OM_PK_A); CHECK_INT(u.dl, OM_DL_CHOICES); CHECK_INT(u.dl_sel, 0);
    om_onui_press(&u, OM_PK_DOWN); CHECK_INT(u.room.ping_max, 0); CHECK_INT(u.act.kind, OM_LA_NONE);
    om_onui_press(&u, OM_PK_A); CHECK_INT(u.room.ping_max, 150); act_is(&u, OM_LA_PINGS, 15, 0); CHECK_INT(u.dl, OM_DL_NONE);
    om_onui_press(&u, OM_PK_A); CHECK_INT(u.dl_sel, 1);             /* on the one it is */
    om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_NONE, 0, 0);       /* taken again: nothing is sent */
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_UP); om_onui_press(&u, OM_PK_B);   /* B: as it was */
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.room.ping_max, 150); act_is(&u, OM_LA_NONE, 0, 0);
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_UP); om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_PINGS, 0, 0);
    u.sel = om_onui_room_nav(&u, OM_PK_UP); CHECK_INT(u.sel, OM_RROW_DELAY);
    u.sel = om_onui_room_nav(&u, OM_PK_UP); CHECK_INT(u.sel, OM_RROW_PRIV);
    CHECK_INT(om_onui_room_nav(&u, OM_PK_UP), OM_RROW_PRIV);
    CHECK_INT(om_onui_room_nav(&u, OM_PK_LEFT), OM_RROW_PRIV);    /* Left / Right never move */
    u.sel = om_onui_room_nav(&u, OM_PK_DOWN); CHECK_INT(u.sel, OM_RROW_DELAY);
    CHECK_INT(om_onui_room_nav(&u, OM_PK_RIGHT), OM_RROW_DELAY);
    CHECK_INT(om_onui_room_nav(&u, OM_PK_DOWN), OM_RROW_PING);
    u.sel = OM_RROW_PING; CHECK_INT(om_onui_room_nav(&u, OM_PK_DOWN), 0);   /* down: P1 */
    u.sel = OM_RROW_PRIV;
    om_onui_press(&u, OM_PK_A); CHECK_INT(u.room.priv, 0); CHECK_INT(u.dl, OM_DL_CHOICES);
    om_onui_press(&u, OM_PK_DOWN); om_onui_press(&u, OM_PK_A); CHECK_INT(u.room.priv, 1); CHECK_INT(u.dl, OM_DL_NONE);
    act_is(&u, OM_LA_PRIVATE, 1, 0);
    CHECK_STR(om_onui_term(&u), "Private");
    om_onui_press(&u, OM_PK_RIGHT); om_onui_press(&u, OM_PK_LEFT); CHECK_INT(u.room.priv, 1); act_is(&u, OM_LA_NONE, 0, 0);
    om_onui_press(&u, OM_PK_DOWN); act_is(&u, OM_LA_NONE, 0, 0);  /* the D-pad's Up / Down are the glue's moves */
    om_room_join(&u.room, "ORIN", 0);                              /* someone joins: the cursor stays on the row */
    om_room_join(&u.room, "KAZ", 1);
    CHECK_INT(u.sel, OM_RROW_PRIV);
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_UP); om_onui_press(&u, OM_PK_A); CHECK_INT(u.room.priv, 0);
    u.sel = OM_RROW_DELAY; om_onui_press(&u, OM_PK_Y);            /* Y from a setting: back on it */
    CHECK_INT(u.sc, OM_SC_CHANGE_GAME); om_onui_press(&u, OM_PK_B);
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.sel, OM_RROW_DELAY);
    memset(&u.act, 0, sizeof u.act);
    u.sel = 0; u.n_acts = 0; om_onui_press(&u, OM_PK_A);          /* our seat: Watch at once, no popup */
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.n_acts, 1); act_is(&u, OM_LA_SEAT, OM_LA_SEAT_NONE, 0);
    CHECK_INT(u.room.m[om_room_find(&u.room, "WARY")].role, OM_RM_WATCHER);
    u.sel = 0; u.sel = om_onui_room_nav(&u, OM_PK_UP);            /* watching: the rows are still there */
    CHECK_INT(u.sel, OM_RROW_PING);
    u.sel = om_onui_room_nav(&u, OM_PK_UP); CHECK_INT(u.sel, OM_RROW_DELAY);
    om_onui_press(&u, OM_PK_RIGHT); CHECK_INT(u.room.dmode, OM_DM_ADAPTIVE); act_is(&u, OM_LA_NONE, 0, 0);
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_DOWN); om_onui_press(&u, OM_PK_RIGHT);
    CHECK_INT(u.fix, 0); om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.room.dmode, OM_DM_FIXED); act_is(&u, OM_LA_DELAY, OM_DM_FIXED, 0);   /* a helper that takes no number */
    u.room.dmode_fix = 0;                                          /* one that does: measured, 6 .. 20, both ends stop */
    om_onui_press(&u, OM_PK_A); CHECK_INT(u.dl_sel, OM_DM_FIXED); CHECK_INT(u.fix, 0);
    om_onui_press(&u, OM_PK_LEFT); CHECK_INT(u.fix, 0);
    om_onui_press(&u, OM_PK_RIGHT); CHECK_INT(u.fix, OM_FIX_MIN);
    for (i = 0; i < 20; i++) om_onui_press(&u, OM_PK_RIGHT);
    CHECK_INT(u.fix, OM_FIX_MAX);
    for (i = 0; i < 10; i++) om_onui_press(&u, OM_PK_LEFT);
    om_onui_press(&u, OM_PK_A); CHECK_INT(u.room.dmode_fix, 10); act_is(&u, OM_LA_DELAY, OM_DM_FIXED, 10);
    om_onui_delay_value(v, u.room.dmode, u.room.dmode_fix); CHECK_STR(v, "Fixed 10");
    om_onui_press(&u, OM_PK_A); CHECK_INT(u.fix, 10);              /* open again: the number it has, */
    om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_B); CHECK_INT(u.room.dmode_fix, 10);    /* kept with B */
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_UP); om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.room.dmode_fix, 0); act_is(&u, OM_LA_DELAY, OM_DM_ADAPTIVE, 0);
    om_onui_delay_value(v, OM_DM_FIXED, 0); CHECK_STR(v, "Fixed"); om_onui_delay_value(v, OM_DM_FIXED, 6); CHECK_STR(v, "Fixed 6");
    om_onui_press(&u, OM_PK_A); u.is_host = 0; ev(&u, OM_LE_ROOM, 0); CHECK_INT(u.dl, OM_DL_NONE);   /* another is host now */
    u.is_host = 1;
    u.is_host = 0;                                                 /* a guest: read only, never reached */
    u.sel = 0; CHECK_INT(om_onui_room_nav(&u, OM_PK_UP), 0);
    u.sel = OM_RROW_PRIV; om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_RIGHT);
    CHECK_INT(u.room.priv, 0); CHECK_INT(u.act.kind, OM_LA_NONE);
    CHECK_INT(om_onui_room_nav(&u, OM_PK_DOWN), 0);
    u.is_host = 1;                                                 /* the seats' columns: 1 up to 5, else 2 */
    u.sel = 0; CHECK_INT(om_onui_room_nav(&u, OM_PK_DOWN), 1);    /* 4 seats, one column: P1 -> P2 */
    u.sel = 3; CHECK_INT(om_onui_room_nav(&u, OM_PK_DOWN), OM_RROW_WAIT);   /* the last seat -> the waiting area */
    u.sel = 1; CHECK_INT(om_onui_room_nav(&u, OM_PK_UP), 0);
    u.sel = 0; CHECK_INT(om_onui_room_nav(&u, OM_PK_RIGHT), OM_RROW_WAIT);   /* one column: right is the waiting area */
    u.room.g = g10;
    u.sel = 0; CHECK_INT(om_onui_room_nav(&u, OM_PK_DOWN), 2);    /* 10 seats, two columns */
    u.sel = 0; CHECK_INT(om_onui_room_nav(&u, OM_PK_RIGHT), 1);
    u.sel = 1; CHECK_INT(om_onui_room_nav(&u, OM_PK_UP), OM_RROW_PING);
    u.sel = 10; CHECK_INT(om_onui_room_nav(&u, OM_PK_UP), OM_RROW_WAIT);   /* the first after the seats: its button */
    u.sel = 10; CHECK_INT(om_onui_room_nav(&u, OM_PK_LEFT), 9);
    u.sel = 1; CHECK_INT(om_onui_room_nav(&u, OM_PK_RIGHT), OM_RROW_WAIT);
    u.sel = OM_RROW_WAIT;
    CHECK_INT(om_onui_room_nav(&u, OM_PK_DOWN), 10); CHECK_INT(om_onui_room_nav(&u, OM_PK_LEFT), 9);
    CHECK_INT(om_onui_room_nav(&u, OM_PK_UP), OM_RROW_PING);
    u.is_host = 0; CHECK_INT(om_onui_room_nav(&u, OM_PK_UP), OM_RROW_WAIT);
}

/* the waiting area is a button in it, as the seats are; a seated player goes to watch there, a watcher joins or
 * leaves the line from it, and a watcher takes a seat with A on an open one */
static void wait_button(void)
{
    static const om_game_rules g2 = { 2, 2, 1 };
    om_onui u;
    int i;
    om_onui_init(&u, "WARY");
    u.sess.st = OM_SS_ONLINE; u.sess.in_room = 1; u.sc = OM_SC_ROOM;
    om_room_init(&u.room, "RUDGER", &g2, 0);
    om_room_join(&u.room, "WARY", 0);
    i = om_room_find(&u.room, "WARY");
    CHECK_INT(u.room.m[i].role, OM_RM_PLAYER);
    CHECK_STR(om_onui_wait_label(&u), "Watch");
    u.sel = OM_RROW_WAIT; om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.dl, OM_DL_NONE); act_is(&u, OM_LA_SEAT, OM_LA_SEAT_NONE, 0);
    CHECK_INT(u.room.m[i].role, OM_RM_WATCHER); CHECK_INT(u.sel, OM_RROW_WAIT);
    CHECK_STR(om_onui_wait_label(&u), "Join the wait line");
    CHECK_STR(om_onui_term(&u), "Watching");
    om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_WAIT, 0, 0);
    CHECK(u.room.m[i].queue); CHECK_INT(u.sel, OM_RROW_WAIT);
    CHECK_STR(om_onui_wait_label(&u), "Leave the wait line");
    om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_UNWAIT, 0, 0);
    CHECK_INT(u.room.m[i].queue, 0);
    u.sel = 1; om_onui_press(&u, OM_PK_A);                         /* an open seat, P2: taken at once */
    CHECK_INT(u.dl, OM_DL_NONE); act_is(&u, OM_LA_SEAT, 1, 0);
    CHECK_INT(u.room.m[i].role, OM_RM_PLAYER);
    u.sel = OM_RROW_WAIT; u.mv = 1; om_onui_press(&u, OM_PK_A);    /* the host's move pending: the button waits */
    CHECK_INT(u.room.m[i].role, OM_RM_PLAYER); u.mv = 0;
}

static void list_step(void)
{   /* the Online lists wrap as the menu's do; a held repeat stops at the ends */
    CHECK_INT(om_onui_step(0, 4, OM_PK_UP), 3);
    CHECK_INT(om_onui_step(3, 4, OM_PK_DOWN), 0);
    CHECK_INT(om_onui_step(0, 4, OM_PK_UP | OM_PK_REP), 0);
    CHECK_INT(om_onui_step(3, 4, OM_PK_DOWN | OM_PK_REP), 3);
    CHECK_INT(om_onui_step(1, 4, OM_PK_DOWN | OM_PK_REP), 2);
    CHECK_INT(om_onui_step(2, 4, OM_PK_UP), 1);
    CHECK_INT(om_onui_step(0, 1, OM_PK_DOWN), 0);
    CHECK_INT(om_onui_step(0, 0, OM_PK_DOWN), 0);
    CHECK_INT(om_onui_step(2, 4, OM_PK_A), 2);
}

/* Z in a room: the room list with the room kept; B, Z or A on our own row goes back, nothing is sent */
static void rooms_from_a_room(void)
{
    static const om_game_rules g4 = { 4, 2, 1 };
    om_onui u;
    om_onui_init(&u, "ANNA");
    u.sess.st = OM_SS_ONLINE; u.sess.in_room = 1; u.sc = OM_SC_ROOM;
    om_room_init(&u.room, "RUDGER", &g4, 0);
    om_room_join(&u.room, "ANNA", 0);
    om_onui_press(&u, OM_PK_Z);
    CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(u.sess.in_room, 1); CHECK_INT(u.act.kind, OM_LA_NONE);
    om_onui_press(&u, OM_PK_B);
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.dl, OM_DL_NONE);       /* not the library, not "Leave the room?" */
    om_onui_press(&u, OM_PK_Z);
    u.hl.kind = OM_HL_ROOM; u.hl.id = 4; u.hl.flags = 0; strcpy(u.hl.name, "LEO");
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "Leave your room first"); CHECK_INT(u.act.kind, OM_LA_NONE);
    om_onui_press(&u, OM_PK_A);
    u.hl.kind = OM_HL_CREATE;
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_INT(u.act.kind, OM_LA_NONE); CHECK_INT(u.sess.in_room, 1);
    om_onui_press(&u, OM_PK_A);
    u.hl.kind = OM_HL_ROOM; u.hl.flags = OM_HLF_MINE; strcpy(u.hl.name, "RUDGER");
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.dl, OM_DL_NONE);
    om_onui_press(&u, OM_PK_Z);
    om_onui_press(&u, OM_PK_Z);
    CHECK_INT(u.sc, OM_SC_ROOM);
    om_onui_press(&u, OM_PK_Z);                                     /* the Classic Online row: the library, ours kept */
    memset(&u.hl, 0, sizeof u.hl); u.hl.kind = OM_HL_CLASSIC;
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.sc, OM_SC_LIBRARY); CHECK_INT(u.classic, 1); CHECK_INT(u.sess.in_room, 1); CHECK_INT(u.act.kind, OM_LA_NONE);
    u.sel = 0;
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_B);          /* Online again, B */
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.sess.in_room, 1);
    u.is_host = 1; u.mv = 1;                                        /* "Move to a seat" half done: dropped */
    om_onui_press(&u, OM_PK_Z);
    CHECK_INT(u.mv, 0);
}

/* a refusal's words by its number (the helper's ERROR, or a ROOM's note): 28 is a seat or a join refused over a disc
 * (sbc.h SB_E_DISC), whose reason the helper gives in the room's news line */
static void refusal_words(void)
{
    om_onui u;
    om_onui_init(&u, "WARY");
    u.sess.in_room = 1; u.sc = OM_SC_ROOM;
    ev(&u, OM_LE_REFUSED, 28);
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, OM_ONUI_DISC); CHECK_STR(u.dl_line, "");
    CHECK_STR(OM_ONUI_DISC, "This room needs matching discs");   /* whose disc is behind the menu cannot tell */
    CHECK_INT(u.sess.in_room, 1); CHECK_INT(u.sc, OM_SC_ROOM);
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.dl, OM_DL_NONE);
    ev(&u, OM_LE_LEFT, 28);                                        /* the host refused our JOIN: out, the same words */
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_STR(u.dl_title, OM_ONUI_DISC);
    om_onui_press(&u, OM_PK_A);
    u.sess.in_room = 1;
    ev(&u, OM_LE_LEFT, 0);                                         /* the others as they were */
    CHECK_STR(u.dl_title, "You're no longer in the room");
    ev(&u, OM_LE_REFUSED, 27); CHECK_STR(u.dl_title, "Not possible right now");
    ev(&u, OM_LE_REFUSED, 30); CHECK_STR(u.dl_title, "Not possible right now");
    ev(&u, OM_LE_REFUSED, 23); CHECK_STR(u.dl_title, "Not everyone here has the game");
    ev(&u, OM_LE_REFUSED, 6); CHECK_STR(u.dl_title, "That player isn't linked");
}

/* the host picks a game one player lacks: the host is asked ("BEN doesn't have X" / "Remove BEN and play it?"),
 * nobody is moved unasked, and Remove asks the link for both steps in one request */
static void remove_prompt(void)
{
    static const om_game_rules g2 = { 2, 2, 1 };
    om_onui u;
    om_onui_init(&u, "FARKUS");
    u.sess.st = OM_SS_ONLINE; u.sess.in_room = 1; u.is_host = 1;
    om_room_init(&u.room, "FARKUS", &g2, 0);
    om_room_join(&u.room, "BEN", 0);
    u.sc = OM_SC_CHANGE_GAME; u.act_seat = 1;
    om_onui_remove_q(&u, "BEN", 0xAAAA0002u);
    CHECK_INT(u.dl, OM_DL_REMOVE); CHECK_INT(u.dl_sel, 1);         /* asked, on Cancel: a stray A removes nobody */
    CHECK_STR(u.rm, "BEN"); CHECK_INT(u.rm_game, 0xAAAA0002u);
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.sel, 1);              /* over the room, on the place Change game came from */
    act_is(&u, OM_LA_NONE, 0, 0);                                  /* asking sends nothing */
    om_onui_press(&u, OM_PK_A);                                    /* A on Cancel */
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_ROOM); act_is(&u, OM_LA_NONE, 0, 0);
    CHECK_INT(u.room.n, 2); CHECK(om_room_find(&u.room, "BEN") >= 0);   /* BEN is where he was */
    u.sc = OM_SC_CHANGE_GAME;
    om_onui_remove_q(&u, "BEN", 0xAAAA0002u);
    om_onui_press(&u, OM_PK_B);                                    /* B: Cancel too */
    CHECK_INT(u.dl, OM_DL_NONE); act_is(&u, OM_LA_NONE, 0, 0); CHECK_INT(u.room.n, 2);
    u.sc = OM_SC_CHANGE_GAME;
    om_onui_remove_q(&u, "BEN", 0xAAAA0002u);
    om_onui_press(&u, OM_PK_LEFT); CHECK_INT(u.dl_sel, 0);         /* Remove */
    om_onui_press(&u, OM_PK_RIGHT); CHECK_INT(u.dl_sel, 1);
    om_onui_press(&u, OM_PK_LEFT);
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_ROOM);
    act_is(&u, OM_LA_SETGAME, 1, 0xAAAA0002u);                     /* one request: BEN out, then that game (onglueact.c) */
    CHECK_INT(u.room.n, 2);                                        /* the helper's ROOM takes him off the screen */
    u.sc = OM_SC_CHANGE_GAME; u.is_host = 0;                       /* never a guest's question */
    om_onui_remove_q(&u, "BEN", 5); CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_CHANGE_GAME);
    u.is_host = 1; u.sc = OM_SC_ROOM;                              /* nor off Change game */
    om_onui_remove_q(&u, "BEN", 5); CHECK_INT(u.dl, OM_DL_NONE);
    u.sc = OM_SC_CHANGE_GAME; u.dl = OM_DL_INVITE;                 /* nor over another box */
    om_onui_remove_q(&u, "BEN", 5); CHECK_INT(u.dl, OM_DL_INVITE); CHECK_INT(u.sc, OM_SC_CHANGE_GAME);
    u.dl = OM_DL_NONE;
    om_onui_remove_q(&u, "", 5); CHECK_INT(u.dl, OM_DL_NONE);      /* nor with nobody or no game to name */
    om_onui_remove_q(&u, "BEN", 0); CHECK_INT(u.dl, OM_DL_NONE);
    CHECK_INT(u.rm_game, 0xAAAA0002u);                             /* (none of those kept anything) */
    om_onui_remove_q(&u, "WWWWWWWWWWWW", 7);                       /* the longest name: whole */
    CHECK_INT(u.dl, OM_DL_REMOVE); CHECK_STR(u.rm, "WWWWWWWWWWWW"); CHECK_INT(u.rm_game, 7);
    ev(&u, OM_LE_LEFT, 0);                                         /* the room closed under the question: said instead */
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_INT(u.sc, OM_SC_LOBBY);
    om_onui_press(&u, OM_PK_A); act_is(&u, OM_LA_NONE, 0, 0);
}

/* the host's Start while a player is on the way back: who is missing, the cursor on Wait; it goes when they are here */
static void start_too_early(void)
{
    om_onui u;
    om_onui_init(&u, "WARY");
    u.sess.st = OM_SS_ONLINE; u.sess.in_room = 1; u.sc = OM_SC_ROOM; u.is_host = 1;
    om_room_init(&u.room, "WARY", &k_card[0].g, 0);
    om_room_join(&u.room, "ORIN", 0);
    u.room.m[1].st = OM_ST_RETURNING;
    om_onui_press(&u, OM_PK_ST);
    CHECK_INT(u.dl, OM_DL_NOT_BACK); CHECK_INT(u.dl_sel, 1); CHECK_INT(u.act.kind, OM_LA_NONE);
    om_onui_press(&u, OM_PK_A);                                    /* Wait */
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.act.kind, OM_LA_NONE);
    om_onui_press(&u, OM_PK_ST); om_onui_press(&u, OM_PK_B);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.act.kind, OM_LA_NONE);
    om_onui_press(&u, OM_PK_ST);
    ev(&u, OM_LE_ROOM, 0); CHECK_INT(u.dl, OM_DL_NOT_BACK);
    u.room.m[1].st = OM_ST_NOT_READY;
    ev(&u, OM_LE_ROOM, 0); CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.act.kind, OM_LA_NONE);
    u.room.m[1].st = OM_ST_RECONNECTING;
    om_onui_press(&u, OM_PK_ST); om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);   /* Start anyway */
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.act.kind, OM_LA_START);
}

int main(void)
{
    start_too_early();
    remove_prompt();
    refusal_words();
    invite_toast();
    rooms_from_a_room();
    host_online();
    no_ready();
    list_step();
    room_settings();
    wait_button();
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
