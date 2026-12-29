/* menu/views/popups.c -- POPUP.BIN's popups and the console setup it runs. BSD-3-Clause. */
#include <string.h>
#include "popups.h"
#include "anim.h"
#include "art.h"
#include "artjob.h"
#include "browse.h"
#include "card.h"
#include "cheatpak.h"
#include "discset.h"
#include "fade.h"
#include "frame.h"
#include "launchpanel.h"
#include "loading.h"
#include "msgfmt.h"
#include "onabi.h"
#include "online.h"
#include "overlay.h"
#include "pad.h"
#include "popabi.h"
#include "popup.h"
#include "prefs.h"
#include "remap.h"
#include "satfs.h"
#include "screensaver.h"
#include "sgl.h"
#include "status.h"
#include "style.h"
#include "viewstate.h"

static OM_COLD int popup_frame(void)
{
    Uint16 p, held;
    draw_frame(g_view_card, g_view_tree);
    om_fade_veil(VEIL_MASK, g_veil[0], g_veil[1], g_veil[2]);
    slSynch();
    om_v1_synched();
    p = om_pad_poll();
    held = om_pad_held();
    return (om_remap_acts(&g_prefs.set.pad, p, k_button_mask) & (1u << OM_ACT_BACK)) != 0 || om_pad_soft_reset(held);
}

/* 1: handled (open, or refused with a notice); 0: it did not open (a notice says why) */
OM_COLD int open_popup(const om_card *c, const om_card_bufs *bufs, enum popup which)
{
    om_pop_req r;                                          /* copied by the overlay's open */
    char why[OM_TOAST_MSG];
    int rc;
    int game = which == POPUP_CHEATS || which == POPUP_GAME_SAVES;
    if (om_card_old_folder && (which == POPUP_GAME_SAVES || which == POPUP_ALL_SAVES)) {
        om_status_show(OM_OLD_FOLDER_MSG);
        return 1;
    }
    if (game) {
        om_loading_preload_pause();
        g_panel_preload = 0;
        if (g_overlay.dirty) panel_save();
        if (which == POPUP_CHEATS && !g_opts_db_key[0]) return 1;
    } else if (g_overlay.dirty)
        save_settings();
    om_loading_preload_drop();                             /* its HWRAM and LW bytes are the popup's now */
    om_loading_preload_lw_drop();
    memset(&r, 0, sizeof r);
    r.kind = which == POPUP_CHEATS ? OM_POP_CHEATS : which == POPUP_GAME_SAVES ? OM_POP_SAVES
           : which == POPUP_ABOUT ? OM_POP_ABOUT : which == POPUP_ONLINE ? OM_POP_ONLINE : OM_POP_SAVES_ALL;
    r.cheat_jhl = g_panel.ch_notice == OM_CPN_NEEDCWX;        /* the record says JHL cannot arm them */
    if (game) {
        strncpy(r.gid, g_opts_gid, sizeof r.gid - 1);
        strncpy(r.key, g_opts_db_key, sizeof r.key - 1);
        strncpy(r.title, g_game_opts.title[0] ? g_game_opts.title : g_opts_db_key, sizeof r.title - 1);
    }
    r.sty = &g_style;
    r.db = c->db_rc ? NULL : &c->db;
    r.arena = (uint8_t *)bufs->work;
    r.arena_cap = (uint32_t)sizeof *bufs->work;
    r.tables = om_art_lend();                              /* the art job dropped; finished covers stay on screen */
    r.tables_cap = OM_ART_LEND_BYTES;
    r.fps = g_prefs.set.anim == OM_ANIM_OFF ? 0u : g_fps_x100; /* 0: Animations Off, the popup's text never scrolls */
    r.pump = popup_frame;
    if (which == POPUP_ONLINE) {                                       /* the Aether Online popup (pop/ponline.h) */
        uint32_t k;
        r.tree = g_list.tree;
        r.lib = g_list.lib;
        r.art = c->art_rc ? NULL : &c->art;
        for (k = 0; k < 3u && k < OM_BK_COUNT; k++) r.bucket[k] = g_list.bucket[k];
        r.online = (om_online_flags() & OM_ON_F_ON) != 0;
    }
    if ((rc = om_pop_open(&r, (uint8_t *)bufs->work, why, sizeof why)) == 0) return 1;
    popup_closed(bufs, 0);
    {   /* Cheats and Manage saves have no other home (LAUNCHER.BIN refuses OM_HO_CHEATS / OM_HO_SAVEMGR) */
        char msg[OM_TOAST_MSG];
        const char *w = why[0] ? why : "Popup";
        if ((game || which == POPUP_ALL_SAVES) && (rc == OM_POP_E_NONE || rc == OM_POP_E_BUILD))
            w = which == POPUP_CHEATS ? "Cheats need POPUP.BIN: copy Aether's files again"
                          : "Manage saves needs POPUP.BIN: copy Aether's files again";
        om_msg_rc(msg, sizeof msg, w, "", rc);              /* an error's toast: red, kept until a key */
        om_status_show(msg);
    }
    return 0;
}

/* after a popup (or a failed open): the stage and the work area are the panel's again */
OM_COLD void popup_closed(const om_card_bufs *bufs, int saved)
{
    om_art_invalidate();                                   /* the canvas was lent: the selection's art re-requested */
    if (g_overlay.kind == OM_OV_GAME) {                         /* the panel's read-ahead starts over */
        if (saved) {                                       /* the Cheats row's count, from the file just written */
            uint8_t n0 = g_panel.ch_notice;
            panel_cheat_line();
            panel_reset_notice(n0);
        }
        if (saved && g_game_opts.cheat_trip) { /* the cheats saved again: no "Stopped last time" */
            g_game_opts.cheat_trip = 0;
            g_overlay.dirty = 1;                                /* PERGAME.INI written when the panel closes */
        }
        om_loading_preload_early((uint8_t *)bufs->work, (uint32_t)sizeof *bufs->work);
        g_panel_preload = 1;
    }
    idle_rearm();
}

uint8_t g_setup_done;

static int setup_abort(void) { return om_pad_peek() != 0; }

extern uint8_t g_om_trip;                  /* main.c: the in-game reset left a cheat trip's mark (sd.h) */

OM_COLD void check_setup(om_card *c, const om_card_bufs *bufs)
{
    om_pop_setup_req q;
    char msg[OM_POP_TRIP_MSG];
    int rc;
    sd_quiet();
    om_loading_preload_drop();
    om_art_invalidate();                                   /* the trip's IP read may open an image (two-files rule) */
    msg[0] = msg[OM_POP_TRIP_LINE] = 0;
    q.arena = (uint8_t *)bufs->work; q.arena_cap = (uint32_t)sizeof *bufs->work;
    q.games = om_discset_games(&c->lib); q.loader = g_prefs.set.loader;
    q.trip = g_om_trip; q.trip_msg = msg; q.lib = &c->lib; q.db = c->db_rc ? NULL : &c->db;
    q.recent = g_prefs.recent.n ? g_prefs.recent.idx[0] : 0xFFFFu;   /* the last game launched (RECENT.TXT) */
    rc = om_pop_setup(&q, setup_abort);
    g_setup_done = rc != OM_POP_E_ABORT;
    if (g_setup_done) g_om_trip = 0;                       /* handled once (a stopped load tries again) */
    if (msg[0]) om_status_show(msg);
    if (msg[OM_POP_TRIP_LINE]) status_queue(msg + OM_POP_TRIP_LINE);   /* the reason, next */
    om_art_invalidate();                                   /* the art job re-requests its stage (popup agent) */
}
