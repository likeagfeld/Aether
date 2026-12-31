/* A game disc's pages changed, faded and switched off against the clock (pages.h): with SB_TWO_LISTS VDP1 never has a
 * half-written page. lists.sh builds it with and without. Arguments: a file for what screen_off() leaves behind, and "off"
 * for that alone. */

#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include <saturn_vdp1/host.h>

#include "vdptime.h"

#define SCREEN_HOST 1
static saturn_vdp1_host_t g_v1;
static uint16_t g_v2[0x80000 / 2], g_cram[0x800], g_regs[0x200], g_v1regs[16], g_tvstat, g_scratch;

static volatile uint16_t* hreg(uint32_t a)
{
    if (a == 0x25F80004u) { g_tvstat = vt_tvstat(); return &g_tvstat; }
    if (a >= 0x25F80000u && a < 0x25F80200u) return &g_regs[(a - 0x25F80000u) / 2];
    if (a >= 0x25D00000u && a < 0x25D00020u) return &g_v1regs[(a - 0x25D00000u) / 2];
    return &g_scratch;
}
#define R16(a)        (*hreg(a))
#define VDP1_VRAM     ((uintptr_t)g_v1.vram)
#define VDP1_EDSR     vt_edsr()
#define VDP2_VRAM     ((uintptr_t)g_v2)
#define VDP2_CRAM     ((uintptr_t)g_cram)
#define VDP2_REG(off) g_regs[(off) / 2]
#define VDP1_PAL()    saturn_vdp1_host_install(&g_v1)
#include "../screen.c"

#include "fake_sbc.h"

#define BM 0xBEA659FFu
#define DH 0xFE60B651u

static int checks, fails;
static const char* g_scene = "";
#define CHECK(c, ...) do { checks++; if (!(c)) { fails++; printf("FAIL %s:%d %s: ", __FILE__, __LINE__, g_scene); \
                           printf(__VA_ARGS__); printf("\n"); } } while (0)

static panel_host_t host = { 0, 0, 0, 0, " None", "SATURN ONLINE", 0, 0, 0, 2, 0, 0, 0, BM, 0 };
static panel_t P;
#include "pages.h"

/* ---- the pages: a Lite disc's (its own game's rooms), then the whole panel's in the 8x8 window ---- */

static void up(void) { panel_init(&P, &host); panel_set_online(&P, 1, 0, "FARKUS"); (void)panel_poll(&P); }
static void press(unsigned b) { (void)panel_input(&P, b); (void)panel_poll(&P); }

static void world(int lite)
{
    fake_reset();
    fake_rooms_on();
    sbc_helper_caps |= SB_CAP_PINGS;
    host.only_game = lite ? BM : 0;
    fake.st.lobby = SB_LB_IN;
    fake_game(BM, SB_GAME_HERE | SB_GAME_PLAYABLE, "SATURN BOMBERMAN");
    fake_game(DH, SB_GAME_HERE | SB_GAME_PLAYABLE, "DIE HARD ARCADE");
    static const char* const names[8] = { "RT12", "KAZ", "ANNA", "PETE", "YUKI", "SAM", "LEO", "WWWWWWWWWWWW" };
    for (int i = 0; i < 8; i++) fake_peer((uint8_t)(i + 1), names[i], SB_W_MENU, i & 1 ? BM : 0)->ping = (uint16_t)(20 + 31 * i);
}

static void room(int lite, int hosting, int players)
{
    world(lite);
    fake_room(1, SB_RF_MINE | (hosting ? SB_RF_HOST : 0), BM, 10, hosting ? "FARKUS" : "RT12", hosting ? 0 : 1);
    for (int i = 0; i < players; i++) {
        uint8_t idx = (uint8_t)(hosting ? i : i == 1 ? 0 : i ? i : 1);
        fake_member(idx, (uint8_t)i, i ? 0 : SB_M_HOST, idx ? fake.st.peer[idx - 1].name : "FARKUS")->ping = (uint16_t)(24 * i);
    }
    if (players > 5) { fake_member(7, SB_SEAT_NONE, 0, "LEO")->line = 1; fake_member(8, SB_SEAT_NONE, 0, "WWWWWWWWWWWW"); }
    fake.room.used = 10;
    fake.room.dmode = SB_DM_ADAPTIVE;
    fake.room.n_ready = (uint8_t)fake.room.n;
    up();
}

