/* The lobby disc's screens on the host: panel.c (SB_LOBBY_DISC) on panel/tests/fake_sbc.c, drawn by aether/screen.c into
 * the saturn-vdp1 host model. Every page twice, with everyday names and with the widest ones; lint.h reads each. With a
 * folder as its argument it writes them there as PPMs (shot.sh). */

#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include <saturn_vdp1/host.h>

#include "vdptime.h"

#define SCREEN_HOST 1
static saturn_vdp1_host_t g_v1;
static uint16_t g_v2[0x80000 / 2], g_cram[0x800], g_regs[0x200], g_scratch, g_tvstat;

static volatile uint16_t* hreg(uint32_t a)
{
    if (a == 0x25F80004u) { g_tvstat = vt_tvstat(); return &g_tvstat; }
    if (a >= 0x25F80000u && a < 0x25F80200u) return &g_regs[(a - 0x25F80000u) / 2];
    return &g_scratch;
}
#define R16(a)        (*hreg(a))
#define VDP1_VRAM     ((uintptr_t)g_v1.vram)
#define VDP1_EDSR     vt_edsr()
#define VDP2_VRAM     ((uintptr_t)g_v2)
#define VDP2_CRAM     ((uintptr_t)g_cram)
#define VDP2_REG(off) g_regs[(off) / 2]
#define VDP1_PAL()    saturn_vdp1_host_install(&g_v1)
#include "../../aether/screen.c"
#define FIRST LIST_SLOT(s_list)                      /* the page's first command */

#include "fake_sbc.h"
#include "lint.h"

#define BM 0xBEA659FFu
#define DH 0xA007FED9u
#define GH 0x37B3D52Cu
#define WH 0x3FF25F22u
#define LT 0x4C4E4B54u

static const char* g_dir;
static int g_wide, checks, fails, g_screens;
static uint32_t g_most_cmds, g_most_luts;
static const char* g_scene = "";

#define CHECK(c, ...) do { checks++; if (!(c)) { fails++; printf("FAIL %s:%d %s: ", __FILE__, __LINE__, g_scene); \
                           printf(__VA_ARGS__); printf("\n"); } } while (0)

static panel_host_t host;
static panel_t P;

static const char* N(const char* name) { return g_wide ? "WWWWWWWWWWWW" : name; }
/* a title of 24 W's keeps its capitals: the digit */
static const char* T(const char* title) { return g_wide ? "WWWWWWWWWWW3WWWWWWWWWWWW" : title; }

static void save(const char* name)
{
    static uint16_t fb[320 * 224];
    static saturn_vdp1_host_t flat;
    char path[600];
    snprintf(path, sizeof(path), "%s/%s%s.ppm", g_dir, name, g_wide ? "-wide" : "");
    FILE* f = fopen(path, "wb");
    if (!f) { perror(path); fails++; return; }
    CHECK(vt_list(g_v1.vram, &flat, 0), "%s: the list does not end", name);
    saturn_vdp1_host_render(&flat, fb, 320, 224);
    CHECK(!flat.unsupported, "%s: %u commands not drawn", name, (unsigned)flat.unsupported);
    fprintf(f, "P6\n320 224\n255\n");
    for (int i = 0; i < 320 * 224; i++) {
        uint16_t c = fb[i];
        if (!c) c = g_v2[(BACK_TAB + 2u * (uint32_t)(i / 320)) / 2];
        else if (!(c & 0x8000u)) c = g_cram[c & 0x7FFu];
        uint8_t rgb[3] = { (uint8_t)((c & 31) << 3), (uint8_t)(((c >> 5) & 31) << 3), (uint8_t)(((c >> 10) & 31) << 3) };
        fwrite(rgb, 1, 3, f);
    }
    fclose(f);
}

static void (*g_on_shot)(const char* name);
static void shot(const char* name)
{
    if (g_on_shot) g_on_shot(name);
    char scene[64];
    snprintf(scene, sizeof(scene), "%s%s", name, g_wide ? " (wide)" : "");
    s_ntext = s_nrows = 0;
    s_slot = 0;
    panel_draw(&P, &screen_ops);
    CHECK(s_slot > FIRST, "%s: nothing drawn", scene);
    checks++;
    if (lint(scene)) fails++;
    CHECK(!s_ntext && !s_nrows, "%s: drawn as the old list window", scene);
    g_screens++;
    if (s_slot - FIRST > g_most_cmds) g_most_cmds = s_slot - FIRST;
    if (s_luts > g_most_luts) g_most_luts = s_luts;
    if (g_dir) save(name);
}

static int poll(void) { return panel_poll(&P); }
static int press(unsigned b) { fake.log[0] = '\0'; int ev = panel_input(&P, b); (void)poll(); return ev; }
static int sent(const char* call) { return strstr(fake.log, call) != 0; }

/* the cursor to the row that starts with text, as a player moves it */
static void to(const char* text)
{
    for (int i = 0; i < PANEL_MAX_ROWS; i++) {
        const char* t = P.row[P.sel].text;
        while (*t == ' ') t++;
        if (!strncmp(t, text, strlen(text))) return;
        (void)panel_input(&P, PANEL_DOWN);
    }
    CHECK(0, "no row '%s'", text);
}

