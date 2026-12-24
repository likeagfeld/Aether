/* menu/host-tests/test_onsess.c -- Aether Online: the session and names. BSD-3-Clause. */
#include "th.h"
#include "onsess.h"

int main(void)
{
    om_sess s;
    int k;
    om_sess_init(&s);
    CHECK_INT(s.st, OM_SS_OFF);
    CHECK_INT(om_sess_needs_disconnect(&s, OM_LK_NORMAL), 0);
    om_sess_connect(&s);
    CHECK_INT(s.st, OM_SS_CONNECTING);
    om_sess_failed(&s);                                     /* e.g. no modem: back offline */
    CHECK_INT(s.st, OM_SS_OFF);
    om_sess_connect(&s);
    om_sess_connected(&s);
    CHECK_INT(s.st, OM_SS_ONLINE);
    CHECK_INT(om_sess_needs_disconnect(&s, OM_LK_NORMAL), 1);
    CHECK_INT(om_sess_needs_disconnect(&s, OM_LK_CLASSIC), 1);
    CHECK_INT(om_sess_needs_disconnect(&s, OM_LK_ROOM), 0);
    s.in_room = 1;
    CHECK_INT(om_sess_can_rename(&s), 0);                   /* locked in a room */
    om_sess_link_lost(&s);
    CHECK_INT(s.st, OM_SS_RECONNECTING);
    CHECK_INT(s.tries, 1);
    CHECK_INT(s.in_room, 1);                                /* seat held while retrying */
    om_sess_connected(&s);
    CHECK_INT(s.st, OM_SS_ONLINE);
    CHECK_INT(s.tries, 0);
    om_sess_link_lost(&s);
    for (k = 0; k < OM_RECONNECT_TRIES - 1; k++) { om_sess_failed(&s); CHECK_INT(s.st, OM_SS_RECONNECTING); }
    CHECK_INT(s.tries, OM_RECONNECT_TRIES);
    om_sess_failed(&s);                                     /* the 5th try failed */
    CHECK_INT(s.st, OM_SS_OFF);
    CHECK_INT(s.in_room, 0);
    CHECK_INT(om_sess_can_rename(&s), 1);
    om_sess_connect(&s); om_sess_connected(&s); s.in_room = 1;
    om_sess_disconnect(&s);
    CHECK_INT(s.st, OM_SS_OFF);
    CHECK_INT(s.in_room, 0);
    CHECK_INT(om_name_valid("WARY"), 1);
    CHECK_INT(om_name_valid("WARY_F2"), 1);
    CHECK_INT(om_name_valid(""), 0);
    CHECK_INT(om_name_valid("wary"), 0);
    CHECK_INT(om_name_valid("ABCDEFGHIJKLM"), 0);           /* 13 */
    CHECK_INT(om_name_valid("ABCDEFGHIJKL"), 1);            /* 12 */
    CHECK_INT(om_name_valid("GA RY"), 0);
    return th_done("test_onsess");
}
