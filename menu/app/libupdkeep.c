/* menu/app/libupdkeep.c -- what a whole scan cannot find again, kept from the stale index before the scan
 * writes over it: the titles, and which facts it had of each game. BSD-3-Clause. */
#include <string.h>
#include "libupdparts.h"

#define KNEW_OFF   KEEP_OFF                 /* a word for each game: its path's CRC, the low bits KNEW_* */
#define TITLES_OFF (KNEW_OFF + 4u * OM_SCAN_MAXENT)   /* to STRINGS_OFF; each a CRC, the path, the title, to 4 bytes */

#define KNEW_KEY    1u                      /* its GAMES.DB key */
#define KNEW_SET    2u                      /* its disc set */
#define KNEW_DISCS  4u                      /* its discs' number */
#define KNEW_UNREAD 8u                      /* it did not read in this scan */
#define KNEW_BITS   15u
#define s_known ((uint32_t *)(void *)(STAGE + KNEW_OFF))

static uint32_t s_n_known, s_titles_used;

typedef struct { uint32_t at, crc; const char *path, *title; } kept_title;

void lu_forget_index(void) { s_n_known = s_titles_used = 0; }

uint32_t lu_titles_size(void) { return s_titles_used; }

static uint32_t path_crc(const char *path) { return om_crc32(0, path, (uint32_t)strlen(path)); }

static uint32_t facts_of(const om_libidx *index, uint32_t i)
{
    static const uint8_t no_key[16];
    uint32_t facts = 0;
    if (memcmp(lu_entry(index, i), no_key, 16)) facts |= KNEW_KEY;
    if (lu_flags(index, i) >> 4) facts |= KNEW_SET;
    if (lu_discs(index, i) > 1) facts |= KNEW_DISCS;
    return facts;
}

static int keep_title(const char *path, uint32_t crc, const char *title)
{
    uint32_t path_len = (uint32_t)strlen(path) + 1, title_len = (uint32_t)strlen(title) + 1;
    uint8_t *kept = STAGE + TITLES_OFF + s_titles_used;
    if (s_titles_used + 4 + path_len + title_len + 3 > STRINGS_OFF - TITLES_OFF) return 0;
    memcpy(kept, &crc, 4);
    memcpy(kept + 4, path, path_len);
    memcpy(kept + 4 + path_len, title, title_len);
    s_titles_used += (4 + path_len + title_len + 3) & ~3u;
    return 1;
}

static int next_title(kept_title *kept)
{   /* kept->at: 0 for the first; 0 returned: no more */
    const char *start = (const char *)STAGE + TITLES_OFF + kept->at;
    if (kept->at >= s_titles_used) return 0;
    memcpy(&kept->crc, start, 4);
    kept->path = start + 4;
    kept->title = kept->path + strlen(kept->path) + 1;
    kept->at += (uint32_t)(kept->title + strlen(kept->title) + 1 - start + 3) & ~3u;
    return 1;
}

int lu_remember_index(const om_libidx *index)
{
    uint32_t i;
    int all = index->count <= OM_SCAN_MAXENT;
    for (i = 0; i < index->count && i < OM_SCAN_MAXENT; i++) {
        uint32_t crc = path_crc(lu_path(index, i));
        s_known[s_n_known++] = (crc & ~KNEW_BITS) | facts_of(index, i);
        if ((lu_flags(index, i) & OM_LIB_TITLE) && !keep_title(lu_path(index, i), crc, lu_title(index, i))) all = 0;
    }
    return all;
}

void lu_note_unread(const char *path)
{
    uint32_t i, crc;
    if (!s_n_known) return;
    crc = path_crc(path) & ~KNEW_BITS;
    for (i = 0; i < s_n_known; i++) if ((s_known[i] & ~KNEW_BITS) == crc) s_known[i] |= KNEW_UNREAD;
}

const char *lu_kept_title(const char *path)
{
    kept_title kept = { 0 };
    uint32_t crc;
    if (!s_titles_used) return NULL;
    crc = path_crc(path);
    while (next_title(&kept)) if (kept.crc == crc && !strcmp(kept.path, path)) return kept.title;
    return NULL;
}

const char *lu_game_that_lost(const om_libidx *index)
{
    uint32_t known, i;
    for (known = 0; known < s_n_known; known++) {
        if (!(s_known[known] & KNEW_UNREAD)) continue;
        for (i = 0; i < index->count; i++) {
            const char *path = lu_path(index, i);
            if ((path_crc(path) & ~KNEW_BITS) != (s_known[known] & ~KNEW_BITS)) continue;
            if (s_known[known] & (KNEW_KEY | KNEW_SET | KNEW_DISCS) & ~facts_of(index, i)) return path;
        }
    }
    return NULL;
}

int lu_a_title_is_gone(const om_libidx *index)
{
    kept_title kept = { 0 };
    uint32_t i;
    while (next_title(&kept)) {
        for (i = 0; i < index->count && strcmp(lu_path(index, i), kept.path); i++) ;
        if (i == index->count) return 1;
    }
    return 0;
}
