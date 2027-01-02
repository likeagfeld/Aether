/* menu/views/launchgame.c -- from the row or a room to the loading screen and the launcher, and back. BSD-3-Clause. */
#include <string.h>
#include "launchgame.h"
#include "anim.h"
#include "art.h"
#include "artjob.h"
#include "audio.h"
#include "boottime.h"
#include "browse.h"
#include "card.h"
#include "details.h"
#include "diag.h"
#include "discset.h"
#include "drive.h"
#include "fade.h"
#include "frame.h"
#include "frametime.h"
#include "gamedata.h"
#include "gamesdb.h"
#include "handoff.h"
#include "info.h"
#include "launch.h"
#include "launchask.h"
#include "launchpanel.h"
#include "libidx.h"
#include "listrows.h"
#include "loader.h"
#include "loading.h"
#include "menuimg.h"
#include "msgfmt.h"
#include "om_fmt.h"
#include "omlayout.h"
#include "onabi.h"
#include "online.h"
#include "onlinerow.h"
#include "onsess.h"
#include "pad.h"
#include "padkind.h"
#include "pergame.h"
#include "persist.h"
#include "plist.h"
#include "prefs.h"
#include "satfs.h"
#include "screensaver.h"
#include "sd.h"
#include "sdwrite.h"
#include "settings.h"
#include "sgl.h"
#include "slotpick.h"
#include "status.h"
#include "style.h"
#include "sysid.h"
#include "text.h"
#include "theme.h"
#include "themes.h"
#include "tree.h"
#include "uiline.h"
#include "uitext.h"
#include "vdp2theme.h"
#include "viewstate.h"

/* The body may not reach LOADBG.BIN's LW region, which the loading screen is still playing from while the
 * body is read (a larger LAUNCHER.BIN on the card fails with OM_E_RANGE, launch.c). */
static om_launch_bufs s_launch_bufs = { NULL, (uint8_t *)OM_CT(OM_LAUNCHER_LOAD), OM_LAUNCHER_BODY_CAP,
                               (om_handoff *)OM_CT(OM_LW_HANDOFF) };

typedef char lhdr_fits[OM_LNCH_HDR <= OM_ART_LEND_BYTES ? 1 : -1];

static const om_launch_bufs *launch_bufs(void)
{
    s_launch_bufs.hdr = om_art_lend();
    return &s_launch_bufs;
}

static om_load_game *s_pending_launch;    /* a launch waiting on Online's "Disconnect to play this?" (run_launch) */
static uint16_t s_started_idx;
static uint8_t s_ask_slot;       /* the launch asks for the save slot first */
uint8_t g_reset_latch;       /* A+B+C+Start canceled a launch: no return to the official menu until released */
static uint8_t s_returns_online, s_from_room;
static char s_started_from[OM_PLIST_FROM];

static OM_COLD void game_started(void *ctx, char *msg, uint32_t cap)
{
    const om_card *c = (const om_card *)ctx;
    int w;
    om_plist_push_front(&g_prefs.recent, s_started_idx); /* the disc started: a set's row reads it (set_last_disc) */
    strcpy(g_prefs.recent.from, s_started_from);
    sd_quiet();                                            /* both are closed by now (FADE_OUT, the launch); cheap */
    if ((w = om_persist_save_list(&g_prefs.recent, &c->lib, OM_PATH_RECENT)) != 0)
        om_msg_rc(msg, cap, "RECENT.TXT: ", om_strerror(w), w);
    om_audio_save_state();                                 /* the music's resume point (MUSICPOS.TXT) */
    if (s_returns_online) write_online_return(s_from_room); /* past every cancel: the boot after it goes online */
}

