/* Every page of a game disc on the host, read by lobby/tests/lint.h: Aether's look and the list look (a helper that loads
 * discs), with everyday names and the widest ones, counts to three digits and pings to four; then each page once more with
 * the 3D pad's line. With a folder as its argument it writes them there as PPMs. Also builds on a tree without that line
 * (SB=, pages.sh), for a comparison of the pictures. */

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
#include "screen.c"
#define FIRST LIST_SLOT(s_list)                      /* the page's first command */

#include "fake_sbc.h"
#include "lobby/tests/lint.h"

#define BM  0xBEA659FFu
#define DH  0xA007FED9u
#define ELL "\x80"
#define WIDE "WWWWWWWWWWWW"

static const char *g_dir, *g_scene = "";
static int g_wide, g_list, checks, fails, g_screens;
#define CHECK(c, ...) do { checks++; if (!(c)) { fails++; printf("FAIL %s:%d %s%s%s: ", __FILE__, __LINE__, g_scene, \
                           g_list ? " (list)" : "", g_wide ? " (wide)" : ""); printf(__VA_ARGS__); printf("\n"); } } while (0)

static panel_host_t host;
static panel_t P;

static const char* N(const char* name) { return g_wide ? WIDE : name; }
/* 24 letters, the longest a disc can have; one small letter keeps the menu's title case off the rest */
static const char* T(const char* title) { return g_wide ? "wWWWWWWWWWWWWWWWWWWWWWWW" : title; }

/* ---- the page just drawn ---- */

static const uint16_t* cmd(uint32_t i) { return &g_v1.vram[i * (SATURN_VDP1_HW_CMD_BYTES / 2u)]; }
static uint16_t glyph_at(int f, int c) { return (uint16_t)((s_tex_face[f] + 8u * s_goff[f][glyph((unsigned char)c)]) >> 3); }

/* Glyphs of the menu's faces; in this ink alone (0: any). */
static int glyphs(uint32_t ink)
{
    int n = 0;
    for (uint32_t i = FIRST; i < s_slot; i++) {
        const uint16_t* d = cmd(i);
        if (d[0] != SATURN_VDP1_HW_CMD_SPRITE || d[4] < s_tex_face[0] >> 3 || d[4] >= s_tex_end >> 3) continue;
        n += !ink || g_v1.vram[d[3] * 4u + 15u] == c555(ink);
    }
    return n;
}

/* A digit right before an ellipsis: a number that lost its end. */
static int number_cut(void)
{
    for (int f = 0; f < 3; f++)
        for (uint32_t i = FIRST + 1; i < s_slot; i++) {
            const uint16_t *a = cmd(i - 1), *b = cmd(i);
            if (b[0] != SATURN_VDP1_HW_CMD_SPRITE || a[0] != b[0] || b[4] != glyph_at(f, 0x80)) continue;
            static const char k_full[] = "10/10";      /* a room's seats, whole; what follows them is cut */
            int full = i >= FIRST + 5;
            for (int k = 0; full && k < 5; k++) full = cmd(i - 5 + (uint32_t)k)[4] == glyph_at(f, k_full[k]);
            for (int c = '0'; !full && c <= '9'; c++) if (a[4] == glyph_at(f, c)) return 1;
        }
    return 0;
}

/* These letters one after another on the page, in the small face. */
static int says(const char* s)
{
    for (uint32_t i = FIRST; i < s_slot; i++) {
        uint32_t k = i;
        const char* c = s;
        for (; *c && k < s_slot; c++) if (*c != ' ' && cmd(k++)[4] != glyph_at(F_SMALL, *c)) break;
        if (!*c) return 1;
    }
    return 0;
}

/* The letter before the body face's ellipsis; 0: no ellipsis. */
static int before_ell(void)
{
    for (uint32_t i = FIRST + 1; i < s_slot; i++)
        for (int c = 'a'; c <= 'z' && cmd(i)[4] == glyph_at(F_BODY, 0x80); c++) if (cmd(i - 1)[4] == glyph_at(F_BODY, c)) return c;
    return 0;
}

