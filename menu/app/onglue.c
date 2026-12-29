/* menu/app/onglue.c -- see onglue.h. BSD-3-Clause. */
#include <string.h>
#include "onglue.h"
#include "linkspeed.h"
#include "nlc.h"                           /* g_frames: the client's frame clock (the POLL's round trip) */
#include <saturn_io/net.h>                 /* saturn_io_write_raw: the re-attach marker */

typedef char delay_modes_agree[(int)SB_DM_ADAPTIVE == (int)OM_DM_ADAPTIVE && (int)SB_DM_FIXED == (int)OM_DM_FIXED &&
                      (int)SB_DM_BREAKS == (int)OM_DM_BREAKS && (int)SB_DM_EDGE == (int)OM_DM_EDGE ? 1
                          : -1]; /* the helper's delay modes */

void om_glue_init(om_glue *g) { memset(g, 0, sizeof *g); }

void om_glue_set_games(om_glue *g, const uint32_t *ids, uint8_t n) { g->ids = ids; g->n_ids = n; }
void om_glue_set_my_games(om_glue *g, uint8_t n, const char *(*at)(int i, uint32_t *id)) { g->my_games_n = n;
                                                                      g->my_games_at = at; }
void om_glue_set_disc(om_glue *g, om_glue_disc_fn rd, om_glue_do_disc_fn send) { g->disc_read = rd; g->disc_send = send;
                                                                      }
void om_glue_my_games_read(om_glue *g, uint8_t n)
{
    if (!g->my_games_unread) return;
    g->my_games_n = n;
    g->my_games_unread = 0;
    g->my_games_tries = OM_GLUE_LIST_TRIES;
}
void om_glue_back(om_glue *g, om_onui *ui, uint32_t frame)
{
    g->back = ui->ret = 1;
    g->connect_from = frame + g_fps * OM_GLUE_BACK_HOLD_S;
}
int om_glue_quiet(const om_glue *g) { return g->stage == OM_GS_OFF || (g->stage >= OM_GS_NAME && !g->due); }
int om_glue_sd_hold(const om_glue *g) { return g->stage != OM_GS_OFF && g->due; }

/* --- ONLINE.IDX, streamed ------------------------------------------------------------------------------------- */
static uint32_t idx_field(char **p, int hex)
{
    uint32_t v = 0;
    char ch;
    while (**p == ' ') (*p)++;
    while ((ch = **p) && ch != ' ' && ch != '\t') {
        v = hex ? v * 16u + (uint32_t)(ch <= '9' ? ch - '0' : (ch | 0x20) - 'a' + 10) : v * 10u + (uint32_t)(ch - '0');
        (*p)++;
    }
    return v;
}

int om_idx_scan(om_idx_read_fn read, uint32_t size, uint32_t off, uint16_t number,
                int (*each)(const om_idx_line *line, void *ctx), void *ctx)
{   /* the line in buf, the next 64 bytes read after it at a 4-aligned place and moved down to it */
    uint32_t buf[(OM_IDX_LINE + 64u) / 4u], have = 0, n;
    char *buf_text = (char *)buf, *end, *p;
    int skip = 0;
    om_idx_line line;
    for (;;) {
        end = memchr(buf_text, '\n', have);
        if (!end) {
            uint32_t pos = (have + 3u) & ~3u;
            if (off + have >= size) {                      /* the end: a last line with no newline is a line too */
                if (!have || skip) return 0;
                end = buf_text + have;
            } else if (pos + 64u > sizeof buf) {           /* longer than any line: dropped to its newline */
                off += have;
                have = 0;
                skip = 1;
                continue;
            } else {
                n = size - off - have < 64u ? size - off - have : 64u;
                if (read(off + have, buf_text + pos, n) < 0) return -1;
                if (pos != have) memmove(buf_text + have, buf_text + pos, n);
                have += n;
                continue;
            }
        }
        *end = 0;
        n = (uint32_t)(end - buf_text) + 1u;
        if (!skip) {
            p = buf_text;
            line.id = idx_field(&p, 1);
            line.g.seats = (uint8_t)idx_field(&p, 0);
            line.g.min_players = (uint8_t)idx_field(&p, 0);
            line.g.per_saturn = (uint8_t)idx_field(&p, 0);
            while (*p == ' ') p++;
            line.dir = p;
            while (*p && *p != '\t') p++;
            if (*p == '\t' && line.id && line.g.seats) {
                *p++ = 0;
                line.title = line.display = p;
                while (*p && *p != '\t' && *p != '\r') p++;   /* a third column: the display name */
                line.cwx = 0;
                if (*p == '\t') {
                    *p++ = 0;
                    line.display = p;
                    while (*p && *p != '\t' && *p != '\r') p++;
                    if (*p == '\t') { *p++ = 0; line.cwx = !strncmp(p, "CWX", 3); }
                }
                *p = 0;
                if (!*line.display) line.display = line.title;
                line.next = off + n;
                line.k = number++;
                if (each(&line, ctx)) return 0;
            }
        }
        skip = 0;
        if (n > have) return 0;                            /* the last line, with no newline */
        have -= n;
        memmove(buf_text, buf_text + n, have);
        off += n;
    }
}

