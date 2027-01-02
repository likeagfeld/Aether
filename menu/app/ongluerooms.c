/* menu/app/ongluerooms.c -- the helper's players and rooms as onui has them: our room kept, invites told, a start's
 * countdown. BSD-3-Clause. */
#include "onglueparts.h"
#include <string.h>

_Static_assert((int)SB_DM_ADAPTIVE == (int)OM_DM_ADAPTIVE && (int)SB_DM_FIXED == (int)OM_DM_FIXED &&
               (int)SB_DM_BREAKS == (int)OM_DM_BREAKS && (int)SB_DM_EDGE == (int)OM_DM_EDGE, "OM_DM_*, SB_DM_*");

/* --- the players --- */
static int peer_listed(const sb_peer_t *peer) { return peer->idx && peer->name[0] && peer->where != SB_W_GONE; }

static int peer_offline(uint8_t where)
{
    return where == SB_W_LOST || where == SB_W_GONE || where == SB_W_OFFLINE || where == SB_W_AWAY;
}

uint8_t om_glue_players(const om_glue *g)
{   /* STATE's total counts every peer, other pages too: less the offline or gone rows this page shows */
    int n = g->state.n + 1, k;
    if (g->stage != OM_GS_ONLINE) return 0;
    for (k = 0; k < SB_MAX_PEERS && k < g->state.n; k++)
        if (g->state.peer[k].idx && peer_offline(g->state.peer[k].where)) n--;
    return (uint8_t)n;
}

static const char *room_host(const om_glue *g, uint32_t handle)
{   /* NULL: not listed */
    int i;
    for (i = 0; handle && i < g->rooms.n && i < SB_MAX_ROOMS; i++)
        if (g->rooms.room[i].handle == handle) return g->rooms.room[i].host_name;
    return 0;
}

static uint8_t place_of(uint8_t where)
{   /* OM_HLP_*; CONNECTING, MENU, IDLE and what this build does not know: the lobby */
    switch (where) {
    case SB_W_IN_ROOM:      return OM_HLP_ROOM;
    case SB_W_WITH_ME:
    case SB_W_WITH_OTHER:   return OM_HLP_PLAYING;
    case SB_W_SWITCHING:
    case SB_W_LOADING:      return OM_HLP_LOADING;
    case SB_W_RETURNING:    return OM_HLP_RETURNING;
    case SB_W_RECONNECTING: return OM_HLP_RECONNECTING;
    case SB_W_AWAY:
    case SB_W_LOST:
    case SB_W_OFFLINE:      return OM_HLP_OFFLINE;
    default:                return OM_HLP_LOBBY;
    }
}

static void row_of_peer(const om_glue *g, const sb_peer_t *peer, om_glue_row *row)
{
    row->name = peer->name;
    row->idx = peer->idx;
    row->game = peer->game;
    row->ping = peer->ping;
    row->conn = peer->conn;
    row->no_shared = (peer->they_ready & SB_R_NO_SHARED) != 0;
    row->where = place_of(peer->where);
    if (row->where != OM_HLP_ROOM) return;
    row->host = room_host(g, peer->game);               /* in a room its game is the room's handle */
    row->game = 0;
}

int om_glue_peer(const om_glue *g, const char *me, int in_room, int i, om_glue_row *row)
{
    int k;
    memset(row, 0, sizeof *row);
    if (!i) {
        row->name = me;
        row->where = in_room ? OM_HLP_ROOM : OM_HLP_LOBBY;
        row->host = in_room ? room_host(g, g->room_handle) : 0;
        return 1;
    }
    for (k = 0; k < SB_MAX_PEERS && k < g->state.n; k++)
        if (peer_listed(&g->state.peer[k]) && !--i) {
            row_of_peer(g, &g->state.peer[k], row);
            return 1;
        }
    return 0;
}

/* --- ROOM as onui's room --- */
typedef struct { char name[OM_ROOM_SLOTS][OM_NAME_MAX + 1]; int n; } ready_names;

