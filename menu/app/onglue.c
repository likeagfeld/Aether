/* menu/app/onglue.c -- see onglue.h. BSD-3-Clause. */
#include <string.h>
#include "onglue.h"
#include "linkspeed.h"
#include "nlc.h"                           /* g_frames: the client's frame clock (the POLL's round trip) */
#include <saturn_io/net.h>                 /* saturn_io_write_raw: the re-attach marker */

typedef char dm_agree[(int)SB_DM_ADAPTIVE == (int)OM_DM_ADAPTIVE && (int)SB_DM_FIXED == (int)OM_DM_FIXED &&
                      (int)SB_DM_BREAKS == (int)OM_DM_BREAKS && (int)SB_DM_EDGE == (int)OM_DM_EDGE ? 1 : -1];   /* the helper's delay modes */

void om_glue_init(om_glue *g) { memset(g, 0, sizeof *g); }

void om_glue_set_games(om_glue *g, const uint32_t *ids, uint8_t n) { g->ids = ids; g->n_ids = n; }
void om_glue_set_my_games(om_glue *g, uint8_t n, const char *(*at)(int i, uint32_t *id)) { g->my_n = n; g->my_at = at; }
void om_glue_set_disc(om_glue *g, om_glue_disc_fn rd, om_glue_do_disc_fn send) { g->disc = rd; g->disc_do = send; }
void om_glue_my_games_read(om_glue *g, uint8_t n)
{
    if (!g->my_unread) return;
    g->my_n = n;
    g->my_unread = 0;
    g->my_due = OM_GLUE_LIST_TRIES;
}
void om_glue_back(om_glue *g, om_onui *u, uint32_t frame)
{
    g->back = u->ret = 1;
    g->hold = frame + g_fps * OM_GLUE_BACK_HOLD_S;
}
int om_glue_quiet(const om_glue *g) { return g->st == OM_GS_OFF || (g->st >= OM_GS_NAME && !g->due); }
int om_glue_sd_hold(const om_glue *g) { return g->st != OM_GS_OFF && g->due; }

/* --- ONLINE.IDX, streamed ------------------------------------------------------------------------------------- */
static uint32_t field(char **p, int hex)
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

int om_idx_scan(om_idx_read_fn rd, uint32_t size, uint32_t off, uint16_t k,
                int (*each)(const om_idx_line *l, void *ctx), void *ctx)
{   /* the line in buf, the next 64 bytes read after it at a 4-aligned place and moved down to it */
    uint32_t buf[(OM_IDX_LINE + 64u) / 4u], have = 0, n;
    char *b = (char *)buf, *e, *p;
    int skip = 0;
    om_idx_line l;
    for (;;) {
        e = memchr(b, '\n', have);
        if (!e) {
            uint32_t pos = (have + 3u) & ~3u;
            if (off + have >= size) {                      /* the end: a last line with no newline is a line too */
                if (!have || skip) return 0;
                e = b + have;
            } else if (pos + 64u > sizeof buf) {           /* longer than any line: dropped to its newline */
                off += have;
                have = 0;
                skip = 1;
                continue;
            } else {
                n = size - off - have < 64u ? size - off - have : 64u;
                if (rd(off + have, b + pos, n) < 0) return -1;
                if (pos != have) memmove(b + have, b + pos, n);
                have += n;
                continue;
            }
        }
        *e = 0;
        n = (uint32_t)(e - b) + 1u;
        if (!skip) {
            p = b;
            l.id = field(&p, 1);
            l.g.seats = (uint8_t)field(&p, 0);
            l.g.min_players = (uint8_t)field(&p, 0);
            l.g.per_saturn = (uint8_t)field(&p, 0);
            while (*p == ' ') p++;
            l.dir = p;
            while (*p && *p != '\t') p++;
            if (*p == '\t' && l.id && l.g.seats) {
                *p++ = 0;
                l.title = l.display = p;
                while (*p && *p != '\t' && *p != '\r') p++;   /* a third column: the display name */
                l.cwx = 0;
                if (*p == '\t') {
                    *p++ = 0;
                    l.display = p;
                    while (*p && *p != '\t' && *p != '\r') p++;
                    if (*p == '\t') { *p++ = 0; l.cwx = !strncmp(p, "CWX", 3); }
                }
                *p = 0;
                if (!*l.display) l.display = l.title;
                l.next = off + n;
                l.k = k++;
                if (each(&l, ctx)) return 0;
            }
        }
        skip = 0;
        if (n > have) return 0;                            /* the last line, with no newline */
        have -= n;
        memmove(b, b + n, have);
        off += n;
    }
}

void om_idx_cur_init(om_idx_cur *c, om_idx_read_fn rd, uint32_t size)
{
    memset(c, 0, sizeof *c);
    c->rd = rd;
    c->size = size;
    c->at = -1;
}

typedef struct { om_idx_cur *c; int i; } cur_want;
static int cur_take(const om_idx_line *l, void *ctx)
{
    cur_want *w = (cur_want *)ctx;
    if (l->k != w->i) return 0;
    w->c->id = l->id;
    strncpy(w->c->title, l->title, OM_IDX_TITLE - 1u);
    w->c->title[OM_IDX_TITLE - 1u] = 0;
    w->c->next = l->next;
    w->c->k = (uint16_t)(l->k + 1u);
    w->c->at = (int16_t)l->k;
    return 1;
}

const char *om_idx_at(om_idx_cur *c, int i, uint32_t *id)
{
    cur_want w;
    w.c = c;
    w.i = i;
    if (i != c->at) {
        if (i < c->k) c->next = c->k = 0;
        c->at = -1;
        c->id = 0;
        c->title[0] = 0;
        if (om_idx_scan(c->rd, c->size, c->next, c->k, cur_take, &w) < 0 || c->at != i) c->next = c->k = 0;
    }
    *id = c->id;
    return c->title;
}

/* a peer the lobby lists: gone is not (an offline one is, until the helper drops it after its grace) */
static int listed(const sb_peer_t *p) { return p->idx && p->name[0] && p->where != SB_W_GONE; }
static int offline(uint8_t w) { return w == SB_W_LOST || w == SB_W_GONE || w == SB_W_OFFLINE || w == SB_W_AWAY; }

