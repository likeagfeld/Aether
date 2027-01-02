/* menu/views/liststart.c -- the game list screen's start: textures, settings, lists, notes. BSD-3-Clause. */
#include <string.h>
#include "liststart.h"
#include "anim.h"
#include "art.h"
#include "audio.h"
#include "boottime.h"
#include "browse.h"
#include "card.h"
#include "discset.h"
#include "drive.h"
#include "frame.h"
#include "fwcheck.h"
#include "gamedata.h"
#include "gamesdb.h"
#include "hang.h"
#include "idle.h"
#include "info.h"
#include "interstitial.h"
#include "libsort.h"
#include "listrows.h"
#include "logo.h"
#include "menuimg.h"
#include "msgfmt.h"
#include "om_fmt.h"
#include "omlayout.h"
#include "onabi.h"
#include "onboot.h"
#include "online.h"
#include "onlinerow.h"
#include "persist.h"
#include "popup.h"
#include "prefs.h"
#include "safearea.h"
#include "satfs.h"
#include "screensaver.h"
#include "sd.h"
#include "sgl.h"
#include "status.h"
#include "text.h"
#include "theme.h"
#include "themes.h"
#include "tree.h"
#include "vdp2theme.h"
#include "viewstate.h"

static OM_COLD void list_init(const om_card *c, const om_tree *t)
{
    om_browse_init(&g_list, t, &c->lib, &g_sort, c->db_rc ? NULL : &c->db, &g_prefs.favs, &g_prefs.recent);
    g_list.online = 1;                                        /* Aether Online: the root's first row, selected */
    om_browse_refresh(&g_list);
    om_browse_move(&g_list, -1);
}

static OM_COLD void load_lists(om_card *c, const om_tree *t)
{
    char msg[OM_TOAST_MSG], num[12];
    int ti;
    const om_gamesdb *db = c->db_rc ? NULL : &c->db;
    /* The sort build moved after the other two (it reads neither) so step 5 is one span. */
    om_boot_step_begin(OM_BT_PERSIST);
    /* OM_LW_STAGE is free here: no art job has started yet. g_list's scratch arrays are only borrowed. */
    om_persist_load(&g_prefs, &c->lib, g_list.scratch, g_list.tmp, (uint8_t *)OM_CT(OM_LW_STAGE), OM_LW_STAGE_MAX);
    om_safe_set(&g_om_safe, g_prefs.set.overscan);                    /* before the logo rebind below */
    read_saves_held();
    om_boot_step_end(OM_BT_PERSIST);
    om_boot_step_begin(OM_BT_BG);
    om_themes_scan();
    ti = om_themes_find(g_prefs.set.theme);
    om_istl_bg_dip(ti >= 0 && (uint16_t)ti != OM_THEME_SATURN);   /* no pop under the interstitial */
    show_theme(ti < 0 ? OM_THEME_SATURN : (uint16_t)ti);
    /* the logos' edges blended with the background now shown (OM_LW_STAGE is free again after show_theme) */
    om_istl_rebind((uint8_t *)OM_CT(OM_LW_STAGE), OM_LW_STAGE_MAX);
    om_logo_rebind();
    om_boot_step_end(OM_BT_BG);
    if (g_prefs.set_rc) {
        om_msg_rc(msg, sizeof msg, DRIVE_CAN(OM_DRV_KEEPS) ? "SAVE MEMORY: SETTINGS NOT READ" : "SETTINGS.INI: ",
                  DRIVE_CAN(OM_DRV_KEEPS) ? "" : om_strerror(g_prefs.set_rc), g_prefs.set_rc);
        om_status_show(msg);
    } else if (ti < 0) {
        om_msg_rc(msg, sizeof msg, "THEME NOT FOUND: ", g_prefs.set.theme, OM_E_FIELD);
        om_status_show(msg);
    } else if (g_prefs.set.anim_bad[0]) {                             /* like theme= */
        om_msg_rc(msg, sizeof msg, "ANIMATIONS: UNKNOWN anim=", g_prefs.set.anim_bad, OM_E_FIELD);
        om_status_show(msg);
    } else if (g_prefs.set.pad_bad) {                                 /* pad_* named a button twice */
        om_status_show("CONTROLS: BUTTON USED TWICE, DEFAULTS");
    } else if (g_prefs.set.bad_key[0]) {                              /* the first unrecognized new key */
        om_msg_rc(msg, sizeof msg, "SETTINGS: BAD VALUE ", g_prefs.set.bad_key, OM_E_FIELD);
        om_status_show(msg);
    } else if (g_prefs.favs_rc || g_prefs.recent_rc) {
        int rc = g_prefs.favs_rc ? g_prefs.favs_rc : g_prefs.recent_rc;
        om_msg_rc(msg, sizeof msg, g_prefs.favs_rc ? "FAVS.TXT: " : "RECENT.TXT: ", om_strerror(rc), rc);
        om_status_show(msg);
    } else if (g_prefs.favs.dropped || g_prefs.recent.dropped) {
        om_itoa(num, g_prefs.favs.dropped + g_prefs.recent.dropped);
        strcpy(msg, "FAVS/RECENT: ");
        strcat(msg, num);
        strcat(msg, " not on card, dropped");
        om_status_show(msg);
    }
    om_boot_step_begin(OM_BT_SORT);
    om_sortctx_build(&g_sort, &c->lib, db);
    {
        uint32_t i, j, n = 0;
        for (i = 0; i < g_prefs.favs.n; i++) {
            uint16_t e = g_prefs.favs.idx[i];
            if (om_sort_hidden(&g_sort, e)) e = (uint16_t)om_discset_row(&c->lib, e);
            for (j = 0; j < n && g_prefs.favs.idx[j] != e; j++) ;
            if (j == n) g_prefs.favs.idx[n++] = e;
        }
        g_prefs.favs.n = (uint16_t)n;
    }
    list_init(c, t);
    om_boot_step_end(OM_BT_SORT);
}

