/* menu/app/onpicker.c -- Change game: the room's games as the library's list, and A on one of them. BSD-3-Clause. */
#include "onparts.h"
#include "anim.h"
#include "onabi.h"
#include "onpick.h"
#include "status.h"

uint8_t g_pick_ready, g_pick_changed, g_pick_checking, g_pick_gen, g_games_due;
uint16_t g_not_all_lib[OM_GLUE_GAMES];
static uint16_t s_pick_lib[OM_GLUE_PICK];               /* g_on_link.gid's games as library entries */

int pick_cache_read(void)
{   /* the player's: one try, after OM_IDX_TRIES too, or nothing would ever ask again. 0: not answered */
    if (!g_cache_ok) { card_ask_begin(); cache_read(); card_ask_end(); }
    return g_cache_ok;
}

void pick_map(void)
{
    uint8_t k;
    for (k = 0; k < g_on_link.n_games; k++) s_pick_lib[k] = lib_cached(g_on_link.game_id[k]);
    for (k = 0; k < g_on_link.n_not_all; k++) g_not_all_lib[k] = lib_cached(g_on_link.not_all_id[k]);
    om_onpick_set(s_pick_lib, g_on_link.n_games);
    g_on_ui.n_games = g_on_link.n_games;
}

void pick_list_card(void)
{
    uint8_t k;
    g_on_link.game_id[0] = g_on_link.room_game;
    g_on_link.n_games = 1;
    g_on_link.n_not_all = 0;
    g_on_link.someone_has = 0;
    for (k = 0; k < g_cache_n && g_on_link.n_games < OM_GLUE_PICK; k++)
        if (g_cache_id[k] != g_on_link.room_game) g_on_link.game_id[g_on_link.n_games++] = g_cache_id[k];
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
    if (g_on_link.n_games) {
        pick_map();
        g_pick_changed = 1;
    } else
        pick_list_card();                               /* none read: the card's list stays */
    g_pick_checking = 0;
}

int pick_refused(uint16_t at)
{   /* one player lacks it, and we host: asked whether to remove them and play it */
    char line[OM_TOAST_MSG];
    int k = om_onpick_match(g_not_all_lib, g_on_link.n_not_all, at);
    const char *who = om_glue_lacker(&g_on_link, &g_on_ui, k);
    if (who) {
        om_onui_remove_q(&g_on_ui, who, g_on_link.not_all_id[k]);
        if (g_on_ui.dl == OM_DL_REMOVE) {               /* its title: read on the next quiet frame */
            if (!*title_of(g_on_link.not_all_id[k], 0)) { g_title_asked = g_on_link.not_all_id[k]; g_title_missing = 1; }
            return 1;
        }
    }
    om_status_show(om_glue_missing(&g_on_link, &g_on_ui, k, line, sizeof line));
    return 0;
}

uint32_t pick_take(uint16_t at)
{
    int k = om_onpick_find(at);
    if (g_on_ui.sc != OM_SC_CHANGE_GAME) return OM_ON_F_BACK;
    if (k < 0) return pick_refused(at) ? OM_ON_F_OK : 0;
    g_on_ui.sel = (uint8_t)k;
    om_onui_press(&g_on_ui, OM_PK_A);
    link_pressed();
    return OM_ON_F_OK;
}
