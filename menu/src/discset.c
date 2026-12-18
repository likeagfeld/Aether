/* menu/src/discset.c -- see discset.h. BSD-3-Clause. */
#include <stddef.h>
#include <string.h>
#include "discset.h"

static uint16_t flags_of(const om_libidx *l, uint32_t i) { return om_be16(l->table + 32 * i + 0x1A); }
static uint8_t disc_of(const om_libidx *l, uint32_t i) { return l->table[32 * i + 0x10]; }
static const char *path_of(const om_libidx *l, uint32_t i) { return l->pool + om_be32(l->table + 32 * i + 0x14); }

/* pick[d] for d = 1..9: idx for its own number, else the set's primary of d; OM_DISCS_NONE where none */
#define OM_DISCS_NONE 0xFFFFFFFFu
static uint32_t picks(const om_libidx *l, uint32_t idx, uint32_t pick[OM_HO_DISCS_MAX + 1])
{
    uint16_t set = OM_LIB_SET(flags_of(l, idx));
    uint32_t i, d, n = 0;
    for (d = 0; d <= OM_HO_DISCS_MAX; d++) pick[d] = OM_DISCS_NONE;
    if (!set) return 0;
    for (i = 0; i < l->count; i++) {
        uint16_t f = flags_of(l, i);
        d = disc_of(l, i);
        if (OM_LIB_SET(f) != set || !d || d > OM_HO_DISCS_MAX || (f & OM_LIB_ALT) || pick[d] != OM_DISCS_NONE) continue;
        pick[d] = i;
    }
    d = disc_of(l, idx);
    if (d && d <= OM_HO_DISCS_MAX) pick[d] = idx;
    for (d = 1; d <= OM_HO_DISCS_MAX; d++) n += pick[d] != OM_DISCS_NONE;
    return n;
}

uint32_t om_discset_lead(const om_libidx *l, uint32_t idx)
{
    uint32_t pick[OM_HO_DISCS_MAX + 1], d;
    if (idx >= l->count || picks(l, idx, pick) < 2) return idx;
    for (d = 1; d <= OM_HO_DISCS_MAX; d++)
        if (pick[d] != OM_DISCS_NONE) return pick[d];
    return idx;
}

uint32_t om_discset_fill(om_handoff *h, const om_libidx *l, uint32_t idx)
{
    uint32_t pick[OM_HO_DISCS_MAX + 1], d, n, k = 0, cur = 0, pre = 0, o = 0, len;
    const char *q0 = 0, *p;
    if (idx >= l->count || (n = picks(l, idx, pick)) < 2) return 0;
    for (d = 1; d <= OM_HO_DISCS_MAX; d++) {               /* the longest common folder prefix ("a/b/"), byte-wise */
        uint32_t m, s;
        if (pick[d] == OM_DISCS_NONE) continue;
        p = path_of(l, pick[d]);
        if (!q0) {
            q0 = p;
            pre = strrchr(p, '/') ? (uint32_t)(strrchr(p, '/') - p) + 1 : 0;
            continue;
        }
        for (m = 0, s = 0; m < pre && p[m] == q0[m]; m++)
            if (p[m] == '/') s = m + 1;
        pre = s;
    }
    if (pre > 255) return 0;                               /* dir: "/" + the prefix without its '/' */
    for (d = 1; d <= OM_HO_DISCS_MAX; d++) {               /* the pool, straight into the (zeroed) block */
        if (pick[d] == OM_DISCS_NONE) continue;
        p = path_of(l, pick[d]) + pre;
        len = (uint32_t)strlen(p);
        if (!len || len > 255 || o + len + 1 > OM_HO_DISC_POOL) {
            memset(h->discs, 0, o);                        /* does not fit: the block stays one disc */
            return 0;
        }
        memcpy(h->discs + o, p, len + 1);
        o += len + 1;
        if (pick[d] == idx) cur = k + 1;
        k++;
    }
    p = path_of(l, idx);
    if (!cur || strlen(p + pre) > 255) {                   /* idx not among the picks (a corrupt disc byte): one disc */
        memset(h->discs, 0, o);
        return 0;
    }
    memset(h->dir, 0, sizeof h->dir);
    h->dir[0] = '/';
    memcpy(h->dir + 1, p, pre ? pre - 1 : 0);
    memset(h->image, 0, sizeof h->image);
    strcpy(h->image, p + pre);
    h->ndisc = (uint8_t)n;
    h->cur = (uint8_t)cur;
    h->crc = om_crc32(0, h, (uint32_t)offsetof(om_handoff, crc));
    return n;
}

/* --- 2026-11-27: the list's one row a set (discset.h) ---------------------------------------------------------- */
uint32_t om_ds_get(const uint8_t *m, uint32_t i) { return (uint32_t)(m[i >> 2] >> ((i & 3u) * 2u)) & 3u; }
void om_ds_put(uint8_t *m, uint32_t i, uint32_t v)
{
    m[i >> 2] = (uint8_t)((m[i >> 2] & ~(3u << ((i & 3u) * 2u))) | (v << ((i & 3u) * 2u)));
}

uint16_t om_discset_id(const om_libidx *l, uint32_t idx) { return idx < l->count ? OM_LIB_SET(flags_of(l, idx)) : 0; }

