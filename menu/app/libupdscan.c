/* menu/app/libupdscan.c -- the card as the scan sees it in an update: only what is new or changed. BSD-3-Clause. */
#include <string.h>
#include "libupdparts.h"
#include "satfs.h"

int lu_filtered_list(void *ctx, const char *path, om_listing *out)
{
    scan_filter *filter = (scan_filter *)ctx;
    uint32_t i, k;
    size_t path_len = strlen(path);
    if (!filter->on) return filter->base->list(filter->base->ctx, path, out);
    for (i = 0; i < g_n_changed && strcmp(g_changed[i], path); i++) ;
    if (i < g_n_changed) {
        const char *added = g_changes[i].added;
        if (g_changes[i].full || !g_changes[i].lists++) return filter->base->list(filter->base->ctx, path, out);
        om_listing_reset(out);
        for (k = 0; k < g_changes[i].n_added; k++, added += strlen(added) + 1)
            om_listing_add(out, added + 1, added[0] == 'd');
        if (g_changes[i].has_box) om_listing_add(out, "BOX.TGA", 0);
        return 0;
    }
    if (lu_is_under_any(path, g_changed, g_n_changed)) return filter->base->list(filter->base->ctx, path, out);
    for (i = 0; i < g_n_changed && (path_len ? strncmp(g_changed[i], path, path_len) || g_changed[i][path_len] != '/'
                                    : 0); i++) ;
    if (path_len && i == g_n_changed) return filter->base->list(filter->base->ctx, path, out);
    if (!path_len && filter->root) memcpy(out, filter->root, sizeof *out); else om_listing_reset(out);
    for (i = 0; i < g_n_changed; i++) {
        const char *rest = g_changed[i] + (path_len ? path_len + 1 : 0), *slash;
        char component[256];
        size_t component_len;
        if (path_len && (strncmp(g_changed[i], path, path_len) || g_changed[i][path_len] != '/')) continue;
        slash = strchr(rest, '/');
        component_len = slash ? (size_t)(slash - rest) : strlen(rest);
        if (component_len > 255) continue;
        memcpy(component, rest, component_len); component[component_len] = 0;
        for (k = 0; k < out->n && strcmp(out->buf + out->off[k], component); k++) ;
        if (k == out->n) om_listing_add(out, component, 1);
    }
    return 0;
}

int lu_sysid_noted(void *ctx, const char *path, om_sysid *out)
{   /* the IP.BIN read the scan makes anyway: its product number kept for the disc sets (DiscSets.cs Items) */
    scan_filter *filter = (scan_filter *)ctx;
    int rc = filter->base->sysid(filter->base->ctx, path, out);
    if (!rc && filter->n_products < PRODUCTS_MAX) {
        product_rec *product = (product_rec *)(void *)STAGE + filter->n_products++;
        product->crc = om_crc32(0, path, (uint32_t)strlen(path));
        memcpy(product->product, out->product, 11);
        product->product[11] = 0;
    }
    if (rc) lu_note_unread(path);
    return rc;
}

int lu_cue_files_passed(void *ctx, const char *path, char *out, uint32_t cap)
{
    scan_filter *filter = (scan_filter *)ctx;
    return filter->base->cue_files ? filter->base->cue_files(filter->base->ctx, path, out, cap) : 0;
}

void lu_progress_passed(void *ctx, uint32_t dirs, uint32_t images)
{
    scan_filter *filter = (scan_filter *)ctx;
    if (filter->base->progress) filter->base->progress(filter->base->ctx, dirs, images);
}
