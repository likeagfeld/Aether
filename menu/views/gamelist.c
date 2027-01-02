/* menu/views/gamelist.c -- the game list screen, the menu's only one: the main loop and the keys. BSD-3-Clause. */
#include <string.h>
#include "gamelist.h"
#include "anim.h"
#include "art.h"
#include "audio.h"
#include "boottime.h"
#include "browse.h"
#include "card.h"
#include "clock.h"
#include "drive.h"
#include "fatal.h"
#include "frame.h"
#include "frametime.h"
#include "gamedata.h"
#include "hang.h"
#include "idle.h"
#include "interstitial.h"
#include "launchgame.h"
#include "launchpanel.h"
#include "libsort.h"
#include "listrows.h"
#include "liststart.h"
#include "loading.h"
#include "logo.h"
#include "msgfmt.h"
#include "onabi.h"
#include "online.h"
#include "onlinerow.h"
#include "overlay.h"
#include "pad.h"
#include "pergame.h"
#include "persist.h"
#include "popabi.h"
#include "popup.h"
#include "popups.h"
#include "prefs.h"
#include "remap.h"
#include "rtc.h"
#include "safearea.h"
#include "screensaver.h"
#include "settings.h"
#include "sgl.h"
#include "status.h"
#include "style.h"
#include "text.h"
#include "themes.h"
#include "tree.h"
#include "uitext.h"
#include "vdp2theme.h"
#include "viewstate.h"

om_sortctx g_sort;
om_browse g_list;
om_persist g_prefs;
om_overlay g_overlay;
om_clock g_clock;
uint32_t g_fps_x100, g_frame;
uint32_t g_content_serial;                  /* bumped when favourites or the card data under the view change */
uint8_t g_overlay_shown, g_scroll_held;   /* the overlay drawn, on its way out too; Up or Down held */

void sd_quiet(void)
{
    om_audio_sd_pause();
    om_art_invalidate();                                   /* also an idle prefetch's file (the cache stays) */
}

uint16_t g_loop_frc;              /* this loop iteration's start (om_ut_frc): the panel preload's deadline */
uint32_t g_loop_vblank;             /* and its V-blank (the static panel's read budget) */
const om_card *g_view_card;
const om_tree *g_view_tree;

typedef struct { Uint16 fresh, held; uint16_t acts; } pad_frame;   /* acts: fresh through the player's button map */

static void read_pad(pad_frame *k)
{
    k->fresh = om_istl_take_press(om_pad_poll());                  /* and the start-up's own presses */
    k->held = om_pad_held();
    k->acts = om_remap_acts(&g_prefs.set.pad, k->fresh, k_button_mask);
    if (!om_pad_soft_reset(k->held)) { g_reset_latch = 0; return; }
    if (g_reset_latch) return;
    om_pop_abort();                                                /* a popup's working folder back to "/" */
    sd_quiet();
    om_return_official();
}

/* while a room's game is picked the list shows ONLINE.BIN's games (om_online_fill) */
static void follow_room_picker(void)
{
    static uint8_t was;
    uint32_t online = om_online_flags();
    int picking = (online & OM_ON_F_PICK) != 0;
    if (picking && !was && om_browse_open_fill(&g_list, om_online_fill))
        list_changed(1);
    else if ((online & OM_ON_F_RESORT) && was) {
        om_browse_refresh(&g_list);
        rows_invalidate();
        g_content_serial++;
    }
    if (!picking && was && om_browse_close_fill(&g_list)) list_changed(-1);
    was = (uint8_t)picking;
}

/* 1: the screensaver has this frame */
static int saver_has_frame(const om_card *c, const om_tree *t, pad_frame *k)
{
    int busy = k->fresh != 0 || k->held != 0 || om_pop_active() || (om_online_flags() & OM_ON_F_SCREEN);
    int ev = om_idle_step(&g_idle, om_v2_vblanks(), busy);
    if (ev == OM_IDLE_START) saver_start(c, t);
    if (ev == OM_IDLE_WAKE) {
        saver_stop(c, t);
        om_pad_prime();
        k->fresh = 0;
        k->acts = 0;
    }
    if (!g_idle.active) return 0;
    om_audio_tick();
    om_rtc_tick(&g_clock);
    saver_frame();
    return 1;
}

