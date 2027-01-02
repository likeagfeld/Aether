/* menu/launcher/lpace.c -- the eye kept moving while a launch works, see lseqparts.h. BSD-3-Clause. */
#include "lseqparts.h"
#include "lgap.h"
#include "satiator.h"
#include "yield.h"

#define TVSTAT ((volatile uint16_t *)0x25F80004u)
#define VBLANK 0x0008u

static uint8_t s_pacing;                                /* the pump's own card commands never re-enter it */
static int may_pace(void) { return om_lg_on && om_lui_ok && !s_pacing; }

void pace(void)
{
    if (!may_pace()) return;
    s_pacing = 1;
    if (om_yield_wr) om_lg_pump(0);
    else om_lg_pace();
    s_pacing = 0;
}

static void pace_listing(void)
{   /* inside a directory listing: a frame, no card command */
    if (!may_pace()) return;
    s_pacing = 1;
    om_lg_pump(0);
    s_pacing = 0;
}

/* the waits for the card (satiator.h s_wait_fn): the eye decodes in slices that end when it answers */
static void pace_wait(volatile uint16_t *hirq, uint16_t bit)
{
    if (!may_pace()) return;
    s_pacing = 1;
    (void)om_lg_busy(hirq, bit);
    s_pacing = 0;
}

void pace_hooks(int on)
{
    om_yield_fn = on ? pace : 0;
    om_yield_draw_fn = on ? pace_listing : 0;
    s_wait_fn = on ? pace_wait : 0;
}

/* until the V-blank, 20 ms at most */
static void rest(void)
{
    uint32_t t0;
    if (om_lg_on && om_lui_ok && !s_pacing && !(*TVSTAT & VBLANK) && om_lg_preloaded()) {
        s_pacing = 1;
        t0 = om_lclock_us();
        while (!(*TVSTAT & VBLANK) && om_lclock_us() - t0 < 20000u) (void)om_lg_busy(TVSTAT, VBLANK);
        s_pacing = 0;
        if (*TVSTAT & VBLANK) return;
    }
    om_lgap();
}

void gap_beat(void)
{
    static const char spin[4][2] = { "|", "/", "-", "\\" };
    static uint32_t at;
    pace();                                             /* before the rest: the next chunk follows the V-blank */
    rest();
    (void)om_lclock_us();                               /* the swap's clock sees every wrap of the counter */
    if (!om_lg_on && !om_rt_on) om_txt_puts(0, 22, spin[at++ & 3u], 0);
}
