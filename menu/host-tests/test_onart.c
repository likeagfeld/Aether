/* menu/host-tests/test_onart.c -- Aether Online's room covers (menu/src/onart.c): each listed room's game (match id) to
 * its LIBRARY.IDX entry through the caller's resolve (onnet.c: ONLINE.IDX by id, then lib_dir), never more than one
 * resolve a step (a frame), kept by id across a new rooms list, and the covers the Lobby / Rooms lists ask art for:
 * the selected room's and its neighbours'. Symptom when RED: the room list's artwork stays blank, the wrong game's
 * cover shows on a row, or the lobby stalls a frame resolving every room at once. BSD-3-Clause. */
#include "th.h"
#include "onart.h"

/* a card: games 0x100 + e are library entry e (0..9); 0x999 is not on the card */
static int s_calls;
static uint32_t s_last;
static uint16_t resolve(uint32_t id, void *ctx)
{
    (void)ctx;
    s_calls++;
    s_last = id;
    return id >= 0x100u && id < 0x10Au ? (uint16_t)(id - 0x100u) : 0xFFFFu;
}
static int steps(om_onart *a, int max)
{   /* steps until none resolves; each step calls resolve at most once */
    int n = 0, c;
    while (max-- > 0) {
        c = s_calls;
        if (!om_onart_step(a, resolve, 0)) { CHECK_INT(s_calls, c); break; }
        CHECK_INT(s_calls - c, 1);
        n++;
    }
    return n;
}

