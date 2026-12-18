/* menu/launcher/l1sweep.h -- the JHL cheat location sweep (0.2, emulator tier; L1 harness launcher only,
 * OM_L1_HARNESS). l1_lbtest's runner asks for a place and a record's master (l1gate.h OM_L1_SWEEP); the JHL boot then
 * arms a full 400 B block there (OM_CH_MAX_ACTIVE 0x01 codes, the most om_chk_jhl_place reserves) under the guard,
 * with the enable on a BIOS ROM word set to its complement, so the handler never writes: whether the game leaves the
 * place alone is the only thing the run measures. BSD-3-Clause. */
#ifndef OM_L1SWEEP_H
#define OM_L1SWEEP_H
#include <stdint.h>
#include "chkai.h"

#define OM_L1_SWEEP_EN 0x00000100u      /* the enable's word: BIOS ROM, the same for the whole run */
/* w0, w1: OM_L1_SWEEP's two words; rom_word: the ROM's word at OM_L1_SWEEP_EN. 1: the sweep is on and p holds its JHL
 * plan (f is the record it was made from); 0: off. The place falls back to OM_RES_BASE as om_chk_jhl_place does.
 * w0 bit 1: the control run -- the sweep is on but arms nothing (p->status OM_CHS_OFF), so the game boots the same way
 * with no cheats. */
int om_l1_sweep_plan(uint32_t w0, uint32_t w1, uint16_t rom_word, om_ch_file *f, om_chk_plan *p);
/* 0.2, the CWX sweep: the same request read for a CWX boot (C), as Kai's method arms it -- the record's own location
 * (w0 & ~7, 0: ours; a place om_chk_place refuses gives OM_CHS_NOTSUP, no fallback), master 0x06000000 | w1 >> 12,
 * trapa #((w1 >> 8) & 15), cache4 w1 & 0xFF (w1 0: Kai's default master); om_chk_cap's count of 0x01 codes (the
 * launch's own block size) with the same ROM-word enable. w0 bit 1: the control. No canaries. */
int om_l1_sweep_plan_cwx(uint32_t w0, uint32_t w1, uint16_t rom_word, om_ch_file *f, om_chk_plan *p);
/* w0 bit 2: the canaries -- the JHL hook (igr.c, L1 only) fills OM_L1_CANARIES spots of 400 B with 0x5EED5EED after
 * the BIOS re-init and before the 1st read, so one run shows which the game left alone. Set by om_l1_sweep_plan. */
#define OM_L1_CANARIES 12u
#define OM_L1_CANARY_TAB 0x06009FC8u   /* {n, pattern, n spots}: past the hook's staging, below 0x0600A000 (not cleared) */
extern uint32_t om_l1_canary_n;
/* writes the table for the hook (n = 0 when the sweep asked for none, or the staging would reach the table) */
void om_l1_canary_stage(uint32_t staging_end);
#endif
