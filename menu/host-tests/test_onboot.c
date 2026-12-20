/* menu/host-tests/test_onboot.c -- the boot's Online start (onboot.h, folders.c's boot block). Going online is the
 * user's choice (user, 2026-12-10): a power-on dials only with Online settings' "Go online at start" (ONLINE.INI
 * at_start=1); the boot after a room's game (ret=1) re-attaches to the kept call and clears ret; DEBUG.INI (our test
 * cards and kit, never written by anything users get: tools/tests/test_no_auto_online.py) goes online at once. No
 * ONLINE.INI and no DEBUG.INI: nothing is dialled. BSD-3-Clause. */
#include <string.h>
#include "th.h"
#include "onboot.h"

static int boot(const char *ini, int debug, int *clear)
{
    *clear = -1;
    return om_onboot(ini, ini ? (uint32_t)strlen(ini) : 0u, ini != 0, debug, clear);
}

int main(void)
{
    int clear;
    CHECK_INT(boot(NULL, 0, &clear), OM_OB_NONE);                              /* a new card: no ONLINE.INI */
    CHECK_INT(clear, 0);
    CHECK_INT(boot("at_start=0\npop_all=0\n", 0, &clear), OM_OB_NONE);        /* the menu's default choices */
    CHECK_INT(boot("at_start=0\npop_all=1\nret=0\n", 0, &clear), OM_OB_NONE);
    CHECK_INT(boot("at_start=1\npop_all=0\n", 0, &clear), OM_OB_AUTO);        /* the user's "Go online at start" */
    CHECK_INT(clear, 0);
    CHECK_INT(boot("at_start=0\npop_all=0\nret=1\n", 0, &clear), OM_OB_BACK); /* back from a room's game */
    CHECK_INT(clear, 1);                                                       /* ret=1 is read once */
    CHECK_INT(boot("at_start=1\npop_all=0\nret=1\n", 0, &clear), OM_OB_BACK);
    CHECK_INT(boot(NULL, 1, &clear), OM_OB_AUTO);                              /* DEBUG.INI: a test card */
    CHECK_INT(boot("at_start=0\npop_all=0\n", 1, &clear), OM_OB_AUTO);
    CHECK_INT(boot("at_start", 0, &clear), OM_OB_NONE);                        /* short or garbled: nothing */
    CHECK_INT(boot("xxxxxxxxx1\n", 0, &clear), OM_OB_AUTO);                    /* byte 9, as the boot always read it */
    /* the warm return's mark: the magic and its complement, nothing else (zeroed or 0xFF RAM, half a mark) */
    CHECK_INT(om_warm_mark(0x4F4D5752u, ~0x4F4D5752u), 1);
    CHECK_INT(om_warm_mark(0, 0), 0);
    CHECK_INT(om_warm_mark(0xFFFFFFFFu, 0xFFFFFFFFu), 0);
    CHECK_INT(om_warm_mark(0x4F4D5752u, 0), 0);
    CHECK_INT(om_warm_mark(0x4F4D5752u, 0x4F4D5752u), 0);
    return th_done("test_onboot");
}