int main(void)
{
    om_onart a;
    uint16_t want, near[2];
    const uint32_t rooms[5] = { 0x103, 0x999, 0x103, 0, 0x107 };   /* row 2 the same game as row 0; row 3 no game */
    const uint32_t again[3] = { 0x107, 0x105, 0x103 };

    om_onart_init(&a);
    CHECK_INT(om_onart_step(&a, resolve, 0), 0);                  /* nothing listed: no resolve */
    CHECK_INT(om_onart_row(&a, 0), 0);

    om_onart_rows(&a, rooms, 5);
    CHECK_INT(om_onart_row(&a, 0), 0);                            /* not resolved yet: the stand-in */
    CHECK_INT(om_onart_step(&a, resolve, 0), 1);                  /* one game a step */
    CHECK_INT(s_calls, 1);
    CHECK_INT(s_last, 0x103);
    CHECK_INT(om_onart_row(&a, 0), 0x3 + 1);                      /* entry 3, + 1 */
    CHECK_INT(om_onart_row(&a, 2), 0x3 + 1);                      /* the same game: resolved with it */
    CHECK_INT(om_onart_row(&a, 4), 0);                            /* its turn has not come */
    CHECK_INT(steps(&a, 10), 2);                                  /* 0x999 and 0x107: three resolves for 4 rows */
    CHECK_INT(s_calls, 3);
    CHECK_INT(om_onart_row(&a, 1), 0);                            /* not on this card */
    CHECK_INT(om_onart_row(&a, 3), 0);                            /* no game */
    CHECK_INT(om_onart_row(&a, 4), 0x7 + 1);
    CHECK_INT(om_onart_row(&a, 5), 0);                            /* no such row */
    CHECK_INT(om_onart_row(&a, -1), 0);

    /* the same list again (every frame): nothing resolved again */
    om_onart_rows(&a, rooms, 5);
    CHECK_INT(steps(&a, 10), 0);
    CHECK_INT(s_calls, 3);

    /* a new list: the known games keep their entries in their new rows, only 0x105 is resolved */
    om_onart_rows(&a, again, 3);
    CHECK_INT(om_onart_row(&a, 0), 0x7 + 1);
    CHECK_INT(om_onart_row(&a, 2), 0x3 + 1);
    CHECK_INT(om_onart_row(&a, 1), 0);
    CHECK_INT(steps(&a, 10), 1);
    CHECK_INT(s_last, 0x105);
    CHECK_INT(om_onart_row(&a, 1), 0x5 + 1);

    /* the covers asked for: the selection's and the rows above and below */
    om_onart_pick(&a, 1, &want, near);
    CHECK_INT(want, 0x5 + 1);
    CHECK_INT(near[0], 0x7 + 1);
    CHECK_INT(near[1], 0x3 + 1);
    om_onart_pick(&a, -1, &want, near);                           /* Create a room: no cover, the first room's next */
    CHECK_INT(want, OM_ONART_NOART);
    CHECK_INT(near[0], 0);
    CHECK_INT(near[1], 0x7 + 1);
    om_onart_pick(&a, 2, &want, near);                            /* the last room */
    CHECK_INT(want, 0x3 + 1);
    CHECK_INT(near[0], 0x5 + 1);
    CHECK_INT(near[1], 0);
    om_onart_pick(&a, 3, &want, near);                            /* past the rooms (the Lobby's players): nothing */
    CHECK_INT(want, OM_ONART_NOART);
    CHECK_INT(near[0], 0);
    CHECK_INT(near[1], 0);
    om_onart_rows(&a, rooms, 5);                                  /* a game not on the card: no cover, never 0 (which */
    CHECK_INT(steps(&a, 10), 1);                                  /* would be the library's own selection) */
    om_onart_pick(&a, 1, &want, near);
    CHECK_INT(want, OM_ONART_NOART);

    /* a full list of 8 different games: 8 steps, one resolve each */
    {
        uint32_t ids[8];
        int i;
        for (i = 0; i < 8; i++) ids[i] = 0x100u + (uint32_t)i;
        om_onart_init(&a);
        om_onart_rows(&a, ids, 8);
        s_calls = 0;
        CHECK_INT(steps(&a, 20), 8);
        CHECK_INT(s_calls, 8);
        for (i = 0; i < 8; i++) CHECK_INT(om_onart_row(&a, i), i + 1);
    }
    /* the screen's covers (onnet.c cover_set). Hardware 2026-12-03 (card at f2fab41): R's help bubble in a room made
     * the room's cover disappear -- the bubble counted as a dialog and art went back to the library's selection */
    {
        om_onui u;
        uint32_t ids[3] = { 0x101, 0x102, 0x103 };
        memset(&u, 0, sizeof u);
        om_onart_init(&a);
        om_onart_rows(&a, ids, 3);
        steps(&a, 10);
        u.sc = OM_SC_ROOM; u.dl = OM_DL_NONE;
        om_onart_cover(&a, &u, 6, &want, near);
        CHECK_INT(want, 7);                                       /* our room's game: entry 6 */
        CHECK_INT(near[0], 0); CHECK_INT(near[1], 0);
        u.dl = OM_DL_HELP;                                        /* R: the bubble, the head still shows */
        om_onart_cover(&a, &u, 6, &want, near);
        CHECK_INT(want, 7);
        u.dl = OM_DL_COUNT;                                       /* 2026-12-10: the start's countdown sits over the room
                                                                   * and leads into the launch: the room's cover stays */
        om_onart_cover(&a, &u, 6, &want, near);
        CHECK_INT(want, 7);
        u.dl = OM_DL_LEAVE_ROOM;                                  /* a dialog alone on the body: the library's art */
        om_onart_cover(&a, &u, 6, &want, near);
        CHECK_INT(want, 0);
        u.dl = OM_DL_NONE;
        om_onart_cover(&a, &u, 0xFFFF, &want, near);           /* our room's game not on the card */
        CHECK_INT(want, 0);
        u.sc = OM_SC_LOBBY; u.sel = 2;                            /* the Lobby on room 1 (row 0: New room) */
        om_onart_cover(&a, &u, 6, &want, near);
        CHECK_INT(want, 3); CHECK_INT(near[0], 2); CHECK_INT(near[1], 4);
        u.dl = OM_DL_HELP;                                        /* the bubble over the Lobby: the rows stay */
        om_onart_cover(&a, &u, 6, &want, near);
        CHECK_INT(want, 3); CHECK_INT(near[1], 4);
        u.dl = OM_DL_NONE; u.sel = 0;                             /* the Lobby on New room: no cover, room 0 next */
        om_onart_cover(&a, &u, 6, &want, near);
        CHECK_INT(want, OM_ONART_NOART); CHECK_INT(near[1], 2);
        u.sc = OM_SC_PLAYERS;                                     /* elsewhere: the library's own art, no neighbours */
        om_onart_cover(&a, &u, 6, &want, near);
        CHECK_INT(want, 0); CHECK_INT(near[0], 0); CHECK_INT(near[1], 0);
    }
    return th_done("test_onart");
}
