/* menu/views/folders.h -- the Folders view (spec §7.4), the only view. BSD-3-Clause. */
#ifndef OM_FOLDERS_H
#define OM_FOLDERS_H
#include "sgl.h"
#include "card.h"
#include "tree.h"
void om_folders_status(const char *msg);
void om_folders_status_soft(const char *msg);
int om_folders_boot_back(void);              /* before the card load, once: ONLINE.INI read (for om_folders_run too); 1: ret=1 */
void om_folders_run(om_card *c, om_tree *t, Uint8 area_code, const om_card_bufs *bufs);
/* frame-miss counters since boot, for the hidden diagnostics screen (menu/views/diag.c). worst_tag is
 * one of 'I','T','S','N','A','R','D' (PH_INPUT..PH_DRAW, folders.c's own enum). */
void om_folders_miss_total(uint32_t *total, char *worst_tag, uint32_t *worst_count);
#endif
