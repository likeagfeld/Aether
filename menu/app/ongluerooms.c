/* menu/app/ongluerooms.c -- the helper's players and rooms as onui has them: our room kept, invites told, a start's
 * countdown. BSD-3-Clause. */
#include "onglueparts.h"
#include <string.h>

typedef char delay_modes_agree[(int)SB_DM_ADAPTIVE == (int)OM_DM_ADAPTIVE && (int)SB_DM_FIXED == (int)OM_DM_FIXED &&
                      (int)SB_DM_BREAKS == (int)OM_DM_BREAKS && (int)SB_DM_EDGE == (int)OM_DM_EDGE ? 1
                          : -1]; /* the helper's delay modes */

/* a peer the lobby lists: gone is not (an offline one is, until the helper drops it after its grace) */
static int peer_listed(const sb_peer_t *peer) { return peer->idx && peer->name[0] && peer->where != SB_W_GONE; }

static int peer_offline(uint8_t where) { return where == SB_W_LOST || where == SB_W_GONE || where == SB_W_OFFLINE ||
                                         where == SB_W_AWAY; }

uint8_t om_glue_players(const om_glue *g)
{   /* STATE's total counts every peer, other pages too: less the offline or gone rows this page shows */
    int k, n;
    if (g->stage != OM_GS_ONLINE) return 0;
    for (n = g->state.n + 1, k = 0; k < SB_MAX_PEERS && k < g->state.n; k++)
        n -= g->state.peer[k].idx && peer_offline(g->state.peer[k].where);
    return (uint8_t)n;
}

static const char *room_host(const om_glue *g, uint32_t handle)
{   /* the host's name of the room with that ROOMS handle; 0: not listed */
    int i;
    for (i = 0; handle && i < g->rooms.n && i < SB_MAX_ROOMS; i++)
        if (g->rooms.room[i].handle == handle) return g->rooms.room[i].host_name;
    return 0;
}

int om_glue_peer(const om_glue *g, const char *me, int in_room, int i, om_glue_row *row)
{
    int at;
    memset(row, 0, sizeof *row);
    if (!i) {
        row->name = me;
        row->where = in_room ? OM_HLP_ROOM : OM_HLP_LOBBY;
        row->host = in_room ? room_host(g, g->room_handle) : 0;
        return 1;
    }
    for (at = 0; at < SB_MAX_PEERS && at < g->state.n; at++) {
        const sb_peer_t *peer = &g->state.peer[at];
        if (!peer_listed(peer) || --i) continue;
        row->name = peer->name;
        row->idx = peer->idx;
        row->game = peer->game;
        row->ping = peer->ping;
        row->conn = peer->conn;
        switch (peer->where) {                    /* the helper's status_of: one place each */
        case SB_W_IN_ROOM:
            row->where = OM_HLP_ROOM; row->host = room_host(g, peer->game); row->game = 0; break; /* game: the handle */
        case SB_W_WITH_ME: case SB_W_WITH_OTHER: row->where = OM_HLP_PLAYING; break;
        case SB_W_SWITCHING: case SB_W_LOADING: row->where = OM_HLP_LOADING; break;
        case SB_W_RETURNING: row->where = OM_HLP_RETURNING; break;
        case SB_W_RECONNECTING: row->where = OM_HLP_RECONNECTING; break;
        case SB_W_AWAY: case SB_W_LOST: case SB_W_OFFLINE: row->where = OM_HLP_OFFLINE; break;
        default:                               /* CONNECTING, MENU, IDLE, or a where this build does not know */
            row->where = OM_HLP_LOBBY; break;
        }
        return 1;
    }
    return 0;
}

