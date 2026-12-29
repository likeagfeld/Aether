/* menu/app/libupd.c -- LIBUPD.BIN's entry: the stale LIBRARY.IDX brought up to date, or the whole card
 * scanned again. BSD-3-Clause. */
#include <string.h>
#include "libupd.h"
#include "libupdparts.h"
#include "satfs.h"
#include "satiator.h"
#include "sd.h"
#include "sdwrite.h"
#include "yield.h"

#ifdef __sh__
extern char __lu_img_len[], __lu_bss_start[], __lu_bss_end[];
__attribute__((section(".luhdr"), used)) const om_lu_hdr om_lu_header = {
    OM_LU_MAGIC, OM_LU_VERSION, (uint32_t)__lu_img_len, (uint32_t)__lu_bss_start, (uint32_t)__lu_bss_end,
    om_libupd_run };
#else
uint8_t g_stage[OM_LW_STAGE_MAX] __attribute__((aligned(8)));
int om_lu_fail_load;                       /* tests: the menu's load of LIBUPD.BIN fails with this rc (libupdld.c) */
int om_libupd(om_card *c, const om_card_bufs *b, om_status_fn st, void *ctx)
{
    return om_lu_fail_load ? om_lu_fail_load : om_libupd_run(c, b, st, ctx);
}
#endif

om_lu_stats om_lu_last;

static int has_user_data(const om_libidx *index)
{   /* a title (only LIBRARY.IDX holds it) or a disc set: never lost by writing a scan over them */
    uint32_t i;
    for (i = 0; i < index->count; i++)
        if (om_be16(index->table + 32 * i + 0x1A) & (uint16_t)~OM_LIB_BOX) return 1;
    return 0;
}

void lu_save_index(om_card *card, const om_card_bufs *bufs, om_status_fn st, void *ctx, uint32_t len)
{
    om_sdw_stats stats;
    if (card->db_rc || card->scan.list_errors || g_user_unread) return;
    st(ctx, "Saving LIBRARY.IDX");
    memset(&stats, 0, sizeof stats);
    card->idx_wr_rc = om_sdw_replace(OM_PATH_LIBIDX, bufs->lib, len, STAGE, om_sd_gap, &stats);
    om_lu_last.wrote = !card->idx_wr_rc;
    om_lu_last.write_rc = card->idx_wr_rc;
    om_lu_last.len = len;
}

static int whole_scan(om_card *card, const om_card_bufs *bufs, om_status_fn st, void *ctx, int has_user)
{
    uint32_t len;
    int rc, same, lost_nothing = 1;
    const char *lost;
    scan_filter filter;
    om_scan_fs fs;
    om_libidx scanned;
    if (has_user) lost_nothing = lu_remember_index(&card->lib);
    card->lib_source = card->idx_rc ? OM_LIB_SCAN_MISSING : OM_LIB_SCAN_STALE;
    st(ctx, card->idx_rc ? "LIBRARY.IDX missing or bad: scanning card" : "LIBRARY.IDX stale: scanning card");
    memset(&filter, 0, sizeof filter);
    filter.base = om_satfs();
    fs.ctx = &filter; fs.list = lu_filtered_list; fs.sysid = lu_sysid_noted; fs.progress = lu_progress_passed;
    fs.cue_files = lu_cue_files_passed;
    memset(&card->lib, 0, sizeof card->lib); /* the scan writes over bufs->lib, which card->lib pointed into */
    rc = om_scan(&fs, card->db_rc ? NULL : &card->db, bufs->work, 0, bufs->lib, bufs->lib_cap, &len, &card->scan);
    if (rc == OM_E_FULL && !card->idx_rc) {
        /* A stale index still lists the card: kept, and named in the menu's status line. */
        card->lib_source = OM_LIB_IDX_KEPT;
        st(ctx, "Too big to rescan: stale LIBRARY.IDX");
        if ((rc = om_sd_read_all(OM_PATH_LIBIDX, bufs->lib, bufs->lib_cap, &len)) != 0)
            return rc;
        return om_libidx_open(&card->lib, bufs->lib, len);
    }
    if (rc || (rc = om_libidx_open(&scanned, bufs->lib, len)) != OM_OK)
        return rc;
    lu_read_useredit();
    lu_apply_matches(&scanned);
    card->lib = scanned;
    om_lu_last.scanned = scanned.count;
    /* the disc sets, as the card builders add them, and the stale index's titles; the list is shown either way, written
     * only when it loses nothing */
    if (lu_merge(card, bufs, NULL, NULL, &scanned, filter.n_products, 0, &len, &same) != OM_OK) {
        card->lib = scanned;
        lost_nothing = 0;
    }
    /* maybe in what it left out */
    if ((card->scan.skipped_folders || card->scan.truncated) && lu_a_title_is_gone(&card->lib)) lost_nothing = 0;
    if (has_user && (!lost_nothing || om_lu_last.user_full)) /* saved: titles or sets lost. The PC has the room */
        card->lib_source = OM_LIB_SCAN_PC;
    else if (has_user && (lost = lu_game_that_lost(&card->lib), card->db_rc || card->scan.list_errors || g_user_unread ||
                          lost)) {
        card->lib_source = OM_LIB_SCAN_UNREAD;                  /* tried again at the next start-up */
        card->ue_unread = g_user_unread; /* named in the status line (card.c: the menu's own text,
                                                              * this image is gone by then) */
        card->unread = lost;
    } else if (lost_nothing)
        lu_save_index(card, bufs, st, ctx, len);
    return OM_OK;
}

int om_libupd_run(om_card *card, const om_card_bufs *bufs, om_status_fn st, void *ctx)
{
    uint32_t len;
    int rc, has_user = 0;
    memset(&om_lu_last, 0, sizeof om_lu_last);
    g_user_read = g_user_unread = 0;
    g_n_known = g_titles_used = 0;
    if (!card->idx_rc && card->lib.fingerprint == card->card_fp) /* the index fits the card's root: its rows checked */
        return lu_update_index(card, bufs, st, ctx, 0);
    if (card->idx_rc == OM_SD_NOFILE && om_sdw_read_file(OM_PATH_LIBIDX, bufs->lib, bufs->lib_cap, &len) == 0 &&
        om_libidx_open(&card->lib, bufs->lib, len) == OM_OK) {
        /* a save cut between its unlink and its rename: LIBRARY.IDX.NEW is the whole new file (sdwrite.h); renamed now */
        char from[sizeof OM_PATH_LIBIDX + 4];
        strcpy(from, OM_PATH_LIBIDX);
        strcat(from, ".NEW");
        om_yield();
        s_rename(from, OM_PATH_LIBIDX);
        om_lu_last.recovered = 1;
        card->idx_rc = OM_OK;
        if (card->lib.fingerprint == card->card_fp) {
            card->lib_source = OM_LIB_FROM_IDX;
            return lu_update_index(card, bufs, st, ctx, 0);
        }
    }
    if (!card->idx_rc) {
        has_user = has_user_data(&card->lib);
        card->lib_source = OM_LIB_SCAN_STALE;
        if ((rc = lu_update_index(card, bufs, st, ctx, 1)) != SCAN_WHOLE_CARD)
            return rc;
        om_lu_last.fallback = 1; /* card->lib: still the stale index, or with some of the new games */
    }
    return whole_scan(card, bufs, st, ctx, has_user);
}