void om_idx_cur_init(om_idx_cur *cur, om_idx_read_fn read, uint32_t size)
{
    memset(cur, 0, sizeof *cur);
    cur->rd = read;
    cur->size = size;
    cur->at = -1;
}

typedef struct { om_idx_cur *c; int i; } cur_want;
static int cur_take(const om_idx_line *line, void *ctx)
{
    cur_want *want = (cur_want *)ctx;
    if (line->k != want->i) return 0;
    want->c->id = line->id;
    strncpy(want->c->title, line->title, OM_IDX_TITLE - 1u);
    want->c->title[OM_IDX_TITLE - 1u] = 0;
    want->c->next = line->next;
    want->c->k = (uint16_t)(line->k + 1u);
    want->c->at = (int16_t)line->k;
    return 1;
}

const char *om_idx_at(om_idx_cur *cur, int i, uint32_t *id)
{
    cur_want want;
    want.c = cur;
    want.i = i;
    if (i != cur->at) {
        if (i < cur->k) cur->next = cur->k = 0;
        cur->at = -1;
        cur->id = 0;
        cur->title[0] = 0;
        if (om_idx_scan(cur->rd, cur->size, cur->next, cur->k, cur_take, &want) < 0 || cur->at != i)
            cur->next = cur->k = 0;
    }
    *id = cur->id;
    return cur->title;
}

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

static void ui_event(om_onui *ui, uint8_t kind, uint8_t step, const char *who)
{
    om_lev event;
    memset(&event, 0, sizeof event);
    event.kind = kind;
    event.step = step;
    if (who) { strncpy(event.who, who, 12); strncpy(event.room, who, 12); }
    om_onui_event(ui, &event);
}

static void hang_up(om_glue *g)
{
    om_nh_hangup();
    g->stage = OM_GS_OFF;
}

/* a connect step failed: the checklist shows it; while reconnecting, the next try (onui counts them too) */
static void step_failed(om_glue *g, om_onui *ui, uint8_t step)
{
    hang_up(g);
    if (g->debug) { g->stage = OM_GS_MODEM; return; }        /* DEBUG.INI: dialled again, never given up */
    ui_event(ui, OM_LE_STEP_FAIL, step, 0);
    if (g->reconnecting && ++g->tries < OM_RECONNECT_TRIES) g->stage = OM_GS_MODEM;
}

static void link_lost(om_glue *g, om_onui *ui)
{
    hang_up(g);
    g->room_handle = 0;                                        /* the room was this call's: kept, the new helper's first
                                                            * ROOM would read as a "ghost room" leave */
    g->room_game = 0;
    g->told_room = 0;                                           /* the next call's helper is told our disc anew */
    if (g->left != OM_GLUE_LEFT_DUE) g->left = 0;          /* a LEAVE still unanswered goes out on the next call */
    ui_event(ui, OM_LE_LINK_LOST, 0, 0);
    g->reconnecting = 1;
    g->tries = g->no_reattach = g->misses = 0; /* (misses: the new call's own -- an owed LEAVE is its first) */
    g->stage = OM_GS_MODEM;
}

static void step_ok(om_glue *g, om_onui *ui, uint8_t step)
{
    if (!g->reconnecting) ui_event(ui, OM_LE_STEP_OK, step, 0);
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
static void invites_announce(om_glue *g, om_onui *ui)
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

#if OM_ON_COUNTDOWN
static void count_begin(om_glue *g, om_onui *u, uint32_t frame)
{
    if (g->counting || g->ms_known) return;
    g->counting = 1;
    g->count_end = frame + g_fps * OM_GLUE_COUNT_S;
    om_onui_count(u, OM_GLUE_COUNT_S);
}
static void count_stop(om_glue *g, om_onui *u)
{
    g->counting = 0;
    g->count_end = 0;
    g->load.game = 0;                                      /* the cancelled start's LOAD: not launched */
    om_onui_count(u, 0);
}
#else
#define count_begin(g, u, frame) ((void)(frame))
#define count_stop(g, u) ((void)0)
#endif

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
#if OM_ON_COUNTDOWN
    if ((g->ms_known = room->has_start_ms) != 0) {            /* the helper's count: everyone sees the same number */
        if (room->start_ms) {
            g->counting = 1;
            g->count_end = frame + ((uint32_t)room->start_ms * g_fps + 999u) / 1000u;
            if (!ui->count) om_onui_count(ui, 1);           /* shown now; the step sets its seconds */
        } else if (g->counting && room->phase == SB_PH_IDLE) count_stop(g, ui);   /* cancelled */
        else if (g->counting) { g->counting = 0; g->count_end = 0; om_onui_count(ui, 0);
                                } /* the load began: on to the launch */
    } else
#endif
    if (room->phase == SB_PH_LOADING || room->phase == SB_PH_WAITING) count_begin(g, ui, frame);
    else if (room->phase == SB_PH_IDLE && g->counting) count_stop(g, ui);   /* cancelled (or over without a game) */
    ui->sess.in_room = 1;
    ui_event(ui, OM_LE_ROOM, 0, 0);
}