static void scenes(void)
{
    char t[40];
    room(1, 1, 1);  keep_view("lite room, alone");
    press(PANEL_RIGHT); press(PANEL_LEFT); keep_view("lite room, back on P1");
    press(PANEL_B); keep_view("lite leave question");
    room(1, 1, 2);  press(PANEL_RIGHT); keep_view("lite room, on P2");
    press(PANEL_LEFT); keep_view("lite room, on P1 of two");
    press(PANEL_RIGHT); press(PANEL_A); keep_view("lite member pop-up");
    press(PANEL_B); press(PANEL_X); keep_view("lite invite");
    room(1, 1, 7);  keep_view("lite room, full");
    room(1, 0, 7);  keep_view("lite room, guest");
    press(PANEL_C); keep_view("lite rooms list from the room");
    sbc_room_secs = 4; (void)panel_poll(&P); keep_view("lite countdown");
    world(1); up(); keep_view("lite lobby, no rooms");
    fake_room(1, 0, BM, 10, "WWWWWWWWWWWW", 8)->taken = 2; (void)panel_poll(&P); keep_view("lite lobby, a room");
    press(PANEL_DOWN); press(PANEL_A); keep_view("lite join pop-up");
    world(1); up(); press(PANEL_DOWN); press(PANEL_A); keep_view("lite players");
    press(PANEL_A); keep_view("lite one player");
    world(1); up(); press(PANEL_UP); press(PANEL_A); keep_view("lite more");
    press(PANEL_A); keep_view("lite name keyboard");
    press(PANEL_X); press(PANEL_DOWN); press(PANEL_A); keep_view("lite go offline");
    room(1, 1, 2);
    screen_cover_use(screen_cover_vram(), 160, 160); keep_view("lite room, its cover");
    screen_cover_use(0, 0, 0);
    room(0, 1, 7);  keep_view("whole room");
    press(PANEL_DOWN); keep_view("whole room, next row");
    room(0, 0, 3);  keep_view("whole room, guest");
    world(0); up(); keep_view("whole lobby");
    press(PANEL_DOWN); press(PANEL_A); keep_view("whole second page");
    world(0); up(); press(PANEL_UP); press(PANEL_A); keep_view("whole more");
    world(0); fake.st.peer[0].they_ready = SB_R_THEY_ASKED; up(); keep_view("whole ask");
    panel_init(&P, &host); panel_set_online(&P, 0, "The call to the helper ended", 0); keep_view("whole not connected");
    static const char* const cap[4] = { "Looking for the modem\x80", "Calling your DreamPi or PC\x80", "Starting with WWWWWWWWWWWW",
                                        "Loading THREE DIRTY DWARVES..." };
    for (int i = 0; i < 4; i++) {
        panel_init(&P, &host);
        panel_busy(&P, cap[i]);
        snprintf(t, sizeof(t), "card %d", i);
        keep_view(t);
    }
    panel_message(&P, "Online", "The game is starting. Cancel the start first, then pick another game and wait for all.");
    keep_view("card message");
    CHECK(P.screen == PANEL_S_MESSAGE, "the message is up");
}

static int kept_as_list(const char* name)           /* drawn by end_list or end_room */
{
    page(view(name));
    return !s_has_card && !s_lroom && !s_llobby && !s_lname;
}

/* ---- the scenes against the clock ---- */