static void note_presses(om_card *c, const om_card_bufs *bufs, const pad_frame *k)
{
    static uint16_t held_frames;
    held_frames = (k->held & (PER_DGT_KU | PER_DGT_KD)) ? (uint16_t)(held_frames + 1) : 0;
    g_scroll_held = held_frames > OM_PAD_REPEAT_DELAY;             /* a held direction shortens the glides */
    if (k->fresh) {
        om_toast_input(&g_toast);                                  /* an rc error stays until the next action */
        status_next();
    }
    if (k->fresh || k->held) g_quiet_frames = 0;
    else if (g_quiet_frames < 255u) g_quiet_frames++;
    if (g_quiet_frames == 45u && !g_setup_done && g_overlay.kind == OM_OV_NONE && !g_panel_preload && !om_pop_active())
        check_setup(c, bufs);
#ifdef OMSAT_FAKECARD
    if (k->fresh && g_overlay.kind == OM_OV_GAME) g_panel_presses++;
#endif
}

/* an Aether Online screen takes every key */
static void keys_online(om_card *c, const om_tree *t, const om_card_bufs *bufs, Uint16 fresh)
{
    static uint32_t was;
    Uint16 alone = om_pad_start_alone(fresh);
    Uint16 keys = (Uint16)(om_remap_relabel(&g_prefs.set.pad, alone, k_button_mask) & ~OM_ON_KEY_ROW);
    uint32_t online = om_online_press(keys, om_pad_repeated());
    online_sfx(online);
    /* the connect screen opens (Go online, Try again): once, not every frame */
    if (online & OM_ON_F_HOLD) online &= ~OM_ON_F_ISTL;            /* the return's picture stands: the scene is its */
    if ((online & OM_ON_F_ISTL) && (!(was & OM_ON_F_ISTL) || (online & OM_ON_F_OK))) {
        om_art_invalidate(); /* the interstitial's logo is blended again, in the */
        om_loading_preload_drop();                                 /* work area; BIGLOGO.BIN may come from the disc */
        om_istl_online_begin((uint8_t *)bufs->work, (uint32_t)sizeof *bufs->work);
    }
    was = online;
    if (!(online & OM_ON_F_SCREEN)) {                              /* back to the library */
        om_text_clear();
#ifdef OMSAT_FAKECARD
        g_diag_redraw = 1;
#endif
        om_pad_prime();
    }
    resume_pending_launch(c, t, bufs, online);
    if (online & OM_ON_F_CLASSIC) { /* the Lobby's Classic row: the Classic Online folder */
        if (g_list.tree->count[g_list.bucket[OM_BK_CLASSIC]] && om_browse_open_bucket(&g_list, OM_BK_CLASSIC))
            list_changed(1);                                       /* (bucket 0 = none: the root's count is never 0) */
        else
            om_status_show("No classic NetLink games on this card");
    }
}

static void keys_popup(const om_card_bufs *bufs, Uint16 fresh)
{
    uint32_t did;
    OM_HANG(OM_HT_POPKEY);
    did = om_pop_key(om_remap_relabel(&g_prefs.set.pad, fresh, k_button_mask), om_pad_repeated());   /* every frame: an
                                                                    * operation runs a frame after its key */
    if (did & OM_POP_SFX_ERR) om_sfx(OM_SFX_ERROR);
    else if (did & OM_POP_SFX_BACK) om_sfx(OM_SFX_BACK);
    else if (did & OM_POP_SFX_OK) om_sfx(OM_SFX_SELECT);
    else if (did & OM_POP_SFX_MOVE) om_sfx(OM_SFX_SCROLL);
    if (!(did & OM_POP_CLOSED)) return;
    popup_closed(bufs, (did & OM_POP_SAVED) != 0);
    om_pad_prime();
    if (did & OM_POP_GO_ONLINE) open_online(bufs, OM_ON_KEY_ROW);
    else if ((did & OM_POP_GO_FOLDER) && om_browse_open_bucket(&g_list, OM_POP_FOLDER(did))) list_changed(1);
}

