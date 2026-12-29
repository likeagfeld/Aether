/* menu/host-tests/test_onuibox.c -- Aether Online: what a box or a card was opened for stays, whatever the helper tells
 * meanwhile. BSD-3-Clause. */
#include "th.h"
#include "onui.h"
#include "onlink.h"

static const om_game_rules k_ten_seats = { 10, 2, 1 };

static void room_read(om_onui *u)
{
    om_lev e = { 0 };
    e.kind = OM_LE_ROOM;
    om_onui_event(u, &e);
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
/* the room as the helper tells it: the host WARY and those named */
static void room_is(om_onui *u, const char *first, const char *second)
{
    memset(u->room.m, 0, sizeof u->room.m);
    u->room.n = 0;
    om_room_join(&u->room, "WARY", 0);
    if (first) om_room_join(&u->room, first, 0);
    if (second) om_room_join(&u->room, second, 0);
    room_read(u);
}

static om_onui our_room(void)
{
    om_onui u;
    om_onui_init(&u, "WARY");
    u.sess.st = OM_SS_ONLINE; u.sess.in_room = 1; u.is_host = 1; u.sc = OM_SC_ROOM;
    u.room.g = k_ten_seats;
    return u;
}

static void open_actions(om_onui *u, const char *name)
{
    u->sel = (uint8_t)place(u, name);
    om_onui_press(u, OM_PK_A);
}

static void choose(om_onui *u, const char *name, uint8_t action)
{
    open_actions(u, name);
    CHECK_INT(u->dl, OM_DL_ROOM_ACT);
    while (u->acts[u->dl_sel] != action) om_onui_press(u, OM_PK_DOWN);
    om_onui_press(u, OM_PK_A);
}

static void a_player_leaves_behind_the_box(void)
{   /* the actions stay with the player they were opened for. That one gone, a notice takes the A meant for them */
    om_onui u = our_room();
    room_is(&u, "ORIN", "MAYU");
    open_actions(&u, "MAYU");
    CHECK_INT(u.dl, OM_DL_ROOM_ACT); CHECK_STR(u.dl_title, "MAYU");
    room_is(&u, "MAYU", 0);
    CHECK_INT(u.dl, OM_DL_ROOM_ACT); CHECK_STR(u.dl_title, "MAYU");
    while (u.acts[u.dl_sel] != OM_RA_KICK) om_onui_press(&u, OM_PK_DOWN);
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.act.kind, OM_LA_KICK); CHECK_INT(u.act.b, om_room_find(&u.room, "MAYU"));
    u.act.kind = OM_LA_NONE;

    room_is(&u, "ORIN", "MAYU");
    open_actions(&u, "ORIN");
    CHECK_STR(u.dl_title, "ORIN");
    room_is(&u, "MAYU", 0);
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "That player has left");
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.act.kind, OM_LA_NONE);

    room_is(&u, "ORIN", "MAYU");                                   /* "Move to a seat": the same */
    choose(&u, "MAYU", OM_RA_MOVE);
    room_is(&u, "MAYU", 0);
    CHECK_INT(u.mv, om_room_find(&u.room, "MAYU") + 1);
    room_is(&u, "ORIN", 0);
    CHECK_INT(u.mv, 0); CHECK_STR(u.dl_title, "That player has left");
    om_onui_press(&u, OM_PK_A);
    room_is(&u, 0, 0);                                             /* nobody chosen now: said once */
    CHECK_INT(u.dl, OM_DL_NONE);

    room_is(&u, "ORIN", 0);                                        /* we go to another room meanwhile: not a word */
    choose(&u, "ORIN", OM_RA_MOVE);
    {
        om_lev e = { 0 };
        e.kind = OM_LE_INVITE; strcpy(e.room, "RUDGER");
        om_onui_event(&u, &e);
    }
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.is_host, 0); CHECK_INT(u.mv, 0);
    room_is(&u, "RUDGER", 0);
    CHECK_INT(u.dl, OM_DL_NONE);
}

