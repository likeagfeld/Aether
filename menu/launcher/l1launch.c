/* menu/launcher/l1launch.c -- the L1 harness's part of a launch (sbuild.py --launcher for the harness; no release links
 * it), see lseqparts.h. BSD-3-Clause. */
#ifdef OM_L1_HARNESS
#include <stdlib.h>
#include "lseqparts.h"
#include "cdparse.h"
#include "cdblk.h"
#include "l1gate.h"
#include "l1sweep.h"
#include "omlayout.h"

#define GATE ((volatile uint32_t *)OM_CT(OM_L1G_BASE))

void l1_slave_result(int rc)
{
    GATE[2] = (uint32_t)rc;
    GATE[3] = OM_L1G_LSSH;
}

void om_l1g_pre(void)
{
    uint32_t f;
    if (GATE[0] != OM_L1G_REQ) return;
    GATE[1] = OM_L1G_PRE;
    om_txt_puts(0, 27, "L1 SLAVE GATE: phase 1 (menu side)", 1);
    for (f = 0; f < OM_L1G_FRAMES; f++) om_txt_wait_vblank();
}

void om_l1g_halt(void)
{
    if (GATE[0] != OM_L1G_REQ) return;
    GATE[1] = OM_L1G_HALT;
    om_txt_puts(0, 27, "L1 SLAVE GATE: halted before step 9", 1);
    for (;;) om_txt_wait_vblank();
}

int l1_film_in_memory(void) { return !memcmp((const void *)OM_LG_FILE, "OMSATLBG", 8); }

void l1_show_swap(void)
{
    static const char *const stage[3] = { "ARCHIVE", "VERIFY", "LOAD" };
    om_pgs_prog p;
    uint32_t f;
    memset(&p, 0, sizeof p);
    p.steps = 9;
    for (f = 0; f < 240u; f++) {
        p.step = 2u + f / 60u;
        strcpy(p.stage, stage[(f / 60u) % 3u]);
        strcpy(p.file, (f / 30u) & 1u ? "EPISODE_4.BUP" : "CONFIG.BUP");
        show_swap(&p);
        gap_beat();
    }
    om_ls_line(1, "", 0);
    om_ls_line(2, "", 0);
    om_ls_bar(0, 0);
}

/* the JHL / CWX location sweep (l1sweep.h), or one code whose word the harness reads back */
void l1_plan_cheats(int cwx, om_chk_plan *plan)
{
    static char line[41] = "SWEEP AT 00000000 VEC 00 ";
    om_ch_file *f = (om_ch_file *)malloc(sizeof *f);
    volatile const uint32_t *w = (volatile const uint32_t *)OM_CT(OM_L1_SWEEP);
    uint16_t enable = *(volatile const uint16_t *)OM_L1_SWEEP_EN;
    uint32_t k;
    if (f && (cwx ? om_l1_sweep_plan_cwx(w[0], w[1], enable, f, plan)
                  : om_l1_sweep_plan(w[0], w[1], enable, f, plan))) {
        for (k = 0; k < 8u; k++) line[9 + k] = "0123456789ABCDEF"[(plan->place >> (28u - 4u * k)) & 15u];
        line[22] = (char)('0' + plan->vec / 10u);
        line[23] = (char)('0' + plan->vec % 10u);
        om_txt_puts(0, 12, line, 1);
    } else if (f) {
        memset(f, 0, sizeof *f);
        om_chk_default_master(f);                       /* 06000914:C305 at 0x06002580 */
        f->ncheats = f->ncodes = 1;
        strcpy(f->cheat[0].name, "L1");
        f->cheat[0].flags = OM_CH_ON;
        f->cheat[0].count = 1;
        f->code[0].addr = OM_L1_CHEAT_WORD;
        f->code[0].value = 0xC0DE;
        f->code[0].cmd = 0x01;
        if (cwx) om_chk_plan_make(f, plan);
        else om_chk_plan_jhl(f, plan);
    }
    free(f);
    om_txt_puts(20, 13, plan->status == OM_CHS_ARMED ? "CHEATS: L1 ARMED" : "CHEATS: L1 FAILED", 1);
}

int l1_fail_step9(const om_boot_trace **trace)
{
    static om_boot_trace t;
    volatile uint32_t *p;
    for (p = (volatile uint32_t *)0x06004000u; p < (volatile uint32_t *)0x06100000u; p++) *p = 0;
    memset(&t, 0, sizeof t);
    memcpy(t.head, "SEGA SEGASATURN SEGA TP T-159   ", 32);
    t.boot_rc = OM_CD_E_SECTORS;
    t.rd_max = 0x12;
    t.rd_status = 0x23;
    t.rd_fad = 0x2A0;
    *trace = &t;
    return OM_CD_E_SECTORS;
}
#endif
