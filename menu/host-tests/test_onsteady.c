/* menu/host-tests/test_onsteady.c -- the Online screens over the real uitext.c, frame by frame: a name that stays on the
 * screen is drawn in every frame, while a waiting list scrolls and while the cursor moves. BSD-3-Clause. */
#include <string.h>
#include <sys/mman.h>
#include "omlayout.h"
#include "ondraw.h"
#include "th.h"
#include "uitext.h"
#include "v1.h"
#include "vdp2theme.h"

static uint32_t s_list, s_shown;
static int s_list_names, s_texts;
uint32_t om_v1_list(void) { return s_list; }
uint32_t om_v1_shown(void) { return s_shown; }
void om_v1_write_bytes(uint32_t off, const uint8_t *src, uint32_t n) { (void)off; (void)src; (void)n; }
void om_v1_write(uint32_t off, const uint16_t *src, uint32_t n) { (void)off; (void)src; (void)n; }
void om_v1_sprite(int x, int y, uint32_t tex, int w, int h, uint32_t lut, uint16_t pmod, int z)
{
    (void)tex; (void)w; (void)lut; (void)pmod; (void)z;
    if (h <= 9) return;
    s_texts++;
    s_list_names += x >= 205 && x < 270 && y >= 112;
}
void om_v1_clip(int a, int b, int c, int d, int z) { (void)a; (void)b; (void)c; (void)d; (void)z; }
void om_v1_quad(int a, int b, int c, int d, uint16_t col, uint32_t g, uint16_t pmod, int z)
{ (void)a; (void)b; (void)c; (void)d; (void)col; (void)g; (void)pmod; (void)z; }
void om_v1_gouraud(uint32_t at, uint16_t a, uint16_t b, uint16_t c, uint16_t d) { (void)at; (void)a; (void)b; (void)c; (void)d; }
uint16_t om_v1_gour_delta(int r, int g, int b) { return (uint16_t)(r + g + b); }
uint16_t om_v2_bg_at(int x, int y) { (void)x; (void)y; return 0x1084; }
uint16_t om_ui_mix(uint16_t a, uint16_t b, uint32_t t) { (void)t; return a ^ b; }
void om_v1_line(int a, int b, int c, int d, uint16_t col, uint16_t pmod, int z)
{ (void)a; (void)b; (void)c; (void)d; (void)col; (void)pmod; (void)z; }
void om_v1_scaled(int a, int b, int c, int d, uint32_t t, int w, int h, uint32_t l, uint32_t g, uint16_t p, int z)
{ (void)a; (void)b; (void)c; (void)d; (void)t; (void)w; (void)h; (void)l; (void)g; (void)p; (void)z; }
void om_istl_online_draw(const char *a, const char *b, uint32_t q) { (void)a; (void)b; (void)q; }
uint16_t om_art_want_lib, om_art_want_near[2];
uint8_t om_art_hold;
int om_art_shows(uint16_t i) { (void)i; return 0; }
int om_art_loading(void) { return 0; }
int om_art_hero(uint32_t *t, int *w, int *h, int *tl) { (void)t; (void)w; (void)h; (void)tl; return 0; }
int om_art_thumb(uint16_t i, uint32_t *t, int *tl) { (void)i; (void)t; (void)tl; return 0; }
const om_icon *om_act_badge(uint8_t a) { (void)a; return &om_icon_badge_a; }

static om_onui ui;
static om_odlobby lobby;
static om_style style;

static void member(const char *name, int seat, int queued)
{
    om_member *m = &ui.room.m[ui.room.n++];
    memset(m, 0, sizeof *m);
    strcpy(m->name, name);
    m->role = seat ? OM_RM_PLAYER : OM_RM_WATCHER;
    m->seats = (uint8_t)(seat ? 1u << (seat - 1) : 0);
    m->ping = 20;
    if (queued) m->queue = ++ui.room.qseq;
}

static void frame(uint32_t at)
{
    s_shown = s_list++;
    s_list_names = s_texts = 0;
    om_ut_budget_us(1 << 30);
    om_ondraw(&ui, &lobby, &style, 256, at);
}

int main(void)
{
    static const om_game_rules rules = { 4, 2, 1 };
    uint32_t at = 5000;
    int i, drawn[200], without_names = 0;
    /* the free-running timer's registers */
    CHECK(mmap((void *)(uintptr_t)0xFFFFF000u, 0x1000, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED, -1, 0)
          != MAP_FAILED);
    om_ondraw_fps(5994);
    strcpy(ui.me, "ANNA");
    ui.sc = OM_SC_ROOM;
    ui.sess.st = OM_SS_ONLINE;
    ui.sess.in_room = 1;
    om_room_init(&ui.room, "RUDGER", &rules, 0);
    ui.room.n = 0;
    member("RUDGER", 1, 0); member("ANNA", 2, 0); member("PETE", 3, 0); member("YUKI", 4, 0);
    member("MAYU", 0, 1); member("FARKUS", 0, 1); member("BRUNO", 0, 1); member("YUKIO", 0, 1); member("PETRA", 0, 1);
    member("TOMMY", 0, 0); member("NINA", 0, 0); member("KEIRA", 0, 0);
    lobby.game = "Bomberman";
    for (i = 0; i < 1200; i++) {                        /* 20 s: both lists go round several times */
        frame(at++);
        if (i > 1) without_names += s_list_names < 2;
    }
    CHECK_INT(without_names, 0);
    for (i = 0; i < 200; i++) {                         /* the cursor through the seats, a step every 5 frames */
        ui.sel = (uint8_t)(i / 5 % 4);
        frame(at++);
        drawn[i] = s_texts;
    }
    for (i = 5; i < 200; i += 5) {                      /* a step's first frame, against the ones before and after it */
        int settled = drawn[i - 1] < drawn[i + 4] ? drawn[i - 1] : drawn[i + 4];
        CHECK(drawn[i] >= settled - 2);
    }
    return th_done("test_onsteady");
}
