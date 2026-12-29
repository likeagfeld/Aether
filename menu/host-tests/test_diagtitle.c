/* menu/host-tests/test_diagtitle.c -- the diagnostics screen's title names its page (pdiag.h). BSD-3-Clause. */
#include "th.h"
#include "pdiag.h"

int main(void)
{
    char line[40];
    diag_title(line, 0);
    CHECK_STR(line, "AETHER DIAGNOSTICS  PAGE 1/3");
    diag_title(line, DIAG_LAST_PAGE);
    CHECK_STR(line, "AETHER DIAGNOSTICS  PAGE 3/3");
    return th_done("test_diagtitle");
}