void om_glue_room_of(const sb_room_t *from, om_room *room)
{
    om_game_rules rules = room->g;
    char ready[OM_ROOM_SLOTS][OM_NAME_MAX + 1];
    int i, j, k, n_ready = 0;
    for (i = 0; i < room->n && i < OM_ROOM_SLOTS; i++)
        if (room->m[i].st == OM_ST_READY) strcpy(ready[n_ready++], room->m[i].name);
    memset(room, 0, sizeof *room);
    room->g = rules;
    {
        uint8_t n = from->used ? from->used : from->seats;
        room->g.seats = n < OM_SEATS_MAX ? n : OM_SEATS_MAX;
    }
    if (!room->g.min_players) room->g.min_players = 2;
    if (!room->g.per_saturn) room->g.per_saturn = 1;
    room->priv = (from->flags & SB_RF_PRIVATE) != 0;
    room->phase = from->phase == SB_PH_PLAYING ? OM_PH_PLAYING : OM_PH_ROOM;
    room->dmode = from->dmode < OM_DM_COUNT ? from->dmode : OM_DM_ADAPTIVE; /* SB_DM_NONE (an older helper): adaptive */
    room->ping_max = from->ping_max;
    for (i = 0; i < from->n && i < SB_ROOM_ROWS; i++) {
        const sb_member_t *row = &from->row[i];
        om_member *m;
        if ((j = om_room_find(room, row->name)) < 0) {          /* one member a Saturn: its seats in one row */
            if (room->n >= OM_ROOM_SLOTS) continue;
            j = room->n++;
            m = &room->m[j];
            strncpy(m->name, row->name, OM_NAME_MAX);
            m->role = row->seat == SB_SEAT_INVITED ? OM_RM_INVITED : row->seat == SB_SEAT_NONE ? OM_RM_WATCHER
                                                                                            : OM_RM_PLAYER;
        }
        m = &room->m[j];
        if (row->seat < OM_SEATS_MAX) {
            m->role = OM_RM_PLAYER;
            m->seats |= (uint16_t)(1u << row->seat);
        } else if (row->seat == SB_SEAT_NONE && m->role == OM_RM_WATCHER) {
            m->queue = row->line;
            if (row->line > room->qseq) room->qseq = row->line;
        }
        m->st = room->phase == OM_PH_PLAYING && m->role == OM_RM_PLAYER ? OM_ST_PLAYING : OM_ST_NOT_READY;
        if (from->n_ready) {                                  /* the helper's Ready (ROOM_DO 19 / 20), every member's */
            if (m->st == OM_ST_NOT_READY && i < from->n_ready && row->ready) m->st = OM_ST_READY;
        } else                                             /* an older helper: our own choice, kept by name */
            for (k = 0; k < n_ready && m->st == OM_ST_NOT_READY && m->role == OM_RM_PLAYER; k++)
                if (!strcmp(ready[k], m->name)) m->st = OM_ST_READY;
        switch (row->where) {                                /* the helper's ROOM row state, where it says more */
        case SB_W_WITH_ME: case SB_W_WITH_OTHER: m->st = OM_ST_PLAYING; break;
        case SB_W_LOADING: case SB_W_SWITCHING: m->st = OM_ST_LOADING; break;
        case SB_W_RETURNING: m->st = OM_ST_RETURNING; break;
        case SB_W_RECONNECTING: m->st = OM_ST_RECONNECTING; break;
        case SB_W_AWAY: case SB_W_LOST: case SB_W_OFFLINE: m->st = OM_ST_OFFLINE; break;
        case SB_W_IN_ROOM:                                 /* here, not in the game (an older helper says no more) */
            if (m->st == OM_ST_PLAYING && (sbc_helper_caps & SB_CAP_ROOM_STATUS)) m->st = OM_ST_NOT_READY;
            break;
        default: break;
        }
        m->ping = row->ping;
        m->conn = row->conn;
        if (row->flags & SB_M_HOST) room->host = (uint8_t)j;
    }
    for (i = 0; from->host != 0xFFu && i < from->n && i < SB_ROOM_ROWS; i++)
        if (from->row[i].idx == from->host && from->row[i].seat != SB_SEAT_INVITED &&
            (j = om_room_find(room, from->row[i].name)) >= 0) {
            room->host = (uint8_t)j;
            break;
        }
}

/* the rooms that invite us: each announced once (an invite answered or gone, then sent again, is announced again) */
void invites_announce(om_glue *g, om_onui *ui)
{
    uint8_t now[SB_MAX_ROOMS], n = 0, i, k;
    for (i = 0; i < g->rooms.n && i < SB_MAX_ROOMS; i++) {
        const sb_room_entry_t *entry = &g->rooms.room[i];
        if (!(entry->flags & SB_RF_INVITED)) continue;
        now[n++] = entry->handle;
        for (k = 0; k < g->n_inv && g->invited_to[k] != entry->handle; k++) ;
        if (k == g->n_inv) {
            g->inv_handle = entry->handle;
            ui_event(ui, OM_LE_INVITE, 0, entry->host_name);
        }
    }
    memcpy(g->invited_to, now, n);
    g->n_inv = n;
}

void count_begin(om_glue *g, om_onui *u, uint32_t frame)
{
    if (g->counting || g->ms_known) return;
    g->counting = 1;
    g->count_end = frame + g_fps * OM_GLUE_COUNT_S;
    om_onui_count(u, OM_GLUE_COUNT_S);
}

void count_stop(om_glue *g, om_onui *u)
{
    g->counting = 0;
    g->count_end = 0;
    g->load.game = 0;                                      /* the cancelled start's LOAD: not launched */
    om_onui_count(u, 0);
}