static void ready_take(const om_room *room, ready_names *ready)
{
    int i;
    ready->n = 0;
    for (i = 0; i < room->n && i < OM_ROOM_SLOTS; i++)
        if (room->m[i].st == OM_ST_READY) strcpy(ready->name[ready->n++], room->m[i].name);
}

static int was_ready(const ready_names *ready, const char *name)
{
    int i;
    for (i = 0; i < ready->n; i++) if (!strcmp(ready->name[i], name)) return 1;
    return 0;
}

static void head_of(const sb_room_t *from, om_room *room)
{
    om_game_rules rules = room->g;
    uint8_t seats = from->used ? from->used : from->seats;
    memset(room, 0, sizeof *room);
    room->g = rules;
    room->g.seats = seats < OM_SEATS_MAX ? seats : OM_SEATS_MAX;
    if (!room->g.min_players) room->g.min_players = 2;
    if (!room->g.per_saturn) room->g.per_saturn = 1;
    room->priv = (from->flags & SB_RF_PRIVATE) != 0;
    room->phase = from->phase == SB_PH_PLAYING ? OM_PH_PLAYING : OM_PH_ROOM;
    room->dmode = from->dmode < OM_DM_COUNT ? from->dmode : OM_DM_ADAPTIVE;    /* SB_DM_NONE: an older helper */
    room->ping_max = from->ping_max;
    room->dmode_def = from->dmode_def;
    room->dmode_fix = from->dmode_fix;
}

static int member_of_row(const sb_member_t *row, om_room *room)
{   /* one member a Saturn, its seats together; its place in room->m, -1: no room for it */
    om_member *m;
    int at = om_room_find(room, row->name);
    if (at < 0) {
        if (room->n >= OM_ROOM_SLOTS) return -1;
        at = room->n++;
        m = &room->m[at];
        strncpy(m->name, row->name, OM_NAME_MAX);
        m->peer = row->idx;
        m->role = OM_RM_PLAYER;
        if (row->seat == SB_SEAT_INVITED) m->role = OM_RM_INVITED;
        else if (row->seat == SB_SEAT_NONE) m->role = OM_RM_WATCHER;
    }
    m = &room->m[at];
    if (row->seat < OM_SEATS_MAX) {
        m->role = OM_RM_PLAYER;
        m->seats |= (uint16_t)(1u << row->seat);
    } else if (row->seat == SB_SEAT_NONE && m->role == OM_RM_WATCHER) {
        m->queue = row->line;
        if (row->line > room->qseq) room->qseq = row->line;
    }
    return at;
}

static uint8_t status_of_row(uint8_t where, uint8_t status)
{   /* where the row's place says more than the room does */
    switch (where) {
    case SB_W_WITH_ME:
    case SB_W_WITH_OTHER:   return OM_ST_PLAYING;
    case SB_W_LOADING:
    case SB_W_SWITCHING:    return OM_ST_LOADING;
    case SB_W_RETURNING:    return OM_ST_RETURNING;
    case SB_W_RECONNECTING: return OM_ST_RECONNECTING;
    case SB_W_AWAY:
    case SB_W_LOST:
    case SB_W_OFFLINE:      return OM_ST_OFFLINE;
    case SB_W_IN_ROOM:                                  /* here, not in the game (an older helper says no more) */
        return status == OM_ST_PLAYING && (sbc_helper_caps & SB_CAP_ROOM_STATUS) ? OM_ST_NOT_READY : status;
    default:                return status;
    }
}

static void row_add(const sb_room_t *from, int i, const ready_names *ready, om_room *room)
{   /* an older helper tells no Ready (n_ready 0): our own choice stands, kept by name */
    const sb_member_t *row = &from->row[i];
    om_member *m;
    int at = member_of_row(row, room), is_ready;
    if (at < 0) return;
    m = &room->m[at];
    if (from->n_ready) is_ready = i < from->n_ready && row->ready;
    else is_ready = m->role == OM_RM_PLAYER && was_ready(ready, m->name);
    m->st = room->phase == OM_PH_PLAYING && m->role == OM_RM_PLAYER ? OM_ST_PLAYING
            : is_ready ? OM_ST_READY : OM_ST_NOT_READY;
    m->st = status_of_row(row->where, m->st);
    m->ping = row->ping;
    m->conn = row->conn;
    m->cant = row->cant_start;
    if (row->flags & SB_M_HOST) room->host = (uint8_t)at;
}

