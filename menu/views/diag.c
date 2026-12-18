/* menu/views/diag.c -- see diag.h: the menu's half of the diagnostics screen, the last loading run's counters. The
 * screen itself is DIAG.BIN's (menu/pop/pdiag.c), which reads them by symbol. BSD-3-Clause. */
#include "diag.h"

om_diag_load g_om_diag_load;

void om_diag_record_load(const om_load_out *out)
{
    g_om_diag_load.have = 1;
    g_om_diag_load.bg_late = out->bg_late;
    g_om_diag_load.bg_wraps = out->bg_wraps;
    g_om_diag_load.bg_frames = out->bg_frames;
    g_om_diag_load.bg_rc = out->bg_rc;
}