static void room_keep(om_glue *g, om_onui *ui, const sb_room_t *room, uint32_t frame)
{   /* kept of the helper's ROOM: its handle, its game and each member's peer idx (the host's MOVE / KICK) */
    int i, k;
    if (g->left == OM_GLUE_LEFT_DUE) {                     /* our LEAVE has had no answer: */
        /* the room the helper still has us in is not ours */
        if (room->handle) { g->room_handle = 0; g->room_game = 0; return; }
        g->left = 1;                                       /* out of it there too */
        g->left_at = frame;
    }
    if (!room->handle && (g->room_handle || (room->note && room->note != g->refusal)))
        ui_event(ui, OM_LE_LEFT, room->note, 0);
    if (!room->handle && g->room_handle) { g->left = 1; g->left_at = frame; }
    /* the call's first: returned's */
    int fresh = !g->first && room->handle && room->news_seq && room->news_seq != g->news_seq;
    g->news_seq = room->news_seq;
    g->refusal = room->note;
    g->room_handle = room->handle;
    g->room_game = room->game;
    memcpy(g->news, room->news, sizeof g->news);
    if (!room->handle) return;
    ui->nogame = !room->game;
    if (fresh) om_onui_news(ui, g->news, (uint16_t)(g_fps * OM_GLUE_NEWS_S));
    om_glue_room_of(room, &ui->room);
    for (k = 0; k < ui->room.n && k < OM_ROOM_SLOTS; k++)
        for (g->member_idx[k] = 0xFFu, i = 0; i < room->n && i < SB_ROOM_ROWS; i++)
            if (!strcmp(room->row[i].name, ui->room.m[k].name)) { g->member_idx[k] = room->row[i].idx; break; }
    ui->is_host = room->host == 0;
    if ((g->ms_known = room->has_start_ms) != 0) {            /* the helper's count: everyone sees the same number */
        if (room->start_ms) {
            g->counting = 1;
            g->count_end = frame + ((uint32_t)room->start_ms * g_fps + 999u) / 1000u;
            if (!ui->count) om_onui_count(ui, 1);           /* shown now; the step sets its seconds */
        } else if (g->counting && room->phase == SB_PH_IDLE) count_stop(g, ui);   /* cancelled */
        else if (g->counting) { g->counting = 0; g->count_end = 0; om_onui_count(ui, 0);
                                } /* the load began: on to the launch */
    } else
    if (room->phase == SB_PH_LOADING || room->phase == SB_PH_WAITING) count_begin(g, ui, frame);
    else if (room->phase == SB_PH_IDLE && g->counting) count_stop(g, ui);   /* cancelled (or over without a game) */
    ui->sess.in_room = 1;
    ui_event(ui, OM_LE_ROOM, 0, 0);
}

/* our ROOM, read and kept (room_keep): 0 unanswered, 1 read, 2 read and its game is starting (the host's Start
 * counting, or the load begun: loading, or waiting for the host to decide) */
int room_read(om_glue *g, om_onui *ui, uint32_t frame)
{
    sb_room_t room;                                        /* read here, only what room_keep keeps of it stays */
    if (!sbc_room(&room)) return 0;
    g->have_read |= OM_GH_ROOM;
    g->room_gen = sbc_room_gen;
    room_keep(g, ui, &room, frame);
    return room.handle && (room.phase == SB_PH_LOADING || room.phase == SB_PH_WAITING ||
                           (room.has_start_ms && room.start_ms)) ? 2 : 1;
}

/* the call's first room read is in: onui's held presses go on from it (om_onui_returned). starting: our room's game
 * is (a ROOM that says so, or its LOAD standing) -- a redial then asks no "Rejoin?": the room, and on to the load */
void first_read(om_glue *g, om_onui *ui, int starting)
{
    if (g->back && ui->dl != OM_DL_NONE) om_onui_news(ui, g->news, (uint16_t)(g_fps * OM_GLUE_NEWS_S));   /* not lost */
    if (!g->room_handle && ui->sess.in_room) { /* kept on screen through a lost call, and the new helper
                                                            * has no room for us: out of it quietly, no dialog */
        ui->sess.in_room = 0;
        ui->is_host = 0;
    }
    om_onui_returned(ui, g->back ? OM_RET_BACK : starting && ui->sess.in_room ? OM_RET_STARTING : 0, g->news);
    g->first = g->back = 0;
    if (g->have_read & OM_GH_ROOMS) invites_announce(g, ui); /* the ROOMS held back while first */
}
