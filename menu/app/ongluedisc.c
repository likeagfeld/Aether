/* menu/app/ongluedisc.c -- a disc's own ids (onstamp.h) told to a helper with SB_CAP_DISC_REPORT. BSD-3-Clause. */
#include "onglueparts.h"

typedef char om_trailer_is_his_report[OM_STAMP_TRAILER == SB_DISC_REPORT ? 1 : -1];   /* onstamp.h's length, sbc.h's */

void om_glue_set_disc(om_glue *g, om_glue_disc_fn rd, om_glue_do_disc_fn send) { g->disc_read = rd; g->disc_send = send;
                                                                      }

static int disc_reports(const om_glue *g) { return g->disc_read && g->disc_send &&
                                            (sbc_helper_caps & SB_CAP_DISC_REPORT); }

/* ROOM_DO's trailer for game: the card asked unless its stamp (or that it has none) was read before. 0: the reader
 * cannot ask yet (OM_DS_LATER) -- no trailer, nothing kept */
static int disc_trailer(om_glue *g, uint32_t game, int asked, uint8_t *trailer)
{
    if (game != g->disc_game || g->disc_status > OM_DS_NOSTAMP) {
        uint8_t status = g->disc_read(game, asked, g->disc_stamp);
        g->disc_game = status == OM_DS_LATER ? 0 : game;
        g->disc_status = status;
        if (status == OM_DS_LATER) return 0;
    }
    om_stamp_trailer(trailer, g->disc_status, game, g->disc_stamp);
    return 1;
}

/* a press's ROOM_DO that joins room handle or picks its game, with our disc for it. Not known yet: "not on the card",
 * game 0, zeros, as six bytes alone would tell the helper that this menu cannot report */
int room_do_game(om_glue *g, uint8_t op, uint8_t a, uint32_t b, uint8_t handle, uint32_t game)
{
    uint8_t trailer[OM_STAMP_TRAILER];
    int rc;
    if (!disc_reports(g)) return sbc_room_do(op, a, b);
    if (!game || !disc_trailer(g, game, 1, trailer)) {                 /* not noted as told: disc_tell tells it later */
        om_stamp_trailer(trailer, OM_DS_ABSENT, 0, 0);
        return g->disc_send(op, a, b, trailer);
    }
    if ((rc = g->disc_send(op, a, b, trailer)) >= 0) { g->told_room = handle; g->told_game = game;
                                                     g->told_status = g->disc_status; }
    return rc;
}

/* the game of a listed room (0: not listed, or none yet) */
uint32_t listed_room_game(const om_glue *g, uint8_t handle)
{
    int i;
    for (i = 0; i < g->rooms.n; i++)
        if (g->rooms.room[i].handle == handle) return g->rooms.room[i].game;
    return 0;
}

/* after a POLL's answer, no reply due: our room's game is not the one the helper has our disc for. Read and told once
 * for that game, and only from the newest ROOM and ROOMS (an older one is an old room) */
void disc_tell(om_glue *g)
{
    uint8_t trailer[OM_STAMP_TRAILER];
    int room = g->room_handle && g->room_game && disc_reports(g);
    if ((g->have_read & (OM_GH_ROOMS | OM_GH_ROOM)) != (OM_GH_ROOMS | OM_GH_ROOM) || g->room_gen != sbc_room_gen ||
        g->rooms_gen != sbc_rooms_gen) return;
    if (g->room_handle == g->told_room && g->room_game == g->told_game) {
        if (!room || g->told_status != OM_DS_SILENT) return;
        /* told as "the card did not answer": the card is asked again, once a POLL, as the helper does not ask again
         * and the player has no seat until it hears */
        /* not yet, still silent: next POLL */
        if (!disc_trailer(g, g->room_game, 0, trailer) || g->disc_status == OM_DS_SILENT) return;
    } else if (room && !disc_trailer(g, g->room_game, 0, trailer)) return; /* not yet: at the next POLL */
    g->told_room = g->room_handle;
    g->told_game = g->room_game;
    g->told_status = room ? g->disc_status : 0;
    if (room) g->disc_send(SB_RO_DISC, 0, g->room_game, trailer);
}

/* a press that will ask the card (act: a join, an accepted invite, a game pick) while a reply is due: it waits, the
 * UART being polled -- until the POLL's try is answered or given up */
int disc_wait(const om_glue *g, const om_lact *a)
{
    return g->due && g->stage >= OM_GS_NAME && disc_reports(g) &&
           (a->kind == OM_LA_JOIN || a->kind == OM_LA_ASKJOIN || a->kind == OM_LA_CREATE || a->kind == OM_LA_SETGAME ||
            (a->kind == OM_LA_ANSWER && a->b));
}