/* the page's words, as drawn */
static int page_says(const char* s)
{
    for (int i = 0; i < s_lp.n; i++)
        if (!strcmp(s_lp.row[i].a, s) || !strcmp(s_lp.row[i].b, s) || !strcmp(s_lp.row[i].val, s) || !strcmp(s_lp.row[i].tag, s)) return 1;
    for (int i = 0; i < s_lp.n_opt; i++) if (!strcmp(s_lp.opt[i], s)) return 1;
    for (int i = 0; i < s_lp.n_line; i++) if (!strcmp(s_lp.line[i], s)) return 1;
    return !strcmp(s_lp.title, s);
}
/* text in face f was cut on the screen just drawn: an ellipsis of it is there */
static int cut(int f)
{
    uint16_t at = (uint16_t)((s_tex_face[f] + 8u * s_goff[f][glyph(0x80)]) >> 3);
    for (uint32_t i = FIRST; i < s_slot; i++) {
        const uint16_t* d = &g_v1.vram[i * (SATURN_VDP1_HW_CMD_BYTES / 2u)];
        if (d[0] == SATURN_VDP1_HW_CMD_SPRITE && d[4] == at) return 1;
    }
    return 0;
}
/* The seats' panel, from the list just drawn: names cut, glyphs, bars, and numbers in this ink. */
typedef struct { int cut, glyphs, bars, inked; } seats_t;
static seats_t seats_drawn(uint32_t ink)
{
    seats_t n = { 0, 0, 0, 0 };
    uint16_t at = (uint16_t)((s_tex_face[F_SMALL] + 8u * s_goff[F_SMALL][glyph(0x80)]) >> 3);
    for (uint32_t i = FIRST; i < s_slot; i++) {
        const uint16_t* d = &g_v1.vram[i * (SATURN_VDP1_HW_CMD_BYTES / 2u)];
        if ((int16_t)d[6] > 196 || (int16_t)d[7] < 112 || (int16_t)d[7] > 196) continue;
        if (d[0] == SATURN_VDP1_HW_CMD_POLYGON) { n.bars += d[10] - d[6] == 1 && d[11] - d[7] < 8; continue; }
        n.glyphs++;
        n.cut += d[4] == at;
        n.inked += g_v1.vram[d[3] * 4u + 15u] == c555(ink);
    }
    return n;
}
static int hint(const panel_hint_t* h, int n, int key, const char* label)
{
    for (int i = 0; i < n; i++) if (h[i].key == key && !strcmp(h[i].label, label)) return 1;
    return 0;
}

static void online(void)
{
    panel_init(&P, &host);
    panel_set_online(&P, 1, 0, N("MIKA"));
    (void)poll();
}

static void world(const char* scene)
{
    g_scene = scene;
    memset(&host, 0, sizeof(host));
    host.no_games = " None in the online folder";
    host.footer = "v261223";
    host.can_rename = 2;
    host.exit_row = "Back to the Satiator menu";
    host.nice = screen_title;
    fake_reset();
    fake_rooms_on();
    fake.st.lobby = SB_LB_IN;
    fake_game(BM, SB_GAME_HERE | SB_GAME_PLAYABLE, T("SATURN BOMBERMAN"));
    fake_game(DH, SB_GAME_HERE | SB_GAME_PLAYABLE, T("DIE HARD ARCADE"));
    fake_game(GH, SB_GAME_HERE | SB_GAME_PLAYABLE, T("GUARDIAN HEROES"));
    fake_game(WH, SB_GAME_HERE | SB_GAME_PLAYABLE, T("WINTER HEAT"));
    fake_game(LT, SB_GAME_HERE | SB_GAME_PLAYABLE, "LINK TEST");
}

static void people(void)
{
    fake_peer(1, N("ANNA"), SB_W_MENU, 0)->ping = 31;
    fake_peer(2, N("KAZ"), SB_W_MENU, 0)->ping = 140;
    fake_peer(3, N("YUKI"), SB_W_MENU, BM)->ping = 52;
    fake_peer(4, N("PETE"), SB_W_WITH_OTHER, DH)->ping = 48;
    fake_peer(5, N("MAYU"), SB_W_IDLE, 0)->ping = 9999;
    fake_peer(6, N("OTTO"), SB_W_MENU, 0)->ping = 60;
    fake_peer(7, N("IVY"), SB_W_MENU, 0)->ping = 75;
}

static void some_rooms(void)
{
    sb_room_entry_t* e = fake_room(1, 0, BM, 12, N("ANNA"), 1);     /* every room says 12: ROOM_SEATS_MAX */
    e->taken = e->n_idx = 2; e->idx[0] = 1; e->idx[1] = 3;
    e = fake_room(2, SB_RF_PLAYING, DH, 2, N("PETE"), 4);
    e->taken = 2; e->n_idx = 1; e->idx[0] = 4;
    e = fake_room(3, SB_RF_PRIVATE, GH, 6, N("KAZ"), 2);
    e->taken = e->n_idx = 1; e->idx[0] = 2;
    fake_rooms_changed();
}

/* our room: seats of the game, two in the line, one watching, one invited */
static void room(int hosting, uint32_t game, int seats, int players)
{
    static const char* const who[12] = { "ANNA", "KAZ", "YUKI", "PETE", "MAYU", "OTTO", "IVY", "SAM", "LEO", "DAN", "ZOE", "JOE" };
    fake_room(1, SB_RF_MINE | (hosting ? SB_RF_HOST : 0), game, (uint8_t)seats, N(hosting ? "MIKA" : "ANNA"), hosting ? 0 : 1);
    for (int i = 0; i < players; i++) {
        uint8_t idx = (uint8_t)(hosting ? i : i == 1 ? 0 : i == 0 ? 1 : i);
        const char* name = idx ? who[idx - 1] : "MIKA";
        if (idx > 7) fake_peer(idx, N(name), SB_W_MENU, 0);
        fake_member(idx, (uint8_t)i, i ? 0 : SB_M_HOST, N(name))->ping = idx ? (uint16_t)(20 * idx + 11) : SB_PING_NONE;
    }
    fake.room.used = game ? (uint8_t)seats : 12;
    fake.room.dmode = SB_DM_ADAPTIVE;
    fake.room.n_ready = (uint8_t)fake.room.n;
}

static void extras(void)
{
    sb_member_t* m = fake_member(5, SB_SEAT_NONE, 0, N("MAYU"));
    m->line = 1; m->ping = 88;
    m = fake_member(6, SB_SEAT_NONE, 0, N("OTTO"));
    m->line = 2; m->ping = 120;
    fake.room.row[3].ping = 171;
    fake_member(7, SB_SEAT_NONE, 0, N("IVY"))->ping = 234;
    fake_member(2, SB_SEAT_INVITED, 0, N("KAZ"));
}

