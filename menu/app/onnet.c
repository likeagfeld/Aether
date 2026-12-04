/* menu/app/onnet.c -- ONLINE.BIN's entry (onabi.h; online.ld puts .onhdr first): the call table the menu's hook
 * (online.c) uses, over the screens' state machine (menu/src/onui.c). Built only into the overlay (tools/sbuild.py
 * ONLINE_APP), never into the menu. The fake-card build has no modem: its link is a script of events (onlink_fake).
 * The screens are drawn by menu/views/ondraw.c from om_onui and what the link knows of the lobby (om_odlobby).
 * The card's online games: the real build streams /aether/ONLINE.IDX (any number of discs; New room's game is picked
 * in the library, onui's card is that one game); the fake build has five (om_onui_set_card).
 * BSD-3-Clause. */
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include "sgl.h"
#include "onabi.h"
#include "ondraw.h"
#include "folders.h"
#include "onlink_fake.h"
#include "onui.h"
#include "onterms.h"
#include "nlc.h"
#include "vdp2theme.h"
#include "hang.h"
#include "audio.h"
#include "fatal.h"
#include "sd.h"

extern char __on_img_len[], __on_bss_start[], __on_bss_end[];
static int n_init(void);
static uint32_t n_tick(uint32_t frame);
static uint32_t n_press(uint16_t press, uint16_t rep);
static void n_draw(const om_style *s, uint16_t vis, uint32_t frame);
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
{   /* a request waits: not a hang. Never an SD command here (nlc.h: "a pad read that never waits: the 16-byte FIFO
     * overruns in ~5 ms"; hardware 2026-12-03, two hangs on 6c83f56: this refilled the music inside sbc's await, a 2 KB
     * read of ~7 ms, up to a second on a slow card, while the helper's reply came in); the music's ring plays on */
    g_frames = om_v2_vblanks();
    OM_HANG_BEAT();
}
bool before(uint32_t deadline) { return (int32_t)(g_frames - deadline) < 0; }

static om_onui s_u;
static om_odlobby s_l;                      /* the lobby as the link knows it (the screens' lists) */
static char s_badge[16];                    /* "255 INVITE", "ONLINE . 255": 14 B at most */
static uint8_t s_players;                   /* online, from the link (the badge's n) */
static uint8_t s_seen;                      /* invites already announced in the library (its toast) */
static uint8_t s_go;                        /* 1: a LOAD's game is in the library (om_online_keep.idx), the menu
                                             * launches it (OM_ON_F_GO); 2: asked, the launch is the room's */
static uint8_t s_room_ok;                   /* Change game's list is read (OM_ON_F_ROOM, room_list) */

/* /aether/ONLINE.IDX's reader, for both links (the fake card has one too, fakecard.py): a scan opens the file, reads it
 * in order (om_idx_scan) and lets it go */
#include "card.h"
#include "libidx.h"
#include "satiator.h"
#include "art.h"
#include "onart.h"
#include "onglue.h"
#include "onpick.h"
extern om_card g_card;
#define IDX_PATH "/aether/ONLINE.IDX"
static uint32_t s_isize;                    /* the file's size at n_init (0: none) */
static uint16_t s_first = 0xFFFFu;          /* the first disc's library entry (the picker opens there) */
static int s_fd = -1;
static uint32_t s_at;                       /* where s_fd is (om_sd_read_seq) */

