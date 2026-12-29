/* menu/host-tests/test_onwait.c -- a room's wait line and watchers (onuiroom.c): after the seats the line in its order
 * (NEXT UP), those watching, the invited; A on ourselves switches, and the cursor follows us. BSD-3-Clause. */
#include "th.h"
#include "onui.h"

static om_onui u;
static const om_game_rules k_four = { 4, 2, 1 };
static const char *at(uint8_t row)
{
    uint8_t seat;
    int m = om_onui_room_at(&u, row, &seat);
    return m >= 0 ? u.room.m[m].name : "-";
}

int main(void)
{
    om_room *r = &u.room;
    int i;
    om_onui_init(&u, "FARKUS");
    u.sc = OM_SC_ROOM;
    u.sess.in_room = 1;
    om_room_init(r, "RUDGER", &k_four, 0);
    om_room_join(r, "TOMMY", 1);                       /* watching, joined first */
    om_room_join(r, "ORIN", 0);                         /* a seat */
    om_room_join(r, "FARKUS", 1);
    om_room_join(r, "MAYU", 1);
    om_room_join(r, "NINA", 1);
    om_room_invite(r, "RUDGER", "DAN");
    CHECK_INT(om_room_wait(r, "MAYU"), OM_RR_OK);      /* MAYU first in line, then FARKUS (members' order differs) */
    CHECK_INT(om_room_wait(r, "FARKUS"), OM_RR_OK);

    /* the places: seats 0..3, then the line by its order, the watchers, the invited */
    CHECK_STR(at(0), "RUDGER");
    CHECK_STR(at(1), "ORIN");
    CHECK_STR(at(2), "-");                             /* open seats */
    CHECK_STR(at(3), "-");
    CHECK_STR(at(4), "MAYU");                          /* NEXT UP 1 */
    CHECK_STR(at(5), "FARKUS");                        /* NEXT UP 2 */
    CHECK_STR(at(6), "TOMMY");                         /* WATCHING */
    CHECK_STR(at(7), "NINA");
    CHECK_STR(at(8), "DAN");                           /* INVITED */
    CHECK_STR(at(9), "-");
    CHECK_INT(om_onui_room_place(r, om_room_find(r, "FARKUS")), 1);   /* our number in the line: 2 */
    CHECK_INT(om_onui_room_place(r, om_room_find(r, "ORIN")), -1);     /* a player: no place after the seats */
    for (i = 0; i < 5; i++) CHECK_INT(om_onui_room_place(r, om_onui_room_nth(r, (uint8_t)i)), i);
    CHECK_INT(om_onui_room_nth(r, 5), -1);

    /* A on ourselves in the line: its one action, "Watch instead" (the bar's A), done at once: we move to WATCHING,
     * the line renumbers (MAYU alone), the cursor follows us */
    u.sel = 5;
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.dl, OM_DL_NONE);                       /* no popup for one action */
    CHECK_INT(u.n_acts, 1);
    CHECK_INT(u.acts[0], OM_RA_UNWAIT);
    CHECK_STR(om_onui_ra_name(u.acts[0]), "Watch instead");
    CHECK_INT(u.act.kind, OM_LA_UNWAIT);               /* the helper hears it */
    CHECK_STR(at(4), "MAYU");
    CHECK_STR(at(5), "TOMMY");                         /* watchers in their order: TOMMY, FARKUS, NINA */
    CHECK_STR(at(6), "FARKUS");
    CHECK_STR(at(7), "NINA");
    CHECK_INT(u.sel, 6);                               /* still on us */
    CHECK_STR(at(u.sel), "FARKUS");

    /* from watching: "Join the wait line", to its end (after MAYU), the cursor with us */
    memset(&u.act, 0, sizeof u.act);
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.n_acts, 1);
    CHECK_STR(om_onui_ra_name(u.acts[0]), "Join the wait line");
    CHECK_INT(u.act.kind, OM_LA_WAIT);
    CHECK_STR(at(4), "MAYU");
    CHECK_STR(at(5), "FARKUS");
    CHECK_INT(u.sel, 5);

    /* MAYU leaves the line: we are next (place 0) */
    om_room_unwait(r, "MAYU");
    CHECK_STR(at(4), "FARKUS");
    CHECK_INT(om_onui_room_place(r, om_room_find(r, "FARKUS")), 0);
    return th_done("test_onwait");
}