static void news(const char* s)
{
    fake.room.news_seq++;
    snprintf(fake.room.news, sizeof(fake.room.news), "%s", s);
    fake_rooms_changed();
}

/* ---- the scenes ---- */

static void offline_scenes(void)
{
    static const char* const step[3] = { "Looking for the modem\x80", "Calling your DreamPi or PC\x80", "Joining the lobby\x80" };
    static const char* const file[3] = { "01-looking-for-the-modem", "02-calling", "03-joining" };
    world("connecting");
    for (int i = 0; i < 3; i++) {
        panel_init(&P, &host);
        panel_busy(&P, step[i]);
        shot(file[i]);
    }
    world("no helper");
    host.exit_row = 0;
    panel_init(&P, &host);
    panel_set_online(&P, 0, "Your DreamPi or PC didn't answer", 0);
    shot("04-no-helper-no-satiator");
    CHECK(page_says("Your DreamPi or PC didn't answer") && page_says("Call the helper again"), "the status and the way on");
    CHECK(!page_says("Back to the Satiator menu") && s_lp.chip == LP_OFFLINE, "no Satiator: no row");
    CHECK(panel_input(&P, PANEL_A) == PANEL_EV_CALL, "A calls again");
    host.exit_row = "Back to the Satiator menu";
    panel_set_online(&P, 0, "The call to the helper ended", 0);
    shot("05-call-ended-satiator");
    CHECK(page_says("Back to the Satiator menu"), "a Satiator: the row");
    to("Back to");
    CHECK(panel_input(&P, PANEL_A) == PANEL_EV_EXIT, "and it leaves");
    sbc_helper_caps |= SB_CAP_LAUNCH;
    panel_set_online(&P, 0, "Couldn't join the lobby", 0);
    shot("06-could-not-join");
    CHECK(!page_says("Back to the Satiator menu"), "a helper that loads discs: no row");
    world("messages");
    online();
    panel_message(&P, "Online", "The disc did not load. Put it in.");
    shot("07-disc-did-not-load");
    panel_message(&P, "Online", "The game is starting. Cancel the start first.");
    shot("08-message");
    world("offline");
    fake.st.lobby = SB_LB_OFFLINE;
    online();
    shot("09-offline");
    CHECK(page_says("Offline. Go online to play") && page_says("Go online"), "offline: the way back on");
    CHECK(press(PANEL_A) == PANEL_EV_POLL && sent("online 1"), "A goes online: %s", fake.log);
}

static void lobby_scenes(void)
{
    world("empty lobby");
    fake.st.lobby = SB_LB_LOOKING;
    online();
    shot("10-lobby-empty");
    CHECK(press(PANEL_A) == PANEL_EV_POLL && sent("do 1 0 0;") && !sent("do 6"), "New room sets no game: %s", fake.log);

    world("lobby");
    people();
    some_rooms();
    online();
    shot("11-lobby-rooms");
    CHECK(s_ll.nr == 3, "every game's rooms: %d", s_ll.nr);
    if (!g_wide) CHECK(!strcmp(s_ll.disc.game[1], "Die Hard Arcade") && !strcmp(s_ll.disc.game[2], "Guardian Heroes"),
                       "each its own game: '%s' '%s'", s_ll.disc.game[1], s_ll.disc.game[2]);
    press(PANEL_DOWN);
    shot("12-lobby-room");
    press(PANEL_A);
    shot("13-join");
    CHECK(s_ll.dl && s_ll.n_opt == 3 && !strcmp(s_ll.disc.sub[0], "Takes a seat if one is open"), "'%s'", s_ll.disc.sub[0]);
    CHECK(strstr(s_ll.disc.host, "'s room \x7F 2 in room") && !strstr(s_ll.disc.host, "12") && !strstr(s_ll.disc.host, "/"),
          "no number of seats, the disc is not told it: '%s'", s_ll.disc.host);
    if (g_wide) CHECK(strlen(s_ll.disc.host) == 12 + strlen("'s room \x7F 2 in room"), "whole in the view: '%s'", s_ll.disc.host);
    CHECK(press(PANEL_A) == PANEL_EV_POLL && sent("do 2 1 0;") && !sent("do 17"), "Play joins: %s", fake.log);
    P.opening = 0;
    press(PANEL_DOWN); press(PANEL_A);
    shot("14-join-playing");
    CHECK(!strcmp(s_ll.disc.sub[0], "Game on: watch, then play"), "'%s'", s_ll.disc.sub[0]);
    CHECK(press(PANEL_A) == PANEL_EV_POLL && sent("do 2 2 0;do 17 0 0;"), "Play on a playing room waits in line: %s", fake.log);
    P.opening = 0;
    press(PANEL_DOWN); press(PANEL_A);
    shot("15-join-private");
    CHECK(!strcmp(s_ll.disc.note, "Private: by invite only") && s_ll.n_opt == 1, "why not: '%s'", s_ll.disc.note);
    press(PANEL_B);
    to("Players"); shot("16-lobby-players-box");
    to("More"); shot("17-lobby-more-bar");

    world("full lobby");
    people();
    for (int i = 8; i < 20; i++) fake_peer((uint8_t)i, N("GUEST"), SB_W_MENU, 0)->ping = 90;
    static const uint32_t game[4] = { BM, DH, GH, 0 };
    for (int i = 1; i <= 8; i++) {
        sb_room_entry_t* e = fake_room((uint8_t)i, 0, game[i & 3], 10, N("HOST"), (uint8_t)i);
        e->taken = e->members = 10;
    }
    fake.st.lobby = SB_LB_FULL;
    online();
    shot("18-lobby-full");
    for (int i = 0; i < 8; i++) press(PANEL_DOWN);
    shot("19-lobby-full-last-room");
    CHECK(s_ll.cur == PANEL_LL_ROOM && s_ll.cur_arg == 7, "the last room under the cursor: %d", s_ll.cur_arg);
    press(PANEL_A);
    shot("20-join-full");
    CHECK(!strcmp(s_ll.disc.sub[0], "Waits in line for next game"), "'%s'", s_ll.disc.sub[0]);
}

