/* Renders the switchboard image's screens on the host: panel.c on fake_sbc.c, drawn by aether/screen.c into the
 * saturn-vdp1 host model, composed over the VDP2 back screen. Writes 320x224 PPMs; aether/tests/shot.sh runs it. */

#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include <saturn_vdp1/host.h>

#define SCREEN_HOST 1
static saturn_vdp1_host_t g_v1;
static uint16_t g_v2[0x80000 / 2], g_cram[0x800], g_regs[0x200], g_scratch;

static volatile uint16_t* hreg(uint32_t a)
{
    if (a >= 0x25F80000u && a < 0x25F80200u) return &g_regs[(a - 0x25F80000u) / 2];
    return &g_scratch;
}
#define R16(a)        (*hreg(a))
#define VDP1_VRAM     ((uintptr_t)g_v1.vram)
#define VDP1_EDSR     2u
#define VDP2_VRAM     ((uintptr_t)g_v2)
#define VDP2_CRAM     ((uintptr_t)g_cram)
#define VDP2_REG(off) g_regs[(off) / 2]
#define VDP1_PAL()    saturn_vdp1_host_install(&g_v1)
#include "../screen.c"

#include "fake_sbc.h"

#define BM 0xBEA659FFu

static void save(const char* path)
{
    static uint16_t fb[320 * 224];
    FILE* f = fopen(path, "wb");
    if (!f) { perror(path); return; }
    saturn_vdp1_host_render(&g_v1, fb, 320, 224);
    fprintf(f, "P6\n320 224\n255\n");
    for (int y = 0; y < 224; y++)
        for (int x = 0; x < 320; x++) {
            uint16_t c = fb[y * 320 + x];
            if (!c) c = g_v2[(BACK_TAB + 2u * (uint32_t)y) / 2];             /* the back screen's line colour */
            else if (!(c & 0x8000u)) c = g_cram[c & 0x7FFu];                 /* a palette code */
            uint8_t rgb[3] = { (uint8_t)((c & 31) << 3), (uint8_t)(((c >> 5) & 31) << 3), (uint8_t)(((c >> 10) & 31) << 3) };
            fwrite(rgb, 1, 3, f);
        }
    fclose(f);
    printf("%s: %u commands of %u, %u lookup tables of %u, %u not drawn\n", path, s_slot, CMD_MAX, s_luts, LUT_MAX,
           g_v1.unsupported);
}

static panel_host_t host = { 0, 0, 0, 0, " None", "SATURN ONLINE", 0, 0, 0, 2, 0, 0, 0, BM, 0 };
static panel_t P;

static sb_member_t* seat(uint8_t idx, uint8_t s, uint8_t flags, const char* name, uint16_t ping)
{
    sb_member_t* m = fake_member(idx, s, flags, name);
    m->ping = ping;
    return m;
}

/* The room in Aether's own screenshot (docs/images/online-room.webp): ten seats, two in the line, two watching. */
static void room(int hosting)
{
    fake_reset();
    fake_rooms_on();
    sbc_helper_caps |= SB_CAP_PINGS;
    fake.st.lobby = SB_LB_IN;
    fake_game(BM, SB_GAME_HERE | SB_GAME_PLAYABLE, "SATURN BOMBERMAN");
    static const char* const names[10] = { "RT12", "KAZ", "ANNA", "PETE", "YUKI", "SAM", "LEO", "DAN", "IVY", "OTTO" };
    static const uint16_t pings[10] = { 24, 62, 28, 45, 140, 35, 31, 52, 49, 110 };
    fake_room(1, SB_RF_MINE | (hosting ? SB_RF_HOST : 0), BM, 10, hosting ? "FARKUS" : "RT12", hosting ? 0 : 1);
    for (int i = 0; i < 10; i++) {
        uint8_t idx = (uint8_t)(hosting && i == 0 ? 0 : i + 1);
        fake_peer(idx ? idx : 30, names[i], SB_W_MENU, BM);
        seat(idx, (uint8_t)i, i == 0 ? SB_M_HOST : 0, hosting && i == 0 ? "FARKUS" : names[i], pings[i]);
    }
    sb_member_t* m = seat(11, SB_SEAT_NONE, 0, "MAYU", 88);
    m->line = 1;
    if (!hosting) { m = seat(0, SB_SEAT_NONE, 0, "FARKUS", SB_PING_NONE); m->line = 2; }
    seat(12, SB_SEAT_NONE, 0, "TOMMY", 40);
    seat(13, SB_SEAT_NONE, 0, "NINA", 70);
    fake.room.used = 10;
    fake.room.dmode = SB_DM_ADAPTIVE;
    fake.room.n_ready = (uint8_t)fake.room.n;
    fake.room.row[2].ready = fake.room.row[5].ready = 1;
    panel_init(&P, &host);
    panel_set_online(&P, 1, 0, "FARKUS");
    (void)panel_poll(&P);
}

