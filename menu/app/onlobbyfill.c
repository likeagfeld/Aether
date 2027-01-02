/* menu/app/onlobbyfill.c -- the helper's STATE and ROOMS as the screens' lists. BSD-3-Clause. */
#include "onparts.h"

static const char *title_or_null(uint32_t id)
{
    const char *title = title_of(id, 0);
    return *title ? title : 0;
}

static void covers_ask(void)
{
    uint32_t ids[OM_OD_ROOMS];
    uint8_t n = 0;
    for (; n < g_on_link.rooms.n && n < SB_MAX_ROOMS && n < OM_OD_ROOMS; n++) ids[n] = g_on_link.rooms.room[n].game;
    om_onart_rows(&g_covers, ids, n);
}

static void room_row(const sb_room_entry_t *room, om_odroom *row)
{
    uint8_t k;
    row->host = room->host_name;
    row->game = room->game ? title_of(room->game, 1) : "No game yet";
    row->n = room->members;
    row->handle = room->handle;
    row->seats = sbc_helper_caps & OM_GLUE_CAP_SEATS ? room->seats : 0;   /* else its 12 places, not the game's seats */
    row->taken = row->seats ? room->taken : 0;
    row->conn = 0;                                      /* its host's (0: us) */
    row->ping = 0xFFFF;
    for (k = 0; k < SB_MAX_PEERS && room->host; k++) {
        const sb_peer_t *peer = &g_on_link.state.peer[k];
        if (peer->idx == room->host) { row->ping = peer->ping; row->conn = peer->conn; }
    }
    row->flags = 0;
    if (room->flags & SB_RF_PLAYING) row->flags |= OM_ODR_PLAYING;
    if (room->flags & SB_RF_PRIVATE) row->flags |= OM_ODR_PRIVATE;
    if (room->flags & SB_RF_MINE) row->flags |= OM_ODR_MINE;
}

static int player_row(int i, om_odpeer *row)
{   /* 0: no more. The first is us (onglue.h om_glue_peer) */
    om_glue_row from;
    if (!om_glue_peer(&g_on_link, g_on_ui.me, g_on_ui.sess.in_room, i, &from)) return 0;
    row->name = from.name;
    row->what = title_or_null(from.game);
    row->idx = from.idx;
    row->ping = from.ping;
    row->conn = from.conn;
    row->where = from.where;                            /* OM_HLP_* and OM_ODP_* agree (onui.h) */
    row->host = from.host;
    row->no_shared = from.no_shared;
    return 1;
}

void lobby_fill(void)
{
    uint8_t i;
    g_on_lobby.nr = g_on_lobby.np = 0;
    g_on_lobby.online = g_n_online;
    g_on_lobby.bps = modem_bps();
    g_on_lobby.rtt = g_on_link.rtt;
    g_on_lobby.waits = sbc_waits();
    covers_ask();
    for (i = 0; i < g_on_link.rooms.n && i < SB_MAX_ROOMS && g_on_lobby.nr < OM_OD_ROOMS; i++)
        room_row(&g_on_link.rooms.room[i], &g_on_lobby.r[g_on_lobby.nr++]);
    for (i = 0; g_on_lobby.np < OM_OD_PEERS && player_row(i, &g_on_lobby.p[g_on_lobby.np]); i++) g_on_lobby.np++;
    g_on_lobby.game = g_on_link.room_handle ? title_or_null(g_on_link.room_game) : 0;
    g_on_lobby.pick = g_on_ui.dl == OM_DL_REMOVE ? title_of(g_on_ui.rm_game, 0) : 0;
    g_on_lobby.card_games = &g_on_link.card_games;
    g_on_lobby.room_ok = g_pick_ready;
    g_on_lobby.checking = g_pick_checking;
}
