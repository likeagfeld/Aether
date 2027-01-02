/* menu/src/onroom.c -- see onroom.h. BSD-3-Clause. */
#include "onroom.h"
#include <string.h>

#define SEAT_BIT(s) ((uint16_t)(1u << ((s) - 1)))

static uint8_t clamp(uint8_t v, uint8_t lo, uint8_t hi) { return v < lo ? lo : (v > hi ? hi : v); }

static void set_name(char *d, const char *s)
{
    uint8_t i = 0;
    while (s[i] && i < OM_NAME_MAX) { d[i] = s[i]; i++; }
    d[i] = 0;
}

static int add(om_room *r, const char *name, uint8_t role, uint16_t seats)
{
    om_member *m;
    if (r->n >= OM_ROOM_SLOTS) return -1;
    m = &r->m[r->n];
    memset(m, 0, sizeof *m);
    set_name(m->name, name);
    m->role = role;
    m->seats = seats;
    m->st = OM_ST_NOT_READY;
    return r->n++;
}

static int seat_taken(const om_room *r, uint8_t seat)
{
    uint8_t i;
    for (i = 0; i < r->n; i++)
        if (r->m[i].role == OM_RM_PLAYER && (r->m[i].seats & SEAT_BIT(seat))) return 1;
    return 0;
}

static void to_watcher(om_member *m)
{
    m->role = OM_RM_WATCHER;
    m->seats = 0;
    m->st = OM_ST_NOT_READY;
}

void om_room_init(om_room *r, const char *host, const om_game_rules *g, uint8_t priv)
{
    memset(r, 0, sizeof *r);
    r->g.seats = clamp(g->seats, 1, OM_SEATS_MAX);
    r->g.min_players = g->min_players;
    r->g.per_saturn = clamp(g->per_saturn, 1, OM_PER_SATURN_MAX);
    r->priv = priv ? 1 : 0;
    r->phase = OM_PH_ROOM;
    r->dmode_def = r->dmode_fix = OM_FIX_NONE;          /* until the helper tells */
    r->host = (uint8_t)add(r, host, OM_RM_PLAYER, SEAT_BIT(1));
}

int om_room_find(const om_room *r, const char *name)
{
    uint8_t i;
    for (i = 0; i < r->n; i++)
        if (!strncmp(r->m[i].name, name, OM_NAME_MAX)) return i;
    return -1;
}

int om_room_coming(const om_room *r, int *first)
{
    int i, n = 0;
    *first = -1;
    for (i = 0; i < r->n; i++) {
        const om_member *m = &r->m[i];
        if (m->role == OM_RM_INVITED || (m->st != OM_ST_RETURNING && m->st != OM_ST_RECONNECTING)) continue;
        if (!n++) *first = i;
    }
    return n;
}

uint8_t om_member_seat(const om_member *m)
{
    uint8_t s;
    for (s = 1; s <= OM_SEATS_MAX; s++)
        if (m->seats & SEAT_BIT(s)) return s;
    return 0;
}

uint8_t om_member_seat_count(const om_member *m)
{
    uint8_t s, k = 0;
    for (s = 1; s <= OM_SEATS_MAX; s++)
        if (m->seats & SEAT_BIT(s)) k++;
    return k;
}

uint8_t om_room_in_room(const om_room *r)
{
    uint8_t i, k = 0;
    for (i = 0; i < r->n; i++)
        if (r->m[i].role != OM_RM_INVITED) k++;
    return k;
}

uint8_t om_room_players(const om_room *r)
{
    uint8_t i, k = 0;
    for (i = 0; i < r->n; i++)
        if (r->m[i].role == OM_RM_PLAYER) k = (uint8_t)(k + om_member_seat_count(&r->m[i]));
    return k;
}

uint8_t om_room_free_seat(const om_room *r)
{
    uint8_t s;
    for (s = 1; s <= r->g.seats; s++)
        if (!seat_taken(r, s)) return s;
    return 0;
}

