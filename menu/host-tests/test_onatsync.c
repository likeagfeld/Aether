/* menu/host-tests/test_onatsync.c -- Aether Online: AT, then ATZ, each until OK, then ATI0, before the dial; AT alone at
 * a new divisor. BSD-3-Clause. */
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
    /* a modem that answers at once: AT, its OK, ATZ, its OK, ATI0, its OK, ready */
    om_atsync_begin(&s, 100);
    CHECK_INT(step(100, 0), OM_ATS_WAIT); CHECK(is("AT")); CHECK(!om_atsync_ati(&s));
    CHECK_INT(step(117, 0), OM_ATS_WAIT); CHECK(is(0));
    CHECK_INT(step(133, OM_ATS_ERROR), OM_ATS_WAIT); CHECK(is(0));      /* ERROR answers ATI0 only */
    CHECK_INT(step(140, OM_ATS_OK), OM_ATS_WAIT); CHECK(is("ATZ"));
    CHECK_INT(step(150, 0), OM_ATS_WAIT); CHECK(is(0)); CHECK(!om_atsync_ati(&s));
    CHECK_INT(step(500, OM_ATS_OK), OM_ATS_WAIT); CHECK(is("ATI0")); CHECK(om_atsync_ati(&s));
    CHECK_INT(step(517, 0), OM_ATS_WAIT); CHECK(is(0));
    CHECK_INT(step(533, OM_ATS_OK), OM_ATS_READY); CHECK(is(0)); CHECK(!om_atsync_ati(&s));
    CHECK_INT(step(550, 0), OM_ATS_READY);                       /* stays ready */
    /* ATI0 answered ERROR, or not at all: ready, never resent, never late */
    om_atsync_begin(&s, 0);
    step(0, 0); step(17, OM_ATS_OK); step(33, OM_ATS_OK); CHECK(is("ATI0"));
    CHECK_INT(step(50, OM_ATS_ERROR), OM_ATS_READY);
    om_atsync_begin(&s, 11000);                                  /* ATI0 sent just before OM_ATS_TOTAL_MS */
    step(11000, 0); step(11900, OM_ATS_OK); step(11950, OM_ATS_OK); CHECK(is("ATI0"));
    for (n = 0, t = 11967; t < 11950 + OM_ATS_ATI_MS; t += 17) { CHECK_INT(step(t, 0), OM_ATS_WAIT); n += !is(0); }
    CHECK_INT(n, 0);
    CHECK_INT(step(11950 + OM_ATS_ATI_MS, 0), OM_ATS_READY);
    /* a new divisor: AT until OK, nothing else, late after OM_ATS_RATE_MS */
    om_atsync_begin_at(&s, 1000);
    CHECK_INT(step(1000, 0), OM_ATS_WAIT); CHECK(is("AT"));
    CHECK_INT(step(1100, OM_ATS_OK), OM_ATS_READY); CHECK(is(0));
    om_atsync_begin_at(&s, 0);
    for (n = 0, t = 0; t < OM_ATS_RATE_MS; t += 17) { CHECK_INT(step(t, 0), OM_ATS_WAIT); n += is("AT"); }
    CHECK_INT(n, 3);
    CHECK_INT(step(OM_ATS_RATE_MS, 0), OM_ATS_LATE);
    /* silent for 3.5 s after a hang-up: AT again every second, then on */
    om_atsync_begin(&s, 0);
    for (n = 0, t = 0; t < 3500; t += 17) { CHECK_INT(step(t, 0), OM_ATS_WAIT); n += is("AT"); }
    CHECK_INT(n, 4);                                             /* 0, ~1.0, ~2.0, ~3.0 s */
    CHECK_INT(step(t, 1), OM_ATS_WAIT); CHECK(is("ATZ"));
    /* ATZ unanswered: sent again every 2 s */
    for (n = 0, t += 17; t < 7000; t += 17) { CHECK_INT(step(t, 0), OM_ATS_WAIT); n += is("ATZ"); }
    CHECK(n >= 1);
    CHECK_INT(step(t, 1), OM_ATS_WAIT); CHECK(is("ATI0"));
    CHECK_INT(step(t + 17, 1), OM_ATS_READY);
    /* never answers: late at OM_ATS_TOTAL_MS, never earlier, and stays late */
    om_atsync_begin(&s, 0xFFFFF000u);                            /* across the clock's wrap */
    for (t = 0; t < OM_ATS_TOTAL_MS; t += 17) CHECK_INT(step(0xFFFFF000u + t, 0), OM_ATS_WAIT);
    CHECK_INT(step(0xFFFFF000u + OM_ATS_TOTAL_MS, 0), OM_ATS_LATE); CHECK(is(0));
    CHECK_INT(step(0xFFFFF000u + OM_ATS_TOTAL_MS + 17, 1), OM_ATS_LATE);
    return th_done("test_onatsync");
}
