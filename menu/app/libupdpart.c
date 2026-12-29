/* menu/app/libupdpart.c -- the update that scans only the new names of the card's root and the changed folders; the
 * rest of the index is kept as it is. BSD-3-Clause. */
#include <string.h>
#include "libupdparts.h"
#include "msort.h"
#include "satfs.h"
#include "satiator.h"
#include "sd.h"
#include "yield.h"

/* the names in the card's root, in STAGE until the scan writes there */
typedef struct {
    const char **names;
    uint16_t *order, *sort_tmp;                     /* by name */
    uint8_t *known;                                 /* the stale index has something of this name */
    uint32_t n, max;
} root_names;

typedef struct {
    const lu_run *run;
    int root_changed;
    uint32_t next_name;                             /* where the next pass goes on (by order); 0: this one does all */
    uint32_t len;                                   /* the index in bufs->lib */
    int changed;
} update;

static uint32_t s_stat_answer[76];                  /* 4-aligned: s_stat's answer */

static int is_folder(const char *root_name)
{
    s_stat_t *answer = (s_stat_t *)s_stat_answer;
    char path[260];
    path[0] = '/';
    strncpy(path + 1, root_name, 258);
    path[259] = 0;
    om_yield();
    return s_stat(om_sd_path(path), answer, (int)sizeof s_stat_answer - 4) >= 0 && (answer->attrib & AM_DIR);
}

static int by_name(const void *ctx, uint16_t a, uint16_t b)
{
    const char *const *names = (const char *const *)ctx;
    return strcmp(names[a], names[b]);
}

static uint32_t fingerprint_of(const root_names *root)
{
    uint32_t crc = 0, i;
    for (i = 0; i < root->n; i++) {
        const char *name = root->names[root->order[i]];
        if (i) crc = om_crc32(crc, "\n", 1);
        crc = om_crc32(crc, name, (uint32_t)strlen(name));
    }
    return crc;
}

static int read_root_names(const lu_run *run, root_names *root)
{   /* as om_satfs_root_fp left them in the work area, an empty name last; 0: that listing is not there any more */
    om_fpacc listing;
    uint32_t pos = 0, i;
    root->max = (uint32_t)((NEW_INDEX_END - NEW_INDEX_OFF) / (sizeof(char *) + 5u));
    root->names = (const char **)(void *)(STAGE + NEW_INDEX_OFF);
    root->order = (uint16_t *)(void *)(root->names + root->max);
    root->sort_tmp = root->order + root->max;
    root->known = (uint8_t *)(root->sort_tmp + root->max);
    root->n = 0;
    om_fpacc_init(&listing, run->bufs->work, (uint32_t)sizeof *run->bufs->work);
    while (pos < listing.cap && listing.buf[pos]) {
        if (root->n >= listing.max || root->n >= root->max || listing.off[root->n] != pos) return 0;
        root->names[root->n++] = listing.buf + pos;
        pos += (uint32_t)strlen(listing.buf + pos) + 1;
    }
    for (i = 0; i < root->n; i++) root->order[i] = (uint16_t)i;
    om_msort(root->order, root->n, root->sort_tmp, by_name, root->names);
    memset(root->known, 0, root->n);
    return fingerprint_of(root) == run->card->card_fp;
}

static int find_root_name(const root_names *root, const char *path)
{   /* the first name of path; -1: not in the root */
    const char *slash = strchr(path, '/');
    size_t len = slash ? (size_t)(slash - path) : strlen(path);
    uint32_t lo = 0, hi = root->n;
    while (lo < hi) {
        uint32_t mid = (lo + hi) / 2;
        const char *name = root->names[root->order[mid]];
        int d = strncmp(name, path, len);
        if (!d && name[len]) d = 1;
        if (!d) return root->order[mid];
        if (d < 0) lo = mid + 1; else hi = mid;
    }
    return -1;
}

static int has_root_box(const root_names *root)
{
    uint32_t i;
    for (i = 0; i < root->n; i++) if (!strcmp(root->names[i], "BOX.TGA")) return 1;
    return 0;
}

static void keep_what_is_there(const om_libidx *old, root_names *root, uint8_t *keep)
{
    uint32_t i;
    for (i = 0; i < old->count + old->nfolders; i++) {
        int at;
        if (i == old->count) continue;              /* the root folder is always kept */
        at = find_root_name(root, lu_nth_path(old, i));
        keep[i] = at >= 0;
        if (at >= 0) root->known[at] = 1;
        else if (i < old->count) om_lu_last.removed++;
    }
}

