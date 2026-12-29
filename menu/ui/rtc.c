/* menu/ui/rtc.c -- the SMPC RTC once a second, through SGL's slGetStatus: a raw INTBACK would collide with SGL's own
 * for the pads. A bad RTC byte shows --:-- and is in om_rtc_rc(); STE = 0 is no error. BSD-3-Clause. */
#include "sgl.h"
#include "rtc.h"

#define OM_RTC_IS_BCD 1             /* confirmed: SGL mirrors OREG4-7 raw BCD (sglH03.o _slGetSmpcStatus) */
#define OM_RTC_SETTLE 2             /* frames from an accepted request to valid data (ST-238-R1 slGetStatus remarks) */

static uint16_t s_frames = 59;
static uint8_t s_pending, s_have;
static int s_rc;
static om_clock s_last;

int om_rtc_rc(void) { return s_rc; }

int om_rtc_tick(om_clock *out)
{
    om_clock c;
    int rc;
    if (s_pending) {
        if (--s_pending)
            return 0;
        rc = om_clock_from_rtc(Smpc_Status->cond, Smpc_Status->rtc.hour, Smpc_Status->rtc.minute, OM_RTC_IS_BCD, &c);
        if (!s_have || rc != s_rc || c.valid != s_last.valid || c.hour != s_last.hour || c.minute != s_last.minute) {
            s_last = c;
            s_rc = rc;
            s_have = 1;
            *out = c;
            return 1;
        }
        return 0;
    }
    if (++s_frames >= 60) {
        /* OK is 0, NG is -1: SGL's semaphore is held (SL_DEF.H:63-64), so never `if (slGetStatus())` */
        if (slGetStatus() == OK) { s_frames = 0; s_pending = OM_RTC_SETTLE; }
        else s_frames = 59;         /* semaphore busy: retry next frame */
    }
    return 0;
}
