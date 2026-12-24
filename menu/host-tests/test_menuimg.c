/* menu/host-tests/test_menuimg.c -- where Aether's own image is (menu/src/menuimg.h): /aether/Aether.iso when present
 * (launched from another menu, which owns /autoboot.iso), else /autoboot.iso. BSD-3-Clause. */
#include "th.h"
#include "menuimg.h"

static int s_alt, s_main;
static int has(const char *p)
{
    return (s_alt && !strcmp(p, "/aether/Aether.iso")) || (s_main && !strcmp(p, "/autoboot.iso"));
}

static int s_asked, s_other;
static int has_counted(const char *p)
{
    s_asked++;
    if (strcmp(p, "/aether/Aether.iso")) s_other++;
    return has(p);
}

int main(void)
{
    s_alt = 0; s_main = 0; CHECK_STR(om_menu_image(has), "/autoboot.iso");       /* neither: the main path, as before */
    s_alt = 0; s_main = 1; CHECK_STR(om_menu_image(has), "/autoboot.iso");
    s_alt = 1; s_main = 0; CHECK_STR(om_menu_image(has), "/aether/Aether.iso");
    s_alt = 1; s_main = 1; CHECK_STR(om_menu_image(has), "/aether/Aether.iso");  /* the other menu's autoboot.iso */
    CHECK_STR(OM_IMG_ALT + 1, "aether/Aether.iso");                              /* relative to the card's root */
    CHECK_STR(OM_IMG_MAIN + 1, "autoboot.iso");

    /* the one-time saves note (folders.c): due only when it was not shown yet and Aether's image is the other-menu one.
     * The start-up pays one path check for it, for /aether/Aether.iso alone; none once the note was shown, and none
     * on the quick return to a room after an online game (the call is held there: the note waits for the next start) */
    s_alt = 1; s_main = 1; s_asked = 0; s_other = 0;
    CHECK_INT(om_img_note_due(0, 0, has_counted), 1); CHECK_INT(s_asked, 1); CHECK_INT(s_other, 0);
    s_alt = 0; s_asked = 0;
    CHECK_INT(om_img_note_due(0, 0, has_counted), 0); CHECK_INT(s_asked, 1); CHECK_INT(s_other, 0);   /* the main menu */
    s_alt = 1; s_asked = 0;
    CHECK_INT(om_img_note_due(1, 0, has_counted), 0); CHECK_INT(s_asked, 0);                          /* shown before */
    CHECK_INT(om_img_note_due(0, 1, has_counted), 0); CHECK_INT(s_asked, 0);                          /* a room's return */
    CHECK_INT(om_img_note_due(1, 1, has_counted), 0); CHECK_INT(s_asked, 0);
    printf("test_menuimg: %d passed, %d failed\n", th_pass, th_fail);
    return th_fail || !th_pass;
}
