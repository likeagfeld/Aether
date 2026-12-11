/* menu/host-tests/test_onpriv.c -- private rooms (user request 2026-12-03: every room was public). New room opens a
 * public room (OM_LA_CREATE a = 0); the host's Room row (onui.h OM_RROW_PRIV) makes it private or public (OM_LA_PRIVATE,
 * RO_PRIVATE); a private room refuses a join that was not invited and lets an invited player in. Symptom when RED: the
 * host cannot close the room, or a private room is open to everyone. BSD-3-Clause. */
#include "th.h"
#include "onui.h"

static const om_ongame k_game = { "Bomberman", 1, { 10, 2, 1 }, { 0 } };

/* A on the Room row */
static void flip(om_onui *u)
{
    u->sel = OM_RROW_PRIV;
    om_onui_press(u, OM_PK_A);
    CHECK_INT(u->dl, OM_DL_NONE);
}

int main(void)
{
    om_onui u;
    om_room *r = &u.room;
    int i;
    om_onui_init(&u, "FARKUS");
    om_onui_set_card(&k_game, 1);
    u.sess.st = OM_SS_ONLINE;
    u.sc = OM_SC_LOBBY;
    u.hl.kind = OM_HL_CREATE;

    /* New room: public */
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.sc, OM_SC_ROOM);
    CHECK_INT(u.act.kind, OM_LA_CREATE);
    CHECK_INT(u.act.a, 0);                                 /* RO_CREATE a = public */
    CHECK_INT(r->priv, 0);

    /* the host's Room row: Private, each change sent to the helper */
    memset(&u.act, 0, sizeof u.act);
    flip(&u);
    CHECK_INT(u.act.kind, OM_LA_PRIVATE);
    CHECK_INT(u.act.a, 1);
    CHECK_INT(r->priv, 1);

    /* not invited: refused; invited: in */
    CHECK_INT(om_room_join(r, "RUDGER", 0), OM_RR_PRIVATE);
    CHECK_INT(om_room_find(r, "RUDGER"), -1);
    CHECK_INT(om_room_invite(r, "FARKUS", "MAYU"), OM_RR_OK);
    CHECK_INT(om_room_join(r, "MAYU", 0), OM_RR_OK);
    i = om_room_find(r, "MAYU");
    CHECK(i >= 0 && r->m[i].role == OM_RM_PLAYER);

    /* Public again */
    flip(&u);
    CHECK_INT(u.act.kind, OM_LA_PRIVATE);
    CHECK_INT(u.act.a, 0);
    CHECK_INT(r->priv, 0);
    CHECK_INT(om_room_join(r, "RUDGER", 0), OM_RR_OK);     /* open now */

    /* a guest cannot change it */
    u.is_host = 0;
    u.dl = OM_DL_NONE;
    strcpy(u.me, "MAYU");
    memset(&u.act, 0, sizeof u.act);
    u.sel = OM_RROW_PRIV;
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(r->priv, 0); CHECK_INT(u.act.kind, OM_LA_NONE);
    return th_done("test_onpriv");
}
