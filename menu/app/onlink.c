/* menu/app/onlink.c -- the link's frame: onglue.c's step, then what it lets the card and the screens do.
 * BSD-3-Clause. */
#ifndef OMSAT_FAKECARD
#include "onparts.h"
#include <string.h>
#include "art.h"
#include "audio.h"
#include "onabi.h"
#include "onart.h"
#include "onglue.h"
#include "drive.h"
#include "onpick.h"
#include "onterms.h"
#include "pad.h"
#include "sbc.h"

om_glue g_on_link;
uint32_t g_host_id;


/* the helper's LOAD (onglue.c keeps it in g_on_link.load): its game's library entry; none: LOADING "not here" */
static int load_one(const om_idx_line *l, void *ctx)
{
    uint16_t i;
    (void)ctx;
    if (l->id != g_on_link.load.game || (i = lib_dir(l->dir)) == 0xFFFFu) return 0;
    om_online_keep.idx = i;
    om_online_keep.cwx = l->cwx;
    g_launch_due = 1;
    return 1;
}

static void load_check(void)
{
    /* left (B in the count, removed): never launched */
    if (!g_on_ui.sess.in_room && !g_on_link.load_out) g_on_link.load.game = 0;
    /* the start's countdown first (onglue.c, OM_DL_COUNT) */
    if (g_launch_due || !g_on_link.load.game || g_on_ui.count) return;
    idx_scan_once(g_on_link.load.game, load_one, 0);
    if (g_launch_due) return;
    sbc_loading(g_on_link.load.game, true); /* not on this card: the helper tells the room, onui us */
    g_on_link.load.game = 0;
    if (!g_on_link.load_out) {
        om_lev e;
        memset(&e, 0, sizeof e);
        e.kind = OM_LE_START;
        e.step = 1;
        om_onui_event(&g_on_ui, &e);
    }
}

static om_ongame s_host_card;                     /* Host online's game: onui's card row 0, its id CREATE's */
static char s_host_title[OM_IDX_TITLE];
static uint16_t s_host_waiting = 0xFFFFu;          /* Host online waiting for a quiet frame (its library entry) */

/* Host online (OM_ON_KEY_HOST): the Launch Options game's ONLINE.IDX line, by its folder */
static int host_one(const om_idx_line *l, void *ctx)
{
    om_lib_entry e;
    om_libidx_entry(&g_card.lib, *(const uint16_t *)ctx, &e);
    if (!strstr(e.path, l->dir)) return 0;
    g_host_id = l->id;
    strncpy(s_host_title, l->display, sizeof s_host_title - 1u);   /* shown; the helper gets the id */
    s_host_card.title = s_host_title;
    s_host_card.versions = 1;
    s_host_card.g = l->g;
    return 1;
}

static void host_now(uint16_t at)
{   /* no ONLINE.IDX line for it: the Online row's way (Go online?, or the Lobby) */
    g_host_id = 0;
    if (at < g_card.lib.count) idx_scan_asked(host_one, &at);
    if (g_host_id) {
        om_onui_set_card(&s_host_card, 1);
        om_glue_set_games(&g_on_link, &g_host_id, 1);
        om_onui_host(&g_on_ui, 0);
    } else { g_on_ui.sc = OM_SC_LIBRARY; g_on_ui.sel = 0; om_onui_press(&g_on_ui, OM_PK_A); }
}

uint32_t host(uint16_t at)
{
    if (om_glue_quiet(&g_on_link)) { host_now(at); link_pressed(0); }
    else s_host_waiting = at;                                     /* a reply is due: at the next quiet frame */
    return OM_ON_F_OK;
}

/* The call that sends a stamp (onglue.h om_glue_do_disc_fn): the shared client's (online/sbc.c). With 0 the glue asks
 * for no stamp and sends the plain messages. */
#define DISC_SEND sbc_room_do_disc
void link_init(void)
{
    g_on_link.debug = om_online_keep.debug;
    g_on_link.nodrive = !(om_drive_now->can & OM_DRV_STARTS);
    games_load();
    /* else the helper loads its own discs */
    if (!g_on_link.nodrive) om_glue_set_disc(&g_on_link, disc_stamp, DISC_SEND);
}

void link_touched(void) { g_on_link.touched = 1; }


