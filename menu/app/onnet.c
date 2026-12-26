/* menu/app/onnet.c -- ONLINE.BIN's entry. BSD-3-Clause. */
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include "sgl.h"
#include "onabi.h"
#include "ondraw.h"
#include "folders.h"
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

static om_onui s_u;
static om_onini s_ini;                      /* ONLINE.INI as last read or written; s_ini_ok: the card answered for it */
static uint8_t s_ini_ok, s_prefs;           /* s_prefs: tries left to write it (prefs_due) */
static uint8_t s_slow;                      /* a call at 28800 answered nothing: this boot's next are at 14400 */
static om_odlobby s_l;                      /* the lobby as the link knows it (the screens' lists) */
static char s_badge[16];                    /* "255 INVITE", "ONLINE . 255": 14 B at most */
static uint8_t s_players;                   /* online, from the link (the badge's n) */
static uint8_t s_seen;                      /* invites already announced in the library (its toast) */
static uint8_t s_go;
static uint8_t s_room_ok;                   /* Change game's list is read (OM_ON_F_ROOM, room_list) */
static uint8_t s_resort;                    /* its rows changed under the menu's list (OM_ON_F_RESORT, once) */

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
static uint32_t s_isize;                    /* the file's size at n_init (0: none) */
static int s_fd = -1;
static const char *s_itext;                 /* no card: the same lines in memory, from the helper's games (ongames.h) */
static uint32_t s_itlen;
static uint32_t s_at;                       /* where s_fd is (om_sd_read_seq) */

/* One rule for every card command Online asks for itself (ONLINE.IDX, TERMS.TXT, ONLINE.INI's settings; Rudger, #15
 * 2026-12-22). A command the card does not answer is a full timeout with the menu stopped (about 28 s on hardware,
 * satiator.h). So after one, none is asked until the card has answered some other command of the menu's (the music,
 * a cover): s_diag.ok moved. A silent card costs one timeout (and the open file's close), whoever asks next.
 * The reads nobody asked for (the games' list, the rooms' titles, a cover's game: quiet frames, idx_hold) wait
 * longer: a card that answers reads but stalls on a path (the live stall of 2026-12-03) would cost a timeout for
 * every read of the music's it answers. So OM_IDX_TRIES unanswered commands of theirs in all (a session online), and
 * the next read not within OM_IDX_GAP_S of the one before, then twice that: the menu is the player's in between.
 * A read the player asked for (a press, a room's start, a connect they began: idx_ask) gets one try whatever the
 * card did before -- with the music off and the covers cached nothing else asks, and one hiccup would refuse a
 * room's LOAD on a card that works (Rudger, #15 2026-12-23). Unanswered, the rest of that ask is refused: one
 * timeout a press (and an open file's close). It cannot repeat by itself, so it is not one of the OM_IDX_TRIES; it
 * still starts the silence and the gap. Answered, the count starts again: the card reads that file */
#define OM_IDX_TRIES 3u
#define OM_IDX_GAP_S 120u
#define OM_IDX_ONCE_S 60u                   /* idx_scan_once: the helper's START_LOAD_S, a room's wait for its LOAD */
static uint32_t s_iwait;                    /* a command the card did not answer: its answered ones by then
                                             * (s_diag.ok), + 1 */
