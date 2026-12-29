/* menu/app/onnet.c -- ONLINE.BIN's entry. BSD-3-Clause. */
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include "sgl.h"
#include "onabi.h"
#include "ondraw.h"
#include "status.h"
#include "anim.h"                           /* OM_TOAST_MSG: a status line's size */
#include "onlink_fake.h"
#include "onui.h"
#include "onterms.h"
#include "nlc.h"
#include "vdp2theme.h"
#include "hang.h"
#include "audio.h"
#include "fatal.h"
#include "sd.h"
#include "onini.h"
#include "pad.h"                            /* om_pad_remote: DEBUG.INI's remote pad */

extern char __on_img_len[], __on_bss_start[], __on_bss_end[];
static int n_init(void);
static uint32_t n_tick(uint32_t frame);
static uint32_t n_press(uint16_t press, uint16_t rep);
static void n_draw(const om_style *s, uint16_t vis, uint32_t frame, uint32_t fps);
static const char *n_badge(void);
static void n_prelaunch(void);
static void n_shutdown(void);
static uint32_t n_launch(uint8_t kind);

__attribute__((section(".onhdr"), used)) const om_on_hdr om_on_header = {
    OM_ON_MAGIC, OM_ON_VERSION, (uint32_t)__on_img_len, (uint32_t)__on_bss_start, (uint32_t)__on_bss_end,
    n_init, n_tick, n_press, n_draw, n_badge, n_prelaunch, n_shutdown, n_launch };

/* the client's frame clock (nlc.h: switchboard's main.c owns it there): V-blanks, so a request's wait ends */
uint32_t g_frames, g_fps = 60;
void tick(void) { g_frames = om_v2_vblanks(); }
void tick_quiet(void)
{
    g_frames = om_v2_vblanks();
    OM_HANG_BEAT();
}
bool before(uint32_t deadline) { return (int32_t)(g_frames - deadline) < 0; }

static om_onui g_on_ui;
static om_onini g_on_ini; /* ONLINE.INI as last read or written; g_on_ini_ok: the card answered for it */
static uint8_t g_on_ini_ok, g_on_ini_tries;           /* g_on_ini_tries: tries left to write it (prefs_due) */
static uint8_t s_slowed;                      /* a call at 28800 answered nothing: this boot's next are at 14400 */
static om_odlobby g_on_lobby;                      /* the lobby as the link knows it (the screens' lists) */
static char s_badge_text[16];                    /* "255 INVITE", "ONLINE . 255": 14 B at most */
static uint8_t s_n_online;                   /* online, from the link (the badge's n) */
static uint8_t s_invites_seen;                      /* invites already announced in the library (its toast) */
static uint8_t s_launch_due;
static uint8_t s_pick_ready;                   /* Change game's list is read (OM_ON_F_ROOM, pick_list_card) */
static uint8_t s_pick_changed;                    /* its rows changed under the menu's list (OM_ON_F_RESORT, once) */

/* /aether/ONLINE.IDX's reader, for both links (the fake card has one too, fakecard.py): a scan opens the file, reads it
 * in order (om_idx_scan) and lets it go */
#include "card.h"
#include "libidx.h"
#include "satiator.h"
#include "art.h"
#include "onart.h"
#include "onglue.h"
#include "onpick.h"
#include "drive.h"
#include "keep.h"
#include "popup.h"
#include "ongames.h"
#include "satfs.h"
extern om_card g_card;
#define IDX_PATH "/aether/ONLINE.IDX"
static uint32_t s_idx_size;                    /* the file's size at n_init (0: none) */
static int s_idx_fd = -1;
static const char *s_idx_text; /* no card: the same lines in memory, from the helper's games (ongames.h) */
static uint32_t s_idx_text_len;
static uint32_t s_idx_at;                       /* where s_idx_fd is (om_sd_read_seq) */

/* Every card command Online asks for itself: one unanswered is a full timeout with the menu stopped (about 28 s on
 * hardware), so after one none is asked until the card has answered another command (s_diag.ok moved) */
#define OM_IDX_TRIES 3u
#define OM_IDX_GAP_S 120u
#define OM_IDX_ONCE_S 60u                   /* idx_scan_once: the helper's START_LOAD_S, a room's wait for its LOAD */
static uint32_t s_silent_since;                    /* a command the card did not answer: its answered ones by then
                                             * (s_diag.ok), + 1 */
static uint32_t s_next_unasked;                    /* the frame from which the next unasked read may come */
static uint8_t s_unanswered;                    /* commands unanswered, of the reads nobody asked for */
static uint8_t s_players_ask;                   /* a read the player asked for is under way (card_ask_begin) */
static uint32_t s_ask_timeouts;                       /* ... s_diag.tmo at its start */
static int card_silent(void) { return s_silent_since == s_diag.ok + 1u; }
/* 1: no read that nobody asked for (the games' list, titles, covers). At most OM_IDX_TRIES unanswered a session, and
 * OM_IDX_GAP_S apart, then twice that: a card can answer reads and still stall on every path */
static int card_hold(void)
{
    return s_unanswered >= OM_IDX_TRIES || card_silent()
        || (s_silent_since && (int32_t)(g_frames - s_next_unasked) < 0);
}
static void card_asked(uint32_t t)           /* t: s_diag.tmo before the command (the card's unanswered ones so far) */
{
    if (s_diag.tmo == t) return;
    s_silent_since = s_diag.ok + 1u;
    if (!s_players_ask && s_unanswered < OM_IDX_TRIES) s_unanswered++;
    s_next_unasked = g_frames + (s_unanswered ? s_unanswered : 1u) * OM_IDX_GAP_S * g_fps;
}
/* a read the player asked for (a press, a room's start) gets one try whatever the card did before: with the music off
 * nothing else asks it. Unanswered, the rest of that ask is refused; not one of the OM_IDX_TRIES */
static void card_ask_begin(void) { s_silent_since = 0; s_players_ask = 1; s_ask_timeouts = s_diag.tmo; }
static int card_ask_end(void)                /* 1: the card answered all of it */
{
    s_players_ask = 0;
    if (s_diag.tmo != s_ask_timeouts) return 0;
    s_unanswered = 0;
    return 1;
}
static int idx_read(uint32_t off, void *dst, uint32_t len)
{
    uint32_t t = s_diag.tmo;
    int r;
    if (card_silent()) return -1;
    if (s_idx_text) { memcpy(dst, s_idx_text + off, len); return 0; }
    if (s_idx_fd < 0) {
        om_art_invalidate();
        if ((s_idx_fd = om_sd_open(IDX_PATH)) < 0) { card_asked(t); return -1; }
        s_idx_at = 0;
    }
    r = om_sd_read_seq(s_idx_fd, &s_idx_at, off, dst, len) < 0 ? -1 : 0;
    card_asked(t);
    return r;
}
static void idx_close(void)
{
    if (s_idx_fd >= 0) s_close(s_idx_fd);
    s_idx_fd = -1;
}
static void idx_size_read(void)
{
    uint32_t t = s_diag.tmo;
    s_idx_size = 0;
    if (card_silent()) return;
    if (s_idx_text) { s_idx_size = s_idx_text_len; return; }
    om_art_invalidate();
    if (om_sd_size(IDX_PATH, &s_idx_size) != 0) s_idx_size = 0;
    card_asked(t);
}
static int idx_scan(int (*each)(const om_idx_line *l, void *ctx), void *ctx)
{
    int r;
    idx_size_read();
    r = s_idx_size ? om_idx_scan(idx_read, s_idx_size, 0, 0, each, ctx) : 0;
    idx_close();
    return r;
}
static int idx_scan_asked(int (*each)(const om_idx_line *l, void *ctx), void *ctx)
{
    int r;
    card_ask_begin();
    r = idx_scan(each, ctx);
    card_ask_end();
    return r;
}
/* ... one such try for a thing asked more than once (a room's LOAD: the helper sends it again while the start
 * stands, up to its START_EXPIRE_S): the same key again within OM_IDX_ONCE_S of the last time is not a new ask */
static uint32_t s_once_key, s_once_end;
static int idx_scan_once(uint32_t key, int (*each)(const om_idx_line *l, void *ctx), void *ctx)
{
    int again = key == s_once_key && (int32_t)(g_frames - s_once_end) < 0;
    s_once_key = key;
    s_once_end = g_frames + OM_IDX_ONCE_S * g_fps;
    return again ? idx_scan(each, ctx) : idx_scan_asked(each, ctx);
}
/* a disc's library entry, by its folder (0xFFFF: not in the library) */
static uint16_t lib_dir(const char *dir)
{
    uint32_t i;
    om_lib_entry e;
    for (i = 0; i < g_card.lib.count; i++) {
        om_libidx_entry(&g_card.lib, i, &e);
        if (strstr(e.path, dir)) return (uint16_t)i;
    }
    return 0xFFFFu;
}
static uint16_t s_cover_lib = 0xFFFFu;
static om_onart s_covers;                       /* the listed rooms' games -> library entries */
static void cover_set(uint8_t hold)
{
    om_art_hold = hold;
    om_onart_cover(&s_covers, &g_on_ui, s_cover_lib, &om_art_want_lib, om_art_want_near);
}
static void rows_covers(void)
{   /* each listed room's cover (g_on_lobby.r[].lib) */
    uint8_t i;
    for (i = 0; i < g_on_lobby.nr; i++) g_on_lobby.r[i].lib = om_onart_row(&s_covers, i);
}

