/* menu/src/cheatfile.h -- /aether/CHEATS.PAK on the card, one game at a time (contract/SPEC.md §5.15, the
 * format's version 2). Nothing here holds the whole file: a read is the header, the index in pieces, the tail and one record
 * (cheatpak.h om_cp_find); a save appends one tail entry, the game's whole new record, after the last good one.
 * Launcher (the cheat editor) and popup (the Cheats popup). Host-tested over fake_satiator.c (test_cheatfile.c).
 *
 * om_cf_put, the append, step by step (a power cut at any point leaves the previous effective record in force):
 *   0. the file: CHEATS.PAK; when only CHEATS.PAK.NEW is there (an interrupted card write, sdwrite.h's recovery rule)
 *      it is renamed to CHEATS.PAK first; when neither is, an empty version 2 base (the header alone) is written;
 *   1. find where the entry goes (om_cp_find: the end of the last good entry; a torn one after it is overwritten);
 *   2. a version 1 file (0.1) gets version 2 in its header first (the base is unchanged, so the file reads the same);
 *   3. write the entry there in OM_SDW_CHUNK pieces (s_sync each, gap between), truncate what was after it, close;
 *   4. read the entry back and compare it, and check the game's record now reads as written.
 * BSD-3-Clause. */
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