static int add_new_names(update *up, const root_names *root, uint32_t from, om_listing *new_names)
{   /* 0: one is too long for a listing */
    uint32_t i;
    for (i = from; i < root->n; i++) {
        const char *name = root->names[root->order[i]];
        if (root->known[root->order[i]]) continue;
        if (new_names->n >= OM_SCAN_MAXNAMES || new_names->used + strlen(name) + 1 > OM_SCAN_NAMEBUF) {
            up->next_name = i;
            return 1;
        }
        if (om_listing_add(new_names, name, is_folder(name)) != 0 || new_names->overflow) return 0;
        om_lu_last.added++;
    }
    return 1;
}

static void drop_changed(const om_libidx *old, uint8_t *keep)
{
    uint32_t i;
    for (i = 0; i < old->count + old->nfolders; i++)
        if (i != old->count && lu_is_dropped(lu_nth_path(old, i))) keep[i] = 0;
}

static int scan_new(const lu_run *run, const om_listing *new_names, om_libidx *scanned, uint32_t *n_products)
{   /* into STAGE, or into the room lib has after the index when that is larger */
    uint8_t *lib = run->bufs->lib, *out = STAGE + NEW_INDEX_OFF;
    uint32_t cap = NEW_INDEX_END - NEW_INDEX_OFF, used = (run->card->lib.file_len + 7u) & ~7u;
    if (used < run->bufs->lib_cap && run->bufs->lib_cap - used > cap) {
        out = lib + used;
        cap = run->bufs->lib_cap - used;
    }
    run->status(run->status_ctx, "LIBRARY.IDX: scanning the new games");
    return lu_scan(run, new_names, out, cap, scanned, n_products);
}

static int given_up(const update *up, int rc)
{   /* an index that fits the card's root is shown as it is */
    if (!up->root_changed) return OM_OK;
    return rc == OM_E_FULL ? SCAN_WHOLE_CARD : rc;
}

static int update_pass(update *up)
{   /* as many of the new root names as one listing holds, the first pass the changed rows too */
    const lu_run *run = up->run;
    const om_libidx *old = &run->card->lib;
    uint8_t *keep = STAGE + KEEP_OFF;
    om_listing *new_names = (om_listing *)(void *)(STAGE + NEW_NAMES_OFF);
    uint32_t from = up->next_name, n_products = 0;
    int root_box = -1, rc, same = 0, scans;
    om_libidx scanned;
    up->next_name = 0;
    if (old->count + old->nfolders > KEEP_MAX) return given_up(up, OM_E_FULL);
    om_listing_reset(new_names);
    memset(keep, 1, old->count + old->nfolders);
    if (up->root_changed) {
        root_names root;
        if (!read_root_names(run, &root)) return SCAN_WHOLE_CARD;
        root_box = has_root_box(&root);
        keep_what_is_there(old, &root, keep);
        if (!add_new_names(up, &root, from, new_names)) return SCAN_WHOLE_CARD;
    }
    if (from) g_n_changed = g_n_gone = 0;
    else lu_check_rows(run, keep);
    if (!up->root_changed && !g_n_changed && !g_n_gone) return OM_OK;
    drop_changed(old, keep);
    scans = new_names->n || g_n_changed;
    if (scans) {
        if ((rc = scan_new(run, new_names, &scanned, &n_products)) != OM_OK) return given_up(up, rc);
        om_lu_last.scanned += scanned.count;
    }
    lu_read_useredit();
    run->status(run->status_ctx, "LIBRARY.IDX: updating");
    rc = lu_merge(run, old, keep, scans ? &scanned : NULL, n_products, root_box, &up->len, &same);
    if (rc) return given_up(up, rc);
    if (!same) up->changed = 1;
    return OM_OK;
}

int lu_update_index(const lu_run *run, int root_changed)
{
    om_card *card = run->card;
    update up = { .run = run, .root_changed = root_changed };
    uint32_t list_errors = 0, fp;
    int rc;
    for (;;) {
        memset(&card->scan, 0, sizeof card->scan);
        if ((rc = update_pass(&up)) != OM_OK) return rc;
        list_errors += card->scan.list_errors;
        if (!up.next_name) break;
        if ((rc = om_satfs_root_fp(run->bufs->work, &fp)) < 0) return rc;   /* the scan wrote over the root's names */
    }
    card->scan.list_errors = list_errors;
    if (!up.changed) return OM_OK;                  /* the same index after all */
    om_lu_last.incremental = 1;
    om_lu_last.kept = card->lib.count - om_lu_last.scanned;
    card->lib_source = OM_LIB_UPDATED;
    lu_save_index(run, up.len);
    return OM_OK;
}
