/* menu/pop/psaveparts.h -- what the parts of the Manage saves model (psave.h) share. BSD-3-Clause. */
#ifndef OM_PSAVEPARTS_H
#define OM_PSAVEPARTS_H
#include "psave.h"

/* psave.c. kind: OM_PSM_*; words may hold pgeom.h's keys */
void ps_say(om_ps *p, uint8_t kind, const char *words, const char *more);
/* a fresh press wraps, a held repeat stops at the ends; shown 0: top stays. 1: it moved */
int ps_cursor(uint16_t *row, uint16_t *top, uint16_t n_rows, uint16_t shown, int dir, int rep);

/* psavenames.c */
void ps_name_folders(om_ps *p);

/* psaveimport.c */
void ps_import_run(om_ps *p);                           /* the step that is pending: the scan, or the import */
uint32_t ps_key_import(om_ps *p, uint16_t keys);
#endif