int om_room_join(om_room *r, const char *name, int watch)
{
    int i = om_room_find(r, name);
    uint8_t seat = 0;
    if (i >= 0 && r->m[i].role != OM_RM_INVITED) return OM_RR_BAD;
    if (om_room_in_room(r) >= OM_ROOM_MAX) return OM_RR_FULL;
    if (r->priv && i < 0) return OM_RR_PRIVATE;
    if (!watch && r->phase == OM_PH_ROOM) seat = om_room_free_seat(r);
    if (i < 0) i = add(r, name, OM_RM_WATCHER, 0);
    if (i < 0) return OM_RR_FULL;
    to_watcher(&r->m[i]);
    if (seat) { r->m[i].role = OM_RM_PLAYER; r->m[i].seats = SEAT_BIT(seat); }
    return OM_RR_OK;
}

int om_room_take_seat(om_room *r, const char *name, uint8_t seat)
{
    int i = om_room_find(r, name);
    om_member *m;
    if (i < 0 || r->m[i].role == OM_RM_INVITED) return OM_RR_BAD;
    if (r->phase != OM_PH_ROOM) return OM_RR_BUSY;
    if (seat < 1 || seat > r->g.seats) return OM_RR_BAD;
    if (seat_taken(r, seat)) return OM_RR_TAKEN;
    m = &r->m[i];
    if (m->role == OM_RM_PLAYER && r->g.per_saturn > 1) {
        if (om_member_seat_count(m) >= r->g.per_saturn) return OM_RR_FULL;
        m->seats |= SEAT_BIT(seat);
    } else {
        m->seats = SEAT_BIT(seat);
    }
    m->role = OM_RM_PLAYER;
    m->st = OM_ST_NOT_READY;
    m->queue = 0;
    return OM_RR_OK;
}

int om_room_give_up_seat(om_room *r, const char *name, uint8_t seat)
{
    int i = om_room_find(r, name);
    if (i < 0 || r->m[i].role != OM_RM_PLAYER || seat < 1 || seat > OM_SEATS_MAX) return OM_RR_BAD;
    if (!(r->m[i].seats & SEAT_BIT(seat))) return OM_RR_BAD;
    if (r->phase != OM_PH_ROOM) return OM_RR_BUSY;
    r->m[i].seats &= (uint16_t)~SEAT_BIT(seat);
    if (!r->m[i].seats) to_watcher(&r->m[i]);
    return OM_RR_OK;
}

int om_room_watch(om_room *r, const char *name)
{
    int i = om_room_find(r, name);
    if (i < 0 || r->m[i].role == OM_RM_INVITED) return OM_RR_BAD;
    if (r->phase != OM_PH_ROOM) return OM_RR_BUSY;
    to_watcher(&r->m[i]);
    return OM_RR_OK;
}

int om_room_set_ready(om_room *r, const char *name, int ready)
{
    int i = om_room_find(r, name);
    if (i < 0 || r->m[i].role != OM_RM_PLAYER || r->phase != OM_PH_ROOM) return OM_RR_BAD;
    r->m[i].st = ready ? OM_ST_READY : OM_ST_NOT_READY;
    return OM_RR_OK;
}

static void drop_at(om_room *r, int i)
{
    uint8_t k;
    for (k = (uint8_t)i; k + 1 < r->n; k++) r->m[k] = r->m[k + 1];
    r->n--;
    if (r->host > i) r->host--;
}

static int is_host(const om_room *r, const char *actor)
{
    int i = om_room_find(r, actor);
    return i >= 0 && (uint8_t)i == r->host;
}

int om_room_check(const om_room *r, const char *name, const om_joiner *j)
{
    int i = om_room_find(r, name);
    if (r->priv && (i < 0 || r->m[i].role != OM_RM_INVITED)) return OM_RR_PRIVATE;
    if (!j->has_game) return OM_RR_NO_GAME;
    if (!j->same_version) return OM_RR_OTHER_VERSION;
    if (!j->reaches_all) return OM_RR_NO_LINK;
    if (om_room_in_room(r) >= OM_ROOM_MAX) return OM_RR_FULL;
    return OM_RR_OK;
}

