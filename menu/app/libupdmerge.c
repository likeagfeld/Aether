/* menu/app/libupdmerge.c -- the scan's games, the kept rows and the player's sets as one index (libfix.h).
 * BSD-3-Clause. */
#include <string.h>
#include "libupdparts.h"
#include "satfs.h"

#define ARENA_MIN 8192u                     /* below it no merge fits */

typedef char product_text[12];

/* what om_lf_merge needs of each entry, in the work area after the merged index */
typedef struct {
    const char **scanned_products, **titles;    /* the scan's entries' */
    const char **kept_products;                 /* the old index's: NULL: not read */
    product_text *kept_text;
    uint8_t *kept_discs;                        /* disc n and m */
    uint32_t used;                              /* the work area's bytes */
} merge_lists;

static uint32_t round_up_8(uint32_t n) { return (n + 7u) & ~7u; }   /* 8: the host's pointers too */

static void *take(const lu_run *run, merge_lists *lists, uint32_t size)
{
    void *room = (uint8_t *)run->bufs->work + lists->used;
    lists->used += round_up_8(size + 8);
    return room;
}

static uint32_t merged_cap(const lu_run *run, const om_libidx *old, const om_libidx *scanned)
{   /* the merged index can be no bigger */
    uint32_t n = 0, rows = 1, strings = old ? 0 : lu_titles_size();
    if (old) { n += old->count; rows += old->nfolders; strings += old->pool_size; }
    if (scanned) { n += scanned->count; rows += scanned->nfolders; strings += scanned->pool_size; }
    n = 64 + 32 * n + 8 * rows + strings + 8;
    return n > run->bufs->lib_cap - 4 ? run->bufs->lib_cap - 4 : n;
}

static const char *product_of(const char *path, uint32_t n_products)
{
    const product_rec *noted = (const product_rec *)(const void *)STAGE;
    uint32_t crc = om_crc32(0, path, (uint32_t)strlen(path)), i;
    for (i = 0; i < n_products; i++) if (noted[i].crc == crc) return noted[i].product;
    return "";
}

static uint32_t sets_of(uint32_t discs) { return discs >= 2 && discs <= 9 ? 1u << discs : 0; }

/* The disc sets that may change, a bit for each number of discs: those of the games added and of the games gone. */
static uint32_t touched_sets(const om_libidx *old, const uint8_t *keep, const om_libidx *scanned,
                             const merge_lists *lists)
{
    uint32_t touched = 0, i;
    for (i = 0; scanned && i < scanned->count; i++)
        if (lists->scanned_products[i][0] > ' ') touched |= sets_of(lu_discs(scanned, i));
    for (i = 0; old && i < old->count; i++) if (!keep[i]) touched |= sets_of(lu_discs(old, i));
    return touched;
}

static void read_kept_products(const om_libidx *old, const uint8_t *keep, uint32_t touched, merge_lists *lists)
{   /* the kept games of those sets, and the player's: their IP.BIN again */
    uint32_t i;
    for (i = 0; i < old->count; i++) {
        const char *path = lu_path(old, i);
        om_sysid id;
        lists->kept_products[i] = NULL;
        if (!keep[i] || !((touched >> lu_discs(old, i)) & 1u || lu_user_placed(path))) continue;
        if (om_satfs()->sysid(om_satfs()->ctx, path, &id) == 0) {
            memcpy(lists->kept_text[i], id.product, 11);
            lists->kept_text[i][11] = 0;
            lists->kept_discs[2 * i] = id.disc;
            lists->kept_discs[2 * i + 1] = id.disc_total;
        } else {
            lists->kept_text[i][0] = 0;
            lists->kept_discs[2 * i] = lists->kept_discs[2 * i + 1] = 1;   /* as the scan has an unreadable image */
        }
        lists->kept_products[i] = lists->kept_text[i];
        om_lu_last.reread++;
    }
}

static const char *title_before(const om_libidx *old, const uint8_t *keep, const char *path)
{   /* an image scanned again (its folder changed) keeps its title */
    uint32_t i;
    if (!old) return lu_kept_title(path);
    for (i = 0; i < old->count; i++)
        if (!keep[i] && (lu_flags(old, i) & OM_LIB_TITLE) && !strcmp(lu_path(old, i), path)) return lu_title(old, i);
    return NULL;
}

int lu_merge(const lu_run *run, const om_libidx *old, const uint8_t *keep, const om_libidx *scanned,
             uint32_t n_products, int root_box, uint32_t *len, int *same)
{
    uint8_t *merged = (uint8_t *)run->bufs->work, *lib = run->bufs->lib;
    uint32_t n_old = old ? old->count : 0, n_scanned = scanned ? scanned->count : 0, i;
    uint32_t cap = merged_cap(run, old, scanned);
    merge_lists lists = { .used = round_up_8(cap) };
    om_lf_in in = { .old = old, .keep = keep, .nw = scanned, .user = g_user, .nuser = g_n_user, .root_box = root_box,
                    .fp = run->card->card_fp };
    int rc;
    in.nprod = lists.scanned_products = take(run, &lists, (uint32_t)sizeof(char *) * n_scanned);
    lists.kept_products = take(run, &lists, (uint32_t)sizeof(char *) * n_old);
    in.kdisc = lists.kept_discs = take(run, &lists, 2 * n_old);
    lists.kept_text = take(run, &lists, (uint32_t)sizeof(product_text) * n_old);
    if (lists.used + ARENA_MIN > sizeof *run->bufs->work) return OM_E_FULL;
    for (i = 0; i < n_scanned; i++) lists.scanned_products[i] = product_of(lu_path(scanned, i), n_products);
    if (n_old) {
        read_kept_products(old, keep, touched_sets(old, keep, scanned, &lists), &lists);
        in.kprod = lists.kept_products;
    }
    in.ntitle = lists.titles = take(run, &lists, (uint32_t)sizeof(char *) * n_scanned);
    for (i = 0; i < n_scanned; i++) lists.titles[i] = title_before(old, keep, lu_path(scanned, i));
    rc = om_lf_merge(&in, merged, cap, len, merged + lists.used, (uint32_t)sizeof *run->bufs->work - lists.used);
    if (rc != OM_OK) return rc;
    *same = old && *len == lu_file_len(lib) && !memcmp(merged, lib, *len);
    if (*same) return OM_OK;                /* lib and card->lib as they were */
    memcpy(lib, merged, *len);
    return om_libidx_open(&run->card->lib, lib, *len);
}
