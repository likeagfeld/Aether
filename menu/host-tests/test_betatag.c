/* menu/host-tests/test_betatag.c -- a numbered beta build (tools/sbuild.py -DOM_BETA from manager/release/BETA;
 * this binary is built with -DOM_BETA=7, the Makefile): the startup tag and the build string carry it. BSD-3-Clause. */
#include "th.h"
#include "uifont.h"
#include "version.h"

/* every character of a tag line is drawn by the tag's face (vertag.c: label8, a subset face): none left blank */
static void drawable(const char *line)
{
    const char *s = line;
    int i;
    while ((i = om_uf_next(&s)) >= 0) {
        const om_glyph *g = &om_face_label8.g[i];
        if (s[-1] == ' ') continue;
        if (!(g->w > 0 && g->h > 0)) printf("'%c' in \"%s\" has no label8 glyph\n", s[-1], line);
        CHECK(g->w > 0 && g->h > 0);
    }
}

int main(void)
{
    drawable(OM_VERSION_TAG);
    drawable(OM_VERSION_LINE2_WIDEST);
    CHECK_STR(OM_VERSION_TAG, "FARKUS & RUDGER");                        /* the tag's first line: who */
    CHECK_STR(OM_VERSION_LINE2, VIBEMENU_VERSION " BETA 7");              /* its second: this build */
    CHECK_STR(OM_BUILD_STRING, "Aether " VIBEMENU_VERSION " dev beta7");   /* after the build id: every reader of
                                                                           * "Aether <ver> <sha>" still matches */
    CHECK_STR(OM_VERSION_LINE2_WIDEST, VIBEMENU_VERSION " BETA 99");
    CHECK_STR(OM_VERSION_TAG2, OM_VERSION_LINE2);                         /* no testers' build: no TEST */
    return th_done("test_betatag");
}
