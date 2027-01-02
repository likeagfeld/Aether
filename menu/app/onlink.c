/* menu/app/onlink.c -- the link's frame: onglue.c's step, then what it lets the card and the screens do.
 * BSD-3-Clause. */
#ifndef OMSAT_FAKECARD
#include "onparts.h"
#include <string.h>
#include "art.h"
#include "audio.h"
#include "drive.h"
#include "onabi.h"
#include "onterms.h"
#include "pad.h"

om_glue g_on_link;
#define DISC_SEND sbc_room_do_disc                      /* the call that sends a stamp (onglue.h om_glue_do_disc_fn) */
#define GAMES_DELAY 8u                                  /* frames: Change game's list is drawn first */

static void link_set_disc(void)
{   /* with no drive the helper loads its own discs */
    if (!g_on_link.nodrive) om_glue_set_disc(&g_on_link, disc_stamp, DISC_SEND);
}

void link_init(void)
{
    g_on_link.debug = om_online_keep.debug;
    g_on_link.nodrive = !(om_drive_now->can & OM_DRV_STARTS);
    g_on_link.ram4 = om_online_keep.cart_id == OM_CART_RAM4;
    games_load();
    link_set_disc();
}

void link_touched(void) { g_on_link.touched = 1; }
int sd_free(void) { return om_glue_quiet(&g_on_link); }

/* --- the disc behind a library entry, in ONLINE.IDX --- */
typedef struct { const char *image; int (*found)(const om_idx_line *l); } disc_wanted;

static int disc_one(const om_idx_line *l, void *ctx)
{
    const disc_wanted *want = (const disc_wanted *)ctx;
    return strstr(want->image, l->dir) ? want->found(l) : 0;
}

static void disc_of_entry(uint16_t entry, int (*found)(const om_idx_line *l))
{   /* the player's: one try */
    disc_wanted want = { lib_path(entry), found };
    idx_scan_asked(disc_one, &want);
}

/* --- Host online, with the game of Launch Options --- */
uint32_t g_host_id;
static om_ongame s_host_card;                           /* onui's card row 0 */
static char s_host_title[OM_IDX_TITLE];
static uint16_t s_host_waiting = NO_ENTRY;              /* the entry, until a quiet frame */

static int host_found(const om_idx_line *l)
{
    g_host_id = l->id;
    strncpy(s_host_title, l->display, sizeof s_host_title - 1u);
    s_host_card.title = s_host_title;
    s_host_card.versions = 1;
    s_host_card.g = l->g;
    return 1;
}

static void host_now(uint16_t at)
{
    g_host_id = 0;
    if (at < g_card.lib.count) disc_of_entry(at, host_found);
    if (g_host_id) {
        om_onui_set_card(&s_host_card, 1);
        om_glue_set_games(&g_on_link, &g_host_id, 1);
        om_onui_host(&g_on_ui, 0);
    } else {                                            /* not an online game: the Online row's way */
        g_on_ui.sc = OM_SC_LIBRARY;
        g_on_ui.sel = 0;
        om_onui_press(&g_on_ui, OM_PK_A);
    }
}

uint32_t host(uint16_t at)
{
    if (!om_glue_quiet(&g_on_link)) s_host_waiting = at;
    else {
        host_now(at);
        link_pressed();
    }
    return OM_ON_F_OK;
}

/* --- a room's start: the helper's LOAD, kept in g_on_link.load --- */
static int load_one(const om_idx_line *l, void *ctx)
{
    uint16_t entry;
    (void)ctx;
    if (l->id != g_on_link.load.game || (entry = lib_dir(l->dir)) == NO_ENTRY) return 0;
    om_online_keep.idx = entry;
    om_online_keep.cwx = l->cwx;
    om_online_keep.room_of[0] = 0;
    if (g_on_ui.sess.in_room && !g_on_ui.is_host)
        strncpy(om_online_keep.room_of, om_room_host(&g_on_ui.room), sizeof om_online_keep.room_of - 1u);
    g_launch_due = 1;
    return 1;
}

static void load_not_here(void)
{   /* the helper tells the room, onui us */
    om_lev e;
    sbc_loading(g_on_link.load.game, true);
    g_on_link.load.game = 0;
    if (g_on_link.load_outside) return;
    memset(&e, 0, sizeof e);
    e.kind = OM_LE_START;
    e.step = 1;
    om_onui_event(&g_on_ui, &e);
}

static void load_check(void)
{   /* after the countdown; never once we left the room */
    if (!g_on_ui.sess.in_room && !g_on_link.load_outside) g_on_link.load.game = 0;
    if (g_launch_due || !g_on_link.load.game || g_on_ui.count) return;
    idx_scan_once(g_on_link.load.game, load_one, 0);
    if (!g_launch_due) load_not_here();
}

/* --- the frame --- */
static void connect_begins(void)
{   /* a connect the player started gives MY_GAMES' read its one try. The menu's own redials do not: a dead card would
     * go round (a connect, a timeout, the call lost, a redial) */
    static uint8_t s_seen;
    int connecting = g_on_ui.act.kind == OM_LA_CONNECT;
    if (connecting && !s_seen) g_my_games_asked = 1;
    s_seen = (uint8_t)connecting;
}