int om_room_invite(om_room *r, const char *actor, const char *name)
{
    if (!is_host(r, actor)) return OM_RR_NOT_HOST;
    if (om_room_find(r, name) >= 0) return OM_RR_BAD;
    return add(r, name, OM_RM_INVITED, 0) < 0 ? OM_RR_FULL : OM_RR_OK;
}

int om_room_decline(om_room *r, const char *name)
{
    int i = om_room_find(r, name);
    if (i < 0 || r->m[i].role != OM_RM_INVITED) return OM_RR_BAD;
    drop_at(r, i);
    return OM_RR_OK;
}

static void pass_host(om_room *r)
{
    uint8_t i, best = 0xFF, seat = 0xFF;
    for (i = 0; i < r->n; i++)
        if (r->m[i].role == OM_RM_PLAYER && om_member_seat(&r->m[i]) < seat) { seat = om_member_seat(&r->m[i]); best = i; }
    for (i = 0; best == 0xFF && i < r->n; i++)
        if (r->m[i].role == OM_RM_WATCHER) best = i;
    r->host = best == 0xFF ? 0 : best;
}

const char *om_room_host(const om_room *r)
{
    return om_room_in_room(r) ? r->m[r->host].name : "";
}

int om_room_to_watching(om_room *r, const char *actor, const char *name)
{
    int i = om_room_find(r, name);
    if (!is_host(r, actor)) return OM_RR_NOT_HOST;
    if (i < 0 || r->m[i].role != OM_RM_PLAYER || (uint8_t)i == r->host) return OM_RR_BAD;
    if (r->phase != OM_PH_ROOM) return OM_RR_BUSY;
    to_watcher(&r->m[i]);
    return OM_RR_OK;
}

int om_room_move_seat(om_room *r, const char *actor, const char *name, uint8_t seat)
{
    int i = om_room_find(r, name);
    uint8_t k, from;
    if (!is_host(r, actor)) return OM_RR_NOT_HOST;
    if (i < 0 || r->m[i].role != OM_RM_PLAYER || seat < 1 || seat > r->g.seats) return OM_RR_BAD;
    if (r->phase != OM_PH_ROOM) return OM_RR_BUSY;
    from = om_member_seat(&r->m[i]);
    if (from == seat) return OM_RR_OK;
    for (k = 0; k < r->n; k++)
        if ((int)k != i && r->m[k].role == OM_RM_PLAYER && (r->m[k].seats & SEAT_BIT(seat))) {
            r->m[k].seats = (uint16_t)((r->m[k].seats & ~SEAT_BIT(seat)) | SEAT_BIT(from));
            r->m[k].st = OM_ST_NOT_READY;
        }
    r->m[i].seats = (uint16_t)((r->m[i].seats & ~SEAT_BIT(from)) | SEAT_BIT(seat));
    r->m[i].st = OM_ST_NOT_READY;
    return OM_RR_OK;
}

int om_room_remove(om_room *r, const char *actor, const char *name)
{
    int i = om_room_find(r, name);
    if (!is_host(r, actor)) return OM_RR_NOT_HOST;
    if (i < 0 || (uint8_t)i == r->host) return OM_RR_BAD;
    drop_at(r, i);
    return OM_RR_OK;
}

int om_room_make_host(om_room *r, const char *actor, const char *name)
{
    int i = om_room_find(r, name);
    if (!is_host(r, actor)) return OM_RR_NOT_HOST;
    if (i < 0 || r->m[i].role == OM_RM_INVITED) return OM_RR_BAD;
    r->host = (uint8_t)i;
    return OM_RR_OK;
}

int om_room_leave(om_room *r, const char *name)
{
    int i = om_room_find(r, name);
    int was_host;
    if (i < 0 || r->m[i].role == OM_RM_INVITED) return OM_RR_BAD;
    was_host = (uint8_t)i == r->host;
    drop_at(r, i);
    if (!om_room_in_room(r)) { r->n = 0; r->host = 0; return OM_RR_CLOSED; }
    if (was_host) pass_host(r);
    return OM_RR_OK;
}