/* our ROOM, read and kept (room_keep): 0 unanswered, 1 read, 2 read and its game is starting (the host's Start
 * counting, or the load begun: loading, or waiting for the host to decide) */
static int room_read(om_glue *g, om_onui *ui, uint32_t frame)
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
static void first_read(om_glue *g, om_onui *ui, int starting)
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

/* our LEAVE, left unanswered (OM_GLUE_LEFT_DUE): 1 once the helper has answered it -- OK, or an error (its "no room":
 * it had the first one) */
static int leave_again(om_glue *g, uint32_t frame)
{
    if (sbc_room_do(SB_RO_LEAVE, 0, 0) < 0 && sbc_error >= SB_E_NO_ANSWER) return 0;
    g->left = 1;
    g->left_at = frame;
    return 1;
}

static void poll_and_read(om_glue *g, om_onui *ui, uint32_t frame)
{
    sb_start_t start;
    sb_load_t load;
    uint8_t next = 0;
    char line[LINK_RTT_MAX];
    int r, line_len;
    /* one try before a new POLL, never between a POLL's own tries (sbc would forget its seq), and only while POLLs
     * are answered: on a dead line each try would put the redial off by a second */
    if (g->left == OM_GLUE_LEFT_DUE && !g->due && !g->misses && frame != g->left_at)
        leave_again(g, frame);
    sbc_nowait = true;                                     /* the menu draws on until the answer is in */
    r = sbc_poll_menu(&g->state, &start, &load, g->page, g->touched != 0, &next);
    sbc_nowait = false;
    g->due = !r && sbc_error == SB_E_PENDING;
    if (r) g->rtt = (uint8_t)(g_frames - sbc_sent > 255u ? 255u : g_frames - sbc_sent);   /* nlc.h's frame clock */
    if (!r) {
        if (sbc_error == SB_E_PENDING) { g->next_poll = frame; return; }   /* read on next frame */
        if (sbc_error == SB_E_CALL_ENDED || ++g->misses >= OM_GLUE_MISSES) { link_lost(g, ui); return; }
        g->next_poll = frame + (sbc_error == SB_E_NO_ANSWER ? 1u : 30u);   /* again soon; the tries took their time */
        return;
    }
    if ((line_len = link_rtt(&g->line, line, g->rtt, g_fps)) != 0) saturn_io_write_raw((const uint8_t *)line, line_len);
    g->misses = 0;
    g->touched = 0;                                        /* the helper has it */
    g->page = next;
    g->next_poll = frame + (next ? 1u : OM_GLUE_POLL);    /* the rest of the players' pages next frame */
    if (r == 3) {                                          /* LOAD: the room's game, to be mounted */
        if (!ui->sess.in_room) { /* a room's (why 2) is sent until the helper has our LEAVE */
            if (load.game == SB_PICK_LOBBY || (g->left && frame - g->left_at < g_fps * OM_GLUE_LEFT_S)) return;
            if (load.why == OM_GLUE_LOAD_OWN) {
                g->load = load;                            /* ours (`sbhelper.py ctl load`): no room, no count */
                g->load_outside = 1;
                return;
            }
            /* a room's LOAD and no room of ours: the ROOM that told us was lost, and while the load stands no STATE
             * has it read again. Read now, never for a room we left: the helper cannot tell the two apart */
            if (load.why != OM_GLUE_LOAD_ROOM || g->left == OM_GLUE_LEFT_DUE || !room_read(g, ui, frame)) return;
            if (g->first) first_read(g, ui, 1);
            if (!ui->sess.in_room) return;
        }
        g->load = load;
        g->load_outside = 0;
#if OM_ON_COUNTDOWN
        if (g->ms_known || g->counting) {
            g->counting = 0;
            g->count_end = 0;
            om_onui_count(ui, 0);
        } else
#endif
            count_begin(g, ui, frame);
        ui_event(ui, OM_LE_START, 0, load.title);
        return;
    }
    if (r != 1) { ui_event(ui, OM_LE_START, 0, start.name); return; }
    if ((!(g->have_read & OM_GH_ROOMS) || sbc_rooms_gen != g->rooms_gen) && sbc_rooms(&g->rooms)) {
        g->have_read |= OM_GH_ROOMS;
        g->rooms_gen = sbc_rooms_gen;
        if (!g->first) invites_announce(g, ui);
    }
    if (!(g->have_read & OM_GH_ROOM) || sbc_room_gen != g->room_gen) r = room_read(g, ui, frame);
    if (g->first && (g->have_read & OM_GH_ROOM)) first_read(g, ui, r == 2);
}

