/* menu/host-tests/test_onroom.c -- Aether Online: one room's members, seats and rules. BSD-3-Clause. */
#include "th.h"
#include "onroom.h"

static const om_member *who(const om_room *r, const char *n)
{
    int i = om_room_find(r, n);
    return i < 0 ? 0 : &r->m[i];
}

static void seats_and_watchers(void)
{
    static const om_game_rules bomber = { 10, 2, 1 };   /* 10 seats, 2 to start, 1 per Saturn */
    om_room r;
    char nm[8];
    int k;
    om_room_init(&r, "WARY", &bomber, 0);
    CHECK_INT(om_room_in_room(&r), 1);
    CHECK_INT(om_member_seat(who(&r, "WARY")), 1);                /* the host starts on P1 */
    CHECK_INT(om_room_join(&r, "RUDGER", 0), OM_RR_OK);
    CHECK_INT(om_member_seat(who(&r, "RUDGER")), 2);              /* Join takes the lowest free seat */
    CHECK_INT(om_room_join(&r, "DAN", 1), OM_RR_OK);              /* Watch */
    CHECK_INT(who(&r, "DAN")->role, OM_RM_WATCHER);
    CHECK_INT(om_member_seat(who(&r, "DAN")), 0);
    CHECK_INT(om_room_players(&r), 2);
    CHECK_INT(om_room_in_room(&r), 3);
    CHECK_INT(om_room_join(&r, "DAN", 0), OM_RR_BAD);             /* already in */
    CHECK_INT(om_room_take_seat(&r, "DAN", 2), OM_RR_TAKEN);      /* RUDGER's */
    CHECK_INT(om_room_take_seat(&r, "DAN", 11), OM_RR_BAD);       /* past the game's 10 seats */
    CHECK_INT(om_room_take_seat(&r, "DAN", 6), OM_RR_OK);         /* a watcher picks a free seat */
    CHECK_INT(who(&r, "DAN")->role, OM_RM_PLAYER);
    CHECK_INT(om_room_take_seat(&r, "RUDGER", 3), OM_RR_OK);      /* one per Saturn: a player moves */
    CHECK_INT(om_member_seat_count(who(&r, "RUDGER")), 1);
    CHECK_INT(om_room_free_seat(&r), 2);
    CHECK_INT(om_room_watch(&r, "DAN"), OM_RR_OK);
    CHECK_INT(om_member_seat(who(&r, "DAN")), 0);
    CHECK_INT(om_room_set_ready(&r, "RUDGER", 1), OM_RR_OK);
    CHECK_INT(who(&r, "RUDGER")->st, OM_ST_READY);
    CHECK_INT(om_room_set_ready(&r, "DAN", 1), OM_RR_BAD);        /* watchers don't ready up */
    CHECK_INT(om_room_take_seat(&r, "RUDGER", 4), OM_RR_OK);
    CHECK_INT(who(&r, "RUDGER")->st, OM_ST_NOT_READY);            /* a seat change clears Ready */
    CHECK_INT(om_room_take_seat(&r, "NOBODY", 4), OM_RR_BAD);
    for (k = 0; om_room_in_room(&r) < 12; k++) {                  /* fill the room */
        nm[0] = 'W'; nm[1] = (char)('A' + k); nm[2] = 0;
        CHECK_INT(om_room_join(&r, nm, 0), OM_RR_OK);
    }
    CHECK_INT(om_room_players(&r), 10);                           /* seats ran out: the rest watch */
    CHECK_INT(om_room_join(&r, "LATE", 1), OM_RR_FULL);
}

static void two_per_saturn(void)
{
    static const om_game_rules multi = { 10, 2, 2 };     /* a patch with 2 players per Saturn */
    om_room r;
    om_room_init(&r, "WARY", &multi, 0);
    CHECK_INT(om_room_take_seat(&r, "WARY", 2), OM_RR_OK);        /* adds P2: WARY now has P1 and P2 */
    CHECK_INT(om_member_seat_count(who(&r, "WARY")), 2);
    CHECK_INT(om_room_take_seat(&r, "WARY", 3), OM_RR_FULL);      /* 2 per Saturn */
    CHECK_INT(om_room_players(&r), 2);                            /* PLAYERS counts seats */
    CHECK_INT(om_room_in_room(&r), 1);                            /* the room counts people */
    CHECK_INT(om_room_give_up_seat(&r, "WARY", 1), OM_RR_OK);
    CHECK_INT(om_member_seat(who(&r, "WARY")), 2);
    CHECK_INT(om_room_give_up_seat(&r, "WARY", 1), OM_RR_BAD);    /* not WARY's any more */
}