/* Launch Options' A */
static void launch_from_panel(om_card *c, const om_tree *t, Uint8 area, const om_card_bufs *bufs)
{
    om_loading_preload_pause();                                    /* its file closed first (the two-files rule) */
    g_panel_preload = 0;
    if (g_overlay.dirty) panel_save();
    g_picked_disc = g_disc_opts ? g_disc_opt[g_overlay.dsel] : 0xFFFFu;
    launch_selected(c, t, area, bufs);
    if (g_panel.aonline) {                                         /* Aether Online hosts it now: the panel is done */
        g_overlay.kind = OM_OV_NONE;
        overlay_slide_out(OM_OV_GAME);
    }
    idle_rearm();
}

/* what a setting that was just changed does at once */
static void apply_changed(int did)
{
    if (did & OM_OV_THEME) apply_theme(g_overlay.theme);
    if (did & OM_OV_SAFE) {                                        /* the whole screen rescales, live */
        om_safe_set(&g_om_safe, g_prefs.set.overscan);
        om_logo_rebind();
        style_update();
        g_redraw_panels = 1;
    }
    if (did & OM_OV_ANIM) toast_start();
    if (did & OM_OV_SOUND) apply_sound_settings();
    if (did & OM_OV_PAD) pad_map_changed();
    if (did & OM_OV_SAVER) idle_rearm();
}

/* Settings, the filter or Launch Options is open; 1: a launch came between, its time is not this frame's */
static int keys_overlay(om_card *c, const om_tree *t, Uint8 area, const om_card_bufs *bufs, const pad_frame *k)
{
    uint8_t kind = g_overlay.kind, notice = g_panel.ch_notice;
    om_overlay overlay_was = g_overlay;
    om_settings settings_were = g_prefs.set;
    om_pergame options_were = g_game_opts;
    uint16_t keys = overlay_keys(k->fresh, k->acts);
    int did;
    if (k->fresh & om_pad_repeated() & (PER_DGT_KU | PER_DGT_KD)) keys |= OM_K_REP;   /* held: stops at the ends */
    did = kind == OM_OV_GAME ? om_overlay_key_game(&g_overlay, keys, &g_game_opts) : settings_key(keys, k->fresh);
    if (kind == OM_OV_GAME && !(did & OM_OV_CLOSED)) {
        panel_loader_text();
        panel_disc_text(c);
        panel_reset_notice(notice);
    }
    if (g_overlay.kind == OM_OV_GAME) /* A arms once released: the opening press never launches */
        om_overlay_game_held(&g_overlay, overlay_keys(k->held,
                                                      om_remap_acts(&g_prefs.set.pad, k->held, k_button_mask)));
    if (did & OM_OV_CLOSED) did = panel_after_key(kind, did);
    if (did & OM_OV_CHEATS) open_popup(c, bufs, POPUP_CHEATS);
    else if (did & OM_OV_SAVEMGR) open_popup(c, bufs, kind == OM_OV_GAME ? POPUP_GAME_SAVES : POPUP_ALL_SAVES);
    if (did & OM_OV_LAUNCH) launch_from_panel(c, t, area, bufs);
    if (did & OM_OV_ABOUT) open_popup(c, bufs, POPUP_ABOUT);
    apply_changed(did);
    if (did & (OM_OV_CLOSED | OM_OV_UNBIND)) om_sfx(OM_SFX_BACK);
    else if (om_overlay_changed(&overlay_was, &g_overlay) ||
             memcmp(&settings_were, &g_prefs.set, sizeof settings_were) ||
             memcmp(&options_were, &g_game_opts, sizeof options_were))
        om_sfx((k->acts & ACT(OM_ACT_OK)) ? OM_SFX_SELECT : OM_SFX_SCROLL);
    if (did & OM_OV_CLOSED) {
        overlay_slide_out(kind);
        close_overlay(c, did, kind);
    }
    return (did & OM_OV_LAUNCH) != 0;
}