/* A Lite lobby: Bomberman's rooms (another game's left out), two free players. */
static void lobby(void)
{
    fake_reset();
    fake_rooms_on();
    sbc_helper_caps |= SB_CAP_PINGS;
    fake.st.lobby = SB_LB_IN;
    fake_game(BM, SB_GAME_HERE | SB_GAME_PLAYABLE, "SATURN BOMBERMAN");
    fake_game(0xFE60B651u, SB_GAME_PLAYABLE, "DIE HARD ARCADE");
    fake_peer(1, "RT12", SB_W_MENU, BM)->ping = 31;
    fake_peer(2, "KAZ", SB_W_MENU, 0)->ping = 140;
    fake_peer(3, "ANNA", SB_W_MENU, BM)->ping = 52;
    fake_peer(4, "PETE", SB_W_MENU, 0xFE60B651u);
    fake_peer(5, "YUKI", SB_W_MENU, 0)->ping = 45;
    sb_room_entry_t* e = fake_room(1, 0, BM, 10, "RT12", 1);
    e->taken = e->n_idx = 2;
    e->idx[0] = 1;
    e->idx[1] = 3;
    e = fake_room(2, 0, 0xFE60B651u, 2, "PETE", 4);
    e->taken = e->n_idx = 1;
    e->idx[0] = 4;
    fake_rooms_changed();
    host.only_game = BM;
    panel_init(&P, &host);
    panel_set_online(&P, 1, 0, "FARKUS");
    (void)panel_poll(&P);
}

static void press(unsigned b) { (void)panel_input(&P, b); (void)panel_poll(&P); }
static void shot(const char* dir, const char* name)
{
    char path[512];
    snprintf(path, sizeof(path), "%s/%s.ppm", dir, name);
    panel_draw(&P, &screen_ops);
    save(path);
}

