/* menu/host-tests/test_menuimg.c -- where Aether's own image is (menu/src/menuimg.h): /aether/Aether.iso when present
 * (launched from another menu, which owns /autoboot.iso), else /autoboot.iso. BSD-3-Clause. */
#include "th.h"
#include "menuimg.h"

static int s_alt, s_main;
static int has(const char *p)
{
    return (s_alt && !strcmp(p, "/aether/Aether.iso")) || (s_main && !strcmp(p, "/autoboot.iso"));
}

static int has_counted(const char *p);
static int s_asked, s_other, s_notes, s_saves, s_saved_shown;
static uint8_t s_shown;
static void note(void) { s_notes++; }
static void save(void) { s_saves++; s_saved_shown = s_shown; }
static int run(int shown, int room, int known)
{
    s_shown = (uint8_t)shown; s_asked = s_other = s_notes = s_saves = 0; s_saved_shown = -1;
    return om_img_note_run(&s_shown, room, known, has_counted, note, save);
}
static char s_src[400000];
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

    /* the one-time saves note (folders.c), shown, marked and saved in one place: when it was not shown yet and
     * Aether's image is the other-menu one. The start's own read of the image has settled which one it is (known 0 or
     * 1), so the note asks the card nothing; nothing read yet (-1): one path check, for /aether/Aether.iso alone.
     * None once shown, and none on the quick return to a room (the call is held there: the note waits) */
    s_alt = 1; s_main = 1;
    CHECK_INT(run(0, 0, 1), 1); CHECK_INT(s_asked, 0); CHECK_INT(s_notes, 1);
    CHECK_INT(s_shown, 1); CHECK_INT(s_saves, 1); CHECK_INT(s_saved_shown, 1);      /* marked before the save */
    CHECK_INT(run(0, 0, 0), 0); CHECK_INT(s_asked, 0); CHECK_INT(s_notes, 0);       /* the main menu: nothing */
    CHECK_INT(s_shown, 0); CHECK_INT(s_saves, 0);
    CHECK_INT(run(0, 0, -1), 1); CHECK_INT(s_asked, 1); CHECK_INT(s_other, 0); CHECK_INT(s_notes, 1); CHECK_INT(s_saves, 1);
    s_alt = 0;
    CHECK_INT(run(0, 0, -1), 0); CHECK_INT(s_asked, 1); CHECK_INT(s_other, 0); CHECK_INT(s_notes, 0); CHECK_INT(s_saves, 0);
    s_alt = 1;
    CHECK_INT(run(1, 0, 1), 0); CHECK_INT(s_asked, 0); CHECK_INT(s_notes, 0); CHECK_INT(s_saves, 0);   /* shown before */
    CHECK_INT(run(1, 0, -1), 0); CHECK_INT(s_asked, 0); CHECK_INT(s_shown, 1);
    CHECK_INT(run(0, 1, 1), 0); CHECK_INT(s_asked, 0); CHECK_INT(s_notes, 0); CHECK_INT(s_shown, 0);   /* a room's return */
    CHECK_INT(run(0, 1, -1), 0); CHECK_INT(s_asked, 0); CHECK_INT(s_notes, 0);
    {   /* the menu's start calls it with its own setting, the room-return flag, what the image's read found, the
         * note's screen and the settings' save (the source: folders.c is not built for the host) */
        FILE *f = fopen("../views/folders.c", "rb");
        size_t n = f ? fread(s_src, 1, sizeof s_src - 1, f) : 0;
        if (f) fclose(f);
        s_src[n] = 0;
        CHECK(n > 1000 && n < sizeof s_src - 1);
        CHECK(strstr(s_src, "om_img_note_run(&s_ps.set.img_note, om_card_return, om_pop_image_alt(), om_sd_exists, "
                            "om_img_note, save_settings);") != NULL);
    }
    printf("test_menuimg: %d passed, %d failed\n", th_pass, th_fail);
    return th_fail || !th_pass;
}
