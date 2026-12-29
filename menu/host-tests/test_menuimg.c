/* menu/host-tests/test_menuimg.c -- Aether's two image paths (menu/src/menuimg.h) and the one-time saves note of a
 * start from /aether/Aether.iso (launched from another menu, which owns /autoboot.iso). The loader's order is
 * test_popup.c's, the launcher's test_relaunch.c's. BSD-3-Clause. */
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
static void load(const char *path)
{
    FILE *f = fopen(path, "rb");
    size_t n = f ? fread(s_src, 1, sizeof s_src - 1, f) : 0;
    if (f) fclose(f);
    s_src[n] = 0;
    CHECK(n > 1000 && n < sizeof s_src - 1);
}
static int has_counted(const char *p)
{
    s_asked++;
    if (strcmp(p, "/aether/Aether.iso")) s_other++;
    return has(p);
}

int main(void)
{
    CHECK_STR(OM_IMG_ALT + 1, "aether/Aether.iso");                              /* relative to the card's root */
    CHECK_STR(OM_IMG_MAIN + 1, "autoboot.iso");

    /* the one-time saves note (liststart.c), shown, marked and saved in one place: when it was not shown yet and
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
         * note's screen and the settings' save (the source: liststart.c is not built for the host) */
        load("../views/liststart.c");
        CHECK(strstr(s_src, "om_img_note_run(&g_prefs.set.img_note, om_card_return, om_pop_image_alt(), om_sd_exists, om_img_note,\n"
                            "                    save_settings);") != NULL);
    }
    {   /* the note's own lines (the source: fwcheck.c is not built for the host): the user's wording of 2026-12-17,
         * nothing about Saves Per Game (dropped 2026-12-24: the default is silent), every line within the text
         * screen's 34 columns, then a blank row and the key line, all inside the 28 rows from row 8 down */
        static const char *const k_want[] = {
            "Aether was launched from another", "menu. Saves made by games launched", "from that menu stay with it;",
            "Settings > Manage / Import Saves", "brings Rings and Kai saves into", "Aether.", "", "A: continue" };
        FILE *f = fopen("../app/fwcheck.c", "rb");
        size_t n = f ? fread(s_src, 1, sizeof s_src - 1, f) : 0;
        char *p, *end;
        unsigned lines = 0;
        if (f) fclose(f);
        s_src[n] = 0;
        CHECK(n > 1000 && n < sizeof s_src - 1);
        p = strstr(s_src, "void om_img_note(void)");
        CHECK(p != NULL);
        end = p ? strstr(p, "};") : NULL;
        CHECK(end != NULL);
        if (end) {
            *end = 0;
            CHECK(strstr(p, "Saves Per Game") == NULL);
            CHECK(strstr(p, "starts off") == NULL);
            CHECK(strstr(p, "turns it on") == NULL);
            p = strstr(p, "k_lines[] = {");
            CHECK(p != NULL);
            while (p && (p = strchr(p, '"')) != NULL) {
                char *q = strchr(p + 1, '"');
                CHECK(q != NULL);
                if (!q) break;
                *q = 0;
                CHECK(strlen(p + 1) <= 34);
                CHECK(lines < sizeof k_want / sizeof k_want[0] && !strcmp(p + 1, k_want[lines]));
                lines++;
                p = q + 1;
            }
            CHECK_INT((int)lines, (int)(sizeof k_want / sizeof k_want[0]));
            CHECK(8 + lines <= 28);
        }
    }
    /* is this run the one launched from another menu (per-game saves follow it: settings.h)? What the start's read of
     * the image found; nothing read yet: a start asks the card nothing, a launch or a settings screen asks once, for
     * /aether/Aether.iso alone */
    s_alt = 1; s_main = 1; s_asked = s_other = 0;
    CHECK_INT(om_img_other(1, 0, has_counted), 1); CHECK_INT(om_img_other(1, 1, has_counted), 1);
    CHECK_INT(om_img_other(0, 0, has_counted), 0); CHECK_INT(om_img_other(0, 1, has_counted), 0);
    CHECK_INT(om_img_other(-1, 0, has_counted), 0); CHECK_INT(s_asked, 0);
    CHECK_INT(om_img_other(-1, 1, has_counted), 1); CHECK_INT(s_asked, 1); CHECK_INT(s_other, 0);
    s_alt = 0;
    CHECK_INT(om_img_other(-1, 1, has_counted), 0); CHECK_INT(s_asked, 2); CHECK_INT(s_other, 0);
    {   /* the menu applies it at the start (asking nothing on the quick return to a room), and before each place that
         * reads the setting: a launch, a game's panel, the Settings screen (the source, as above) */
        static const char *const k_reads[] = { "../views/launchgame.c", "../views/launchpanel.c", "../views/liststart.c",
                                               "../views/gamelist.c", "../views/prefs.c" };
        const char *p;
        uint32_t i;
        int calls = 0;
        load("../views/prefs.c");
        CHECK(strstr(s_src, "void settle_saves_mode(int ask)\n{\n    if (!g_prefs.set.other && om_img_other(om_pop_image_alt(), "
                            "ask, om_sd_exists)) om_settings_other(&g_prefs.set);\n}") != NULL);
        load("../views/liststart.c");
        CHECK(strstr(s_src, "    settle_saves_mode(!om_card_return);\n    om_img_note_run(") != NULL);
        load("../views/launchgame.c");
        CHECK(strstr(s_src, "    s_ask_slot = 0;\n    settle_saves_mode(1);\n") != NULL);
        load("../views/launchpanel.c");
        CHECK(strstr(s_src, "    settle_saves_mode(1);\n    g_overlay.defs = (uint8_t)((om_saves_want(g_prefs.set.saves,") != NULL);
        load("../views/gamelist.c");
        CHECK(strstr(s_src, "    settle_saves_mode(1);\n    om_overlay_open(&g_overlay, OM_OV_SETTINGS,") != NULL);
        for (i = 0; i < sizeof k_reads / sizeof *k_reads; i++) {
            load(k_reads[i]);
            for (p = s_src; (p = strstr(p, "g_prefs.set.saves,")) != NULL; p++) calls++;
        }
        CHECK_INT(calls, 2);                                             /* the two readers: a third needs its own call */
    }
    {   /* the image is built with the volume identifier the loader knows it by */
        FILE *f = fopen("../../tools/sbuild.py", "rb");
        size_t n = f ? fread(s_src, 1, sizeof s_src - 1, f) : 0;
        if (f) fclose(f);
        s_src[n] = 0;
        CHECK(n > 1000 && n < sizeof s_src - 1);
        CHECK(strstr(s_src, "\"-volid\", \"" OM_IMG_VOLID "\",") != NULL);
    }
    printf("test_menuimg: %d passed, %d failed\n", th_pass, th_fail);
    return th_fail || !th_pass;
}