static void join_checks(void)
{
    static const om_game_rules bomber = { 10, 2, 1 };
    om_room r;
    om_joiner ok = { 1, 1, 1 }, nogame = { 0, 0, 1 }, other = { 1, 0, 1 }, nolink = { 1, 1, 0 };
    om_room_init(&r, "RUDGER", &bomber, 1);                       /* private */
    CHECK_INT(om_room_check(&r, "WARY", &ok), OM_RR_PRIVATE);
    CHECK_INT(om_room_join(&r, "WARY", 0), OM_RR_PRIVATE);
    CHECK_INT(om_room_invite(&r, "WARY", "ORIN"), OM_RR_NOT_HOST); /* WARY isn't in the room */
    CHECK_INT(om_room_invite(&r, "RUDGER", "WARY"), OM_RR_OK);
    CHECK_INT(om_room_in_room(&r), 1);                            /* invited people are not counted */
    CHECK_INT(r.m[om_room_find(&r, "WARY")].role, OM_RM_INVITED);
    CHECK_INT(om_room_invite(&r, "RUDGER", "WARY"), OM_RR_BAD);   /* already invited */
    CHECK_INT(om_room_check(&r, "WARY", &nogame), OM_RR_NO_GAME);
    CHECK_INT(om_room_check(&r, "WARY", &other), OM_RR_OTHER_VERSION);
    CHECK_INT(om_room_check(&r, "WARY", &nolink), OM_RR_NO_LINK);
    CHECK_INT(om_room_check(&r, "WARY", &ok), OM_RR_OK);
    CHECK_INT(om_room_join(&r, "WARY", 0), OM_RR_OK);             /* the invite becomes a seat */
    CHECK_INT(r.m[om_room_find(&r, "WARY")].role, OM_RM_PLAYER);
    CHECK_INT(om_room_invite(&r, "RUDGER", "ORIN"), OM_RR_OK);
    CHECK_INT(om_room_decline(&r, "ORIN"), OM_RR_OK);
    CHECK_INT(om_room_find(&r, "ORIN"), -1);
    CHECK_INT(om_room_decline(&r, "WARY"), OM_RR_BAD);            /* not an invite */
}

static void host_powers(void)
{
    static const om_game_rules bomber = { 10, 2, 1 };
    om_room r;
    om_room_init(&r, "WARY", &bomber, 0);
    om_room_join(&r, "RUDGER", 0);                                /* P2 */
    om_room_join(&r, "MAYU", 0);                                  /* P3 */
    om_room_join(&r, "DAN", 1);                                   /* watching */
    CHECK_INT(om_room_to_watching(&r, "RUDGER", "MAYU"), OM_RR_NOT_HOST);
    CHECK_INT(om_room_to_watching(&r, "WARY", "MAYU"), OM_RR_OK);
    CHECK_INT(r.m[om_room_find(&r, "MAYU")].role, OM_RM_WATCHER);
    CHECK_INT(om_room_to_watching(&r, "WARY", "DAN"), OM_RR_BAD); /* already watching */
    CHECK_INT(om_room_move_seat(&r, "RUDGER", "WARY", 5), OM_RR_NOT_HOST);
    CHECK_INT(om_room_move_seat(&r, "WARY", "RUDGER", 7), OM_RR_OK);    /* free seat: RUDGER moves P2 -> P7 */
    CHECK_INT(om_member_seat(&r.m[om_room_find(&r, "RUDGER")]), 7);
    CHECK_INT(om_room_move_seat(&r, "WARY", "RUDGER", 1), OM_RR_OK);    /* taken: WARY and RUDGER swap */
    CHECK_INT(om_member_seat(&r.m[om_room_find(&r, "RUDGER")]), 1);
    CHECK_INT(om_member_seat(&r.m[om_room_find(&r, "WARY")]), 7);
    CHECK_INT(om_room_move_seat(&r, "WARY", "RUDGER", 11), OM_RR_BAD);  /* past the 10 seats */
    CHECK_INT(om_room_move_seat(&r, "WARY", "RUDGER", 7), OM_RR_OK);    /* swap back */
    CHECK_INT(om_room_remove(&r, "WARY", "WARY"), OM_RR_BAD);     /* not yourself */
    CHECK_INT(om_room_remove(&r, "WARY", "DAN"), OM_RR_OK);
    CHECK_INT(om_room_find(&r, "DAN"), -1);
    CHECK_STR(om_room_host(&r), "WARY");
    CHECK_INT(om_room_make_host(&r, "WARY", "RUDGER"), OM_RR_OK);
    CHECK_STR(om_room_host(&r), "RUDGER");
    CHECK_INT(om_room_make_host(&r, "WARY", "MAYU"), OM_RR_NOT_HOST);
    CHECK_INT(om_room_leave(&r, "RUDGER"), OM_RR_OK);             /* host leaves: lowest-seat player takes over */
    CHECK_STR(om_room_host(&r), "WARY");
    CHECK_INT(om_room_leave(&r, "WARY"), OM_RR_OK);               /* no players left: first watcher */
    CHECK_STR(om_room_host(&r), "MAYU");
    CHECK_INT(om_room_leave(&r, "MAYU"), OM_RR_CLOSED);
    CHECK_STR(om_room_host(&r), "");
}