/* MY_GAMES: the card's games, an empty list too (the helper waits for one), or that the card did not answer. Neither
 * goes to a helper with SB_CAP_LAUNCH, which has its own folder's games */
static void my_games_send(om_glue *g)
{
    int its_own = (sbc_helper_caps & SB_CAP_LAUNCH) != 0, sent = 0;
    if (!g->my_games_at || !(sbc_helper_caps & SB_CAP_MENU) || (its_own && !g->my_games_n)) { g->my_games_tries = 0;
                                                                      return; }
    if (!g->my_games_unread) {
        sent = sbc_my_games(1, g->my_games_n, g->my_games_at);
        if (!sent && sbc_error != SB_E_NONE) { g->my_games_tries--; return; }   /* a page lost: all of it again */
    }
    g->my_games_tries = sent || its_own || sbc_my_games_unread() ? 0 : g->my_games_tries - 1u;
}

/* --- a disc's own ids (onstamp.h), for a helper with SB_CAP_DISC_REPORT ----------------------------------------- */
typedef char om_trailer_is_his_report[OM_STAMP_TRAILER == SB_DISC_REPORT ? 1 : -1];   /* onstamp.h's length, sbc.h's */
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
static int room_do_game(om_glue *g, uint8_t op, uint8_t a, uint32_t b, uint8_t handle, uint32_t game)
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
static uint32_t room_game(const om_glue *g, uint8_t handle)
{
    int i;
    for (i = 0; i < g->rooms.n; i++)
        if (g->rooms.room[i].handle == handle) return g->rooms.room[i].game;
    return 0;
}

/* after a POLL's answer, no reply due: our room's game is not the one the helper has our disc for. Read and told once
 * for that game, and only from the newest ROOM and ROOMS (an older one is an old room) */
static void disc_tell(om_glue *g)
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
static int disc_wait(const om_glue *g, const om_lact *a)
{
    return g->due && g->stage >= OM_GS_NAME && disc_reports(g) &&
           (a->kind == OM_LA_JOIN || a->kind == OM_LA_ASKJOIN || a->kind == OM_LA_CREATE || a->kind == OM_LA_SETGAME ||
            (a->kind == OM_LA_ANSWER && a->b));
}

/* the lobby's reads one try a call (sbc_step): the screen goes on drawing while the helper is silent; a ROOMS or ROOM
 * left unanswered is read again at the next POLL */
static void lobby_poll(om_glue *g, om_onui *ui, uint32_t frame)
{
    sbc_step = true;
    poll_and_read(g, ui, frame);
    sbc_step = false;
    if (g->my_games_tries && g->stage >= OM_GS_NAME && !g->due && !g->misses) my_games_send(g);
    if (g->stage == OM_GS_ONLINE && !g->due && !g->misses) disc_tell(g);
}

/* onui's request: the call, the name, or a room operation (ROOM_DO); the next POLL comes at once to show its result */
/* the room's one other member (the invited are not in it yet): its place in room.m; -1 none, or more than one */
static int sole_other(const om_onui *ui)
{
    int i, m = -1;
    for (i = 0; i < ui->room.n; i++) {                      /* as om_glue_missing counts them */
        if (!strcmp(ui->room.m[i].name, ui->me) || ui->room.m[i].role == OM_RM_INVITED) continue;
        if (m >= 0) return -1;                             /* two others: one of them, or both */
        m = i;
    }
    return m;
}

