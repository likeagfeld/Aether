/* menu/src/libsort.h -- sorting (A-Z, genre, region, year) and combinable genre/region filters over LIBRARY.IDX
 * entries, keyed once per card load. BSD-3-Clause. */
#ifndef OM_LIBSORT_H
#define OM_LIBSORT_H
#include <stdint.h>
#include "gamesdb.h"
#include "libidx.h"
#include "discset.h"
#define OM_SORT_MAX   2048u          /* = OM_MAX_ENTRIES (tree.h) */
#define OM_FILTER_ANY 0xFFFFu
typedef struct { const char *title; uint16_t year; uint8_t genre, region; } om_sortkey;
#ifdef __sh__
_Static_assert(sizeof(om_sortkey) == 8, "2,048 of these: one more field takes 8 KB of the Saturn's work RAM");
#endif
typedef struct {
    om_sortkey key[OM_SORT_MAX];
    uint8_t set[OM_SORT_MAX / 4];
    uint8_t span[OM_SORT_MAX / 8];
    uint8_t genre_rank[256], genre_by_rank[256];
    uint16_t ngenre;
    uint32_t n;
} om_sortctx;
void om_sortctx_build(om_sortctx *c, const om_libidx *l, const om_gamesdb *db);
void om_sort_entries(const om_sortctx *c, uint8_t mode, uint16_t *idx, uint32_t n, uint16_t *tmp);
int om_sort_cmp(const om_sortctx *c, uint8_t mode, uint16_t a, uint16_t b);
int om_entry_passes(const om_sortctx *c, uint16_t e, uint16_t genre, uint8_t region_mask);
int om_title_cmp(const char *a, const char *b);
/* names compared as the list sorts them (case-insensitive, then bytes), na / nb bytes each */
int om_name_cmp(const char *a, uint32_t na, const char *b, uint32_t nb);
/* key e's name length (its title: a span ends at its '/', a set row's may be cut) */
uint32_t om_sortkey_len(const om_sortctx *c, uint16_t e);
uint32_t om_sort_set(const om_sortctx *c, uint16_t e);   /* OM_DS_* (NONE past the keys) */
static inline int om_sort_hidden(const om_sortctx *c, uint16_t e) { return om_sort_set(c, e) == OM_DS_HIDE; }
static inline int om_sort_set_row(const om_sortctx *c, uint16_t e) { return (int)(om_sort_set(c, e) & 1u); }   /* ROW, FOLD */
int om_sort_is_folder(const om_sortctx *c, uint16_t e);
/* key e's name, NUL-terminated, into out: the list row's text (bytes over 0x7F as '?', controls as ' ', as title.c) */
void om_sortkey_name(const om_sortctx *c, uint16_t e, char *out, uint32_t cap);
/* The sort groups by it and uiline.c om_primary_area draws its flag. g may be NULL (no GAMES.DB record). */
uint8_t om_region_bits(const om_lib_entry *e, const om_game *g);
uint8_t om_region_primary(uint8_t bits);
/* The year a GAMES.DB record sorts and shows by: date / 10000 (YYYYMMDD); 0 when unknown. */
uint16_t om_game_year(const om_game *g);
uint8_t om_title_letter(const char *title);
#endif