int om_room_can_start(const om_room *r, const char *actor)
{
    if (!is_host(r, actor)) return OM_RR_NOT_HOST;
    if (r->phase != OM_PH_ROOM) return OM_RR_BUSY;
    if (om_room_players(r) < r->g.min_players) return OM_RR_WAIT;
    return OM_RR_OK;
}

int om_room_start(om_room *r, const char *actor)
{
    uint8_t i;
    int rc = om_room_can_start(r, actor);
    if (rc != OM_RR_OK) return rc;
    for (i = 0; i < r->n; i++)
        if (r->m[i].role == OM_RM_PLAYER) r->m[i].st = OM_ST_PLAYING;
    r->phase = OM_PH_PLAYING;
    return OM_RR_OK;
}

int om_room_wait(om_room *r, const char *name)
{
    int i = om_room_find(r, name);
    if (i < 0 || r->m[i].role != OM_RM_WATCHER) return OM_RR_BAD;
    if (!r->m[i].queue) r->m[i].queue = ++r->qseq;
    return OM_RR_OK;
}

int om_room_unwait(om_room *r, const char *name)
{
    int i = om_room_find(r, name);
    if (i < 0 || r->m[i].role != OM_RM_WATCHER) return OM_RR_BAD;
    r->m[i].queue = 0;
    return OM_RR_OK;
}

static int longest_waiting(const om_room *r)
{
    uint8_t i;
    int best = -1;
    for (i = 0; i < r->n; i++)
        if (r->m[i].role == OM_RM_WATCHER && r->m[i].queue && (best < 0 || r->m[i].queue < r->m[best].queue)) best = i;
    return best;
}

void om_room_game_over(om_room *r)
{
    uint8_t i, s;
    int w;
    for (i = 0; i < r->n; i++)
        if (r->m[i].role == OM_RM_PLAYER) r->m[i].st = OM_ST_NOT_READY;
    r->phase = OM_PH_ROOM;
    if (longest_waiting(r) < 0) return;
    for (s = 1; s <= r->g.seats; s++)                       /* the players who just played: back of the line */
        for (i = 0; i < r->n; i++)
            if (r->m[i].role == OM_RM_PLAYER && om_member_seat(&r->m[i]) == s) {
                to_watcher(&r->m[i]);
                r->m[i].queue = ++r->qseq;
            }
    while ((s = om_room_free_seat(r)) != 0 && (w = longest_waiting(r)) >= 0) {
        r->m[w].role = OM_RM_PLAYER;
        r->m[w].seats = SEAT_BIT(s);
        r->m[w].st = OM_ST_NOT_READY;
        r->m[w].queue = 0;
    }
}

static int mid_game_player(const om_room *r, const char *name)
{
    int i = om_room_find(r, name);
    if (i < 0 || r->phase != OM_PH_PLAYING || r->m[i].role != OM_RM_PLAYER) return -1;
    return i;
}

int om_room_left_game(om_room *r, const char *name)
{
    int i = mid_game_player(r, name);
    if (i < 0 || (uint8_t)i == r->host) return OM_RR_BAD;
    r->m[i].st = OM_ST_LEFT;
    return OM_RR_OK;
}

int om_room_dropped(om_room *r, const char *name)
{
    int i = mid_game_player(r, name);
    if (i < 0) return OM_RR_BAD;
    if ((uint8_t)i != r->host) { r->m[i].st = OM_ST_IDLE; return OM_RR_OK; }
    om_room_game_over(r);
    return om_room_leave(r, name);
}

int om_room_end(om_room *r, const char *actor)
{
    if (!is_host(r, actor)) return OM_RR_NOT_HOST;
    if (r->phase != OM_PH_PLAYING) return OM_RR_BAD;
    om_room_game_over(r);
    return OM_RR_OK;
}
