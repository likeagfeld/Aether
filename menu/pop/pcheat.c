/* menu/pop/pcheat.c -- see pcheat.h. BSD-3-Clause. */
#include <string.h>
#include "cheats.h"
#include "om_fmt.h"
#include "pcheat.h"
#include "pgeom.h"                                  /* OM_PD_CHEAT_ROWS: the checklist's page */

int om_pc_open(om_pc *c, const char *key, om_ch_file *f, uint8_t *arena, uint32_t cap)
{
    int rc;
    memset(c, 0, sizeof *c);
    c->f = f;
    c->arena = arena;
    c->cap = cap;
    strncpy(c->key, key ? key : "", sizeof c->key - 1);
    memset(f, 0, sizeof *f);
    if (!c->key[0] || cap < OM_CP_STAGE) c->state = 2;             /* nothing to save under */
    else if ((rc = om_cheats_load(c->key, arena, cap, f)) == 1) c->state = 0;
    else if (rc == 0 || rc == OM_SDW_NOFILE) { memset(f, 0, sizeof *f); c->state = 1; }   /* a new record */
    else { memset(f, 0, sizeof *f); c->state = 2; }                /* does not read: read only */
    om_ced_open(&c->ed, f, c->state);
    c->ed.vpage = OM_PD_CHEAT_ROWS;                    /* the checklist's page: the rows the popup shows */
    return c->state;
}

int om_pc_save(om_pc *c, om_sdw_gap_fn gap, char *msg, uint32_t cap)
{
    int rc;
    const char *why = 0;
    if (c->state == 2 || c->ed.ro) why = "Read only: not saved";
    else if (c->cap < OM_PC_ARENA) why = "Not saved: no memory";
    if (why) {
        strncpy(msg, why, cap - 1);
        msg[cap - 1] = 0;
        return OM_E_FIELD;
    }
    if ((rc = om_cf_put(c->key, c->f, c->arena, c->cap, gap)) < 0) {
        strncpy(msg, rc == OM_E_FIELD ? "Not saved: a bad record" : rc == OM_E_CRC ? "Not saved: the card did not "
                "read back" : "Not saved: the card write failed", cap - 1);
        msg[cap - 1] = 0;
        return rc;
    }
    strncpy(msg, "Saved", cap - 1);
    msg[cap - 1] = 0;
    c->ed.dirty = 0;
    return 0;
}
