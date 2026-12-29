/* menu/app/libupdpart.c -- the update that scans only the new names of the card's root and the changed folders. BSD-3-Clause. */
#include <string.h>
#include "libupdparts.h"
#include "msort.h"
#include "satfs.h"
#include "satiator.h"
#include "sd.h"
#include "yield.h"

static uint32_t s_stat_answer[76];                 /* 4-aligned: s_stat's answer */

static int root_name_is_folder(const char *name)
{
    char path[260];
    int rc;
    path[0] = '/';
    strncpy(path + 1, name, 258);
    path[259] = 0;
    om_yield();
    rc = s_stat(om_sd_path(path), (s_stat_t *)s_stat_answer, (int)sizeof s_stat_answer - 4);
    return rc >= 0 && (((s_stat_t *)s_stat_answer)->attrib & AM_DIR);
}

typedef struct { const char *const *names; } name_table;

static int by_name(const void *ctx, uint16_t a, uint16_t b)
{
    const name_table *table = (const name_table *)ctx;
    return strcmp(table->names[a], table->names[b]);
}

/* the card root's names, as om_satfs_root_fp left them in the work area (om_fpacc; it ends them with an empty name),
 * sorted into idx; -1 when they are not the listing whose fingerprint is the card's */
static int32_t read_root_names(const om_card *card, const om_card_bufs *bufs, const char **names, uint16_t *order,
                               uint16_t *tmp,
                          uint32_t max)
{
    om_fpacc root;
    uint32_t n = 0, pos = 0, i, crc = 0;
    name_table table;
    om_fpacc_init(&root, bufs->work, (uint32_t)sizeof *bufs->work);
    while (pos < root.cap && root.buf[pos]) {
        if (n >= root.max || n >= max || root.off[n] != pos) return -1;
        names[n++] = root.buf + pos;
        pos += (uint32_t)strlen(root.buf + pos) + 1;
    }
    table.names = names;
    for (i = 0; i < n; i++) order[i] = (uint16_t)i;
    om_msort(order, n, tmp, by_name, &table);
    for (i = 0; i < n; i++) {
        if (i) crc = om_crc32(crc, "\n", 1);
        crc = om_crc32(crc, names[order[i]], (uint32_t)strlen(names[order[i]]));
    }
    return crc == card->card_fp ? (int32_t)n : -1;
}

static int find_root_name(const char *const *names, const uint16_t *order, uint32_t n, const char *path)
{   /* the root name path starts with (its first component), by binary search over the sorted names */
    const char *slash = strchr(path, '/');
    size_t top_len = slash ? (size_t)(slash - path) : strlen(path);
    uint32_t lo = 0, hi = n;
    while (lo < hi) {
        uint32_t mid = (lo + hi) / 2;
        const char *name = names[order[mid]];
        int d = strncmp(name, path, top_len);
        if (!d) d = name[top_len] ? 1 : 0;
        if (!d) return order[mid];
        if (d < 0) lo = mid + 1; else hi = mid;
    }
    return -1;
}

/* The index brought up to date: the new root names (root_changed) and the rows whose folders changed are scanned, the
 * rest kept. *from: the next new name (in name order) for another pass if one listing cannot hold all, 0: none */
