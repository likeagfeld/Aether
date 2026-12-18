/* menu/host-tests/test_stall.c -- the hang watchdog's rule and lines (hardware 2026-11-25: the menu froze in the Cheats
 * popup and in Settings with no trace; menu/app/hang.h shows a stalled frame beat). BSD-3-Clause. */
#include "th.h"
#include "stall.h"

int main(void)
{
    om_stall s;
    char l[41];
    const uint32_t hang[3] = { 0x060176A4u, 0x06017668u, 0x060FF9C8u }, exc[4] = { 9, 0x0601776Cu, 1, 0x060176D8u };
    uint32_t i, shows = 0, hints = 0, beat = 7;
    int ev;
    memset(&s, 0, sizeof s);
    for (i = 0; i < 1000u; i++)                                   /* a live menu: the beat moves every V-blank */
        CHECK_INT(om_stall_step(&s, ++beat, 0), OM_STALL_NONE);
    for (i = 1; i < OM_STALL_VB; i++)                             /* a slow frame: 239 V-blanks, nothing shown */
        CHECK_INT(om_stall_step(&s, beat, 0), OM_STALL_NONE);
    CHECK_INT(om_stall_step(&s, ++beat, 0), OM_STALL_NONE);
    for (i = 1; i <= 5000u; i++)                                  /* a hang: shown once, at the 240th V-blank */
        if (om_stall_step(&s, beat, 0) == OM_STALL_SHOW) { shows++; CHECK_INT(i, OM_STALL_VB); }
    CHECK_INT(shows, 1);
    CHECK_INT(om_stall_step(&s, ++beat, 0), OM_STALL_CLEAR);     /* it moved again: the lines go */
    CHECK_INT(om_stall_step(&s, ++beat, 0), OM_STALL_NONE);

    /* hardware 2026-11-27 (477 GB card, FW163): no timeout, the longest command ~2.5 s. Time inside a Satiator command
     * is the card's, not a hang: three 2.5 s commands in one frame (450 V-blanks with the beat still, 6 between them)
     * show only the card-busy hint, once per command from its 45th V-blank, gone once it answers -- never the HANG */
    shows = 0;
    for (i = 0; i < 3u; i++) {
        uint32_t k;
        for (k = 1; k <= 150u; k++) {
            ev = om_stall_step(&s, beat, 1);
            if (ev == OM_STALL_HINT) { hints++; CHECK_INT(k, OM_STALL_HINT_VB); }
            if (ev == OM_STALL_SHOW) shows++;
        }
        CHECK_INT(om_stall_step(&s, beat, 0), OM_STALL_UNHINT);
        for (k = 0; k < 5u; k++) CHECK_INT(om_stall_step(&s, beat, 0), OM_STALL_NONE);
    }
    CHECK_INT(hints, 3);
    CHECK_INT(shows, 0);
    CHECK_INT(om_stall_step(&s, ++beat, 0), OM_STALL_NONE);      /* nothing shown now: the frame clears nothing */
    for (i = 0; i < 60u; i++) om_stall_step(&s, beat, 1);         /* a hint showing when the frame comes: it goes */
    CHECK_INT(om_stall_step(&s, ++beat, 0), OM_STALL_UNHINT);
    /* one command 20 s long (a timeout is ~28 s): the HANG, at its 1,200th V-blank, over the hint */
    shows = 0;
    for (i = 1; i <= 1500u; i++)
        if (om_stall_step(&s, beat, 1) == OM_STALL_SHOW) { shows++; CHECK_INT(i, OM_STALL_BUSY_VB); }
    CHECK_INT(shows, 1);
    CHECK_INT(om_stall_step(&s, beat, 0), OM_STALL_NONE);        /* the HANG stays until the beat moves */
    CHECK_INT(om_stall_step(&s, ++beat, 0), OM_STALL_CLEAR);
    /* the CPU's own time still counts: a loop of quick commands (1 V-blank busy in 4) with no frame shows the HANG
     * after 240 V-blanks of its own, and a timeout that ends a long wait leaves the count where it was */
    shows = 0;
    for (i = 1; i <= 4000u; i++)
        if (om_stall_step(&s, beat, (i & 3u) == 0) == OM_STALL_SHOW) { shows++; CHECK_INT(i, OM_STALL_VB + (OM_STALL_VB - 1u) / 3u); }   /* the 240th idle one */
    CHECK_INT(shows, 1);
    CHECK_INT(om_stall_step(&s, ++beat, 0), OM_STALL_CLEAR);
    for (i = 0; i < 200u; i++) CHECK_INT(om_stall_step(&s, beat, 0), OM_STALL_NONE);
    for (i = 0; i < 1000u; i++) om_stall_step(&s, beat, 1);        /* 1,000 V-blanks in one wait, then it times out */
    for (i = 1; i < 40u; i++) CHECK_INT(om_stall_step(&s, beat, 0), i == 1 ? OM_STALL_UNHINT : OM_STALL_NONE);
    CHECK_INT(om_stall_step(&s, beat, 0), OM_STALL_SHOW);         /* 200 + 40 V-blanks of the CPU's own */

    memset(&s, 0, sizeof s);
    s.beat = 0xFFFFFFFFu;
    CHECK_INT(om_stall_step(&s, 0, 0), OM_STALL_NONE);           /* the beat wraps: a move, not a stall */
    om_stall_hex(l, "HANG", hang, 3);
    CHECK_STR(l, "HANG 060176A4 06017668 060FF9C8");
    om_stall_hex(l, "EXC", exc, 4);
    CHECK_STR(l, "EXC 00000009 0601776C 00000001 060176D8");
    CHECK(strlen(l) <= 40u);
    om_stall_hex(l, "SP", hang + 2, 1);
    CHECK_STR(l, "SP 060FF9C8");
    printf("test_stall: %d passed, %d failed\n", th_pass, th_fail);
    return th_fail || !th_pass;
}