#ifdef OMSAT_FAKECARD
/* the fake link: a script of events, one every FAKE_GAP frames, and a lobby and rooms out of the canvas boards */
static om_lfake s_fake;
static uint32_t s_fake_next;
static uint8_t s_fake_guests;                   /* the next of k_fake_guest to enter our room (host) */
static uint8_t s_fake_invited;                    /* RUDGER's invite sent */
#define FAKE_GAP 150u                         /* 2.5 s a step: each checklist state can be captured */
static const om_ongame k_fake_card[] = {
    { "Bomberman", 1, { 10, 2, 1 }, { 0 } }, { "Death Tank Zwei", 1, { 7, 2, 1 }, { 0 } },
    { "Guardian Heroes", 1, { 6, 2, 1 }, { 0 } }, { "Winter Heat", 1, { 4, 2, 1 }, { 0 } },
    { "Sega Rally Plus", 2, { 2, 2, 1 }, { "USA", "Japan", 0 } } };
static const om_odroom k_fake_rooms[] = {   /* host, game, people, flags, handle, ping, cover, seats, taken */
    { "RUDGER", "Bomberman", 15, 0, 1, 24, 0, 10, 10 }, { "LEO", "Sega Rally Plus", 3, 0, 2, 31, 0, 2, 2 },
    { "ORIN", "Keriotosse", 15, 0, 3, 40, 0, 4, 4 }, { "MAYU", "Guardian Heroes", 5, 0, 4, 88, 0, 6, 4 },
    { "", "Fighters Megamix", 2, OM_ODR_PRIVATE, 5, 0xFFFF, 0, 2, 2 } };
static const om_odpeer k_fake_peers[] = {
    { "RUDGER", OM_ODP_ROOM, 1, "RUDGER's room \xC2\xB7 Bomberman", 24 }, { "ORIN", OM_ODP_LOBBY, 2, 0, 31 },
    { "MAYU", OM_ODP_PLAYING, 3, "Guardian Heroes", 88 }, { "SAM", OM_ODP_LOBBY, 4, 0, 35 },
    { "LEO", OM_ODP_ROOM, 5, "LEO's room \xC2\xB7 Sega Rally Plus", 31 }, { "KAZ", OM_ODP_LOBBY, 6, 0, 62 },
    { "ANNA", OM_ODP_LOBBY, 7, 0, 28 }, { "PETE", OM_ODP_LOBBY, 8, 0, 45 }, { "YUKI", OM_ODP_LOBBY, 9, 0, 140 } };
static const struct { const char *n; uint16_t ms; } k_fake_ping[] = {
    { "RUDGER", 24 }, { "ORIN", 31 }, { "MAYU", 88 }, { "TOMMY", 40 }, { "DAN", 52 }, { "NINA", 70 } };
static void fake_pings(void)
{   /* the room's members as the helper would ping them (ours unknown) */
    uint8_t i, k;
    for (i = 0; i < g_on_ui.room.n; i++)
        for (k = 0; k < sizeof k_fake_ping / sizeof k_fake_ping[0]; k++)
            if (!strcmp(g_on_ui.room.m[i].name, k_fake_ping[k].n)) g_on_ui.room.m[i].ping = k_fake_ping[k].ms;
}
/* our room's guests for the layout: four take seats and are ready, one watches, one is invited */
static const char *const k_fake_guest[] = { "RUDGER", "ORIN", "MAYU", "TOMMY", "DAN", "KAZ" };

static void fake_push(uint8_t kind, uint8_t step, const char *who)
{
    om_lev e;
    memset(&e, 0, sizeof e);
    e.kind = kind; e.step = step;
    strcpy(e.who, who); strcpy(e.room, who);
    om_lfake_push(&s_fake, &e);
}
static void fake_lobby(void)
{
    memcpy(g_on_lobby.r, k_fake_rooms, sizeof k_fake_rooms);
    memcpy(g_on_lobby.p, k_fake_peers, sizeof k_fake_peers);
    g_on_lobby.nr = sizeof k_fake_rooms / sizeof k_fake_rooms[0];
    g_on_lobby.np = sizeof k_fake_peers / sizeof k_fake_peers[0];
    g_on_lobby.online = 23;
}
static uint8_t s_fake_calls;
static void fake_connect(void)
{   /* the first call is not answered (F1.b2, Try again), the next one gets through */
    om_lfake_init(&s_fake);
    fake_push(OM_LE_STEP_OK, OM_STEP_MODEM, "");
    fake_push(s_fake_calls++ ? OM_LE_STEP_OK : OM_LE_STEP_FAIL, OM_STEP_PC, "");
    fake_push(OM_LE_STEP_OK, OM_STEP_LOBBY, "");
    s_fake_next = g_frames + FAKE_GAP;
}
static const struct { const char *host, *game; om_game_rules g; const char *seat[10], *line[6], *watch[6];
                      } k_fake_room[] = {
    { "RUDGER", "Bomberman", { 10, 2, 1 },
      { "RUDGER", "KAZ", "ANNA", "PETE", "YUKI", "SAM", "LEO", "DAN", "IVY", "OTTO" },
      { "MAYU", "", "BRUNO" }, { "TOMMY", "NINA", "KEIRA" } },
    { "ORIN", "Keriotosse", { 4, 2, 1 }, { "ORIN", "KAZ", "ANNA", "LEO" },
      { "MAYU", "", "SAM", "YUKI", "PETE", "DAN" }, { "TOMMY", "NINA", "KEIRA", "BRUNO", "IVY", "OTTO" } },
    { "LEO", "Sega Rally Plus", { 2, 2, 1 }, { "LEO", "KAZ" }, { "" }, { "NINA" } },
    { "", "Guardian Heroes", { 6, 2, 1 }, { "", "MAYU", "ORIN", "TOMMY" }, { 0 }, { "NINA" } } };
static void fake_member(const char *n, uint8_t seat, int wait)
{
    om_member *m = &g_on_ui.room.m[g_on_ui.room.n++];
    memset(m, 0, sizeof *m);
    strcpy(m->name, *n ? n : g_on_ui.me);
    m->role = seat ? OM_RM_PLAYER : OM_RM_WATCHER;
    m->seats = seat ? (uint16_t)(1u << (seat - 1u)) : 0;
    m->st = seat && (seat & 1u) ? OM_ST_READY : OM_ST_NOT_READY;
    if (wait) m->queue = ++g_on_ui.room.qseq;
}
static void fake_guest(const char *host, int watch)
{   /* the room joined (a guest): its seats, its wait line (we are in it) and those watching, by its host */
    uint8_t c = 0, i;
    char h[OM_NAME_MAX + 1];
    (void)watch;
    strcpy(h, host);
    while (c < sizeof k_fake_room / sizeof k_fake_room[0] - 1u && strcmp(k_fake_room[c].host, h)) c++;
    om_room_init(&g_on_ui.room, h, &k_fake_room[c].g, 0);
    g_on_ui.room.n = 0;
    for (i = 0; i < 10 && k_fake_room[c].seat[i]; i++)
        fake_member(*k_fake_room[c].seat[i] ? k_fake_room[c].seat[i] : h, (uint8_t)(i + 1u), 0);
    g_on_ui.room.host = 0;
    for (i = 0; i < 6 && k_fake_room[c].line[i]; i++) fake_member(k_fake_room[c].line[i], 0, 1);
    for (i = 0; i < 6 && k_fake_room[c].watch[i]; i++) fake_member(k_fake_room[c].watch[i], 0, 0);
    fake_pings();
    g_on_lobby.game = k_fake_room[c].game;
}
static void fake_cover(void);
static void link_tick(void)
{
    om_lev e;
    fake_cover();
    /* our guests come in */
    if (g_on_ui.sc == OM_SC_ROOM && g_on_ui.is_host && s_fake_guests < 6 && !before(s_fake_next)) {
        const char *n = k_fake_guest[s_fake_guests++];
        if (s_fake_guests == 6) om_room_invite(&g_on_ui.room, g_on_ui.me, n);
        else {
            om_room_join(&g_on_ui.room, n, s_fake_guests == 5);
            om_room_set_ready(&g_on_ui.room, n, 1);
            fake_pings();
        }
        s_fake_next = g_frames + 60u;
    }
    if (!s_fake.n || before(s_fake_next) || !om_lfake_pop(&s_fake, &e)) return;
    om_onui_event(&g_on_ui, &e);
    if (e.kind == OM_LE_STEP_OK && e.step >= OM_STEP_LOBBY) { s_n_online = 23; fake_lobby(); }
    s_fake_next = g_frames + FAKE_GAP;
}
static void link_pressed(uint8_t st0)
{
    uint8_t k = g_on_ui.act.kind, watch = (uint8_t)g_on_ui.act.b;
    (void)st0;
    memset(&g_on_ui.act, 0, sizeof g_on_ui.act);
    if (k == OM_LA_CONNECT) fake_connect();
    if (k == OM_LA_DISCONNECT) { om_lfake_init(&s_fake); s_n_online = 0; memset(&g_on_lobby, 0, sizeof g_on_lobby); }
    if (k == OM_LA_NAME) { fake_push(OM_LE_STEP_OK, OM_STEP_NAME, ""); s_fake_next = g_frames + 10u; }
    if (k == OM_LA_CREATE) { s_fake_guests = 0; s_fake_next = g_frames + FAKE_GAP; g_on_lobby.game = 0; }
    if (k == OM_LA_LEAVE) g_on_lobby.game = 0;
    if (k == OM_LA_LEAVE && !s_fake_invited++) {
        fake_push(OM_LE_INVITE, 0, "RUDGER");
        s_fake_next = g_frames + 240u;
    }
    if (k == OM_LA_ANSWER && g_on_ui.sc == OM_SC_ROOM) fake_guest("RUDGER", 0);
    if (k == OM_LA_JOIN) fake_guest(om_room_host(&g_on_ui.room), watch);
}
static uint8_t link_prelaunch(uint32_t *game) { *game = 0; return 0; }
static uint8_t link_kind(uint8_t kind, uint16_t at) { (void)at; return kind; }
static void link_pad(void) { }
static void game_list(void) { }
static void link_exit(void) { }
static void link_shutdown(void) { om_lfake_init(&s_fake); om_art_want_lib = 0;
                                  om_art_want_near[0] = om_art_want_near[1] = 0; }
