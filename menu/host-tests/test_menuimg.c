/* menu/host-tests/test_menuimg.c -- where Aether's own image is (menu/src/menuimg.h): /aether/Aether.iso when present
 * (launched from another menu, which owns /autoboot.iso), else /autoboot.iso. BSD-3-Clause. */
#include "th.h"
#include "menuimg.h"

static int s_alt, s_main;
static int has(const char *p)
{
    return (s_alt && !strcmp(p, "/aether/Aether.iso")) || (s_main && !strcmp(p, "/autoboot.iso"));
}

int main(void)
{
    s_alt = 0; s_main = 0; CHECK_STR(om_menu_image(has), "/autoboot.iso");       /* neither: the main path, as before */
    s_alt = 0; s_main = 1; CHECK_STR(om_menu_image(has), "/autoboot.iso");
    s_alt = 1; s_main = 0; CHECK_STR(om_menu_image(has), "/aether/Aether.iso");
    s_alt = 1; s_main = 1; CHECK_STR(om_menu_image(has), "/aether/Aether.iso");  /* the other menu's autoboot.iso */
    CHECK_STR(OM_IMG_ALT + 1, "aether/Aether.iso");                              /* relative to the card's root */
    CHECK_STR(OM_IMG_MAIN + 1, "autoboot.iso");
    printf("test_menuimg: %d passed, %d failed\n", th_pass, th_fail);
    return th_fail || !th_pass;
}
