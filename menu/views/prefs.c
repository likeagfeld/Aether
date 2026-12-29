/* menu/views/prefs.c -- the settings: applied, changed and saved. BSD-3-Clause. */
#include <string.h>
#include "prefs.h"
#include "anim.h"
#include "art.h"
#include "audio.h"
#include "browse.h"
#include "card.h"
#include "drive.h"
#include "frametime.h"
#include "gamedata.h"
#include "interstitial.h"
#include "keep.h"
#include "listrows.h"
#include "logo.h"
#include "menuimg.h"
#include "msgfmt.h"
#include "om_fmt.h"
#include "omlayout.h"
#include "ovdraw.h"
#include "overlay.h"
#include "pad.h"
#include "persist.h"
#include "popup.h"
#include "remap.h"
#include "sd.h"
#include "settings.h"
#include "sgl.h"
#include "stage.h"
#include "status.h"
#include "style.h"
#include "themes.h"
#include "uifont.h"
#include "vdp2theme.h"
#include "viewstate.h"

static uint32_t s_bind_vblank;         /* the vblank Controls' button wait last counted to */

OM_COLD void apply_sort_filter(const om_card *c)
{
    om_browse_set(&g_list, g_prefs.set.sort, genre_id(c, g_prefs.set.filter_genre), g_prefs.set.filter_region);
    rows_invalidate();
}

/* in a run launched from another menu per-game saves are that menu's own choice (settings.h om_settings_other); ask:
 * the card may be read to find out which run this is, where the start has not */
void settle_saves_mode(int ask)
{
    if (!g_prefs.set.other && om_img_other(om_pop_image_alt(), ask, om_sd_exists)) om_settings_other(&g_prefs.set);
}

uint16_t overlay_keys(Uint16 p, uint16_t a)
{   /* a = om_remap_acts(p): OK / Back / Filter come through the map */
    uint16_t k = 0;
    if (p & PER_DGT_KU) k |= OM_K_UP;
    if (p & PER_DGT_KD) k |= OM_K_DOWN;
    if (p & PER_DGT_KL) k |= OM_K_LEFT;
    if (p & PER_DGT_KR) k |= OM_K_RIGHT;
    if (a & ACT(OM_ACT_OK)) k |= OM_K_A;
    if (a & ACT(OM_ACT_BACK)) k |= OM_K_B;
    if (a & ACT(OM_ACT_FILTER)) k |= OM_K_Z;
    if (p & PER_DGT_ST) k |= OM_K_START;
    return k;
}

OM_COLD void pad_map_changed(void)
{
    hint_badges();
    om_ovdraw_hints(&g_prefs.set.pad);
    om_pad_set_repeat((Uint16)(PER_DGT_KU | PER_DGT_KD | om_remap_mask(&g_prefs.set.pad, OM_ACT_PGUP, k_button_mask) |
                               om_remap_mask(&g_prefs.set.pad, OM_ACT_PGDN, k_button_mask)));
    om_istl_set_ok(om_remap_mask(&g_prefs.set.pad, OM_ACT_OK, k_button_mask));
}

OM_COLD void apply_sound_settings(void)
{
    om_audio_settings(g_prefs.set.music && DRIVE_CAN(OM_DRV_READS), g_prefs.set.music_vol, g_prefs.set.sfx);
}

OM_COLD void save_settings(void)
{
    char msg[OM_TOAST_MSG];
    time_mark pm = time_now();
    int rc;
    if (!DRIVE_CAN(OM_DRV_WRITES | OM_DRV_KEEPS)) return;
    sd_quiet(); /* also frees SETTINGS_IN/SETTINGS_OUT's stage slots (the art job) */
    rc = om_persist_save_settings(&g_prefs, SETTINGS_IN, SETTINGS_OUT);
    if (DRIVE_CAN(OM_DRV_WRITES)) om_audio_save_state();         /* a safe moment for MUSICPOS.TXT too */
    phase_add(PH_SAVE, pm);
    if (rc) {
        const char *m = DRIVE_CAN(OM_DRV_KEEPS) ? om_keep_error(rc) : msg;
        om_msg_rc(msg, sizeof msg, "SETTINGS.INI NOT SAVED: ", om_strerror(rc), rc);
        if (m) om_status_show(m);
    }
}

OM_COLD void show_theme(uint16_t i)
{
    char msg[41];
    int rc;
    time_mark pm = time_now();
    om_art_invalidate();                                     /* themes stage through OM_LW_STAGE */
    rc = om_themes_apply(i, (uint8_t *)OM_CT(OM_LW_STAGE), OM_LW_STAGE_MAX, msg);
    om_art_theme_changed();                                  /* the virtual-folder tiles take the new colors */
    if (rc && !msg[0])                                       /* a failure never blanks the line */
        om_msg_rc(msg, sizeof msg, "THEME: ", om_strerror(rc), rc);
    if (rc || msg[0])
        om_status_show(msg);
    style_update();
    phase_add(PH_THEME, pm);
}

void apply_theme(uint16_t i)
{
    show_theme(i);
    om_logo_rebind();                                        /* header logo edges over the new background */
    strncpy(g_prefs.set.theme, om_themes_name(i), sizeof g_prefs.set.theme - 1);
    g_prefs.set.theme[sizeof g_prefs.set.theme - 1] = 0;
}

void close_overlay(const om_card *c, int flags, uint8_t kind)
{
    if (kind == OM_OV_FILTER) {
        if (g_overlay.ngenre) {                                  /* none: GAMES.DB can't be read, the saved genre stays */
            const char *g = g_overlay.genre < 0 ? "" : genre_name_at(c, g_overlay.genre);
            strncpy(g_prefs.set.filter_genre, g, sizeof g_prefs.set.filter_genre - 1);
            g_prefs.set.filter_genre[sizeof g_prefs.set.filter_genre - 1] = 0;
        }
        apply_sort_filter(c);
        om_status_show(g_list.filter_region || g_list.filter_genre != OM_FILTER_ANY ? "FILTER ON" : "FILTER OFF");
    }
    if (flags & OM_OV_CHANGED)
        save_settings();
}

/* Settings and the Filter. Controls' binding takes this frame's fresh press of a mappable button (never a held
 * repeat), waits 5 s counted in vblanks, and names the action a clash moved */
OM_COLD int settings_key(uint16_t k, Uint16 p)
{
    uint8_t bind0 = g_overlay.bind;
    uint16_t bind = om_overlay_bind_btn(&g_overlay, p, om_pad_repeated(), k_button_mask);
    int f = om_overlay_key(&g_overlay, (uint16_t)(k | bind),
                           &g_prefs.set);
    if (g_overlay.bind) f |= om_overlay_bind_tick(&g_overlay, bind0, om_v2_vblanks(), &s_bind_vblank, g_fps_x100 == 5000u);
    if (f & OM_OV_MOVED) {
        char m[24], *o = m;
        const char *l = om_act_label(g_overlay.moved);
        while (*l) *o++ = *l++;
        strcpy(o, " moved to ?");
        o[10] = om_act_letter(g_overlay.moved);
        om_status_show(m);
    }
    return f;
}
