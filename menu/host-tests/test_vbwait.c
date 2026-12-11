/* menu/host-tests/test_vbwait.c -- the launcher's V-blank wait (vbwait.c) over a model of TVSTAT and the SH7604 FRC
 * (VBWAIT_HOST_TEST). Step-9 return hang (2026-12-10): the launcher turns the display off before the JHL boot
 * (lseq.c), with the display off TVSTAT's VBLANK bit does not toggle (HWF-76 (c), lseq.c's comment), and each wait then
 * ran its two 2,000,000-poll caps: the boot loop's "30 s" cap of 1800 waits became many minutes, a black screen. The
 * wait is bounded in time on the FRC (frcgap.h: 40 ms, or its poll cap). BSD-3-Clause. */
#include "th.h"
#include "vbwait.h"
#include "frcgap.h"

static int s_mode;                        /* 0: VBLANK toggles every s_half polls; 1: stuck low (display off) */
static uint32_t s_polls, s_half = 300;
static uint16_t s_frc;
uint16_t om_vbw_tvstat(void)
{
    s_polls++;
    if (s_mode == 1) return 0;
    return (uint16_t)(((s_polls / s_half) & 1u) ? 0x0008u : 0u);
}
uint16_t om_vbw_frc(void) { s_frc = (uint16_t)(s_frc + 30u); return s_frc; }  /* 30 ticks a poll, ~9 us at clock/8 */
uint8_t om_vbw_tcr(void) { return 0; }                                        /* clock/8 */

int main(void)
{
    uint32_t us;
    /* the display on: the wait ends at the next rising VBLANK edge, long before any bound */
    s_mode = 0; s_polls = 0;
    om_txt_wait_vblank();
    CHECK(s_polls > 0 && s_polls <= 3 * s_half);
    /* the display off: VBLANK never rises; the wait ends on the FRC's 40 ms, never millions of polls */
    s_mode = 1; s_polls = 0; s_frc = 0;
    om_txt_wait_vblank();
    us = s_polls * 30u * 2976u / 10000u;                   /* FRC ticks -> us at clock/8 (frcgap.h us10k 2,976) */
    CHECK(us >= OM_FRCGAP_MAX_US);
    CHECK(us <= OM_FRCGAP_MAX_US + 100u);                  /* RED before: 4,000,000 polls (~36 s of FRC here) */
    CHECK(s_polls < 20000u);
    printf("test_vbwait: display off: %u polls, %u us\n", (unsigned)s_polls, (unsigned)us);
    return th_done("test_vbwait");
}