/* A on the selected row; 1: it launched */
static int enter_selected(om_card *c, const om_tree *t, Uint8 area, const om_card_bufs *bufs)
{
    int picking = (om_online_flags() & OM_ON_F_PICK) != 0;
    switch (om_browse_enter(&g_list)) {
    case 0:
        break;
    case 2:                                                        /* a game */
        if (picking) {
            om_online_keep.idx = om_browse_selected(&g_list)->idx;
            online_sfx(om_online_press(OM_ON_KEY_PICK, 0));
        } else if (!panel_open_selected(c, bufs)) {
            launch_selected(c, t, area, bufs);
            idle_rearm();
            return 1;
        }
        break;
    case 3:                                                        /* the Aether Online row: its popup, else connect */
        if (open_popup(c, bufs, POPUP_ONLINE)) om_sfx(OM_SFX_SELECT);
        else open_online(bufs, OM_ON_KEY_ROW);
        break;
    case 4:                                                        /* a game not everyone in the room has */
        om_sfx(OM_SFX_ERROR);
        om_online_keep.idx = om_browse_selected(&g_list)->idx;
        om_online_press(OM_ON_KEY_PICK, 0);                        /* ONLINE.BIN says who lacks it */
        break;
    default:                                                       /* a folder */
        list_changed(1);
        om_sfx(OM_SFX_SELECT);
    }
    return 0;
}

static OM_COLD void next_sort(const om_card *c)
{
    char msg[OM_TOAST_MSG];
    g_prefs.set.sort = (uint8_t)((g_prefs.set.sort + 1u) % OM_SORT_COUNT);
    om_sfx(OM_SFX_SORT);
    apply_sort_filter(c);
    strcpy(msg, "SORT: ");
    strcat(msg, om_setting_label(OM_SET_SORT, g_prefs.set.sort));
    om_status_show(msg);
    save_settings();
    list_changed(0);
}

static OM_COLD void open_filter(const om_card *c)
{
    om_overlay_open(&g_overlay, OM_OV_FILTER, 0, 0, genre_rank_of(c), g_sort.ngenre);
    om_sfx(OM_SFX_SORT);
    overlay_slide_in(OM_OV_FILTER);
}

static OM_COLD void open_settings(void)
{
    int theme = om_themes_find(g_prefs.set.theme);
    settle_saves_mode(1);
    om_overlay_open(&g_overlay, OM_OV_SETTINGS, theme < 0 ? 0 : (uint16_t)theme, om_themes_count(), -1, 0);
    om_sfx(OM_SFX_SELECT);
    overlay_slide_in(OM_OV_SETTINGS);
}

/* the hidden screen (menu/pop/pdiag.c), in DIAG.BIN */
static OM_COLD void open_diagnostics(Uint8 area, const om_card_bufs *bufs)
{
    char why[40];
    int rc;
    om_art_invalidate();
    om_loading_preload_drop();                                     /* the screen borrows the work area */
    rc = om_pop_diag_ready((uint8_t *)bufs->work, why, sizeof why);   /* first: its reads refill the music */
    sd_quiet();
    if (!rc) rc = om_pop_diag(area, bufs->work, (uint32_t)sizeof *bufs->work);
    om_art_invalidate();
    if (rc) {
        char msg[OM_TOAST_MSG];
        om_msg_rc(msg, sizeof msg, "Diagnostics: ", why[0] ? why : "DIAG.BIN changed", rc);
        om_status_show(msg);
    }
    om_pad_prime();                                                /* the press that left it is not a fresh one here */
    om_text_clear();
#ifdef OMSAT_FAKECARD
    g_diag_redraw = 1;
#endif
    frames_not_counted();
    idle_rearm();
}

/* 1: a launch came between, its time is not this frame's */
static int keys_list(om_card *c, const om_tree *t, Uint8 area, const om_card_bufs *bufs, const pad_frame *k)
{
    uint32_t was = g_list.cur;
    Uint16 repeated = om_pad_repeated();
    int launched = 0, picking = (om_online_flags() & OM_ON_F_PICK) != 0;
    if (k->fresh & PER_DGT_KU) om_browse_step(&g_list, -1, !(repeated & PER_DGT_KU));   /* a fresh press wraps */
    if (k->fresh & PER_DGT_KD) om_browse_step(&g_list, 1, !(repeated & PER_DGT_KD));
    if (k->acts & ACT(OM_ACT_PGUP)) om_browse_page(&g_list, -1);
    if (k->acts & ACT(OM_ACT_PGDN)) om_browse_page(&g_list, 1);
    if (g_list.cur != was) om_sfx(g_scroll_held ? OM_SFX_SCROLL_HELD : OM_SFX_SCROLL);
    if ((k->acts & ACT(OM_ACT_BACK)) && picking)                   /* back to the room */
        online_sfx(om_online_press(PER_DGT_TB, 0));
    else if ((k->acts & ACT(OM_ACT_BACK)) && om_browse_back(&g_list)) { list_changed(-1); om_sfx(OM_SFX_BACK); }
    if (k->acts & ACT(OM_ACT_OK)) launched = enter_selected(c, t, area, bufs);
    if (k->acts & ACT(OM_ACT_FAV)) toggle_fav(c);
    if (k->acts & ACT(OM_ACT_SORT)) next_sort(c);
    if (k->acts & ACT(OM_ACT_FILTER)) open_filter(c);
    if (k->fresh & PER_DGT_ST) {
        if ((k->held & (PER_DGT_TL | PER_DGT_TR)) == (PER_DGT_TL | PER_DGT_TR)) open_diagnostics(area, bufs);
        else open_settings();
    }
    return launched;
}