static void fades(void)
{
    static const char* const next[2] = { "lite room, full", "card 1" };
    static const int k_hold[3] = { 0, 1, 5 };
    speed(9);
    memset(&g_c, 0, sizeof(g_c));
    for (int at = 0; at < 14; at++)
        for (int k = 0; k < 2; k++) {                /* a page over a card on its way up from black, then on its way down */
            vt.drawn = vt.shown = 0;
            screen_init();
            vt_start(&g_v1);
            memset(g_page, 0, sizeof(g_page));
            vt.drawn = drawn;
            vt.shown = shown;
            page(view("card 0"));
            CHECK(level() == 0, "the first card starts from black: %d", level());
            clock_for(at * VT_FIELD + dice(VT_FIELD));
            page(view(next[k]));
            clock_for(16 * VT_FIELD);
            CHECK(level() == 256, "lit in the end: %d", level());
            page(view("card 2"));
            if (dice(2)) clock_for(4 * VT_FIELD);
            screen_fade_out();
            clock_for((at + 9) * VT_FIELD + dice(VT_FIELD));
            page(view(next[k]));
            clock_for(16 * VT_FIELD);
            CHECK(level() == 256 && g_page[g_n & 7].pic == vt.now, "%d fields, then %s: lit again: %d", at + 9, next[k], level());
        }
    whole("fades");

    lit(view("card 2"));                             /* the start's own: the card, then black at once called for */
    page(view("card 2"));
    screen_fade_out();
    clock_for(24 * VT_FIELD);
    CHECK(level() == 0 && s_blank > 2, "black, and both buffers empty, 24 fields later: %d, %u", level(), (unsigned)s_blank);
    page(view("card 1"));
    clock_for(20 * VT_FIELD);
    CHECK(level() == 256 && !s_blank, "a card after it");
    for (int i = 0; i < 12; i++) {                   /* another page while it still stands lit: a card fades on, a list stays */
        page(view("card 2"));
        if (i < 6) clock_for(15 * VT_FIELD);
        screen_fade_out();
        clock_for(k_hold[i / 2 % 3] * VT_FIELD);
        page(view(i & 1 ? "lite lobby, a room" : "card 1"));
        clock_for(28 * VT_FIELD);
        CHECK(level() == (i & 1 ? 256 : 0), "%d fields into it: %d", k_hold[i / 2 % 3], level());
        page(view("lite lobby, a room"));
        clock_for(3 * VT_FIELD);
    }
    whole("a start's fade");

    lit(view("card 2"));
    screen_fade_out();
    clock_for(30 * VT_FIELD);
    for (int i = 0; i < 6; i++) { page(view("lite room, full")); clock_for(VT_FIELD); }
    CHECK(level() == 256, "a list drawn again every field comes out of the dark: %d", level());
    whole("a list every field");
}

/* While the screen goes off: the gradient never stands without its page. */
static int s_bare, s_lit, s_up;                      /* s_up: the page has been on the screen */
static uint64_t s_none;
static void going(uint64_t picture)
{
    int black = 1, hidden = !(g_regs[0xF0 / 2] | g_regs[0xF2 / 2] | g_regs[0xF4 / 2] | g_regs[0xF6 / 2]);
    for (int i = 0; i < 224; i++) black = black && !g_v2[BACK_TAB / 2 + i];
    if (picture != s_none) s_up = 1;
    s_bare += s_up && (hidden || picture == s_none) && !black && level() != 0;
    s_lit += !hidden && picture != s_none && black;
}

/* What a game is given: the registers, the head of the list, and no picture in either buffer. With each page's picture
 * before it, which must be the one list's too. */
static void off(FILE* f)
{
    uint64_t empty;
    vt.drawn = vt.shown = 0;
    screen_init();
    vt_start(&g_v1);
    vt_page_begin();
    empty = vt.was;
    vt_page_end();
    speed(9);
    for (int i = 0; i < 3 * g_views; i++) {
        g_scene = g_view[i % g_views].name;
        s_nlc = 0;                                   /* the one list's cards never do: a second one's last line is miscoloured */
        page(&g_view[i % g_views]);
        if (f) fprintf(f, "\n%s: picture %016llX", g_scene, (unsigned long long)vt.now);
        if (i >= g_views) clock_for(dice(3 * VT_FIELD));
        if (i >= 2 * g_views) { screen_fade_out(); clock_for(dice(30 * VT_FIELD)); }
        s_none = empty;
        s_bare = s_lit = 0;
        s_up = vt_on_screen() != empty;
        vt.shown = going;
        screen_off();
        vt_pass(VT_FIELD - (int)(vt_now() % VT_FIELD) + 2 * VT_LINE);
        CHECK(vt_on_screen() == empty && vt_drawn_last() == empty, "a page is left in a frame buffer");
        CHECK(!s_on, "the card goes on");
        CHECK(!s_bare && !s_lit, "%d views of the bare gradient, %d of a page on black", s_bare, s_lit);
        for (int k = 0; k < 224; k++) CHECK(!g_v2[BACK_TAB / 2 + k], "line %d is not black", k);
        vt.shown = 0;
        clock_for(3 * VT_FIELD);
        for (int k = 0; f && k < 0x200; k++) fprintf(f, "%s%04X", k & 31 ? " " : "\n", g_regs[k]);
        for (int k = 0; f && k < 16; k++) fprintf(f, "%s%04X", k ? " " : "\n", g_v1regs[k]);
        for (int k = 0; f && k < 32; k++) fprintf(f, "%s%04X", k & 15 ? " " : "\n", g_v1.vram[k]);
        screen_init();
        vt_page_begin();
        vt_page_end();
    }
}