static uint32_t s_inext;                    /* the frame from which the next unasked read may come */
static uint8_t s_itries;                    /* commands unanswered, of the reads nobody asked for */
static uint8_t s_iplayer;                   /* a read the player asked for is under way (idx_ask) */
static uint32_t s_it;                       /* ... s_diag.tmo at its start */
static int idx_silent(void) { return s_iwait == s_diag.ok + 1u; }
static int idx_hold(void)
{
    return s_itries >= OM_IDX_TRIES || idx_silent() || (s_iwait && (int32_t)(g_frames - s_inext) < 0);
}
static void idx_asked(uint32_t t)           /* t: s_diag.tmo before the command (the card's unanswered ones so far) */
{
    if (s_diag.tmo == t) return;
    s_iwait = s_diag.ok + 1u;
    if (!s_iplayer && s_itries < OM_IDX_TRIES) s_itries++;
    s_inext = g_frames + (s_itries ? s_itries : 1u) * OM_IDX_GAP_S * g_fps;
}
static void idx_ask(void) { s_iwait = 0; s_iplayer = 1; s_it = s_diag.tmo; }
static int idx_ask_end(void)                /* 1: the card answered all of it */
{
    s_iplayer = 0;
    if (s_diag.tmo != s_it) return 0;
    s_itries = 0;
    return 1;
}
static int idx_rd(uint32_t off, void *dst, uint32_t len)
{
    uint32_t t = s_diag.tmo;
    int r;
    if (idx_silent()) return -1;
    if (s_itext) { memcpy(dst, s_itext + off, len); return 0; }
    if (s_fd < 0) {
        om_art_invalidate();
        if ((s_fd = om_sd_open(IDX_PATH)) < 0) { idx_asked(t); return -1; }
        s_at = 0;
    }
    r = om_sd_read_seq(s_fd, &s_at, off, dst, len) < 0 ? -1 : 0;
    idx_asked(t);
    return r;
}
static void idx_close(void)
{
    if (s_fd >= 0) s_close(s_fd);
    s_fd = -1;
}
static void idx_size(void)
{
    uint32_t t = s_diag.tmo;
    s_isize = 0;
    if (idx_silent()) return;
    if (s_itext) { s_isize = s_itlen; return; }
    om_art_invalidate();
    if (om_sd_size(IDX_PATH, &s_isize) != 0) s_isize = 0;
    idx_asked(t);
}
static int idx_scan(int (*each)(const om_idx_line *l, void *ctx), void *ctx)
{
    int r;
    idx_size();
    r = s_isize ? om_idx_scan(idx_rd, s_isize, 0, 0, each, ctx) : 0;
    idx_close();
    return r;
}
static int idx_ask_scan(int (*each)(const om_idx_line *l, void *ctx), void *ctx)
{
    int r;
    idx_ask();
    r = idx_scan(each, ctx);
    idx_ask_end();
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
    return again ? idx_scan(each, ctx) : idx_ask_scan(each, ctx);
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
static uint16_t s_cov_lib = 0xFFFFu;
static om_onart s_oa;                       /* the listed rooms' games -> library entries */
static void cover_set(uint8_t hold)
{
    om_art_hold = hold;
    om_onart_cover(&s_oa, &s_u, s_cov_lib, &om_art_want_lib, om_art_want_near);
}
static void rows_lib(void)
{   /* each listed room's cover (s_l.r[].lib) */
    uint8_t i;
    for (i = 0; i < s_l.nr; i++) s_l.r[i].lib = om_onart_row(&s_oa, i);
}

#ifdef OMSAT_FAKECARD
/* the fake link: a script of events, one every FK_GAP frames, and a lobby and rooms out of the canvas boards */
static om_lfake s_fk;
static uint32_t s_fk_at;
static uint8_t s_fk_join;                   /* the next of k_join to enter our room (host) */
static uint8_t s_fk_inv;                    /* RUDGER's invite sent */
#define FK_GAP 150u                         /* 2.5 s a step: each checklist state can be captured */
static const om_ongame k_card[] = {
    { "Bomberman", 1, { 10, 2, 1 }, { 0 } }, { "Death Tank Zwei", 1, { 7, 2, 1 }, { 0 } },
    { "Guardian Heroes", 1, { 6, 2, 1 }, { 0 } }, { "Winter Heat", 1, { 4, 2, 1 }, { 0 } },
    { "Sega Rally Plus", 2, { 2, 2, 1 }, { "USA", "Japan", 0 } } };
static const om_odroom k_rooms[] = {   /* host, game, people, flags, handle, ping, cover, seats, taken */
    { "RUDGER", "Bomberman", 15, 0, 1, 24, 0, 10, 10 }, { "LEO", "Sega Rally Plus", 3, 0, 2, 31, 0, 2, 2 },
    { "ORIN", "Keriotosse", 15, 0, 3, 40, 0, 4, 4 }, { "MAYU", "Guardian Heroes", 5, 0, 4, 88, 0, 6, 4 },
    { "", "Fighters Megamix", 2, OM_ODR_PRIVATE, 5, 0xFFFF, 0, 2, 2 } };
static const om_odpeer k_peers[] = {
    { "RUDGER", OM_ODP_ROOM, 1, "RUDGER's room \xC2\xB7 Bomberman", 24 }, { "ORIN", OM_ODP_LOBBY, 2, 0, 31 },
    { "MAYU", OM_ODP_PLAYING, 3, "Guardian Heroes", 88 }, { "SAM", OM_ODP_LOBBY, 4, 0, 35 },
    { "LEO", OM_ODP_ROOM, 5, "LEO's room \xC2\xB7 Sega Rally Plus", 31 }, { "KAZ", OM_ODP_LOBBY, 6, 0, 62 },
    { "ANNA", OM_ODP_LOBBY, 7, 0, 28 }, { "PETE", OM_ODP_LOBBY, 8, 0, 45 }, { "YUKI", OM_ODP_LOBBY, 9, 0, 140 } };
static const struct { const char *n; uint16_t ms; } k_ping[] = {
    { "RUDGER", 24 }, { "ORIN", 31 }, { "MAYU", 88 }, { "TOMMY", 40 }, { "DAN", 52 }, { "NINA", 70 } };
static void fk_pings(void)
{   /* the room's members as the helper would ping them (ours unknown) */
    uint8_t i, k;
    for (i = 0; i < s_u.room.n; i++)
        for (k = 0; k < sizeof k_ping / sizeof k_ping[0]; k++)
            if (!strcmp(s_u.room.m[i].name, k_ping[k].n)) s_u.room.m[i].ping = k_ping[k].ms;
}
/* our room's guests as the boards have them (F3.6, F3.5): four take seats and are ready, one watches, one is invited */
static const char *const k_join[] = { "RUDGER", "ORIN", "MAYU", "TOMMY", "DAN", "KAZ" };

static void fk_push(uint8_t kind, uint8_t step, const char *who)
{
    om_lev e;
    memset(&e, 0, sizeof e);
    e.kind = kind; e.step = step;
    strcpy(e.who, who); strcpy(e.room, who);
    om_lfake_push(&s_fk, &e);
}
static void fk_lobby(void)
{
    memcpy(s_l.r, k_rooms, sizeof k_rooms);
    memcpy(s_l.p, k_peers, sizeof k_peers);
    s_l.nr = sizeof k_rooms / sizeof k_rooms[0];
    s_l.np = sizeof k_peers / sizeof k_peers[0];
    s_l.online = 23;
}
static uint8_t s_fk_tries;
static void fk_connect(void)
{   /* the first call is not answered (F1.b2, Try again), the next one gets through */
    om_lfake_init(&s_fk);
    fk_push(OM_LE_STEP_OK, OM_STEP_MODEM, "");
    fk_push(s_fk_tries++ ? OM_LE_STEP_OK : OM_LE_STEP_FAIL, OM_STEP_PC, "");
    fk_push(OM_LE_STEP_OK, OM_STEP_LOBBY, "");
    s_fk_at = g_frames + FK_GAP;
}
static const struct { const char *host, *game; om_game_rules g; const char *seat[10], *line[6], *watch[6]; } k_fkr[] = {
    { "RUDGER", "Bomberman", { 10, 2, 1 },
      { "RUDGER", "KAZ", "ANNA", "PETE", "YUKI", "SAM", "LEO", "DAN", "IVY", "OTTO" },
      { "MAYU", "", "BRUNO" }, { "TOMMY", "NINA", "KEIRA" } },
    { "ORIN", "Keriotosse", { 4, 2, 1 }, { "ORIN", "KAZ", "ANNA", "LEO" },
      { "MAYU", "", "SAM", "YUKI", "PETE", "DAN" }, { "TOMMY", "NINA", "KEIRA", "BRUNO", "IVY", "OTTO" } },
    { "LEO", "Sega Rally Plus", { 2, 2, 1 }, { "LEO", "KAZ" }, { "" }, { "NINA" } },
    { "", "Guardian Heroes", { 6, 2, 1 }, { "", "MAYU", "ORIN", "TOMMY" }, { 0 }, { "NINA" } } };
static void fk_add(const char *n, uint8_t seat, int wait)
{
    om_member *m = &s_u.room.m[s_u.room.n++];
    memset(m, 0, sizeof *m);
    strcpy(m->name, *n ? n : s_u.me);
    m->role = seat ? OM_RM_PLAYER : OM_RM_WATCHER;
    m->seats = seat ? (uint16_t)(1u << (seat - 1u)) : 0;
    m->st = seat && (seat & 1u) ? OM_ST_READY : OM_ST_NOT_READY;
    if (wait) m->queue = ++s_u.room.qseq;
}
static void fk_guest(const char *host, int watch)
{   /* the room joined (a guest): its seats, its wait line (we are in it) and those watching, by its host */
    uint8_t c = 0, i;
    char h[OM_NAME_MAX + 1];
    (void)watch;
    strcpy(h, host);
    while (c < sizeof k_fkr / sizeof k_fkr[0] - 1u && strcmp(k_fkr[c].host, h)) c++;
    om_room_init(&s_u.room, h, &k_fkr[c].g, 0);
    s_u.room.n = 0;
    for (i = 0; i < 10 && k_fkr[c].seat[i]; i++) fk_add(*k_fkr[c].seat[i] ? k_fkr[c].seat[i] : h, (uint8_t)(i + 1u), 0);
    s_u.room.host = 0;
    for (i = 0; i < 6 && k_fkr[c].line[i]; i++) fk_add(k_fkr[c].line[i], 0, 1);
    for (i = 0; i < 6 && k_fkr[c].watch[i]; i++) fk_add(k_fkr[c].watch[i], 0, 0);
    fk_pings();
    s_l.game = k_fkr[c].game;
}
static void fk_cover(void);
static void link_tick(void)
{
    om_lev e;
    fk_cover();
    if (s_u.sc == OM_SC_ROOM && s_u.is_host && s_fk_join < 6 && !before(s_fk_at)) {   /* our guests come in */
        const char *n = k_join[s_fk_join++];
        if (s_fk_join == 6) om_room_invite(&s_u.room, s_u.me, n);
        else {
            om_room_join(&s_u.room, n, s_fk_join == 5);
            om_room_set_ready(&s_u.room, n, 1);
            fk_pings();
        }
        s_fk_at = g_frames + 60u;
    }
    if (!s_fk.n || before(s_fk_at) || !om_lfake_pop(&s_fk, &e)) return;
    om_onui_event(&s_u, &e);
    if (e.kind == OM_LE_STEP_OK && e.step >= OM_STEP_LOBBY) { s_players = 23; fk_lobby(); }
    s_fk_at = g_frames + FK_GAP;
}
static void link_pressed(uint8_t st0)
{
    uint8_t k = s_u.act.kind, watch = (uint8_t)s_u.act.b;
    (void)st0;
    memset(&s_u.act, 0, sizeof s_u.act);
    if (k == OM_LA_CONNECT) fk_connect();
    if (k == OM_LA_DISCONNECT) { om_lfake_init(&s_fk); s_players = 0; memset(&s_l, 0, sizeof s_l); }
    if (k == OM_LA_NAME) { fk_push(OM_LE_STEP_OK, OM_STEP_NAME, ""); s_fk_at = g_frames + 10u; }
    if (k == OM_LA_CREATE) { s_fk_join = 0; s_fk_at = g_frames + FK_GAP; s_l.game = 0; }
    if (k == OM_LA_LEAVE) s_l.game = 0;
    if (k == OM_LA_LEAVE && !s_fk_inv++) {
        fk_push(OM_LE_INVITE, 0, "RUDGER");
        s_fk_at = g_frames + 240u;
    }
    if (k == OM_LA_ANSWER && s_u.sc == OM_SC_ROOM) fk_guest("RUDGER", 0);
    if (k == OM_LA_JOIN) fk_guest(om_room_host(&s_u.room), watch);
}
static uint8_t link_prelaunch(uint32_t *game) { *game = 0; return 0; }
static uint8_t link_kind(uint8_t kind, uint16_t at) { (void)at; return kind; }
static void link_pad(void) { }
static void game_list(void) { }
static void link_drop(void) { }
static void link_exit(void) { }
static void link_shutdown(void) { om_lfake_init(&s_fk); om_art_want_lib = 0; om_art_want_near[0] = om_art_want_near[1] = 0; }
static void link_back(void) { }
static int sd_free(void) { return 1; }
static void terms_tick(void) { if (om_terms_want() >= 0) om_terms_load(0, 0, 0); }   /* no TERMS.TXT here */
static const char *s_fk_want;               /* the title looked for (a script game's, "Bomberman") */
static uint16_t s_fk_hit;
static int fk_one(const om_idx_line *l, void *ctx)
{
    (void)ctx;
    if (!strstr(l->dir, s_fk_want)) return 0;
    s_fk_hit = lib_dir(l->dir);
    return s_fk_hit != 0xFFFFu;
}
static void games_load(void) { idx_size(); }
static uint32_t picked(void) { return OM_ON_F_BACK; }   /* no Change game list on the fake link */
static void link_pressed(uint8_t st0);
static void host_now(uint16_t at)
{   /* Host online: the script's game named in the entry's path, else the Online row's way */
    om_lib_entry e;
    uint8_t k = sizeof k_card / sizeof k_card[0];
    if (at < g_card.lib.count)
        for (om_libidx_entry(&g_card.lib, at, &e), k = 0; k < sizeof k_card / sizeof k_card[0]; k++)
            if (strstr(e.path, k_card[k].title)) break;
    if (k < sizeof k_card / sizeof k_card[0]) om_onui_host(&s_u, k);
    else { s_u.sc = OM_SC_LIBRARY; s_u.sel = 0; om_onui_press(&s_u, OM_PK_A); }
}
static uint32_t host(uint16_t at) { host_now(at); link_pressed(0); return OM_ON_F_OK; }
static uint16_t fk_lib(uint32_t id, void *ctx)
{   /* a listed room's game (the fake link's ids: its row + 1) to its library entry, by its title */
    (void)ctx;
    s_fk_want = k_rooms[id - 1u].game;
    s_fk_hit = 0xFFFFu;
    idx_scan(fk_one, 0);
    return s_fk_hit;
}
static void fk_cover(void)
{
    static const char *seen;
    const char *t = s_u.is_host ? (s_u.game < sizeof k_card / sizeof k_card[0] ? k_card[s_u.game].title : 0) : s_l.game;
    uint32_t ids[OM_OD_ROOMS];
    uint8_t i;
    for (i = 0; i < s_l.nr; i++) ids[i] = i + 1u;
    om_onart_rows(&s_oa, ids, s_l.nr);
    if (t != seen) {
        seen = t;
        s_cov_lib = s_fk_hit = 0xFFFFu;
        if ((s_fk_want = t) != 0) { idx_scan(fk_one, 0); s_cov_lib = s_fk_hit; }
    } else
        om_onart_step(&s_oa, fk_lib, 0);
    rows_lib();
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

static om_glue s_g;
static uint8_t s_io;                        /* saturn_io_init done */

/* Go online only finds and opens it, and a hang-up is the UART's (+++, ATH0) with the modem left on. */
#define SMPC_SR    (*(volatile uint8_t *)0x20100061u)
#define SMPC_SF    (*(volatile uint8_t *)0x20100063u)

static char *put_hex(char *o, uint8_t v)
{
    static const char k[] = "0123456789ABCDEF";
    *o++ = ' '; *o++ = k[v >> 4]; *o++ = k[v & 15u]; *o = 0;
    return o;
}
static void why(char what, int st, uint32_t v0)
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
static uint32_t io_clock(void *user)
{
    (void)user;
    tick_quiet();
    return (*(volatile uint16_t *)0x25F80004u & 1u) ? g_frames * 20u : g_frames * 50u / 3u;   /* TVSTAT PAL bit */
}

static saturn_io_uart_addr_t s_addr;
static uint8_t s_div, s_src;                /* the UART's divisor, who said so (linkspeed.h) */

static int io_init(uint8_t div)
{
    saturn_io_config_t c = SATURN_IO_DEFAULTS;
    c.dial_number = OM_GLUE_CODE;
    c.profile = SATURN_IO_PROFILE_XBAND;
    c.dial_timeout_secs = OM_GLUE_DIAL_S;
    c.on_frame = on_frame;
    c.advanced.use_irq = false;
    c.advanced.clock_ms = io_clock;
    c.advanced.fixed_baud_divisor = div;
    if (saturn_io_init(&c) != SATURN_IO_OK) return -1;
    s_io = 1;
    s_div = div;
    return 0;
}

int om_nh_modem(void)
{   /* the modem main.c powered: found where it answers (no SMPC), opened; 1: a call is up (DCD), at that call's speed */
    uint32_t v0 = om_v2_vblanks();
    saturn_uart16550_t u = { 0, 0, 1 };
    saturn_io_detect_t d;
    saturn_io_detect_result_t r;
    uint8_t held, up;
    int st;
    om_nh_hangup();
    om_ondraw_why[0] = 0;
    saturn_io_detect_begin(&d, io_clock(0), 0, 0);
    while ((r = saturn_io_detect_step(&d, io_clock(0))) == SATURN_IO_DETECT_PENDING)
        ;
    if (r != SATURN_IO_DETECT_PRESENT) { why('N', 0, v0); return -1; }
    s_addr = d.addr;
    u.base = s_addr.base;
    u.stride = s_addr.stride;
    held = link_held(&u);
    up = (uint8_t)saturn_uart_dcd(&u);
    s_src = held ? LINK_LATCH : up ? LINK_CARD : LINK_DEFAULT;
    if (io_init(held ? held : up ? om_dte_reattach_div(&s_ini) : LINK_MODEM) < 0) { why('I', 0, v0); return -1; }
    if ((st = saturn_io_open_at(&s_addr)) != SATURN_IO_OK) { why('O', st, v0); om_nh_hangup(); return -1; }
    return saturn_io_modem_dcd() == 1;
}

int om_nh_redivide(uint8_t div)
{   /* the same UART: its known window, so no probe and no SMPC command */
    if (!s_io) return -1;
    saturn_io_release();
    s_io = 0;
    if (io_init(div) < 0) return -1;
    return saturn_io_open_at(&s_addr) == SATURN_IO_OK ? 0 : -1;
}
uint8_t om_nh_div(void) { return s_div; }

void om_nh_drop(void)
{
    int k;
    for (k = 0; k < 2 && s_io && saturn_io_modem_dcd() == 1; k++) {
        uint32_t end;
        if (k && om_nh_redivide(link_other(s_div)) < 0) return;
        nlc_escape();
        (void)nlc_cmd("ATH0", 0, 0);
        for (end = g_frames + 3u * g_fps; before(end) && saturn_io_modem_dcd() == 1;) { tick_quiet(); nlc_drain(); }
    }
}

static om_atsync s_ats;
static uint8_t s_ats_on, s_atn, s_atres, s_rate;
static char s_atl[LINK_ATI_MAX + 1u], s_ati[LINK_ATI_MAX + 1u];
static uint32_t s_v0;
static uint16_t s_pre;                      /* V-blanks from the first AT to the ATD */

static void at_lines(void)
{   /* the modem's lines since the last frame: s_atres on OK or ERROR (or "0", "4"); ATI0's text kept */
    uint8_t b[32];
    int n, i;
    while ((n = saturn_io_read_raw(b, sizeof b)) > 0)
        for (i = 0; i < n; i++) {
            if (b[i] != '\r' && b[i] != '\n') { if (s_atn < sizeof s_atl - 1u) s_atl[s_atn++] = (char)b[i]; continue; }
            s_atl[s_atn] = 0;
            if (!strcmp(s_atl, "OK") || !strcmp(s_atl, "0")) s_atres = OM_ATS_OK;
            else if (!strcmp(s_atl, "ERROR") || !strcmp(s_atl, "4")) s_atres = OM_ATS_ERROR;
            else if (om_atsync_ati(&s_ats) && !s_ati[0]) (void)link_ati_keep(s_ati, s_atl);
            s_atn = 0;
        }
}

int om_nh_dial_begin(void)
{   /* AT, ATZ, ATI0 (onatsync.h): a NetLink just hung up or powered may not answer yet; then AT at the modem's speed */
    const char *cmd;
    char src;
    uint8_t d;
    int r;
    if (!s_ats_on) {
        om_atsync_begin(&s_ats, io_clock(0));
        s_ats_on = 1;
        s_atn = s_atres = s_rate = 0;
        s_ati[0] = 0;
        s_v0 = om_v2_vblanks();
        if (s_div != LINK_MODEM && om_nh_redivide(LINK_MODEM) < 0) return -1;
    }
    at_lines();
    r = om_atsync_step(&s_ats, io_clock(0), s_atres, &cmd);
    s_atres = OM_ATS_NONE;
    if (cmd) {
        s_atn = 0;
        saturn_io_write_raw((const uint8_t *)cmd, (int)strlen(cmd));
        saturn_io_write_raw((const uint8_t *)"\r", 1);
    }
    if (r == OM_ATS_WAIT) return 0;
    if (!s_rate) {
        s_ini.modem = s_u.modem;
        d = om_dte_decide(&s_ini, s_ati, &src);
        if (s_slow && d == LINK_28800) { d = LINK_14400; src = LINK_SLOWED; }
        s_src = (uint8_t)src;
        if (d != s_div) {
            if (om_nh_redivide(d) < 0) return -1;
            s_rate = 1;
            om_atsync_begin_at(&s_ats, io_clock(0));
            return 0;
        }
    } else if (r == OM_ATS_LATE) {                         /* no OK at that speed */
        if (om_nh_redivide(LINK_MODEM) < 0) return -1;
        s_src = LINK_DEFAULT;
    }
    s_pre = (uint16_t)(om_v2_vblanks() - s_v0);
    s_ats_on = 0;
    saturn_io_session_begin(s_div);         /* the init line, then the dial; 0 would be 14400 whatever the UART is at */
    return 1;
}

void om_nh_silent(void) { s_slow |= s_div == LINK_28800; }

void om_nh_report(uint8_t tries)
{
    char t[LINK_LINE_MAX];
    saturn_io_write_raw((const uint8_t *)t, link_line(t, s_div, (char)s_src, tries, tries ? 0 : s_pre));
    if (!tries) {
        saturn_io_write_raw((const uint8_t *)t, link_ati_line(t, s_ati));
        s_ini.ati = om_dte_crc(s_ati);
    }
    if (s_ini_ok && s_ini.dte != s_div) { s_ini.dte = s_div; if (!s_prefs) s_prefs = 1; }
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
    int up = s_io && saturn_io_handover() == SATURN_IO_OK;
    if (s_io && !up) saturn_io_release();
    s_io = 0;
    return up;
}

void om_nh_hangup(void)
{   /* the call hung up (+++, ATH0: the UART only) and the library released; the modem stays on (main.c's) */
    s_ats_on = 0;
    if (!s_io) return;
    s_io = 0;
    saturn_io_disconnect();
    saturn_io_release();
}

/* Kept of it only what each use needs: the count (read at n_init, offline), MY_GAMES' cursor (om_idx_at),
 * the titles of the rooms the lobby lists. */
static uint8_t s_ngames;                    /* its discs (MY_GAMES' count is a byte: 255 at most) */
static om_idx_cur s_mgc;                    /* MY_GAMES' discs by number */
static om_ongame s_win;                     /* Host online's game: onui's card row 0, its id CREATE's */
static uint32_t s_win_id;
static char s_win_t[OM_IDX_TITLE];
static uint16_t s_hostq = 0xFFFFu;          /* Host online waiting for a quiet frame (its library entry) */
#define RT_POOL 192u                        /* the titles, back to back (8 of 23 B on average; one past it shows "") */
static uint32_t s_rt_id[SB_MAX_ROOMS];      /* the listed rooms' games (and ours, and the players'), */
static uint8_t s_rt_at[SB_MAX_ROOMS];       /* each title's place in s_rt_pool (RT_POOL: none, or not on this card) */
static char s_rt_pool[RT_POOL + 1u];
static uint8_t s_nrt, s_rt_miss, s_rt_used;
static uint32_t s_rt_pick;                  /* and the game of the host's question (missing): its title too */
static int count_one(const om_idx_line *l, void *ctx)
{
    (void)l; (void)ctx;
    if (s_ngames < 255u) s_ngames++;
    return 0;
}
static uint8_t s_mg_free;                   /* MY_GAMES' next read is the player's (my_connect) */
static uint8_t s_cok;
static const char *my_at(int i, uint32_t *id)
{
    const char *title;
    if (!i) {
        if (s_mg_free) { s_mg_free = 0; idx_ask(); }       /* (link_tick ends it: the list is read over the HELLO's step) */
        idx_size();
        om_idx_cur_init(&s_mgc, idx_rd, s_isize);
    }
    title = om_idx_at(&s_mgc, i, id);
    if (!*id && i < s_ngames) {                            /* "not read" goes out: cache_read reads them again, */
        s_g.my_unread = 1;                                 /* after a read error OM_IDX_TRIES - 1 times at most */
        if (idx_silent()) s_cok = 0;
        else if (s_itries < OM_IDX_TRIES - 1u) { s_itries++; s_cok = 0; }
    }
    return title;
}
static void games_load(void)
{   /* no file is an answer (no games); a command the card did not answer, or a part read, is not */
    uint32_t t = s_diag.tmo;
    int silent = idx_silent();
    s_ngames = 0;
    if (idx_scan(count_one, 0) < 0 || silent || s_diag.tmo != t) { s_ngames = 0; s_g.my_unread = 1; }
    om_idx_cur_init(&s_mgc, idx_rd, s_isize);
    om_glue_set_my_games(&s_g, s_ngames, my_at);
}
/* a connect the player started: MY_GAMES' read gets its one try. The redials the menu makes by itself (onglue.c
 * lost) do not: on a dead card that would go round -- connect, a timeout, the call lost, redial */
static void my_connect(void) { s_mg_free = 1; }
/* the helper's LOAD (onglue.c keeps it in s_g.load): its game's library entry; none: LOADING "not here" */
static int load_one(const om_idx_line *l, void *ctx)
{
    uint16_t i;
    (void)ctx;
    if (l->id != s_g.load.game || (i = lib_dir(l->dir)) == 0xFFFFu) return 0;
    om_online_keep.idx = i;
    om_online_keep.cwx = l->cwx;
    s_go = 1;
    return 1;
}
static void load_check(void)
{
    if (!s_u.sess.in_room && !s_g.load_out) s_g.load.game = 0;   /* left (B in the count, removed): never launched */
    if (s_go || !s_g.load.game || s_u.count) return;     /* the start's countdown first (onglue.c, OM_DL_COUNT) */
    idx_scan_once(s_g.load.game, load_one, 0);
    if (s_go) return;
    sbc_loading(s_g.load.game, true);                      /* not on this card: the helper tells the room, onui us */
    s_g.load.game = 0;
    if (!s_g.load_out) {
        om_lev e;
        memset(&e, 0, sizeof e);
        e.kind = OM_LE_START;
        e.step = 1;
        om_onui_event(&s_u, &e);
    }
}
/* Host online (OM_ON_KEY_HOST): the Launch Options game's ONLINE.IDX line, by its folder */
static int host_one(const om_idx_line *l, void *ctx)
{
    om_lib_entry e;
    om_libidx_entry(&g_card.lib, *(const uint16_t *)ctx, &e);
    if (!strstr(e.path, l->dir)) return 0;
    s_win_id = l->id;
    strncpy(s_win_t, l->display, sizeof s_win_t - 1u);   /* shown; the helper gets the id */
    s_win.title = s_win_t;
    s_win.versions = 1;
    s_win.g = l->g;
    return 1;
}
static void host_now(uint16_t at)
{   /* no ONLINE.IDX line for it: the Online row's way (Go online?, or the Lobby) */
    s_win_id = 0;
    if (at < g_card.lib.count) idx_ask_scan(host_one, &at);
    if (s_win_id) {
        om_onui_set_card(&s_win, 1);
        om_glue_set_games(&s_g, &s_win_id, 1);
        om_onui_host(&s_u, 0);
    } else { s_u.sc = OM_SC_LIBRARY; s_u.sel = 0; om_onui_press(&s_u, OM_PK_A); }
}
static void link_pressed(uint8_t st0);
static uint32_t host(uint16_t at)
{
    if (om_glue_quiet(&s_g)) { host_now(at); link_pressed(0); }
    else s_hostq = at;                                     /* a reply is due: at the next quiet frame */
    return OM_ON_F_OK;
}
/* the card's online games by id as library entries, read once online on a quiet frame (lib_dir walks the library for
 * each line): Change game's list and the covers are made from it with no card read */
static uint32_t s_cid[OM_GLUE_PICK];
static uint16_t s_clib[OM_GLUE_PICK];
static uint8_t s_cn, s_cok;
static uint8_t s_nread;
static int cache_one(const om_idx_line *l, void *ctx)
{
    uint16_t e;
    (void)ctx;
    if (s_nread < 255u) s_nread++;
    if (s_cn < OM_GLUE_PICK && (e = lib_dir(l->dir)) != 0xFFFFu) { s_cid[s_cn] = l->id; s_clib[s_cn++] = e; }
    return 0;
}
static void cache_read(void)
{
    uint32_t t = s_diag.tmo;                               /* satiator.h: the card's unanswered commands so far */
    int r;
    if (idx_silent()) return;                              /* (asking nothing is not an answer) */
    s_cn = s_nread = 0;
    r = idx_scan(cache_one, 0);
    s_cok = s_diag.tmo == t;                               /* read once the card answered all of it (no file is an
                                                            * answer: no games). A command it did not answer (2026-12-22):
                                                            * not read, so a card that answers again is read again
                                                            * -- by idx_scan's rule, not on every quiet frame */
    if (s_cok && !r && s_g.my_unread) om_glue_my_games_read(&s_g, s_ngames = s_nread);
}
/* a quiet frame online */
static void cache_tick(void)
{
    if (!s_cok && !idx_hold()) cache_read();
}
/* Change game with the games not read: one read for the press, whatever went before (after OM_IDX_TRIES too, or
 * nothing would ever ask again). 0: not answered, no list to show (om_onui_no_card) */
static int change_read(void)
{
    if (!s_cok) { idx_ask(); cache_read(); idx_ask_end(); }
    return s_cok;
}
static uint16_t lib_cached(uint32_t id)
{
    uint8_t k;
    for (k = 0; id && k < s_cn; k++)
        if (s_cid[k] == id) return s_clib[k];
    return 0xFFFFu;
}
/* Until the helper's GAMES answers, and with nobody else in the room, it is every game on the card */
static uint16_t s_rlib[OM_GLUE_PICK], s_nlib[OM_GLUE_GAMES];   /* s_nlib: s_g.nid's, the games not everyone has */
static uint8_t s_ggen, s_checking, s_gq;    /* the GAMES read seen; its answer awaited; frames until it is asked */
static void room_map(void)
{
    uint8_t k;
    for (k = 0; k < s_g.ngames; k++) s_rlib[k] = lib_cached(s_g.gid[k]);
    for (k = 0; k < s_g.nnot; k++) s_nlib[k] = lib_cached(s_g.nid[k]);
    om_onpick_set(s_rlib, s_g.ngames);
    s_u.n_games = s_g.ngames;
}
static void room_list(void)
{
    uint8_t k;
    s_g.gid[0] = s_g.rgame;
    s_g.ngames = 1;
    s_g.nnot = 0;
    s_g.nthr = 0;
    for (k = 0; k < s_cn && s_g.ngames < OM_GLUE_PICK; k++)
        if (s_cid[k] != s_g.rgame) s_g.gid[s_g.ngames++] = s_cid[k];
    room_map();
    om_online_fill = om_onpick_fill;
    s_ggen = s_g.games_gen;
    s_checking = s_u.room.n > 1 || !(sbc_helper_caps & SB_CAP_MENU);
    s_room_ok = 1;
}
static void change_list(void)
{   /* Change game's list: the card's games, once read; a card that is not answering: said, and back on the room */
    if (s_u.sc != OM_SC_CHANGE_GAME || s_room_ok) return;
    if (!s_cok && !om_glue_quiet(&s_g)) return;            /* its read: between POLLs */
    if (change_read()) room_list();
    else om_onui_no_card(&s_u);
}
static const char *title_of(uint32_t id, int ask);
static int missing(uint16_t at)
{   /* A on a game not everyone has: who, as far as the helper's flags tell (onglue.c om_glue_missing). One player, and
     * we host: asked whether to remove them and play it (the user, 2026-12-23; onui.h om_onui_remove_q) */
    char t[OM_TOAST_MSG];
    int k = om_onpick_match(s_nlib, s_g.nnot, at);
    const char *who = om_glue_lacker(&s_g, &s_u, k);
    if (who) {
        om_onui_remove_q(&s_u, who, s_g.nid[k]);
        if (s_u.dl == OM_DL_REMOVE) {
            if (!*title_of(s_g.nid[k], 0)) { s_rt_pick = s_g.nid[k]; s_rt_miss = 1; }   /* its title: one read, on
                                                            * the next quiet frame ("this game" until then) */
            return 1;
        }
    }
    om_folders_status(om_glue_missing(&s_g, &s_u, k, t, sizeof t));
    return 0;
}
static uint32_t room_pick(uint16_t at)
{   /* the list's A on a row it takes: that row's place in s_rlib; on another row, who lacks it */
    int k = om_onpick_find(at);
    if (s_u.sc == OM_SC_CHANGE_GAME && k < 0) return missing(at) ? OM_ON_F_OK : 0;   /* asked: as a pick taken */
    if (k < 0 || s_u.sc != OM_SC_CHANGE_GAME) return OM_ON_F_BACK;
    s_u.sel = (uint8_t)k;
    om_onui_press(&s_u, OM_PK_A);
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
    for (k = 0; k < s_nrt; k++)
        if (s_rt_id[k] == l->id && s_rt_at[k] == RT_POOL && s_rt_used + n <= RT_POOL) {
            memcpy(s_rt_pool + s_rt_used, l->display, n);
            s_rt_at[k] = s_rt_used;
            s_rt_used = (uint8_t)(s_rt_used + n);
        }
    return 0;
}
static void rt_add(uint32_t id)
{
    uint8_t k;
    for (k = 0; k < s_nrt && s_rt_id[k] != id; k++)
        ;
    if (k == s_nrt && id && k < SB_MAX_ROOMS) { s_rt_id[k] = id; s_rt_at[k] = RT_POOL; s_nrt++; }
}
static void titles(void)
{   /* the listed rooms' games first, then our room's and the players' (as long as places are left) */
    uint8_t i;
    uint32_t t = s_diag.tmo;
    if (idx_hold()) return;                               /* the card is not answering: asked again once it does */
    s_nrt = s_rt_used = 0;
    for (i = 0; i < s_g.rooms.n && i < SB_MAX_ROOMS; i++) rt_add(s_g.rooms.room[i].game);
    rt_add(s_g.rgame);
    rt_add(s_rt_pick);                                    /* (kept: one place, after the room's own) */
    for (i = 0; i < SB_MAX_PEERS && (int)i < s_g.state.n; i++) rt_add(s_g.state.peer[i].game);
    idx_scan(title_one, 0);
    if (s_diag.tmo != t) s_nrt = 0;                               /* not answered: none known, so the next draw asks again
                                                            * (a title left blank here was never read again) */
    s_rt_miss = 0;
}
static const char *title_of(uint32_t id, int ask)   /* ask: a listed room's (a miss reads them again) */
{
    uint8_t k;
    for (k = 0; k < s_nrt; k++)
        if (s_rt_id[k] == id) return s_rt_pool + s_rt_at[k];   /* RT_POOL: the pool's end, "" */
    if (ask) s_rt_miss = 1;
    return "";
}

/* the helper's STATE and ROOMS as the screens' lists */
static void lobby_of(void)
{
    uint8_t i, k;
    s_l.nr = s_l.np = 0;
    s_l.online = s_players;
    s_l.bps = s_io ? (uint16_t)saturn_io_get_stats().baud_rate : 0;
    s_l.rtt = s_g.rtt;
    {   /* the listed rooms' games, for their covers */
        uint32_t ids[OM_OD_ROOMS];
        for (i = 0; i < s_g.rooms.n && i < SB_MAX_ROOMS && i < OM_OD_ROOMS; i++) ids[i] = s_g.rooms.room[i].game;
        om_onart_rows(&s_oa, ids, i);
    }
    for (i = 0; i < s_g.rooms.n && i < SB_MAX_ROOMS && s_l.nr < OM_OD_ROOMS; i++) {
        const sb_room_entry_t *e = &s_g.rooms.room[i];
        om_odroom *r = &s_l.r[s_l.nr++];
        r->host = e->host_name;                            /* sbc's, NUL-ended (12 at most) */
        r->game = e->game ? title_of(e->game, 1) : "No game yet";   /* a new room: its host is picking */
        r->n = e->members;
        r->handle = e->handle;
        r->seats = sbc_helper_caps & OM_GLUE_CAP_SEATS ? e->seats : 0;   /* the game's, when the helper tells them: else
                                                            * its own 12 places for every room -- not shown */
        r->taken = r->seats ? e->taken : 0;
        r->ping = 0xFFFF;                                  /* its host's (host 0: us) */
        for (k = 0; k < SB_MAX_PEERS && e->host; k++)
            if (s_g.state.peer[k].idx == e->host) r->ping = s_g.state.peer[k].ping;
        r->flags = (uint8_t)((e->flags & SB_RF_PLAYING ? OM_ODR_PLAYING : 0) |
                             (e->flags & SB_RF_PRIVATE ? OM_ODR_PRIVATE : 0) | (e->flags & SB_RF_MINE ? OM_ODR_MINE : 0));
    }
    for (i = 0; s_l.np < OM_OD_PEERS; i++) {               /* us first, then the helper's (onglue.c om_glue_peer) */
        om_glue_row w;
        om_odpeer *o = &s_l.p[s_l.np];
        if (!om_glue_peer(&s_g, s_u.me, s_u.sess.in_room, i, &w)) break;
        o->name = w.name;
        o->what = title_of(w.game, 0);                     /* the game they are in or play (art audit: was "a room") */
        if (o->what && !*o->what) o->what = 0;
        o->idx = w.idx;
        o->ping = w.ping;
        o->where = w.where;                                 /* OM_HLP_* and OM_ODP_* agree (onui.h) */
        o->host = w.host;
        s_l.np++;
    }
    s_l.game = s_g.rhandle ? title_of(s_g.rgame, 0) : 0;   /* a guest's room head and the chip (art audit) */
    if (s_l.game && !*s_l.game) s_l.game = 0;
    s_l.pick = s_u.dl == OM_DL_REMOVE ? title_of(s_u.rm_game, 0) : 0;   /* the host's question (missing asked for it) */
}
static uint32_t s_cov_id;
/* no drive of our own: the library is what the helper can load here. Asked until it has read its folder */
static uint8_t s_hg_ok;
static uint32_t s_hg_at;
static void helper_games(void)
{
    sb_games_t gs;
    int n;
    if (s_hg_ok || (int32_t)(g_frames - s_hg_at) < 0) return;
    s_hg_at = g_frames + 2u * g_fps;
    if (!sbc_games(&gs) || (gs.flags & SB_F_GAMES_BUSY)) return;
    if ((n = om_ongames(&gs, g_card.db_rc ? 0 : &g_card.db, g_bufs.lib, g_bufs.lib_cap, &g_card.lib, &s_itext, &s_itlen)) <= 0) return;
    s_hg_ok = 1;
    s_ngames = (uint8_t)n;
    s_cok = 0;
    s_nrt = 0;                                             /* the titles and covers looked up before it: again */
    s_cov_id = 0;
    om_online_keep.relist = 1;
}
static uint32_t s_cov_id;                   /* the game s_cov_lib was resolved for (once when it changes) */
static uint32_t s_fid;                      /* a game's id -> its library entry (lib_of) */
static uint16_t s_flib;
static int find_one(const om_idx_line *l, void *ctx)
{
    (void)ctx;
    if (l->id != s_fid) return 0;
    s_flib = lib_dir(l->dir);
    return s_flib != 0xFFFFu;               /* another disc of that game may be on the card */
}
static uint16_t lib_cached(uint32_t id);
static uint8_t s_cok;
static uint16_t lib_of(uint32_t id, void *ctx)
{
    (void)ctx;
    if (s_cok || idx_hold()) return lib_cached(id);
    s_fid = id;
    s_flib = 0xFFFFu;
    idx_scan(find_one, 0);
    return s_flib;
}
/* A game's disc for the helper (onglue.h om_glue_disc_fn): its library entry from the games read at call-in (no card
 * command), then the stamp from its image (satfs.c). The card's commands keep idx_rd's rule: a press's read is not
 * asked of a card that has gone silent, a read nobody pressed for (the room's game changed) waits as idx_hold says,
 * and an unanswered command counts with the others. The games not read: at a press "the card did not answer", never
 * "not on this card"; by itself "not yet" (OM_DS_LATER: back from a game they are read on the first quiet frame, and
 * nothing is said of a card nobody has asked). More discs than the table holds: the file itself is asked for that
 * one. */
static uint8_t disc_stamp(uint32_t id, int asked, uint8_t *stamp)
{
    uint32_t t = s_diag.tmo;
    uint16_t e;
    int rc;
    if (asked ? idx_silent() : idx_hold()) return OM_DS_SILENT;
    if (!s_cok) return asked ? OM_DS_SILENT : OM_DS_LATER;
    if ((e = lib_cached(id)) == 0xFFFFu && s_cn >= OM_GLUE_PICK) {
        s_fid = id;
        s_flib = 0xFFFFu;
        idx_scan(find_one, 0);
        if (s_diag.tmo != t) return OM_DS_SILENT;
        e = s_flib;
    }
    if (e == 0xFFFFu) return OM_DS_ABSENT;
    idx_close();
    om_art_invalidate();                                   /* ART.PAK closed first (idx_rd) */
    rc = om_satfs_stamp(lib_path(e), stamp);
    idx_asked(t);
    return om_stamp_status(rc, stamp);
}
/* The call that sends a stamp (onglue.h om_glue_do_disc_fn): the shared client's (Rudger's, online/sbc.c). With 0 the
 * glue asks for no stamp and sends what it always did. */
#define DISC_SEND sbc_room_do_disc
static void link_tick(void)
{
    if (s_u.sc != OM_SC_CHANGE_GAME) s_room_ok = s_checking = s_gq = 0;
    if (s_gq && !--s_gq && s_u.act.kind == OM_LA_NONE) s_u.act.kind = OM_LA_GAMES;   /* the list drawn first */
    {   /* a connect the player started, once for each */
        static uint8_t seen;
        if (s_u.act.kind != OM_LA_CONNECT) seen = 0;
        else if (!seen) { seen = 1; my_connect(); }
    }
    om_glue_step(&s_g, &s_u, g_frames);
    idx_close();                                           /* MY_GAMES' file, if HELLO's step left it open */
    s_iplayer = 0;                                         /* ... and its read, if it was the player's (my_at) */
    s_players = om_glue_players(&s_g);
    if (s_room_ok && s_g.games_gen != s_ggen) {            /* the helper's answer: who has what, re-sorted */
        s_ggen = s_g.games_gen;
        if (s_g.ngames) { room_map(); s_resort = 1; }
        else room_list();                                  /* none read: the card's list stays */
        s_checking = 0;
    }
    if (om_glue_quiet(&s_g)) {                             /* the card's reads: between POLLs only */
        if (s_g.nodrive && s_u.sess.st == OM_SS_ONLINE) helper_games();
        if (s_hostq != 0xFFFFu) { uint16_t at = s_hostq; s_hostq = 0xFFFFu; host_now(at); }   /* its request: next tick */
        if (s_u.sess.st == OM_SS_ONLINE) cache_tick();
        if (s_rt_miss) titles();
        load_check();
        if (s_g.rgame != s_cov_id) {                       /* one game's library entry a frame (lib_dir) */
            s_cov_id = s_g.rgame;
            s_cov_lib = s_cov_id ? lib_of(s_cov_id, 0) : 0xFFFFu;
        } else
            om_onart_step(&s_oa, lib_of, 0);
    }
    change_list();
    lobby_of();
    s_l.room_ok = s_room_ok;
    s_l.checking = s_checking;
    if (s_go == 1 && !s_g.load.game) s_go = 0;             /* its start was cancelled before the launch went */
    rows_lib();
    cover_set((uint8_t)!om_glue_quiet(&s_g));
    om_audio_hold = (uint8_t)om_glue_sd_hold(&s_g);        /* the music's refill waits for the reply (audio.h) */
}
static void link_pressed(uint8_t st0)
{
    (void)st0;
    if (s_u.act.kind != OM_LA_NONE) link_tick();   /* at once: a Disconnect leaves no tick behind it */
}
static void game_list(void)
{
    if (s_u.act.kind == OM_LA_GAMES) { s_u.act.kind = OM_LA_NONE; s_gq = 8; }
    else if (s_u.sc == OM_SC_CHANGE_GAME && !s_room_ok && !s_gq && !(sbc_helper_caps & SB_CAP_MENU))
        s_gq = 8;                                          /* no MY_GAMES: its list is its own folder, not the card's */
    change_list();
}
/* before LAUNCHER.BIN's body is read: LOADING to the helper, then the UART quiet with the call left up (the game's own
 * code redials the helper) */
static uint8_t link_prelaunch(uint32_t *game) { return (uint8_t)om_glue_prelaunch(&s_g, game); }
/* a launch that failed or was canceled left the call up (om_online_keep): it is dropped (the modem off), a known state;
 * going back to the room after a game is the next step's */
static void link_drop(void) { if (om_nh_modem() == 1) om_nh_drop(); om_nh_hangup(); }   /* at the call's own speed */
static void online_ret_mark(void);
static void link_exit(void)
{
    static uint8_t once;
    if (!once++ && om_glue_exit(&s_g)) online_ret_mark();
    s_io = 0;
}
static void link_shutdown(void)
{
    uint8_t unread = s_g.my_unread, nodrive = s_g.nodrive;
    if (s_g.st >= OM_GS_NAME) sbc_bye(0);
    om_nh_hangup();
    om_glue_init(&s_g);
    s_g.debug = om_online_keep.debug;
    s_g.nodrive = nodrive;
    om_pad_remote = 0;
    om_glue_set_my_games(&s_g, s_ngames, my_at);
    if (!s_g.nodrive) om_glue_set_disc(&s_g, disc_stamp, DISC_SEND);   /* else the helper loads its own discs */
    s_g.my_unread = unread;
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
    s_fid = l->id;
    return 1;
}
static uint8_t link_kind(uint8_t kind, uint16_t at)
{
    uint8_t k;
    s_fid = 0;
    for (k = 0; s_cok && k < s_cn && !s_fid; k++)
        if (s_clib[k] == at) s_fid = s_cid[k];
    if (!s_fid && at < g_card.lib.count && om_glue_quiet(&s_g)) idx_ask_scan(id_one, &at);
    return om_glue_launch_kind(&s_g, kind, s_fid);
}
static void link_pad(void)
{
    if (!s_g.debug) return;
    om_pad_remote = om_glue_pad(g_frames);
    om_pad_remote_end = g_frames + 2u;                     /* released if the overlay stops ticking */
}
static void link_back(void) { om_glue_back(&s_g, &s_u, g_frames); }   /* back from a room's game: on our room, after
                                                                       * B Stay offline's few seconds */
static int sd_free(void) { return om_glue_quiet(&s_g); }   /* no helper reply due: the card may be used */
static int t_rd(uint32_t off, void *dst, uint32_t len) { return om_sd_read_seq(s_fd, &s_at, off, dst, len) < 0 ? -1 : 0; }
static void terms_tick(void)
{
    uint32_t size = 0;
    int w = om_terms_want();
    uint32_t t = s_diag.tmo;
    if (w < 0 || !om_glue_quiet(&s_g) || idx_silent()) return;   /* (idx_rd's rule: asked once the card answers) */
    idx_close();
    om_art_invalidate();                                   /* ART.PAK closed first (idx_rd) */
    if (om_sd_size("/aether/TERMS.TXT", &size) != 0 || (s_fd = om_sd_open("/aether/TERMS.TXT")) < 0) size = 0;
    s_at = 0;
    om_terms_load(t_rd, size, (uint8_t)w);
    idx_asked(t);
    idx_close();
}
#endif

/* an invite while the library shows: its toast (the Online row's badge says it too) */
static void announce(void)
{
    char t[OM_INVITE_TOAST];
    if (s_u.badge > s_seen && s_u.sc == OM_SC_LIBRARY && s_u.dl == OM_DL_NONE && s_u.pop_all) {
        s_u.dl = OM_DL_INVITE;                             /* Online settings' "Invites pop up": everywhere */
        s_u.dl_sel = 0;
        s_u.dl_title = "Invite";
        s_u.dl_line = s_u.inv;
    } else if (s_u.badge > s_seen && s_u.sc == OM_SC_LIBRARY && s_u.dl == OM_DL_NONE) {
        om_onui_invite_toast(&s_u, t, sizeof t);
        om_folders_status_soft(t);
    }
    s_seen = s_u.badge;
}

static uint32_t flags(void)
{
    int room = s_u.sc == OM_SC_CHANGE_GAME && s_room_ok && s_u.dl == OM_DL_NONE, lib = s_u.sc == OM_SC_LIBRARY || room;
    return (!lib || s_u.dl != OM_DL_NONE ? OM_ON_F_SCREEN : 0) | (!lib ? OM_ON_F_BODY : 0) |
           (s_u.sc == OM_SC_CONNECT ? OM_ON_F_ISTL : 0) | (room ? OM_ON_F_PICK | OM_ON_F_ROOM : 0) |
           (room && s_resort ? OM_ON_F_RESORT : 0) |
           (s_u.sess.st != OM_SS_OFF ? OM_ON_F_ON : 0) | (s_go == 1 ? OM_ON_F_GO : 0) |
           (s_u.sess.st != OM_SS_OFF && lib && s_u.dl == OM_DL_NONE ? OM_ON_F_CHIP : 0);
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
    if (s_u.at_start != OM_AT_ALWAYS) s_ini.at_start = s_u.at_start;
    s_ini.pop_all = s_u.pop_all;
    s_ini.modem = s_u.modem;
    s_ini.ret = ret;
    om_art_invalidate();                                   /* ART.PAK closed first (idx_rd) */
    n = om_onini_compose(&s_ini, t);
    if (om_drive_now->can & OM_DRV_KEEPS) {
        int rc = om_keep_put(OM_KEEP_ONLINE, t, n);
        const char *m = rc && s_prefs > 1 ? om_keep_error(rc) : 0;
        if (m) om_folders_status_soft(m);   /* the player's change, not a call's dte */
        return;
    }
    om_sd_replace(OM_INI_PATH, t, n);
}
static void prefs_save(void) { ini_save(0); }
#ifndef OMSAT_FAKECARD
static void online_ret_mark(void)
{   /* no card: its boot goes online without ret=1 (folders.c boot_online_read), so only a change still waiting is written */
    if (!(om_drive_now->can & OM_DRV_KEEPS)) ini_save(1);
    else if (s_prefs && !om_pop_active()) ini_save(0);
}
#endif
static void prefs_due(void)
{
    uint32_t t = s_diag.tmo;
    if (om_pop_active()) return;                           /* its arena is keep.h's work area */
    if (!s_prefs || !sd_free() || idx_silent() || (s_iwait && (int32_t)(g_frames - s_inext) < 0)) return;   /* (idx_rd's
                                                            * rule, and the gap: a change not taken is tried again) */
    s_iplayer = 1;                                         /* the player's change: not one of the OM_IDX_TRIES */
    prefs_save();
    if (s_diag.tmo == t) s_prefs = 0;
    else s_prefs--;                                        /* not answered: due once more (it was dropped), no more:
                                                            * each try on a card that stalls stops the menu */
    idx_asked(t);
    s_iplayer = 0;
}
static void prefs_load(void)
{
    om_art_invalidate();                                   /* ART.PAK closed first (idx_rd) */
    char t[OM_INI_MAX] __attribute__((aligned(4)));
    uint32_t n, t0 = s_diag.tmo;
    int r;
    om_onini_defaults(&s_ini);
    s_ini_ok = 0;
    if (!(om_drive_now->can & OM_DRV_READS)) s_u.at_start = OM_AT_ALWAYS;
    if (idx_silent()) return;                              /* (idx_rd's rule) */
    r = om_drive_now->can & OM_DRV_KEEPS ? om_keep_get(OM_KEEP_ONLINE, t, sizeof t, &n)
                                         : om_sd_read_all(OM_INI_PATH, t, sizeof t, &n);
    idx_asked(t0);
    s_ini_ok = s_diag.tmo == t0;                           /* no file yet is an answer too */
    if (r) return;
    om_onini_parse(&s_ini, t, n);
    if (s_u.at_start != OM_AT_ALWAYS) s_u.at_start = s_ini.at_start;
    s_u.pop_all = s_ini.pop_all;
    s_u.modem = s_ini.modem;
}

static int n_init(void)
{
    om_onui_init(&s_u, "");                 /* the name: the helper's stored one, or the name step */
    idx_ask();                              /* entering Online: one ask, the settings and the games' count */
    prefs_load();
    if (om_online_keep.up) { om_online_keep.up = 0; link_drop(); }
#ifndef OMSAT_FAKECARD
    s_g.debug = om_online_keep.debug;
    s_g.nodrive = !(om_drive_now->can & OM_DRV_STARTS);
#endif
#ifdef OMSAT_FAKECARD
    om_onui_set_card(k_card, sizeof k_card / sizeof k_card[0]);
#endif
    games_load();                           /* the card's online discs (/aether/ONLINE.IDX) */
    idx_ask_end();
#ifndef OMSAT_FAKECARD
    if (!s_g.nodrive) om_glue_set_disc(&s_g, disc_stamp, DISC_SEND);   /* else the helper loads its own discs */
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
    s_resort = 0;
    return exit_hook(f);
}

static const struct { uint16_t pad, pk; } k_keys[] = {
    { PER_DGT_TA, OM_PK_A }, { PER_DGT_TB, OM_PK_B }, { PER_DGT_TC, OM_PK_C }, { PER_DGT_TX, OM_PK_X },
    { PER_DGT_TY, OM_PK_Y }, { PER_DGT_TZ, OM_PK_Z }, { PER_DGT_TR, OM_PK_R }, { PER_DGT_ST, OM_PK_ST },
    { PER_DGT_KU, OM_PK_UP }, { PER_DGT_KD, OM_PK_DOWN }, { PER_DGT_KL, OM_PK_LEFT }, { PER_DGT_KR, OM_PK_RIGHT } };

static uint32_t n_press(uint16_t press, uint16_t rep)
{
    uint16_t pk = 0;
    uint8_t st0 = s_u.sess.st, i;
    uint32_t sfx = 0;
#ifndef OMSAT_FAKECARD
    if (press && !(press & OM_ON_KEY_AUTO)) s_g.touched = 1;   /* a person pressed something: not idle (POLL) */
#endif
    if ((press & OM_ON_KEY_HOST) == OM_ON_KEY_HOST) { sfx = host(om_online_keep.idx); return exit_hook(flags()) | sfx; }
    if (press & OM_ON_KEY_PICK) return exit_hook(flags()) | picked();   /* A on a game in the library's picker */
    if ((press & OM_ON_KEY_AUTO) && (s_u.at_start || om_online_keep.debug || (press & OM_ON_KEY_BACK) == OM_ON_KEY_BACK)
        && s_u.sess.st == OM_SS_OFF) {                     /* at boot: Go online at start (or DEBUG.INI), or back from a
                                                            * room's game */
        if ((press & OM_ON_KEY_BACK) == OM_ON_KEY_BACK) link_back();
        s_u.sc = OM_SC_LIBRARY;
        s_u.sel = 0;
        om_onui_press(&s_u, OM_PK_A);                      /* "Go online?" */
        om_onui_press(&s_u, OM_PK_A);                      /* yes */
        link_pressed(st0);
        return exit_hook(flags());
    }
    if (press & OM_ON_KEY_AUTO) return exit_hook(flags());
    if (press & OM_ON_KEY_ROW) {            /* the library's Online row */
        s_u.sc = OM_SC_LIBRARY;
        s_u.sel = 0;
        pk = OM_PK_A;
    } else
        for (i = 0; i < sizeof k_keys / sizeof k_keys[0]; i++)
            if (press & k_keys[i].pad) pk |= k_keys[i].pk;
    if (press & rep & (PER_DGT_KU | PER_DGT_KD)) pk |= OM_PK_REP;
    if (!(press & OM_ON_KEY_ROW) && s_u.dl == OM_DL_NONE && s_u.sc != OM_SC_NAME && s_u.sc != OM_SC_LIBRARY) {
        uint8_t n = om_ondraw_rows(&s_u, &s_l), p0 = om_ondraw_lobby_players(&s_l), s0 = s_u.sel;
        if (s_u.sc == OM_SC_ROOM) s_u.sel = om_onui_room_nav(&s_u, pk);   /* its seats, places and settings */
        else {
            s_u.sel = om_onui_step(s_u.sel, n, pk);         /* the screen's rows (ondraw.c) */
        }
        if (s_u.sc == OM_SC_LOBBY && (pk & OM_PK_RIGHT) && s_u.sel < p0 && p0 + 1u < n) s_u.sel = p0;   /* players */
        if (s_u.sc == OM_SC_LOBBY && (pk & OM_PK_LEFT) && s_u.sel >= p0) s_u.sel = 0;                   /* rooms */
        if (s_u.sel != s0) sfx = OM_ON_F_MOVE;
        om_ondraw_hl(&s_u, &s_l);                           /* what A, X or R acts on */
    } else if (s_u.sc == OM_SC_NAME && (pk & (OM_PK_UP | OM_PK_DOWN | OM_PK_LEFT | OM_PK_RIGHT)))
        sfx = OM_ON_F_MOVE;
    {   /* Online settings' choices kept in /aether/ONLINE.INI (main loop reads at_start at boot: folders.c) */
        uint8_t at = s_u.at_start, pop = s_u.pop_all, md = s_u.modem, rs = (uint8_t)(s_u.room.priv | s_u.room.dmode << 1);
        om_onui_press(&s_u, pk);
        if (md != s_u.modem) s_slow = 0;                   /* the player's new choice is tried */
        if (at != s_u.at_start || pop != s_u.pop_all || md != s_u.modem) s_prefs = 2;   /* (prefs_due: two tries) */
        if (rs != (uint8_t)(s_u.room.priv | s_u.room.dmode << 1)) sfx = OM_ON_F_MOVE;   /* a room setting's Left / Right */
    }
    game_list();
    link_pressed(st0);
    prefs_due();
    if (pk & OM_PK_B) sfx = OM_ON_F_BACK;
    else if (pk & (OM_PK_A | OM_PK_ST)) sfx = OM_ON_F_OK;
    if (s_u.classic) { s_u.classic = 0; sfx |= OM_ON_F_CLASSIC; }   /* the library's Classic Online folder, once */
    return exit_hook(flags()) | sfx;
}

static void n_draw(const om_style *st, uint16_t vis, uint32_t frame, uint32_t fps)
{
    om_ondraw_fps(fps);
    terms_tick();                                          /* the lines last frame's draw asked for */
    if (s_u.dl == OM_DL_NONE) om_ondraw_hl(&s_u, &s_l);   /* the hint bar's (A Invite ORIN) */
    om_ondraw(&s_u, &s_l, st, vis, frame);
}


static const char *n_badge(void)
{
    if (s_u.sess.st == OM_SS_OFF) return "OFF";
    if (s_u.badge) { strcpy(om_od_num(s_badge, s_u.badge), " INVITE"); return s_badge; }
    if (s_u.sess.st != OM_SS_ONLINE) return "CONNECTING";
    strcpy(s_badge, "ONLINE \xC2\xB7 ");
    om_od_num(s_badge + strlen(s_badge), s_players);
    return s_badge;
}

/* (the menu calls it through launch; the header's prelaunch stays for an older menu's sake: ABI 4 checks it) */
static void n_prelaunch(void)
{   /* the call across the launch (onabi.h om_on_keep): a failed or canceled one reads this overlay again */
    om_online_keep.up = link_prelaunch(&om_online_keep.game);
}

static uint32_t n_launch(uint8_t kind)
{
    if (s_go == 1) { s_go = 2; kind = OM_LK_ROOM; }
    else kind = link_kind(kind, om_online_keep.idx);       /* a switchboard disc from the library: the call kept too */
    if (!om_onui_launch(&s_u, kind)) return flags();       /* the question shows */
    n_prelaunch();                                         /* LOADING, the UART quiet, the call kept */
    exit_hook(0);                                          /* the overlay is the launch's to overwrite now */
    return flags() | OM_ON_F_LAUNCH;
}
static void n_shutdown(void)
{
    char me[OM_NAME_MAX + 1];
    strcpy(me, s_u.me);
    link_shutdown();
    prefs_due();                                           /* hung up: a change still waiting is written first */
    {   /* ... and one the card did not take stays ours, and due */
        uint8_t a = s_u.at_start, p = s_u.pop_all, m = s_u.modem, d = s_ini.dte;
        om_onui_init(&s_u, me);
        prefs_load();
        if (s_prefs) { s_u.at_start = a; s_u.pop_all = p; s_u.modem = m; s_ini.dte = d; }
    }
    exit_hook(0);
}