/* an art error clears once art loads again, but only while the status line still shows it */
static void art_status(void)
{
    static char last[41];
    if (!strcmp(last, om_art_message())) return;
    if (om_art_message()[0]) status_auto(om_art_message());
    else if (!strcmp(g_status, last)) status_auto("");
    strcpy(last, om_art_message());
}

/* the frame's share of the card: the selected game's art, then the music */
static void read_art_and_music(const om_card *c, const om_tree *t)
{
    const om_item *selected = om_browse_selected(&g_list);
    if (!stage_busy()) {
        if (!selected || selected->kind != OM_IT_GAME || selected->idx != g_panel_idx)
            om_loading_preload_lw_drop();                          /* off the panel's game: the stage is the art's */
        om_art_tick(c, t, selected);
        if (!om_loading_preload_lw_held()) {
            uint16_t n;
            const om_item *items = om_browse_items(&g_list, &n);
            om_art_prefetch(c, t, items, n, g_list.cur);           /* idle frames only (art.c decides) */
        }
    } else if (!DRIVE_CAN(OM_DRV_READS) && g_overlay.kind == OM_OV_GAME && !om_pop_active())
        om_art_tick(c, t, selected); /* the panel reads no file here: its cover may still come */
    if (om_istl_menu_visible())
        om_audio_menu_start(g_prefs.set.music, g_prefs.set.music_vol, g_prefs.set.sfx); /* once, as the list appears */
    OM_HANG(OM_HT_AUDIO);
    om_audio_tick();
    art_status();
}

void om_gamelist_run(om_card *c, om_tree *t, Uint8 area, const om_card_bufs *bufs)
{
    start_screen(c, t, bufs);
    for (;;) {
        time_mark began = time_now();
        pad_frame k;
        int blocked; /* a launch, a popup or the link: not this frame's time */
        OM_HANG(OM_HT_LOOP);
        g_loop_frc = om_ut_frc();
        g_loop_vblank = om_v2_vblanks();
        read_pad(&k);
        if ((om_online_flags() & OM_ON_F_ON) && (om_online_tick(g_frame) & OM_ON_F_GO)) {   /* the room's game starts */
            g_room_row = om_online_keep.idx;
            launch_selected(c, t, area, bufs);
        }
        relist(c, t);
        follow_room_picker();
        if (saver_has_frame(c, t, &k)) continue;
        note_presses(c, bufs, &k);
        if (om_online_flags() & OM_ON_F_SCREEN) { keys_online(c, t, bufs, k.fresh); blocked = 1; }
        else if (om_pop_active()) { keys_popup(bufs, k.fresh); blocked = 1; }
        else if (g_overlay.kind != OM_OV_NONE) blocked = keys_overlay(c, t, area, bufs, &k);
        else blocked = keys_list(c, t, area, bufs, &k);
        if (blocked) began = time_now();
        follow_cursor();
        if (om_rtc_tick(&g_clock))
            clock_status();
        phase_add_rest(PH_INPUT, began, g_phase_us[PH_THEME] + g_phase_us[PH_SAVE]);
        began = time_now();
        read_art_and_music(c, t);
        phase_add(PH_ART, began);
#ifdef OMSAT_FAKECARD
        diag_rows();
#endif
        OM_HANG(OM_HT_SYNCH);
        show_frame(c, t);
        om_boot_step_end(OM_BT_RASTER);
    }
}
