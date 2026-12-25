/* dirhold.h - a direction still down when a page or a question opens is not for it: it counts again once it has come up.
 * One pressed after the button that opened the page is the page's. Included by main.c and lobby/pads.h, once a program. */

#define PAD_DIRS (PAD_UP | PAD_DOWN | PAD_LEFT | PAD_RIGHT)
static uint16_t g_dir_wait;                           /* down since before this page */
static unsigned g_dir_page = ~0u;

/* Every read of the pad. */
static void dir_seen(uint16_t now) { g_dir_wait &= now; }

/* page: panel_page(). down: what is held that was not pressed for the page. Returns the directions that wait if another
 * page has opened since the last call, else 0. */
static uint16_t dir_page(unsigned page, uint16_t down)
{
    if (page == g_dir_page) return 0;
    g_dir_page = page;
    down &= PAD_DIRS;
    g_dir_wait |= down;
    return down;
}
