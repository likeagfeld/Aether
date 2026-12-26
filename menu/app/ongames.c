/* menu/app/ongames.c -- see ongames.h. BSD-3-Clause. */
#include <string.h>
#include "browse.h"
#include "ongames.h"

#define ROW   32u
#define FOLD  8u
#define NAMES (18u + 34u + 5u + 25u)                      /* "AetherOnlineGames/TITLE/ID.cue" and the title */
#define LINE  (8u + 7u + 33u + 1u + 24u + 1u)             /* "ID 2 2 1 TITLE/ID<tab>TITLE\n" */

static char *put(char *o, const char *s) { while (*s) *o++ = *s++; return o; }
static char *hex8(char *o, uint32_t v)
{
    int i;
    for (i = 28; i >= 0; i -= 4) *o++ = "0123456789ABCDEF"[(v >> i) & 15u];
    return o;
}

/* a game's folder and file: the list shows the folder's name. A title's own '/' would end it */
static char *folder(char *o, const sb_game_t *g)
{
    const char *s;
    for (s = g->title; *s; s++) *o++ = *s == '/' ? ' ' : *s;
    *o++ = '/';
    return hex8(o, g->id);
}

int om_ongames(const sb_games_t *g, const om_gamesdb *db, uint8_t *buf, uint32_t cap, om_libidx *l, const char **idx,
               uint32_t *idx_len)
{
    uint32_t n = 0, k, i, pool;
    uint8_t *fold;
    char *names, *o, key[17];
    for (i = 0; i < (uint32_t)g->n; i++) n += (g->game[i].flags & SB_GAME_HERE) != 0;
    pool = 1u + 18u + n * NAMES;
    if (n * ROW + 2u * FOLD + pool + n * LINE > cap) return -1;
    fold = buf + n * ROW;
    names = (char *)fold + 2u * FOLD;
    memset(buf, 0, n * ROW + 2u * FOLD);
    *names = 0;                                            /* offset 0: the root's path, and "no title" */
    o = put(names + 1, om_bk_name(OM_BK_AETHER));
    *o++ = 0;
    om_put16(fold + 4, 0xFFFFu);
    om_put32(fold + FOLD, 1u);
    for (i = k = 0; i < (uint32_t)g->n; i++) {
        uint8_t *r = buf + ROW * k;
        if (!(g->game[i].flags & SB_GAME_HERE)) continue;
        if (db && om_gamesdb_alias(db, g->game[i].title, key)) memcpy(r, key, 16);
        r[0x10] = r[0x11] = r[0x13] = 1;                   /* disc 1 of 1, a cue */
        om_put32(r + 0x14, (uint32_t)(o - names));
        om_put16(r + 0x18, 1u);
        om_put16(r + 0x1A, OM_LIB_TITLE);
        o = put(o, om_bk_name(OM_BK_AETHER));
        *o++ = '/';
        o = put(folder(o, &g->game[i]), ".cue");
        *o++ = 0;
        om_put32(r + 0x1C, (uint32_t)(o - names));
        o = put(o, g->game[i].title);
        *o++ = 0;
        k++;
    }
    memset(l, 0, sizeof *l);
    l->table = buf;
    l->count = n;
    l->fold = fold;
    l->nfolders = 2;
    l->pool = names;
    l->pool_size = (uint32_t)(o - names);
    *idx = o;
    for (i = 0; i < (uint32_t)g->n; i++) {
        if (!(g->game[i].flags & SB_GAME_HERE)) continue;
        o = put(hex8(o, g->game[i].id), " 2 2 1 ");        /* the seats: the helper's rules decide in the room */
        o = folder(o, &g->game[i]);
        *o++ = '\t';
        o = put(o, g->game[i].title);
        *o++ = '\n';
    }
    *idx_len = (uint32_t)(o - *idx);
    return (int)n;
}