static OM_COLD void launch_opts(const om_card *c, uint16_t idx, const om_lib_entry *e, om_load_game *g, int room)
{
    const om_sysid *ip;
    char *ini = (char *)OM_CT(OM_LW_STAGE);
    const char *note = NULL;
    uint8_t per = OM_LDR_AUTO, per_igr = OM_PG_DEFAULT, per_saves = OM_PG_DEFAULT, per_ch = OM_PG_DEFAULT, area,
            cflags = 0;
    uint32_t len = 0;
    om_pergame pg;
    om_loader_choice ch;
    memset(&g->opts, 0, sizeof g->opts);
    s_ask_slot = 0;
    settle_saves_mode(1);
    ip = read_game_gid(c, e, idx, g->opts.gid);
    g->opts.set_lib = &c->lib;                             /* a multi-disc set's discs go with it (launch.c) */
    g->opts.set_idx = idx;
    if (g->opts.gid[0] && om_sdw_read_file(OM_PATH_PERGAME, (uint8_t *)ini, OM_PERGAME_MAX_BYTES + 4u, &len) == 0
        && om_pergame_get(ini, len, g->opts.gid, &pg) == 1) {
        per = pg.loader;                                    /* absent or corrupt file: no per-game choice */
        per_igr = pg.igr;
        per_saves = pg.saves;
        per_ch = pg.cheats;
        s_ask_slot = pg.slot == OM_PG_SLOT_ASK;            /* launch_selected's picker asks */
        g->opts.slot = s_ask_slot ? 0 : pg.slot;
    }
    area = ip ? ip->area_flags : e->area;
    compat_note(c, e->key, area, &note, &cflags);
    /* a save tool (GAMES.DB's OM_CF_SAVETOOL, or its IP product / title, save_tools.json) never gets
     * per-game saves: the launcher gives it the console's own (general) set, and the loading screen says so */
    g->opts.savetool = (uint8_t)((cflags & OM_CF_SAVETOOL) || (ip && om_savetool_ip(ip->product, ip->title)));
    /* the per-game Saves row over the global setting (on from the start); Move or Share is saves_first */
    if (g->opts.gid[0] && om_saves_want(g_prefs.set.saves, per_saves, g->opts.savetool) && !om_card_old_folder)
        g->opts.saves = g_prefs.set.saves_first == OM_SVF_MOVE ? OM_HO_SAVES_MOVE : OM_HO_SAVES_SHARE;
    if (s_ask_slot && g->opts.saves)                       /* the picker starts on the slot the console holds */
        g->opts.slot = om_slot_first(g->opts.gid, g_saves_gid, g_saves_slot);
    else
        s_ask_slot = 0;
    ch = om_loader_pick(per, g_prefs.set.loader, om_loader_set_hint(om_loader_db_hint(&c->db, !c->db_rc, e->key, area),
                                                                 OM_LIB_SET(e->flags) != 0), OM_CWX_AVAILABLE);
    if (room) {                                            /* a room's game: ONLINE.IDX's loader */
        ch.loader = om_online_keep.cwx ? OM_LDR_CWX : OM_LDR_JHL;
        ch.why = OM_LWHY_ROOM;
        ch.bad = 0;
    }
    g->opts.loader = ch.loader;
    /* s_returns_online, not room: an Aether Online disc from the library comes back on its call, too, so its return
     * stub is sealed whatever In Game Reset says; its loader stays the player's */
    g->opts.igr = (uint8_t)om_launch_igr(s_returns_online, g_prefs.set.igr, per_igr, cflags);
    /* the Cheats row over SETTINGS.INI cheats=; LAUNCHER.BIN reads the game's CHEATS.PAK row (ckey) */
    g->opts.cheats = (uint8_t)om_launch_cheats(s_returns_online, g_prefs.set.cheats, per_ch);
    memcpy(g->opts.ckey, e->key, sizeof g->opts.ckey - 1);
    if (g->meta2[0] && strlen(g->meta2) + sizeof OM_SEP_DOT < sizeof g->meta2)
        strcat(g->meta2, OM_SEP_DOT);
    if (strlen(g->meta2) + strlen(om_loader_why(&ch)) < sizeof g->meta2)
        strcat(g->meta2, om_loader_why(&ch));
    if (g->opts.savetool && strlen(g->meta2) + sizeof OM_SEP_DOT + 34u < sizeof g->meta2) {
        strcat(g->meta2, OM_SEP_DOT);
        strcat(g->meta2, "Save tool: per-game saves paused");
    }
}

/* the launcher's screens continue the loading screen's look: the cover on screen now (VDP1 VRAM, intact until its
 * step 5) and the theme's colors */