static void game_phase(void)
{
    static const om_game_rules bomber = { 10, 2, 1 };
    om_room r;
    om_room_init(&r, "RUDGER", &bomber, 0);
    CHECK_INT(om_room_can_start(&r, "RUDGER"), OM_RR_WAIT);       /* 1 player, needs 2 */
    om_room_join(&r, "ORIN", 0);
    om_room_join(&r, "MAYU", 0);
    om_room_join(&r, "WARY", 0);
    om_room_join(&r, "NINA", 1);
    CHECK_INT(om_room_can_start(&r, "ORIN"), OM_RR_NOT_HOST);
    CHECK_INT(om_room_can_start(&r, "RUDGER"), OM_RR_OK);         /* no Ready: the host just starts */
    CHECK_INT(om_room_start(&r, "RUDGER"), OM_RR_OK);
    CHECK_INT(r.phase, OM_PH_PLAYING);
    CHECK_INT(r.m[om_room_find(&r, "ORIN")].st, OM_ST_PLAYING);
    CHECK_INT(om_room_take_seat(&r, "NINA", 6), OM_RR_BUSY);      /* no seat changes mid-game */
    CHECK_INT(om_room_join(&r, "VIC", 0), OM_RR_OK);              /* joining mid-game: watch until it ends */
    CHECK_INT(r.m[om_room_find(&r, "VIC")].role, OM_RM_WATCHER);
    CHECK_INT(om_room_left_game(&r, "WARY"), OM_RR_OK);
    CHECK_INT(r.m[om_room_find(&r, "WARY")].st, OM_ST_LEFT);
    CHECK_INT(om_member_seat(&r.m[om_room_find(&r, "WARY")]), 4); /* seat kept, no rejoin until the end */
    CHECK_INT(om_room_left_game(&r, "RUDGER"), OM_RR_BAD);        /* the host ends, never leaves alone */
    CHECK_INT(om_room_dropped(&r, "MAYU"), OM_RR_OK);
    CHECK_INT(r.m[om_room_find(&r, "MAYU")].st, OM_ST_IDLE);
    CHECK_INT(om_room_end(&r, "ORIN"), OM_RR_NOT_HOST);
    CHECK_INT(om_room_end(&r, "RUDGER"), OM_RR_OK);
    CHECK_INT(r.phase, OM_PH_ROOM);
    CHECK_INT(r.m[om_room_find(&r, "WARY")].st, OM_ST_NOT_READY); /* back in for the next game */
    CHECK_INT(r.m[om_room_find(&r, "MAYU")].st, OM_ST_NOT_READY);
    om_room_set_ready(&r, "ORIN", 1);
    om_room_set_ready(&r, "MAYU", 1);
    om_room_set_ready(&r, "WARY", 1);
    om_room_start(&r, "RUDGER");
    CHECK_INT(om_room_dropped(&r, "RUDGER"), OM_RR_OK);           /* host drops: the game ends for all, host passes */
    CHECK_INT(r.phase, OM_PH_ROOM);
    CHECK_INT(om_room_find(&r, "RUDGER"), -1);
    CHECK_STR(om_room_host(&r), "ORIN");                           /* ORIN has the lowest seat, P2 */
}

