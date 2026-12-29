/* menu/app/ongluedisc.c -- a disc's own ids (onstamp.h) told to a helper with SB_CAP_DISC_REPORT. BSD-3-Clause. */
#include "onglueparts.h"

_Static_assert(OM_STAMP_TRAILER == SB_DISC_REPORT, "onstamp.h's length, sbc.h's");
#define BOTH_READ (OM_GH_ROOMS | OM_GH_ROOM)

void om_glue_set_disc(om_glue *g, om_glue_disc_fn read, om_glue_do_disc_fn send)
{
    g->disc_read = read;
    g->disc_send = send;
}

static int disc_reports(const om_glue *g)
{
    return g->disc_read && g->disc_send && (sbc_helper_caps & SB_CAP_DISC_REPORT);
}

static int disc_trailer(om_glue *g, uint32_t game, int asked, uint8_t *trailer)
{   /* the card asked unless its stamp, or that it has none, was read before. 0: it cannot be asked yet, nothing kept */
    if (game != g->disc_game || g->disc_status > OM_DS_NOSTAMP) {
        g->disc_status = g->disc_read(game, asked, g->disc_stamp);
        g->disc_game = g->disc_status == OM_DS_LATER ? 0 : game;
        if (g->disc_status == OM_DS_LATER) return 0;
    }
    om_stamp_trailer(trailer, g->disc_status, game, g->disc_stamp);
    return 1;
}

static void told(om_glue *g, uint8_t handle, uint32_t game, uint8_t status)
{
    g->told_room = handle;
    g->told_game = game;
    g->told_status = status;
}

int room_do_game(om_glue *g, uint8_t op, uint8_t a, uint32_t b, uint8_t handle, uint32_t game)
{   /* not known yet: "not on the card", game 0, as six bytes alone would say that this menu cannot report. disc_tell
     * tells it later */
    uint8_t trailer[OM_STAMP_TRAILER];
    int rc;
    if (!disc_reports(g)) return sbc_room_do(op, a, b);
    if (!game || !disc_trailer(g, game, 1, trailer)) {
        om_stamp_trailer(trailer, OM_DS_ABSENT, 0, 0);
        return g->disc_send(op, a, b, trailer);
    }
    rc = g->disc_send(op, a, b, trailer);
    if (rc >= 0) told(g, handle, game, g->disc_status);
    return rc;
}

uint32_t listed_room_game(const om_glue *g, uint8_t handle)
{
    int i;
    for (i = 0; i < g->rooms.n; i++)
        if (g->rooms.room[i].handle == handle) return g->rooms.room[i].game;
    return 0;
}

void disc_tell(om_glue *g)
{   /* only from the newest ROOM and ROOMS: an older one is an old room */
    uint8_t trailer[OM_STAMP_TRAILER];
    int room = g->room_handle && g->room_game && disc_reports(g);
    if ((g->have_read & BOTH_READ) != BOTH_READ || g->room_gen != sbc_room_gen || g->rooms_gen != sbc_rooms_gen) return;
    if (g->room_handle == g->told_room && g->room_game == g->told_game) {
        /* told as "the card did not answer": the card is asked again, once a POLL, as the helper does not ask again
         * and the player has no seat until it hears */
        if (!room || g->told_status != OM_DS_SILENT) return;
        if (!disc_trailer(g, g->room_game, 0, trailer) || g->disc_status == OM_DS_SILENT) return;
    } else if (room && !disc_trailer(g, g->room_game, 0, trailer)) return;
    told(g, g->room_handle, g->room_game, room ? g->disc_status : 0);
    if (room) g->disc_send(SB_RO_DISC, 0, g->room_game, trailer);
}

int disc_wait(const om_glue *g, const om_lact *act)
{
    if (!g->due || g->stage < OM_GS_NAME || !disc_reports(g)) return 0;
    switch (act->kind) {
    case OM_LA_JOIN:
    case OM_LA_ASKJOIN:
    case OM_LA_CREATE:
    case OM_LA_SETGAME: return 1;
    case OM_LA_ANSWER:  return act->b != 0;
    default:            return 0;
    }
}