/* A page with too much on it loses its end, never another page's memory. */
static void too_much(void)
{
    lit(view("lite room, full"));
    vt_page_begin();
    list_begin();
    for (uint32_t i = 0; i < 3000; i++) { cmd_rect((int)(i % 300), (int)(i % 200), 4, 4, (uint16_t)(0x8000u | i)); (void)lut_ramp(i, ~i); }
    list_end();
    vt_page_end();
    g_scene = "3000 commands and tables";
    CHECK(!vt.torn && !vt.strays && !vt.left && vt.live == 1 && vt.now > 1, "torn %d, strays %d, live %d", vt.torn, vt.strays, vt.live);
    g_page[++g_n & 7].pic = vt.now;
    clock_for(3 * VT_FIELD);
    page(view("lite lobby, a room"));
    clock_for(3 * VT_FIELD);
    whole("after it");
}

/* The adapter's update (updbox.h): its boxes are drawn over nothing but the list VDP1 does not read and that list's tables, so the
 * letters, the eye and a Lite disc's cover are what they were. */
static void update_boxes(void)
{
    static const struct { int kind, bar; const char *text, *hint; } box[] = {
        { PANEL_CARD_MESSAGE, -1, "Adapter update 0.1.1 is ready.", "A: Update now   B: Later" },
        { PANEL_CARD_MESSAGE, 0, "Updating the adapter. Don't switch off.", 0 },
        { PANEL_CARD_MESSAGE, 40, "Updating the adapter. Don't switch off.", 0 },
        { PANEL_CARD_MESSAGE, 100, "Updating the adapter. Don't switch off.", 0 },
        { PANEL_CARD_BUSY, -1, "Restarting the adapter", 0 },
        { PANEL_CARD_MESSAGE, -1, "The update didn't work. Going online with the current version.", 0 } };
    static uint8_t was[LUT_BASE - 0x10000u];
    const uint8_t* kept = (const uint8_t*)g_v1.vram + 0x10000u;       /* past both lists, up to their tables */
    uint64_t last = 0;
    lit(view("card 0"));
    memcpy(was, kept, sizeof(was));
    for (unsigned i = 0; i < sizeof(box) / sizeof(box[0]); i++) {
        panel_card_t c = { box[i].kind, 0, box[i].text, 0, box[i].hint };
        g_scene = box[i].text;
        vt_page_begin();
        screen_ops.begin(screen_ops.user);
        screen_bar(box[i].bar);
        screen_ops.card(screen_ops.user, &c);
        screen_ops.end(screen_ops.user);
        vt_page_end();
        CHECK(!vt.torn && !vt.strays && !vt.left && vt.now != last, "box %u: torn %d, strays %d", i, vt.torn, vt.strays);
        CHECK(!memcmp(was, kept, sizeof(was)), "box %u: the letters or the eye written over", i);
        last = vt.now;
        shows();
        clock_for(20 * VT_FIELD);
    }
    whole("the update's boxes");
}

int main(int argc, char** argv)
{
    FILE* f = argc > 1 ? fopen(argv[1], "w") : 0;
    scenes();
    vt.store_cost = 1;
    vt.draw_time = VT_FIELD / 4;
    screen_live(0);
    screen_version("Game 1A2B3C  Lobby 261222", "G1A2B3C L261222");
    screen_init();
    vt_start(&g_v1);
    g_scene = "the pages";
    CHECK(kept_as_list("whole lobby") && !s_is_room && kept_as_list("whole room") && s_is_room, "the 8x8 window and its room");
    CHECK(screen_cover_vram() + COVER_SLOT <= LUT_BASE, "the cover's place");
    if (argc < 3) {
        all_pairs(g_views);
        fades();
        too_much();
        update_boxes();
    }
    off(f);
    if (f) fclose(f);
    printf("test_lists: %d checks, %d failed\n", checks, fails);
    return fails != 0;
}