static OM_COLD void give_launcher_look(om_launch_opts *o, uint16_t row)
{   /* the launcher's screens continue the loading screen's look: the launched game's own cover or none (never the
     * hero's whatever-it-shows: 2026-12-10, a room's game showed the Aether Online tile, R11's LINK TEST Daytona's) */
    uint32_t tex;
    int w, h, tall;
    if (om_art_launch_cover(row, &tex, &w, &h, &tall)) {
        o->art = tex;
        o->art_w = (uint8_t)w;
        o->art_h = (uint8_t)h;
    }
    o->sty[0] = g_style.txt;
    o->sty[1] = g_style.acc2;
    o->sty[2] = g_style.acc;
}

/* a game's loading screen and the hand-off, or back to the menu (a canceled or failed launch) */
static OM_COLD void run_launch(om_card *c, const om_tree *t, const om_card_bufs *bufs, om_load_game *g)
{
    om_load_env env;
    om_load_out out;
    fade_ctx fc;
    int ti;
    char theme_msg[OM_TOAST_MSG];
    om_online_keep.idx = s_started_idx;                     /* a switchboard disc keeps the call (onlink.c link_kind) */
    if (!(om_online_launch(OM_LK_NORMAL) & OM_ON_F_LAUNCH)) {   /* online: "Disconnect to play this?" first (its A */
        s_pending_launch = g; /* hangs up, then resume_pending_launch runs this again); else, */
        return;                                            /* before any SD read: LOADING, the UART quiet */
    }
    /* a per-game panel's early read of LOADBG.BIN (its HWRAM part) is adopted here, not read again */
#ifdef OMSAT_FAKECARD
    {   /* the adoption's cost (lwram_verify hashes up to 92 KB of LWRAM), before the fade-out */
        uint32_t v = om_v2_vblanks();
        uint16_t t = om_ut_frc();
        om_loading_preload_begin((uint8_t *)bufs->work, (uint32_t)sizeof *bufs->work);
        if (om_boot_diag()) {
            char line[41], h[12];
            strcpy(line, "ADOPT US");
            strcat(line, om_itoa(h, (int)om_ut_frc_us((uint16_t)(om_ut_frc() - t))));
            strcat(line, " VB");
            strcat(line, om_itoa(h, (int)(om_v2_vblanks() - v)));
            om_text_put(0, 20, line, 40);
        }
    }
#else
    om_loading_preload_begin((uint8_t *)bufs->work, (uint32_t)sizeof *bufs->work);
#endif
    fc.c = c; fc.t = t; fc.preload = 1; fc.vb_last = 0; fc.misses = 0;
    om_fade_out(MENU_FADE_MASK, MENU_FADE_MS, g_prefs.set.anim, fade_draw, &fc);
    env.sty = &g_style;
    env.anim = g_prefs.set.anim;
    env.fps = g_fps_x100;
    env.loaded = game_started;
    env.ctx = c;
    om_loading_run(g, launch_bufs(), &env, &out);
    om_diag_record_load(&out);   /* the diag screen's "last run" page -- out goes out of scope below */
    if (out.result == OM_LOAD_HANDOFF) om_audio_handoff();    /* every slot off, common word restored */
#ifndef OMSAT_FAKECARD
    if (out.result == OM_LOAD_HANDOFF)
        om_drive_now->start();                             /* does not return; the screen is black (faded) */
#else
#endif
    /* back to the menu, still black: its LWRAM data, theme and colors, then it fades up */
    read_saves_held();                                         /* the details card's "Saves in console" */
    om_art_invalidate();
    if (out.li.clobbered)
        om_card_reload_lw(c, bufs);
    om_loading_preload_drop();                             /* the work area: ONLINE.BIN read again if it was open */
    om_online_reload((uint8_t *)bufs->work);
    ti = om_themes_find(g_prefs.set.theme);
    {
        uint32_t ser = g_status_serial;
        show_theme(ti < 0 ? OM_THEME_SATURN : (uint16_t)ti);   /* the NBG1 bitmap and its palette (CRAM 256-511) */
        theme_msg[0] = 0;
        if (g_status_serial != ser) {                      /* a theme / BG.BIN error is kept */
            strncpy(theme_msg, g_status, sizeof theme_msg - 1);
            theme_msg[sizeof theme_msg - 1] = 0;
        }
    }
    rows_invalidate();
    g_content_serial++;
    draw_panels(c, 0); /* the panels back at once, while black (not 8 cells a frame) */
    om_v2_rects_flush();
    {
        if (out.result == OM_LOAD_FAILED) {
            om_status_show(out.msg);
            om_sfx(OM_SFX_ERROR);
            if (theme_msg[0])
                status_queue(theme_msg);
        } else if (theme_msg[0])
            om_status_show(theme_msg);
        else if (out.result == OM_LOAD_CANCEL)
            om_status_show("Launch canceled");
#ifdef OMSAT_FAKECARD                                      /* fake-only wording stays out of --app */
        else                                               /* the fake build stops short of the hand-off */
            om_status_show("Fake build: would hand off now");
#endif
    }
    om_audio_event(OM_AEV_MUSIC_RESUME);
    g_reset_latch = 1;
#ifdef OMSAT_FAKECARD
    g_diag_redraw = 1;
    if (om_boot_diag()) {   /* only with `fakecard --diag` */
        char line[41], n[12];
        strcpy(line, "LOAD R");
        strcat(line, om_itoa(n, out.result));
        strcat(line, " F");
        strcat(line, om_itoa(n, (int)out.frames));
        strcat(line, " M");
        strcat(line, om_itoa(n, (int)out.misses));
        strcat(line, " BG");
        strcat(line, om_itoa(n, (int)out.bg_frames));
        strcat(line, " L");
        strcat(line, om_itoa(n, (int)out.bg_wraps));
        strcat(line, " RC");
        strcat(line, om_itoa(n, out.rc));
        strcat(line, " FO");
        strcat(line, om_itoa(n, (int)fc.misses));               /* the menu's fade-out (preload) misses */
        strcat(line, " X");
        strcat(line, om_itoa(n, (int)out.crc_misses));          /* the one wrap CRC check (fake only) */
        strcat(line, " LT");
        strcat(line, om_itoa(n, (int)out.bg_late));             /* background V-blanks late */
        strcat(line, " PV");
        strcat(line, om_itoa(n, (int)out.pre_vbl));             /* LOADBG.BIN preload, V-blanks */
        om_text_put(0, 24, line, 40);
    }
#endif
    fc.preload = 0;
    fc.vb_last = 0;
    om_fade_in(MENU_FADE_MASK, MENU_FADE_MS, g_prefs.set.anim, fade_draw, &fc);
    frames_not_counted();
}