static void link_back(void) { }
static int sd_free(void) { return 1; }
static void terms_tick(void) { if (om_terms_want() >= 0) om_terms_load(0, 0, 0); }   /* no TERMS.TXT here */
static const char *s_wanted_title;               /* the title looked for (a script game's, "Bomberman") */
static uint16_t s_found_lib;
static int fake_find_one(const om_idx_line *l, void *ctx)
{
    (void)ctx;
    if (!strstr(l->dir, s_wanted_title)) return 0;
    s_found_lib = lib_dir(l->dir);
    return s_found_lib != 0xFFFFu;
}
static void games_load(void) { idx_size_read(); }
static uint32_t picked(void) { return OM_ON_F_BACK; }   /* no Change game list on the fake link */
static void link_pressed(uint8_t st0);
static void host_now(uint16_t at)
{   /* Host online: the script's game named in the entry's path, else the Online row's way */
    om_lib_entry e;
    uint8_t k = sizeof k_fake_card / sizeof k_fake_card[0];
    if (at < g_card.lib.count)
        for (om_libidx_entry(&g_card.lib, at, &e), k = 0; k < sizeof k_fake_card / sizeof k_fake_card[0]; k++)
            if (strstr(e.path, k_fake_card[k].title)) break;
    if (k < sizeof k_fake_card / sizeof k_fake_card[0]) om_onui_host(&g_on_ui, k);
    else { g_on_ui.sc = OM_SC_LIBRARY; g_on_ui.sel = 0; om_onui_press(&g_on_ui, OM_PK_A); }
}
static uint32_t host(uint16_t at) { host_now(at); link_pressed(0); return OM_ON_F_OK; }
static uint16_t fake_lib_of(uint32_t id, void *ctx)
{   /* a listed room's game (the fake link's ids: its row + 1) to its library entry, by its title */
    (void)ctx;
    s_wanted_title = k_fake_rooms[id - 1u].game;
    s_found_lib = 0xFFFFu;
    idx_scan(fake_find_one, 0);
    return s_found_lib;
}
static void fake_cover(void)
{
    static const char *seen;
    const char *t = g_on_ui.is_host ? (g_on_ui.game < sizeof k_fake_card / sizeof k_fake_card[0]
                                       ? k_fake_card[g_on_ui.game].title : 0) : g_on_lobby.game;
    uint32_t ids[OM_OD_ROOMS];
    uint8_t i;
    for (i = 0; i < g_on_lobby.nr; i++) ids[i] = i + 1u;
    om_onart_rows(&s_covers, ids, g_on_lobby.nr);
    if (t != seen) {
        seen = t;
        s_cover_lib = s_found_lib = 0xFFFFu;
        if ((s_wanted_title = t) != 0) { idx_scan(fake_find_one, 0); s_cover_lib = s_found_lib; }
    } else
        om_onart_step(&s_covers, fake_lib_of, 0);
    rows_covers();
    cover_set(0);
}
#else
/* the real link (onglue.c) over saturn-io: its modem profile, polled (no interrupt: SGL keeps its vectors) */
#include <saturn_io/net.h>
#include "onglue.h"
#include <saturn_io/uart.h>
static const char *lib_path(uint16_t e)     /* a library entry's image, as satfs.c takes it */
{
    om_lib_entry le;
    om_libidx_entry(&g_card.lib, e, &le);
    return le.path;
}
#include "onatsync.h"
#include "ondte.h"
/* saturn-io's own session steps (src/saturn_io_internal.h, vendored): the dial, stepped once a frame */
void saturn_io_session_begin(uint16_t divisor);
saturn_io_at_state_t saturn_io_session_pump(void);

static om_glue g_on_link;
static uint8_t s_modem_open;                        /* saturn_io_init done */

/* Go online only finds and opens it, and a hang-up is the UART's (+++, ATH0) with the modem left on. */
#define SMPC_SR    (*(volatile uint8_t *)0x20100061u)
#define SMPC_SF    (*(volatile uint8_t *)0x20100063u)

static char *put_hex(char *o, uint8_t v)
{
    static const char k[] = "0123456789ABCDEF";
    *o++ = ' '; *o++ = k[v >> 4]; *o++ = k[v & 15u]; *o = 0;
    return o;
}
static void modem_error(char what, int st, uint32_t v0)
{
    char *o = om_ondraw_why;
    (void)v0;
    *o++ = what;
    if (st < 0) { *o++ = '-'; st = -st; }
    if (st >= 10) *o++ = (char)('0' + st / 10 % 10);
    *o++ = (char)('0' + st % 10);
    o = put_hex(o, SMPC_SF);
    put_hex(o, SMPC_SR);
}

static void on_frame(const uint8_t *p, uint16_t n, void *user) { (void)p; (void)n; (void)user; }   /* raw I/O only */
/* saturn-io's clock (its AT and detect waits: the hang-up's +++ guards and ATH0 take ~3 s): the menu's V-blanks,
 * the music refilled as a request's wait does */
static uint32_t modem_clock(void *user)
{
    (void)user;
    tick_quiet();
    return (*(volatile uint16_t *)0x25F80004u & 1u) ? g_frames * 20u : g_frames * 50u / 3u;   /* TVSTAT PAL bit */
}

static saturn_io_uart_addr_t s_uart;
static uint8_t s_divisor, s_divisor_from;                /* the UART's divisor, who said so (linkspeed.h) */

static int modem_init(uint8_t div)
{
    saturn_io_config_t c = SATURN_IO_DEFAULTS;
    c.dial_number = OM_GLUE_CODE;
    c.profile = SATURN_IO_PROFILE_XBAND;
    c.dial_timeout_secs = OM_GLUE_DIAL_S;
    c.on_frame = on_frame;
    c.advanced.use_irq = false;
    c.advanced.clock_ms = modem_clock;
    c.advanced.fixed_baud_divisor = div;
    if (saturn_io_init(&c) != SATURN_IO_OK) return -1;
    s_modem_open = 1;
    s_divisor = div;
    return 0;
}

int om_nh_modem(void)
{ /* the modem main.c powered: found where it answers (no SMPC), opened; 1: a call is up (DCD), at that call's speed */
    uint32_t v0 = om_v2_vblanks();
    saturn_uart16550_t u = { 0, 0, 1 };
    saturn_io_detect_t d;
    saturn_io_detect_result_t r;
    uint8_t held, up;
    int st;
    om_nh_hangup();
    om_ondraw_why[0] = 0;
    saturn_io_detect_begin(&d, modem_clock(0), 0, 0);
    while ((r = saturn_io_detect_step(&d, modem_clock(0))) == SATURN_IO_DETECT_PENDING)
        ;
    if (r != SATURN_IO_DETECT_PRESENT) { modem_error('N', 0, v0); return -1; }
    s_uart = d.addr;
    u.base = s_uart.base;
    u.stride = s_uart.stride;
    held = link_held(&u);
    up = (uint8_t)saturn_uart_dcd(&u);
    s_divisor_from = held ? LINK_LATCH : up ? LINK_CARD : LINK_DEFAULT;
    if (modem_init(held ? held : up ? om_dte_reattach_div(&g_on_ini) : LINK_MODEM) < 0) { modem_error('I', 0, v0);
                                                                      return -1; }
    if ((st = saturn_io_open_at(&s_uart)) != SATURN_IO_OK) { modem_error('O', st, v0); om_nh_hangup(); return -1; }
    return saturn_io_modem_dcd() == 1;
}

int om_nh_redivide(uint8_t div)
{   /* the same UART: its known window, so no probe and no SMPC command */
    if (!s_modem_open) return -1;
    saturn_io_release();
    s_modem_open = 0;
    if (modem_init(div) < 0) return -1;
    return saturn_io_open_at(&s_uart) == SATURN_IO_OK ? 0 : -1;
}
uint8_t om_nh_div(void) { return s_divisor; }

void om_nh_drop(void)
{
    int k;
    for (k = 0; k < 2 && s_modem_open && saturn_io_modem_dcd() == 1; k++) {
        uint32_t end;
        if (k && om_nh_redivide(link_other(s_divisor)) < 0) return;
        nlc_escape();
        (void)nlc_cmd("ATH0", 0, 0);
        for (end = g_frames + 3u * g_fps; before(end) && saturn_io_modem_dcd() == 1;) { tick_quiet(); nlc_drain(); }
    }
}

static om_atsync s_at_sync;
static uint8_t s_syncing, s_line_len, s_sync_answer, s_speed_asked;
static char s_line[LINK_ATI_MAX + 1u], s_ati_text[LINK_ATI_MAX + 1u];
static uint32_t s_dial_from;
static uint16_t s_dial_vblanks;                      /* V-blanks from the first AT to the ATD */

