/* menu/app/libupdmerge.c -- the scan's games, the kept rows and the player's sets as one index. BSD-3-Clause. */
#include <string.h>
#include "libupdparts.h"
#include "libfix.h"
#include "satfs.h"

uint32_t lu_round_up_8(uint32_t n) { return (n + 7u) & ~7u; }   /* 8: the host's pointers too */

/* The lu_merge into the work area, copied into bufs->lib (card->lib opened on it). n_products: the scan's IP.BIN
 * products (STAGE). */
int lu_merge(om_card *card, const om_card_bufs *bufs, const om_libidx *old, const uint8_t *keep,
                 const om_libidx *new_index,
                 uint32_t n_products, int root_box, uint32_t *len, int *same)
{
    uint8_t *work = (uint8_t *)bufs->work, *arena, *old_discs = NULL;
    uint32_t n_old = old ? old->count : 0, n_new = new_index ? new_index->count : 0, i, j, cap, off, touched = 0;
    const char **new_products, **old_products = NULL;
    char (*old_product_text)[12];
    om_lf_in in;
    int rc;
    memset(&in, 0, sizeof in);
    cap = 64 + 32 * (n_old + n_new) + 8 * (1 + (old ? old->nfolders : 0) + (new_index ? new_index->nfolders : 0)) +
          (old ? old->pool_size : 0) + (new_index ? new_index->pool_size : 0) + (old ? 0 : g_titles_used) + 8;
    /* the merged index can be no bigger */
    if (cap > bufs->lib_cap - 4) cap = bufs->lib_cap - 4;
    off = lu_round_up_8(cap);
    new_products = (const char **)(void *)(work + off);
    off += lu_round_up_8((uint32_t)sizeof *new_products * n_new + 8);
    old_products = (const char **)(void *)(work + off);
    off += lu_round_up_8((uint32_t)sizeof *old_products * n_old + 8);
    old_discs = work + off;
    off += lu_round_up_8(2 * n_old + 8);
    old_product_text = (char (*)[12])(void *)(work + off);
    off += lu_round_up_8(12 * n_old + 8);
    if (off + 8192 > sizeof *bufs->work) return OM_E_FULL;
    for (i = 0; i < n_new; i++) {
        const char *path = new_index->pool + om_be32(new_index->table + 32 * i + 0x14);
        uint32_t crc = om_crc32(0, path, (uint32_t)strlen(path));
        const product_rec *r = (const product_rec *)(const void *)STAGE;
        uint8_t total = new_index->table[32 * i + 0x11];
        new_products[i] = "";
        for (j = 0; j < n_products; j++)
            if (r[j].crc == crc) { new_products[i] = r[j].product; break; }
        if (new_products[i][0] > ' ' && total >= 2 && total <= 9) touched |= 1u << total;
    }
    for (i = 0; i < n_old; i++) {
        uint8_t total = old->table[32 * i + 0x11];
        if (!keep[i] && total >= 2 && total <= 9) touched |= 1u << total;
    }
    for (i = 0; i < n_old; i++) {
        const uint8_t *r = old->table + 32 * i;
        const char *path = old->pool + om_be32(r + 0x14);
        om_sysid sid;
        old_products[i] = NULL;
        if (!keep[i] || !((touched >> r[0x11]) & 1u || lu_user_placed(path))) continue;
        if (om_satfs()->sysid(om_satfs()->ctx, path, &sid) == 0) {
            memcpy(old_product_text[i], sid.product, 11);
            old_product_text[i][11] = 0;
            old_discs[2 * i] = sid.disc; old_discs[2 * i + 1] = sid.disc_total;
        } else {
            old_product_text[i][0] = 0;
            old_discs[2 * i] = old_discs[2 * i + 1] = 1;            /* unreadable: disc 1 of 1, as the scan has it */
        }
        old_products[i] = old_product_text[i];
        om_lu_last.reread++;
    }
    {   /* an image scanned again (its folder changed) keeps its title (CardRebuilder: titles by path) */
        const char **titles = (const char **)(void *)(work + off);
        off += lu_round_up_8((uint32_t)sizeof *titles * n_new + 8);
        for (i = 0; i < n_new; i++) {
            const char *path = new_index->pool + om_be32(new_index->table + 32 * i + 0x14);
            titles[i] = old ? NULL : lu_kept_title(path);
            for (j = 0; j < n_old; j++) {
                const uint8_t *r = old->table + 32 * j;
                if (!keep[j] && (om_be16(r + 0x1A) & OM_LIB_TITLE) && !strcmp(old->pool + om_be32(r + 0x14), path)) {
                    titles[i] = old->pool + om_be32(r + 0x1C);
                    break;
                }
            }
        }
        in.ntitle = titles;
    }
    arena = work + off;
    in.old = old; in.keep = keep; in.nw = new_index; in.nprod = new_products; in.root_box = root_box;
    in.fp = card->card_fp;
    in.kprod = n_old ? old_products : NULL; in.kdisc = old_discs; in.user = g_user; in.nuser = g_n_user;
    if ((rc = om_lf_merge(&in, work, cap, len, arena, (uint32_t)sizeof *bufs->work - off)) != OM_OK) return rc;
    *same = old && *len == om_be32(bufs->lib + 0x38) + 4 && !memcmp(work, bufs->lib, *len);
    if (*same) return OM_OK;                               /* bufs->lib and card->lib as they were */
    memcpy(bufs->lib, work, *len);
    return om_libidx_open(&card->lib, bufs->lib, *len);
}