static void act_send(om_glue *g, om_onui *ui, uint32_t frame)
{
    om_lact req = ui->act;
    const char *b_name = (req.kind == OM_LA_MOVE || req.kind == OM_LA_KICK) && req.b < ui->room.n
        ? ui->room.m[req.b].name : 0;
    int entered = -1; /* a room asked for (onui shows it at once): 1 the helper
                                                            * took it, 0 it did not (refused, or no answer) */
    memset(&ui->act, 0, sizeof ui->act);
    if (req.kind == OM_LA_CONNECT) {
        if (g->stage != OM_GS_OFF) hang_up(g);
        g->stage = OM_GS_MODEM;
        g->reconnecting = g->tries = g->misses = g->no_reattach = 0;
        if (g->my_games_n) g->my_games_unread = 0; /* the player's own connect: the games asked for again */
        return;
    }
    if (req.kind == OM_LA_DISCONNECT) {
        g->back = ui->ret = 0;                              /* B Stay offline: nothing dialled, nothing kept */
        if (g->stage >= OM_GS_HELLO) sbc_bye(0);
        if (g->stage != OM_GS_OFF) hang_up(g);
        return;
    }
    if (g->stage < OM_GS_NAME) return;
    if (g->left == OM_GLUE_LEFT_DUE && (req.kind == OM_LA_CREATE || req.kind == OM_LA_JOIN ||
                                        req.kind == OM_LA_ASKJOIN ||
                                        req.kind == OM_LA_INVITE || (req.kind == OM_LA_ANSWER && req.b)))
        leave_again(g, frame);                             /* a new room: the old one's LEAVE first; unanswered it
                                                            * stays owed, unless the helper takes the new one */
    sbc_error = 0;
    switch (req.kind) {
    case OM_LA_NAME:
        if (!sbc_set_name(ui->me)) { ui_event(ui, OM_LE_NAME_TAKEN, 0, 0); return; }
        if (g->stage == OM_GS_NAME) { g->stage = OM_GS_ONLINE; ui_event(ui, OM_LE_STEP_OK, OM_STEP_NAME, 0); }
        break;
    case OM_LA_CREATE:
        if (g->first) {                                    /* a room made before the call's first room read: ours, not
                                                            * one the helper held (no "Rejoin") */
            g->first = g->back = ui->sync = 0;
            if (g->have_read & OM_GH_ROOMS) invites_announce(g, ui);
        }
        int h = sbc_room_do(SB_RO_CREATE, req.a, 0);         /* OK's arg: the new room's handle */
        if ((entered = h >= 0) != 0) {
            if (g->ids && req.b < g->n_ids)                  /* none: the host picks it */
                room_do_game(g, SB_RO_GAME, 0, g->ids[req.b], (uint8_t)h, g->ids[req.b]);
            if (ui->inv_after) { req.b = (uint8_t)(ui->inv_after - 1u); req.kind = OM_LA_INVITE; } /* then the invite */
        }
        ui->inv_after = 0;
        if (req.kind != OM_LA_INVITE) break;
        /* fall through */
    case OM_LA_INVITE: {                                   /* b: the player's peer idx; what the helper did, said */
        int rc = sbc_room_do(SB_RO_INVITE, (uint8_t)req.b, 0);
        if (rc >= 0) ui_event(ui, OM_LE_INVITED, (uint8_t)(rc == 1), 0);
        if (rc >= 0 && g->left != OM_GLUE_LEFT_DUE) g->left = 0;   /* (from no room: the helper makes ours for it) */
        break;
    }
    case OM_LA_ASKJOIN: {                                  /* the player's room, by its host (else its member) */
        int i;
        for (i = 0; i < g->rooms.n; i++)
            if (g->rooms.room[i].host == (uint8_t)req.b || (g->rooms.room[i].n_idx &&
                                                            g->rooms.room[i].idx[0] == (uint8_t)req.b))
                break;
        if (i < g->rooms.n)
            entered = room_do_game(g, SB_RO_JOIN, g->rooms.room[i].handle, 0, g->rooms.room[i].handle,
                              g->rooms.room[i].game) >= 0;
        else ui_event(ui, OM_LE_LEFT, SB_E_NO_ROOM, 0);
        break;
    }
    case OM_LA_ANSWER: {
        int rc = req.b ? room_do_game(g, SB_RO_ANSWER, g->inv_handle, req.b, g->inv_handle, room_game(g, g->inv_handle))
                     : sbc_room_do(SB_RO_ANSWER, g->inv_handle, 0);   /* a no joins nothing: the six bytes */
        if (req.b) entered = rc >= 0;                             /* a yes: the inviting room */
        break;
    }
    case OM_LA_LEAVE:                                      /* a start counting: not ours now */
        g->left = sbc_room_do(SB_RO_LEAVE, 0, 0) < 0 && sbc_error >= SB_E_NO_ANSWER ? OM_GLUE_LEFT_DUE : 1;
        count_stop(g, ui);
        g->left_at = frame;
        break;
    case OM_LA_JOIN: entered = room_do_game(g, SB_RO_JOIN, req.a, req.b ? 1u : 0u, req.a, room_game(g, req.a)) >= 0;
    break;
    case OM_LA_SEAT: sbc_room_do(SB_RO_SEAT, req.a, 0); break;   /* b's low byte: the peer, 0 = this Saturn */
    case OM_LA_MOVE:                                       /* the host's: member b to seat a (none: watching) */
    case OM_LA_KICK: {
        uint8_t peer = b_name ? g->member_idx[req.b] : 0xFFu;      /* the member as the last ROOM had it */
        if (peer == 0xFFu) break;
        if (req.kind == OM_LA_MOVE) sbc_room_do(SB_RO_SEAT, req.a, peer);
        else sbc_room_do(SB_RO_KICK, peer, 0);
        break;
    }
    case OM_LA_START: sbc_room_do(SB_RO_START, 0, 0); break;
#if OM_ON_COUNTDOWN
    case OM_LA_CANCEL: sbc_room_do(SB_RO_DECIDE, SB_DEC_CANCEL, 0); count_stop(g, ui); break;
#endif
    case OM_LA_PRIVATE: sbc_room_do(SB_RO_PRIVATE, req.a, 0); break;
    case OM_LA_DELAY: sbc_room_do(SB_RO_DELAY, req.a, 0); break;
    case OM_LA_PINGS: sbc_room_do(SB_RO_PINGS, req.a, 0); break;
    case OM_LA_GAMES: {                                    /* in a room the helper's GAMES are the room's: HERE ours,
                                                            * PLAYABLE every member's */
        sb_games_t games;
        int i;
        g->n_games = g->n_not_all = 0;
        g->someone_has = 0;
        if (sbc_games(&games)) {
            g->game_id[g->n_games++] = 0;
            for (i = 0; i < games.n && g->n_games < OM_GLUE_GAMES; i++)
                if ((games.game[i].flags & (SB_GAME_HERE | SB_GAME_PLAYABLE)) == (SB_GAME_HERE | SB_GAME_PLAYABLE)) {
                    if (games.game[i].id == g->room_game) g->game_id[0] = g->room_game;
                    else g->game_id[g->n_games++] = games.game[i].id;
                } else if ((games.game[i].flags & SB_GAME_HERE) && g->n_not_all < OM_GLUE_GAMES) {
                    if (games.game[i].flags & SB_GAME_THEIRS) g->someone_has |= 1u << g->n_not_all;
                    g->not_all_id[g->n_not_all++] = games.game[i].id;
                }
        }
        {   /* whom these flags were read with (om_glue_lacker): the one other member, if one */
            int m = sole_other(ui);
            g->flags_among[0] = 0;
            if (m >= 0) strcpy(g->flags_among, ui->room.m[m].name);
        }
        g->games_gen++;
        ui_event(ui, OM_LE_GAMES, g->n_games, 0);
        break;
    }
    case OM_LA_SETGAME:                                    /* the helper moves the seats (set_game) */
        /* the host's yes to "Remove NAME and play it?" (b: the game). The game FIRST: the helper judges on the room
         * as it is now. Only if "not everyone has it" and NAME is the one other member: NAME out, the game again */
        if (req.a) {
            int m;
            if (!req.b) break;
            if (room_do_game(g, SB_RO_GAME, 0, req.b, g->room_handle, req.b) >= 0 || sbc_error != SB_E_NOT_IN_GAME)
                break;
            m = sole_other(ui);
            if (m < 0 || m >= OM_ROOM_SLOTS || strcmp(ui->room.m[m].name, ui->rm) || g->member_idx[m] == 0xFFu) break;
            sbc_error = 0;                                 /* that refusal is answered: only what follows is said */
            if (sbc_room_do(SB_RO_KICK, g->member_idx[m], 0) < 0) break;
            room_do_game(g, SB_RO_GAME, 0, req.b, g->room_handle, req.b);
            break;
        }
        if (req.b && req.b < g->n_games)
            room_do_game(g, SB_RO_GAME, 0, g->game_id[req.b], g->room_handle, g->game_id[req.b]);
        break;
    case OM_LA_WAIT: sbc_room_wait(true); break;
    case OM_LA_UNWAIT: sbc_room_wait(false); break;
    default: return;
    }
    if (entered > 0) g->left = 0; /* the helper took it: our LEAVE is behind it there, so the
                                                            * room it has us in is ours, its LOAD no left room's */
    if (!entered && (!g->room_handle || g->left == OM_GLUE_LEFT_DUE))
        ui_event(ui, OM_LE_LEFT, 0, 0); /* not in the room onui showed: the lobby (a room
                                                            * we do hold: the read below shows it again) */
    /* refused: said, and the room read again (a Start shown at once comes back). A room asked for and no answer: said
     * too, and the read tells what the helper made of it */
    if (sbc_error > 0 && (sbc_error < SB_E_NO_ANSWER || !entered)) {
        ui_event(ui, OM_LE_REFUSED, sbc_error < SB_E_NO_ANSWER ? (uint8_t)sbc_error : 0, 0);
        g->have_read &= (uint8_t)~OM_GH_ROOM;
    }
    g->next_poll = frame;
}