static void an_invite_waits_its_turn(void)
{   /* behind any open box, and back when the box over it is gone; in the library it is the Online row's */
    om_onui u;
    om_lev e = { 0 };
    om_onui_init(&u, "WARY");
    u.sess.st = OM_SS_ONLINE; u.sc = OM_SC_LOBBY;
    u.dl = OM_DL_DISCONNECT;
    e.kind = OM_LE_INVITE; strcpy(e.room, "RUDGER");
    om_onui_event(&u, &e);
    CHECK_INT(u.dl, OM_DL_DISCONNECT); CHECK_INT(u.badge, 1);
    om_onui_invite_due(&u);
    CHECK_INT(u.dl, OM_DL_DISCONNECT);
    u.dl = OM_DL_NONE; u.sc = OM_SC_LIBRARY;
    om_onui_invite_due(&u);
    CHECK_INT(u.dl, OM_DL_NONE);
    u.sc = OM_SC_LOBBY;
    om_onui_invite_due(&u);
    CHECK_INT(u.dl, OM_DL_INVITE); CHECK_STR(u.dl_line, "RUDGER");
    om_onui_press(&u, OM_PK_B);
    om_onui_invite_due(&u);
    CHECK_INT(u.dl, OM_DL_NONE);
}

static void an_answer_is_for_the_room_shown(void)
{   /* also when the link sends it late, another invite told meanwhile */
    om_onui u = our_room();
    om_lev e = { 0 };
    e.kind = OM_LE_INVITE; e.step = 5; strcpy(e.room, "RUDGER");
    om_onui_event(&u, &e);
    om_onui_press(&u, OM_PK_A);
    e.step = 6; strcpy(e.room, "LEO");
    om_onui_event(&u, &e);
    CHECK_INT(u.act.kind, OM_LA_ANSWER); CHECK_INT(u.act.a, 5); CHECK_INT(u.act.b, 1);
}

static void an_invite_ends_with_its_call(void)
{   /* the next call tells it again if it still stands, after its first room read ("Rejoin?") */
    om_onui u = our_room();
    om_lev e = { 0 };
    e.kind = OM_LE_INVITE; strcpy(e.room, "RUDGER");
    om_onui_event(&u, &e);
    u.dl = OM_DL_NONE; u.sync = 1;
    om_onui_invite_due(&u);
    CHECK_INT(u.dl, OM_DL_NONE);
    u.sync = 0; u.dl = OM_DL_DISCONNECT; u.dl_sel = 0;
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.sess.st, OM_SS_OFF); CHECK_INT(u.badge, 0);

    u = our_room();
    om_onui_event(&u, &e);
    e.kind = OM_LE_LINK_LOST; om_onui_event(&u, &e);
    CHECK_INT(u.badge, 1);                                         /* a redial keeps it */
    e.kind = OM_LE_STEP_FAIL; e.step = OM_STEP_MODEM;
    while (u.sess.st == OM_SS_RECONNECTING) om_onui_event(&u, &e);
    CHECK_INT(u.sess.st, OM_SS_OFF); CHECK_INT(u.badge, 0);
}

static void a_room_mates_card(void)
{   /* "Invite to a new room" goes to that player: by the link's number of them, never by 0, which is us */
    om_onui u = our_room();
    room_is(&u, "ORIN", "MAYU");
    u.room.m[om_room_find(&u.room, "ORIN")].peer = 9;
    choose(&u, "ORIN", OM_RA_CARD);
    CHECK_INT(u.sc, OM_SC_PLAYER);
    u.sel = 0; om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.act.kind, OM_LA_CREATE); CHECK_INT(u.inv_after, 9 + 1); CHECK_STR(u.sent, "ORIN");

    u = our_room();                                                /* one the link has no number of yet: only the room */
    room_is(&u, "ORIN", "MAYU");
    choose(&u, "MAYU", OM_RA_CARD);
    u.sel = 0; om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.act.kind, OM_LA_CREATE); CHECK_INT(u.inv_after, 0);
}

int main(void)
{
    a_player_leaves_behind_the_box();
    an_invite_waits_its_turn();
    an_answer_is_for_the_room_shown();
    an_invite_ends_with_its_call();
    a_room_mates_card();
    return th_done("test_onuibox");
}