static void art_idle(void)
{
    uint16_t n;
    const om_item *it = om_browse_items(&g_list, &n);
    om_art_tick(g_view_card, g_view_tree, om_browse_selected(&g_list));
    om_art_prefetch(g_view_card, g_view_tree, it, n, g_list.cur);
}

static void boot_idle(void)
{
    if (g_boot_online < 0) boot_online_read();
    else art_idle();
}

/* the first line that applies stays; the next one waits behind it */
static OM_COLD void start_notes(void)
{
    char msg[OM_TOAST_MSG];
    om_fw_decide(g_prefs.set.fw_check, msg, sizeof msg);
    if (msg[0]) { if (g_status[0]) status_queue(msg); else om_status_show(msg); }
    /* the note of a start from another menu, once, and never on the quick return to a room: the call is held there */
    settle_saves_mode(!om_card_return);
    om_img_note_run(&g_prefs.set.img_note, om_card_return, om_pop_image_alt(), om_sd_exists, om_img_note,
                    save_settings);
    if (om_card_old_folder) {
        if (!g_status[0]) om_status_show(OM_OLD_FOLDER_MSG);
        else if (!status_queued()) status_queue(OM_OLD_FOLDER_MSG);
    }
}

OM_COLD void start_screen(om_card *c, const om_tree *t, const om_card_bufs *bufs)
{
    g_fps_x100 = om_tv_is_pal() ? 5000u : 5994u;
    alloc_textures();
    load_lists(c, t);
    start_notes();
    pad_map_changed();
    apply_sound_settings();
    apply_sort_filter(c);
    if (g_prefs.set.reselect && g_prefs.recent.n)                  /* the last-played game, before the first art read */
        om_browse_return(&g_list, g_prefs.recent.from, g_prefs.recent.idx[0]);
    toast_start();
    om_info_reset();
    om_text_clear();                                               /* NBG0 is left to fatal screens from here */
    list_changed(0);
    list_settle();
    OM_EXC_INSTALL();                                              /* an exception names itself on screen (hang.h) */
    slIntFunction(OM_HANG_VBL);                                    /* om_audio_vblank, then the hang watchdog */
    g_view_card = c;
    g_view_tree = t;
    om_istl_set_idle(boot_idle);                                   /* the Online start's reads, then the art */
    om_istl_ready(g_prefs.set.anim);                               /* the interstitial hands over */
    om_istl_set_idle(0);
    if (g_boot_online < 0) boot_online_read();                     /* no idle frame: the boot was past the minimum */
    if (g_boot_online != OM_OB_NONE)
        open_online(bufs, g_boot_online == OM_OB_BACK ? OM_ON_KEY_BACK : OM_ON_KEY_AUTO);
    om_boot_step_begin(OM_BT_RASTER);                              /* until the loop's first frame is shown */
    om_v2_hwstat_reset();
    om_idle_init(&g_idle, om_idle_vblanks(g_prefs.set.saver_min, g_fps_x100), om_v2_vblanks());
}

void relist(om_card *c, om_tree *t)
{
    if (!om_online_keep.relist || (om_online_flags() & OM_ON_F_PICK) || om_tree_build(t, &c->lib) != OM_OK) return;
    om_online_keep.relist = 0;
    om_info_reset();
    om_sortctx_build(&g_sort, &c->lib, c->db_rc ? NULL : &c->db);
    list_init(c, t);
    list_changed(0);
}
