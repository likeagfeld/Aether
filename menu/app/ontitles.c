/* menu/app/ontitles.c -- the titles of the listed rooms' and the players' games, all read from ONLINE.IDX in one pass
 * when one is missing. BSD-3-Clause. */
#include "onparts.h"
#include <string.h>
#include "satiator.h"

#define TITLE_POOL 192u                                 /* back to back; one that does not fit shows "" */
static char s_pool[TITLE_POOL + 1u];
static uint32_t s_title_id[SB_MAX_ROOMS];
static uint8_t s_title_at[SB_MAX_ROOMS];                /* its place in the pool; TITLE_POOL, the pool's end: "" */
uint8_t g_n_titles, g_title_missing, g_title_used;
uint32_t g_title_asked;

static int title_one(const om_idx_line *l, void *ctx)
{
    uint32_t len = strlen(l->display) + 1u;
    uint8_t k;
    (void)ctx;
    for (k = 0; k < g_n_titles; k++) {
        if (s_title_id[k] != l->id || s_title_at[k] != TITLE_POOL || g_title_used + len > TITLE_POOL) continue;
        memcpy(s_pool + g_title_used, l->display, len);
        s_title_at[k] = g_title_used;
        g_title_used = (uint8_t)(g_title_used + len);
    }
    return 0;
}

static void title_want(uint32_t id)
{
    uint8_t k = 0;
    while (k < g_n_titles && s_title_id[k] != id) k++;
    if (k < g_n_titles || !id || k >= SB_MAX_ROOMS) return;
    s_title_id[k] = id;
    s_title_at[k] = TITLE_POOL;
    g_n_titles++;
}

void titles_read(void)
{   /* the listed rooms' games first, then our room's and the players', as long as places are left */
    uint8_t i;
    uint32_t t = s_diag.tmo;
    if (card_hold()) return;
    g_n_titles = g_title_used = 0;
    for (i = 0; i < g_on_link.rooms.n && i < SB_MAX_ROOMS; i++) title_want(g_on_link.rooms.room[i].game);
    title_want(g_on_link.room_game);
    title_want(g_title_asked);
    for (i = 0; i < SB_MAX_PEERS && (int)i < g_on_link.state.n; i++) title_want(g_on_link.state.peer[i].game);
    idx_scan(title_one, 0);
    if (s_diag.tmo != t) g_n_titles = 0;                /* not answered: none known, so the next draw asks again */
    g_title_missing = 0;
}

const char *title_of(uint32_t id, int ask)
{
    uint8_t k;
    for (k = 0; k < g_n_titles; k++)
        if (s_title_id[k] == id) return s_pool + s_title_at[k];
    if (ask) g_title_missing = 1;
    return "";
}
