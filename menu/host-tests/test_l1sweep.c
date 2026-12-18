/* menu/host-tests/test_l1sweep.c -- the L1 harness's location sweep plan (menu/launcher/l1sweep.h, OM_L1_HARNESS
 * only): the request words in LWRAM between the harness's boot counter and the slave gate, a 400 B block (the most
 * om_chk_jhl_place reserves) at the requested place with the record's own master and trapa vector, its enable on a
 * BIOS ROM word it can never equal, and the silent OM_RES_BASE fallback the runner must see in the state. BSD-3-Clause. */
#include "th.h"
#include "l1sweep.h"
#include "l1gate.h"
#include "omlayout.h"

static om_ch_file f;
static om_chk_plan p;

int main(void)
{
    uint32_t i;
    CHECK(OM_L1_SWEEP >= OM_LW_HANDOFF + 0x808u);                    /* past l1_lbtest's boot counter (+0x800..+0x807) */
    CHECK(OM_L1_SWEEP + 8u <= OM_L1G_BASE);                          /* below the slave gate's words */
    CHECK_INT(om_l1_sweep_plan(0, 0, 0x1234, &f, &p), 0);            /* the request off: no sweep */
    CHECK_INT(om_l1_sweep_plan(0x060C0000u, 0x0914C305u, 0x1234, &f, &p), 0);   /* bit 0 clear: off */

    CHECK_INT(om_l1_sweep_plan(0x060C0000u | 1u, 0x0914C305u, 0x1234, &f, &p), 1);
    CHECK_INT(p.status, OM_CHS_ARMED);
    CHECK_INT(p.place, 0x060C0000u);
    CHECK_INT(p.len, OM_CHK_MAX);                                    /* 64 + 30 x 8 + 96 = 400 */
    CHECK_INT(p.ncache, OM_CH_MAX_ACTIVE);
    CHECK_INT(p.nboot, 0);
    CHECK_INT(p.master, 0x06000914u);
    CHECK_INT(p.opc, 0xC307u);                                       /* under JHL: trapa #7, always */
    CHECK_INT(p.vec, 7);
    CHECK_INT(p.en_addr, OM_L1_SWEEP_EN);                           /* the BIOS ROM: constant */
    CHECK_INT(p.en_val, (uint16_t)~0x1234u);                         /* never equal: no code ever runs */
    for (i = 0; i < p.ncache; i++) {
        CHECK(p.cache[i].addr >= 0x00200000u && p.cache[i].addr < 0x00300000u);   /* LWRAM: never inside a place */
        CHECK_INT(p.cache[i].cmd, 0x01);
    }
    CHECK(f.flags & OM_CP_G_LOCJHL);

    CHECK_INT(om_l1_sweep_plan(0x06072000u | 1u, 0x0914C30Au, 0x0, &f, &p), 1);   /* NiGHTS' C30A: still #7 */
    CHECK_INT(p.place, 0x06072000u);
    CHECK_INT(p.vec, 7);
    CHECK_INT(p.en_val, 0xFFFFu);
    CHECK_INT(om_l1_sweep_plan(0x06000B00u | 1u, 0x0924FFFFu, 0x0, &f, &p), 1);   /* 06000924:FFFF -> 0914, #7 */
    CHECK_INT(p.status, OM_CHS_ARMED);
    CHECK_INT(p.master, 0x06000914u);
    CHECK_INT(p.opc, 0xC307u);
    CHECK_INT(p.place, 0x06000B00u);

    CHECK_INT(om_l1_sweep_plan(0u | 1u, 0x0914C305u, 0x0, &f, &p), 1);  /* no location: ours */
    CHECK_INT(p.place, OM_RES_BASE);
    CHECK_INT(om_l1_sweep_plan(0x06009800u | 1u, 0x0914C305u, 0x0, &f, &p), 1);   /* the hook's staging: refused, */
    CHECK_INT(p.place, OM_RES_BASE);                                 /* silently ours (the runner reads the place) */
    CHECK_INT(om_l1_sweep_plan(0x060FFF00u | 1u, 0x0914C305u, 0x0, &f, &p), 1);   /* past HWRAM's end */
    CHECK_INT(p.place, OM_RES_BASE);
    CHECK_INT(om_l1_sweep_plan(0x06070000u | 1u, 0x0B00C305u, 0x0, &f, &p), 1);   /* a master outside the dispatcher */
    CHECK_INT(p.status, OM_CHS_ARMED);                               /* under JHL: the standard master */
    CHECK_INT(p.master, 0x06000914u);
    CHECK_INT(om_l1_sweep_plan(0x060C0000u | 3u, 0x0914C305u, 0x0, &f, &p), 1);   /* bit 1: the control, no cheats */
    CHECK_INT(p.status, OM_CHS_OFF);
    CHECK_INT(p.len, 0);
    CHECK_INT(om_l1_sweep_plan(0x060C0000u | 5u, 0x0914C305u, 0x0, &f, &p), 1);   /* bit 2: the canaries */
    CHECK_INT(om_l1_canary_n, OM_L1_CANARIES);
    CHECK_INT(p.place, 0x060C0000u);
    CHECK_INT(om_l1_sweep_plan(0x060C0000u | 1u, 0x0914C305u, 0x0, &f, &p), 1);
    CHECK_INT(om_l1_canary_n, 0);

    /* the CWX sweep: Kai's own place, master, vector and cache */
    CHECK_INT(om_l1_sweep_plan_cwx(0x060C0000u, 0x00914501u, 0x1234, &f, &p), 0);   /* bit 0 clear: off */
    CHECK_INT(om_l1_sweep_plan_cwx(0x060C0000u | 1u, 0x00914501u, 0x1234, &f, &p), 1);   /* cache4 1: 4 codes */
    CHECK_INT(p.status, OM_CHS_ARMED);
    CHECK_INT(p.place, 0x060C0000u);
    CHECK_INT(p.master, 0x06000914u);
    CHECK_INT(p.opc, 0xC305u);
    CHECK_INT(p.vec, 5);
    CHECK_INT(p.ncache, 4);
    CHECK_INT(p.len, OM_CHK_CFG + 4u * 8u + OM_CHK_HDLR);           /* 192: the launch's own block */
    CHECK_INT(p.nboot, 0);
    CHECK_INT(p.en_addr, OM_L1_SWEEP_EN);
    CHECK_INT(p.en_val, (uint16_t)~0x1234u);
    for (i = 0; i < p.ncache; i++) {
        CHECK(p.cache[i].addr >= 0x00200000u && p.cache[i].addr < 0x00300000u);
        CHECK_INT(p.cache[i].cmd, 0x01);
    }
    CHECK_INT(om_l1_canary_n, 0);
    CHECK_INT(om_l1_sweep_plan_cwx(0x060C0000u | 5u, 0x00914501u, 0x1234, &f, &p), 1);   /* bit 2: no canaries */
    CHECK_INT(om_l1_canary_n, 0);
    CHECK_INT(p.place, 0x060C0000u);
    CHECK_INT(om_l1_sweep_plan_cwx(0x0602B308u | 1u, 0x1A2B4A7Du, 0x0, &f, &p), 1);   /* a game master, #10, 125 */
    CHECK_INT(p.status, OM_CHS_ARMED);
    CHECK_INT(p.place, 0x0602B308u);
    CHECK_INT(p.master, 0x0601A2B4u);
    CHECK_INT(p.opc, 0xC30Au);
    CHECK_INT(p.vec, 10);
    CHECK_INT(p.ncache, OM_CH_MAX_ACTIVE);                            /* 4 x 125 is past the cap */
    CHECK_INT(p.len, OM_CHK_MAX);
    CHECK_INT(om_l1_sweep_plan_cwx(0x060A0000u | 1u, 0xB0124508u, 0x0, &f, &p), 1);   /* 0x060B master, cache4 8 */
    CHECK_INT(p.master, 0x060B0124u);
    CHECK_INT(p.ncache, OM_CH_MAX_ACTIVE);
    CHECK_INT(om_l1_sweep_plan_cwx(0u | 1u, 0x00914510u, 0x0, &f, &p), 1);   /* no location: ours, the full cap */
    CHECK_INT(p.status, OM_CHS_ARMED);
    CHECK_INT(p.place, OM_RES_BASE);
    CHECK_INT(p.ncache, OM_CH_MAX_ACTIVE);
    CHECK_INT(om_l1_sweep_plan_cwx(0x06002800u | 1u, 0x00914510u, 0x0, &f, &p), 1);   /* the stub: ours */
    CHECK_INT(p.place, OM_RES_BASE);
    CHECK_INT(om_l1_sweep_plan_cwx(0u | 1u, 0u, 0x0, &f, &p), 1);   /* no master: Kai's default */
    CHECK_INT(p.status, OM_CHS_ARMED);
    CHECK_INT(p.master, OM_CHK_DEF_MASTER);
    CHECK_INT(p.opc, OM_CHK_DEF_OPC);
    CHECK_INT(p.place, OM_RES_BASE);
    CHECK_INT(om_l1_sweep_plan_cwx(0x06001000u | 1u, 0x00914501u, 0x0, &f, &p), 1);   /* the stacks: refused, */
    CHECK_INT(p.status, OM_CHS_NOTSUP);                              /* no silent fallback under CWX */
    CHECK_INT(om_l1_sweep_plan_cwx(0x060C0000u | 3u, 0x00914501u, 0x0, &f, &p), 1);   /* bit 1: the control */
    CHECK_INT(p.status, OM_CHS_OFF);
    CHECK_INT(p.len, 0);
    return th_done("test_l1sweep");
}