static void hello_step(om_glue *g, om_onui *ui)
{
    char name[13];
    bool ok;
    sbc_step = true;                                       /* one try a frame: the connect screen goes on */
    /* a test card: never idled out */
    ok = sbc_hello_as((g->nodrive ? OM_GLUE_CAPS & ~SB_CAP_LOADS_DISCS : OM_GLUE_CAPS) | (g->debug
                                                                      ? SB_CAP_DEBUG | SB_CAP_UNATTENDED : 0u), 4, 0,
                                                                      OM_GLUE_TITLE, name);
    sbc_step = false;
    g->due = !ok && sbc_error == SB_E_PENDING;
    if (g->due) return;                                    /* unanswered: again next frame, its seq kept */
    if (!ok && g->reattach && !g->second_speed && sbc_error != SB_E_CALL_ENDED && om_nh_div() != LINK_14400 &&
        om_nh_redivide(LINK_14400) == 0) {                 /* once more, never at a faster speed */
        g->second_speed = g->reattach = 1;
        g->next_poll = g_frames + g_fps * OM_GLUE_REATTACH_QUIET_MS / 1000u;
        return;
    }
    if (!ok && g->reattach) {
        g->reattach = 0;
        g->no_reattach = 1;
        om_nh_drop();
        om_nh_hangup();
        g->stage = OM_GS_MODEM;
        return;
    }
    if (ok) { g->line.n = 0; g->line.said = 0; }
    if (ok) om_nh_report(g->reattach ? (uint8_t)(1u + g->second_speed) : 0u);
    else om_nh_silent();
    g->reattach = 0;
    if (!ok || !(sbc_helper_caps & SB_CAP_ROOMS)) {
        step_failed(g, ui, OM_STEP_LOBBY);                         /* no answer, or a helper too old for rooms */
        return;
    }
    if (!ui->me[0] && name[0]) strncpy(ui->me, name, OM_NAME_MAX);   /* the name the helper keeps for us */
    g->my_games_tries = g->nodrive ? 0 : OM_GLUE_LIST_TRIES;
    my_games_send(g);
    g->have_read = 0;
    g->first = ui->sync = 1;                                /* onui holds New room / Host online until the first read */
    g->n_inv = 0;
    g->page = 0;
    if (ui->me[0] && !sbc_set_name(ui->me)) {               /* taken: the name step, then its dialog */
        if (g->reconnecting) { step_failed(g, ui, OM_STEP_LOBBY); return; }
        strcpy(name, ui->me);
        ui->me[0] = 0;
        g->stage = OM_GS_NAME;
        ui_event(ui, OM_LE_STEP_OK, OM_STEP_LOBBY, 0);
        strcpy(ui->edit, name);                             /* the keyboard starts from the taken name */
        ui->cur = (uint8_t)strlen(name);
        ui_event(ui, OM_LE_NAME_TAKEN, 0, 0);
        return;
    }
    g->stage = ui->me[0] ? OM_GS_ONLINE : OM_GS_NAME;          /* no name yet: the name step (OM_LA_NAME) */
    if (g->reconnecting) ui_event(ui, OM_LE_RECONNECTED, 0, 0);
    else ui_event(ui, OM_LE_STEP_OK, OM_STEP_LOBBY, 0);
    g->reconnecting = g->tries = 0;
}

