/* menu/src/impscan.h -- M6 Task 24c (user decision 2026-11-23: the import is picked per game). The scan that lists
 * every game with importable saves -- the rows of Manage saves' import checklist (pop/psave.c) -- and the picked list
 * in IMPORT.SEL's form, which the import reads in memory (pgsbak.h om_pgs_import_pick). The Card Manager builds its own
 * checklist against the same scan (contract/SPEC.md §5.17 "Import").
 *
 * Rows, one per game (a product id: Kai's folder-name sanitizing, om_pgs_imp_folder) plus "_GENERAL" (Kai's
 * SAVES/LATEST): the count of "*.BUP" files in
 *   /SAVES/BRAM/<folder> and its 01..09 (a folder that is its own sanitized name; '_' folders are not games),
 *   /SAVES/LATEST (row "_GENERAL"),
 *   /satiator-saves/<id> and /satiator-saves/[SLOTnn]/<id> (nn 01..19; <id> a product id, no areas).
 * A game with no save file is not a row. One listing open at a time, each drained in full (satfs.c, HWF-22).
 *
 * IMPORT.SEL's form: "VMSEL1 <n>\n" then n lines "<key>\n" (keys as the rows'). 0.2: it is never written to the card
 * (the launcher's own import, which read /aether/SAVES/IMPORT.SEL, is gone). BSD-3-Clause. */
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

/* the scan's progress (hardware 2026-11-27: one s_opendir took ~2.5 s on a 477 GB exFAT card), or NULL:
 * called before each listing with its path, the listings done and the listings known so far (the total grows as
 * folders are found); non-zero stops the scan there (OM_ISC_E_STOP: nothing read is kept, nothing was written) */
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