/* The same lobby on a helper with SB_CAP_ROOM_SEATS: the games' own seats, or 0 for a room without a number. */
static void told_scenes(void)
{
    static const struct { const char *shot, *seats, *sub, *note; uint8_t flags, taken, seats_n; const char* sent; } k[] = {
        { "70-join-seats-free", "Seats 3/4, 1 free", "Takes an open seat", "", 0, 3, 4, "do 2 1 0;" },
        { "71-join-seats-full", "Seats 10/10, full", "Waits in line for next game", "", 0, 10, 10, "do 2 1 0;do 17 0 0;" },
        { "72-join-seats-playing", "Seats 2/4, game on", "Game on: watch, then play", "", SB_RF_PLAYING, 2, 4, "do 2 1 0;do 17 0 0;" },
        { "73-join-seats-private", "Seats 1/4", 0, "Private: by invite only", SB_RF_PRIVATE, 1, 4, 0 },
        { "74-join-no-number", 0, "Takes a seat if one is open", "", 0, 0, 0, "do 2 1 0;" },
    };
    for (unsigned i = 0; i < sizeof(k) / sizeof(k[0]); i++) {
        world(k[i].shot);
        people();
        some_rooms();
        sbc_helper_caps |= SB_CAP_ROOM_SEATS;
        sb_room_entry_t* e = &fake.rooms.room[0];
        e->flags = k[i].flags;
        e->taken = k[i].taken;
        e->seats = k[i].seats_n;
        e->members = 5;
        fake_rooms_changed();
        online();
        press(PANEL_DOWN);
        if (!i) shot("69-lobby-seats");
        panel_draw(&P, &screen_ops);
        CHECK(s_ll.room[0].seats == k[i].seats_n && s_ll.room[0].n == (k[i].seats ? k[i].taken : 5), "the row: %d/%d",
              s_ll.room[0].n, s_ll.room[0].seats);
        press(PANEL_A);
        shot(k[i].shot);
        CHECK(s_ll.dl && (k[i].seats ? s_ll.dl_seats && !strcmp(s_ll.dl_seats, k[i].seats) : !s_ll.dl_seats), "'%s'",
              s_ll.dl_seats ? s_ll.dl_seats : "(none)");
        CHECK(!strcmp(s_ll.disc.sub[0], k[i].sub ? k[i].sub : "") && !strcmp(s_ll.disc.note, k[i].note), "'%s' '%s'",
              s_ll.disc.sub[0], s_ll.disc.note);
        CHECK(strstr(s_ll.disc.host, "5 in room") != 0, "and who is there: '%s'", s_ll.disc.host);
        if (k[i].sent) CHECK(press(PANEL_A) == PANEL_EV_POLL && sent(k[i].sent) && sent("do 17") == (strstr(k[i].sent, "do 17") != 0),
                             "Play: %s", fake.log);
    }

    world("a pick some lack");
    people();
    room(1, 0, 12, 7);
    sbc_helper_caps |= SB_CAP_ROOM_SEATS;
    online();
    static const struct { const char *shot, *says; int n; uint8_t more[8]; } r[] = {
        { "75-one-lacks-it", "KAZ doesn't have that game.", 3, { 0, 1, 2 } },
        { "76-many-lack-it", "KAZ, ANNA, MAYU and 2 more don't have that game.", 7, { 0, 5, 2, 1, 5, 4, 6 } },
        { "77-a-list-on-its-way", "Not everyone here has that game.", 2, { 0, 0 } },
    };
    fake.room_ret = -1;
    fake.room_error = SB_E_NOT_IN_GAME;
    for (int i = 0; i < 3; i++) {
        fake.n_more = r[i].n;
        memcpy(fake.more, r[i].more, 8);
        press(PANEL_Y);
        to(T("Die Hard Arcade"));
        press(PANEL_A);
        shot(r[i].shot);
        CHECK(P.screen == PANEL_S_MESSAGE, "said");
        if (!g_wide || i == 2) CHECK(!strcmp(P.msg, r[i].says), "'%s'", P.msg);
        CHECK(!cut(F_BODY) && !cut(F_SMALL), "'%s' is cut", P.msg);
        press(PANEL_A);
    }
}

/* The lobby's cursor: which part it is on, and the room. */
static int at(int cur, const char* host_name)
{
    panel_draw(&P, &screen_ops);
    return s_ll.cur == cur && (cur != PANEL_LL_ROOM || !strcmp(s_ll.room[s_ll.cur_arg].host, host_name));
}