static void cover_step(void)
{   /* one game's library entry a frame: our room's, then a listed one's */
    if (g_on_link.room_game == g_cover_id) {
        om_onart_step(&g_covers, lib_of, 0);
        return;
    }
    g_cover_id = g_on_link.room_game;
    g_cover_lib = g_cover_id ? lib_of(g_cover_id, 0) : NO_ENTRY;
}

static void quiet_frame(void)
{   /* no reply is due: what the card is read for */
    int online = g_on_ui.sess.st == OM_SS_ONLINE;
    if (g_on_link.nodrive && online) helper_games();
    if (s_host_waiting != NO_ENTRY) {
        uint16_t at = s_host_waiting;
        s_host_waiting = NO_ENTRY;
        host_now(at);
    }
    if (g_on_ui.sess.st == OM_SS_ONLINE) cache_tick();
    if (g_title_missing) titles_read();
    load_check();
    cover_step();
}

void link_tick(void)
{
    if (g_on_ui.sc != OM_SC_CHANGE_GAME) g_pick_ready = g_pick_checking = g_games_due = 0;
    if (g_games_due && !--g_games_due && g_on_ui.act.kind == OM_LA_NONE) g_on_ui.act.kind = OM_LA_GAMES;
    connect_begins();
    om_glue_step(&g_on_link, &g_on_ui, g_frames);
    g_on_ui.lost = (uint8_t)(g_on_link.back && !g_on_link.kept && g_on_link.stage >= OM_GS_DIAL);
    idx_close();                                        /* HELLO's step may have left it open for MY_GAMES, */
    g_players_ask = 0;                                  /* and the player's ask with it (my_game_at) */
    g_n_online = om_glue_players(&g_on_link);
    pick_answer();
    if (om_glue_quiet(&g_on_link)) quiet_frame();
    pick_list();
    lobby_fill();
    if (g_launch_due == 1 && !g_on_link.load.game) g_launch_due = 0;   /* cancelled before the launch went */
    rows_covers();
    cover_set((uint8_t)!om_glue_quiet(&g_on_link));
    om_audio_hold = (uint8_t)om_glue_sd_hold(&g_on_link);
}

void link_pressed(void)
{   /* at once: a Disconnect leaves no tick behind it */
    if (g_on_ui.act.kind != OM_LA_NONE) link_tick();
}

void game_list(void)
{   /* a helper with no MY_GAMES has its own folder's games, not the card's: asked by itself */
    if (g_on_ui.act.kind == OM_LA_GAMES) {
        g_on_ui.act.kind = OM_LA_NONE;
        g_games_due = GAMES_DELAY;
    } else if (g_on_ui.sc == OM_SC_CHANGE_GAME && !g_pick_ready && !g_games_due && !(sbc_helper_caps & SB_CAP_MENU))
        g_games_due = GAMES_DELAY;
    pick_list();
}

uint32_t picked(void) { return pick_take(om_online_keep.idx); }

void link_pad(void)
{
    if (!g_on_link.debug) return;
    om_pad_remote = om_glue_pad(g_frames);
    om_pad_remote_end = g_frames + 2u;                  /* released if the overlay stops ticking */
}

void terms_tick(void)
{
    int which = om_terms_want();
    if (which >= 0 && om_glue_quiet(&g_on_link)) terms_load((uint8_t)which);
}

/* --- a launch, the way out, and back --- */
static uint32_t s_launch_id;
static int launch_found(const om_idx_line *l)
{
    s_launch_id = l->id;
    return 1;
}

uint32_t disc_id(uint16_t at)
{
    uint8_t k;
    s_launch_id = 0;
    for (k = 0; g_cache_ok && k < g_cache_n && !s_launch_id; k++)
        if (g_cache_lib[k] == at) s_launch_id = g_cache_id[k];
    if (!s_launch_id && at < g_card.lib.count && om_glue_quiet(&g_on_link)) disc_of_entry(at, launch_found);
    return s_launch_id;
}

uint8_t link_kind(uint8_t kind, uint16_t at) { return om_glue_launch_kind(&g_on_link, kind, disc_id(at)); }

uint8_t link_prelaunch(uint32_t *game) { return (uint8_t)om_glue_prelaunch(&g_on_link, game); }
int link_coming_back(const char **wait) { return om_glue_coming_back(&g_on_link, g_frames, wait); }
void link_back(void) { om_glue_back(&g_on_link, &g_on_ui, g_frames); }

void link_exit(void)
{
    static uint8_t s_done;
    if (!s_done++ && om_glue_exit(&g_on_link)) online_ret_mark();
    modem_forget();
}

void link_shutdown(void)
{   /* what the card said of its games stands: there is no new read at the next connect to say it */
    uint8_t unread = g_on_link.my_games_unread, nodrive = g_on_link.nodrive;
    if (g_on_link.stage >= OM_GS_NAME) sbc_bye(0);
    modem_hangup();
    om_glue_init(&g_on_link);
    g_on_link.debug = om_online_keep.debug;
    g_on_link.nodrive = nodrive;
    g_on_link.ram4 = om_online_keep.cart_id == OM_CART_RAM4;
    om_pad_remote = 0;
    om_glue_set_my_games(&g_on_link, g_n_my_games, my_game_at);
    link_set_disc();
    g_on_link.my_games_unread = unread;
    om_art_want_lib = 0;                                /* the library's own art again */
    om_art_want_near[0] = om_art_want_near[1] = 0;
    om_art_hold = 0;
    om_audio_hold = 0;
}
#endif
