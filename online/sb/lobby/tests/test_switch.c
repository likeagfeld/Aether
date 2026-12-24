/* Every page of test_lobby.c drawn after others against the clock (aether/tests/pages.h): VDP1 and the TV only ever have
 * a whole one. */

#define SCENES_ONLY
#include "test_lobby.c"
#include "pages.h"

int main(void)
{
    /* the changes that flashed on the films of 2026-12-23, and the cursor's */
    static const char* const film[][2] = {
        { "22-", "21-" }, { "21-", "23-" }, { "23-", "24-" }, { "31-", "24-" }, { "24-", "29-" }, { "30-", "24-" }, { "27-", "25-" },
        { "13-", "33-" }, { "33-", "35-" }, { "33-", "34-" }, { "34-", "11-" }, { "12-", "13-" }, { "09-", "10-" }, { "10-", "21-" },
        { "11-", "24-" }, { "40-", "24-" }, { "24-", "07-" }, { "33-", "48-" }, { "24-", "P2" }, { "P2", "P2" }, { "24-", "24-" } };
    g_on_shot = keep_view;
    all_scenes();
    g_wide = 0;
    world("the cursor on P2");
    people();
    room(1, BM, 10, 4);
    extras();
    online();
    press(PANEL_RIGHT);
    keep_view("P2");
    checks = fails = 0;
    vt.draw_time = VT_FIELD / 4;
    screen_live(0);
    screen_init();
    vt_start(&g_v1);
    for (int tenths = 2; tenths < 20; tenths += 3) {
        speed(tenths);
        lit(view("24-"));
        for (int k = 0; k < 20; k++)
            for (unsigned i = 0; i < sizeof(film) / sizeof(film[0]); i++)
                for (int way = 0; way < 2; way++) {
                    page(view(film[i][way]));
                    clock_for(VT_FIELD / 2 + dice(3 * VT_FIELD));
                    page(view(film[i][!way]));
                    clock_for(VT_FIELD / 2 + dice(3 * VT_FIELD));
                }
        whole("the films' pages");
    }
    all_pairs(68);                                   /* the everyday names; the widest are in the pages at any speed */
    printf("test_switch: %d checks, %d failed\n", checks, fails);
    return fails != 0;
}
