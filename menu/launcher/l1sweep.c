/* menu/launcher/l1sweep.c -- see l1sweep.h. BSD-3-Clause. */
#include <string.h>
#include "l1sweep.h"
#ifdef OM_L1_HARNESS
uint32_t om_l1_canary_n;
/* the 12 spots most often zero (with 512 B either side) over the first sweep's 32 measured games, 4+ KB apart */
static const uint32_t k_spots[OM_L1_CANARIES] = { 0x060FDE10u, 0x060F8670u, 0x060F20C0u, 0x060ECB50u, 0x060CFBF0u, 0x060DA2A0u, 0x060E8990u, 0x060DF4D0u, 0x060CA860u, 0x060D3BF0u, 0x060E3E30u, 0x0606E2A0u };

void om_l1_canary_stage(uint32_t staging_end)
{
    volatile uint32_t *t = (volatile uint32_t *)OM_L1_CANARY_TAB;
    uint32_t i;
    t[0] = staging_end <= OM_L1_CANARY_TAB ? om_l1_canary_n : 0u;
    t[1] = 0x5EED5EEDu;
    for (i = 0; i < OM_L1_CANARIES; i++) t[2 + i] = k_spots[i];
}
int om_l1_sweep_plan(uint32_t w0, uint32_t w1, uint16_t rom_word, om_ch_file *f, om_chk_plan *p)
{
    uint32_t i;
    om_l1_canary_n = (w0 & 5u) == 5u ? OM_L1_CANARIES : 0u;
    if (!(w0 & 1u))
        return 0;
    memset(f, 0, sizeof *f);
    if (w0 & 2u) {                                    /* the control: the same JHL boot with no cheats */
        memset(p, 0, sizeof *p);
        p->status = OM_CHS_OFF;
        return 1;
    }
    om_chk_default_master(f);
    f->master_addr = 0x06000000u | (w1 >> 16);
    f->master_value = (uint16_t)w1;
    f->location = w0 & ~7u;
    f->flags |= OM_CP_G_LOCJHL;
    f->ncheats = 1;
    f->ncodes = OM_CH_MAX_ACTIVE;
    strcpy(f->cheat[0].name, "SWEEP");
    f->cheat[0].flags = OM_CH_ON;
    f->cheat[0].count = OM_CH_MAX_ACTIVE;
    for (i = 0; i < OM_CH_MAX_ACTIVE; i++) {          /* LWRAM: never inside a place; never written (the enable) */
        f->code[i].addr = 0x00200000u + 2u * i;
        f->code[i].value = 0;
        f->code[i].cmd = 0x01;
    }
    if (om_chk_plan_jhl(f, p) == OM_CHS_ARMED) {
        p->en_addr = OM_L1_SWEEP_EN;
        p->en_val = (uint16_t)~rom_word;
    }
    return 1;
}
int om_l1_sweep_plan_cwx(uint32_t w0, uint32_t w1, uint16_t rom_word, om_ch_file *f, om_chk_plan *p)
{
    uint32_t i, n;
    om_l1_canary_n = 0;
    if (!(w0 & 1u))
        return 0;
    memset(f, 0, sizeof *f);
    memset(p, 0, sizeof *p);
    if (w0 & 2u) {                                    /* the control: the same CWX boot with no cheats */
        p->status = OM_CHS_OFF;
        return 1;
    }
    if (w1) {
        f->master_addr = 0x06000000u | (w1 >> 12);
        f->master_value = (uint16_t)(0xC300u | ((w1 >> 8) & 15u));
        f->location = w0 & ~7u;
        f->cache4 = (uint16_t)(w1 & 0xFFu);
        f->flags = OM_CP_G_MASTER | OM_CP_G_CWX;
    } else
        om_chk_default_master(f);
    n = om_chk_cap(f);
    f->ncheats = 1;
    f->ncodes = (uint16_t)n;
    strcpy(f->cheat[0].name, "SWEEP");
    f->cheat[0].flags = OM_CH_ON;
    f->cheat[0].count = (uint16_t)n;
    for (i = 0; i < n; i++) {                         /* LWRAM: never inside a place; never written (the enable) */
        f->code[i].addr = 0x00200000u + 2u * i;
        f->code[i].value = 0;
        f->code[i].cmd = 0x01;
    }
    if (om_chk_plan_make(f, p) == OM_CHS_ARMED) {
        p->en_addr = OM_L1_SWEEP_EN;
        p->en_val = (uint16_t)~rom_word;
    }
    return 1;
}
#else
typedef int om_l1sweep_release_has_none;
#endif