void om_glue_room_of(const sb_room_t *from, om_room *room)
{
    ready_names ready;
    int i, at;
    ready_take(room, &ready);
    head_of(from, room);
    for (i = 0; i < from->n && i < SB_ROOM_ROWS; i++) row_add(from, i, &ready, room);
    for (i = 0; from->host != 0xFFu && i < from->n && i < SB_ROOM_ROWS; i++) {
        const sb_member_t *row = &from->row[i];
        if (row->idx != from->host || row->seat == SB_SEAT_INVITED) continue;
        if ((at = om_room_find(room, row->name)) < 0) continue;
        room->host = (uint8_t)at;
        break;
    }
}

/* --- the start's countdown --- */
static void count_set(om_glue *g, om_onui *ui, uint8_t counting, uint32_t end, uint8_t seconds)
{
    g->counting = counting;
    g->count_end = end;
    om_onui_count(ui, seconds);
}

void count_begin(om_glue *g, om_onui *ui, uint32_t frame)
{
    if (g->counting || g->ms_known) return;
    count_set(g, ui, 1, frame + g_fps * OM_GLUE_COUNT_S, OM_GLUE_COUNT_S);
}

void count_over(om_glue *g, om_onui *ui) { count_set(g, ui, 0, 0, 0); }

void count_stop(om_glue *g, om_onui *ui)
{
    g->load.game = 0;
    count_over(g, ui);
}

void count_show(om_glue *g, om_onui *ui, uint32_t frame)
{
    int32_t left = (int32_t)(g->count_end - frame);
    if (!g->count_end) return;
    if (left <= 0 && g->ms_known) left = 1;             /* "1" until the helper's ROOM says the load began */
    if (left <= 0) g->count_end = 0;
    om_onui_count(ui, left <= 0 ? 0 : (uint8_t)((uint32_t)(left + (int32_t)g_fps - 1) / g_fps));
}

static void count_from_room(om_glue *g, om_onui *ui, const sb_room_t *room, uint32_t frame)
{
    int idle = room->phase == SB_PH_IDLE, loading = room->phase == SB_PH_LOADING || room->phase == SB_PH_WAITING;
    g->ms_known = room->has_start_ms;
    if (g->ms_known && room->start_ms) {                /* everyone sees the same number */
        g->counting = 1;
        g->count_end = frame + ((uint32_t)room->start_ms * g_fps + 999u) / 1000u;
        if (!ui->count) om_onui_count(ui, 1);           /* shown now; count_show sets its seconds */
    } else if (!g->ms_known && loading) count_begin(g, ui, frame);
    else if (g->counting && idle) count_stop(g, ui);
    else if (g->counting && g->ms_known) count_over(g, ui);
}

/* --- our room --- */
static void we_left(om_glue *g, uint32_t frame)
{
    g->left = 1;
    g->left_at = frame;
}

static uint8_t peer_idx_of(const sb_room_t *room, const char *name)
{
    int i;
    for (i = 0; i < room->n && i < SB_ROOM_ROWS; i++)
        if (!strcmp(room->row[i].name, name)) return room->row[i].idx;
    return 0xFFu;
}

static void news_show(const om_glue *g, om_onui *ui) { om_onui_news(ui, g->news, (uint16_t)(g_fps * OM_GLUE_NEWS_S)); }