uint8_t om_glue_players(const om_glue *g)
{   /* STATE's total counts every peer, other pages too: less the offline or gone rows this page shows */
    int k, n;
    if (g->st != OM_GS_ONLINE) return 0;
    for (n = g->state.n + 1, k = 0; k < SB_MAX_PEERS && k < g->state.n; k++)
        n -= g->state.peer[k].idx && offline(g->state.peer[k].where);
    return (uint8_t)n;
}

static const char *room_host(const om_glue *g, uint32_t handle)
{   /* the host's name of the room with that ROOMS handle; 0: not listed */
    int i;
    for (i = 0; handle && i < g->rooms.n && i < SB_MAX_ROOMS; i++)
        if (g->rooms.room[i].handle == handle) return g->rooms.room[i].host_name;
    return 0;
}

int om_glue_peer(const om_glue *g, const char *me, int in_room, int i, om_glue_row *r)
{
    int k;
    memset(r, 0, sizeof *r);
    if (!i) {
        r->name = me;
        r->where = in_room ? OM_HLP_ROOM : OM_HLP_LOBBY;
        r->host = in_room ? room_host(g, g->rhandle) : 0;
        return 1;
    }
    for (k = 0; k < SB_MAX_PEERS && k < g->state.n; k++) {
        const sb_peer_t *p = &g->state.peer[k];
        if (!listed(p) || --i) continue;
        r->name = p->name;
        r->idx = p->idx;
        r->game = p->game;
        r->ping = p->ping;
        r->conn = p->conn;
        switch (p->where) {                    /* the helper's status_of: one place each */
        case SB_W_IN_ROOM:
            r->where = OM_HLP_ROOM; r->host = room_host(g, p->game); r->game = 0; break;   /* game: the handle */
        case SB_W_WITH_ME: case SB_W_WITH_OTHER: r->where = OM_HLP_PLAYING; break;
        case SB_W_SWITCHING: case SB_W_LOADING: r->where = OM_HLP_LOADING; break;
        case SB_W_RETURNING: r->where = OM_HLP_RETURNING; break;
        case SB_W_RECONNECTING: r->where = OM_HLP_RECONNECTING; break;
        case SB_W_AWAY: case SB_W_LOST: case SB_W_OFFLINE: r->where = OM_HLP_OFFLINE; break;
        default:                               /* CONNECTING, MENU, IDLE, or a where this build does not know */
            r->where = OM_HLP_LOBBY; break;
        }
        return 1;
    }
    return 0;
}

static void emit(om_onui *u, uint8_t kind, uint8_t step, const char *who)
{
    om_lev e;
    memset(&e, 0, sizeof e);
    e.kind = kind;
    e.step = step;
    if (who) { strncpy(e.who, who, 12); strncpy(e.room, who, 12); }
    om_onui_event(u, &e);
}

static void hang_up(om_glue *g)
{
    om_nh_hangup();
    g->st = OM_GS_OFF;
}

/* a connect step failed: the checklist shows it; while reconnecting, the next try (onui counts them too) */
static void fail(om_glue *g, om_onui *u, uint8_t step)
{
    hang_up(g);
    if (g->debug) { g->st = OM_GS_MODEM; return; }        /* DEBUG.INI: dialled again, never given up */
    emit(u, OM_LE_STEP_FAIL, step, 0);
    if (g->again && ++g->tries < OM_RECONNECT_TRIES) g->st = OM_GS_MODEM;
}

static void lost(om_glue *g, om_onui *u)
{
    hang_up(g);
    g->rhandle = 0;                                        /* our room was this call's: a redial starts clean, so the
                                                            * next helper's first ROOM read is no "ghost room" leave (no
                                                            * dialog, no LEFT window); a room it still holds for us comes
                                                            * back in that read, asked "Rejoin?" (#20, 2026-12-10) */
    g->rgame = 0;
    g->dk_h = 0;                                           /* the next call's helper is told our disc anew */
    if (g->left != OM_GLUE_LEFT_DUE) g->left = 0;          /* a LEAVE still unanswered goes out on the next call */
    emit(u, OM_LE_LINK_LOST, 0, 0);
    g->again = 1;
    g->tries = g->no_reattach = g->misses = 0;             /* (misses: the new call's own -- an owed LEAVE is its first) */
    g->st = OM_GS_MODEM;
}

static void ok_step(om_glue *g, om_onui *u, uint8_t step)
{
    if (!g->again) emit(u, OM_LE_STEP_OK, step, 0);
}