static int idx_rd(uint32_t off, void *dst, uint32_t len)
{
    if (s_fd < 0) {
        om_art_invalidate();                /* ART.PAK closed first: the music and this one, never three files open
                                             * (live test 2026-12-03, the card stalled on a path upload while online) */
        if ((s_fd = om_sd_open(IDX_PATH)) < 0) return -1;
        s_at = 0;
    }
    return om_sd_read_seq(s_fd, &s_at, off, dst, len) < 0 ? -1 : 0;
}
static void idx_close(void)
{
    if (s_fd >= 0) s_close(s_fd);
    s_fd = -1;
}
static void idx_size(void)
{   /* the file's size now (R11's rig, 2026-12-03: ONLINE.IDX grew 2 bytes while Online was up and the last title came
     * through as "WINTER HEAT 4": the size was read once, when ONLINE.BIN loaded); ART.PAK closed first (idx_rd) */
    om_art_invalidate();
    if (om_sd_size(IDX_PATH, &s_isize) != 0) s_isize = 0;
}
static int idx_scan(int (*each)(const om_idx_line *l, void *ctx), void *ctx)
{
    int r;
    idx_size();
    r = s_isize ? om_idx_scan(idx_rd, s_isize, 0, 0, each, ctx) : 0;
    idx_close();
    return r;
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
/* the room head's cover (ondraw.c cover, art.c's job): our room's game's library entry, or New room's pick; the Lobby's
 * and Rooms' rows (ondraw.c thumb): the selected room's game's and its neighbours' (onart.c, a game resolved a frame);
 * art reads the card only while no reply is due (om_art_hold) */
static uint16_t s_win_lib = 0xFFFFu, s_cov_lib = 0xFFFFu;
static om_onart s_oa;                       /* the listed rooms' games -> library entries */
static void cover_set(uint8_t hold)
{
    om_art_hold = hold;
    om_onart_cover(&s_oa, &s_u, s_cov_lib, s_win_lib, &om_art_want_lib, om_art_want_near);
}
static void rows_lib(void)
{   /* each listed room's cover (s_l.r[].lib) */
    uint8_t i;
    for (i = 0; i < s_l.nr; i++) s_l.r[i].lib = om_onart_row(&s_oa, i);
}
static int first_one(const om_idx_line *l, void *ctx)
{
    (void)ctx;
    if (s_first == 0xFFFFu) s_first = lib_dir(l->dir);
    return s_first != 0xFFFFu;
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
static const om_odpeer k_peers[] = {   /* the boards' pings (F3.6: RUDGER 24, ORIN 31, MAYU 88, TOMMY 40) */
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
/* the room layouts' worst cases (2026-12-03): a room's people by its host, as the helper's ROOM would list them (its
 * cap is 16 people, ROOM_MEMBERS; om_room_join stops at 12, so these are added as the glue does) */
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
    if (k == OM_LA_LEAVE && !s_fk_inv++) {  /* the first time back in the lobby: RUDGER's invite some 4 s later (F6.1) */
        fk_push(OM_LE_INVITE, 0, "RUDGER");
        s_fk_at = g_frames + 240u;
    }
    if (k == OM_LA_ANSWER && s_u.sc == OM_SC_ROOM) fk_guest("RUDGER", 0);
    if (k == OM_LA_JOIN) fk_guest(om_room_host(&s_u.room), watch);
}
static uint8_t link_prelaunch(uint32_t *game) { *game = 0; return 0; }
static void link_drop(void) { }
static void link_exit(void) { }
static void link_shutdown(void) { om_lfake_init(&s_fk); om_art_want_lib = 0; om_art_want_near[0] = om_art_want_near[1] = 0; }
static void link_back(void) { }
static void terms_tick(void) { if (om_terms_want() >= 0) om_terms_load(0, 0, 0); }   /* no TERMS.TXT here */
/* the fake card's ONLINE.IDX (bf2e68e: Saturn Bomberman, Guardian Heroes): a disc's line by its folder, or a script's
 * title found in its folder's name (the line's title is in capitals: "SATURN BOMBERMAN") */
static const char *s_fk_want;               /* the title looked for (a script game's, "Bomberman"), else a folder */
static uint16_t s_fk_at_lib, s_fk_hit;
static int fk_one(const om_idx_line *l, void *ctx)
{
    om_lib_entry e;
    (void)ctx;
    if (s_fk_want) { if (!strstr(l->dir, s_fk_want)) return 0; s_fk_hit = lib_dir(l->dir); return s_fk_hit != 0xFFFFu; }
    om_libidx_entry(&g_card.lib, s_fk_at_lib, &e);
    if (!strstr(e.path, l->dir)) return 0;
    for (s_fk_hit = 0; s_fk_hit < sizeof k_card / sizeof k_card[0] && !strstr(l->dir, k_card[s_fk_hit].title); s_fk_hit++)
        ;
    return 1;
}
static void games_load(void)
{
    s_first = 0xFFFFu;
    if (om_sd_size(IDX_PATH, &s_isize) != 0) s_isize = 0;
    idx_scan(first_one, 0);
}
static void link_pressed(uint8_t st0);
static uint32_t picked(void)
{   /* the entry A was on, if a disc's folder holds it: the script's game of that name (k_card), its cover */
    s_fk_want = 0;
    s_fk_at_lib = om_online_keep.idx;
    s_fk_hit = 0xFFFFu;
    if (s_fk_at_lib < g_card.lib.count) idx_scan(fk_one, 0);
    if (s_fk_hit >= sizeof k_card / sizeof k_card[0]) return OM_ON_F_BACK;
    s_win_lib = s_fk_at_lib;
    s_u.sel = (uint8_t)s_fk_hit;
    om_onui_press(&s_u, OM_PK_A);
    link_pressed(0);
    return OM_ON_F_OK;
}
static uint16_t fk_lib(uint32_t id, void *ctx)
{   /* a listed room's game (the fake link's ids: its row + 1) to its library entry, by its title */
    (void)ctx;
    s_fk_want = k_rooms[id - 1u].game;
    s_fk_hit = 0xFFFFu;
    idx_scan(fk_one, 0);
    return s_fk_hit;
}
static void fk_cover(void)
{   /* our room's game (the script's title) to its library entry, once when it changes; else a listed room's game */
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
/* the real link (onglue.c) over saturn-io: the XBAND profile, polled (no interrupt: SGL keeps its vectors) */
#include <saturn_io/net.h>
#include "onglue.h"
#include <saturn_io/uart.h>
/* saturn-io's own session steps (src/saturn_io_internal.h, vendored): the dial, stepped once a frame */
void saturn_io_session_begin(uint16_t divisor);
saturn_io_at_state_t saturn_io_session_pump(void);

static om_glue s_g;
static uint8_t s_io;                        /* saturn_io_init done */

/* --- the SMPC: none from here. main.c powers the modem once a boot, before slInitSystem (netlink_on), as R11's
 * switchboard powers it before its pad INTBACK starts; Go online only finds and opens it, and a hang-up is the UART's
 * (+++, ATH0) with the modem left on. Hardware test 1, 2026-12-02: NEOFF / NEON issued here, beside SGL's per-frame
 * INTBACK, timed out on SF four ways ("No modem: O16 ... t 2A s 81 6F"). The SMPC's SF and SR stay on the why line. */
#define SMPC_SR    (*(volatile uint8_t *)0x20100061u)
#define SMPC_SF    (*(volatile uint8_t *)0x20100063u)

/* why the modem step failed, after "No modem:" on the connect screen: a letter (I: init, N: no modem answered, O: open,
 * then its saturn-io status) and the SMPC's SF and SR (hardware test 1, 2026-12-02, read them to find the SF hold) */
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

static int io_init(void);

/* open keeps a modem left powered as it is (net.h). A call the program before left up (a room's game whose disc went
 * back to Aether, a reset while online) is kept: 1, and onglue.c re-attaches to it (R11's integrating-a-menu.md step
 * 3: 1.2 s quiet, eight 0xA5, HELLO); a re-attach nobody answers is hung up there and the helper dialled */
static int io_open(void *ctx)
{   /* the modem main.c powered: found where it answers (no SMPC), opened; 1: a call is up (DCD) */
    uint32_t v0 = om_v2_vblanks();
    int st;
    saturn_io_detect_t d;
    saturn_io_detect_result_t r;
    (void)ctx;
    saturn_io_detect_begin(&d, io_clock(0), 0, 0);         /* polled up to 3 s (SATURN_IO_ABSENT_MS): a modem powered
                                                            * moments ago at boot may still be booting its L39 */
    while ((r = saturn_io_detect_step(&d, io_clock(0))) == SATURN_IO_DETECT_PENDING)
        ;
    if (r != SATURN_IO_DETECT_PRESENT) { why('N', 0, v0); return -1; }
    if ((st = saturn_io_open_at(&d.addr)) != SATURN_IO_OK) { why('O', st, v0); return -1; }
    return saturn_io_modem_dcd() == 1;
}

static int io_init(void)
{
    saturn_io_config_t c = SATURN_IO_DEFAULTS;
    c.dial_number = OM_GLUE_CODE;
    c.profile = SATURN_IO_PROFILE_XBAND;
    c.dial_timeout_secs = OM_GLUE_DIAL_S;
    c.on_frame = on_frame;
    c.advanced.use_irq = false;
    c.advanced.clock_ms = io_clock;
    if (saturn_io_init(&c) != SATURN_IO_OK) return -1;
    s_io = 1;
    return 0;
}

int om_nh_modem(void)
{
    int r;
    om_nh_hangup();
    om_ondraw_why[0] = 0;
    if (io_init() < 0) { why('I', 0, om_v2_vblanks()); return -1; }
    if ((r = io_open(0)) < 0) om_nh_hangup();
    return r;
}

int om_nh_dial_begin(void)
{
    bool at_ok;
    nlc_modem_reset(&at_ok);                /* AT, then ATZ: without it a NetLink connects slower (switchboard) */
    saturn_io_session_begin(0);             /* the XBAND init line, then the dial */
    return 0;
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
    if (!s_io) return;
    s_io = 0;
    saturn_io_disconnect();
    saturn_io_release();
}

/* the card's online games: /aether/ONLINE.IDX (tools/omsat/online_idx.py, Card Manager's OnlineIndex), a line a disc
 * (onglue.h om_idx_scan), streamed: no cap on the discs, their folders or titles. Kept of it only what each use needs:
 * the count and the first disc's library entry (read at n_init, offline), MY_GAMES' cursor (om_idx_at), New room's
 * picked game, the titles of the rooms the lobby lists. The card is read only while no reply is due (om_glue_quiet:
 * offline, or online between POLLs; the UART is polled, a byte arriving during a read would be lost), so the helper's
 * LOAD, a pick and the rooms' titles wait for the next quiet frame */
static uint8_t s_ngames;                    /* its discs (MY_GAMES' count is a byte: 255 at most) */
static om_idx_cur s_mgc;                    /* MY_GAMES' discs by number */
static om_ongame s_win;                     /* New room's game: the one picked (onui's card row 0) */
static uint32_t s_win_id;
static char s_win_t[OM_IDX_TITLE];
static uint16_t s_pickq = 0xFFFFu;          /* a pick waiting for a quiet frame (its library entry) */
#define RT_POOL 192u                        /* the titles, back to back (8 of 23 B on average; one past it shows "") */
static uint32_t s_rt_id[SB_MAX_ROOMS];      /* the listed rooms' games (and ours, and the players'), */
static uint8_t s_rt_at[SB_MAX_ROOMS];       /* each title's place in s_rt_pool (RT_POOL: none, or not on this card) */
static char s_rt_pool[RT_POOL + 1u];
static uint8_t s_nrt, s_rt_miss, s_rt_used;
static int count_one(const om_idx_line *l, void *ctx)
{
    (void)first_one(l, ctx);
    if (s_ngames < 255u) s_ngames++;
    return 0;
}
static const char *my_at(int i, uint32_t *id)
{   /* MY_GAMES' discs by number (link_tick lets the file go); its first, at each HELLO: the file's size now */
    if (!i) { idx_size(); om_idx_cur_init(&s_mgc, idx_rd, s_isize); }
    return om_idx_at(&s_mgc, i, id);
}
static void games_load(void)
{
    om_onui_set_card(0, 0);                 /* New room's game: none until one is picked */
    s_ngames = 0;
    s_first = 0xFFFFu;
    if (om_sd_size(IDX_PATH, &s_isize) != 0) s_isize = 0;
    if (idx_scan(count_one, 0) < 0) s_ngames = 0;
    om_idx_cur_init(&s_mgc, idx_rd, s_isize);
    om_glue_set_my_games(&s_g, s_ngames, my_at);
}
/* the helper's LOAD (onglue.c keeps it in s_g.load): its game's library entry; none: LOADING "not here" */
static int load_one(const om_idx_line *l, void *ctx)
{
    uint16_t i;
    (void)ctx;
    if (l->id != s_g.load.game || (i = lib_dir(l->dir)) == 0xFFFFu) return 0;
    om_online_keep.idx = i;
    s_go = 1;
    return 1;
}
static void load_check(void)
{
    if (s_go || !s_g.load.game || s_u.count) return;     /* the start's countdown first (onglue.c, OM_DL_COUNT) */
    idx_scan(load_one, 0);
    if (s_go) return;
    sbc_loading(s_g.load.game, true);                      /* not on this card: the helper tells the room */
    s_g.load.game = 0;
}
/* New room's game, picked in the library (OM_ON_F_PICK): the entry A was on, if a disc's folder holds it, as onui's
 * card row 0 (its id the row's for CREATE) */
static int pick_one(const om_idx_line *l, void *ctx)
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
static void link_pressed(uint8_t st0);
static uint32_t pick_now(uint16_t at)
{
    s_win_id = 0;
    if (at < g_card.lib.count) idx_scan(pick_one, &at);
    if (!s_win_id || s_u.sc != OM_SC_PICK_GAME) return OM_ON_F_BACK;   /* not an online game: nothing */
    s_win_lib = at;
    om_onui_set_card(&s_win, 1);
    om_glue_set_games(&s_g, &s_win_id, 1);
    s_u.sel = 0;
    om_onui_press(&s_u, OM_PK_A);
    link_pressed(0);
    return OM_ON_F_OK;
}
/* Change game's list (OM_ON_F_ROOM): the link's rows (s_g.gid, row 0 the room's own) as library entries (onpick.c) */
static uint16_t s_rlib[OM_GLUE_GAMES];
static int room_one(const om_idx_line *l, void *ctx)
{
    uint8_t k;
    (void)ctx;
    for (k = 0; k < s_g.ngames; k++)
        if (s_g.gid[k] == l->id && l->id && s_rlib[k] == 0xFFFFu) s_rlib[k] = lib_dir(l->dir);
    return 0;
}
static void room_list(void)
{
    memset(s_rlib, 0xFF, sizeof s_rlib);
    idx_scan(room_one, 0);
    om_onpick_set(s_rlib, s_g.ngames);
    om_online_fill = om_onpick_fill;
    s_room_ok = 1;
}
static uint32_t room_pick(uint16_t at)
{   /* the list's A on a row it takes: that row's place in s_rlib */
    int k = om_onpick_find(at);
    if (k < 0 || s_u.sc != OM_SC_CHANGE_GAME) return OM_ON_F_BACK;
    s_u.sel = (uint8_t)k;
    om_onui_press(&s_u, OM_PK_A);
    link_pressed(0);
    return OM_ON_F_OK;
}
static uint32_t picked(void)
{
    if (s_u.sc == OM_SC_CHANGE_GAME) return room_pick(om_online_keep.idx);
    if (om_glue_quiet(&s_g)) return pick_now(om_online_keep.idx);
    s_pickq = om_online_keep.idx;                          /* a reply is due: at the next quiet frame */
    return OM_ON_F_OK;
}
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
    s_nrt = s_rt_used = 0;
    for (i = 0; i < s_g.rooms.n && i < SB_MAX_ROOMS; i++) rt_add(s_g.rooms.room[i].game);
    rt_add(s_g.rgame);
    for (i = 0; i < SB_MAX_PEERS && (int)i < s_g.state.n; i++) rt_add(s_g.state.peer[i].game);
    idx_scan(title_one, 0);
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
        r->game = title_of(e->game, 1);
        r->n = e->members;
        r->handle = e->handle;
        r->seats = e->seats;
        r->taken = e->taken;
        r->ping = 0xFFFF;                                  /* its host's (host 0: us) */
        for (k = 0; k < SB_MAX_PEERS && e->host; k++)
            if (s_g.state.peer[k].idx == e->host) r->ping = s_g.state.peer[k].ping;
        r->flags = (uint8_t)((e->flags & SB_RF_PLAYING ? OM_ODR_PLAYING : 0) |
                             (e->flags & SB_RF_PRIVATE ? OM_ODR_PRIVATE : 0));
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
        s_l.np++;
    }
    s_l.game = s_g.rhandle ? title_of(s_g.rgame, 0) : 0;   /* a guest's room head and the chip (art audit) */
    if (s_l.game && !*s_l.game) s_l.game = 0;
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
static uint16_t lib_of(uint32_t id, void *ctx)
{
    (void)ctx;
    s_fid = id;
    s_flib = 0xFFFFu;
    idx_scan(find_one, 0);
    return s_flib;
}
static void link_tick(void)
{
    om_glue_step(&s_g, &s_u, g_frames);
    idx_close();                                           /* MY_GAMES' file, if HELLO's step left it open */
    s_players = om_glue_players(&s_g);
    if (s_u.sc != OM_SC_CHANGE_GAME) s_room_ok = 0;
    if (om_glue_quiet(&s_g)) {                             /* the card's reads: between POLLs only */
        if (s_pickq != 0xFFFFu) { uint16_t at = s_pickq; s_pickq = 0xFFFFu; (void)pick_now(at); }
        if (s_u.sc == OM_SC_CHANGE_GAME && !s_room_ok) room_list();
        if (s_rt_miss) titles();
        load_check();
        if (s_g.rgame != s_cov_id) {                       /* one game's library entry a frame (lib_dir) */
            s_cov_id = s_g.rgame;
            s_cov_lib = s_cov_id ? lib_of(s_cov_id, 0) : 0xFFFFu;
        } else
            om_onart_step(&s_oa, lib_of, 0);
    }
    lobby_of();
    s_l.room_ok = s_room_ok;
    rows_lib();
    cover_set((uint8_t)!om_glue_quiet(&s_g));
    om_audio_hold = (uint8_t)om_glue_sd_hold(&s_g);        /* the music's refill waits for the reply (audio.h) */
}
static void link_pressed(uint8_t st0)
{
    (void)st0;
    if (s_u.act.kind != OM_LA_NONE) link_tick();   /* at once: a Disconnect leaves no tick behind it */
}
/* before LAUNCHER.BIN's body is read: LOADING to the helper, then the UART quiet with the call left up (the game's own
 * code redials the helper) */
static uint8_t link_prelaunch(uint32_t *game) { return (uint8_t)om_glue_prelaunch(&s_g, game); }
/* a launch that failed or was canceled left the call up (om_online_keep): it is dropped (the modem off), a known state;
 * going back to the room after a game is the next step's */
static void link_drop(void) { if (io_init() == 0) om_nh_hangup(); }
/* the menu's way out while online (n_exit): the modem off at once (NEOFF in the SMPC's turn), the call drops with it */
static void link_exit(void)
{   /* the menu's way out (a reset): no SMPC command beside SGL's INTBACK; the next boot's NEOFF (main.c) drops the call */
    s_io = 0;
}
static void link_shutdown(void)
{
    if (s_g.st >= OM_GS_NAME) sbc_bye(0);
    om_nh_hangup();
    om_glue_init(&s_g);
    om_glue_set_my_games(&s_g, s_ngames, my_at);
    om_art_want_lib = 0;                                   /* the library's own art again */
    om_art_want_near[0] = om_art_want_near[1] = 0;
    om_art_hold = 0;
    om_audio_hold = 0;
}
static void link_back(void) { om_glue_back(&s_g, &s_u, g_frames); }   /* back from a room's game: on our room, after
                                                                       * B Stay offline's few seconds */
/* the terms' lines (onterms.h): the window the terms list or a help bubble asked for, from /aether/TERMS.TXT, on a
 * quiet frame (between POLLs, or offline); four lines, one read of the small file's start up to them */
static int t_rd(uint32_t off, void *dst, uint32_t len) { return om_sd_read_seq(s_fd, &s_at, off, dst, len) < 0 ? -1 : 0; }
static void terms_tick(void)
{
    uint32_t size = 0;
    int w = om_terms_want();
    if (w < 0 || !om_glue_quiet(&s_g)) return;
    idx_close();
    om_art_invalidate();                                   /* ART.PAK closed first (idx_rd) */
    if (om_sd_size("/aether/TERMS.TXT", &size) != 0 || (s_fd = om_sd_open("/aether/TERMS.TXT")) < 0) size = 0;
    s_at = 0;
    om_terms_load(t_rd, size, (uint8_t)w);
    idx_close();
}
#endif

/* an invite while the library shows: its toast (the Online row's badge says it too) */
static void announce(void)
{
    char t[40];
    if (s_u.badge > s_seen && s_u.sc == OM_SC_LIBRARY && s_u.dl == OM_DL_NONE && s_u.pop_all) {
        s_u.dl = OM_DL_INVITE;                             /* Online settings' "Invites pop up": everywhere */
        s_u.dl_sel = 0;
        s_u.dl_title = "Invite";
        s_u.dl_line = s_u.inv;
    } else if (s_u.badge > s_seen && s_u.sc == OM_SC_LIBRARY && s_u.dl == OM_DL_NONE) {
        strcpy(t, s_u.inv);
        strcat(t, " invites you \xC2\xB7 Aether Online");
        om_folders_status_soft(t);
    }
    s_seen = s_u.badge;
}

static uint8_t s_pick;                      /* the picker's library entry is set (om_online_keep.idx) */
static uint32_t flags(void)
{   /* New room's game is picked in the library (OM_ON_F_PICK): no Online screen over it, the chip on its header */
    int room = s_u.sc == OM_SC_CHANGE_GAME && s_room_ok && s_u.dl == OM_DL_NONE;
    int pick = (s_u.sc == OM_SC_PICK_GAME && s_u.dl == OM_DL_NONE) || room, lib = s_u.sc == OM_SC_LIBRARY || pick;
    if (pick && !room && !s_pick) om_online_keep.idx = s_first;   /* the online folder, at its first game */
    s_pick = (uint8_t)pick;
    return (!lib || s_u.dl != OM_DL_NONE ? OM_ON_F_SCREEN : 0) | (!lib ? OM_ON_F_BODY : 0) |
           (s_u.sc == OM_SC_CONNECT ? OM_ON_F_ISTL : 0) | (pick ? OM_ON_F_PICK : 0) | (room ? OM_ON_F_ROOM : 0) |
           (s_u.sess.st != OM_SS_OFF ? OM_ON_F_ON : 0) | (s_go == 1 ? OM_ON_F_GO : 0) |
           (s_u.sess.st != OM_SS_OFF && lib && s_u.dl == OM_DL_NONE ? OM_ON_F_CHIP : 0);
}

/* plan Task 7: the menu's way out (A+B+C+Start's reset, the error screens' reset: fatal.h's silence hook, main.c's
 * om_audio_handoff) hangs up first while Online is not off: the modem off at once (link_exit), then the music's hand-off.
 * The hook points here only while Online is on, so never into an overlay a launch overwrote (a launch runs offline, or
 * through n_launch, which gives the hook back first) */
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

/* Online settings' choices: "at_start=1\npop_all=0\n" (folders.c reads byte 9 at boot) */
static void prefs_save(void)
{
    om_art_invalidate();                                   /* ART.PAK closed first (idx_rd) */
    char t[24] = "at_start=0\npop_all=0\n";
    t[9] = (char)('0' + s_u.at_start);
    t[19] = (char)('0' + s_u.pop_all);
    om_sd_replace("/aether/ONLINE.INI", t, 21);
}
static void prefs_load(void)
{
    om_art_invalidate();                                   /* ART.PAK closed first (idx_rd) */
    char t[32];
    uint32_t n;
    if (om_sd_read_all("/aether/ONLINE.INI", t, sizeof t, &n) || n < 20) return;
    s_u.at_start = t[9] == '1';
    s_u.pop_all = t[19] == '1';
}

static int n_init(void)
{
    om_onui_init(&s_u, "");                 /* the name: the helper's stored one, or the name step */
    prefs_load();
    if (om_online_keep.up) { om_online_keep.up = 0; link_drop(); }
#ifdef OMSAT_FAKECARD
    om_onui_set_card(k_card, sizeof k_card / sizeof k_card[0]);
#endif
    games_load();                           /* the card's online discs (/aether/ONLINE.IDX) */
    exit_hook(0);                           /* read again (a launch came back): main.c's hook */
    g_frames = om_v2_vblanks();
    return 0;
}

static uint32_t n_tick(uint32_t frame)
{
    (void)frame;
    g_frames = om_v2_vblanks();
    link_tick();
    announce();
    return exit_hook(flags());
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
    (void)rep;
#ifndef OMSAT_FAKECARD
    if (press && !(press & OM_ON_KEY_AUTO)) s_g.touched = 1;   /* a person pressed something: not idle (POLL) */
#endif
    if (press & OM_ON_KEY_PICK) return exit_hook(flags()) | picked();   /* A on a game in the library's picker */
    if ((press & OM_ON_KEY_AUTO) && (s_u.at_start || (press & OM_ON_KEY_BACK) == OM_ON_KEY_BACK) &&
        s_u.sess.st == OM_SS_OFF) {                        /* at boot: Go online at start, or back from a room's game */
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
    if (!(press & OM_ON_KEY_ROW) && s_u.dl == OM_DL_NONE && s_u.sc != OM_SC_NAME && s_u.sc != OM_SC_LIBRARY) {
        uint8_t n = om_ondraw_rows(&s_u, &s_l), p0 = om_ondraw_lobby_players(&s_l), s0 = s_u.sel;
        if (s_u.sc == OM_SC_ROOM) {                         /* the room: its seats two to a row, then the names */
            uint8_t st = s_u.room.g.seats > OM_SEATS_MAX ? OM_SEATS_MAX : s_u.room.g.seats, x = s_u.sel;
            if (x < st) {
                if ((pk & OM_PK_UP) && x >= 2) x = (uint8_t)(x - 2);
                if ((pk & OM_PK_DOWN)) x = x + 2u < st ? (uint8_t)(x + 2) : n > st ? st : x;
                if ((pk & OM_PK_LEFT) && (x & 1u)) x--;
                if ((pk & OM_PK_RIGHT) && !(x & 1u) && x + 1u < st) x++;
            } else {
                if (pk & (OM_PK_UP | OM_PK_LEFT)) x = x > st ? (uint8_t)(x - 1) : st ? (uint8_t)(st - 1) : x;
                if ((pk & (OM_PK_DOWN | OM_PK_RIGHT)) && x + 1u < n) x++;
            }
            s_u.sel = x;
        } else {
            if ((pk & OM_PK_UP) && s_u.sel) s_u.sel--;      /* the screen's rows (ondraw.c) */
            if ((pk & OM_PK_DOWN) && s_u.sel + 1u < n) s_u.sel++;
        }
        if (s_u.sc == OM_SC_LOBBY && (pk & OM_PK_RIGHT) && s_u.sel < p0 && p0 + 1u < n) s_u.sel = p0;   /* players */
        if (s_u.sc == OM_SC_LOBBY && (pk & OM_PK_LEFT) && s_u.sel >= p0) s_u.sel = 0;                   /* rooms */
        if (s_u.sc == OM_SC_PICK_GAME && (pk & OM_PK_LEFT) && s_u.sel) s_u.sel--;                       /* tiles */
        if (s_u.sc == OM_SC_PICK_GAME && (pk & OM_PK_RIGHT) && s_u.sel + 1u < n) s_u.sel++;
        if (s_u.sel != s0) sfx = OM_ON_F_MOVE;
        om_ondraw_hl(&s_u, &s_l);                           /* what A, X or R acts on */
    } else if (s_u.sc == OM_SC_NAME && (pk & (OM_PK_UP | OM_PK_DOWN | OM_PK_LEFT | OM_PK_RIGHT)))
        sfx = OM_ON_F_MOVE;
    {   /* Online settings' choices kept in /aether/ONLINE.INI (main loop reads at_start at boot: folders.c) */
        uint8_t at = s_u.at_start, pop = s_u.pop_all;
        om_onui_press(&s_u, pk);
        if (at != s_u.at_start || pop != s_u.pop_all) prefs_save();
    }
    link_pressed(st0);
    if (pk & OM_PK_B) sfx = OM_ON_F_BACK;
    else if (pk & (OM_PK_A | OM_PK_ST)) sfx = OM_ON_F_OK;
    if (s_u.xband) { s_u.xband = 0; sfx |= OM_ON_F_XBAND; }   /* the library's XBAND & NetLink folder, once */
    return exit_hook(flags()) | sfx;
}

static void n_draw(const om_style *st, uint16_t vis, uint32_t frame)
{
    terms_tick();                                          /* the lines last frame's draw asked for */
    if (s_u.dl == OM_DL_NONE) om_ondraw_hl(&s_u, &s_l);   /* the hint bar's (A Invite ORIN) */
    om_ondraw(&s_u, &s_l, st, vis, frame);
}

static char *put_u(char *o, uint32_t v)
{
    char t[10];
    int n = 0;
    do { t[n++] = (char)('0' + v % 10u); v /= 10u; } while (v);
    while (n) *o++ = t[--n];
    *o = 0;
    return o;
}

static const char *n_badge(void)
{
    if (s_u.sess.st == OM_SS_OFF) return "OFF";
    if (s_u.badge) { strcpy(put_u(s_badge, s_u.badge), " INVITE"); return s_badge; }
    if (s_u.sess.st != OM_SS_ONLINE) return "CONNECTING";
    strcpy(s_badge, "ONLINE \xC2\xB7 ");
    put_u(s_badge + strlen(s_badge), s_players);
    return s_badge;
}

/* (the menu calls it through launch; the header's prelaunch stays for an older menu's sake: ABI 4 checks it) */
static void n_prelaunch(void)
{   /* the call across the launch (onabi.h om_on_keep): a failed or canceled one reads this overlay again */
    om_online_keep.up = link_prelaunch(&om_online_keep.game);
}

static uint32_t n_launch(uint8_t kind)
{   /* online, a normal or classic game asks "Disconnect to play this?" first (onsess.h); its A hangs up (onglue.c);
     * the room's game (OM_ON_F_GO, the helper's LOAD) is the room's launch: no question, the call kept */
    if (s_go == 1) { s_go = 2; kind = OM_LK_ROOM; }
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
    om_onui_init(&s_u, me);
    prefs_load();
    exit_hook(0);
}
