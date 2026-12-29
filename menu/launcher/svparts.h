/* menu/launcher/svparts.h -- what the save manager's two files share: svmgr.c, the console, the cartridge and the
 * operations; svcard.c, the card. BSD-3-Clause. */
#ifndef OM_SVPARTS_H
#define OM_SVPARTS_H
#include <string.h>
#include "om_fmt.h"
#include "pgsutil.h"
#include "savegen.h"
#include "sdwrite.h"
#include "svmgr.h"

#define SV_GENERAL "_GENERAL"
#define SAVE_HEAD  260u                                 /* what is read of a save file for its header */

/* svcard.c: names are from /aether, the working folder while the save manager runs */
int sv_exists(const char *path);
int sv_join(char *out, uint32_t cap, const char *dir, const char *file);        /* OM_E_FULL: longer than cap */
int sv_folder_of(const char *gid, char out[OM_PGS_DIR]);  /* a game's folder under SAVES */
int sv_list_set(om_sv *v, uint32_t set, int alt);       /* the set's saves, or those of its ALT/, behind v->it's */
int sv_read_save(om_sv *v, const om_sv_item *x, uint32_t *len, om_bup_dir *d);  /* into v->big */
int sv_write_copy(om_sv *v, uint32_t len, const om_bup_dir *d, uint32_t *seq);  /* v->big, to SAVES/_MANAGER/<seq>/ */
int sv_delete_from_card(om_sv *v, const om_sv_item *x);
#endif
