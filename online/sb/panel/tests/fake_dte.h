/* sbdte.c's order for the tests of main.c's and lobby/main.c's calls, on one speed (test_dte.py tests the real one).
 * The test defines MODEM_DCD(). */
#include "sbdte.h"

static dte_t g_dte;
static int dte_reports;
uint8_t dte_held(dte_t *d) { return d->div = LINK_MODEM; }
void dte_report(const dte_t *d) { (void)d; dte_reports++; }
bool dte_reattach(dte_t *d, int (*hello)(void))
{
    int r = 0;
    for (d->tries = 1; d->tries <= 2 && !(r = hello()); d->tries++) {}
    return r > 0;
}
void dte_drop(dte_t *d, void (*hang_up)(void)) { (void)d; if (MODEM_DCD()) hang_up(); }
bool dte_dial(dte_t *d, bool (*open)(uint8_t div)) { d->tries = 0; return open(LINK_MODEM); }
void dte_dialled(dte_t *d, bool answered) { if (answered) dte_report(d); else d->slow = 1; }
