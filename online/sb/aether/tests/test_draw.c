/* The switchboard image's pages as pixels: panel.c on fake_sbc.c, drawn by aether/screen.c into the saturn-vdp1 host model.
 * Build and run: aether/tests/draw.sh. */

#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include <saturn_vdp1/host.h>

#define SCREEN_HOST 1
static saturn_vdp1_host_t g_v1;
static uint16_t g_v2[0x80000 / 2], g_cram[0x800], g_regs[0x200], g_scratch;

static volatile uint16_t* hreg(uint32_t a)
{
    return a >= 0x25F80000u && a < 0x25F80200u ? &g_regs[(a - 0x25F80000u) / 2] : &g_scratch;
}
#define R16(a)        (*hreg(a))
#define VDP1_VRAM     ((uintptr_t)g_v1.vram)
#define VDP1_EDSR     2u
#define VDP2_VRAM     ((uintptr_t)g_v2)
#define VDP2_CRAM     ((uintptr_t)g_cram)
#define VDP2_REG(off) g_regs[(off) / 2]
#define VDP1_PAL()    saturn_vdp1_host_install(&g_v1)
#include "screen.c"

#include "fake_sbc.h"

#define BM   0xBEA659FFu
#define WIDE "WWWWWWWWWWWW"

static int fails, checks;
#define CHECK(c, ...) do { checks++; if (!(c)) { fails++; printf("FAIL %s:%d: ", __FILE__, __LINE__); \
                           printf(__VA_ARGS__); printf("\n"); } } while (0)

static uint16_t g_fb[224][320];
static panel_host_t host = { 0, 0, 0, 0, " None", "SATURN ONLINE", 0, 0, 0, 2, 0, 0, 0, BM, 0 };
static panel_t P;

static void render(void)
{
    memset(g_fb, 0, sizeof(g_fb));
    saturn_vdp1_host_render(&g_v1, &g_fb[0][0], 320, 224);
}

/* ---- the button bar ---- */

/* The bar alone; its last pixel that is not the band. */
static int bar(const panel_hint_t* h, int n)
{
    int last = -1;
    list_begin();
    hintbar(h, n);
    list_end();
    render();
    for (int y = 199; y <= 217; y++)
        for (int x = 0; x < 320; x++)
            if (g_fb[y][x] != g_fb[199][0] && x > last) last = x;
    return last;
}

static void test_badges(void)
{
    static const char k_name[] = "ABCXYZRS";
    static const uint8_t k_key[] = { PANEL_KEY_B, PANEL_KEY_C, PANEL_KEY_X, PANEL_KEY_Y };
    for (int tone = PANEL_TONE_PLAIN; tone <= PANEL_TONE_DIM; tone++) {
        uint16_t a[11][12];
        panel_hint_t h = { PANEL_KEY_A, (uint8_t)tone, "I" };
        (void)bar(&h, 1);
        for (int y = 0; y < 11; y++) memcpy(a[y], &g_fb[203 + y][8], sizeof(a[y]));
        for (unsigned k = 0; k < sizeof(k_key); k++) {
            int rim = 0, letter = 0, ink = 0;
            h.key = k_key[k];
            (void)bar(&h, 1);
            for (int y = 0; y < 11; y++)
                for (int x = 0; x < 12; x++) {
                    int in = y >= 2 && y <= 8 && x >= 2 && x <= 9, d = g_fb[203 + y][8 + x] != a[y][x];
                    if (in) { letter += d; ink += g_fb[203 + y][8 + x] != a[1][5]; }
                    else rim += d;
                }
            CHECK(!rim, "%c, tone %d: %d pixels of the badge's edge are not A's", k_name[h.key], tone, rim);
            CHECK(letter && ink >= 8 && ink <= 40, "%c, tone %d: no letter of its own (%d, %d)", k_name[h.key], tone, letter, ink);
        }
    }
}

static panel_hint_t g_hint[PANEL_HINTS];
static int g_n_hint;
static void keep_hints(void* u, const panel_lroom_t* r)
{
    (void)u;
    memcpy(g_hint, r->hint, sizeof(g_hint));
    g_n_hint = r->n_hint;
}