static void rotation(void)
{
    static const om_game_rules duel = { 2, 2, 1 };      /* a 1v1 game */
    om_room r;
    om_room_init(&r, "ANNA", &duel, 0);                     /* P1 */
    om_room_join(&r, "BEN", 0);                             /* P2 */
    om_room_join(&r, "CARL", 0);                            /* seats full: watches */
    om_room_join(&r, "DORA", 0);                            /* watches */
    CHECK_INT(r.m[om_room_find(&r, "CARL")].role, OM_RM_WATCHER);
    CHECK_INT(om_room_wait(&r, "BEN"), OM_RR_BAD);          /* players are not in the line */
    CHECK_INT(om_room_wait(&r, "CARL"), OM_RR_OK);          /* DORA just watches */
    om_room_set_ready(&r, "BEN", 1);
    om_room_start(&r, "ANNA");
    om_room_end(&r, "ANNA");
    CHECK_INT(om_member_seat(&r.m[om_room_find(&r, "CARL")]), 1);  /* waited longest: first free seat */
    CHECK_INT(om_member_seat(&r.m[om_room_find(&r, "ANNA")]), 2);  /* the last players rotate, in seat order */
    CHECK_INT(r.m[om_room_find(&r, "BEN")].role, OM_RM_WATCHER);   /* BEN is next in line */
    CHECK(r.m[om_room_find(&r, "BEN")].queue != 0);
    CHECK_INT(r.m[om_room_find(&r, "DORA")].role, OM_RM_WATCHER);  /* never waited: still just watching */
    CHECK_INT(r.m[om_room_find(&r, "DORA")].queue, 0);
    CHECK_STR(om_room_host(&r), "ANNA");                           /* the host rotates too, and stays host */
    om_room_set_ready(&r, "CARL", 1);
    om_room_start(&r, "ANNA");
    om_room_end(&r, "ANNA");
    CHECK_INT(om_member_seat(&r.m[om_room_find(&r, "BEN")]), 1);
    CHECK_INT(om_member_seat(&r.m[om_room_find(&r, "CARL")]), 2);
    CHECK_INT(r.m[om_room_find(&r, "ANNA")].role, OM_RM_WATCHER);
    CHECK_INT(om_room_unwait(&r, "ANNA"), OM_RR_OK);               /* stops waiting, keeps watching */
    CHECK_INT(r.m[om_room_find(&r, "ANNA")].queue, 0);
    CHECK_INT(om_room_start(&r, "ANNA"), OM_RR_OK);                /* host isn't playing: BEN and CARL play, no Ready */
    om_room_end(&r, "ANNA");
    CHECK_INT(om_member_seat(&r.m[om_room_find(&r, "BEN")]), 1);   /* nobody waiting: the same players stay */
    CHECK_INT(om_member_seat(&r.m[om_room_find(&r, "CARL")]), 2);
}

static void coming(void)
{   /* who is on the way back: players and watchers, not the invited, not those loading or gone */
    static const uint8_t st[] = { OM_ST_READY, OM_ST_RETURNING, OM_ST_LOADING, OM_ST_RECONNECTING, OM_ST_OFFLINE };
    om_room r;
    int i, first;
    om_room_init(&r, "ANNA", &(om_game_rules){ 8, 2, 1 }, 0);
    CHECK_INT(om_room_coming(&r, &first), 0); CHECK_INT(first, -1);
    for (i = 1; i < 5; i++) { char n[3] = { 'B', (char)('0' + i), 0 }; om_room_join(&r, n, i == 3); }
    for (i = 0; i < 5; i++) r.m[i].st = st[i];
    CHECK_INT(om_room_coming(&r, &first), 2); CHECK_INT(first, 1);
    r.m[1].role = OM_RM_INVITED;
    CHECK_INT(om_room_coming(&r, &first), 1); CHECK_INT(first, 3);
    r.m[3].st = OM_ST_OFFLINE;                                     /* never came back: no longer waited for */
    CHECK_INT(om_room_coming(&r, &first), 0);
}

int main(void)
{
    coming();
    seats_and_watchers();
    two_per_saturn();
    join_checks();
    host_powers();
    game_phase();
    rotation();
    return th_done("test_onroom");
}