/* The names cut in the seats' box. */
static int seat_cuts(void)
{
    int n = 0;
    for (uint32_t i = FIRST; i < s_slot; i++)
        n += cmd(i)[0] == SATURN_VDP1_HW_CMD_SPRITE && cmd(i)[4] == glyph_at(F_SMALL, 0x80) && (int16_t)cmd(i)[6] < 196 && (int16_t)cmd(i)[7] > 111;
    return n;
}

/* The texts cut with an ellipsis. */
static int cuts(int f)
{
    int n = 0;
    for (uint32_t i = FIRST; i < s_slot; i++) n += cmd(i)[0] == SATURN_VDP1_HW_CMD_SPRITE && cmd(i)[4] == glyph_at(f, 0x80);
    return n;
}

static void save(const char* name)
{
    static uint16_t fb[320 * 224];
    static saturn_vdp1_host_t flat;
    char path[600];
    snprintf(path, sizeof(path), "%s/%s.ppm", g_dir, name);
    FILE* f = fopen(path, "wb");
    if (!f) { perror(path); fails++; return; }
    CHECK(vt_list(g_v1.vram, &flat, 0), "%s: the list does not end", name);
    saturn_vdp1_host_render(&flat, fb, 320, 224);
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

static void page(const char* name, const char* with)
{
    char file[96];
    snprintf(file, sizeof(file), "%s%s%s%s", g_list ? "list-" : "", name, g_wide ? "-wide" : "", with);
    s_ntext = s_nrows = 0;
    s_slot = 0;
    panel_draw(&P, &screen_ops);
    checks += 2;
    if (lint(file)) fails++;
    if (number_cut()) { fails++; printf("FAIL %s: a number is cut\n", file); }
    g_screens++;
    if (g_dir) save(file);
}

static void shot(const char* name)
{
    page(name, "");
#ifdef PANEL_PAD_LINE
    int was = glyphs(0), amber = glyphs(C_AMB), lines = P.screen, keep = 0;
    uint32_t mark = s_tex_img[0] >> 3;
    for (uint32_t i = FIRST; i < s_slot; i++) keep |= cmd(i)[0] == SATURN_VDP1_HW_CMD_SPRITE && cmd(i)[4] == mark;
    int window = !s_has_card && !s_lroom && !s_llobby && !s_lname, seats = s_lroom && !s_lr.dl ? s_lr.seats : 0, rows = seats > 5 ? (seats + 1) / 2 : seats;
    int cut = cuts(F_SMALL) + cuts(F_BODY) + cuts(F_TITLE);
    panel_pad_line(&P, 1);
    CHECK(P.dirty, "%s: the line is drawn at once", name);
    page(name, "-pad");
    int want = rows > 3 ? 0 : 32, is = 0;             /* its letters */
    for (uint32_t i = FIRST; i < s_slot; i++) is |= cmd(i)[0] == SATURN_VDP1_HW_CMD_SPRITE && cmd(i)[4] == mark;
    CHECK(is == keep, "%s: the line pushed the mark off the card", name);
    if (s_is_room) CHECK(glyphs(C_AMB) == want, "%s: the line has %d letters", name, glyphs(C_AMB));    /* its rows scroll */
    else CHECK(glyphs(0) == was + want && glyphs(C_AMB) == amber + want, "%s: %d letters, %d amber; without the line %d, %d", name,
               glyphs(0), glyphs(C_AMB), was, amber);
    CHECK(s_is_room || cuts(F_SMALL) + cuts(F_BODY) + cuts(F_TITLE) == cut, "%s: the line cuts another", name);
    if (window) CHECK(s_cursor < PANEL_LIST_ROWS - 1 && s_nrows < PANEL_LIST_ROWS, "%s: the last row is the line's: %d", name, s_nrows);
    panel_pad_line(&P, 0);
    CHECK(P.dirty && P.screen == lines, "%s: and taken away", name);
#endif
}

/* ---- the world ---- */

static int poll(void) { return panel_poll(&P); }
static int press(unsigned b) { fake.log[0] = '\0'; int ev = panel_input(&P, b); (void)poll(); return ev; }
static void online(void)
{
    panel_init(&P, &host);
    panel_set_online(&P, 1, 0, N("MIKA"));
    (void)poll();
}
static int row(const char* text)
{
    for (int i = 0; i < P.n; i++) {
        const char* t = P.row[i].text;
        while (*t == ' ') t++;
        if (!strncmp(t, text, strlen(text))) return i;
    }
    return -1;
}
static void choose(const char* text)
{
    int i = row(text);
    CHECK(i >= 0, "no row '%s' on screen %d", text, P.screen);
    if (i < 0) return;
    P.sel = i;
    press(PANEL_A);
}

static const char* my_title(void* u, uint32_t id) { (void)u; return id == BM ? T("SATURN BOMBERMAN") : 0; }

static void world(const char* scene)
{
    static const char* const calls[] = { "Join a waiting player", "Wait for a player", "Call 192.168.100.200" };
    g_scene = scene;
    memset(&host, 0, sizeof(host));
    host.title = my_title;
    host.no_games = " None in the online folder";
    host.footer = "v261224 CD-3";
    host.can_rename = 2;
    host.back_to_lobby = 1;
    host.exit_row = "Back to the Satiator menu";
    host.offline_rows = calls;
    host.n_offline_rows = 3;
    host.only_game = g_list ? 0 : BM;
    fake_reset();
    fake_rooms_on();
    if (g_list) sbc_helper_caps |= SB_CAP_LAUNCH | SB_CAP_LOBBY_DISC;
    fake.st.lobby = SB_LB_IN;
    fake_game(BM, SB_GAME_HERE | SB_GAME_PLAYABLE, T("SATURN BOMBERMAN"));
    fake_game(DH, SB_GAME_HERE | SB_GAME_PLAYABLE, T("DIE HARD ARCADE"));
}

static void people(void)
{
    static const struct { const char* name; uint8_t where; uint32_t game; uint16_t ping; } k[] = {
        { "ANNA", SB_W_MENU, 0, 31 }, { "KAZ", SB_W_WITH_OTHER, DH, 140 }, { "YUKI", SB_W_LOADING, BM, 52 }, { "PETE", SB_W_IDLE, 0, 999 },
        { "MAYU", SB_W_SWITCHING, DH, 9999 }, { "OTTO", SB_W_MENU, 0, 99 }, { "IVY", SB_W_RECONNECTING, 0, 100 } };
    for (unsigned i = 0; i < sizeof(k) / sizeof(k[0]); i++)
        fake_peer((uint8_t)(i + 1), N(k[i].name), k[i].where, k[i].game)->ping = k[i].ping;
}

/* our room: players in its seats, their pings from ms, then `extra`: two in the line, one watching, one invited */
static void room(int hosting, int seats, int players, const uint16_t* ms, int n_ms, int extra)
{
    static const char* const who[12] = { "FARKUS", "RUDGER", "YUKI", "PETE", "MAYU", "OTTO", "IVY", "SAM", "LEO", "DAN", "ZOE", "JOE" };
    fake_room(1, SB_RF_MINE | (hosting ? SB_RF_HOST : 0), BM, (uint8_t)(g_list ? 12 : seats), N(hosting ? "MIKA" : "FARKUS"), hosting ? 0 : 1);
    for (int i = 0; i < players; i++) {
        uint8_t idx = (uint8_t)(hosting ? i : i == 1 ? 0 : i == 0 ? 1 : i);
        sb_member_t* m = fake_member(idx, (uint8_t)i, i ? 0 : SB_M_HOST, N(idx ? who[idx - 1] : "MIKA"));
        m->ping = idx && n_ms ? ms[i % n_ms] : SB_PING_NONE;
        m->ready = i & 1;
    }
    for (int i = 0; i < extra; i++) {
        sb_member_t* m = fake_member((uint8_t)(12 + i), i < 3 ? SB_SEAT_NONE : SB_SEAT_INVITED, 0, N("RUDGER"));
        m->line = (uint8_t)(i < 2 ? i + 1 : 0);
        m->ping = n_ms ? ms[i % n_ms] : SB_PING_NONE;
    }
    fake.room.used = (uint8_t)seats;
    fake.room.dmode = SB_DM_EDGE;
    fake.room.n_ready = (uint8_t)fake.room.n;
    fake_rooms_changed();
}

static void phase(int ph, int late, int secs)
{
    fake.room.phase = (uint8_t)ph;
    if (ph == SB_PH_PLAYING) fake.room.flags |= SB_RF_PLAYING;
    for (int i = 0; i < fake.room.n; i++)
        if (fake.room.row[i].seat != SB_SEAT_INVITED && fake.room.row[i].seat != SB_SEAT_NONE)
            fake.room.row[i].flags |= i < late ? SB_M_LOADING : SB_M_LOADED;
    sbc_room_secs = (uint8_t)secs;
    fake_rooms_changed();
}

static void news(const char* s)
{
    fake.room.news_seq++;
    snprintf(fake.room.news, sizeof(fake.room.news), "%s", s);
    fake_rooms_changed();
}

static const uint16_t k_fast[4] = { 24, 99, 8, 62 }, k_slow[5] = { 100, 999, 171, 65534, 99 };

/* ---- the scenes ---- */

static void cards(void)
{
    static const struct { const char *name, *says; int end; } step[] = {      /* end: the last letter before its own ellipsis */
        { "card-looking", "Looking for the modem" ELL, 'm' }, { "card-calling", "Calling your DreamPi or PC" ELL, 0 },
        { "card-again", "Calling your DreamPi or PC again" ELL " (B: stop)", 'n' }, { "card-again-plain", "Calling again... (B: stop)", 0 },
        { "card-joining", "Joining the game" ELL, 'e' }, { "card-back", "Back to the Satiator menu...", 'u' },
        { "card-lobby", "Loading the lobby", 'g' }, { "card-save-lost", "The save didn't arrive. Try again.", 0 } };
    static const char* const said[] = { "No Satiator answered.", "The game is starting. Cancel the start first.",
        "Could not start: the handover failed", "That room is starting a game. Join after it.",
        "The save didn't arrive. Try again." };
    char t[100];
    world("cards");
    for (unsigned i = 0; i < sizeof(step) / sizeof(step[0]); i++) {
        panel_init(&P, &host);
        panel_busy(&P, step[i].says);
        shot(step[i].name);
        CHECK(before_ell() == step[i].end, "'%s' is cut after '%c'", step[i].says, before_ell());
        CHECK(i != 2 || says("B: stop"), "the retry's button");
    }
    panel_init(&P, &host);
    snprintf(t, sizeof(t), "Starting with %s", N("RUDGER"));
    panel_busy(&P, t);
    shot("card-starting");
    CHECK(!cuts(F_SMALL), "who with");
    for (unsigned i = 0; i < sizeof(said) / sizeof(said[0]); i++) {
        panel_init(&P, &host);
        panel_message(&P, "Online", said[i]);
        snprintf(t, sizeof(t), "message-%u", i);
        shot(t);
    }
    panel_init(&P, &host);
    snprintf(t, sizeof(t), "%s, %s, %s and 2 more don't have that game.", N("ANNA"), N("KAZ"), N("MAYU"));
    panel_message(&P, "Online", t);
    shot("message-longest");

    static const struct { const char* name; int hosting, ph, late; } k[] = { { "only-joining", 0, 0, 0 }, { "only-one", 0, SB_PH_LOADING, 1 },
        { "only-more", 1, SB_PH_LOADING, 3 }, { "only-late", 0, SB_PH_WAITING, 1 }, { "only-everyone", 0, SB_PH_LOADING, 0 } };
    for (unsigned i = 0; i < 5; i++) {
        world(k[i].name);
        people();
        if (i) { room(k[i].hosting, 4, 4, k_fast, 4, 0); phase(k[i].ph, k[i].late, 150); }
        fake.st.want = BM;
        panel_init(&P, &host);
        panel_set_online(&P, 1, 0, N("MIKA"));
        panel_start_only(&P, 1);
        if (i) (void)poll();
        shot(k[i].name);
    }
}

static void windows(void)
{
    world("not on a call");
    panel_init(&P, &host);
    panel_set_online(&P, 0, "Your DreamPi or PC didn't answer", N("MIKA"));
    shot("not-connected");
    world("offline");
    fake.st.lobby = SB_LB_OFFLINE;
    online();
    shot("offline");

    world("players");
    people();
    room(0, 2, 2, k_fast, 4, 0);
    fake_room(2, 0, DH, 2, N("PETE"), 4)->idx[0] = 4;
    fake.rooms.room[1].n_idx = 1;
    fake.st.peer[5].they_ready = SB_R_DECLINED;
    fake_rooms_changed();
    online();
    press(g_list ? PANEL_B : PANEL_C);
    choose("Players");
    shot("players");
    CHECK(P.screen == PANEL_S_PLAYERS && row(N("YUKI")) >= 0, "the players");
    P.sel = row(N("YUKI"));
    press(PANEL_A);
    shot("player");
    press(PANEL_B); press(PANEL_B);
    choose("More");
    shot("more");
    choose("Go offline");
    shot("confirm");

    world("the invite list");
    people();
    room(1, 2, 1, k_fast, 4, 0);
    fake_room(2, 0, DH, 2, N("PETE"), 4)->idx[0] = 6;
    fake.rooms.room[1].n_idx = 1;
    fake_rooms_changed();
    online();
    if (g_list) choose("Invite a player"); else press(PANEL_X);
    shot("invite");
    CHECK(P.screen == PANEL_S_INVITE, "%d", P.screen);

    world("asks");
    people();
    fake.st.peer[0].they_ready = SB_R_THEY_ASKED;
    online();
    shot("ask");
    world("an invite, a guest");
    people();
    room(0, 2, 2, k_fast, 4, 0);
    fake_room(2, SB_RF_INVITED, DH, 2, N("PETE"), 4);
    online();
    shot("ask-invite");
    CHECK(P.screen == PANEL_S_ASK && row("You leave ") == 1, "the prompt");
    CHECK(strlen(P.row[1].text) == strlen("You leave 's room") + strlen(N("FARKUS")), "whole: '%s'", P.row[1].text);
    world("an invite, a host");
    people();
    room(1, 2, 1, k_fast, 4, 0);
    fake_room(2, SB_RF_INVITED, DH, 2, N("PETE"), 4);
    online();
    shot("ask-invite-host");
    CHECK(row("You'll leave your room") == 1, "'%s'", P.row[1].text);
    world("a seat asked for");
    people();
    room(1, 2, 2, k_fast, 4, 0);
    fake.room.row[1].flags |= SB_M_WANTS;
    fake.room.row[1].req = 0;
    fake_rooms_changed();
    online();
    shot("ask-seat");
    world("players that did not load");
    people();
    room(1, 10, 10, k_fast, 4, 0);
    phase(SB_PH_WAITING, 10, 150);
    online();
    shot("ask-late");
    CHECK(P.screen == PANEL_S_ASK, "asked");
    if (!g_list) CHECK(s_lroom && s_lr.dl == PANEL_LDL_ACTS && s_lr.n_opt == 3, "in Aether's look: %d", s_lr.dl);

    world("the name");
    online();
    panel_rename(&P);
    shot("name");
    CHECK(!g_wide || strlen(P.edit) == 12, "'%s'", P.edit);
    P.key = PANEL_KEY_DONE;
    shot("name-done");
}

static void lobby_pages(void)
{
    static const struct { const char* name; uint32_t caps; uint8_t flags, taken, seats; } k[] = {
        { "older", 0, 0, 3, 12 }, { "free", SB_CAP_ROOM_SEATS, 0, 3, 4 }, { "full", SB_CAP_ROOM_SEATS, 0, 10, 10 },
        { "playing", SB_CAP_ROOM_SEATS, SB_RF_PLAYING, 10, 10 }, { "private", SB_CAP_ROOM_SEATS, SB_RF_PRIVATE, 1, 4 },
        { "invited", SB_CAP_ROOM_SEATS, SB_RF_INVITED, 1, 4 }, { "none", SB_CAP_ROOM_SEATS, 0, 0, 0 } };
    char t[64];
    world("an empty lobby");
    fake.st.lobby = SB_LB_LOOKING;
    online();
    shot("lobby-empty");
    for (unsigned i = 0; i < sizeof(k) / sizeof(k[0]); i++) {
        world(k[i].name);
        people();
        for (int r = 1; r < 6; r++) {
            sb_room_entry_t* e = fake_room((uint8_t)r, r == 1 ? k[i].flags : 0, BM, k[i].seats, N("ANNA"), (uint8_t)r);
            e->taken = e->members = k[i].taken;
            e->n_idx = 3; e->idx[0] = 1; e->idx[1] = 2; e->idx[2] = 6;
        }
        sbc_helper_caps |= k[i].caps;
        fake_rooms_changed();
        online();
        if (P.screen == PANEL_S_ASK) press(PANEL_B);
        snprintf(t, sizeof(t), "lobby-%s", k[i].name);
        shot(t);
        for (int r = 0; r < P.n; r++) if (P.row[r].text[0] == ' ' && strstr(P.row[r].text, "'s room")) { P.sel = r; break; }
        press(PANEL_A);
        snprintf(t, sizeof(t), "join-%s", k[i].name);
        shot(t);
        CHECK(P.screen == PANEL_S_RJOIN, "the question: %d", P.screen);
    }
    world("the lobby's news");
    people();
    room(1, 2, 1, k_fast, 4, 0);
    snprintf(t, sizeof(t), "%s needs 2 players", g_wide ? "wWWWWWWWWWWWWWWWWWWWW" : "GUARDIAN HEROES");
    news(t);
    online();
    press(g_list ? PANEL_B : PANEL_C);
    shot("lobby-news");
    CHECK(P.screen == PANEL_S_LOBBY && (g_list || says("needs 2 players")), "the lobby keeps the news' end");
}

/* Our room at rest: every number of seats, quick and slow lines. */
static void rooms(void)
{
    static const uint8_t seats[] = { 2, 3, 4, 6, 7, 10, 12 };
    char t[64];
    for (unsigned i = 0; i < sizeof(seats); i++)
        for (int k = 0; k < 8; k++) {                    /* 6, 7: an older helper's, no tags */
            snprintf(t, sizeof(t), "room-%d-%s-%s", seats[i], k & 1 ? "host" : "guest", k < 2 ? "fast" : k < 4 ? "slow" : k < 6 ? "unknown" : "untagged");
            world(t);
            people();
            room(k & 1, seats[i], seats[i], k < 2 || k > 5 ? k_fast : k_slow, k < 2 || k > 5 ? 4 : k < 4 ? 5 : 0, seats[i] == 10 ? 4 : 1);
            if (k < 6) sbc_helper_caps |= SB_CAP_LINKS;
            fake.room.ping_max = (uint16_t[]){ 0, 300, 150, 0, 200, 0, 0, 0 }[k];
            for (int m = 0; m < fake.room.n && k < 6; m++) fake.room.row[m].conn = (uint8_t[]){ 9, 2, 3, 4, 1 }[(m + k) % 5];
            online();
            if (!g_list && k < 6) {
                panel_draw(&P, &screen_ops);
                CHECK(says("28k") || says("14k") || says("WiFi") || says("MSTR"), "how the players are connected");
                CHECK(says("PING LIMIT") && says((const char*[]){ "Off", "300 ms", "150 ms", "Off", "200 ms", "Off" }[k]), "the ping limit");
            }
            CHECK(P.screen == PANEL_S_ROOM, "our room: %d", P.screen);
            shot(t);
            CHECK(g_list || (!g_px[70][198].group && !g_px[70][199].group && g_px[70][200].group), "SAVE keeps clear of ROOM");
            if (g_wide || g_list || (k > 1 && k < 6)) continue;
            /* six letters beside the bars, whatever the seat; nobody else's name is longer */
            panel_draw(&P, &screen_ops);
            CHECK(!seat_cuts(), "%d names are cut", seat_cuts());
        }
}

static void room_states(void)
{
    static const uint8_t secs[] = { 45, 100, 150 };
    char t[64];
    world("the popup");
    people();
    room(1, 2, 2, k_fast, 4, 4);
    online();
    if (!g_list) {
        press(PANEL_DOWN); press(PANEL_A);
        shot("popup");
        CHECK(s_lr.dl == PANEL_LDL_ACTS && s_lr.n_opt == 4, "four choices: %d", s_lr.n_opt);
        press(PANEL_A);
        shot("move");
        press(PANEL_B); press(PANEL_B);
        shot("leave-host");
        for (int hosting = 0; hosting < 2; hosting++) {
            world("the count");
            people();
            room(hosting, 10, 10, k_fast, 4, 0);
            sbc_room_secs = 5;
            online();
            shot(hosting ? "count-host" : "count-guest");
            CHECK(s_lr.dl == PANEL_LDL_COUNT, "the count: %d", s_lr.dl);
            if (hosting) continue;
            press(PANEL_B);
            shot("count-leave");
            CHECK(s_lr.dl == PANEL_LDL_LEAVE && s_lr.dl_sel == 1, "B asks at once, on Stay: %d", s_lr.dl);
            press(PANEL_LEFT); press(PANEL_A);
            CHECK(strstr(fake.log, "do 3 0 0;") != 0, "Leave leaves: %s", fake.log);
        }
    } else {
        for (int k = 0; k < P.n; k++) if (P.row[k].text[0] == ' ' && P.row[k].text[1] == 'P') { P.sel = k + 1; break; }
        press(PANEL_A);
        shot("member");
        CHECK(P.screen == PANEL_S_MEMBER && row("Move to P1 (swap ") >= 0, "the member's page: %d", P.screen);
        world("a swap past P9");
        people();
        room(1, 12, 12, k_fast, 4, 0);
        online();
        P.sel_member = 1;
        P.screen = PANEL_S_MEMBER;
        (void)poll();
        P.sel = 10;
        shot("member-12");
        snprintf(t, sizeof(t), "Move to P12 (swap %s)", N("ZOE"));
        CHECK(row(t) >= 0, "no '%s'", t);
        world("every seat");
        people();
        room(1, 10, 10, k_slow, 5, 4);
        online();
        choose("+ Show every seat");
        shot("room-expanded");
        for (int i = 0; i < 30; i++) press(PANEL_DOWN);
        shot("room-scrolled");
        world("the games");
        people();
        room(1, 2, 2, k_fast, 4, 0);
        online();
        choose("Game: ");
        shot("room-games");
        press(PANEL_B); press(PANEL_B);
        choose("Games");
        shot("games");
    }
    for (unsigned i = 0; i < 3; i++) {
        for (int hosting = 0; hosting < 2; hosting++) {
            static const struct { const char* name; int ph; } k[] = {
                { "loading", SB_PH_LOADING }, { "waiting", SB_PH_WAITING }, { "playing", SB_PH_PLAYING } };
            for (int j = 0; j < 3; j++) {
                snprintf(t, sizeof(t), "%s-%s-%d", k[j].name, hosting ? "host" : "guest", secs[i]);
                world(t);
                people();
                room(hosting, 3, 3, k_fast, 4, 4);
                phase(k[j].ph, 2, secs[i]);
                if (j == 2) for (int q = 0; q < 2; q++) fake.st.peer[q].where = SB_W_WITH_OTHER;
                online();
                if (P.screen == PANEL_S_ASK) press(PANEL_B);
                shot(t);
                if (!g_list && j < 2) continue;                         /* that line has no count */
                char want[16];
                int at = -1;
                snprintf(want, sizeof(want), j == 2 ? "(%d s)" : "  %d s", secs[i]);
                for (int r = 0; r < P.n && at < 0; r++) if (strstr(P.row[r].text, want)) at = r;
                if (!g_list) at = says(want) ? 0 : -1;
                CHECK(at >= 0 && at < 4, "'%s' stands on the page whole", want);
            }
        }
    }
    world("a watcher while a game is on");
    people();
    room(0, 2, 1, k_fast, 4, 0);
    fake_member(0, SB_SEAT_NONE, 0, N("MIKA"));
    phase(SB_PH_PLAYING, 0, 150);
    online();
    shot("watching");
    world("the room's news");
    people();
    room(1, 2, 1, k_fast, 4, 0);
    news(g_wide ? "wWWWWWWWWWWWWWWWWWWWW needs 2 players" : "GUARDIAN HEROES needs 2 players");
    online();
    shot("news");
    CHECK(g_list || says("needs 2 players"), "the news keeps its end");
}

int main(int argc, char** argv)
{
    static char full[SB_VER_FULL], mid[SB_VER_MID];
    g_dir = argc > 1 ? argv[1] : 0;
    sb_version_lines("1A2B3C", "261224", full, mid);
    screen_version(full, mid);
    screen_live("SATURN BOMBERMAN");
    screen_init();
    for (g_list = 0; g_list < 2; g_list++)
        for (g_wide = 0; g_wide < 2; g_wide++) {
            if (!g_list) cards();
            windows();
            lobby_pages();
            rooms();
            room_states();
        }
    printf("%d screens\n", g_screens);
    printf("test_pages: %d checks, %d failed\n", checks, fails);
    return fails != 0;
}
