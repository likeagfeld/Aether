/* menu/host-tests/test_onatsync.c -- Aether Online: AT, then ATZ, each until OK, before the dial. BSD-3-Clause. */
#include <string.h>
#include "th.h"
#include "onatsync.h"

static om_atsync s;
static const char *cmd;
static int step(uint32_t t, int ok) { return om_atsync_step(&s, t, ok, &cmd); }
static int is(const char *want) { return want ? cmd && !strcmp(cmd, want) : !cmd; }

int main(void)
{
    uint32_t t;
    int n;
    /* a modem that answers at once: AT, its OK, ATZ, its OK, ready */
    om_atsync_begin(&s, 100);
    CHECK_INT(step(100, 0), OM_ATS_WAIT); CHECK(is("AT"));
    CHECK_INT(step(117, 0), OM_ATS_WAIT); CHECK(is(0));
    CHECK_INT(step(133, 1), OM_ATS_WAIT); CHECK(is("ATZ"));
    CHECK_INT(step(150, 0), OM_ATS_WAIT); CHECK(is(0));
    CHECK_INT(step(500, 1), OM_ATS_READY); CHECK(is(0));
    CHECK_INT(step(517, 0), OM_ATS_READY);                       /* stays ready */
    /* silent for 3.5 s after a hang-up: AT again every second, then on */
    om_atsync_begin(&s, 0);
    for (n = 0, t = 0; t < 3500; t += 17) { CHECK_INT(step(t, 0), OM_ATS_WAIT); n += is("AT"); }
    CHECK_INT(n, 4);                                             /* 0, ~1.0, ~2.0, ~3.0 s */
    CHECK_INT(step(t, 1), OM_ATS_WAIT); CHECK(is("ATZ"));
    /* ATZ unanswered: sent again every 2 s */
    for (n = 0, t += 17; t < 7000; t += 17) { CHECK_INT(step(t, 0), OM_ATS_WAIT); n += is("ATZ"); }
    CHECK(n >= 1);
    CHECK_INT(step(t, 1), OM_ATS_READY);
    /* never answers: late at OM_ATS_TOTAL_MS, never earlier, and stays late */
    om_atsync_begin(&s, 0xFFFFF000u);                            /* across the clock's wrap */
    for (t = 0; t < OM_ATS_TOTAL_MS; t += 17) CHECK_INT(step(0xFFFFF000u + t, 0), OM_ATS_WAIT);
    CHECK_INT(step(0xFFFFF000u + OM_ATS_TOTAL_MS, 0), OM_ATS_LATE); CHECK(is(0));
    CHECK_INT(step(0xFFFFF000u + OM_ATS_TOTAL_MS + 17, 1), OM_ATS_LATE);
    return th_done("test_onatsync");
}