static void lobby_cursor(void)
{
    world("the lobby's two columns");
    people();
    fake_room(1, 0, BM, 10, N("ANNA"), 1);
    fake_room(2, 0, DH, 2, N("PETE"), 4);
    fake_room(3, 0, GH, 6, "THREE", 2);
    fake_rooms_changed();
    online();
    CHECK(at(PANEL_LL_NEW, ""), "it starts on New room");
    press(PANEL_LEFT);
    CHECK(at(PANEL_LL_NEW, ""), "LEFT of it: nothing");
    press(PANEL_RIGHT);
    CHECK(at(PANEL_LL_PLAYERS, ""), "RIGHT: the players");
    press(PANEL_RIGHT);
    CHECK(at(PANEL_LL_PLAYERS, ""), "RIGHT again: nothing");
    press(PANEL_LEFT);
    CHECK(at(PANEL_LL_NEW, ""), "LEFT: New room");
    press(PANEL_DOWN); press(PANEL_DOWN);
    CHECK(at(PANEL_LL_ROOM, N("PETE")), "DOWN twice: the second room");
    press(PANEL_RIGHT);
    CHECK(at(PANEL_LL_PLAYERS, ""), "RIGHT: the players");
    (void)poll();
    press(PANEL_LEFT);
    CHECK(at(PANEL_LL_ROOM, N("PETE")), "LEFT: the room it came from, a poll later");
    press(PANEL_DOWN); press(PANEL_DOWN);
    CHECK(at(PANEL_LL_PLAYERS, ""), "DOWN past the last room: the players, as before");
    press(PANEL_LEFT);
    CHECK(at(PANEL_LL_ROOM, "THREE"), "LEFT: the last room");
    press(PANEL_RIGHT); press(PANEL_DOWN);
    CHECK(at(PANEL_LL_MORE, ""), "DOWN from the players: More");
    press(PANEL_LEFT); press(PANEL_RIGHT);
    CHECK(at(PANEL_LL_MORE, ""), "More has nothing beside it");
    press(PANEL_UP);
    CHECK(at(PANEL_LL_PLAYERS, ""), "UP: the players");
    fake.rooms.n = 2;                                   /* the room it came from closes meanwhile */
    fake_rooms_changed();
    (void)poll();
    press(PANEL_LEFT);
    CHECK(at(PANEL_LL_NEW, ""), "LEFT after its room closed: New room");
    press(PANEL_RIGHT); press(PANEL_A);
    CHECK(P.screen == PANEL_S_PLAYERS, "A on the players");
    press(PANEL_B); press(PANEL_LEFT);
    CHECK(P.screen == PANEL_S_LOBBY && at(PANEL_LL_NEW, ""), "and back from there");

    world("the two columns, from our room");
    people();
    fake_room(2, 0, DH, 2, "OTHER", 4);
    room(1, BM, 10, 1);
    online();
    press(PANEL_C);
    CHECK(at(PANEL_LL_ROOM, N("MIKA")), "our room");
    press(PANEL_RIGHT);
    CHECK(at(PANEL_LL_PLAYERS, ""), "RIGHT: the players");
    press(PANEL_LEFT);
    CHECK(at(PANEL_LL_ROOM, N("MIKA")), "LEFT: our room");

    for (int k = 0; k < 4; k++) {                      /* called again, or back from the Satiator's row; with a room or none */
        world("the helper answers after all");
        people();
        if (k & 2) room(1, BM, 10, 1);
        panel_init(&P, &host);
        panel_set_online(&P, 0, "Your DreamPi or PC didn't answer", 0);
        if (k & 1) to("Back to");
        CHECK(panel_input(&P, PANEL_A) == (k & 1 ? PANEL_EV_EXIT : PANEL_EV_CALL), "the row");
        panel_busy(&P, "Calling your DreamPi or PC\x80");
        panel_busy(&P, 0);
        panel_set_online(&P, 1, 0, N("MIKA"));
        (void)poll();
        if (k & 2) press(PANEL_C);
        CHECK(P.screen == PANEL_S_LOBBY && (k & 2 ? at(PANEL_LL_ROOM, N("MIKA")) : at(PANEL_LL_NEW, "")), "%d: the cursor on %d", k, s_ll.cur);
        panel_set_online(&P, 0, "The call to the helper ended", 0);
        CHECK(!strcmp(P.row[P.sel].text, "Call the helper again"), "lost again: '%s'", P.row[P.sel].text);
    }

    world("an empty lobby's columns");
    online();
    press(PANEL_RIGHT);
    CHECK(at(PANEL_LL_PLAYERS, ""), "RIGHT with nobody there");
    press(PANEL_LEFT | PANEL_A);
    CHECK(sent("do 1 0 0;"), "LEFT and A together: New room: %s", fake.log);
}

/* The news line alone: whole or cut, and its last letter drawn when its end is one to keep. */
static void news_line(const char* s, int whole, int end)
{
    uint16_t last;
    list_begin();
    room_news(s);
    last = g_v1.vram[(s_slot - 1u) * (SATURN_VDP1_HW_CMD_BYTES / 2u) + 4u];
    CHECK(end == (last == (uint16_t)((s_tex_face[F_SMALL] + 8u * s_goff[F_SMALL][glyph((unsigned char)s[strlen(s) - 1u])]) >> 3)),
          "'%s': its end %d", s, end);
    CHECK(whole == !cut(F_SMALL), "'%s': whole %d", s, whole);
    list_end();
}

