/* menu/launcher/l1sweep.h -- the JHL cheat location sweep. BSD-3-Clause. */
#ifndef OM_L1SWEEP_H
#define OM_L1SWEEP_H
#include <stdint.h>
#include "chkai.h"

#define OM_L1_SWEEP_EN 0x00000100u      /* the enable's word: BIOS ROM, the same for the whole run */
int om_l1_sweep_plan(uint32_t w0, uint32_t w1, uint16_t rom_word, om_ch_file *f, om_chk_plan *p);
int om_l1_sweep_plan_cwx(uint32_t w0, uint32_t w1, uint16_t rom_word, om_ch_file *f, om_chk_plan *p);
#define OM_L1_CANARIES 12u
#define OM_L1_CANARY_TAB 0x06009FC8u   /* {n, pattern, n spots}: past the hook's staging, below 0x0600A000 (not cleared) */
extern uint32_t om_l1_canary_n;
/* writes the table for the hook (n = 0 when the sweep asked for none, or the staging would reach the table) */
void om_l1_canary_stage(uint32_t staging_end);
#endif
