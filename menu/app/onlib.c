/* menu/app/onlib.c -- the library's entries behind the online games, and the covers asked for. BSD-3-Clause. */
#include "onparts.h"
#include <string.h>
#include "art.h"
#include "onart.h"

uint16_t g_cover_lib = 0xFFFFu;
uint32_t g_cover_id;
om_onart g_covers;


/* a disc's library entry, by its folder (0xFFFF: not in the library) */
uint16_t lib_dir(const char *dir)
{
    uint32_t i;
    om_lib_entry e;
    for (i = 0; i < g_card.lib.count; i++) {
        om_libidx_entry(&g_card.lib, i, &e);
        if (strstr(e.path, dir)) return (uint16_t)i;
    }
    return 0xFFFFu;
}

/* the real link (onglue.c) over saturn-io: its modem profile, polled (no interrupt: SGL keeps its vectors) */
const char *lib_path(uint16_t e)     /* a library entry's image, as satfs.c takes it */
{
    om_lib_entry le;
    om_libidx_entry(&g_card.lib, e, &le);
    return le.path;
}

void cover_set(uint8_t hold)
{
    om_art_hold = hold;
    om_onart_cover(&g_covers, &g_on_ui, g_cover_lib, &om_art_want_lib, om_art_want_near);
}

void rows_covers(void)
{   /* each listed room's cover (g_on_lobby.r[].lib) */
    uint8_t i;
    for (i = 0; i < g_on_lobby.nr; i++) g_on_lobby.r[i].lib = om_onart_row(&g_covers, i);
}