static void room_scenes(void)
{
    char t[64];
    g_scene = "the news line";
    news_line("Winter Heat needs 2 players", 1, 1);
    news_line("GUARDIAN HEROES needs 2 players", 0, 1);
    news_line("WWWW WWWW WWWW WWWW WWW3 needs 2 players", 0, 1);
    news_line("WWWWWWWWWWWWWWWWWWWWWWWW needs 2 players", 0, 1);
    news_line("Waiting for the game to end (45 s)", 0, 1);
    news_line("KAZ left - ANNA is host now", 1, 1);
    news_line("A game is on: you watch, then play", 0, 0);
    world("no game yet");
    people();
    room(1, 0, 12, 1);
    online();
    CHECK(P.screen == PANEL_S_ROOM, "our room opens: %d", P.screen);
    shot("21-room-no-game");
    CHECK(!strcmp(s_lr.game, "No game yet"), "'%s'", s_lr.game);
    CHECK(hint(s_lr.hint, s_lr.n_hint, PANEL_KEY_Y, "Pick game"), "Y picks one");
    press(PANEL_START);
    CHECK(P.screen == PANEL_S_MESSAGE && !strcmp(P.msg, "Pick a game first."), "Start says what is missing: '%s'", P.msg);
    shot("22-pick-a-game-first");
    press(PANEL_A);
    press(PANEL_Y);
    shot("23-pick-a-game");
    CHECK(P.screen == PANEL_S_RGAMES && s_lp.total == 5 && !page_says("LINK TEST"), "the room's games: %d", s_lp.total);
    to(T("Die Hard Arcade"));
    CHECK(press(PANEL_A) == PANEL_EV_POLL && sent("do 6 0 "), "A sets it: %s", fake.log);
    CHECK(P.screen == PANEL_S_ROOM, "and the room is back");

    world("host");
    people();
    room(1, BM, 10, 4);
    extras();
    online();
    shot("24-room-host");
    CHECK(hint(s_lr.hint, s_lr.n_hint, PANEL_KEY_Y, "Change game"), "Y changes it");
    CHECK(!hint(s_lr.hint, s_lr.n_hint, PANEL_KEY_Y, "Ready"), "one Y");
    snprintf(t, sizeof(t), "%s needs 2 players", T("GUARDIAN HEROES"));
    news(t); (void)poll();
    shot("25-room-host-news");
    CHECK(!strncmp(s_lr.news, t, 40), "the news shows: '%s'", s_lr.news);
    news("WWWW WWWW WWWW WWWW WWW3 needs 2 players"); (void)poll();
    shot("26-room-longest-news");
    news(""); (void)poll();
    press(PANEL_RIGHT); press(PANEL_A);
    shot("27-room-member-popup");
    press(PANEL_A);
    shot("28-room-move-to-a-seat");
    press(PANEL_B); press(PANEL_B);
    shot("29-leave-question-host");
    press(PANEL_B); press(PANEL_X);
    shot("30-invite");
    CHECK(P.screen == PANEL_S_INVITE && hint(s_lp.hint, s_lp.n_hint, PANEL_KEY_A, "Invite"), "X: the invite list");
    CHECK(s_lp.row[0].mark == LP_PLAYER && s_lp.row[0].b[0], "who and where");
    press(PANEL_B); press(PANEL_Y);
    shot("31-change-the-game");
    CHECK(page_says("picked"), "the room's game is marked");

    world("host alone");
    people();
    room(1, GH, 6, 1);
    snprintf(t, sizeof(t), "%s needs 2 players", T("GUARDIAN HEROES"));
    news(t);
    online();
    shot("32-room-alone-news");
    CHECK(s_lr.news[0] != 0, "a host alone reads it");

    world("the slowest pings");
    CHECK(ping_w(99) == A_PING_W && ping_w(SB_PING_NONE) == A_PING_W && ping_w(100) > A_PING_W && ping_w(65534) > ping_w(999),
          "two digits keep their column: %d, %d, %d", ping_w(99), ping_w(100), ping_w(65534));
    people();
    room(0, BM, 10, 10);
    for (int i = 0; i < fake.room.n; i++) {
        if (fake.room.row[i].idx) fake.room.row[i].ping = (uint16_t)(i & 1 ? 999 : i == 2 ? 100 : 65534);
        fake.room.row[i].ready = 1;
    }
    extras();
    fake.room.n_ready = (uint8_t)fake.room.n;
    for (int i = 10; i < fake.room.n; i++) fake.room.row[i].ping = i & 1 ? 9999 : 999;
    fake_rooms_changed();
    online();
    shot("65-room-slowest-pings");

    {   /* ten seats, all past 100 ms: every name whole, and none moves when its player is Ready */
        static const uint16_t ms[3] = { 211, 271, 334 };
        seats_t was = { 0, 0, 0, 0 };
        for (int ready = 0; ready < 2; ready++) {
            world(ready ? "names past 100 ms, ready" : "names past 100 ms");
            people();
            room(0, BM, 10, 10);
            for (int i = 0; i < 10; i++) {
                sb_member_t* m = &fake.room.row[i];
                snprintf(m->name, sizeof(m->name), "%s", N(i & 1 ? "RUDGER" : "FARKUS"));
                m->ping = ms[i % 3];
                m->ready = (uint8_t)ready;
            }
            fake_rooms_changed();
            online();
            panel_set_online(&P, 1, 0, N("RUDGER"));
            shot(ready ? "67-names-past-100-ready" : "66-names-past-100");
            seats_t n = seats_drawn(C_AMB);
            CHECK(!n.bars && n.inked == 12 && seats_drawn(C_RED).inked == 18, "numbers alone, amber or red: %d bars, %d, %d",
                  n.bars, n.inked, seats_drawn(C_RED).inked);
            CHECK(n.cut == (g_wide ? 10 : 0), "%d names cut", n.cut);
            CHECK(!ready || n.glyphs == was.glyphs, "a name changes when its player is Ready: %d, %d", was.glyphs, n.glyphs);
            was = n;
        }
        static const uint16_t quick[4] = { 24, 99, 8, 62 };
        for (int k = 0; k < 6; k++) {                    /* six letters beside the bars, in every seat, Ready or not */
            static const int seats[3] = { 6, 10, 12 };
            world("six-letter names");
            people();
            room(0, BM, seats[k % 3], seats[k % 3]);
            for (int i = 0; i < seats[k % 3]; i++) {
                snprintf(fake.room.row[i].name, sizeof(fake.room.row[i].name), "%s", N(i & 1 ? "RUDGER" : "FARKUS"));
                fake.room.row[i].ping = quick[i % 4];
                fake.room.row[i].ready = (uint8_t)(k > 2);
            }
            fake_rooms_changed();
            online();
            panel_set_online(&P, 1, 0, N("RUDGER"));
            snprintf(t, sizeof(t), "%d-six-letter-names-%d%s", 78 + k, seats[k % 3], k > 2 ? "-ready" : "");
            shot(t);
            seats_t n = seats_drawn(C_AMB);
            CHECK(n.bars == 3 * seats[k % 3] && n.cut == (g_wide ? seats[k % 3] : 0), "%d bars, %d names cut", n.bars, n.cut);
        }
        world("four seats past 100 ms");
        people();
        room(0, BM, 4, 4);
        for (int i = 0; i < 4; i++) { fake.room.row[i].ping = (uint16_t)(ms[i % 3] * (i == 3 ? 9 : 1)); fake.room.row[i].ready = 1; }
        fake_rooms_changed();
        online();
        shot("68-one-column-past-100");
        CHECK(seats_drawn(0).bars == 12, "one column keeps its bars: %d", seats_drawn(0).bars);
    }

    world("guest");
    people();
    room(0, BM, 10, 10);
    online();
    shot("33-room-guest");
    CHECK(!g_px[70][198].group && !g_px[70][199].group && g_px[70][200].group, "SAVE keeps clear of ROOM");
    CHECK(hint(s_lr.hint, s_lr.n_hint, PANEL_KEY_Y, "Ready"), "a guest's Y is Ready");
    press(PANEL_Y);
    CHECK(sent("do 19 0 0;") && P.screen == PANEL_S_ROOM, "and says so: %s", fake.log);
    press(PANEL_B);
    shot("34-leave-question-guest");
    press(PANEL_B); press(PANEL_C);
    shot("35-lobby-from-our-room");
    CHECK(P.screen == PANEL_S_LOBBY, "C: the rooms");
    press(PANEL_B);
    CHECK(P.screen == PANEL_S_ROOM, "B: back in ours");

    world("watching");
    people();
    room(0, BM, 4, 1);
    fake_member(0, SB_SEAT_NONE, 0, N("MIKA"));
    fake.room.flags |= SB_RF_PLAYING;
    fake.room.phase = SB_PH_PLAYING;
    fake.st.peer[0].where = SB_W_WITH_OTHER;
    fake_rooms_changed();
    online();
    shot("36-watching");
    news("KAZ left"); (void)poll();
    shot("37-watching-news");
    CHECK(!strcmp(s_lr.news, "KAZ left"), "news shows while a game is on: '%s'", s_lr.news);

    world("the host while a game is on");
    people();
    room(1, BM, 4, 3);
    fake.room.flags |= SB_RF_PLAYING;
    fake.room.phase = SB_PH_PLAYING;
    sbc_room_secs = 45;
    fake_rooms_changed();
    online();
    shot("38-game-on-host");
    CHECK(hint(s_lr.hint, s_lr.n_hint, PANEL_KEY_Y, "End the game"), "Y ends it");
    press(PANEL_Y);
    shot("39-end-the-game");
    CHECK(P.screen == PANEL_S_CONFIRM && s_lp.kind == LP_DIALOG && s_lp.sel == 1, "asked first, on Cancel");
    press(PANEL_UP); press(PANEL_A);
    CHECK(sent("do 13 0 0;"), "then done: %s", fake.log);
}

