/* menu/src/impscan.h -- what a save import can take. BSD-3-Clause. */
#ifndef OM_IMPSCAN_H
#define OM_IMPSCAN_H
#include <stdint.h>
#include "gameid.h"

#define OM_ISC_KEY      (OM_GID_PRODUCT + 1u)          /* a product id, or "_GENERAL" */
#define OM_ISC_GENERAL  "_GENERAL"
typedef struct { char key[12]; uint16_t n; uint8_t on, pad; } om_isc_row;
typedef char om_isc_name[24];

/* Kai's sanitizing of a folder name (pseudo_bram.c:199-252): "<product>" or "<product>[<A-Z>{1,8}]"; OM_E_FIELD
 * otherwise or for '_' / '[' names */
int om_pgs_imp_folder(const char *name, char out[OM_GID_MAX + 1]);
uint32_t om_pgs_rings_slot(const char *name);              /* "[SLOTnn]" -> nn (0 = not one) */

typedef int (*om_isc_prog_fn)(const char *path, uint32_t done, uint32_t total);
#define OM_ISC_E_STOP (-160)
/* the rows (cap of them; names: ncap scratch names; al: a 4-aligned 256 B path buffer; st: 304 B s_stat buffer).
 * 0, OM_ISC_E_STOP, or an SD error. *n rows, every one on. Each folder is listed once. */
int om_isc_scan(om_isc_row *rows, uint32_t cap, uint32_t *n, om_isc_name *names, uint32_t ncap, uint32_t *al,
                uint32_t *st, om_isc_prog_fn prog);
/* IMPORT.SEL of the rows that are on: its length (out holds cap), *crc its CRC-32; OM_E_FULL */
int om_isel_fmt(const om_isc_row *rows, uint32_t n, char *out, uint32_t cap, uint32_t *crc);
int om_isel_has(const char *t, uint32_t len, const char *key);    /* 1 when key is picked (om_isel_fmt's list) */
#endif
