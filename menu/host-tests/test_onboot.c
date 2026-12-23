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
    /* the quick boot (review 2026-12-22, the owner's rule): only a room's return, with a sign from this power-on */
    {
        static const struct { int ob, warm, kept, quick; } t[] = {
            { OM_OB_BACK, 1, 1, 1 },                       /* a room's game, warm return, the call held */
            { OM_OB_BACK, 1, 0, 1 },                       /* ... the call lost in the game */
            { OM_OB_BACK, 0, 1, 1 },                       /* ... through the BIOS (the fallback, the Reset): no mark */
            { OM_OB_BACK, 0, 0, 0 },                       /* a power-on, ret=1 left by a switch-off inside the game */
            { OM_OB_NONE, 1, 0, 0 }, { OM_OB_NONE, 1, 1, 0 },   /* a solo game's return */
            { OM_OB_AUTO, 1, 0, 0 }, { OM_OB_AUTO, 1, 1, 0 },   /* ... with "Go online at start" */
            { OM_OB_NONE, 0, 1, 0 }, { OM_OB_AUTO, 0, 1, 0 },
            { OM_OB_NONE, 0, 0, 0 }, { OM_OB_AUTO, 0, 0, 0 } }; /* a power-on */
        unsigned i;
        for (i = 0; i < sizeof t / sizeof t[0]; i++)
            CHECK_INT(om_boot_quick(t[i].ob, t[i].warm, t[i].kept), t[i].quick);
        /* and through the file: the stale ret=1 on a cold start, then a solo return after it was cleared */
        CHECK_INT(om_boot_quick(boot("at_start=1\npop_all=0\nret=1\n", 0, &clear), 0, 0), 0);
        CHECK_INT(om_boot_quick(boot("at_start=1\npop_all=0\nret=0\n", 0, &clear), 1, 0), 0);
        CHECK_INT(om_boot_min_ui(0, 0), 240);              /* 4.0 s at 59.94 and at 50 Hz */
        CHECK_INT(om_boot_min_ui(0, 1), 200);
        CHECK_INT(om_boot_min_ui(1, 0), 24);
        CHECK_INT(om_boot_min_ui(1, 1), 24);
    }
    return th_done("test_onboot");
}
