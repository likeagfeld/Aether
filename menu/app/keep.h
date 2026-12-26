/* menu/app/keep.h -- the settings files of a console with no card, as records in the Saturn's own save memory
 * (OM_DRV_KEEPS). Unformatted memory is never formatted and no other record is touched. BSD-3-Clause. */
#ifndef OM_KEEP_H
#define OM_KEEP_H
#include <stdint.h>
#define OM_KEEP_SETTINGS "AETHER_SET"        /* SETTINGS.INI */
#define OM_KEEP_MAX      8192u               /* the largest record: SETTINGS.INI's OM_SETTINGS_MAX */
#define OM_KEEP_ONLINE   "AETHER_ONL"        /* ONLINE.INI */
/* g_bufs.work is overwritten. 0, OM_SD_NOFILE (no such record, or unformatted), else bupfile.h OM_BUP_* or an rc */
int om_keep_get(const char *name, void *buf, uint32_t cap, uint32_t *len);
int om_keep_put(const char *name, const void *data, uint32_t len);    /* written only if it differs and fits; data 4-aligned */
const char *om_keep_error(int rc);           /* a failed om_keep_put's status line; 0: said since the start */
#endif