static void start_scenes(void)
{
    world("countdown, host");
    people();
    room(1, BM, 10, 8);
    sbc_room_secs = 4;
    online();
    shot("40-countdown-host");
    CHECK(s_lr.dl == PANEL_LDL_COUNT, "the count: %d", s_lr.dl);
    press(PANEL_B);
    CHECK(sent("do 12 3 0;"), "B cancels: %s", fake.log);

    world("countdown, guest");
    people();
    room(0, BM, 10, 2);
    sbc_room_secs = 4;
    online();
    shot("41-countdown-guest");
    press(PANEL_B);
    shot("42-countdown-leave");
    CHECK(s_lr.dl == PANEL_LDL_LEAVE, "B asks at once: %d", s_lr.dl);
    press(PANEL_LEFT); press(PANEL_A);
    CHECK(sent("do 3 0 0;"), "Leave leaves: %s", fake.log);

    for (int hosting = 0; hosting < 2; hosting++) {
        world(hosting ? "put the disc in, host" : "put the disc in, guest");
        people();
        room(hosting, BM, 10, 4);
        fake.room.phase = SB_PH_LOADING;
        for (int i = 0; i < fake.room.n; i++) fake.room.row[i].flags |= SB_M_LOADING;
        fake.st.want = BM;
        sbc_room_secs = 45;
        fake_rooms_changed();
        online();
        shot(hosting ? "43-put-it-in-host" : "44-put-it-in-guest");
        CHECK(s_lr.dl == PANEL_LDL_START && !strncmp(s_lr.dl_line, "Put in ", 7), "'%s'", s_lr.dl_line);
        press(PANEL_B);
        if (hosting) CHECK(sent("do 12 3 0;"), "the host's B cancels the start: %s", fake.log);
        else CHECK(P.ldl == PANEL_LDL_LEAVE, "a guest's asks to leave");
        fake.room.phase = SB_PH_WAITING;
        fake_rooms_changed();
        P.ldl = 0;
        (void)poll();
        if (hosting) {
            shot("45-did-not-load");
            CHECK(!cut(F_TITLE) || g_wide, "the question is whole");
            CHECK(P.screen == PANEL_S_ASK && s_lp.n_opt == 3, "the host is asked: %d", s_lp.n_opt);
            press(PANEL_A);
            CHECK(sent("do 12 2 0;"), "Wait: %s", fake.log);
        }
        shot(hosting ? "46-waiting-host" : "47-waiting-guest");
        CHECK(s_lr.opt[0] && !strncmp(s_lr.opt[0], "Put in ", 7), "still says to put it in");
        if (hosting) { press(PANEL_A); CHECK(P.screen == PANEL_S_ASK, "A: the choices again"); }
    }
    world("a helper that loads the disc");
    sbc_helper_caps |= SB_CAP_LAUNCH;
    people();
    room(0, BM, 10, 4);
    fake.room.phase = SB_PH_LOADING;
    fake.st.want = BM;
    fake.st.want_flags = 1;
    online();
    shot("48-loading");
    CHECK(panel_loading(&P) == BM && P.screen == PANEL_S_BUSY, "loading %X", (unsigned)panel_loading(&P));
    CHECK(!strcmp(s_card.detail, "To come back: A+B+C+Start"), "how to come back: '%s'", s_card.detail);
    world("the start on a helper that loads discs");
    sbc_helper_caps |= SB_CAP_LAUNCH;
    people();
    room(0, BM, 10, 4);
    fake.room.phase = SB_PH_LOADING;
    online();
    panel_draw(&P, &screen_ops);
    CHECK(s_lr.dl == PANEL_LDL_START && !strcmp(s_lr.opt[0], "To come back: A+B+C+Start"), "the start says so too: '%s'", s_lr.opt[0]);
}

