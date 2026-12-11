/* menu/app/cheats.h -- one game's record from /aether/CHEATS.PAK (contract/SPEC.md §5.15).
 * BSD-3-Clause. */
#ifndef OM_CHEATS_H
#define OM_CHEATS_H
#include <stdint.h>
#include "cheatpak.h"

int om_cheats_load(const char *key, uint8_t *stage, uint32_t cap, om_ch_file *f);
int om_cheats_count(const char *key, uint8_t *stage, uint32_t cap, uint32_t *on, uint32_t *n);
/* 0.2: after om_cheats_count returned 1, stage holds the record: does it run under JHL (cheatpak.h om_cp_jhl_ok) */
#define om_cheats_jhl_ok(stage) om_cp_jhl_ok(stage)
#endif