static void modem_lines_read(void)
{   /* the modem's lines since the last frame: s_sync_answer on OK or ERROR (or "0", "4"); ATI0's text kept */
    uint8_t b[32];
    int n, i;
    while ((n = saturn_io_read_raw(b, sizeof b)) > 0)
        for (i = 0; i < n; i++) {
            if (b[i] != '\r' && b[i] != '\n') { if (s_line_len < sizeof s_line - 1u) s_line[s_line_len++] = (char)b[i];
                                                continue; }
            s_line[s_line_len] = 0;
            if (!strcmp(s_line, "OK") || !strcmp(s_line, "0")) s_sync_answer = OM_ATS_OK;
            else if (!strcmp(s_line, "ERROR") || !strcmp(s_line, "4")) s_sync_answer = OM_ATS_ERROR;
            else if (om_atsync_ati(&s_at_sync) && !s_ati_text[0]) (void)link_ati_keep(s_ati_text, s_line);
            s_line_len = 0;
        }
}

int om_nh_dial_begin(void)
{   /* AT, ATZ, ATI0 (onatsync.h): a NetLink just hung up or powered may not answer yet; then AT at the modem's speed */
    const char *cmd;
    char src;
    uint8_t d;
    int r;
    if (!s_syncing) {
        om_atsync_begin(&s_at_sync, modem_clock(0));
        s_syncing = 1;
        s_line_len = s_sync_answer = s_speed_asked = 0;
        s_ati_text[0] = 0;
        s_dial_from = om_v2_vblanks();
        if (s_divisor != LINK_MODEM && om_nh_redivide(LINK_MODEM) < 0) return -1;
    }
    modem_lines_read();
    r = om_atsync_step(&s_at_sync, modem_clock(0), s_sync_answer, &cmd);
    s_sync_answer = OM_ATS_NONE;
    if (cmd) {
        s_line_len = 0;
        saturn_io_write_raw((const uint8_t *)cmd, (int)strlen(cmd));
        saturn_io_write_raw((const uint8_t *)"\r", 1);
    }
    if (r == OM_ATS_WAIT) return 0;
    if (!s_speed_asked) {
        g_on_ini.modem = g_on_ui.modem;
        d = om_dte_decide(&g_on_ini, s_ati_text, &src);
        if (s_slowed && d == LINK_28800) { d = LINK_14400; src = LINK_SLOWED; }
        s_divisor_from = (uint8_t)src;
        if (d != s_divisor) {
            if (om_nh_redivide(d) < 0) return -1;
            s_speed_asked = 1;
            om_atsync_begin_at(&s_at_sync, modem_clock(0));
            return 0;
        }
    } else if (r == OM_ATS_LATE) {                         /* no OK at that speed */
        if (om_nh_redivide(LINK_MODEM) < 0) return -1;
        s_divisor_from = LINK_DEFAULT;
    }
    s_dial_vblanks = (uint16_t)(om_v2_vblanks() - s_dial_from);
    s_syncing = 0;
    saturn_io_session_begin(s_divisor); /* the init line, then the dial; 0 would be 14400 whatever the UART is at */
    return 1;
}

void om_nh_silent(void) { s_slowed |= s_divisor == LINK_28800; }

void om_nh_report(uint8_t tries)
{
    char t[LINK_LINE_MAX];
    saturn_io_write_raw((const uint8_t *)t, link_line(t, s_divisor, (char)s_divisor_from, tries, tries ? 0
                                                      : s_dial_vblanks));
    if (!tries) {
        saturn_io_write_raw((const uint8_t *)t, link_ati_line(t, s_ati_text));
        g_on_ini.ati = om_dte_crc(s_ati_text);
    }
    if (g_on_ini_ok && g_on_ini.dte != s_divisor) { g_on_ini.dte = s_divisor; if (!g_on_ini_tries) g_on_ini_tries = 1; }
}

int om_nh_dial_step(void)
{   /* a whole frame of pumping: the modem's result line is read as it comes (the UART FIFO is 16 bytes) */
    const saturn_io_at_t *at = saturn_io_get_at();
    uint32_t v = om_v2_vblanks();
    do saturn_io_session_pump(); while (saturn_io_at_busy(at) && om_v2_vblanks() == v);
    if (saturn_io_at_busy(at)) return 0;
    if (at->state != SATURN_IO_AT_ONLINE) return -1;
    return saturn_io_online() == SATURN_IO_OK ? 1 : -1;
}

int om_nh_handover(void)
{   /* polled: no interrupt to take back; IER 0, the library let go, the call left as it is */
    int up = s_modem_open && saturn_io_handover() == SATURN_IO_OK;
    if (s_modem_open && !up) saturn_io_release();
    s_modem_open = 0;
    return up;
}

void om_nh_hangup(void)
{   /* the call hung up (+++, ATH0: the UART only) and the library released; the modem stays on (main.c's) */
    s_syncing = 0;
    if (!s_modem_open) return;
    s_modem_open = 0;
    saturn_io_disconnect();
    saturn_io_release();
}

/* Kept of it only what each use needs: the count (read at n_init, offline), MY_GAMES' cursor (om_idx_at),
 * the titles of the rooms the lobby lists. */
static uint8_t s_n_my_games;                    /* its discs (MY_GAMES' count is a byte: 255 at most) */
static om_idx_cur s_my_games;                    /* MY_GAMES' discs by number */
static om_ongame s_host_card;                     /* Host online's game: onui's card row 0, its id CREATE's */
static uint32_t s_host_id;
static char s_host_title[OM_IDX_TITLE];
static uint16_t s_host_waiting = 0xFFFFu;          /* Host online waiting for a quiet frame (its library entry) */
#define TITLE_POOL 192u /* the titles, back to back (8 of 23 B on average; one past it shows "") */
static uint32_t s_title_id[SB_MAX_ROOMS];      /* the listed rooms' games (and ours, and the players'), */
/* each title's place in s_title_pool (TITLE_POOL: none, or not on this card) */
static uint8_t s_title_at[SB_MAX_ROOMS];
static char s_title_pool[TITLE_POOL + 1u];
static uint8_t s_n_titles, s_title_missing, s_title_used;
static uint32_t s_title_asked;                  /* and the game of the host's question (missing): its title too */
static int count_one(const om_idx_line *l, void *ctx)
{
    (void)l; (void)ctx;
    if (s_n_my_games < 255u) s_n_my_games++;
    return 0;
}
static uint8_t s_my_games_asked;                   /* MY_GAMES' next read is the player's (my_connect) */
static uint8_t s_cache_ok;
static const char *my_game_at(int i, uint32_t *id)
{
    const char *title;
    if (!i) {
        /* (link_tick ends it: the list is read over the HELLO's step) */
        if (s_my_games_asked) { s_my_games_asked = 0; card_ask_begin(); }
        idx_size_read();
        om_idx_cur_init(&s_my_games, idx_read, s_idx_size);
    }
    title = om_idx_at(&s_my_games, i, id);
    if (!*id && i < s_n_my_games) {                            /* "not read" goes out: cache_read reads them again, */
        g_on_link.my_unread = 1;                                 /* after a read error OM_IDX_TRIES - 1 times at most */
        if (card_silent()) s_cache_ok = 0;
        else if (s_unanswered < OM_IDX_TRIES - 1u) { s_unanswered++; s_cache_ok = 0; }
    }
    return title;
}
static void games_load(void)
{   /* no file is an answer (no games); a command the card did not answer, or a part read, is not */
    uint32_t t = s_diag.tmo;
    int silent = card_silent();
    s_n_my_games = 0;
    if (idx_scan(count_one, 0) < 0 || silent || s_diag.tmo != t) { s_n_my_games = 0; g_on_link.my_unread = 1; }
    om_idx_cur_init(&s_my_games, idx_read, s_idx_size);
    om_glue_set_my_games(&g_on_link, s_n_my_games, my_game_at);
}
/* a connect the player started: MY_GAMES' read gets its one try. The redials the menu makes by itself (onglue.c
 * lost) do not: on a dead card that would go round -- connect, a timeout, the call lost, redial */
