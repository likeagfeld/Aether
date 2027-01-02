/* menu/app/onpicker.c -- Change game: the room's games as the library's list, and A on one of them. BSD-3-Clause. */
#include "onparts.h"
#include <string.h>
#include "anim.h"
#include "onabi.h"
#include "onpick.h"
#include "status.h"

uint8_t g_pick_ready, g_pick_changed, g_pick_checking, g_pick_gen, g_games_due;

int pick_cache_read(void)
{   /* the player's: one try, after OM_IDX_TRIES too, or nothing would ever ask again. 0: not answered */
    if (!g_cache_ok) { card_ask_begin(); cache_read(); card_ask_end(); }
    return g_cache_ok;
}

void pick_map(void)
{
    om_onpick_set(g_cache_lib, g_cache_has, g_cache_n, lib_cached(g_on_link.room_game), g_on_link.list_whole);
}

void pick_list_card(void)
{
    memset(g_cache_has, OM_HAS_UNREAD, sizeof g_cache_has);
    g_on_link.list_whole = 0;
    pick_map();
    om_online_fill = om_onpick_fill;
    g_pick_gen = g_on_link.games_gen;
    g_pick_checking = g_on_ui.room.n > 1 || !(sbc_helper_caps & SB_CAP_MENU);
    g_pick_ready = 1;
}

void pick_list(void)
{
    if (g_on_ui.sc != OM_SC_CHANGE_GAME || g_pick_ready) return;
    if (!g_cache_ok && !om_glue_quiet(&g_on_link)) return;         /* its read: between POLLs */
    if (pick_cache_read()) pick_list_card();
    else om_onui_no_card(&g_on_ui);
}

void pick_answer(void)
{
    if (!g_pick_ready || g_on_link.games_gen == g_pick_gen) return;
    g_pick_gen = g_on_link.games_gen;
    pick_map();
    g_pick_changed = 1;
    g_pick_checking = 0;
}

int pick_refused(uint16_t at)
{   /* one player lacks it, and we host: asked whether to remove them and play it */
    char line[OM_TOAST_MSG];
    int k = om_onpick_place(at);
    const char *who = om_glue_lacker(&g_on_link, &g_on_ui, k);
    if (who) {
        om_onui_remove_q(&g_on_ui, who, g_cache_id[k]);
        if (g_on_ui.dl == OM_DL_REMOVE) {               /* its title: read on the next quiet frame */
            if (!*title_of(g_cache_id[k], 0)) { g_title_asked = g_cache_id[k]; g_title_missing = 1; }
            return 1;
        }
    }
    om_status_show(om_glue_missing(&g_on_link, &g_on_ui, k, line, sizeof line));
    return 0;
}

uint32_t pick_take(uint16_t at)
{   /* a game no row came for is asked for too: the helper says who lacks it */
    uint32_t id = 0;
    int k = om_onpick_place(at);
    if (g_on_ui.sc != OM_SC_CHANGE_GAME) return OM_ON_F_BACK;
    if (!om_onpick_lacked(at)) id = k >= 0 ? g_cache_id[k] : disc_id(at);
    if (!id) return pick_refused(at) ? OM_ON_F_OK : 0;
    g_on_ui.rm_game = id == g_on_link.room_game ? 0 : id;
    om_onui_press(&g_on_ui, OM_PK_A);
    link_pressed();
    return OM_ON_F_OK;
}
