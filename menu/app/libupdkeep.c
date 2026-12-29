/* menu/app/libupdkeep.c -- what a whole scan cannot find again, kept from the stale index before the scan
 * writes over it: the titles, and which facts it had of each game. BSD-3-Clause. */
#include <string.h>
#include "libupdparts.h"

#define KNEW_OFF  KEEP_OFF                  /* a whole scan: what the stale index knew of each game */
#define TITLES_OFF (KNEW_OFF + 4u * OM_SCAN_MAXENT) /* ... and its titles, to 112K */

/* a whole scan's: a word for each game of the stale index: its path's CRC, the low bits what that index knew of it */
#define KNEW_KEY    1u                        /* its GAMES.DB key */

#define KNEW_SET    2u                        /* its disc set */
#define KNEW_DISCS  4u                        /* its discs' number */
#define KNEW_UNREAD 8u                        /* it did not read in this scan */
#define KNEW_BITS   15u
#define s_known ((uint32_t *)(void *)(STAGE + KNEW_OFF))

/* g_titles_used: bytes of titles, each a CRC, the path, the title, to 4 bytes */
uint32_t g_n_known, g_titles_used;

void lu_note_unread(const char *path)
{
    uint32_t i, crc;
    if (!g_n_known) return;
    crc = om_crc32(0, path, (uint32_t)strlen(path)) & ~KNEW_BITS;
    for (i = 0; i < g_n_known; i++) if ((s_known[i] & ~KNEW_BITS) == crc) s_known[i] |= KNEW_UNREAD;
}

static uint32_t row_facts(const uint8_t *row)
{
    static const uint8_t no_key[16];
    return (memcmp(row, no_key, 16) ? KNEW_KEY : 0) | (om_be16(row + 0x1A) >> 4 ? KNEW_SET : 0) | (row[0x11] > 1
                                                                      ? KNEW_DISCS : 0);
}

/* What a whole scan cannot find again, kept before it writes over the stale index: the titles. 0: no room for all. */
int lu_remember_index(const om_libidx *index)
{
    uint32_t i, all = index->count <= OM_SCAN_MAXENT;
    for (i = 0; i < index->count && i < OM_SCAN_MAXENT; i++) {
        const uint8_t *row = index->table + 32 * i;
        const char *path = index->pool + om_be32(row + 0x14), *title = index->pool + om_be32(row + 0x1C);
        uint32_t path_len = (uint32_t)strlen(path) + 1, title_len = (uint32_t)strlen(title) + 1,
            crc = om_crc32(0, path, path_len - 1);
        uint8_t *kept = STAGE + TITLES_OFF + g_titles_used;
        s_known[g_n_known++] = (crc & ~KNEW_BITS) | row_facts(row);
        if (!(om_be16(row + 0x1A) & OM_LIB_TITLE)) continue;
        if (g_titles_used + 4 + path_len + title_len + 3 > STRINGS_OFF - TITLES_OFF) { all = 0; continue; }
        memcpy(kept, &crc, 4);
        memcpy(kept + 4, path, path_len);
        memcpy(kept + 4 + path_len, title, title_len);
        g_titles_used += (4 + path_len + title_len + 3) & ~3u;
    }
    return (int)all;
}

const char *lu_kept_title(const char *path)
{
    uint32_t at = 0, crc, kept_crc;
    if (!g_titles_used) return NULL;
    crc = om_crc32(0, path, (uint32_t)strlen(path));
    while (at < g_titles_used) {
        const char *kept = (const char *)STAGE + TITLES_OFF + at, *title = kept + 4 + strlen(kept + 4) + 1;
        memcpy(&kept_crc, kept, 4);
        if (kept_crc == crc && !strcmp(kept + 4, path)) return title;
        at += (uint32_t)(title + strlen(title) + 1 - kept + 3) & ~3u;
    }
    return NULL;
}

/* a game that did not read has less in the new index than in the stale one: its path there, NULL when there is none */
const char *lu_game_that_lost(const om_libidx *index)
{
    uint32_t i, j;
    for (i = 0; i < g_n_known; i++) {
        if (!(s_known[i] & KNEW_UNREAD)) continue;
        for (j = 0; j < index->count; j++) {
            const uint8_t *row = index->table + 32 * j;
            const char *path = index->pool + om_be32(row + 0x14);
            if ((om_crc32(0, path, (uint32_t)strlen(path)) & ~KNEW_BITS) != (s_known[i] & ~KNEW_BITS)) continue;
            if (s_known[i] & (KNEW_KEY | KNEW_SET | KNEW_DISCS) & ~row_facts(row)) return path;
        }
    }
    return NULL;
}

/* a titled game the new index does not have */
int lu_a_title_is_gone(const om_libidx *index)
{
    uint32_t at = 0, j;
    while (at < g_titles_used) {
        const char *kept = (const char *)STAGE + TITLES_OFF + at, *title = kept + 4 + strlen(kept + 4) + 1;
        for (j = 0; j < index->count && strcmp(index->pool + om_be32(index->table + 32 * j + 0x14), kept + 4); j++) ;
        if (j == index->count) return 1;
        at += (uint32_t)(title + strlen(title) + 1 - kept + 3) & ~3u;
    }
    return 0;
}
