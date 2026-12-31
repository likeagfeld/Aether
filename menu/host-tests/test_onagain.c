/* menu/host-tests/test_onagain.c -- Aether Online opened, left and opened again over the real uitext.c. ONLINE.BIN's own
 * memory is cleared at an opening (app/online.c); the tables lent to it in the menu's work RAM are not: whatever is left in
 * them, the second visit's picture is the first one's. BSD-3-Clause. */
#include <string.h>
#include <sys/mman.h>
#include "omlayout.h"
#include "ondraw.h"
#include "th.h"
#include "../views/onpaint.c"

int fake_shapes_ignored = 1;
static uint8_t s_vram[0x80000];                         /* VDP1's */
static uint32_t s_list, s_shown, s_picture;
static int s_letters;                                   /* texts drawn with a table or a digit of the lent ones */

uint32_t om_v1_list(void) { return s_list; }
uint32_t om_v1_shown(void) { return s_shown; }
void om_v1_write(uint32_t off, const uint16_t *src, uint32_t n) { CHECK(off + n * 2u <= sizeof s_vram); if (off + n * 2u <= sizeof s_vram) memcpy(s_vram + off, src, n * 2u); }
void om_v1_write_bytes(uint32_t off, const uint8_t *src, uint32_t bytes) { CHECK(off + bytes <= sizeof s_vram); if (off + bytes <= sizeof s_vram) memcpy(s_vram + off, src, bytes); }

static void see(const void *p, size_t n) { const uint8_t *b = p; while (n--) s_picture = (s_picture ^ *b++) * 16777619u; }

void om_v1_sprite(int x, int y, uint32_t tex, int w, int h, uint32_t lut, uint16_t pmod, int z)
{   /* what is seen: the place, the pixels and the colours, not where in VRAM they are */
    int at[6] = { x, y, w, h, pmod, z };
    see(at, sizeof at);
    if (tex + (uint32_t)(w / 2 * h) > sizeof s_vram || lut + 32u > sizeof s_vram) { CHECK(!"a sprite from outside VRAM"); return; }
    see(s_vram + tex, (size_t)(w / 2 * h));
    see(s_vram + lut, 32);
    s_letters += lut >= POOL_START && lut < POOL_END && tex >= POOL_START;
}

static om_onui ui;
static om_odlobby lobby;
static om_style style;

static void member(const char *name, int seat, int ping)
{
    om_member *m = &ui.room.m[ui.room.n++];
    memset(m, 0, sizeof *m);
    strcpy(m->name, name);
    m->role = OM_RM_PLAYER;
    m->seats = (uint8_t)(1u << (seat - 1));
    m->ping = (uint16_t)ping;
}

static uint32_t visit(int frames)
{   /* the picture of every frame of a visit */
    static uint32_t at = 5000;
    /* app/online.c om_online_open: ONLINE.BIN's memory cleared (here onpaint.c's), the menu's left as it is */
    memset(s_title_slot, 0, sizeof s_title_slot); memset(s_wide_slot, 0, sizeof s_wide_slot);
    memset(s_medium_slot, 0, sizeof s_medium_slot); memset(s_small_slot, 0, sizeof s_small_slot);
    memset(s_badge, 0, sizeof s_badge); memset(s_badge_shown, 0, sizeof s_badge_shown);
    memset(s_first_slot, 0, sizeof s_first_slot); memset(s_next_slot, 0, sizeof s_next_slot);
    s_slots = s_tables_used = s_connecting = 0;
    s_last_frame = g_on_frame = s_selected_at = s_selected_key = 0;
    memset(s_vram + POOL_START, 0x5A, POOL_END - POOL_START);          /* the screensaver's, in between */
    s_picture = 2166136261u;
    at += 1000;
    while (frames--) {
        s_shown = s_list++;
        om_ut_budget_us(1 << 30);
        om_ondraw(&ui, &lobby, &style, 256, at++);
    }
    return s_picture;
}

static void leave_behind(int what)
{
    static om_ut last[OM_UT_LENT];
    size_t i;
    if (what == 0) memcpy(last, om_ut_lent, sizeof last);              /* a visit's own */
    if (what == 1) memset(om_ut_lent, 0xA5, sizeof om_ut_lent);
    if (what == 2) memset(om_ut_lent, 0xFF, sizeof om_ut_lent);
    if (what == 3) for (i = 0; i < sizeof om_ut_lent; i++) ((uint8_t *)om_ut_lent)[i] = (uint8_t)(i * 37u + 11u);
    if (what == 4) memcpy(om_ut_lent, last, sizeof last);
}

int main(void)
{
    static const om_game_rules rules = { 4, 2, 1 };
    uint32_t first;
    int i;
    CHECK(mmap((void *)(uintptr_t)0xFFFFF000u, 0x1000, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED, -1, 0)
          != MAP_FAILED);                               /* the free-running timer's registers */
    om_ondraw_fps(5994);
    style.txt = 0xFFFF; style.acc = 0x83E0; style.acc2 = 0xFC00; style.dim = 0xA108; style.row = 0xBDEF;
    strcpy(ui.me, "ANNA");
    ui.sc = OM_SC_ROOM;
    ui.sess.st = OM_SS_ONLINE;
    ui.sess.in_room = 1;
    om_room_init(&ui.room, "RUDGER", &rules, 0);
    ui.room.n = 0;
    member("RUDGER", 1, 20); member("ANNA", 2, 0); member("PETE", 3, 147); member("YUKI", 4, 386);
    lobby.game = "Bomberman";
    first = visit(90);
    CHECK(s_letters > 0);
    CHECK(s_tables_used > 0);
    CHECK(s_digit[1].key && s_digit[4].key);            /* a ping's */
    for (i = 0; i < 5; i++) {
        leave_behind(i);
        CHECK_INT(visit(90), first);
    }
    ui.room.m[2].ping = 148;                            /* and another picture is another number */
    CHECK(visit(90) != first);
    return th_done("test_onagain");
}