void om_glue_room_of(const sb_room_t *s, om_room *r)
{
    om_game_rules gr = r->g;
    char rd[OM_ROOM_SLOTS][OM_NAME_MAX + 1];
    int i, j, k, nr = 0;
    for (i = 0; i < r->n && i < OM_ROOM_SLOTS; i++)
        if (r->m[i].st == OM_ST_READY) strcpy(rd[nr++], r->m[i].name);
    memset(r, 0, sizeof *r);
    r->g = gr;
    {
        uint8_t n = s->used ? s->used : s->seats;
        r->g.seats = n < OM_SEATS_MAX ? n : OM_SEATS_MAX;
    }
    if (!r->g.min_players) r->g.min_players = 2;
    if (!r->g.per_saturn) r->g.per_saturn = 1;
    r->priv = (s->flags & SB_RF_PRIVATE) != 0;
    r->phase = s->phase == SB_PH_PLAYING ? OM_PH_PLAYING : OM_PH_ROOM;
    r->dmode = s->dmode < OM_DM_COUNT ? s->dmode : OM_DM_ADAPTIVE;   /* SB_DM_NONE (an older helper): adaptive */
    r->ping_max = s->ping_max;
    for (i = 0; i < s->n && i < SB_ROOM_ROWS; i++) {
        const sb_member_t *w = &s->row[i];
        om_member *m;
        if ((j = om_room_find(r, w->name)) < 0) {          /* one member a Saturn: its seats in one row */
            if (r->n >= OM_ROOM_SLOTS) continue;
            j = r->n++;
            m = &r->m[j];
            strncpy(m->name, w->name, OM_NAME_MAX);
            m->role = w->seat == SB_SEAT_INVITED ? OM_RM_INVITED : w->seat == SB_SEAT_NONE ? OM_RM_WATCHER
                                                                                            : OM_RM_PLAYER;
        }
        m = &r->m[j];
        if (w->seat < OM_SEATS_MAX) {
            m->role = OM_RM_PLAYER;
            m->seats |= (uint16_t)(1u << w->seat);
        } else if (w->seat == SB_SEAT_NONE && m->role == OM_RM_WATCHER) {
            m->queue = w->line;
            if (w->line > r->qseq) r->qseq = w->line;
        }
        m->st = r->phase == OM_PH_PLAYING && m->role == OM_RM_PLAYER ? OM_ST_PLAYING : OM_ST_NOT_READY;
        if (s->n_ready) {                                  /* the helper's Ready (ROOM_DO 19 / 20), every member's */
            if (m->st == OM_ST_NOT_READY && i < s->n_ready && w->ready) m->st = OM_ST_READY;
        } else                                             /* an older helper: our own choice, kept by name */
            for (k = 0; k < nr && m->st == OM_ST_NOT_READY && m->role == OM_RM_PLAYER; k++)
                if (!strcmp(rd[k], m->name)) m->st = OM_ST_READY;
        switch (w->where) {                                /* the helper's ROOM row state, where it says more */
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
        m->ping = w->ping;
        m->conn = w->conn;
        if (w->flags & SB_M_HOST) r->host = (uint8_t)j;
    }
    for (i = 0; s->host != 0xFFu && i < s->n && i < SB_ROOM_ROWS; i++)
        if (s->row[i].idx == s->host && s->row[i].seat != SB_SEAT_INVITED && (j = om_room_find(r, s->row[i].name)) >= 0) {
            r->host = (uint8_t)j;
            break;
        }
}

/* the rooms that invite us: each announced once (an invite answered or gone, then sent again, is announced again) */
static void invites(om_glue *g, om_onui *u)
{
    uint8_t now[SB_MAX_ROOMS], n = 0, i, k;
    for (i = 0; i < g->rooms.n && i < SB_MAX_ROOMS; i++) {
        const sb_room_entry_t *e = &g->rooms.room[i];
        if (!(e->flags & SB_RF_INVITED)) continue;
        now[n++] = e->handle;
        for (k = 0; k < g->n_inv && g->inv[k] != e->handle; k++) ;
        if (k == g->n_inv) {
            g->inv_handle = e->handle;
            emit(u, OM_LE_INVITE, 0, e->host_name);
        }
    }
    memcpy(g->inv, now, n);
    g->n_inv = n;
}

#if OM_ON_COUNTDOWN
static void count_from(om_glue *g, om_onui *u, uint32_t frame)
{
    if (g->cd || g->ms_known) return;
    g->cd = 1;
    g->cd_end = frame + g_fps * OM_GLUE_COUNT_S;
    om_onui_count(u, OM_GLUE_COUNT_S);
}
static void count_off(om_glue *g, om_onui *u)
{
    g->cd = 0;
    g->cd_end = 0;
    g->load.game = 0;                                      /* the cancelled start's LOAD: not launched */
    om_onui_count(u, 0);
}
#else
#define count_from(g, u, frame) ((void)(frame))
#define count_off(g, u) ((void)0)
#endif

static void our_room(om_glue *g, om_onui *u, const sb_room_t *s, uint32_t frame)
{   /* kept of the helper's ROOM: its handle, its game and each member's peer idx (the host's MOVE / KICK) */
    int i, k;
    if (g->left == OM_GLUE_LEFT_DUE) {                     /* our LEAVE has had no answer: */
        if (s->handle) { g->rhandle = 0; g->rgame = 0; return; }   /* the room the helper still has us in is not ours */
        g->left = 1;                                       /* out of it there too */
        g->left_at = frame;
    }
    if (!s->handle && (g->rhandle || (s->note && s->note != g->note)))
        emit(u, OM_LE_LEFT, s->note, 0);
    if (!s->handle && g->rhandle) { g->left = 1; g->left_at = frame; }
    int fresh = !g->first && s->handle && s->news_seq && s->news_seq != g->nseq;   /* the call's first: returned's */
    g->nseq = s->news_seq;
    g->note = s->note;
    g->rhandle = s->handle;
    g->rgame = s->game;
    memcpy(g->news, s->news, sizeof g->news);
    if (!s->handle) return;
    u->nogame = !s->game;
    if (fresh) om_onui_news(u, g->news, (uint16_t)(g_fps * OM_GLUE_NEWS_S));
    om_glue_room_of(s, &u->room);
    for (k = 0; k < u->room.n && k < OM_ROOM_SLOTS; k++)
        for (g->ridx[k] = 0xFFu, i = 0; i < s->n && i < SB_ROOM_ROWS; i++)
            if (!strcmp(s->row[i].name, u->room.m[k].name)) { g->ridx[k] = s->row[i].idx; break; }
    u->is_host = s->host == 0;
#if OM_ON_COUNTDOWN
    if ((g->ms_known = s->has_start_ms) != 0) {            /* the helper's count: everyone sees the same number */
        if (s->start_ms) {
            g->cd = 1;
            g->cd_end = frame + ((uint32_t)s->start_ms * g_fps + 999u) / 1000u;
            if (!u->count) om_onui_count(u, 1);           /* shown now; the step sets its seconds */
        } else if (g->cd && s->phase == SB_PH_IDLE) count_off(g, u);   /* cancelled */
        else if (g->cd) { g->cd = 0; g->cd_end = 0; om_onui_count(u, 0); }   /* the load began: on to the launch */
    } else
#endif
    if (s->phase == SB_PH_LOADING || s->phase == SB_PH_WAITING) count_from(g, u, frame);
    else if (s->phase == SB_PH_IDLE && g->cd) count_off(g, u);   /* cancelled (or over without a game) */
    u->sess.in_room = 1;
    emit(u, OM_LE_ROOM, 0, 0);
}

/* our ROOM, read and kept (our_room): 0 unanswered, 1 read, 2 read and its game is starting (the host's Start
 * counting, or the load begun: loading, or waiting for the host to decide) */
static int room_read(om_glue *g, om_onui *u, uint32_t frame)
{
    sb_room_t room;                                        /* read here, only what our_room keeps of it stays */
    if (!sbc_room(&room)) return 0;
    g->have |= 2;
    g->room_gen = sbc_room_gen;
    our_room(g, u, &room, frame);
    return room.handle && (room.phase == SB_PH_LOADING || room.phase == SB_PH_WAITING ||
                           (room.has_start_ms && room.start_ms)) ? 2 : 1;
}

/* the call's first room read is in: onui's held presses go on from it (om_onui_returned). starting: our room's game
 * is (a ROOM that says so, or its LOAD standing) -- a redial then asks no "Rejoin?": the room, and on to the load */
static void first_read(om_glue *g, om_onui *u, int starting)
{
    if (g->back && u->dl != OM_DL_NONE) om_onui_news(u, g->news, (uint16_t)(g_fps * OM_GLUE_NEWS_S));   /* not lost */
    if (!g->rhandle && u->sess.in_room) {                  /* held on screen through a lost call (F9.b2), and the new
                                                            * call's helper has no room for us: it went with the old call
                                                            * -- out of it quietly, no "no longer in the room" */
        u->sess.in_room = 0;
        u->is_host = 0;
    }
    om_onui_returned(u, g->back ? OM_RET_BACK : starting && u->sess.in_room ? OM_RET_STARTING : 0, g->news);
    g->first = g->back = 0;
    if (g->have & 1) invites(g, u);                        /* the ROOMS held back while first */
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

static void poll_reads(om_glue *g, om_onui *u, uint32_t frame)
{
    sb_start_t start;
    sb_load_t load;
    uint8_t next = 0;
    char r_t[LINK_RTT_MAX];
    int r, r_n;
    if (g->left == OM_GLUE_LEFT_DUE && !g->due && !g->misses && frame != g->left_at)   /* one try before a new POLL
                                                            * (never between a POLL's own tries: sbc would forget the
                                                            * POLL's seq), and only while POLLs are answered: on a dead
                                                            * line each try would put the redial off by a second */
        leave_again(g, frame);
    sbc_nowait = true;                                     /* the menu draws on until the answer is in */
    r = sbc_poll_menu(&g->state, &start, &load, g->page, g->touched != 0, &next);
    sbc_nowait = false;
    g->due = !r && sbc_error == SB_E_PENDING;
    if (r) g->rtt = (uint8_t)(g_frames - sbc_sent > 255u ? 255u : g_frames - sbc_sent);   /* nlc.h's frame clock */
    if (!r) {
        if (sbc_error == SB_E_PENDING) { g->next_poll = frame; return; }   /* read on next frame */
        if (sbc_error == SB_E_CALL_ENDED || ++g->misses >= OM_GLUE_MISSES) { lost(g, u); return; }
        g->next_poll = frame + (sbc_error == SB_E_NO_ANSWER ? 1u : 30u);   /* again soon; the tries took their time */
        return;
    }
    if ((r_n = link_rtt(&g->line, r_t, g->rtt, g_fps)) != 0) saturn_io_write_raw((const uint8_t *)r_t, r_n);
    g->misses = 0;
    g->touched = 0;                                        /* the helper has it */
    g->page = next;
    g->next_poll = frame + (next ? 1u : OM_GLUE_POLL);    /* the rest of the players' pages next frame */
    if (r == 3) {                                          /* LOAD: the room's game, to be mounted (plan Task 7) */
        if (!u->sess.in_room) {                            /* a room's (why 2) is sent until the helper has our LEAVE */
            if (load.game == SB_PICK_LOBBY || (g->left && frame - g->left_at < g_fps * OM_GLUE_LEFT_S)) return;
            if (load.why == OM_GLUE_LOAD_OWN) {
                g->load = load;                            /* ours (`sbhelper.py ctl load`): no room, no count */
                g->load_out = 1;
                return;
            }
            /* a room's LOAD and no room of ours: the ROOM that would have told us was lost, and while its load stands
             * the helper sends no STATE to have it read again. Read now -- never for a room we left ourselves (the
             * helper cannot tell the two apart: our own leave does) */
            if (load.why != OM_GLUE_LOAD_ROOM || g->left == OM_GLUE_LEFT_DUE || !room_read(g, u, frame)) return;
            if (g->first) first_read(g, u, 1);
            if (!u->sess.in_room) return;
        }
        g->load = load;
        g->load_out = 0;
#if OM_ON_COUNTDOWN
        if (g->ms_known || g->cd) {
            g->cd = 0;
            g->cd_end = 0;
            om_onui_count(u, 0);
        } else
#endif
            count_from(g, u, frame);
        emit(u, OM_LE_START, 0, load.title);
        return;
    }
    if (r != 1) { emit(u, OM_LE_START, 0, start.name); return; }
    if ((!(g->have & 1) || sbc_rooms_gen != g->rooms_gen) && sbc_rooms(&g->rooms)) {
        g->have |= 1;
        g->rooms_gen = sbc_rooms_gen;
        if (!g->first) invites(g, u);
    }
    if (!(g->have & 2) || sbc_room_gen != g->room_gen) r = room_read(g, u, frame);
    if (g->first && (g->have & 2)) first_read(g, u, r == 2);
}

/* MY_GAMES: the card's games, an empty list too (the helper waits for one), or that the card did not answer. Neither
 * goes to a helper with SB_CAP_LAUNCH, which has its own folder's games */
static void my_games(om_glue *g)
{
    int own = (sbc_helper_caps & SB_CAP_LAUNCH) != 0, sent = 0;
    if (!g->my_at || !(sbc_helper_caps & SB_CAP_MENU) || (own && !g->my_n)) { g->my_due = 0; return; }
    if (!g->my_unread) {
        sent = sbc_my_games(1, g->my_n, g->my_at);
        if (!sent && sbc_error != SB_E_NONE) { g->my_due--; return; }   /* a page lost: all of it again */
    }
    g->my_due = sent || own || sbc_my_games_unread() ? 0 : g->my_due - 1u;
}

/* --- a disc's own ids (onstamp.h), for a helper with SB_CAP_DISC_REPORT ----------------------------------------- */
typedef char om_trailer_is_his_report[OM_STAMP_TRAILER == SB_DISC_REPORT ? 1 : -1];   /* onstamp.h's length, sbc.h's */
static int disc_on(const om_glue *g) { return g->disc && g->disc_do && (sbc_helper_caps & SB_CAP_DISC_REPORT); }

/* ROOM_DO's trailer for game: the card asked unless its stamp (or that it has none) was read before. 0: the reader
 * cannot ask yet (OM_DS_LATER) -- no trailer, nothing kept */
static int disc_of(om_glue *g, uint32_t game, int asked, uint8_t *t)
{
    if (game != g->dk_id || g->dk_st > OM_DS_NOSTAMP) {
        uint8_t st = g->disc(game, asked, g->dk);
        g->dk_id = st == OM_DS_LATER ? 0 : game;
        g->dk_st = st;
        if (st == OM_DS_LATER) return 0;
    }
    om_stamp_trailer(t, g->dk_st, game, g->dk);
    return 1;
}

/* a press's ROOM_DO that joins room handle or picks its game. The game not known (0: the room has none yet, or is not
 * listed), or the reader not able to ask yet: "not on the card" for game 0, with zeros -- to the helper a menu that
 * reports and has nothing to say yet, where the six bytes alone are a menu that cannot report (and, with two room
 * programs out, "Update your card"). Nothing is noted as told then: disc_told says it once the ROOM shows the game */
static int room_do_game(om_glue *g, uint8_t op, uint8_t a, uint32_t b, uint8_t handle, uint32_t game)
{
    uint8_t t[OM_STAMP_TRAILER];
    int rc;
    if (!disc_on(g)) return sbc_room_do(op, a, b);
    if (!game || !disc_of(g, game, 1, t)) {
        om_stamp_trailer(t, OM_DS_ABSENT, 0, 0);
        return g->disc_do(op, a, b, t);
    }
    if ((rc = g->disc_do(op, a, b, t)) >= 0) { g->dk_h = handle; g->dk_told = game; g->dk_ts = g->dk_st; }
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

/* after a POLL's answer, no reply due: our room's game is not the one the helper has our disc for (the host changed
 * it, or we came in without one) -- read and told by itself, once for that game, answered or not. Only from a ROOM
 * and ROOMS that are the helper's newest: one asked for and not yet answered is a reply due, and its room an old one.
 * A game told as "the card did not answer": the reader is asked again here, a POLL's turn each (what it asks of the
 * card is its own to hold: onnet.c idx_hold), and its answer told by one more SB_RO_DISC -- the helper does not ask
 * again by itself, and that player has no seat until it hears */
static void disc_told(om_glue *g)
{
    uint8_t t[OM_STAMP_TRAILER];
    int room = g->rhandle && g->rgame && disc_on(g);
    if ((g->have & 3) != 3 || g->room_gen != sbc_room_gen || g->rooms_gen != sbc_rooms_gen) return;
    if (g->rhandle == g->dk_h && g->rgame == g->dk_told) {
        if (!room || g->dk_ts != OM_DS_SILENT) return;
        if (!disc_of(g, g->rgame, 0, t) || g->dk_st == OM_DS_SILENT) return;   /* not yet, still silent: next POLL */
    } else if (room && !disc_of(g, g->rgame, 0, t)) return;                /* not yet: at the next POLL */
    g->dk_h = g->rhandle;
    g->dk_told = g->rgame;
    g->dk_ts = room ? g->dk_st : 0;
    if (room) g->disc_do(SB_RO_DISC, 0, g->rgame, t);
}

/* a press that will ask the card (act: a join, an accepted invite, a game pick) while a reply is due: it waits, the
 * UART being polled -- until the POLL's try is answered or given up */
static int disc_wait(const om_glue *g, const om_lact *a)
{
    return g->due && g->st >= OM_GS_NAME && disc_on(g) &&
           (a->kind == OM_LA_JOIN || a->kind == OM_LA_ASKJOIN || a->kind == OM_LA_CREATE || a->kind == OM_LA_SETGAME ||
            (a->kind == OM_LA_ANSWER && a->b));
}

/* the lobby's reads one try a call (sbc_step): the screen goes on drawing while the helper is silent; a ROOMS or ROOM
 * left unanswered is read again at the next POLL */
static void poll(om_glue *g, om_onui *u, uint32_t frame)
{
    sbc_step = true;
    poll_reads(g, u, frame);
    sbc_step = false;
    if (g->my_due && g->st >= OM_GS_NAME && !g->due && !g->misses) my_games(g);
    if (g->st == OM_GS_ONLINE && !g->due && !g->misses) disc_told(g);
}

/* onui's request: the call, the name, or a room operation (ROOM_DO); the next POLL comes at once to show its result */
/* the room's one other member (the invited are not in it yet): its place in room.m; -1 none, or more than one */
static int sole_other(const om_onui *u)
{
    int i, m = -1;
    for (i = 0; i < u->room.n; i++) {                      /* as om_glue_missing counts them */
        if (!strcmp(u->room.m[i].name, u->me) || u->room.m[i].role == OM_RM_INVITED) continue;
        if (m >= 0) return -1;                             /* two others: one of them, or both */
        m = i;
    }
    return m;
}

static void act(om_glue *g, om_onui *u, uint32_t frame)
{
    om_lact a = u->act;
    const char *b_name = (a.kind == OM_LA_MOVE || a.kind == OM_LA_KICK) && a.b < u->room.n ? u->room.m[a.b].name : 0;
    int in = -1;                                           /* a room asked for (onui shows it at once): 1 the helper
                                                            * took it, 0 it did not (refused, or no answer) */
    memset(&u->act, 0, sizeof u->act);
    if (a.kind == OM_LA_CONNECT) {
        if (g->st != OM_GS_OFF) hang_up(g);
        g->st = OM_GS_MODEM;
        g->again = g->tries = g->misses = g->no_reattach = 0;
        if (g->my_n) g->my_unread = 0;                     /* the player's own connect: the games asked for again */
        return;
    }
    if (a.kind == OM_LA_DISCONNECT) {
        g->back = u->ret = 0;                              /* B Stay offline: nothing dialled, nothing kept */
        if (g->st >= OM_GS_HELLO) sbc_bye(0);
        if (g->st != OM_GS_OFF) hang_up(g);
        return;
    }
    if (g->st < OM_GS_NAME) return;
    if (g->left == OM_GLUE_LEFT_DUE && (a.kind == OM_LA_CREATE || a.kind == OM_LA_JOIN || a.kind == OM_LA_ASKJOIN ||
                                        a.kind == OM_LA_INVITE || (a.kind == OM_LA_ANSWER && a.b)))
        leave_again(g, frame);                             /* a new room asked for: the old one's LEAVE first. Still
                                                            * unanswered: owed on, unless the helper takes the new room
                                                            * (below) -- it leaves the old one for it */
    sbc_error = 0;
    switch (a.kind) {
    case OM_LA_NAME:
        if (!sbc_set_name(u->me)) { emit(u, OM_LE_NAME_TAKEN, 0, 0); return; }
        if (g->st == OM_GS_NAME) { g->st = OM_GS_ONLINE; emit(u, OM_LE_STEP_OK, OM_STEP_NAME, 0); }
        break;
    case OM_LA_CREATE:
        if (g->first) {                                    /* a room made before the call's first room read: ours, not
                                                            * one the helper held (no "Rejoin") */
            g->first = g->back = u->sync = 0;
            if (g->have & 1) invites(g, u);
        }
        int h = sbc_room_do(SB_RO_CREATE, a.a, 0);         /* OK's arg: the new room's handle */
        if ((in = h >= 0) != 0) {
            if (g->ids && a.b < g->n_ids)                  /* none: the host picks it */
                room_do_game(g, SB_RO_GAME, 0, g->ids[a.b], (uint8_t)h, g->ids[a.b]);
            if (u->inv_after) { a.b = (uint8_t)(u->inv_after - 1u); a.kind = OM_LA_INVITE; }   /* B6: then the invite */
        }
        u->inv_after = 0;
        if (a.kind != OM_LA_INVITE) break;
        /* fall through */
    case OM_LA_INVITE: {                                   /* b: the player's peer idx; what the helper did, said */
        int rc = sbc_room_do(SB_RO_INVITE, (uint8_t)a.b, 0);
        if (rc >= 0) emit(u, OM_LE_INVITED, (uint8_t)(rc == 1), 0);
        if (rc >= 0 && g->left != OM_GLUE_LEFT_DUE) g->left = 0;   /* (from no room: the helper makes ours for it) */
        break;
    }
    case OM_LA_ASKJOIN: {                                  /* B6: the player's room, by its host (else its member) */
        int i;
        for (i = 0; i < g->rooms.n; i++)
            if (g->rooms.room[i].host == (uint8_t)a.b || (g->rooms.room[i].n_idx && g->rooms.room[i].idx[0] == (uint8_t)a.b))
                break;
        if (i < g->rooms.n)
            in = room_do_game(g, SB_RO_JOIN, g->rooms.room[i].handle, 0, g->rooms.room[i].handle,
                              g->rooms.room[i].game) >= 0;
        else emit(u, OM_LE_LEFT, SB_E_NO_ROOM, 0);
        break;
    }
    case OM_LA_ANSWER: {
        int rc = a.b ? room_do_game(g, SB_RO_ANSWER, g->inv_handle, a.b, g->inv_handle, room_game(g, g->inv_handle))
                     : sbc_room_do(SB_RO_ANSWER, g->inv_handle, 0);   /* a no joins nothing: the six bytes */
        if (a.b) in = rc >= 0;                             /* a yes: the inviting room */
        break;
    }
    case OM_LA_LEAVE:                                      /* a start counting: not ours now */
        g->left = sbc_room_do(SB_RO_LEAVE, 0, 0) < 0 && sbc_error >= SB_E_NO_ANSWER ? OM_GLUE_LEFT_DUE : 1;
        count_off(g, u);
        g->left_at = frame;
        break;
    case OM_LA_JOIN: in = room_do_game(g, SB_RO_JOIN, a.a, a.b ? 1u : 0u, a.a, room_game(g, a.a)) >= 0; break;
    case OM_LA_SEAT: sbc_room_do(SB_RO_SEAT, a.a, 0); break;   /* b's low byte: the peer, 0 = this Saturn */
    case OM_LA_MOVE:                                       /* the host's: member b to seat a (none: watching) */
    case OM_LA_KICK: {
        uint8_t peer = b_name ? g->ridx[a.b] : 0xFFu;      /* the member as the last ROOM had it */
        if (peer == 0xFFu) break;
        if (a.kind == OM_LA_MOVE) sbc_room_do(SB_RO_SEAT, a.a, peer);
        else sbc_room_do(SB_RO_KICK, peer, 0);
        break;
    }
    case OM_LA_START: sbc_room_do(SB_RO_START, 0, 0); break;
#if OM_ON_COUNTDOWN
    case OM_LA_CANCEL: sbc_room_do(SB_RO_DECIDE, SB_DEC_CANCEL, 0); count_off(g, u); break;
#endif
    case OM_LA_PRIVATE: sbc_room_do(SB_RO_PRIVATE, a.a, 0); break;
    case OM_LA_DELAY: sbc_room_do(SB_RO_DELAY, a.a, 0); break;
    case OM_LA_PINGS: sbc_room_do(SB_RO_PINGS, a.a, 0); break;
    case OM_LA_GAMES: {                                    /* in a room the helper's GAMES are the room's: HERE ours,
                                                            * PLAYABLE every member's */
        sb_games_t gs;
        int i;
        g->ngames = g->nnot = 0;
        g->nthr = 0;
        if (sbc_games(&gs)) {
            g->gid[g->ngames++] = 0;
            for (i = 0; i < gs.n && g->ngames < OM_GLUE_GAMES; i++)
                if ((gs.game[i].flags & (SB_GAME_HERE | SB_GAME_PLAYABLE)) == (SB_GAME_HERE | SB_GAME_PLAYABLE)) {
                    if (gs.game[i].id == g->rgame) g->gid[0] = g->rgame;
                    else g->gid[g->ngames++] = gs.game[i].id;
                } else if ((gs.game[i].flags & SB_GAME_HERE) && g->nnot < OM_GLUE_GAMES) {
                    if (gs.game[i].flags & SB_GAME_THEIRS) g->nthr |= 1u << g->nnot;
                    g->nid[g->nnot++] = gs.game[i].id;
                }
        }
        {   /* whom these flags were read with (om_glue_lacker): the one other member, if one */
            int m = sole_other(u);
            g->lwho[0] = 0;
            if (m >= 0) strcpy(g->lwho, u->room.m[m].name);
        }
        g->games_gen++;
        emit(u, OM_LE_GAMES, g->ngames, 0);
        break;
    }
    case OM_LA_SETGAME:                                    /* the helper moves the seats (set_game) */
        if (a.a) {                                         /* the host's yes to "Remove NAME and play it?" (onui.h;
                                                            * b: the game's id). The game FIRST: the helper judges
                                                            * on the room as it is now, not as it was when the
                                                            * list was read (review D1: BEN gone, CAL in his place
                                                            * has the game -- taken, nobody removed). Refused with
                                                            * "not everyone has it" and NAME still the one other
                                                            * member of the last ROOM: NAME out, the game again.
                                                            * Anything else: said below, nobody removed */
            int m;
            if (!a.b) break;
            if (room_do_game(g, SB_RO_GAME, 0, a.b, g->rhandle, a.b) >= 0 || sbc_error != SB_E_NOT_IN_GAME) break;
            m = sole_other(u);
            if (m < 0 || m >= OM_ROOM_SLOTS || strcmp(u->room.m[m].name, u->rm) || g->ridx[m] == 0xFFu) break;
            sbc_error = 0;                                 /* that refusal is answered: only what follows is said */
            if (sbc_room_do(SB_RO_KICK, g->ridx[m], 0) < 0) break;
            room_do_game(g, SB_RO_GAME, 0, a.b, g->rhandle, a.b);
            break;
        }
        if (a.b && a.b < g->ngames) room_do_game(g, SB_RO_GAME, 0, g->gid[a.b], g->rhandle, g->gid[a.b]);
        break;
    case OM_LA_WAIT: sbc_room_wait(true); break;
    case OM_LA_UNWAIT: sbc_room_wait(false); break;
    default: return;
    }
    if (in > 0) g->left = 0;                               /* the helper took it: our LEAVE is behind it there (answered
                                                            * before, or made by its join / create), so the room it has
                                                            * us in is ours and its LOAD is not a left room's */
    if (!in && (!g->rhandle || g->left == OM_GLUE_LEFT_DUE)) emit(u, OM_LE_LEFT, 0, 0);   /* not in the room onui showed: the lobby (a room
                                                            * we do hold: the read below shows it again) */
    if (sbc_error > 0 && (sbc_error < SB_E_NO_ANSWER || !in)) {   /* the helper refused it: said, and the room read
                                                            * again (a Start shown at once comes back) -- audit B3.
                                                            * A room asked for and no answer: said too, and the read
                                                            * tells what the helper made of it */
        emit(u, OM_LE_REFUSED, sbc_error < SB_E_NO_ANSWER ? (uint8_t)sbc_error : 0, 0);
        g->have &= (uint8_t)~2u;
    }
    g->next_poll = frame;
}

static void hello(om_glue *g, om_onui *u)
{
    char name[13];
    bool ok;
    sbc_step = true;                                       /* one try a frame: the connect screen goes on */
    ok = sbc_hello_as((g->nodrive ? OM_GLUE_CAPS & ~SB_CAP_LOADS_DISCS : OM_GLUE_CAPS) | (g->debug ? SB_CAP_DEBUG | SB_CAP_UNATTENDED : 0u), 4, 0, OM_GLUE_TITLE, name);   /* a test card: never idled out */
    sbc_step = false;
    g->due = !ok && sbc_error == SB_E_PENDING;
    if (g->due) return;                                    /* unanswered: again next frame, its seq kept */
    if (!ok && g->reattach && !g->dte_try && sbc_error != SB_E_CALL_ENDED && om_nh_div() != LINK_14400 &&
        om_nh_redivide(LINK_14400) == 0) {                 /* once more, never at a faster speed */
        g->dte_try = g->reattach = 1;
        g->next_poll = g_frames + g_fps * OM_GLUE_REATTACH_QUIET_MS / 1000u;
        return;
    }
    if (!ok && g->reattach) {
        g->reattach = 0;
        g->no_reattach = 1;
        om_nh_drop();
        om_nh_hangup();
        g->st = OM_GS_MODEM;
        return;
    }
    if (ok) { g->line.n = 0; g->line.said = 0; }
    if (ok) om_nh_report(g->reattach ? (uint8_t)(1u + g->dte_try) : 0u);
    else om_nh_silent();
    g->reattach = 0;
    if (!ok || !(sbc_helper_caps & SB_CAP_ROOMS)) {
        fail(g, u, OM_STEP_LOBBY);                         /* no answer, or a helper too old for rooms */
        return;
    }
    if (!u->me[0] && name[0]) strncpy(u->me, name, OM_NAME_MAX);   /* the name the helper keeps for us */
    g->my_due = g->nodrive ? 0 : OM_GLUE_LIST_TRIES;
    my_games(g);
    g->have = 0;
    g->first = u->sync = 1;                                /* onui holds New room / Host online until the first read */
    g->n_inv = 0;
    g->page = 0;
    if (u->me[0] && !sbc_set_name(u->me)) {               /* taken: the name step, then its dialog */
        if (g->again) { fail(g, u, OM_STEP_LOBBY); return; }
        strcpy(name, u->me);
        u->me[0] = 0;
        g->st = OM_GS_NAME;
        emit(u, OM_LE_STEP_OK, OM_STEP_LOBBY, 0);
        strcpy(u->edit, name);                             /* the keyboard starts from the taken name */
        u->cur = (uint8_t)strlen(name);
        emit(u, OM_LE_NAME_TAKEN, 0, 0);
        return;
    }
    g->st = u->me[0] ? OM_GS_ONLINE : OM_GS_NAME;          /* no name yet: the name step (OM_LA_NAME) */
    if (g->again) emit(u, OM_LE_RECONNECTED, 0, 0);
    else emit(u, OM_LE_STEP_OK, OM_STEP_LOBBY, 0);
    g->again = g->tries = 0;
}

void om_glue_step(om_glue *g, om_onui *u, uint32_t frame)
{
    int r;
    if (u->act.kind != OM_LA_NONE && !disc_wait(g, &u->act)) act(g, u, frame);
    if (u->news_n && !u->dl) u->news_n--;                  /* a box is over the room's news: its seconds start after it */
#if OM_ON_COUNTDOWN
    if (g->cd_end) {                                       /* the start's seconds, from its end (frames) */
        int32_t left = (int32_t)(g->cd_end - frame);
        if (left <= 0 && g->ms_known) left = 1;            /* due: "1" until the helper's ROOM says the load began */
        if (left <= 0) g->cd_end = 0;
        om_onui_count(u, left <= 0 ? 0 : (uint8_t)((uint32_t)(left + (int32_t)g_fps - 1) / g_fps));
    }
#endif
    switch (g->st) {
    case OM_GS_MODEM:
        if (u->ret) {                                      /* back from a room's game: B Stay offline, first */
            if ((int32_t)(frame - g->hold) < 0) break;
            u->ret = 0;
        }
        if ((r = om_nh_modem()) < 0) { fail(g, u, OM_STEP_MODEM); break; }
        ok_step(g, u, OM_STEP_MODEM);
        g->st = OM_GS_DIAL;
        if (r == 1 && !g->no_reattach) {
            g->reattach = 1;
            g->dte_try = 0;
            g->next_poll = frame + g_fps * OM_GLUE_REATTACH_QUIET_MS / 1000u;   /* the quiet, then the marker */
            g->st = OM_GS_HELLO;
        }
        break;
    case OM_GS_DIAL:
        if ((r = om_nh_dial_begin()) < 0) { fail(g, u, OM_STEP_PC); break; }
        if (r) g->st = OM_GS_CALLING;
        break;
    case OM_GS_CALLING:
        if ((r = om_nh_dial_step()) < 0) { fail(g, u, OM_STEP_PC); break; }
        if (!r) break;
        ok_step(g, u, OM_STEP_PC);
        g->st = OM_GS_HELLO;
        break;
    case OM_GS_HELLO:
        if (g->reattach == 1) {
            static const uint8_t k_a5[8] = { 0xA5, 0xA5, 0xA5, 0xA5, 0xA5, 0xA5, 0xA5, 0xA5 };
            if ((int32_t)(frame - g->next_poll) < 0) break;
            saturn_io_write_raw(k_a5, 8);
            g->reattach = 2;
        }
        hello(g, u);
        if (g->reattach != 1) g->next_poll = frame + 1u;   /* the lobby at once */
        break;
    case OM_GS_NAME:
    case OM_GS_ONLINE:
        if ((int32_t)(frame - g->next_poll) >= 0) poll(g, u, frame);
        break;
    default:
        break;
    }
}

const char *om_glue_missing(const om_glue *g, const om_onui *u, int k, char *out, uint32_t cap)
{
    int i, n = 0;
    out[0] = 0;
    if (k >= 0 && k < g->nnot && !((g->nthr >> k) & 1u))     /* no THEIRS: none of the others has it */
        for (i = 0; i < u->room.n && n >= 0; i++) {
            const char *nm = u->room.m[i].name;
            if (!strcmp(nm, u->me) || u->room.m[i].role == OM_RM_INVITED) continue;
            if (strlen(out) + strlen(nm) + 25u > cap) n = -1;   /* too many names for the line */
            else { if (n++) strcat(out, ", "); strcat(out, nm); }
        }
    if (n > 0) strcat(out, n > 1 ? " don't have this game" : " doesn't have this game");
    else strcpy(out, k < 0 || k >= g->nnot ? "Not available online" : "Not everyone here has this game");
    return out;
}

uint8_t om_glue_launch_kind(om_glue *g, uint8_t kind, uint32_t id)
{
    if (kind != OM_LK_NORMAL || !id || g->st < OM_GS_NAME) return kind;
    if ((g->rhandle && id != g->rgame) || g->left == OM_GLUE_LEFT_DUE)   /* off to another game: not listed in the
                                                            * room -- nor in one our LEAVE has not reached yet (the
                                                            * launch ends the link: its last chance) */
        sbc_room_do(SB_RO_LEAVE, 0, 0);
    g->load.game = id;
    return OM_LK_ROOM;
}

int om_glue_exit(om_glue *g)
{
    if (g->st < OM_GS_NAME || !(sbc_helper_caps & SB_CAP_KEEP_LINE)) return 0;
    sbc_bye(SB_BYE_KEEP);
    g->st = OM_GS_OFF;
    return om_nh_handover();
}

uint16_t om_glue_pad(uint32_t frame)
{
    uint16_t p = sbc_remote_pad(frame);
    return (uint16_t)(p << 8 | p >> 8);                   /* smpcpad.h's order is SGL's PER_DGT_* bytes swapped */
}

int om_glue_prelaunch(om_glue *g, uint32_t *game)
{
    int up = 0;
    g->load_out = 0;
    *game = g->load.game;                                  /* never the room's own: nobody would come back from it */
    if (g->st >= OM_GS_NAME && *game) sbc_loading(*game, false);
    if (g->st >= OM_GS_HELLO) up = om_nh_handover();
    g->st = OM_GS_OFF;
    return up;
}

const char *om_glue_lacker(const om_glue *g, const om_onui *u, int k)
{
    int m;
    if (!u->is_host || k < 0 || k >= g->nnot || ((g->nthr >> k) & 1u)) return 0;
    m = sole_other(u);
    if (m < 0 || strcmp(u->room.m[m].name, g->lwho)) return 0;   /* not who the flags were read with (review D1) */
    return u->room.m[m].name;
}
