/* menu/app/online.c -- see online.h. The disc read is popup.c's (om_disc_load). BSD-3-Clause. */
#include <string.h>
#include "sgl.h"
#include "omlayout.h"
#include "om_fmt.h"
#include "online.h"
#include "popup.h"

/* .data (a non-zero initializer: a zero one would go to .bss, outside 0.BIN): sbuild finds the word by its symbol and
 * writes this build's ONLINE.BIN CRC there; the placeholder itself never matches */
volatile uint32_t om_online_crc __attribute__((used)) = OM_ON_CRC_UNSET;

#define HDR ((const om_on_hdr *)OM_LW_ONLINE)
om_on_keep om_online_keep;                 /* onabi.h: the call across a launch */
om_browse_fill_fn om_online_fill;          /* onabi.h: Change game's list */
static uint8_t s_open;
static uint32_t s_flags;

static int img_ok(void)
{
    const om_on_hdr *h = HDR;
    if (om_online_crc == OM_ON_CRC_UNSET || memcmp(h->magic, OM_ON_MAGIC, 8) || h->version != OM_ON_VERSION ||
        h->img_len < sizeof *h || h->bss_start < OM_LW_ONLINE + h->img_len || h->bss_end < h->bss_start ||
        h->bss_end > OM_LW_ONLINE + OM_LW_ONLINE_MAX)
        return 0;
    return om_crc32(0, (const void *)OM_CT(OM_LW_ONLINE), h->img_len) == om_online_crc;
}

int om_online_open(uint8_t *scratch)
{
    int rc;
    if (s_open) return 0;
    if (!img_ok()) {
        if ((rc = om_disc_load(scratch, OM_ON_ISO_NAME, OM_LW_ONLINE, OM_LW_ONLINE_MAX)) != 0) return rc;
        if (!img_ok()) return OM_POP_E_BUILD;
    }
    memset((void *)OM_CT(HDR->bss_start), 0, HDR->bss_end - HDR->bss_start);
    slCashPurge();
    if ((rc = HDR->init()) < 0) return rc;
    s_open = 1;
    s_flags = 0;
    return 0;
}

uint32_t om_online_flags(void) { return s_flags; }   /* 0 while not open (open and reload zero it) */

uint32_t om_online_tick(uint32_t frame)
{
    if (s_flags & OM_ON_F_ON) s_flags = HDR->tick(frame);
    return s_flags;
}

uint32_t om_online_press(uint16_t press, uint16_t rep)
{
    if (!s_open) return 0;
    return s_flags = HDR->press(press, rep);
}

void om_online_draw(const om_style *s, uint16_t vis, uint32_t frame)
{
    if (s_flags & (OM_ON_F_SCREEN | OM_ON_F_CHIP)) HDR->draw(s, vis, frame);   /* a screen, or the library's chip */
}

const char *om_online_badge(void) { return s_open ? HDR->badge() : "OFF"; }

uint32_t om_online_launch(uint8_t kind)
{   /* s_flags is 0 while not open; offline there is no call to keep (nothing for prelaunch to do) */
    return s_flags & OM_ON_F_ON ? (s_flags = HDR->launch(kind)) : OM_ON_F_LAUNCH;
}

int om_online_reload(uint8_t *scratch)
{
    if (!s_open) return 0;
    s_open = 0;
    s_flags = 0;                                           /* nothing ticks a copy that failed to come back */
    return om_online_open(scratch);
}