static void room_keep(om_glue *g, om_onui *ui, const sb_room_t *room, uint32_t frame)
{
    int fresh, k;
    if (g->left == OM_GLUE_LEFT_DUE) {
        if (room->handle) {                             /* the helper still has us in it: not ours */
            g->room_handle = 0;
            g->room_game = 0;
            return;
        }
        we_left(g, frame);
    }
    if (!room->handle && (g->room_handle || (room->note && room->note != g->refusal)))
        ui_event(ui, OM_LE_LEFT, room->note, 0);
    if (!room->handle && g->room_handle) we_left(g, frame);
    fresh = !g->first && room->news_seq && room->news_seq != g->news_seq;      /* the call's first: first_read's */
    g->news_seq = room->news_seq;
    g->refusal = room->note;
    if (room->handle != g->room_handle) ui->news_n = g->news[0] = 0;
    if (*room->news) memcpy(g->news, room->news, sizeof g->news);   /* run out at the helper, still to be read here */
    g->room_handle = room->handle;
    g->room_game = room->game;
    if (!room->handle) return;
    ui->nogame = !room->game;
    if (fresh) news_show(g, ui);
    om_glue_room_of(room, &ui->room);
    for (k = 0; k < ui->room.n && k < OM_ROOM_SLOTS; k++) g->member_idx[k] = peer_idx_of(room, ui->room.m[k].name);
    ui->is_host = room->host == 0;
    count_from_room(g, ui, room, frame);
    ui->sess.in_room = 1;
    ui_event(ui, OM_LE_ROOM, 0, 0);
}

int room_read(om_glue *g, om_onui *ui, uint32_t frame)
{
    sb_room_t room;
    int loading;
    if (!sbc_room(&room)) return ROOM_UNREAD;
    g->have_read |= OM_GH_ROOM;
    g->room_gen = sbc_room_gen;
    room_keep(g, ui, &room, frame);
    loading = room.phase == SB_PH_LOADING || room.phase == SB_PH_WAITING;
    return room.handle && (loading || (room.has_start_ms && room.start_ms)) ? ROOM_STARTING : ROOM_READ;
}

void first_read(om_glue *g, om_onui *ui, int starting)
{   /* onui's held presses go on from it. starting, or its LOAD standing: a redial then asks no "Rejoin?" */
    if (g->back && ui->dl != OM_DL_NONE) news_show(g, ui);
    if (!g->room_handle && ui->sess.in_room) {          /* the new helper has no room for us: told only where a box is */
        if (ui->dl != OM_DL_NONE) ui_event(ui, OM_LE_LEFT, 0, 0);
        ui->sess.in_room = 0;
        ui->is_host = 0;
    }
    om_onui_returned(ui, g->back ? OM_RET_BACK : starting && ui->sess.in_room ? OM_RET_STARTING : 0, g->news);
    g->first = g->back = 0;
    if (g->have_read & OM_GH_ROOMS) invites_announce(g, ui);       /* the ROOMS held back while first */
}

/* --- invites --- */
static int waiting_invite(const om_glue *g, const om_onui *ui)
{   /* the row of the invite not answered yet; -1: gone. A new call numbers the rooms anew: then by its host */
    int i;
    for (i = 0; i < g->rooms.n && i < SB_MAX_ROOMS; i++) {
        const sb_room_entry_t *room = &g->rooms.room[i];
        if (!(room->flags & SB_RF_INVITED)) continue;
        if (g->n_inv ? room->handle == ui->inv_id : !strcmp(room->host_name, ui->inv)) return i;
    }
    return -1;
}

void invites_announce(om_glue *g, om_onui *ui)
{   /* one at a time, each once; one answered or gone, then sent again, is announced again */
    uint8_t now[SB_MAX_ROOMS], n = 0;
    int i, waiting = ui->badge ? waiting_invite(g, ui) : -1, open = ui->dl == OM_DL_INVITE;
    ui->inv_id = waiting < 0 ? 0 : g->rooms.room[waiting].handle;
    if (waiting < 0) ui->badge = 0;                     /* withdrawn: its open box stays, its answer goes to no room */
    for (i = 0; i < g->rooms.n && i < SB_MAX_ROOMS; i++) {
        const sb_room_entry_t *room = &g->rooms.room[i];
        int told = i == waiting || memchr(g->invited_to, room->handle, g->n_inv) != 0;
        if (!(room->flags & SB_RF_INVITED) || (!told && (ui->badge || open))) continue;
        now[n++] = room->handle;
        if (told) continue;
        ui_event(ui, OM_LE_INVITE, room->handle, room->host_name);
    }
    memcpy(g->invited_to, now, n);
    g->n_inv = n;
}