uint16_t g_room_row = 0xFFFFu;        /* Aether Online: the room's game (the helper's LOAD), else the row's */

#define OM_ROOM_COVER_TICKS 64u                 /* a room game's cover read at its launch: at most 64 art ticks (one
                                                 * 2 KB read each, ~8 ms on the user's card), then NO ART */

OM_COLD void launch_selected(om_card *c, const om_tree *t, Uint8 area, const om_card_bufs *bufs)
{
    int room = g_room_row != 0xFFFFu;                       /* the room's game (the helper's LOAD) */
    uint16_t row = room ? g_room_row : om_browse_selected(&g_list)->idx;
    static om_load_game g;
    s_pending_launch = 0;                                         /* g is refilled below: a parked launch's is gone */
    if (om_browse_close_fill(&g_list)) list_changed(0); /* its fill lives in ONLINE.BIN, which a launch overwrites */
    s_started_from[0] = 0;
    if (!room) om_browse_place(&g_list, s_started_from, sizeof s_started_from);
    s_from_room = (uint8_t)(room != 0);
    s_returns_online = (uint8_t)(room || om_browse_in_aether(&g_list, row)); /* ONLINE.INI ret=1 at the commit point */
    if (s_returns_online && !room && (g_panel.aonline || !DRIVE_CAN(OM_DRV_STARTS))) {
        g_picked_disc = 0xFFFFu;
        om_online_keep.idx = row;
        open_online(bufs, OM_ON_KEY_HOST);
        return;
    }
    uint16_t idx = g_picked_disc < c->lib.count && om_discset_row(&c->lib, g_picked_disc) == row
                   ? g_picked_disc : row;
    uint32_t discs = set_disc_count(c, row);
    om_lib_entry e, e1;
    om_game gm;
    int have;
    uint8_t rbits;
    g.label = NULL;                                        /* a game: "NOW LOADING" */
    {   /* what the loading screen shows: the details card's data, in the mockup's two meta lines */
        const om_sysid *ip = om_info_find(idx);
        uint32_t tex;
        int w, h, tall;
        have = game_lookup(c, idx, &e, &gm);
        e1 = e;
        e1.disc_total = 1;                                 /* "Disc n of m" is on the second meta line instead */
        game_title(c, row, &e1, have ? &gm : NULL, g.title, sizeof g.title);
        if (discs) e.disc_total = (uint8_t)discs;                /* "Disc n of N": the set's discs, not IP.BIN's m */
        om_load_meta(&e, have ? &gm : NULL, have ? om_gamesdb_genre(&c->db, gm.genre) : NULL, ip, g.meta1,
                     sizeof g.meta1, g.meta2, sizeof g.meta2);
        if (room && !om_art_shows(row))                    /* a room's game: its cover read now if it is not shown (the
                                                            * user's option C; shown or cached: no read) */
            om_art_fetch(c, t, row, OM_ROOM_COVER_TICKS, NULL);   /* back to back: its reads only, no frame waits */
        g.art = om_art_launch_cover(row, &tex, &w, &h, &tall);   /* this game's own cover, else NO ART */
        g.square = g.art ? !tall : placeholder_square(c);
        g.path = e.path;                                   /* in the LIBRARY.IDX pool (HWRAM s_libbuf) */
        g.area = area;
        rbits = ip ? ip->area_flags : e.area;              /* the compat lookup's region bits */
    }
    s_started_idx = idx;
    g_picked_disc = 0xFFFFu;
    g_room_row = 0xFFFFu;
    om_audio_event(OM_AEV_SELECT);
    om_audio_event(OM_AEV_MUSIC_PAUSE);                    /* the music fades out here */
    om_art_invalidate(); /* an in-flight art job closes its file: one SD file at a time */
    launch_opts(c, idx, &e, &g, room);                 /* after the art job, which stages in OM_LW_STAGE */
    give_launcher_look(&g.opts, row);
    /* the hand-off flag mirrors launch_opts' own om_igr_want result (g.opts.igr) -- not a second,
     * independently-fed om_igr_want call -- so this and the per-game options byte cannot disagree. */
    g.flags = g.opts.igr ? 0u : OM_HO_NO_IGR;
    if (!room) {
        const char *note = NULL;
        uint8_t flags = 0;
        compat_note(c, e.key, rbits, &note, &flags);
        if (om_pad_conflict(om_pad_kind(om_pad_port1_id(), 0), flags) &&
            !pad_warn(note ? note : "Use a standard pad")) {
            om_audio_event(OM_AEV_MUSIC_RESUME);
            om_status_show("Launch canceled");          /* the same text the loading screen's own cancel posts */
            return;
        }
    }
    if (s_ask_slot && !room && !slot_pick(g.opts.gid, &g.opts.slot)) {   /* Slot "Ask"; nothing written yet */
        om_audio_event(OM_AEV_MUSIC_RESUME);
        om_status_show("Launch canceled");
        return;
    }
    run_launch(c, t, bufs, &g);
}

/* Online's "Disconnect to play this?" answered (run_launch asked it): A hung up, the launch goes on; B, nothing */
OM_COLD void resume_pending_launch(om_card *c, const om_tree *t, const om_card_bufs *bufs, uint32_t of)
{
    om_load_game *g = s_pending_launch;
    if (!g || (of & OM_ON_F_SCREEN)) return;
    s_pending_launch = 0;
    if (of & OM_ON_F_ON) om_audio_event(OM_AEV_MUSIC_RESUME);   /* B: still online; the music faded at the launch */
    else { run_launch(c, t, bufs, g); idle_rearm(); }
}
