/* menu/src/cheatfile.h -- /aether/CHEATS.PAK on the card. BSD-3-Clause. */
#ifndef OM_CHEATFILE_H
#define OM_CHEATFILE_H
#include <stdint.h>
#include "cheatpak.h"
#include "sdwrite.h"

#define OM_CF_PATH    "/aether/CHEATS.PAK"
/* om_cf_put's scratch: the entry (header + the largest record), a read-back piece, the path names */
#define OM_CF_SCRATCH (OM_CP_TAIL_HDR + OM_CP_MAX_REC + OM_CP_STAGE + 2048u + 512u)

/* key's effective record: 1 with *f filled, 0 none, OM_SDW_NOFILE no file, < 0 an error. stage: OM_CP_STAGE bytes,
 * 4-aligned */
int om_cf_load(const char *key, uint8_t *stage, uint32_t cap, om_ch_file *f);
/* key's record becomes f (f->ncheats 0: the game has no record any more). scratch: OM_CF_SCRATCH bytes, 4-aligned.
 * OM_OK, OM_E_FIELD (a bad record), OM_E_CRC (the read-back differs), an SD error. */
int om_cf_put(const char *key, const om_ch_file *f, uint8_t *scratch, uint32_t cap, om_sdw_gap_fn gap);
#endif