static void page_scenes(void)
{
    world("players");
    people();
    some_rooms();
    online();
    to("Players");
    press(PANEL_A);
    shot("49-players");
    CHECK(s_lp.kind == LP_PEOPLE && s_lp.n == 6 && s_lp.total == 8, "%d of %d", s_lp.n, s_lp.total);
    if (!g_wide) CHECK(page_says("In ANNA's room") && page_says("FREE") && page_says("PLAYING"), "where each is");
    for (int i = 0; i < 6; i++) press(PANEL_DOWN);
    shot("50-players-scrolled");
    CHECK(s_lp.top == 1 && s_lp.row[5].on, "the cursor's row stays in view: top %d", s_lp.top);
    press(PANEL_A);
    shot("51-one-player");
    CHECK(s_lp.kind == LP_CARD && page_says("Invite to play"), "a card");
    press(PANEL_A);
    CHECK(sent("do 4 7 0;"), "invited: %s", fake.log);

    world("nobody here");
    online();
    to("Players");
    press(PANEL_A);
    shot("52-players-none");

    world("an ask");
    people();
    fake.st.peer[0].they_ready = SB_R_THEY_ASKED;
    online();
    shot("53-ask");
    CHECK(!cut(F_TITLE) && !cut(F_BODY), "the longest name leaves the question whole");
    CHECK(P.screen == PANEL_S_ASK && s_lp.kind == LP_DIALOG && s_lp.n_opt == 2, "the ask is up");
    press(PANEL_B);
    CHECK(sent("answer 1 0;"), "B declines: %s", fake.log);

    world("an invite");
    people();
    some_rooms();
    fake.rooms.room[0].flags |= SB_RF_INVITED;
    fake_rooms_changed();
    online();
    shot("54-invite-to-a-room");
    press(PANEL_A);
    CHECK(sent("do 5 1 1;"), "Accept: %s", fake.log);

    world("an invite in our room");
    people();
    room(1, BM, 10, 1);
    fake_room(2, SB_RF_INVITED, DH, 2, N("PETE"), 4);
    online();
    shot("55-invite-in-our-room");
    CHECK(s_lp.warn && s_lp.n_line == 2 && !strcmp(s_lp.line[1], "You'll leave your room"), "the warning: '%s'", s_lp.line[1]);

    snprintf(P.row[0].text, sizeof(P.row[0].text), "%s", "WWWWWWWWWWWWWWWWWWWWWWWWWWWWWWW");
    P.row[0].text[PANEL_ROW_W] = '\0';
    shot("84-the-longest-row-in-a-question");

    world("a seat asked for");
    people();
    room(1, BM, 10, 3);
    fake.room.row[1].flags |= SB_M_WANTS;
    fake.room.row[1].req = 0;
    fake_rooms_changed();
    online();
    shot("56-seat-request");
    CHECK(page_says("Give it") && page_says("Ignore"), "its choices");

    world("more");
    people();
    online();
    to("More");
    press(PANEL_A);
    shot("57-more");
    CHECK(page_says("Games") && page_says("Link test (no players needed)") && page_says("Change your name") &&
          page_says("Go offline") && page_says("Back to the Satiator menu"), "everything the old first screen had");
    press(PANEL_A);
    shot("58-games");
    CHECK(P.screen == PANEL_S_GAMES && page_says("1 on it"), "who is on what");
    if (!g_wide) {
        to("Winter Heat");
        press(PANEL_A);
        CHECK(sent("do 1 0 0;do 6 0 3FF25F22;"), "a pick opens a room for it: %s", fake.log);
        P.opening = 0;
    } else press(PANEL_B);
    to("Go offline");
    press(PANEL_A);
    shot("59-go-offline");
    CHECK(s_lp.sel == 1 && page_says("You leave the lobby"), "asked first");
    press(PANEL_B);
    to("Change your name");
    press(PANEL_A);
    shot("60-name-keyboard");
    CHECK(s_lname && P.screen == PANEL_S_NAME, "the keyboard");
    press(PANEL_X);
    sbc_helper_caps |= SB_CAP_LAUNCH;
    (void)poll();
    shot("61-more-on-a-mister");
    CHECK(!page_says("Back to the Satiator menu"), "no row where the helper loads discs");

    world("a long games list");
    fake.games.n = 0;
    for (uint32_t i = 0; i < SB_MAX_GAMES; i++) {
        char t[25];
        snprintf(t, sizeof(t), "GAME %02u", (unsigned)i);
        fake_game(0x1000u + i, SB_GAME_HERE | SB_GAME_PLAYABLE, T(t));
    }
    online();
    to("More"); press(PANEL_A); to("Games"); press(PANEL_A);
    for (int i = 0; i < 12; i++) press(PANEL_DOWN);
    shot("62-games-scrolled");
    CHECK(s_lp.top + s_lp.n < s_lp.total && s_lp.row[s_lp.n - 1].on, "scrolled to the cursor");

    world("a member's page");
    people();
    room(1, BM, 10, 3);
    online();
    P.sel_member = 1;
    P.screen = PANEL_S_MEMBER;
    (void)poll();
    shot("63-member");

    world("a helper without rooms");
    sbc_helper_caps &= ~SB_CAP_ROOMS;
    people();
    online();
    shot("64-helper-without-rooms");
}

static void all_scenes(void)
{
    static char full[SB_VER_FULL], mid[SB_VER_MID];
    sb_version_lines("", "261223", full, mid);
    screen_version(full, mid);
    screen_init();
    for (g_wide = 0; g_wide < 2; g_wide++) {
        offline_scenes();
        lobby_scenes();
        told_scenes();
        lobby_cursor();
        room_scenes();
        start_scenes();
        page_scenes();
    }
}

#ifndef SCENES_ONLY                                 /* test_switch.c has its own */
int main(int argc, char** argv)
{
    g_dir = argc > 1 ? argv[1] : 0;
    all_scenes();
    printf("%d screens; at most %u commands of %u, %u lookup tables of %u\n", g_screens, (unsigned)g_most_cmds, LIST_SLOTS - 1u,
           (unsigned)g_most_luts, LUT_MAX);
    printf("test_lobby: %d checks, %d failed\n", checks, fails);
    return fails != 0;
}
#endif
