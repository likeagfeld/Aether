/* menu/app/onfakelink.c -- the fake card build's link (sbuild.py --app-fake): a script of events, a lobby and rooms
 * made up. BSD-3-Clause. */
#ifdef OMSAT_FAKECARD
#include "onparts.h"
#include <string.h>
#include "art.h"
#include "onabi.h"
#include "onlink_fake.h"
#include "onterms.h"

#define COUNT(a) (sizeof (a) / sizeof (a)[0])
#define FAKE_GAP 150u                                   /* frames between two events */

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
static const struct { const char *name; uint16_t ms; } k_fake_ping[] = {
    { "RUDGER", 24 }, { "ORIN", 31 }, { "MAYU", 88 }, { "TOMMY", 40 }, { "DAN", 52 }, { "NINA", 70 } };
static const struct {
    const char *host, *game;
    om_game_rules rules;
    const char *seat[10], *line[6], *watch[6];          /* "" in the wait line: us */
} k_fake_room[] = {
    { "RUDGER", "Bomberman", { 10, 2, 1 },
      { "RUDGER", "KAZ", "ANNA", "PETE", "YUKI", "SAM", "LEO", "DAN", "IVY", "OTTO" },
      { "MAYU", "", "BRUNO" }, { "TOMMY", "NINA", "KEIRA" } },
    { "ORIN", "Keriotosse", { 4, 2, 1 }, { "ORIN", "KAZ", "ANNA", "LEO" },
      { "MAYU", "", "SAM", "YUKI", "PETE", "DAN" }, { "TOMMY", "NINA", "KEIRA", "BRUNO", "IVY", "OTTO" } },
    { "LEO", "Sega Rally Plus", { 2, 2, 1 }, { "LEO", "KAZ" }, { "" }, { "NINA" } },
    { "", "Guardian Heroes", { 6, 2, 1 }, { "", "MAYU", "ORIN", "TOMMY" }, { 0 }, { "NINA" } } };
static const char *const k_guest[] = { "RUDGER", "ORIN", "MAYU", "TOMMY", "DAN", "KAZ" };   /* the 5th watches, the 6th
                                                                                             * is invited */

static om_lfake s_script;
static uint32_t s_next;                                 /* the frame of the next event */
static uint8_t s_guests;                                /* of k_guest in our room */
static uint8_t s_calls, s_invited;

/* --- the script --- */
static void script_push(uint8_t kind, uint8_t step, const char *who)
{
    om_lev e;
    memset(&e, 0, sizeof e);
    e.kind = kind;
    e.step = step;
    strcpy(e.who, who);
    strcpy(e.room, who);
    om_lfake_push(&s_script, &e);
}

static void script_connect(void)
{   /* the first call is not answered, the next one gets through */
    om_lfake_init(&s_script);
    script_push(OM_LE_STEP_OK, OM_STEP_MODEM, "");
    script_push(s_calls++ ? OM_LE_STEP_OK : OM_LE_STEP_FAIL, OM_STEP_PC, "");
    script_push(OM_LE_STEP_OK, OM_STEP_LOBBY, "");
    s_next = g_frames + FAKE_GAP;
}

static void lobby_made_up(void)
{
    memcpy(g_on_lobby.r, k_fake_rooms, sizeof k_fake_rooms);
    memcpy(g_on_lobby.p, k_fake_peers, sizeof k_fake_peers);
    g_on_lobby.nr = COUNT(k_fake_rooms);
    g_on_lobby.np = COUNT(k_fake_peers);
    g_on_lobby.online = 23;
}

/* --- a room --- */
static void pings_made_up(void)
{
    uint8_t i, k;
    for (i = 0; i < g_on_ui.room.n; i++)
        for (k = 0; k < COUNT(k_fake_ping); k++)
            if (!strcmp(g_on_ui.room.m[i].name, k_fake_ping[k].name)) g_on_ui.room.m[i].ping = k_fake_ping[k].ms;
}

static void member_add(const char *name, uint8_t seat, int waits)
{   /* seat 0: none */
    om_member *m = &g_on_ui.room.m[g_on_ui.room.n++];
    memset(m, 0, sizeof *m);
    strcpy(m->name, *name ? name : g_on_ui.me);
    m->role = seat ? OM_RM_PLAYER : OM_RM_WATCHER;
    m->seats = seat ? (uint16_t)(1u << (seat - 1u)) : 0;
    m->st = seat && (seat & 1u) ? OM_ST_READY : OM_ST_NOT_READY;
    if (waits) m->queue = ++g_on_ui.room.qseq;
}

static void room_join(const char *host_name)
{   /* as a guest: its host's room above, else the last one with that host in it */
    char host[OM_NAME_MAX + 1];
    uint8_t c = 0, i;
    strcpy(host, host_name);                            /* it is in the room that is made anew */
    while (c < COUNT(k_fake_room) - 1u && strcmp(k_fake_room[c].host, host)) c++;
    om_room_init(&g_on_ui.room, host, &k_fake_room[c].rules, 0);
    g_on_ui.room.n = 0;
    for (i = 0; i < 10 && k_fake_room[c].seat[i]; i++)
        member_add(*k_fake_room[c].seat[i] ? k_fake_room[c].seat[i] : host, (uint8_t)(i + 1u), 0);
    g_on_ui.room.host = 0;
    for (i = 0; i < 6 && k_fake_room[c].line[i]; i++) member_add(k_fake_room[c].line[i], 0, 1);
    for (i = 0; i < 6 && k_fake_room[c].watch[i]; i++) member_add(k_fake_room[c].watch[i], 0, 0);
    pings_made_up();
    g_on_lobby.game = k_fake_room[c].game;
}