/* each disc number's primary in set (OM_DISCS_NONE where none): the distinct count; *row the lowest's */
static uint32_t prims(const om_libidx *l, uint16_t set, uint32_t pick[OM_HO_DISCS_MAX + 1], uint32_t *row)
{
    uint32_t i, d, n = 0;
    for (d = 0; d <= OM_HO_DISCS_MAX; d++) pick[d] = OM_DISCS_NONE;
    for (i = 0; i < l->count; i++) {
        uint16_t f = flags_of(l, i);
        d = disc_of(l, i);
        if (OM_LIB_SET(f) != set || !d || d > OM_HO_DISCS_MAX || (f & OM_LIB_ALT) || pick[d] != OM_DISCS_NONE) continue;
        pick[d] = i;
        n++;
    }
    *row = OM_DISCS_NONE;
    for (d = 1; d <= OM_HO_DISCS_MAX && *row == OM_DISCS_NONE; d++) *row = pick[d];
    return n;
}

static int listed(const om_libidx *l, uint32_t i)
{
    uint32_t d = disc_of(l, i);
    return d && d <= OM_HO_DISCS_MAX;
}

void om_discset_mark(const om_libidx *l, uint8_t *mark)
{
    uint32_t pick[OM_HO_DISCS_MAX + 1], i, j, row, n;
    memset(mark, 0, (l->count + 3u) / 4u);
    for (i = 0; i < l->count; i++) {                       /* each set once, from its first entry */
        uint16_t set = OM_LIB_SET(flags_of(l, i));
        if (!set || om_ds_get(mark, i)) continue;
        n = prims(l, set, pick, &row);
        for (j = i; j < l->count; j++)
            if (OM_LIB_SET(flags_of(l, j)) == set)        /* 3: seen, no row (cleared below) */
                om_ds_put(mark, j, n < 2 || !listed(l, j) ? 3u : j == row ? OM_DS_ROW : OM_DS_HIDE);
    }
    for (i = 0; i < l->count; i++)
        if (om_ds_get(mark, i) == 3u) om_ds_put(mark, i, OM_DS_NONE);
}

uint32_t om_discset_row(const om_libidx *l, uint32_t idx)
{
    uint32_t pick[OM_HO_DISCS_MAX + 1], row;
    uint16_t set = om_discset_id(l, idx);
    if (!set || !listed(l, idx) || prims(l, set, pick, &row) < 2) return idx;
    return row;
}

uint32_t om_discset_opts(const om_libidx *l, uint32_t idx, uint16_t *opt, uint32_t cap, uint32_t *ndisc)
{
    uint32_t pick[OM_HO_DISCS_MAX + 1], row, i, d, n, k = 0;
    uint16_t set = om_discset_id(l, idx);
    if (ndisc) *ndisc = 0;
    if (!set || !listed(l, idx) || (n = prims(l, set, pick, &row)) < 2) return 0;
    if (ndisc) *ndisc = n;
    for (d = 1; d <= OM_HO_DISCS_MAX; d++) {
        if (pick[d] != OM_DISCS_NONE && k < cap) opt[k++] = (uint16_t)pick[d];
        for (i = 0; i < l->count && k < cap; i++)
            if (i != pick[d] && disc_of(l, i) == d && OM_LIB_SET(flags_of(l, i)) == set) opt[k++] = (uint16_t)i;
    }
    return k;
}

uint32_t om_discset_games(const om_libidx *l)
{
    uint32_t i, n = 0;
    for (i = 0; i < l->count; i++)
        if (!OM_LIB_SET(flags_of(l, i)) || om_discset_row(l, i) == i) n++;
    return n;
}

static __attribute__((noinline)) int lc(const char *s, uint32_t k, uint32_t n) { return k < n ? s[k] | 32 : 0; }
static int alnum(int c) { return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'z'); }

uint32_t om_discset_cut(const char *s, uint32_t n)
{   /* discsets.py _token: a word not inside a word, spaces, 1-2 digits or 1-4 of I V X, no letter or digit after */
    uint32_t i, j, q, e;
    for (i = 0; i < n; i++) {
        if (i && alnum(lc(s, i - 1, n))) continue;
        if (lc(s, i, n) == 'c' && lc(s, i + 1, n) == 'd') j = i + 2;
        else if (lc(s, i, n) == 'd' && lc(s, i + 1, n) == 'i' && lc(s, i + 2, n) == 's' &&
                 (lc(s, i + 3, n) == 'c' || lc(s, i + 3, n) == 'k')) j = i + 4;
        else continue;
        while (lc(s, j, n) == ' ') j++;
        for (q = j; lc(s, q, n) >= '0' && lc(s, q, n) <= '9'; q++) ;
        if (q == j || q - j > 2)
            for (q = j; lc(s, q, n) == 'i' || lc(s, q, n) == 'v' || lc(s, q, n) == 'x'; q++) ;
        if (q == j || q - j > 4 || alnum(lc(s, q, n))) continue;
        for (e = i; e && (s[e - 1] == ' ' || s[e - 1] == '(' || s[e - 1] == '[' || s[e - 1] == '-' ||
                          s[e - 1] == '_' || s[e - 1] == ','); e--) ;
        return e ? e : n;
    }
    return n;
}