void om_glue_step(om_glue *g, om_onui *ui, uint32_t frame)
{
    int r;
    if (ui->act.kind != OM_LA_NONE && !disc_wait(g, &ui->act)) act_send(g, ui, frame);
    if (ui->news_n && !ui->dl) ui->news_n--; /* a box is over the room's news: its seconds start after it */
#if OM_ON_COUNTDOWN
    if (g->count_end) {                                       /* the start's seconds, from its end (frames) */
        int32_t left = (int32_t)(g->count_end - frame);
        if (left <= 0 && g->ms_known) left = 1;            /* due: "1" until the helper's ROOM says the load began */
        if (left <= 0) g->count_end = 0;
        om_onui_count(ui, left <= 0 ? 0 : (uint8_t)((uint32_t)(left + (int32_t)g_fps - 1) / g_fps));
    }
#endif
    switch (g->stage) {
    case OM_GS_MODEM:
        if (ui->ret) {                                      /* back from a room's game: B Stay offline, first */
            if ((int32_t)(frame - g->connect_from) < 0) break;
            ui->ret = 0;
        }
        if ((r = om_nh_modem()) < 0) { step_failed(g, ui, OM_STEP_MODEM); break; }
        step_ok(g, ui, OM_STEP_MODEM);
        g->stage = OM_GS_DIAL;
        if (r == 1 && !g->no_reattach) {
            g->reattach = OM_GR_QUIET;
            g->second_speed = 0;
            g->next_poll = frame + g_fps * OM_GLUE_REATTACH_QUIET_MS / 1000u;   /* the quiet, then the marker */
            g->stage = OM_GS_HELLO;
        }
        break;
    case OM_GS_DIAL:
        if ((r = om_nh_dial_begin()) < 0) { step_failed(g, ui, OM_STEP_PC); break; }
        if (r) g->stage = OM_GS_CALLING;
        break;
    case OM_GS_CALLING:
        if ((r = om_nh_dial_step()) < 0) { step_failed(g, ui, OM_STEP_PC); break; }
        if (!r) break;
        step_ok(g, ui, OM_STEP_PC);
        g->stage = OM_GS_HELLO;
        break;
    case OM_GS_HELLO:
        if (g->reattach == OM_GR_QUIET) {
            static const uint8_t k_a5[8] = { 0xA5, 0xA5, 0xA5, 0xA5, 0xA5, 0xA5, 0xA5, 0xA5 };
            if ((int32_t)(frame - g->next_poll) < 0) break;
            saturn_io_write_raw(k_a5, 8);
            g->reattach = OM_GR_HELLO;
        }
        hello_step(g, ui);
        if (g->reattach != OM_GR_QUIET) g->next_poll = frame + 1u;   /* the lobby at once */
        break;
    case OM_GS_NAME:
    case OM_GS_ONLINE:
        if ((int32_t)(frame - g->next_poll) >= 0) lobby_poll(g, ui, frame);
        break;
    default:
        break;
    }
}

