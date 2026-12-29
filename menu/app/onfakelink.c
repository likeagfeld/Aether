/* menu/app/onfakelink.c -- the fake card build's link (sbuild.py --app-fake): a script of events, a lobby and rooms
 * made up. BSD-3-Clause. */
#ifdef OMSAT_FAKECARD
#include "onparts.h"
#include <string.h>
#include "art.h"
#include "nlc.h"
#include "onabi.h"
#include "onart.h"
#include "ondraw.h"
#include "onlink_fake.h"
#include "onterms.h"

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
void link_tick(void)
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
    if (e.kind == OM_LE_STEP_OK && e.step >= OM_STEP_LOBBY) { g_n_online = 23; fake_lobby(); }
    s_fake_next = g_frames + FAKE_GAP;
}
void link_pressed(uint8_t st0)
{
    uint8_t k = g_on_ui.act.kind, watch = (uint8_t)g_on_ui.act.b;
    (void)st0;
    memset(&g_on_ui.act, 0, sizeof g_on_ui.act);
    if (k == OM_LA_CONNECT) fake_connect();
    if (k == OM_LA_DISCONNECT) { om_lfake_init(&s_fake); g_n_online = 0; memset(&g_on_lobby, 0, sizeof g_on_lobby); }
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
uint8_t link_prelaunch(uint32_t *game) { *game = 0; return 0; }
uint8_t link_kind(uint8_t kind, uint16_t at) { (void)at; return kind; }
void link_pad(void) { }
void game_list(void) { }
void link_exit(void) { }
void link_shutdown(void) { om_lfake_init(&s_fake); om_art_want_lib = 0;
                                  om_art_want_near[0] = om_art_want_near[1] = 0; }
void link_back(void) { }
int sd_free(void) { return 1; }
void terms_tick(void) { if (om_terms_want() >= 0) om_terms_load(0, 0, 0); }   /* no TERMS.TXT here */
static const char *s_wanted_title;               /* the title looked for (a script game's, "Bomberman") */
static uint16_t s_found_lib;
static int fake_find_one(const om_idx_line *l, void *ctx)
{
    (void)ctx;
    if (!strstr(l->dir, s_wanted_title)) return 0;
    s_found_lib = lib_dir(l->dir);
    return s_found_lib != 0xFFFFu;
}
void link_init(void)
{
    om_onui_set_card(k_fake_card, sizeof k_fake_card / sizeof k_fake_card[0]);
    idx_size_read();
}

void link_touched(void) { }
uint32_t picked(void) { return OM_ON_F_BACK; }   /* no Change game list on the fake link */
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
uint32_t host(uint16_t at) { host_now(at); link_pressed(0); return OM_ON_F_OK; }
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
    om_onart_rows(&g_covers, ids, g_on_lobby.nr);
    if (t != seen) {
        seen = t;
        g_cover_lib = s_found_lib = 0xFFFFu;
        if ((s_wanted_title = t) != 0) { idx_scan(fake_find_one, 0); g_cover_lib = s_found_lib; }
    } else
        om_onart_step(&g_covers, fake_lib_of, 0);
    rows_covers();
    cover_set(0);
}
#endif
