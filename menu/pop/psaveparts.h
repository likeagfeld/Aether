/* menu/pop/psaveparts.h -- what the parts of the Manage saves model (psave.h) share. BSD-3-Clause. */
#ifndef OM_PSAVEPARTS_H
#define OM_PSAVEPARTS_H
#include "psave.h"

#define PS_UP_DOWN (OM_PS_K_U | OM_PS_K_D)

/* psave.c. kind: OM_PSM_*; words may hold pgeom.h's keys */
void ps_say(om_ps *saves, uint8_t kind, const char *words, const char *more);
/* OM_PS_MOVED or 0: a fresh press wraps, a held repeat stops at the ends. shown: the rows on screen, 0: top stays */
uint32_t ps_cursor(uint16_t *row, uint16_t *top, uint32_t n_rows, uint16_t shown, uint16_t keys);

/* psavenames.c */
void ps_list_folders(om_ps *saves);
void ps_name_folders(om_ps *saves);

/* psaveimport.c */
void ps_import_run(om_ps *saves);                       /* the step that is pending: the scan, or the import */
uint32_t ps_key_import(om_ps *saves, uint16_t keys);
#endif