const char *om_glue_missing(const om_glue *g, const om_onui *ui, int k, char *out, uint32_t cap)
{
    int i, n = 0;
    out[0] = 0;
    if (k >= 0 && k < g->n_not_all && !((g->someone_has >> k) & 1u))     /* no THEIRS: none of the others has it */
        for (i = 0; i < ui->room.n && n >= 0; i++) {
            const char *name = ui->room.m[i].name;
            if (!strcmp(name, ui->me) || ui->room.m[i].role == OM_RM_INVITED) continue;
            if (strlen(out) + strlen(name) + 25u > cap) n = -1;   /* too many names for the line */
            else { if (n++) strcat(out, ", "); strcat(out, name); }
        }
    if (n > 0) strcat(out, n > 1 ? " don't have this game" : " doesn't have this game");
    else strcpy(out, k < 0 || k >= g->n_not_all ? "Not available online" : "Not everyone here has this game");
    return out;
}

uint8_t om_glue_launch_kind(om_glue *g, uint8_t kind, uint32_t id)
{
    if (kind != OM_LK_NORMAL || !id || g->stage < OM_GS_NAME) return kind;
    /* off to another game: not listed in the room, nor in one our LEAVE has not reached yet (the launch ends the
     * link: its last chance) */
    if ((g->room_handle && id != g->room_game) || g->left == OM_GLUE_LEFT_DUE)
        sbc_room_do(SB_RO_LEAVE, 0, 0);
    g->load.game = id;
    return OM_LK_ROOM;
}

int om_glue_exit(om_glue *g)
{
    if (g->stage < OM_GS_NAME || !(sbc_helper_caps & SB_CAP_KEEP_LINE)) return 0;
    sbc_bye(SB_BYE_KEEP);
    g->stage = OM_GS_OFF;
    return om_nh_handover();
}

uint16_t om_glue_pad(uint32_t frame)
{
    uint16_t pad = sbc_remote_pad(frame);
    return (uint16_t)(pad << 8 | pad >> 8);                   /* smpcpad.h's order is SGL's PER_DGT_* bytes swapped */
}

int om_glue_prelaunch(om_glue *g, uint32_t *game)
{
    int up = 0;
    g->load_outside = 0;
    *game = g->load.game;                                  /* never the room's own: nobody would come back from it */
    if (g->stage >= OM_GS_NAME && *game) sbc_loading(*game, false);
    if (g->stage >= OM_GS_HELLO) up = om_nh_handover();
    g->stage = OM_GS_OFF;
    return up;
}

const char *om_glue_lacker(const om_glue *g, const om_onui *ui, int k)
{
    int m;
    if (!ui->is_host || k < 0 || k >= g->n_not_all || ((g->someone_has >> k) & 1u)) return 0;
    m = sole_other(ui);
    if (m < 0 || strcmp(ui->room.m[m].name, g->flags_among)) return 0;   /* not who the flags were read with */
    return ui->room.m[m].name;
}
