/* menu/app/onlib.c -- the library's entries behind the online games, and the covers asked for. BSD-3-Clause. */
#include "onparts.h"
#include <string.h>
#include "art.h"

uint16_t g_cover_lib = NO_ENTRY;
uint32_t g_cover_id;
om_onart g_covers;

const char *lib_path(uint16_t entry)
{
    om_lib_entry e;
    om_libidx_entry(&g_card.lib, entry, &e);
    return e.path;
}

uint16_t lib_dir(const char *dir)
{
    uint32_t i;
    for (i = 0; i < g_card.lib.count; i++)
        if (strstr(lib_path((uint16_t)i), dir)) return (uint16_t)i;
    return NO_ENTRY;
}

void cover_set(uint8_t hold)
{
    om_art_hold = hold;
    om_onart_cover(&g_covers, &g_on_ui, g_cover_lib, &om_art_want_lib, om_art_want_near);
}

void rows_covers(void)
{
    uint8_t i;
    for (i = 0; i < g_on_lobby.nr; i++) g_on_lobby.r[i].lib = om_onart_row(&g_covers, i);
}
