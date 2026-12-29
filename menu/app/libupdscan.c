/* menu/app/libupdscan.c -- the card scan (scan.h), of all or, in an update, of what is new or changed. BSD-3-Clause. */
#include <string.h>
#include "libupdparts.h"
#include "satfs.h"

typedef struct {
    const om_scan_fs *card;
    const om_listing *root;         /* lu_scan's */
    uint32_t n_products;
} scan_filter;

static int list_added(changed_row *change, om_listing *out)
{
    const char *added = change->added;
    uint32_t i;
    om_listing_reset(out);
    for (i = 0; i < change->n_added; i++, added += strlen(added) + 1) om_listing_add(out, added + 1, added[0] == 'd');
    if (change->has_box) om_listing_add(out, "BOX.TGA", 0);
    return 0;
}

static const char *way_down(const char *folder, const char *row)
{   /* what row's path has after folder's ("": the root); NULL: it is not inside */
    size_t len = strlen(folder);
    if (!len) return row;
    return !strncmp(row, folder, len) && row[len] == '/' ? row + len + 1 : NULL;
}

static void list_way_to(const char *rest, om_listing *out)
{   /* the first folder of rest, once */
    const char *slash = strchr(rest, '/');
    size_t len = slash ? (size_t)(slash - rest) : strlen(rest);
    char name[256];
    uint32_t i;
    if (len > 255) return;
    memcpy(name, rest, len);
    name[len] = 0;
    for (i = 0; i < out->n && strcmp(out->buf + out->off[i], name); i++) ;
    if (i == out->n) om_listing_add(out, name, 1);
}

static int is_inside_changed(const char *path)
{
    uint32_t i;
    for (i = 0; i < g_n_changed; i++) if (lu_is_under(path, g_changed[i])) return 1;
    return 0;
}

static int leads_to_changed(const char *path)
{
    uint32_t i;
    for (i = 0; i < g_n_changed; i++) if (way_down(path, g_changed[i])) return 1;
    return 0;
}

static int filtered_list(void *ctx, const char *path, om_listing *out)
{   /* a changed row: whole the first time, then its new names; a folder above one: only the way to it */
    scan_filter *filter = (scan_filter *)ctx;
    uint32_t i;
    if (!filter->root) return filter->card->list(filter->card->ctx, path, out);
    for (i = 0; i < g_n_changed; i++)
        if (!strcmp(g_changed[i], path) && !g_changes[i].full && g_changes[i].lists++)
            return list_added(&g_changes[i], out);
    if (is_inside_changed(path) || (*path && !leads_to_changed(path)))
        return filter->card->list(filter->card->ctx, path, out);
    if (*path) om_listing_reset(out); else memcpy(out, filter->root, sizeof *out);
    for (i = 0; i < g_n_changed; i++) {
        const char *rest = way_down(path, g_changed[i]);
        if (rest) list_way_to(rest, out);
    }
    return 0;
}

static int sysid_noted(void *ctx, const char *path, om_sysid *out)
{   /* the product number kept for the disc sets */
    scan_filter *filter = (scan_filter *)ctx;
    int rc = filter->card->sysid(filter->card->ctx, path, out);
    if (rc) lu_note_unread(path);
    else if (filter->n_products < PRODUCTS_MAX) {
        product_rec *noted = (product_rec *)(void *)STAGE + filter->n_products++;
        noted->crc = om_crc32(0, path, (uint32_t)strlen(path));
        memcpy(noted->product, out->product, 11);
        noted->product[11] = 0;
    }
    return rc;
}

static int cue_files_passed(void *ctx, const char *path, char *out, uint32_t cap)
{
    const om_scan_fs *card = ((const scan_filter *)ctx)->card;
    return card->cue_files ? card->cue_files(card->ctx, path, out, cap) : 0;
}

static void progress_passed(void *ctx, uint32_t dirs, uint32_t images)
{
    const om_scan_fs *card = ((const scan_filter *)ctx)->card;
    if (card->progress) card->progress(card->ctx, dirs, images);
}

int lu_scan(const lu_run *run, const om_listing *root, uint8_t *out, uint32_t cap, om_libidx *scanned,
            uint32_t *n_products)
{
    om_card *card = run->card;
    scan_filter filter = { .card = om_satfs(), .root = root };
    const om_scan_fs through = { &filter, filtered_list, sysid_noted, progress_passed, cue_files_passed };
    uint32_t len;
    int rc = om_scan(&through, card->db_rc ? NULL : &card->db, run->bufs->work, 0, out, cap, &len, &card->scan);
    if (rc || (rc = om_libidx_open(scanned, out, len)) != OM_OK) return rc;
    lu_read_useredit();
    lu_apply_matches(scanned);
    *n_products = filter.n_products;
    return OM_OK;
}
