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
    for (i = 0; i < index->count; i++) if (lu_flags(index, i) & (uint16_t)~OM_LIB_BOX) return 1;
    return 0;
}

void lu_save_index(const lu_run *run, uint32_t len)
{
    om_card *card = run->card;
    om_sdw_stats stats;
    if (card->db_rc || card->scan.list_errors || g_user_unread) return;
    run->status(run->status_ctx, "Saving LIBRARY.IDX");
    memset(&stats, 0, sizeof stats);
    card->idx_wr_rc = om_sdw_replace(OM_PATH_LIBIDX, run->bufs->lib, len, STAGE, om_sd_gap, &stats);
    om_lu_last.wrote = !card->idx_wr_rc;
    om_lu_last.write_rc = card->idx_wr_rc;
    om_lu_last.len = len;
}

static int show_stale_index(const lu_run *run)
{   /* it still lists the card; the menu's status line names it */
    const om_card_bufs *bufs = run->bufs;
    uint32_t len;
    int rc;
    run->card->lib_source = OM_LIB_IDX_KEPT;
    run->status(run->status_ctx, "Too big to rescan: stale LIBRARY.IDX");
    if ((rc = om_sd_read_all(OM_PATH_LIBIDX, bufs->lib, bufs->lib_cap, &len)) != 0) return rc;
    return om_libidx_open(&run->card->lib, bufs->lib, len);
}

static int merge_scan(const lu_run *run, const om_libidx *scanned, uint32_t n_products, uint32_t *len)
{   /* the disc sets and the stale index's titles; 0: something is lost, the scan is shown */
    om_card *card = run->card;
    int same;
    card->lib = *scanned;
    if (lu_merge(run, NULL, NULL, scanned, n_products, 0, len, &same) != OM_OK) {
        card->lib = *scanned;
        return 0;
    }
    return !(card->scan.skipped_folders || card->scan.truncated) || !lu_a_title_is_gone(&card->lib);
}

static int is_unread(const lu_run *run)
{   /* a read error would lose the player's data; the menu's status line names it */
    om_card *card = run->card;
    const char *lost = lu_game_that_lost(&card->lib);
    if (!card->db_rc && !card->scan.list_errors && !g_user_unread && !lost) return 0;
    card->ue_unread = g_user_unread;
    card->unread = lost;
    return 1;
}

static int whole_scan(const lu_run *run, int has_user)
{   /* the list is shown either way, but saved only when that loses nothing */
    om_card *card = run->card;
    uint32_t len, n_products;
    int rc, keeps_all = 1;
    om_libidx scanned;
    if (has_user) keeps_all = lu_remember_index(&card->lib);
    card->lib_source = card->idx_rc ? OM_LIB_SCAN_MISSING : OM_LIB_SCAN_STALE;
    run->status(run->status_ctx, card->idx_rc ? "LIBRARY.IDX missing or bad: scanning card"
                                              : "LIBRARY.IDX stale: scanning card");
    memset(&card->lib, 0, sizeof card->lib);        /* the scan writes over what it points into */
    rc = lu_scan(run, NULL, run->bufs->lib, run->bufs->lib_cap, &scanned, &n_products);
    if (rc == OM_E_FULL && !card->idx_rc) return show_stale_index(run);
    if (rc) return rc;
    om_lu_last.scanned = scanned.count;
    if (!merge_scan(run, &scanned, n_products, &len)) keeps_all = 0;
    if (has_user && (!keeps_all || om_lu_last.user_full)) card->lib_source = OM_LIB_SCAN_PC;
    else if (has_user && is_unread(run)) card->lib_source = OM_LIB_SCAN_UNREAD;   /* tried again at the next start-up */
    else if (keeps_all) lu_save_index(run, len);
    return OM_OK;
}

static int recover_index(const lu_run *run)
{   /* a save cut between its unlink and its rename: LIBRARY.IDX.NEW is the whole new file (sdwrite.h) */
    const om_card_bufs *bufs = run->bufs;
    uint32_t len;
    if (om_sdw_read_file(OM_PATH_LIBIDX, bufs->lib, bufs->lib_cap, &len) != 0 ||
        om_libidx_open(&run->card->lib, bufs->lib, len) != OM_OK) return 0;
    om_yield();
    s_rename(OM_PATH_LIBIDX ".NEW", OM_PATH_LIBIDX);
    om_lu_last.recovered = 1;
    run->card->idx_rc = OM_OK;
    return 1;
}

int om_libupd_run(om_card *card, const om_card_bufs *bufs, om_status_fn st, void *ctx)
{
    const lu_run run = { card, bufs, st, ctx };
    int rc, has_user;
    memset(&om_lu_last, 0, sizeof om_lu_last);
    lu_forget_useredit();
    lu_forget_index();
    if (card->idx_rc == OM_SD_NOFILE && recover_index(&run) && card->lib.fingerprint == card->card_fp)
        card->lib_source = OM_LIB_FROM_IDX;
    if (card->idx_rc) return whole_scan(&run, 0);
    if (card->lib.fingerprint == card->card_fp) return lu_update_index(&run, 0);
    has_user = has_user_data(&card->lib);
    card->lib_source = OM_LIB_SCAN_STALE;
    if ((rc = lu_update_index(&run, 1)) != SCAN_WHOLE_CARD) return rc;
    om_lu_last.fallback = 1;                        /* card->lib: the stale index, maybe with some of the new games */
    return whole_scan(&run, has_user);
}
