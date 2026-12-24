/* menu/app/drive.c -- see drive.h. BSD-3-Clause. */
#include <string.h>
#include "drive.h"
#include "launch.h"
#include "omlayout.h"
#include "popup.h"
#include "satiator.h"
#include "sd.h"
#include "vrtile.h"

static int sat_find(void) { return s_mode(s_api); }

const om_drive om_drive_sat = { "Satiator", OM_DRV_READS | OM_DRV_WRITES | OM_DRV_STARTS, sat_find, s_get_fw_version,
                                om_card_load, om_launch_jump };

static int none_find(void) { return 0; }

/* a file of the menu's own disc, which may be the small one without it */
static int own(const om_card_bufs *b, const char *name, uint32_t dst, uint32_t cap, uint32_t *len)
{
    int rc = om_disc_read((uint8_t *)b->work, name, dst, cap, len);
    return rc == OM_POP_E_NONE ? OM_SD_NOFILE : rc;
}

static int none_games(om_card *c, const om_card_bufs *b, om_status_fn st, void *ctx)
{
    static const uint8_t root[8] = { 0, 0, 0, 0, 0xFF, 0xFF, 0, 0 };   /* LIBRARY.IDX's folder row: "", no parent */
    uint32_t len;
    memset(c, 0, sizeof *c);
    c->art_rc = c->idx_rc = OM_SD_NOFILE;
    st(ctx, "Loading GAMES.DB");
    c->db_rc = own(b, "GAMES.DB", OM_LW_GAMESDB, OM_LW_GAMESDB_MAX, &len);
    if (!c->db_rc) c->db_rc = om_gamesdb_open(&c->db, b->gamesdb, len);
    st(ctx, "Loading VRTILES.BIN");
    c->vrt_rc = own(b, "VRTILES.BIN", OM_LW_VRTILES, OM_LW_VRTILES_MAX, &len);
    if (!c->vrt_rc) c->vrt_rc = om_vrtile_open(b->vrt, len, &c->vrt, &c->vrt_len);
    c->lib.table = c->lib.fold = root;
    c->lib.nfolders = 1;
    c->lib.pool = "";
    c->lib.pool_size = 1;
    return OM_OK;
}

const om_drive om_drive_none = { "No drive", OM_DRV_KEEPS, none_find, 0, none_games, 0 };

const om_drive *om_drive_now = &om_drive_sat;

int om_drive_find(void)
{
    uint32_t t = s_diag.tmo;
    int rc = om_drive_now->find();
    if (rc == OM_DRV_NONE && s_diag.tmo == t) {   /* a Satiator that stops answering half way is "not detected" too */
        om_drive_now = &om_drive_none;
        s_absent = 1;
    }
    return rc;
}

const char *om_drive_error(int rc)
{
    return rc == SAT_ETIMEDOUT ? "SATIATOR: NO RESPONSE (s_mode)" : "Satiator API mode failed (s_mode)";
}