static int update_pass(om_card *card, const om_card_bufs *bufs, om_status_fn st, void *ctx, int root_changed,
                       uint32_t *from,
                       uint32_t *out_len, int *changed)
{
    const om_libidx *old = &card->lib;
    uint8_t *keep = STAGE + KEEP_OFF, *known;
    om_listing *new_names = (om_listing *)(void *)(STAGE + NEW_NAMES_OFF);
    const char **names = (const char **)(void *)(STAGE + NEW_INDEX_OFF);
    uint32_t max_names = (uint32_t)((NEW_INDEX_END - NEW_INDEX_OFF) / (sizeof(char *) + 5u)), n, i, len = 0,
        new_len = 0;
    uint32_t first = *from, old_len = lu_round_up_8(om_be32(bufs->lib + 0x38) + 4),
        new_cap = NEW_INDEX_END - NEW_INDEX_OFF;
    uint8_t *new_buf = STAGE + NEW_INDEX_OFF;        /* the new names' index */
    uint16_t *order = (uint16_t *)(void *)(names + max_names), *tmp = order + max_names;
    int32_t got;
    int root_box = -1, rc, same = 0;
    om_libidx new_index;
    scan_filter filter;
    om_scan_fs fs;
    known = (uint8_t *)(tmp + max_names);
    *from = 0;
    if (old_len < bufs->lib_cap && bufs->lib_cap - old_len > new_cap) { new_buf = bufs->lib + old_len;
                                                                      new_cap = bufs->lib_cap - old_len; }
    if (old->count + old->nfolders > KEEP_MAX) return root_changed ? SCAN_WHOLE_CARD : OM_OK;
    om_listing_reset(new_names);
    memset(keep, 1, old->count + old->nfolders);
    if (root_changed) {
        if ((got = read_root_names(card, bufs, names, order, tmp, max_names)) < 0) return SCAN_WHOLE_CARD;
        n = (uint32_t)got;
        root_box = 0;
        memset(known, 0, n);
        for (i = 0; i < old->count + old->nfolders; i++) { /* the stale index's entries and folders still on the card */
            const char *p = i < old->count ? old->pool + om_be32(old->table + 32 * i + 0x14)
                                           : old->pool + om_be32(old->fold + 8 * (i - old->count));
            int r = i == old->count ? -2 : find_root_name(names, order, n, p);   /* the root folder is always kept */
            keep[i] = r != -1;
            if (r >= 0) known[r] = 1;
            else if (r == -1 && i < old->count) om_lu_last.removed++;
        }
        for (i = 0; i < n; i++) if (!strcmp(names[i], "BOX.TGA")) root_box = 1;
        for (i = first; i < n; i++) {                         /* the names the stale index does not know: scanned */
            const char *s = names[order[i]];
            if (known[order[i]]) continue;
            if (new_names->n >= OM_SCAN_MAXNAMES || new_names->used + strlen(s) + 1 > OM_SCAN_NAMEBUF) { *from = i;
                                                                      break; }
            if (om_listing_add(new_names, s, root_name_is_folder(s)) != 0 || new_names->overflow)
                return SCAN_WHOLE_CARD;
            om_lu_last.added++;
        }
    }
    if (first) g_n_changed = g_n_gone = 0;                         /* the first pass checked them */
    else lu_check_rows(card, bufs, keep);
    /* every row listed as the index has it: nothing to do */
    if (!root_changed && !g_n_changed && !g_n_gone) return OM_OK;
    for (i = 0; i < old->count + old->nfolders; i++) {       /* rows changed or gone: scanned again, or dropped */
        const char *p = i < old->count ? old->pool + om_be32(old->table + 32 * i + 0x14)
                                       : old->pool + om_be32(old->fold + 8 * (i - old->count));
        if (i != old->count && lu_is_dropped(p)) keep[i] = 0;
    }
    memset(&filter, 0, sizeof filter);
    filter.base = om_satfs();
    filter.root = root_changed ? new_names : NULL;
    filter.on = 1;
    fs.ctx = &filter; fs.list = lu_filtered_list; fs.sysid = lu_sysid_noted; fs.progress = lu_progress_passed;
    fs.cue_files = lu_cue_files_passed;
    if (new_names->n || g_n_changed) {
        st(ctx, "LIBRARY.IDX: scanning the new games");
        rc = om_scan(&fs, card->db_rc ? NULL : &card->db, bufs->work, 0, new_buf, new_cap, &new_len, &card->scan);
        if (rc == OM_E_FULL) return root_changed ? SCAN_WHOLE_CARD : OM_OK;
        if (rc) return root_changed ? rc : OM_OK;
        if ((rc = om_libidx_open(&new_index, new_buf, new_len)) != OM_OK) return root_changed ? rc : OM_OK;
        lu_read_useredit();
        lu_apply_matches(&new_index);
        om_lu_last.scanned += new_index.count;
    }
    lu_read_useredit();
    st(ctx, "LIBRARY.IDX: updating");
    rc = lu_merge(card, bufs, old, keep, (new_names->n || g_n_changed) ? &new_index : NULL, filter.n_products, root_box,
               &len, &same);
    if (rc == OM_E_FULL) return root_changed ? SCAN_WHOLE_CARD : OM_OK;
    if (rc) return root_changed ? rc : OM_OK;
    *out_len = len;
    if (!same) *changed = 1;
    return OM_OK;
}

int lu_update_index(om_card *card, const om_card_bufs *bufs, om_status_fn st, void *ctx, int root_changed)
{
    uint32_t from = 0, len = 0, list_errors = 0, fp;
    int rc, changed = 0;
    for (;;) {
        memset(&card->scan, 0, sizeof card->scan);
        if ((rc = update_pass(card, bufs, st, ctx, root_changed, &from, &len, &changed)) != OM_OK) return rc;
        list_errors += card->scan.list_errors;
        if (!from) break;
        /* the root's names again: the scan used their room */
        if ((rc = om_satfs_root_fp(bufs->work, &fp)) < 0) return rc;
    }
    card->scan.list_errors = list_errors;
    if (!changed) return OM_OK;                              /* the same index after all: nothing written */
    om_lu_last.incremental = 1;
    om_lu_last.kept = card->lib.count - om_lu_last.scanned;
    card->lib_source = OM_LIB_UPDATED;
    lu_save_index(card, bufs, st, ctx, len);
    return OM_OK;
}
