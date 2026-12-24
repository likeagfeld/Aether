/* menu/app/satfs.h -- the om_scan_fs callback table over libsatiator, plus System ID reads for images. BSD-3-Clause. */
#ifndef OM_SATFS_H
#define OM_SATFS_H
#include "scan.h"
const om_scan_fs *om_satfs(void);
int om_satfs_sysid(const char *path, om_sysid *out);
/* the 64 bytes at the stamp's place in a library image (onstamp.h; a .cue's first FILE, or the image), as they are:
 * 0, or < 0 (OM_SD_TIMEOUT: a command the card did not answer, and none sent after it; OM_SD_NOFILE; OM_E_SHORT: the
 * image ends before them; OM_E_FIELD: a cue with no FILE). Online's only (ONLINE.BIN, tools/sbuild.py ON_MENU_KEEP):
 * the caller keeps onnet.c's rule for card commands and has no other file of its own open. */
int om_satfs_stamp(const char *path, uint8_t *out);
int om_satfs_root_fp(om_scan_work *w, uint32_t *fp);
/* The Aether rename: set by om_satfs_root_fp when the root still holds the pre-rename /vibemenu folder
 * (both folders on one card: Aether Card Manager's Update card has not moved it). */
extern int om_card_old_folder;
#define OM_OLD_FOLDER_MSG "Old /vibemenu folder: saves off. Card Manager > Update card"
void om_satfs_set_progress(void (*fn)(void *ctx, uint32_t dirs, uint32_t images));   /* om_scan's progress hook */
#endif