int main(int argc, char** argv)
{
    const char* dir = argc > 1 ? argv[1] : ".";
    screen_init();
    screen_version("Game 1A2B3C  Lobby 261222", "G1A2B3C L261222");
    uint32_t at = screen_cover_vram();
    printf("cover slot: VDP1 VRAM %05X..%05X, lookup tables from %05X\n", (unsigned)at, (unsigned)(at + COVER_SLOT),
           (unsigned)LUT_BASE);
    if (at + COVER_SLOT > LUT_BASE) return 1;
    room(0);                                    /* a guest second in the line, the cursor on MAYU as Aether's shot */
    for (int i = 0; i < 6; i++) press(PANEL_DOWN);   /* P1 down the grid, the wait button, MAYU */
    shot(dir, "lite-room-guest");
    room(1);                                    /* the host: the popup on another player's seat */
    press(PANEL_RIGHT);
    shot(dir, "lite-room-host");
    press(PANEL_A);
    shot(dir, "lite-room-popup");
    press(PANEL_B);
    press(PANEL_B);
    shot(dir, "lite-room-leave");
    host.only_game = BM;
    panel_rename(&P);
    shot(dir, "lite-name");
    {   /* a filled COVER.BIN: a 160x160 test card in the slot (the Card Manager's fill), drawn in the room */
        uint8_t* v = (uint8_t*)g_v1.vram + at;
        memcpy(v, "AECV\0\240\0\240", 8);
        for (int y = 0; y < 160; y++)
            for (int x = 0; x < 160; x++) {
                uint16_t c = (uint16_t)(0x8000u | (uint32_t)(x / 5) << 10 | (uint32_t)(y / 5) << 5 | 12u);
                v[16 + 2 * (y * 160 + x)] = (uint8_t)(c >> 8);
                v[17 + 2 * (y * 160 + x)] = (uint8_t)c;
            }
        screen_cover_use(at, 160, 160);
        room(0);
        shot(dir, "lite-room-cover");
        lobby();
        shot(dir, "lite-lobby-cover");
    }
    screen_cover_use(0, 0, 0);
    lobby();
    shot(dir, "lite-lobby");
    press(PANEL_DOWN);
    shot(dir, "lite-lobby-room");
    press(PANEL_A);
    shot(dir, "lite-lobby-join");
    press(PANEL_B);
    fake.st.lobby = SB_LB_LOOKING;              /* a longer status: the compact form */
    (void)panel_poll(&P);
    shot(dir, "lite-lobby-looking");
    fake.rooms.room[0].flags |= SB_RF_MINE;     /* the longest, our room's news: no line */
    fake.room.handle = 1;
    fake.room.news_seq = 1;
    memset(fake.room.news, 'W', 40);
    fake.room.news[40] = '\0';
    fake_rooms_changed();
    (void)panel_poll(&P);
    shot(dir, "lite-lobby-news");
    panel_init(&P, &host);
    panel_message(&P, "Online", "Looking for the modem");
    shot(dir, "card");
    fake_reset();
    fake_rooms_on();
    fake_game(BM, SB_GAME_HERE | SB_GAME_PLAYABLE, "SATURN BOMBERMAN");
    fake_room(1, SB_RF_MINE, BM, 10, "WWWWWWWWWWWW", 1);   /* the widest host name: the crumb leaves room for the compact form only */
    fake_member(1, 0, SB_M_HOST, "WWWWWWWWWWWW");
    panel_init(&P, &host);
    panel_set_online(&P, 1, 0, "FARKUS");
    (void)panel_poll(&P);
    shot(dir, "lite-room-wide-crumb");
    static const struct { const char* name; uint32_t caps; uint8_t flags, taken, seats; } k_seats[] = {
        { "older", 0, 0, 3, 12 }, { "free", SB_CAP_ROOM_SEATS, 0, 3, 4 }, { "full", SB_CAP_ROOM_SEATS, 0, 10, 10 },
        { "playing", SB_CAP_ROOM_SEATS, SB_RF_PLAYING, 2, 4 }, { "private", SB_CAP_ROOM_SEATS, SB_RF_PRIVATE, 1, 4 },
        { "none", SB_CAP_ROOM_SEATS, 0, 0, 0 } };
    for (int wide = 0; wide < 2; wide++)        /* a room's seats in the lobby and in its join question */
        for (unsigned i = 0; i < sizeof(k_seats) / sizeof(k_seats[0]); i++) {
            char name[48];
            lobby();
            sbc_helper_caps |= k_seats[i].caps;
            sb_room_entry_t* e = &fake.rooms.room[0];
            e->flags = k_seats[i].flags;
            e->taken = k_seats[i].taken;
            e->seats = k_seats[i].seats;
            e->members = 3;
            strcpy(e->host_name, wide ? "WWWWWWWWWWWW" : "ANNA");
            strcpy(fake.games.game[0].title, wide ? "WWWWWWWWWWW3WWWWWWWWWWWW" : "SATURN BOMBERMAN");
            fake_rooms_changed();
            fake.st.games_gen = fake.games.gen = 1;
            (void)panel_poll(&P);
            snprintf(name, sizeof(name), "seats-%s-lobby%s", k_seats[i].name, wide ? "-wide" : "");
            shot(dir, name);
            press(PANEL_DOWN);
            press(PANEL_A);
            snprintf(name, sizeof(name), "seats-%s-join%s", k_seats[i].name, wide ? "-wide" : "");
            shot(dir, name);
        }
    static const char* const calls[] = { "Join a waiting player", "Wait for a player", "Call 10.0.0.22" };
    host.offline_rows = calls;                  /* the disc's own page: nothing answered the call */
    host.n_offline_rows = 3;
    panel_init(&P, &host);
    panel_set_online(&P, 0, "Your DreamPi or PC didn't answer", 0);
    shot(dir, "not-connected");
    return 0;
}
