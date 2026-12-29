/* menu/app/onpicker.c -- Change game: the room's games as the library's list, and A on one of them. BSD-3-Clause. */
#include "onparts.h"
#include <string.h>
#include "anim.h"
#include "onabi.h"
#include "onpick.h"
#include "sbc.h"
#include "status.h"

uint8_t g_pick_ready, g_pick_changed, g_pick_checking, g_pick_gen, g_games_due;
static uint16_t s_pick_lib[OM_GLUE_PICK];
uint16_t g_not_all_lib[OM_GLUE_GAMES];


/* Change game with the games not read: one read for the press, whatever went before (after OM_IDX_TRIES too, or
 * nothing would ever ask again). 0: not answered, no list to show (om_onui_no_card) */
int pick_cache_read(void)
{
    if (!g_cache_ok) { card_ask_begin(); cache_read(); card_ask_end(); }
    return g_cache_ok;
}

void pick_map(void)
{
    uint8_t k;
    for (k = 0; k < g_on_link.ngames; k++) s_pick_lib[k] = lib_cached(g_on_link.gid[k]);
    for (k = 0; k < g_on_link.nnot; k++) g_not_all_lib[k] = lib_cached(g_on_link.nid[k]);
    om_onpick_set(s_pick_lib, g_on_link.ngames);
    g_on_ui.n_games = g_on_link.ngames;
}

void pick_list_card(void)
{
    uint8_t k;
    g_on_link.gid[0] = g_on_link.rgame;
    g_on_link.ngames = 1;
    g_on_link.nnot = 0;
    g_on_link.nthr = 0;
    for (k = 0; k < g_cache_n && g_on_link.ngames < OM_GLUE_PICK; k++)
        if (g_cache_id[k] != g_on_link.rgame) g_on_link.gid[g_on_link.ngames++] = g_cache_id[k];
    pick_map();
    om_online_fill = om_onpick_fill;
    g_pick_gen = g_on_link.games_gen;
    g_pick_checking = g_on_ui.room.n > 1 || !(sbc_helper_caps & SB_CAP_MENU);
    g_pick_ready = 1;
}

void pick_list(void)
{   /* Change game's list: the card's games, once read; a card that is not answering: said, and back on the room */
    if (g_on_ui.sc != OM_SC_CHANGE_GAME || g_pick_ready) return;
    if (!g_cache_ok && !om_glue_quiet(&g_on_link)) return;            /* its read: between POLLs */
    if (pick_cache_read()) pick_list_card();
    else om_onui_no_card(&g_on_ui);
}

int pick_refused(uint16_t at)
{   /* A on a game not everyone has: who, as far as the helper's flags tell (onglue.c om_glue_missing). One player,
     * and we host: asked whether to remove them and play it (onui.h om_onui_remove_q) */
    char t[OM_TOAST_MSG];
    int k = om_onpick_match(g_not_all_lib, g_on_link.nnot, at);
    const char *who = om_glue_lacker(&g_on_link, &g_on_ui, k);
    if (who) {
        om_onui_remove_q(&g_on_ui, who, g_on_link.nid[k]);
        if (g_on_ui.dl == OM_DL_REMOVE) {
            /* its title: one read, on the next quiet frame ("this game" until then) */
            if (!*title_of(g_on_link.nid[k], 0)) { g_title_asked = g_on_link.nid[k]; g_title_missing = 1; }
            return 1;
        }
    }
    om_status_show(om_glue_missing(&g_on_link, &g_on_ui, k, t, sizeof t));
    return 0;
}

uint32_t pick_take(uint16_t at)
{   /* the list's A on a row it takes: that row's place in s_pick_lib; on another row, who lacks it */
    int k = om_onpick_find(at);
    if (g_on_ui.sc == OM_SC_CHANGE_GAME && k < 0) return pick_refused(at) ? OM_ON_F_OK : 0; /* asked: as a pick taken */
    if (k < 0 || g_on_ui.sc != OM_SC_CHANGE_GAME) return OM_ON_F_BACK;
    g_on_ui.sel = (uint8_t)k;
    om_onui_press(&g_on_ui, OM_PK_A);
    link_pressed(0);
    return OM_ON_F_OK;
}
