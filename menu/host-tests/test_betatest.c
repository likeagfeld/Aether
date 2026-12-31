/* menu/host-tests/test_betatest.c -- a testers' build of a beta (OM_BETA=8 OM_BETA_TEST=1, tools/sbuild.py): the startup
 * tag says TEST; the build string, which the Card Manager reads, is the beta's own. BSD-3-Clause. */
#include "th.h"
#include "uifont.h"
#include "version.h"

int main(void)
{
    const char *s = OM_VERSION_TAG2;
    int i;
    CHECK_STR(OM_VERSION_TAG2, VIBEMENU_VERSION " BETA 8 TEST");
    CHECK_STR(OM_VERSION_LINE2, VIBEMENU_VERSION " BETA 8");               /* the About panel's narrow slot */
    CHECK_STR(OM_BUILD_STRING, "Aether " VIBEMENU_VERSION " dev beta8");
    while ((i = om_uf_next(&s)) >= 0)                                      /* every letter is in the tag's face */
        CHECK(s[-1] == ' ' || (om_face_label8.g[i].w > 0 && om_face_label8.g[i].h > 0));
    CHECK(om_uf_width_tracked(&om_face_label8, OM_VERSION_TAG2, 0) <= om_uf_width_tracked(&om_face_label8, OM_VERSION_TAG, 0));
    return th_done("test_betatest");
}