static void my_connect(void) { s_my_games_asked = 1; }
/* the helper's LOAD (onglue.c keeps it in g_on_link.load): its game's library entry; none: LOADING "not here" */
static int load_one(const om_idx_line *l, void *ctx)
{
    uint16_t i;
    (void)ctx;
    if (l->id != g_on_link.load.game || (i = lib_dir(l->dir)) == 0xFFFFu) return 0;
    om_online_keep.idx = i;
    om_online_keep.cwx = l->cwx;
    s_launch_due = 1;
    return 1;
}
static void load_check(void)
{
    /* left (B in the count, removed): never launched */
    if (!g_on_ui.sess.in_room && !g_on_link.load_out) g_on_link.load.game = 0;
    /* the start's countdown first (onglue.c, OM_DL_COUNT) */
    if (s_launch_due || !g_on_link.load.game || g_on_ui.count) return;
    idx_scan_once(g_on_link.load.game, load_one, 0);
    if (s_launch_due) return;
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
/* Host online (OM_ON_KEY_HOST): the Launch Options game's ONLINE.IDX line, by its folder */
static int host_one(const om_idx_line *l, void *ctx)
{
    om_lib_entry e;
    om_libidx_entry(&g_card.lib, *(const uint16_t *)ctx, &e);
    if (!strstr(e.path, l->dir)) return 0;
    s_host_id = l->id;
    strncpy(s_host_title, l->display, sizeof s_host_title - 1u);   /* shown; the helper gets the id */
    s_host_card.title = s_host_title;
    s_host_card.versions = 1;
    s_host_card.g = l->g;
    return 1;
}
static void host_now(uint16_t at)
{   /* no ONLINE.IDX line for it: the Online row's way (Go online?, or the Lobby) */
    s_host_id = 0;
    if (at < g_card.lib.count) idx_scan_asked(host_one, &at);
    if (s_host_id) {
        om_onui_set_card(&s_host_card, 1);
        om_glue_set_games(&g_on_link, &s_host_id, 1);
        om_onui_host(&g_on_ui, 0);
    } else { g_on_ui.sc = OM_SC_LIBRARY; g_on_ui.sel = 0; om_onui_press(&g_on_ui, OM_PK_A); }
}
static void link_pressed(uint8_t st0);
static uint32_t host(uint16_t at)
{
    if (om_glue_quiet(&g_on_link)) { host_now(at); link_pressed(0); }
    else s_host_waiting = at;                                     /* a reply is due: at the next quiet frame */
    return OM_ON_F_OK;
}
/* the card's online games by id as library entries, read once online on a quiet frame (lib_dir walks the library for
 * each line): Change game's list and the covers are made from it with no card read */
static uint32_t s_cache_id[OM_GLUE_PICK];
static uint16_t s_cache_lib[OM_GLUE_PICK];
static uint8_t s_cache_n, s_cache_ok;
static uint8_t s_games_read;
static int cache_one(const om_idx_line *l, void *ctx)
{
    uint16_t e;
    (void)ctx;
    if (s_games_read < 255u) s_games_read++;
    if (s_cache_n < OM_GLUE_PICK && (e = lib_dir(l->dir)) != 0xFFFFu) { s_cache_id[s_cache_n] = l->id;
                                                                      s_cache_lib[s_cache_n++] = e; }
    return 0;
}
static void cache_read(void)
{
    uint32_t t = s_diag.tmo;                               /* satiator.h: the card's unanswered commands so far */
    int r;
    if (card_silent()) return;                              /* (asking nothing is not an answer) */
    s_cache_n = s_games_read = 0;
    r = idx_scan(cache_one, 0);
    s_cache_ok = s_diag.tmo == t; /* read only once the card answered all of it (no file is
                                                            * an answer); else read again as card_hold allows */
    if (s_cache_ok && !r && g_on_link.my_unread) om_glue_my_games_read(&g_on_link, s_n_my_games = s_games_read);
}
/* a quiet frame online */
static void cache_tick(void)
{
    if (!s_cache_ok && !card_hold()) cache_read();
}
/* Change game with the games not read: one read for the press, whatever went before (after OM_IDX_TRIES too, or
 * nothing would ever ask again). 0: not answered, no list to show (om_onui_no_card) */
static int pick_cache_read(void)
{
    if (!s_cache_ok) { card_ask_begin(); cache_read(); card_ask_end(); }
    return s_cache_ok;
}
static uint16_t lib_cached(uint32_t id)
{
    uint8_t k;
    for (k = 0; id && k < s_cache_n; k++)
        if (s_cache_id[k] == id) return s_cache_lib[k];
    return 0xFFFFu;
}
/* Until the helper's GAMES answers, and with nobody else in the room, it is every game on the card */
/* s_not_all_lib: g_on_link.nid's, the games not everyone has */
static uint16_t s_pick_lib[OM_GLUE_PICK], s_not_all_lib[OM_GLUE_GAMES];
/* the GAMES read seen; its answer awaited; frames until it is asked */
static uint8_t s_pick_gen, s_pick_checking, s_games_due;
static void pick_map(void)
{
    uint8_t k;
    for (k = 0; k < g_on_link.ngames; k++) s_pick_lib[k] = lib_cached(g_on_link.gid[k]);
    for (k = 0; k < g_on_link.nnot; k++) s_not_all_lib[k] = lib_cached(g_on_link.nid[k]);
    om_onpick_set(s_pick_lib, g_on_link.ngames);
    g_on_ui.n_games = g_on_link.ngames;
}
static void pick_list_card(void)
{
    uint8_t k;
    g_on_link.gid[0] = g_on_link.rgame;
    g_on_link.ngames = 1;
    g_on_link.nnot = 0;
    g_on_link.nthr = 0;
    for (k = 0; k < s_cache_n && g_on_link.ngames < OM_GLUE_PICK; k++)
        if (s_cache_id[k] != g_on_link.rgame) g_on_link.gid[g_on_link.ngames++] = s_cache_id[k];
    pick_map();
    om_online_fill = om_onpick_fill;
    s_pick_gen = g_on_link.games_gen;
    s_pick_checking = g_on_ui.room.n > 1 || !(sbc_helper_caps & SB_CAP_MENU);
    s_pick_ready = 1;
}
static void pick_list(void)
{   /* Change game's list: the card's games, once read; a card that is not answering: said, and back on the room */
    if (g_on_ui.sc != OM_SC_CHANGE_GAME || s_pick_ready) return;
    if (!s_cache_ok && !om_glue_quiet(&g_on_link)) return;            /* its read: between POLLs */
    if (pick_cache_read()) pick_list_card();
    else om_onui_no_card(&g_on_ui);
}
static const char *title_of(uint32_t id, int ask);
static int pick_refused(uint16_t at)
{   /* A on a game not everyone has: who, as far as the helper's flags tell (onglue.c om_glue_missing). One player,
     * and we host: asked whether to remove them and play it (onui.h om_onui_remove_q) */
    char t[OM_TOAST_MSG];
    int k = om_onpick_match(s_not_all_lib, g_on_link.nnot, at);
    const char *who = om_glue_lacker(&g_on_link, &g_on_ui, k);
    if (who) {
        om_onui_remove_q(&g_on_ui, who, g_on_link.nid[k]);
        if (g_on_ui.dl == OM_DL_REMOVE) {
            /* its title: one read, on the next quiet frame ("this game" until then) */
            if (!*title_of(g_on_link.nid[k], 0)) { s_title_asked = g_on_link.nid[k]; s_title_missing = 1; }
            return 1;
        }
    }
    om_status_show(om_glue_missing(&g_on_link, &g_on_ui, k, t, sizeof t));
    return 0;
}
static uint32_t room_pick(uint16_t at)
{   /* the list's A on a row it takes: that row's place in s_pick_lib; on another row, who lacks it */
    int k = om_onpick_find(at);
    if (g_on_ui.sc == OM_SC_CHANGE_GAME && k < 0) return pick_refused(at) ? OM_ON_F_OK : 0; /* asked: as a pick taken */
    if (k < 0 || g_on_ui.sc != OM_SC_CHANGE_GAME) return OM_ON_F_BACK;
    g_on_ui.sel = (uint8_t)k;
    om_onui_press(&g_on_ui, OM_PK_A);
    link_pressed(0);
    return OM_ON_F_OK;
}
static uint32_t picked(void) { return room_pick(om_online_keep.idx); }
/* the listed rooms' game titles: when a room's game is not among them, all read again in one pass */
static int title_one(const om_idx_line *l, void *ctx)
{
    uint8_t k;
    (void)ctx;
    uint32_t n = strlen(l->display) + 1u;            /* what players see (ONLINE.IDX's third column, else the title) */
    for (k = 0; k < s_n_titles; k++)
        if (s_title_id[k] == l->id && s_title_at[k] == TITLE_POOL && s_title_used + n <= TITLE_POOL) {
            memcpy(s_title_pool + s_title_used, l->display, n);
            s_title_at[k] = s_title_used;
            s_title_used = (uint8_t)(s_title_used + n);
        }
    return 0;
}
static void title_want(uint32_t id)
{
    uint8_t k;
    for (k = 0; k < s_n_titles && s_title_id[k] != id; k++)
        ;
    if (k == s_n_titles && id && k < SB_MAX_ROOMS) { s_title_id[k] = id; s_title_at[k] = TITLE_POOL; s_n_titles++; }
}
static void titles_read(void)
{   /* the listed rooms' games first, then our room's and the players' (as long as places are left) */
    uint8_t i;
    uint32_t t = s_diag.tmo;
    if (card_hold()) return;                               /* the card is not answering: asked again once it does */
    s_n_titles = s_title_used = 0;
    for (i = 0; i < g_on_link.rooms.n && i < SB_MAX_ROOMS; i++) title_want(g_on_link.rooms.room[i].game);
    title_want(g_on_link.rgame);
    title_want(s_title_asked);                                    /* (kept: one place, after the room's own) */
    for (i = 0; i < SB_MAX_PEERS && (int)i < g_on_link.state.n; i++) title_want(g_on_link.state.peer[i].game);
    idx_scan(title_one, 0);
    if (s_diag.tmo != t) s_n_titles = 0; /* not answered: none known, so the next draw asks
                                                                   * again */
    s_title_missing = 0;
}
static const char *title_of(uint32_t id, int ask)   /* ask: a listed room's (a miss reads them again) */
{
    uint8_t k;
    for (k = 0; k < s_n_titles; k++)
        if (s_title_id[k] == id) return s_title_pool + s_title_at[k];   /* TITLE_POOL: the pool's end, "" */
    if (ask) s_title_missing = 1;
    return "";
}

/* the helper's STATE and ROOMS as the screens' lists */
static void lobby_fill(void)
{
    uint8_t i, k;
    g_on_lobby.nr = g_on_lobby.np = 0;
    g_on_lobby.online = s_n_online;
    g_on_lobby.bps = s_modem_open ? (uint16_t)saturn_io_get_stats().baud_rate : 0;
    g_on_lobby.rtt = g_on_link.rtt;
#ifndef OMSAT_FAKECARD
    g_on_lobby.waits = sbc_waits();
#endif
    {   /* the listed rooms' games, for their covers */
        uint32_t ids[OM_OD_ROOMS];
        for (i = 0; i < g_on_link.rooms.n && i < SB_MAX_ROOMS && i < OM_OD_ROOMS; i++)
            ids[i] = g_on_link.rooms.room[i].game;
        om_onart_rows(&s_covers, ids, i);
    }
    for (i = 0; i < g_on_link.rooms.n && i < SB_MAX_ROOMS && g_on_lobby.nr < OM_OD_ROOMS; i++) {
        const sb_room_entry_t *e = &g_on_link.rooms.room[i];
        om_odroom *r = &g_on_lobby.r[g_on_lobby.nr++];
        r->host = e->host_name;                            /* sbc's, NUL-ended (12 at most) */
        r->game = e->game ? title_of(e->game, 1) : "No game yet";   /* a new room: its host is picking */
        r->n = e->members;
        r->handle = e->handle;
        r->seats = sbc_helper_caps & OM_GLUE_CAP_SEATS ? e->seats : 0;   /* the game's, when the helper tells them: else
                                                            * its own 12 places for every room -- not shown */
        r->taken = r->seats ? e->taken : 0;
        r->conn = 0;
        r->ping = 0xFFFF;                                  /* its host's (host 0: us) */
        for (k = 0; k < SB_MAX_PEERS && e->host; k++)
            if (g_on_link.state.peer[k].idx == e->host)
                r->ping = g_on_link.state.peer[k].ping, r->conn = g_on_link.state.peer[k].conn;
        r->flags = (uint8_t)((e->flags & SB_RF_PLAYING ? OM_ODR_PLAYING : 0) |
                             (e->flags & SB_RF_PRIVATE ? OM_ODR_PRIVATE : 0) | (e->flags & SB_RF_MINE ? OM_ODR_MINE
                                                                      : 0));
    }
    for (i = 0; g_on_lobby.np < OM_OD_PEERS; i++) { /* us first, then the helper's (onglue.c om_glue_peer) */
        om_glue_row w;
        om_odpeer *o = &g_on_lobby.p[g_on_lobby.np];
        if (!om_glue_peer(&g_on_link, g_on_ui.me, g_on_ui.sess.in_room, i, &w)) break;
        o->name = w.name;
        o->what = title_of(w.game, 0);                     /* the game they are in or play */
        if (o->what && !*o->what) o->what = 0;
        o->idx = w.idx;
        o->ping = w.ping;
        o->conn = w.conn;
        o->where = w.where;                                 /* OM_HLP_* and OM_ODP_* agree (onui.h) */
        o->host = w.host;
        g_on_lobby.np++;
    }
    g_on_lobby.game = g_on_link.rhandle ? title_of(g_on_link.rgame, 0) : 0;   /* a guest's room head and the chip */
    if (g_on_lobby.game && !*g_on_lobby.game) g_on_lobby.game = 0;
    /* the host's question (missing asked for it) */
    g_on_lobby.pick = g_on_ui.dl == OM_DL_REMOVE ? title_of(g_on_ui.rm_game, 0) : 0;
}
static uint32_t s_cover_id;
/* no drive of our own: the library is what the helper can load here. Asked until it has read its folder */
static uint8_t s_helper_games_ok;
static uint32_t s_helper_games_at;
static void helper_games(void)
{
    sb_games_t gs;
    int n;
    if (s_helper_games_ok || (int32_t)(g_frames - s_helper_games_at) < 0) return;
    s_helper_games_at = g_frames + 2u * g_fps;
    if (!sbc_games(&gs) || (gs.flags & SB_F_GAMES_BUSY)) return;
    if ((n = om_ongames(&gs, g_card.db_rc ? 0 : &g_card.db, g_bufs.lib, g_bufs.lib_cap, &g_card.lib, &s_idx_text,
                        &s_idx_text_len)) <= 0) return;
    s_helper_games_ok = 1;
    s_n_my_games = (uint8_t)n;
    s_cache_ok = 0;
    s_n_titles = 0;                                             /* the titles and covers looked up before it: again */
    s_cover_id = 0;
    om_online_keep.relist = 1;
}
static uint32_t s_cover_id;                   /* the game s_cover_lib was resolved for (once when it changes) */
static uint32_t s_find_id;                      /* a game's id -> its library entry (lib_of) */
static uint16_t s_find_lib;
static int find_one(const om_idx_line *l, void *ctx)
{
    (void)ctx;
    if (l->id != s_find_id) return 0;
    s_find_lib = lib_dir(l->dir);
    return s_find_lib != 0xFFFFu;               /* another disc of that game may be on the card */
}
static uint16_t lib_cached(uint32_t id);
static uint8_t s_cache_ok;
static uint16_t lib_of(uint32_t id, void *ctx)
{
    (void)ctx;
    if (s_cache_ok || card_hold()) return lib_cached(id);
    s_find_id = id;
    s_find_lib = 0xFFFFu;
    idx_scan(find_one, 0);
    return s_find_lib;
}
/* A game's disc for the helper (onglue.h om_glue_disc_fn): its library entry, then the stamp from its image. A
 * press's read waits as card_silent says, any other as card_hold; unanswered commands are counted with the others */
static uint8_t disc_stamp(uint32_t id, int asked, uint8_t *stamp)
{
    uint32_t t = s_diag.tmo;
    uint16_t e;
    int rc;
    if (asked ? card_silent() : card_hold()) return OM_DS_SILENT;
    if (!s_cache_ok) return asked ? OM_DS_SILENT : OM_DS_LATER;  /* games not read: never "not on this card" */
    if ((e = lib_cached(id)) == 0xFFFFu && s_cache_n >= OM_GLUE_PICK) { /* more discs than the table holds */
        s_find_id = id;
        s_find_lib = 0xFFFFu;
        idx_scan(find_one, 0);
        if (s_diag.tmo != t) return OM_DS_SILENT;
        e = s_find_lib;
    }
    if (e == 0xFFFFu) return OM_DS_ABSENT;
    idx_close();
    om_art_invalidate();                                   /* ART.PAK closed first (idx_read) */
    rc = om_satfs_stamp(lib_path(e), stamp);
    card_asked(t);
    return om_stamp_status(rc, stamp);
}
/* The call that sends a stamp (onglue.h om_glue_do_disc_fn): the shared client's (online/sbc.c). With 0 the glue asks
 * for no stamp and sends the plain messages. */
#define DISC_SEND sbc_room_do_disc
static void link_tick(void)
{
    if (g_on_ui.sc != OM_SC_CHANGE_GAME) s_pick_ready = s_pick_checking = s_games_due = 0;
    /* the list drawn first */
    if (s_games_due && !--s_games_due && g_on_ui.act.kind == OM_LA_NONE) g_on_ui.act.kind = OM_LA_GAMES;
    {   /* a connect the player started, once for each */
        static uint8_t seen;
        if (g_on_ui.act.kind != OM_LA_CONNECT) seen = 0;
        else if (!seen) { seen = 1; my_connect(); }
    }
    om_glue_step(&g_on_link, &g_on_ui, g_frames);
    idx_close();                                           /* MY_GAMES' file, if HELLO's step left it open */
    s_players_ask = 0; /* ... and its read, if it was the player's (my_game_at) */
    s_n_online = om_glue_players(&g_on_link);
    if (s_pick_ready && g_on_link.games_gen != s_pick_gen) { /* the helper's answer: who has what, re-sorted */
        s_pick_gen = g_on_link.games_gen;
        if (g_on_link.ngames) { pick_map(); s_pick_changed = 1; }
        else pick_list_card();                                  /* none read: the card's list stays */
        s_pick_checking = 0;
    }
    if (om_glue_quiet(&g_on_link)) {                             /* the card's reads: between POLLs only */
        if (g_on_link.nodrive && g_on_ui.sess.st == OM_SS_ONLINE) helper_games();
        /* its request: next tick */
        if (s_host_waiting != 0xFFFFu) { uint16_t at = s_host_waiting; s_host_waiting = 0xFFFFu; host_now(at); }
        if (g_on_ui.sess.st == OM_SS_ONLINE) cache_tick();
        if (s_title_missing) titles_read();
        load_check();
        if (g_on_link.rgame != s_cover_id) {                       /* one game's library entry a frame (lib_dir) */
            s_cover_id = g_on_link.rgame;
            s_cover_lib = s_cover_id ? lib_of(s_cover_id, 0) : 0xFFFFu;
        } else
            om_onart_step(&s_covers, lib_of, 0);
    }
    pick_list();
    lobby_fill();
    g_on_lobby.room_ok = s_pick_ready;
    g_on_lobby.checking = s_pick_checking;
    /* its start was cancelled before the launch went */
    if (s_launch_due == 1 && !g_on_link.load.game) s_launch_due = 0;
    rows_covers();
    cover_set((uint8_t)!om_glue_quiet(&g_on_link));
    om_audio_hold = (uint8_t)om_glue_sd_hold(&g_on_link);        /* the music's refill waits for the reply (audio.h) */
}
static void link_pressed(uint8_t st0)
{
    (void)st0;
    if (g_on_ui.act.kind != OM_LA_NONE) link_tick();   /* at once: a Disconnect leaves no tick behind it */
}
static void game_list(void)
{
    if (g_on_ui.act.kind == OM_LA_GAMES) { g_on_ui.act.kind = OM_LA_NONE; s_games_due = 8; }
    else if (g_on_ui.sc == OM_SC_CHANGE_GAME && !s_pick_ready && !s_games_due && !(sbc_helper_caps & SB_CAP_MENU))
        s_games_due = 8; /* no MY_GAMES: its list is its own folder, not the card's */
    pick_list();
}
/* before LAUNCHER.BIN's body is read: LOADING to the helper, then the UART quiet with the call left up (the game's own
 * code redials the helper) */
static uint8_t link_prelaunch(uint32_t *game) { return (uint8_t)om_glue_prelaunch(&g_on_link, game); }
static void online_ret_mark(void);
static void link_exit(void)
{
    static uint8_t once;
    if (!once++ && om_glue_exit(&g_on_link)) online_ret_mark();
    s_modem_open = 0;
}
static void link_shutdown(void)
{
    uint8_t unread = g_on_link.my_unread, nodrive = g_on_link.nodrive;
    if (g_on_link.st >= OM_GS_NAME) sbc_bye(0);
    om_nh_hangup();
    om_glue_init(&g_on_link);
    g_on_link.debug = om_online_keep.debug;
    g_on_link.nodrive = nodrive;
    om_pad_remote = 0;
    om_glue_set_my_games(&g_on_link, s_n_my_games, my_game_at);
    /* else the helper loads its own discs */
    if (!g_on_link.nodrive) om_glue_set_disc(&g_on_link, disc_stamp, DISC_SEND);
    g_on_link.my_unread = unread;
    om_art_want_lib = 0;                                   /* the library's own art again */
    om_art_want_near[0] = om_art_want_near[1] = 0;
    om_art_hold = 0;
    om_audio_hold = 0;
}
static int id_one(const om_idx_line *l, void *ctx)
{
    om_lib_entry e;
    om_libidx_entry(&g_card.lib, *(const uint16_t *)ctx, &e);
    if (!strstr(e.path, l->dir)) return 0;
    s_find_id = l->id;
    return 1;
}
static uint8_t link_kind(uint8_t kind, uint16_t at)
{
    uint8_t k;
    s_find_id = 0;
    for (k = 0; s_cache_ok && k < s_cache_n && !s_find_id; k++)
        if (s_cache_lib[k] == at) s_find_id = s_cache_id[k];
    if (!s_find_id && at < g_card.lib.count && om_glue_quiet(&g_on_link)) idx_scan_asked(id_one, &at);
    return om_glue_launch_kind(&g_on_link, kind, s_find_id);
}
static void link_pad(void)
{
    if (!g_on_link.debug) return;
    om_pad_remote = om_glue_pad(g_frames);
    om_pad_remote_end = g_frames + 2u;                     /* released if the overlay stops ticking */
}
static void link_back(void) { om_glue_back(&g_on_link, &g_on_ui, g_frames); } /* back from a room's game: on our room,
    after
                                                                       * B Stay offline's few seconds */
static int sd_free(void) { return om_glue_quiet(&g_on_link); }   /* no helper reply due: the card may be used */
static int terms_read(uint32_t off, void *dst, uint32_t len) { return om_sd_read_seq(s_idx_fd, &s_idx_at, off, dst,
                                                                      len) < 0 ? -1 : 0; }
static void terms_tick(void)
{
    uint32_t size = 0;
    int w = om_terms_want();
    uint32_t t = s_diag.tmo;
    /* (idx_read's rule: asked once the card answers) */
    if (w < 0 || !om_glue_quiet(&g_on_link) || card_silent()) return;
    idx_close();
    om_art_invalidate();                                   /* ART.PAK closed first (idx_read) */
    if (om_sd_size("/aether/TERMS.TXT", &size) != 0 || (s_idx_fd = om_sd_open("/aether/TERMS.TXT")) < 0) size = 0;
    s_idx_at = 0;
    om_terms_load(terms_read, size, (uint8_t)w);
    card_asked(t);
    idx_close();
}
#endif

/* an invite while the library shows: its toast (the Online row's badge says it too) */
static void announce(void)
{
    char t[OM_INVITE_TOAST];
    if (g_on_ui.badge > s_invites_seen && g_on_ui.sc == OM_SC_LIBRARY && g_on_ui.dl == OM_DL_NONE && g_on_ui.pop_all) {
        g_on_ui.dl = OM_DL_INVITE;                             /* Online settings' "Invites pop up": everywhere */
        g_on_ui.dl_sel = 0;
        g_on_ui.dl_title = "Invite";
        g_on_ui.dl_line = g_on_ui.inv;
    } else if (g_on_ui.badge > s_invites_seen && g_on_ui.sc == OM_SC_LIBRARY && g_on_ui.dl == OM_DL_NONE) {
        om_onui_invite_toast(&g_on_ui, t, sizeof t);
        om_status_soft(t);
    }
    s_invites_seen = g_on_ui.badge;
}

static uint32_t flags(void)
{
    int room = g_on_ui.sc == OM_SC_CHANGE_GAME && s_pick_ready && g_on_ui.dl == OM_DL_NONE,
        lib = g_on_ui.sc == OM_SC_LIBRARY || room;
    return (!lib || g_on_ui.dl != OM_DL_NONE ? OM_ON_F_SCREEN : 0) | (!lib ? OM_ON_F_BODY : 0) |
           (g_on_ui.sc == OM_SC_CONNECT ? OM_ON_F_ISTL : 0) | (room ? OM_ON_F_PICK | OM_ON_F_ROOM : 0) |
           (room && s_pick_changed ? OM_ON_F_RESORT : 0) |
           (g_on_ui.sess.st != OM_SS_OFF ? OM_ON_F_ON : 0) | (s_launch_due == 1 ? OM_ON_F_GO : 0) |
           (g_on_ui.sess.st != OM_SS_OFF && lib && g_on_ui.dl == OM_DL_NONE ? OM_ON_F_CHIP : 0);
}

/* The hook points here only while Online is on, so never into an overlay a launch overwrote (a launch runs
 * offline, or through n_launch, which gives the hook back first) */
static void n_exit(void)
{
    link_exit();
    om_audio_handoff();
}
static uint32_t exit_hook(uint32_t f)
{
    om_exit_set_silence(f & OM_ON_F_ON ? n_exit : om_audio_handoff);
    return f;
}

/* Online settings' choices and the last call's speed (onini.h); a change is written on the first frame no helper reply
 * is due (prefs_due), as the card's other uses */
static void ini_save(uint8_t ret)
{
    char t[OM_INI_MAX] __attribute__((aligned(4)));        /* (om_keep_put) */
    uint32_t n;
    if (g_on_ui.at_start != OM_AT_ALWAYS) g_on_ini.at_start = g_on_ui.at_start;
    g_on_ini.pop_all = g_on_ui.pop_all;
    g_on_ini.modem = g_on_ui.modem;
    g_on_ini.ret = ret;
    om_art_invalidate();                                   /* ART.PAK closed first (idx_read) */
    n = om_onini_compose(&g_on_ini, t);
    if (om_drive_now->can & OM_DRV_KEEPS) {
        int rc = om_keep_put(OM_KEEP_ONLINE, t, n);
        const char *m = rc && g_on_ini_tries > 1 ? om_keep_error(rc) : 0;
        if (m) om_status_soft(m);   /* the player's change, not a call's dte */
        return;
    }
    om_sd_replace(OM_INI_PATH, t, n);
}
static void prefs_save(void) { ini_save(0); }
#ifndef OMSAT_FAKECARD
static void online_ret_mark(void)
{ /* no card: its boot goes online without ret=1 (onlinerow.c boot_online_read): only a change still
     * waiting is written */
    if (!(om_drive_now->can & OM_DRV_KEEPS)) ini_save(1);
    else if (g_on_ini_tries && !om_pop_active()) ini_save(0);
}
#endif
static void prefs_due(void)
{
    uint32_t t = s_diag.tmo;
    if (om_pop_active()) return;                           /* its arena is keep.h's work area */
    if (!g_on_ini_tries || !sd_free() || card_silent() || (s_silent_since && (int32_t)(g_frames - s_next_unasked) < 0))
        return; /* (idx_read's
                                                            * rule, and the gap: a change not taken is tried again) */
    s_players_ask = 1;                                         /* the player's change: not one of the OM_IDX_TRIES */
    prefs_save();
    if (s_diag.tmo == t) g_on_ini_tries = 0;
    else g_on_ini_tries--; /* not answered: due once more (it was dropped), no more:
                                                            * each try on a card that stalls stops the menu */
    card_asked(t);
    s_players_ask = 0;
}
static void prefs_load(void)
{
    om_art_invalidate();                                   /* ART.PAK closed first (idx_read) */
    char t[OM_INI_MAX] __attribute__((aligned(4)));
    uint32_t n, t0 = s_diag.tmo;
    int r;
    om_onini_defaults(&g_on_ini);
    g_on_ini_ok = 0;
    if (!(om_drive_now->can & OM_DRV_READS)) g_on_ui.at_start = OM_AT_ALWAYS;
    if (card_silent()) return;                              /* (idx_read's rule) */
    r = om_drive_now->can & OM_DRV_KEEPS ? om_keep_get(OM_KEEP_ONLINE, t, sizeof t, &n)
                                         : om_sd_read_all(OM_INI_PATH, t, sizeof t, &n);
    card_asked(t0);
    g_on_ini_ok = s_diag.tmo == t0;                           /* no file yet is an answer too */
    if (r) return;
    om_onini_parse(&g_on_ini, t, n);
    if (g_on_ui.at_start != OM_AT_ALWAYS) g_on_ui.at_start = g_on_ini.at_start;
    g_on_ui.pop_all = g_on_ini.pop_all;
    g_on_ui.modem = g_on_ini.modem;
}

static int n_init(void)
{
    om_onui_init(&g_on_ui, "");                 /* the name: the helper's stored one, or the name step */
    card_ask_begin();                              /* entering Online: one ask, the settings and the games' count */
    prefs_load();
    om_online_keep.up = 0;                  /* a failed or canceled launch's call stays: the next connect joins it */
#ifndef OMSAT_FAKECARD
    g_on_link.debug = om_online_keep.debug;
    g_on_link.nodrive = !(om_drive_now->can & OM_DRV_STARTS);
#endif
#ifdef OMSAT_FAKECARD
    om_onui_set_card(k_fake_card, sizeof k_fake_card / sizeof k_fake_card[0]);
#endif
    games_load();                           /* the card's online discs (/aether/ONLINE.IDX) */
    card_ask_end();
#ifndef OMSAT_FAKECARD
    /* else the helper loads its own discs */
    if (!g_on_link.nodrive) om_glue_set_disc(&g_on_link, disc_stamp, DISC_SEND);
#endif
    exit_hook(0);                           /* read again (a launch came back): main.c's hook */
    g_frames = om_v2_vblanks();
    return 0;
}

static uint32_t n_tick(uint32_t frame)
{
    uint32_t f;
    (void)frame;
    g_frames = om_v2_vblanks();
    link_tick();
    link_pad();
    prefs_due();
    announce();
    f = flags();
    s_pick_changed = 0;
    return exit_hook(f);
}

static const struct { uint16_t pad, pk; } k_keys[] = {
    { PER_DGT_TA, OM_PK_A }, { PER_DGT_TB, OM_PK_B }, { PER_DGT_TC, OM_PK_C }, { PER_DGT_TX, OM_PK_X },
    { PER_DGT_TY, OM_PK_Y }, { PER_DGT_TZ, OM_PK_Z }, { PER_DGT_TR, OM_PK_R }, { PER_DGT_ST, OM_PK_ST },
    { PER_DGT_KU, OM_PK_UP }, { PER_DGT_KD, OM_PK_DOWN }, { PER_DGT_KL, OM_PK_LEFT }, { PER_DGT_KR, OM_PK_RIGHT } };

static uint32_t n_press(uint16_t press, uint16_t rep)
{
    uint16_t pk = 0;
    uint8_t st0 = g_on_ui.sess.st, i;
    uint32_t sfx = 0;
#ifndef OMSAT_FAKECARD
    if (press && !(press & OM_ON_KEY_AUTO)) g_on_link.touched = 1;   /* a person pressed something: not idle (POLL) */
#endif
    if ((press & OM_ON_KEY_HOST) == OM_ON_KEY_HOST) { sfx = host(om_online_keep.idx); return exit_hook(flags()) | sfx; }
    if (press & OM_ON_KEY_PICK) return exit_hook(flags()) | picked();   /* A on a game in the library's picker */
    if ((press & OM_ON_KEY_AUTO) && (g_on_ui.at_start || om_online_keep.debug ||
                                     (press & OM_ON_KEY_BACK) == OM_ON_KEY_BACK)
        && g_on_ui.sess.st == OM_SS_OFF) { /* at boot: Go online at start (or DEBUG.INI), or back from a
                                                            * room's game */
        if ((press & OM_ON_KEY_BACK) == OM_ON_KEY_BACK) link_back();
        g_on_ui.sc = OM_SC_LIBRARY;
        g_on_ui.sel = 0;
        om_onui_press(&g_on_ui, OM_PK_A);                      /* "Go online?" */
        om_onui_press(&g_on_ui, OM_PK_A);                      /* yes */
        link_pressed(st0);
        return exit_hook(flags());
    }
    if (press & OM_ON_KEY_AUTO) return exit_hook(flags());
    if (press & OM_ON_KEY_ROW) {            /* the library's Online row */
        g_on_ui.sc = OM_SC_LIBRARY;
        g_on_ui.sel = 0;
        pk = OM_PK_A;
    } else
        for (i = 0; i < sizeof k_keys / sizeof k_keys[0]; i++)
            if (press & k_keys[i].pad) pk |= k_keys[i].pk;
    if (press & rep & (PER_DGT_KU | PER_DGT_KD)) pk |= OM_PK_REP;
    if (!(press & OM_ON_KEY_ROW) && g_on_ui.dl == OM_DL_NONE && g_on_ui.sc != OM_SC_NAME &&
        g_on_ui.sc != OM_SC_LIBRARY) {
        uint8_t n = om_ondraw_rows(&g_on_ui, &g_on_lobby), p0 = om_ondraw_lobby_players(&g_on_lobby), s0 = g_on_ui.sel;
        if (g_on_ui.sc == OM_SC_ROOM) g_on_ui.sel = om_onui_room_nav(&g_on_ui, pk); /* its seats, places and settings */
        else {
            g_on_ui.sel = om_onui_step(g_on_ui.sel, n, pk);         /* the screen's rows (ondraw.c) */
        }
        /* players */
        if (g_on_ui.sc == OM_SC_LOBBY && (pk & OM_PK_RIGHT) && g_on_ui.sel < p0 && p0 + 1u < n) g_on_ui.sel = p0;
        if (g_on_ui.sc == OM_SC_LOBBY && (pk & OM_PK_LEFT) && g_on_ui.sel >= p0) g_on_ui.sel = 0; /* rooms */
        if (g_on_ui.sel != s0) sfx = OM_ON_F_MOVE;
        om_ondraw_hl(&g_on_ui, &g_on_lobby);                           /* what A, X or R acts on */
    } else if (g_on_ui.sc == OM_SC_NAME && (pk & (OM_PK_UP | OM_PK_DOWN | OM_PK_LEFT | OM_PK_RIGHT)))
        sfx = OM_ON_F_MOVE;
    {   /* Online settings' choices kept in /aether/ONLINE.INI (onlinerow.c reads at_start at boot) */
        uint8_t at = g_on_ui.at_start, pop = g_on_ui.pop_all, md = g_on_ui.modem,
            rs = (uint8_t)(g_on_ui.room.priv | g_on_ui.room.dmode << 1 | (g_on_ui.room.ping_max / 50u) << 4);
        om_onui_press(&g_on_ui, pk);
        if (md != g_on_ui.modem) s_slowed = 0;                   /* the player's new choice is tried */
        /* (prefs_due: two tries) */
        if (at != g_on_ui.at_start || pop != g_on_ui.pop_all || md != g_on_ui.modem) g_on_ini_tries = 2;
        /* a room setting's Left / Right */
        if (rs != (uint8_t)(g_on_ui.room.priv | g_on_ui.room.dmode << 1 | (g_on_ui.room.ping_max / 50u) << 4))
            sfx = OM_ON_F_MOVE;
    }
    game_list();
    link_pressed(st0);
    prefs_due();
    if (pk & OM_PK_B) sfx = OM_ON_F_BACK;
    else if (pk & (OM_PK_A | OM_PK_ST)) sfx = OM_ON_F_OK;
    /* the library's Classic Online folder, once */
    if (g_on_ui.classic) { g_on_ui.classic = 0; sfx |= OM_ON_F_CLASSIC; }
    return exit_hook(flags()) | sfx;
}

static void n_draw(const om_style *st, uint16_t vis, uint32_t frame, uint32_t fps)
{
    om_ondraw_fps(fps);
    terms_tick();                                          /* the lines last frame's draw asked for */
    if (g_on_ui.dl == OM_DL_NONE) om_ondraw_hl(&g_on_ui, &g_on_lobby);   /* the hint bar's (A Invite ORIN) */
    om_ondraw(&g_on_ui, &g_on_lobby, st, vis, frame);
}


static const char *n_badge(void)
{
    if (g_on_ui.sess.st == OM_SS_OFF) return "OFF";
    if (g_on_ui.badge) { strcpy(om_od_num(s_badge_text, g_on_ui.badge), " INVITE"); return s_badge_text; }
    if (g_on_ui.sess.st != OM_SS_ONLINE) return "CONNECTING";
    strcpy(s_badge_text, "ONLINE \xC2\xB7 ");
    om_od_num(s_badge_text + strlen(s_badge_text), s_n_online);
    return s_badge_text;
}

/* (the menu calls it through launch; the header's prelaunch stays for an older menu's sake: ABI 4 checks it) */
static void n_prelaunch(void)
{   /* the call across the launch (onabi.h om_on_keep): a failed or canceled one reads this overlay again */
    om_online_keep.up = link_prelaunch(&om_online_keep.game);
}

static uint32_t n_launch(uint8_t kind)
{
    if (s_launch_due == 1) { s_launch_due = 2; kind = OM_LK_ROOM; }
    else kind = link_kind(kind, om_online_keep.idx);       /* a switchboard disc from the library: the call kept too */
    if (!om_onui_launch(&g_on_ui, kind)) return flags();       /* the question shows */
    n_prelaunch();                                         /* LOADING, the UART quiet, the call kept */
    exit_hook(0);                                          /* the overlay is the launch's to overwrite now */
    return flags() | OM_ON_F_LAUNCH;
}
static void n_shutdown(void)
{
    char me[OM_NAME_MAX + 1];
    strcpy(me, g_on_ui.me);
    link_shutdown();
    prefs_due();                                           /* hung up: a change still waiting is written first */
    {   /* ... and one the card did not take stays ours, and due */
        uint8_t a = g_on_ui.at_start, p = g_on_ui.pop_all, m = g_on_ui.modem, d = g_on_ini.dte;
        om_onui_init(&g_on_ui, me);
        prefs_load();
        if (g_on_ini_tries) { g_on_ui.at_start = a; g_on_ui.pop_all = p; g_on_ui.modem = m; g_on_ini.dte = d; }
    }
    exit_hook(0);
}