/* A full room: the cursor on every place, our seat and Ready as given; the bar's widest end, with and without C. */
static void room_bars(int hosting, int seat, int line, int ready, int* widest, int* rooms)
{
    panel_draw_t d = screen_ops;
    d.lroom = keep_hints;
    fake_reset();
    fake_rooms_on();
    fake.st.lobby = SB_LB_IN;
    fake_game(BM, SB_GAME_HERE | SB_GAME_PLAYABLE, "SATURN BOMBERMAN");
    fake_room(1, SB_RF_MINE | (hosting ? SB_RF_HOST : 0), BM, 12, WIDE, hosting ? 0 : 1);
    sb_member_t* me = fake_member(0, (uint8_t)seat, hosting ? SB_M_HOST : 0, WIDE);
    me->line = (uint8_t)line;
    me->ready = (uint8_t)ready;
    for (int i = 1; i < 5; i++) (void)fake_member((uint8_t)i, (uint8_t)(7 + i), i == 1 && !hosting ? SB_M_HOST : 0, WIDE);
    (void)fake_member(5, SB_SEAT_NONE, 0, WIDE);
    fake.room.used = 12;
    fake.room.dmode = SB_DM_ADAPTIVE;
    fake.room.n_ready = (uint8_t)fake.room.n;
    panel_init(&P, &host);
    panel_set_online(&P, 1, 0, WIDE);
    (void)panel_poll(&P);
    for (int i = 0; i < P.n; i++) {
        P.sel = i;
        g_n_hint = 0;
        panel_draw(&P, &d);
        CHECK(g_n_hint > 0, "row %d: the room's bar", i);
        int end = bar(g_hint, g_n_hint), c = 0;
        for (int k = 0; k < g_n_hint; k++) c |= g_hint[k].key == PANEL_KEY_C;
        if (end > *widest) *widest = end;
        if (c && end > *rooms) *rooms = end;
        CHECK(end <= 311, "row %d: the bar of %d ends at %d", i, g_n_hint, end);
    }
}

static void test_bar_fits(void)
{
    int widest = -1, rooms = -1;
    for (int hosting = 0; hosting < 2; hosting++)
        for (int ready = 0; ready < 2; ready++) {
            room_bars(hosting, 0, 0, ready, &widest, &rooms);
            room_bars(hosting, SB_SEAT_NONE, 0, ready, &widest, &rooms);
            room_bars(hosting, SB_SEAT_NONE, 1, ready, &widest, &rooms);
        }
    CHECK(rooms > 0, "no bar with C");
    printf("the button bar ends at x %d at most, with C at %d\n", widest, rooms);
}

/* ---- the disc's own page (not on a call): the 8x8 window ---- */

/* The character cell at column c of the page's row r, with the line under it, as in cell (c2, r2)? */
static int same_cell(int c, int r, int c2, int r2)
{
    int same = 1;
    for (int y = 0; y < PANEL_LIST_PITCH; y++)
        for (int x = 0; x < 8; x++)
            same &= g_fb[PANEL_LIST_Y + PANEL_LIST_PITCH * r + y][PANEL_LIST_X + 8 * c + x] ==
                    g_fb[PANEL_LIST_Y + PANEL_LIST_PITCH * r2 + y][PANEL_LIST_X + 8 * c2 + x];
    return same;
}

/* status on the page's first row, each character against the same one on the third row: the alphabet, a piece at a time. */
static void own_page(const char* status, const char* name)
{
    static const char* const k_abc[] = { " 'ABCDEFGHIJKLMNOPQRSTUVWXYZ", " 0123456789abcdefghijklmnopqr", " stuvwxyz.,:!?()-" };
    int n = (int)strlen(status), found = 0, edge = 0;
    for (int k = 0; k < 3; k++) {
        const char* calls[1] = { k_abc[k] };
        host.offline_rows = calls;
        host.n_offline_rows = 1;
        panel_init(&P, &host);
        panel_set_online(&P, 0, status, name);
        panel_draw(&P, &screen_ops);
        render();
        for (int i = 0; i < n; i++) {
            const char* at = strchr(k_abc[k], status[i]);
            if (!at || (status[i] == ' ' && k)) continue;
            found++;
            CHECK(same_cell(i, 0, (int)(at - k_abc[k]), 2), "'%s': character %d, '%c', is not on the page", status, i + 1, status[i]);
        }
        for (int y = PANEL_WIN_Y; y < PANEL_WIN_Y + PANEL_WIN_H; y++)
            edge += g_fb[y][PANEL_WIN_X + PANEL_WIN_W - 1] != g_fb[PANEL_WIN_Y + 40][PANEL_WIN_X + PANEL_WIN_W - 1] ||
                    g_fb[y][PANEL_WIN_X + PANEL_WIN_W] != 0;
    }
    CHECK(found == n, "'%s': %d of %d characters looked for", status, found, n);
    CHECK(edge <= 3 * 2, "'%s': over the window's edge (%d)", status, edge);
}

static void test_own_page(void)
{
    static const char* const k_line[] = { "Your DreamPi or PC didn't answer", "Couldn't join the lobby", "No helper answered on 7926",
                                          "This helper has no lobby", "The call to the helper ended",
                                          "A line of exactly 31 characters", "One of 33 fills the window's row." };
    for (unsigned i = 0; i < sizeof(k_line) / sizeof(k_line[0]); i++) {
        own_page(k_line[i], 0);
        own_page(k_line[i], WIDE);
    }
}

/* ---- the rooms and the join question with the helper's own seats ---- */

/* The small face's texts cut (an ellipsis) with their baseline's row in y0..y1 of the page just drawn. */
static int cut_in(int y0, int y1)
{
    uint16_t at = (uint16_t)((s_tex_face[F_SMALL] + 8u * s_goff[F_SMALL][glyph(0x80)]) >> 3);
    int n = 0;
    for (uint32_t i = 0; i < s_slot; i++) {
        const uint16_t* d = &g_v1.vram[i * (SATURN_VDP1_HW_CMD_BYTES / 2u)];
        n += d[0] == SATURN_VDP1_HW_CMD_SPRITE && d[4] == at && (int16_t)d[7] >= y0 && (int16_t)d[7] <= y1;
    }
    return n;
}

