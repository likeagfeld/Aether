/* menu/app/ontitles.c -- the titles of the listed rooms' and the players' games, from ONLINE.IDX. BSD-3-Clause. */
#include "onparts.h"
#include <string.h>
#include "satiator.h"

#define TITLE_POOL 192u /* the titles, back to back (8 of 23 B on average; one past it shows "") */

static uint32_t s_title_id[SB_MAX_ROOMS];      /* the listed rooms' games (and ours, and the players'), */

/* each title's place in s_title_pool (TITLE_POOL: none, or not on this card) */
static uint8_t s_title_at[SB_MAX_ROOMS];

static char s_title_pool[TITLE_POOL + 1u];
uint8_t g_n_titles, g_title_missing, g_title_used;
uint32_t g_title_asked;


/* the listed rooms' game titles: when a room's game is not among them, all read again in one pass */
static int title_one(const om_idx_line *l, void *ctx)
{
    uint8_t k;
    (void)ctx;
    uint32_t n = strlen(l->display) + 1u;            /* what players see (ONLINE.IDX's third column, else the title) */
    for (k = 0; k < g_n_titles; k++)
        if (s_title_id[k] == l->id && s_title_at[k] == TITLE_POOL && g_title_used + n <= TITLE_POOL) {
            memcpy(s_title_pool + g_title_used, l->display, n);
            s_title_at[k] = g_title_used;
            g_title_used = (uint8_t)(g_title_used + n);
        }
    return 0;
}

static void title_want(uint32_t id)
{
    uint8_t k;
    for (k = 0; k < g_n_titles && s_title_id[k] != id; k++)
        ;
    if (k == g_n_titles && id && k < SB_MAX_ROOMS) { s_title_id[k] = id; s_title_at[k] = TITLE_POOL; g_n_titles++; }
}

void titles_read(void)
{   /* the listed rooms' games first, then our room's and the players' (as long as places are left) */
    uint8_t i;
    uint32_t t = s_diag.tmo;
    if (card_hold()) return;                               /* the card is not answering: asked again once it does */
    g_n_titles = g_title_used = 0;
    for (i = 0; i < g_on_link.rooms.n && i < SB_MAX_ROOMS; i++) title_want(g_on_link.rooms.room[i].game);
    title_want(g_on_link.rgame);
    title_want(g_title_asked);                                    /* (kept: one place, after the room's own) */
    for (i = 0; i < SB_MAX_PEERS && (int)i < g_on_link.state.n; i++) title_want(g_on_link.state.peer[i].game);
    idx_scan(title_one, 0);
    if (s_diag.tmo != t) g_n_titles = 0; /* not answered: none known, so the next draw asks
                                                                   * again */
    g_title_missing = 0;
}

const char *title_of(uint32_t id, int ask)   /* ask: a listed room's (a miss reads them again) */
{
    uint8_t k;
    for (k = 0; k < g_n_titles; k++)
        if (s_title_id[k] == id) return s_title_pool + s_title_at[k];   /* TITLE_POOL: the pool's end, "" */
    if (ask) g_title_missing = 1;
    return "";
}
