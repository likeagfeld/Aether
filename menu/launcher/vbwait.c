/* menu/launcher/vbwait.c -- see vbwait.h. Moved from vdp2txt.c. The wait is bounded in time on the SH7604 FRC
 * (frcgap.h: OM_FRCGAP_MAX_US, or its poll cap), as lgap.c's gap is: with the display off TVSTAT's VBLANK does not
 * toggle (HWF-76 (c), lseq.c), and the old bound of 2 x 2,000,000 TVSTAT polls took seconds a call, so a cap counted
 * in these waits (jhboot.c OM_BOOT_FRAMES, cdblk.c's) ran for many minutes: the step-9 return hang's black screen
 * (2026-12-10). FRC and TCR as lgap.c reads them. BSD-3-Clause. */
#include <stdint.h>
#include "frcgap.h"
#include "vbwait.h"

#ifdef VBWAIT_HOST_TEST
uint16_t om_vbw_tvstat(void);                                       /* host tests: the registers modelled */
uint16_t om_vbw_frc(void);
uint8_t om_vbw_tcr(void);
#define TVSTAT_RD() om_vbw_tvstat()
#define FRC_RD()    om_vbw_frc()
#define TCR_RD()    om_vbw_tcr()
#else
#define TVSTAT_RD() (*(volatile uint16_t *)0x25F80004u)            /* TVSTAT (HWF-09) */
static uint16_t frc_rd(void)
{
    uint8_t hi = *(volatile uint8_t *)0xFFFFFE12;                   /* FRC, high byte first (lgap.c) */
    uint8_t lo = *(volatile uint8_t *)0xFFFFFE13;
    return (uint16_t)((hi << 8) | lo);
}
#define FRC_RD()    frc_rd()
#define TCR_RD()    (*(volatile uint8_t *)0xFFFFFE16)
#endif

void om_txt_wait_vblank(void)
{
    static const uint32_t div[4] = { 8, 32, 128, 128 };
    om_frcgap g;
    om_frcgap_start_us(&g, FRC_RD(), 10000u * div[TCR_RD() & 3u] * 1000u / 26874u,    /* us10k, as lgap.c */
                       (TVSTAT_RD() & 0x0001) ? OM_VBWAIT_PAL_US : OM_VBWAIT_NTSC_US);  /* one field: TVSTAT bit 0 PAL */
    while (TVSTAT_RD() & 0x0008)                                    /* TVSTAT bit3 VBLANK (HWF-10): out of this one */
        if (om_frcgap_step(&g, FRC_RD())) return;
    while (!(TVSTAT_RD() & 0x0008))                                 /* then into the next */
        if (om_frcgap_step(&g, FRC_RD())) return;
}