static void lobby_up(uint32_t caps, uint8_t flags, uint8_t taken, uint8_t seats, const char* host_name)
{
    fake_reset();
    fake_rooms_on();
    sbc_helper_caps |= caps;
    fake.st.lobby = SB_LB_IN;
    host.offline_rows = 0;
    host.n_offline_rows = 0;
    fake_game(BM, SB_GAME_HERE | SB_GAME_PLAYABLE, "SATURN BOMBERMAN");
    fake_peer(1, host_name, SB_W_MENU, BM);
    sb_room_entry_t* e = fake_room(1, flags, BM, seats, host_name, 1);
    e->taken = e->members = taken;
    panel_init(&P, &host);
    panel_set_online(&P, 1, 0, "FARKUS");
    (void)panel_poll(&P);
    panel_draw(&P, &screen_ops);
}

static void test_told_seats(void)
{
    static const struct { uint8_t flags, taken, seats; } k[] = { { 0, 9, 10 }, { 0, 10, 10 }, { 0, 3, 4 }, { 0, 4, 4 },
        { SB_RF_PLAYING, 10, 10 }, { SB_RF_PRIVATE, 10, 10 } };
    for (unsigned i = 0; i < sizeof(k) / sizeof(k[0]); i++) {
        lobby_up(SB_CAP_ROOM_SEATS, k[i].flags, k[i].taken, k[i].seats, WIDE);
        CHECK(k[i].flags & SB_RF_PLAYING || !cut_in(100, 115), "%d/%d: the room's second line is cut", k[i].taken, k[i].seats);
        (void)panel_input(&P, PANEL_DOWN);
        (void)panel_input(&P, PANEL_A);
        panel_draw(&P, &screen_ops);
        CHECK(s_ll.dl && s_ll.dl_seats, "%d/%d: the question has its line", k[i].taken, k[i].seats);
        CHECK(!cut_in(82, 95), "%d/%d: '%s' is cut", k[i].taken, k[i].seats, s_ll.dl_seats);
    }
    lobby_up(SB_CAP_ROOM_SEATS, SB_RF_PLAYING, 10, 10, "ANNA");
    CHECK(!cut_in(100, 115), "10/10 and playing beside an everyday name");
    lobby_up(0, 0, 10, 12, WIDE);
    CHECK(cut_in(100, 115) == 1, "the check sees a cut line: an older helper's '10 in room' beside the widest name");
}

/* the scaled sprites on the screen: only the game's cover is one */
static int covers(int* w, int* h)
{
    int n = 0;
    for (int i = 0; i < (int)s_slot; i++) {
        const uint16_t* d = &g_v1.vram[i * (SATURN_VDP1_HW_CMD_BYTES / 2u)];
        if ((d[0] & 15u) != 1u || (d[0] & 0x4000u)) continue;
        n++;
        *w = (int16_t)d[10] - (int16_t)d[6] + 1;
        *h = (int16_t)d[11] - (int16_t)d[7] + 1;
        CHECK((int16_t)d[6] >= CARD_X && (int16_t)d[10] < CARD_X + CARD_W, "the cover is in the card");
    }
    return n;
}

/* A game that starts or loads shows its cover on the card; nothing else on a card does. */
static void test_card_cover(void)
{
    static const struct { const char* says; int n; } k[] = {
        { "Starting with FARKUS", 1 }, { "Starting BOMBERMAN with WWWWWWWWWWWW", 1 }, { "Loading THREE DIRTY DWARVES...", 1 },
        { "Joining the game", 0 }, { "Back to Aether...", 0 } };
    int w = 0, h = 0;
    for (int tall = 0; tall < 2; tall++)
        for (unsigned i = 0; i < sizeof(k) / sizeof(k[0]); i++) {
            panel_init(&P, &host);
            screen_cover_use(screen_cover_vram(), tall ? 128 : 160, tall ? 200 : 160);
            panel_busy(&P, k[i].says);
            panel_draw(&P, &screen_ops);
            render();
            CHECK(covers(&w, &h) == k[i].n, "'%s': %d covers", k[i].says, covers(&w, &h));
            if (k[i].n) CHECK(h == 72 && w == (tall ? 46 : 72), "'%s': the cover is %dx%d", k[i].says, w, h);
            screen_cover_use(0, 0, 0);
            panel_draw(&P, &screen_ops);
            render();
            CHECK(!covers(&w, &h), "'%s': a cover on a disc without one", k[i].says);
        }
    screen_cover_use(screen_cover_vram(), 160, 160);
    panel_init(&P, &host);
    panel_message(&P, "Online", "The disc did not load. Put it in.");
    panel_draw(&P, &screen_ops);
    render();
    CHECK(!covers(&w, &h), "a message has no cover");
    screen_cover_use(0, 0, 0);
}

int main(void)
{
    screen_init();
    test_told_seats();
    test_badges();
    test_bar_fits();
    test_own_page();
    test_card_cover();
    printf("test_draw: %d checks, %d failed\n", checks, fails);
    return fails != 0;
}