void link_tick(void)
{
    if (g_on_ui.sc != OM_SC_CHANGE_GAME) g_pick_ready = g_pick_checking = g_games_due = 0;
    /* the list drawn first */
    if (g_games_due && !--g_games_due && g_on_ui.act.kind == OM_LA_NONE) g_on_ui.act.kind = OM_LA_GAMES;
    {   /* a connect the player started, once for each */
        static uint8_t seen;
        if (g_on_ui.act.kind != OM_LA_CONNECT) seen = 0;
        else if (!seen) { seen = 1; my_connect(); }
    }
    om_glue_step(&g_on_link, &g_on_ui, g_frames);
    idx_close();                                           /* MY_GAMES' file, if HELLO's step left it open */
    g_players_ask = 0; /* ... and its read, if it was the player's (my_game_at) */
    g_n_online = om_glue_players(&g_on_link);
    if (g_pick_ready && g_on_link.games_gen != g_pick_gen) { /* the helper's answer: who has what, re-sorted */
        g_pick_gen = g_on_link.games_gen;
        if (g_on_link.ngames) { pick_map(); g_pick_changed = 1; }
        else pick_list_card();                                  /* none read: the card's list stays */
        g_pick_checking = 0;
    }
    if (om_glue_quiet(&g_on_link)) {                             /* the card's reads: between POLLs only */
        if (g_on_link.nodrive && g_on_ui.sess.st == OM_SS_ONLINE) helper_games();
        /* its request: next tick */
        if (s_host_waiting != 0xFFFFu) { uint16_t at = s_host_waiting; s_host_waiting = 0xFFFFu; host_now(at); }
        if (g_on_ui.sess.st == OM_SS_ONLINE) cache_tick();
        if (g_title_missing) titles_read();
        load_check();
        if (g_on_link.rgame != g_cover_id) {                       /* one game's library entry a frame (lib_dir) */
            g_cover_id = g_on_link.rgame;
            g_cover_lib = g_cover_id ? lib_of(g_cover_id, 0) : 0xFFFFu;
        } else
            om_onart_step(&g_covers, lib_of, 0);
    }
    pick_list();
    lobby_fill();
    g_on_lobby.room_ok = g_pick_ready;
    g_on_lobby.checking = g_pick_checking;
    /* its start was cancelled before the launch went */
    if (g_launch_due == 1 && !g_on_link.load.game) g_launch_due = 0;
    rows_covers();
    cover_set((uint8_t)!om_glue_quiet(&g_on_link));
    om_audio_hold = (uint8_t)om_glue_sd_hold(&g_on_link);        /* the music's refill waits for the reply (audio.h) */
}

void link_pressed(uint8_t st0)
{
    (void)st0;
    if (g_on_ui.act.kind != OM_LA_NONE) link_tick();   /* at once: a Disconnect leaves no tick behind it */
}

/* before LAUNCHER.BIN's body is read: LOADING to the helper, then the UART quiet with the call left up (the game's own
 * code redials the helper) */
uint8_t link_prelaunch(uint32_t *game) { return (uint8_t)om_glue_prelaunch(&g_on_link, game); }

void link_exit(void)
{
    static uint8_t once;
    if (!once++ && om_glue_exit(&g_on_link)) online_ret_mark();
    modem_forget();
}

void link_shutdown(void)
{
    uint8_t unread = g_on_link.my_unread, nodrive = g_on_link.nodrive;
    if (g_on_link.st >= OM_GS_NAME) sbc_bye(0);
    om_nh_hangup();
    om_glue_init(&g_on_link);
    g_on_link.debug = om_online_keep.debug;
    g_on_link.nodrive = nodrive;
    om_pad_remote = 0;
    om_glue_set_my_games(&g_on_link, g_n_my_games, my_game_at);
    /* else the helper loads its own discs */
    if (!g_on_link.nodrive) om_glue_set_disc(&g_on_link, disc_stamp, DISC_SEND);
    g_on_link.my_unread = unread;
    om_art_want_lib = 0;                                   /* the library's own art again */
    om_art_want_near[0] = om_art_want_near[1] = 0;
    om_art_hold = 0;
    om_audio_hold = 0;
}

static uint32_t s_launch_id;
static int id_one(const om_idx_line *l, void *ctx)
{
    om_lib_entry e;
    om_libidx_entry(&g_card.lib, *(const uint16_t *)ctx, &e);
    if (!strstr(e.path, l->dir)) return 0;
    s_launch_id = l->id;
    return 1;
}

uint8_t link_kind(uint8_t kind, uint16_t at)
{
    uint8_t k;
    s_launch_id = 0;
    for (k = 0; g_cache_ok && k < g_cache_n && !s_launch_id; k++)
        if (g_cache_lib[k] == at) s_launch_id = g_cache_id[k];
    if (!s_launch_id && at < g_card.lib.count && om_glue_quiet(&g_on_link)) idx_scan_asked(id_one, &at);
    return om_glue_launch_kind(&g_on_link, kind, s_launch_id);
}

void link_pad(void)
{
    if (!g_on_link.debug) return;
    om_pad_remote = om_glue_pad(g_frames);
    om_pad_remote_end = g_frames + 2u;                     /* released if the overlay stops ticking */
}

void link_back(void) { om_glue_back(&g_on_link, &g_on_ui, g_frames); } /* back from a room's game: on our room,
    after
                                                                       * B Stay offline's few seconds */

int sd_free(void) { return om_glue_quiet(&g_on_link); }   /* no helper reply due: the card may be used */

uint32_t picked(void) { return pick_take(om_online_keep.idx); }

void game_list(void)
{
    if (g_on_ui.act.kind == OM_LA_GAMES) { g_on_ui.act.kind = OM_LA_NONE; g_games_due = 8; }
    else if (g_on_ui.sc == OM_SC_CHANGE_GAME && !g_pick_ready && !g_games_due && !(sbc_helper_caps & SB_CAP_MENU))
        g_games_due = 8; /* no MY_GAMES: its list is its own folder, not the card's */
    pick_list();
}
void terms_tick(void)
{
    int which = om_terms_want();
    if (which >= 0 && om_glue_quiet(&g_on_link)) terms_load((uint8_t)which);
}
#endif