static void guest_enters(void)
{   /* our own room's */
    const char *name = k_guest[s_guests++];
    if (s_guests == COUNT(k_guest)) om_room_invite(&g_on_ui.room, g_on_ui.me, name);
    else {
        om_room_join(&g_on_ui.room, name, s_guests == 5);
        om_room_set_ready(&g_on_ui.room, name, 1);
        pings_made_up();
    }
    s_next = g_frames + 60u;
}

/* --- the covers: a title's library entry, found by its name in the disc's folder --- */
static const char *s_title;
static uint16_t s_title_lib;

static int title_one(const om_idx_line *l, void *ctx)
{
    (void)ctx;
    if (!strstr(l->dir, s_title)) return 0;
    s_title_lib = lib_dir(l->dir);
    return s_title_lib != NO_ENTRY;
}

static uint16_t lib_of_title(const char *title)
{
    s_title = title;
    s_title_lib = NO_ENTRY;
    if (title) idx_scan(title_one, 0);
    return s_title_lib;
}

static uint16_t lib_of_row(uint32_t id, void *ctx)
{   /* a listed room's game: its id is its row + 1 */
    (void)ctx;
    return lib_of_title(k_fake_rooms[id - 1u].game);
}

static void covers_step(void)
{
    static const char *s_shown;
    const char *title = g_on_lobby.game;
    uint32_t ids[OM_OD_ROOMS];
    uint8_t i;
    if (g_on_ui.is_host) title = g_on_ui.game < COUNT(k_fake_card) ? k_fake_card[g_on_ui.game].title : 0;
    for (i = 0; i < g_on_lobby.nr; i++) ids[i] = i + 1u;
    om_onart_rows(&g_covers, ids, g_on_lobby.nr);
    if (title != s_shown) {
        s_shown = title;
        g_cover_lib = lib_of_title(title);
    } else
        om_onart_step(&g_covers, lib_of_row, 0);
    rows_covers();
    cover_set(0);
}

/* --- the link (onparts.h) --- */
void link_init(void)
{
    om_onui_set_card(k_fake_card, COUNT(k_fake_card));
    idx_size_read();
}

void link_tick(void)
{
    om_lev e;
    covers_step();
    if (g_on_ui.sc == OM_SC_ROOM && g_on_ui.is_host && s_guests < COUNT(k_guest) && !before(s_next)) guest_enters();
    if (!s_script.n || before(s_next) || !om_lfake_pop(&s_script, &e)) return;
    om_onui_event(&g_on_ui, &e);
    if (e.kind == OM_LE_STEP_OK && e.step >= OM_STEP_LOBBY) {
        g_n_online = 23;
        lobby_made_up();
    }
    s_next = g_frames + FAKE_GAP;
}

void link_pressed(void)
{
    uint8_t act = g_on_ui.act.kind;
    memset(&g_on_ui.act, 0, sizeof g_on_ui.act);
    switch (act) {
    case OM_LA_CONNECT: script_connect(); break;
    case OM_LA_DISCONNECT:
        om_lfake_init(&s_script);
        g_n_online = 0;
        memset(&g_on_lobby, 0, sizeof g_on_lobby);
        break;
    case OM_LA_NAME:
        script_push(OM_LE_STEP_OK, OM_STEP_NAME, "");
        s_next = g_frames + 10u;
        break;
    case OM_LA_CREATE:
        s_guests = 0;
        s_next = g_frames + FAKE_GAP;
        g_on_lobby.game = 0;
        break;
    case OM_LA_LEAVE:                                   /* the first time an invite comes a while after */
        g_on_lobby.game = 0;
        if (s_invited++) break;
        script_push(OM_LE_INVITE, 0, "RUDGER");
        s_next = g_frames + 240u;
        break;
    case OM_LA_ANSWER: if (g_on_ui.sc == OM_SC_ROOM) room_join("RUDGER"); break;
    case OM_LA_JOIN:   room_join(om_room_host(&g_on_ui.room)); break;
    default:           break;
    }
}

uint32_t host(uint16_t at)
{   /* the script's game named in the entry's path, else the Online row's way */
    const char *image = at < g_card.lib.count ? lib_path(at) : "";
    uint8_t k = 0;
    while (k < COUNT(k_fake_card) && !strstr(image, k_fake_card[k].title)) k++;
    if (k < COUNT(k_fake_card)) om_onui_host(&g_on_ui, k);
    else {
        g_on_ui.sc = OM_SC_LIBRARY;
        g_on_ui.sel = 0;
        om_onui_press(&g_on_ui, OM_PK_A);
    }
    link_pressed();
    return OM_ON_F_OK;
}

void link_shutdown(void)
{
    om_lfake_init(&s_script);
    om_art_want_lib = 0;
    om_art_want_near[0] = om_art_want_near[1] = 0;
}

int sd_free(void) { return 1; }
void terms_tick(void) { if (om_terms_want() >= 0) om_terms_load(0, 0, 0); }        /* no TERMS.TXT here */
uint8_t link_kind(uint8_t kind, uint16_t at) { (void)at; return kind; }
uint8_t link_prelaunch(uint32_t *game) { *game = 0; return 0; }
uint32_t picked(void) { return OM_ON_F_BACK; }
void game_list(void) { }
void link_touched(void) { }
void link_pad(void) { }
int link_coming_back(const char **wait) { *wait = ""; return 0; }
void link_back(void) { }
void link_exit(void) { }
#endif
