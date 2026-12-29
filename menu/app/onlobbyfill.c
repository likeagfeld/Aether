/* menu/app/onlobbyfill.c -- the helper's STATE and ROOMS as the screens' lists. BSD-3-Clause. */
#include "onparts.h"
#include "onart.h"
#include "sbc.h"

/* the helper's STATE and ROOMS as the screens' lists */
void lobby_fill(void)
{
    uint8_t i, k;
    g_on_lobby.nr = g_on_lobby.np = 0;
    g_on_lobby.online = g_n_online;
    g_on_lobby.bps = modem_bps();
    g_on_lobby.rtt = g_on_link.rtt;
#ifndef OMSAT_FAKECARD
    g_on_lobby.waits = sbc_waits();
#endif
    {   /* the listed rooms' games, for their covers */
        uint32_t ids[OM_OD_ROOMS];
        for (i = 0; i < g_on_link.rooms.n && i < SB_MAX_ROOMS && i < OM_OD_ROOMS; i++)
            ids[i] = g_on_link.rooms.room[i].game;
        om_onart_rows(&g_covers, ids, i);
    }
    for (i = 0; i < g_on_link.rooms.n && i < SB_MAX_ROOMS && g_on_lobby.nr < OM_OD_ROOMS; i++) {
        const sb_room_entry_t *e = &g_on_link.rooms.room[i];
        om_odroom *r = &g_on_lobby.r[g_on_lobby.nr++];
        r->host = e->host_name;                            /* sbc's, NUL-ended (12 at most) */
        r->game = e->game ? title_of(e->game, 1) : "No game yet";   /* a new room: its host is picking */
        r->n = e->members;
        r->handle = e->handle;
        r->seats = sbc_helper_caps & OM_GLUE_CAP_SEATS ? e->seats : 0;   /* the game's, when the helper tells them: else
                                                            * its own 12 places for every room -- not shown */
        r->taken = r->seats ? e->taken : 0;
        r->conn = 0;
        r->ping = 0xFFFF;                                  /* its host's (host 0: us) */
        for (k = 0; k < SB_MAX_PEERS && e->host; k++)
            if (g_on_link.state.peer[k].idx == e->host)
                r->ping = g_on_link.state.peer[k].ping, r->conn = g_on_link.state.peer[k].conn;
        r->flags = (uint8_t)((e->flags & SB_RF_PLAYING ? OM_ODR_PLAYING : 0) |
                             (e->flags & SB_RF_PRIVATE ? OM_ODR_PRIVATE : 0) | (e->flags & SB_RF_MINE ? OM_ODR_MINE
                                                                      : 0));
    }
    for (i = 0; g_on_lobby.np < OM_OD_PEERS; i++) { /* us first, then the helper's (onglue.c om_glue_peer) */
        om_glue_row w;
        om_odpeer *o = &g_on_lobby.p[g_on_lobby.np];
        if (!om_glue_peer(&g_on_link, g_on_ui.me, g_on_ui.sess.in_room, i, &w)) break;
        o->name = w.name;
        o->what = title_of(w.game, 0);                     /* the game they are in or play */
        if (o->what && !*o->what) o->what = 0;
        o->idx = w.idx;
        o->ping = w.ping;
        o->conn = w.conn;
        o->where = w.where;                                 /* OM_HLP_* and OM_ODP_* agree (onui.h) */
        o->host = w.host;
        g_on_lobby.np++;
    }
    g_on_lobby.game = g_on_link.rhandle ? title_of(g_on_link.rgame, 0) : 0;   /* a guest's room head and the chip */
    if (g_on_lobby.game && !*g_on_lobby.game) g_on_lobby.game = 0;
    /* the host's question (missing asked for it) */
    g_on_lobby.pick = g_on_ui.dl == OM_DL_REMOVE ? title_of(g_on_ui.rm_game, 0) : 0;
}
