/* menu/app/keep.c -- see keep.h. BSD-3-Clause. */
#include <string.h>
#include "bram.h"
#include "card.h"
#include "keep.h"
#include "pgsplan.h"
#include "sd.h"

_Static_assert(sizeof(om_scan_work) >= OM_BRAM_BUF_BYTES + OM_KEEP_MAX, "the library's buffers and a record");

static uint8_t *start(int *rc)
{   /* the BIOS library unpacked again each time: the work area is others' between two calls */
    uint8_t *w = (uint8_t *)g_bufs.work;
    *rc = om_bram_init(w, w + OM_BRAM_LIB_BYTES + OM_BRAM_GUARD);
    return w + OM_BRAM_BUF_BYTES;
}

int om_keep_get(const char *name, void *buf, uint32_t cap, uint32_t *len)
{
    char nm[12] = { 0 };
    om_bup_dir d;
    int rc;
    *len = 0;
    strncpy(nm, name, sizeof nm - 1);
    start(&rc);
    if (!rc) rc = om_bram_read(nm, (uint8_t *)buf, cap, &d);
    if (rc == OM_BUP_UNFORMAT || rc == OM_BUP_NOTFOUND) return OM_SD_NOFILE;
    if (!rc) *len = d.datasize;
    return rc;
}

int om_keep_put(const char *name, const void *data, uint32_t len)
{
    om_bup_dir d;
    om_bram_info m;
    uint8_t *old;
    int rc;
    memset(&d, 0, sizeof d);
    strncpy(d.name, name, sizeof d.name - 1);
    old = start(&rc);
    if (rc) return rc;
    rc = om_bram_read(d.name, old, OM_KEEP_MAX, &d);
    if (!rc && d.datasize == len && !memcmp(old, data, len)) return 0;
    if (rc && rc != OM_BUP_NOTFOUND && !d.blocks) return rc;
    if ((rc = om_bram_info_get(0, &m)) != 0) return rc;
    /* asked before BUP_Write, which may delete the old record and only then find no room */
    if (om_pgs_blocks(len, 0) > m.freeblock + d.blocks) return OM_BUP_NOMEM;
    memset(&d, 0, sizeof d);
    strncpy(d.name, name, sizeof d.name - 1);
    strcpy(d.comment, "Settings");
    d.language = 1;                          /* English (BupDir) */
    d.datasize = len;
    return om_bram_write(&d, (const uint8_t *)data);
}

const char *om_keep_error(int rc)
{
    static uint8_t said;
    uint8_t b = rc == OM_BUP_NOMEM ? 1u : rc == OM_BUP_UNFORMAT ? 2u : 4u;
    if (said & b) return 0;
    said |= b;
    return rc == OM_BUP_NOMEM ? "NOT SAVED: SAVE MEMORY FULL"
         : rc == OM_BUP_UNFORMAT ? "NOT SAVED: SAVE MEMORY UNFORMATTED" : "NOT SAVED: SAVE MEMORY ERROR";
}
