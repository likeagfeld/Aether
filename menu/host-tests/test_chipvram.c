/* menu/host-tests/test_chipvram.c -- the Online chip's text garbled after a popup or the screensaver (2026-12-02).
 * The REAL ondraw.c (the chip) and the REAL pgeom.c popup slot layout (pdraw.c's alloc: lut = pool, tex = pool + 32,
 * om_pd_slot_bytes) over a VDP1 VRAM ownership model: om_ut_* / om_v1_* are stubs that stamp who last wrote each VRAM
 * byte, and every chip draw checks that the bytes its sprite reads still hold its own raster and colour table. The
 * chip shares that VRAM with the popups (from OM_VRAM_SAVER) and the saver's logo, and re-rasterises only on a frame
 * gap (ondraw.c: frame != last + 1). folders.c's fix, as modelled here: the chip is not drawn while a popup or the
 * saver is up (the menu's frames go on, so the next chip draw sees a gap), and saver_stop steps s_frame by 2 (the saver
 * does not advance it). Symptom when RED: the "In room · <game>" chip shows another screen's pixels. BSD-3-Clause. */
#include "th.h"
#include "omlayout.h"
#include "ondraw.h"
#include "pgeom.h"
#include "uitext.h"
#include "v1.h"
#include "vdp2theme.h"

static uint32_t own[0x80000];                           /* a write stamp per VRAM byte */
static uint32_t stamp_of(const void *who, uint32_t key) { return (uint32_t)((uintptr_t)who * 2654435761u) ^ key ^ 1u; }
static void wr(uint32_t a, uint32_t n, uint32_t st) { while (n--) own[a++] = st; }
static uint32_t bad_draws, draws;
static uint32_t tex_bytes(const om_ut *t) { return (uint32_t)(t->cap / 2u) * t->h; }
static void chk(const om_ut *t)
{
    uint32_t st = stamp_of(t, t->key), i, bad = 0, n = tex_bytes(t);
    draws++;
    for (i = 0; i < n; i++) bad += own[t->tex + i] != st;
    for (i = 0; i < 32; i++) bad += own[t->lut + i] != stamp_of(t, 0xC010u);
    bad_draws += bad != 0;
}
static uint32_t hash(const char *s) { uint32_t h = 2166136261u; while (*s) h = (h ^ (uint8_t)*s++) * 16777619u; return h | 1u; }

/* uitext stubs: a raster only when the key changes (uitext.c), a LUT only when its inputs change */
static char s_log[2048];                                /* the frame's strings, "|"-separated (the room's words) */
static void logs(const char *s) { if (strlen(s_log) + strlen(s) + 2 < sizeof s_log) { strcat(s_log, s); strcat(s_log, "|"); } }
int om_ut_text(om_ut *t, int face, const char *s, int clipw)
{
    uint32_t k = hash(s) ^ (uint32_t)face, w = om_uf_width(&om_face_small, s);
    (void)clipw;
    logs(s);
    if (k == t->key) return 0;
    t->key = k;
    t->w = (uint16_t)(w < t->cap ? w : t->cap);
    t->full_w = t->w;
    t->w8 = (uint16_t)((t->w + 7) & ~7);
    wr(t->tex, tex_bytes(t), stamp_of(t, k));
    return 0;
}
int om_ut_text_tracked(om_ut *t, int face, const char *s, int track8) { (void)track8; return om_ut_text(t, face, s, 0); }
void om_ut_colors(om_ut *t, uint16_t fg, uint16_t bg, uint16_t fade256)
{
    if (t->lut_ok && t->fg == fg && t->bg == bg && t->fade == fade256) return;
    t->fg = fg; t->bg = bg; t->fade = fade256; t->lut_ok = 1;
    wr(t->lut, 32, stamp_of(t, 0xC010u));
}
void om_ut_badge_colors(om_ut *t, uint16_t bg, uint16_t fill, uint16_t letter) { (void)t; (void)bg; (void)fill; (void)letter; }
void om_ut_icon(om_ut *t, const om_icon *ic) { (void)t; (void)ic; }
void om_ut_draw(const om_ut *t, int x, int y, uint16_t pmod, int z) { (void)x; (void)y; (void)pmod; (void)z; (void)t; }
void om_ut_draw_base(const om_ut *t, int x, int base, uint16_t pmod, int z) { (void)x; (void)base; (void)pmod; (void)z; chk(t); }
void om_ut_draw_box(const om_ut *t, int x0, int x1, int base, int right, int32_t off, int32_t period, uint16_t pmod,
                    int zclip, int z)
{ (void)x0; (void)x1; (void)base; (void)right; (void)off; (void)period; (void)pmod; (void)zclip; (void)z; chk(t); }
void om_ut_budget_us(int32_t us) { (void)us; }
const om_icon *om_act_badge(uint8_t act) { return act ? &om_icon_badge_b : &om_icon_badge_a; }   /* folders.c's, default map */
/* uitext.c's om_ut_pool_swap / om_ut_alloc: the same layout (LUT, texture 32 B on, band LUTs from 128 px) */
static uint32_t s_upool, s_uend;
void om_ut_pool_swap(uint32_t *pool, uint32_t *end) { uint32_t p = s_upool, e = s_uend; s_upool = *pool; s_uend = *end; *pool = p; *end = e; }
int om_ut_alloc(om_ut *t, int cap, int h)
{
    uint32_t c = ((uint32_t)cap + 7u) & ~7u, bytes = 32u + ((c / 2u * (uint32_t)h + 31u) & ~31u) + (c >= 128u ? 96u : 0u);
    if (s_upool + bytes > s_uend) return -9;
    memset(t, 0, sizeof *t);
    t->lut = s_upool; t->tex = s_upool + 32u; t->blut = c >= 128u ? s_upool + bytes - 96u : 0;
    t->cap = (uint16_t)c; t->h = (uint16_t)h; t->w8 = 8;
    s_upool += bytes;
    return 0;
}
static int s_chip_x1;                                   /* the header chip's right edge (its frame: y 11..25) */
void om_v1_quad(int x0, int y0, int x1, int y1, uint16_t color, uint32_t gour, uint16_t pmod, int z)
{ (void)x0; (void)color; (void)gour; (void)pmod; (void)z; if (y0 == 11 && y1 == 25 && x1 > s_chip_x1) s_chip_x1 = x1; }
void om_v1_gouraud(uint32_t at, uint16_t a, uint16_t b, uint16_t c, uint16_t d) { (void)at; (void)a; (void)b; (void)c; (void)d; }
uint16_t om_v1_gour_delta(int dr, int dg, int db) { return (uint16_t)(dr + dg + db); }
uint16_t om_v2_bg_at(int x, int y) { (void)x; (void)y; return 0x1084u; }
uint16_t om_ui_mix(uint16_t a, uint16_t b, uint32_t t) { (void)t; return (uint16_t)(a ^ b); }
void om_v1_line(int xa, int ya, int xb, int yb, uint16_t color, uint16_t pmod, int z)
{ (void)xa; (void)ya; (void)xb; (void)yb; (void)color; (void)pmod; (void)z; }
void om_v1_sprite(int x, int y, uint32_t tex, int w, int h, uint32_t lut, uint16_t pmod, int z)
{ (void)x; (void)y; (void)tex; (void)w; (void)h; (void)lut; (void)pmod; (void)z; }   /* the name field's letters */
void om_v1_write_bytes(uint32_t off, const uint8_t *src, uint32_t bytes) { (void)off; (void)src; (void)bytes; }
void om_istl_online_draw(const char *label, const char *line, uint32_t q12) { (void)label; (void)line; (void)q12; }
/* art.c's hero (the room head's cover, ondraw.c cover): the entry shown, its texture */
uint16_t om_art_want_lib;
uint8_t om_art_hold;
static int s_shown = -1, s_scaled, s_scaled_y1;
static int s_sc[8][4], s_nsc, s_thumbs;                 /* the scaled sprites' boxes; om_art_thumb's lookups */
static uint16_t s_hit_tall = 0xFFFF, s_hit_sq = 0xFFFF;  /* the entries the cache holds: a tall cover, a square one */
uint16_t om_art_want_near[2];
int om_art_thumb(uint16_t idx, uint32_t *tex, int *tall)
{
    s_thumbs++;
    if (idx != s_hit_tall && idx != s_hit_sq) return 0;
    *tex = 0x2000u + idx;
    *tall = idx == s_hit_tall;
    return 1;
}
int om_art_shows(uint16_t idx) { return (int)idx == s_shown; }
int om_art_loading(void) { return 0; }
int om_art_hero(uint32_t *tex, int *w, int *h, int *tall) { *tex = 0x1000; *w = 128; *h = 200; *tall = 1; return s_shown >= 0; }
void om_v1_scaled(int x0, int y0, int x1, int y1, uint32_t tex, int w, int h, uint32_t lut, uint32_t gour, uint16_t pmod,
                  int z)
{
    (void)tex; (void)w; (void)h; (void)lut; (void)gour; (void)pmod; (void)z;
    s_scaled++; s_scaled_y1 = y1;
    if (s_nsc < 8) { s_sc[s_nsc][0] = x0; s_sc[s_nsc][1] = y0; s_sc[s_nsc][2] = x1; s_sc[s_nsc][3] = y1; s_nsc++; }
}
static int inside(int k, int x0, int y0, int x1, int y1)
{   /* scaled sprite k lies in the box (the stand-in's): nothing clipped, nothing over the row's words */
    return k < s_nsc && s_sc[k][0] >= x0 && s_sc[k][1] >= y0 && s_sc[k][2] <= x1 && s_sc[k][3] <= y1 &&
           s_sc[k][2] > s_sc[k][0] && s_sc[k][3] > s_sc[k][1];
}

/* the popup: pdraw.c's alloc over the real om_pd_slots; it rasterises and colours every slot it shows */
static uint32_t p_pool;
static int pslot(void *ctx, int id, int i, int cap, int h)
{
    uint32_t bytes = om_pd_slot_bytes(cap, h), a = p_pool;
    (void)ctx; (void)i;
    if (p_pool + bytes > OM_VRAM_VERTAG_L) return 1;
    p_pool += bytes;
    wr(a, bytes, 0xB0B0B0B0u ^ (uint32_t)id);
    return 0;
}
static void popup_open(void) { p_pool = OM_VRAM_SAVER; om_pd_slots(0, pslot, 0); }
static void saver_logo(void) { wr(OM_VRAM_SAVER, 152u * 101u * 2u, 0x5A5A5A5Au); }   /* saverview.c om_saver_begin */

static om_onui u;
static om_odlobby l;
static om_style sty;

static uint32_t run(uint32_t f0, uint32_t n, uint32_t *bad)
{
    uint32_t f, b0 = bad_draws, d0 = draws;
    for (f = f0; f < f0 + n; f++) om_ondraw(&u, &l, &sty, 256, f);
    *bad = bad_draws - b0;
    CHECK(draws - d0 >= n);                                 /* the chip did draw (its text sprite at least) */
    return f;
}

int main(void)
{
    uint32_t f, bad;
    memset(&u, 0, sizeof u);
    u.sc = OM_SC_LIBRARY; u.dl = OM_DL_NONE; u.sess.st = OM_SS_ONLINE; u.sess.in_room = 1;
    l.game = "SATURN BOMBERMAN"; l.online = 3;

    f = run(100, 3, &bad);                                   /* online, in a room, in the library */
    CHECK_INT(bad, 0);
    /* hardware 2026-12-03: the chip sat too close to the clock (the menu's, right-aligned to 310: "10:30" in the
     * title face starts near 280); its right edge is 14 px clear of that now */
    CHECK(s_chip_x1 > 200 && s_chip_x1 <= 280 - 14);
    popup_open();                                            /* the chip drawn under an open popup, frames contiguous: */
    f = run(f, 120, &bad);                                   /* the mechanism (RED before the fix) */
    CHECK_INT(bad, 120 * 2);

    memset(own, 0, sizeof own);                              /* the fix: no chip while the popup is up, frames go on */
    f = run(f + 10, 3, &bad);
    CHECK_INT(bad, 0);
    popup_open();
    f += 300;                                                /* the popup's frames: not drawn */
    f = run(f, 120, &bad);
    CHECK_INT(bad, 0);

    memset(own, 0, sizeof own);                              /* the saver: its frames do not step s_frame */
    f = run(f + 10, 3, &bad);
    saver_logo();
    f = run(f, 60, &bad);                                    /* waking with no gap: RED before the fix */
    CHECK_INT(bad, 60 * 2);

    memset(own, 0, sizeof own);                              /* the fix: saver_stop's s_frame += 2 */
    f = run(f + 10, 3, &bad);
    saver_logo();
    f = run(f + 2, 60, &bad);
    CHECK_INT(bad, 0);

    /* the room head's cover (onnet.c asks for it with om_art_want_lib): the game's hero when art shows that entry, the
     * stand-in when it shows another (the library's selection) or nothing was asked */
    u.sc = OM_SC_ROOM; u.room.g.seats = 2;
    om_art_want_lib = 8; s_shown = 7; s_scaled = 0;
    om_ondraw(&u, &l, &sty, 256, f++);
    CHECK_INT(s_scaled, 1); CHECK_INT(s_scaled_y1, 93);              /* a tall cover in its 30x46 box, 48..93: below
                                                                      * the heading's line (test_ongeom, 2026-12-10) */
    s_shown = 3; s_scaled = 0;                                       /* art still shows another entry */
    om_ondraw(&u, &l, &sty, 256, f++);
    CHECK_INT(s_scaled, 0);
    om_art_want_lib = 0; s_shown = 7;                                /* nothing asked (the library's own art) */
    om_ondraw(&u, &l, &sty, 256, f++);
    CHECK_INT(s_scaled, 0);

    /* the Lobby's and Rooms' rows (art audit Phase 2): a room whose game's cover is in the art cache draws it, kept to
     * its shape inside the stand-in's box; a miss, or a game not on the card (lib 0), draws the stand-in. Symptom when
     * RED: the list of rooms shows blank grey tiles where the games' artwork belongs */
    s_shown = -1;
    memset(&l, 0, sizeof l);
    l.nr = 4;
    l.r[0].host = "RUDGER"; l.r[0].game = "Saturn Bomberman"; l.r[0].n = 5; l.r[0].lib = 5;   /* entry 4: cached, tall */
    l.r[1].host = "LEO"; l.r[1].game = "Sega Rally"; l.r[1].n = 3;                          /* not on the card */
    l.r[2].host = "ORIN"; l.r[2].game = "Guardian Heroes"; l.r[2].n = 2; l.r[2].lib = 7;     /* entry 6: square */
    l.r[3].host = "MAYU"; l.r[3].game = "Winter Heat"; l.r[3].n = 2; l.r[3].lib = 9;        /* entry 8: a miss */
    s_hit_tall = 4; s_hit_sq = 6;
    u.sc = OM_SC_LOBBY; u.sel = 1; u.dl = OM_DL_NONE;
    s_nsc = s_thumbs = 0;
    om_ondraw(&u, &l, &sty, 256, f++);
    CHECK_INT(s_thumbs, 2);                                          /* rows 1..3 shown: lib 0 asks nothing */
    CHECK_INT(s_nsc, 2);
    CHECK(inside(0, 18, 63 + 26 + 4, 30, 63 + 26 + 20));             /* row 1: the tall cover, 11 x 17 */
    CHECK_INT(s_sc[0][0], 19); CHECK_INT(s_sc[0][2], 29);
    CHECK_INT(s_sc[0][1], 93); CHECK_INT(s_sc[0][3], 109);
    CHECK(inside(1, 18, 63 + 78 + 4, 30, 63 + 78 + 20));             /* row 3: the square one, 13 x 13 */
    CHECK_INT(s_sc[1][2] - s_sc[1][0], s_sc[1][3] - s_sc[1][1]);
    s_hit_tall = s_hit_sq = 0xFFFF;                                  /* all misses: the stand-ins */
    s_nsc = 0;
    om_ondraw(&u, &l, &sty, 256, f++);
    CHECK_INT(s_nsc, 0);


    /* the room's wait line and watchers (user request 2026-12-03): NEXT UP numbered in the line's order, WATCHING,
     * INVITED, and our own place by the seats' caption */
    {
        static const om_game_rules four = { 4, 2, 1 };
        const char *a, *b, *w, *n;
        om_room *r = &u.room;
        memset(&u, 0, sizeof u);
        u.sc = OM_SC_ROOM; u.dl = OM_DL_NONE; u.sess.st = OM_SS_ONLINE; u.sess.in_room = 1;
        strcpy(u.me, "FARKUS");
        om_room_init(r, "RUDGER", &four, 0);
        om_room_join(r, "ORIN", 0);
        om_room_join(r, "FARKUS", 1);
        om_room_join(r, "TOMMY", 1);
        om_room_join(r, "MAYU", 1);
        om_room_join(r, "NINA", 1);
        om_room_wait(r, "MAYU");
        om_room_wait(r, "FARKUS");
        s_log[0] = 0;
        om_ondraw(&u, &l, &sty, 256, f++);
        CHECK(strstr(s_log, "|YOU|2nd in line|") != 0);        /* our place, a chiplet under the room's chips */
        if (getenv("LOGDUMP")) puts(s_log);
        a = strstr(s_log, "|NEXT UP 2|"); b = strstr(s_log, "|1   MAYU|"); n = strstr(s_log, "|2   FARKUS|");
        w = strstr(s_log, "|TOMMY|");
        CHECK(a && b && n && w && b < n && n < w);                    /* the line in its order, then the watchers */
        CHECK(strstr(s_log, "|WATCHING 2|") && strstr(s_log, "|NINA|"));
        CHECK(!strstr(s_log, "|FARKUS|"));                             /* we are in the line, not watching */
        om_room_unwait(r, "FARKUS");                                  /* we watch: the line renumbers */
        s_log[0] = 0;
        om_ondraw(&u, &l, &sty, 256, f++);
        CHECK(strstr(s_log, "|YOU|Watching|") != 0);
        CHECK(strstr(s_log, "|1   MAYU|") != 0);
        CHECK(strstr(s_log, "|FARKUS|") && strstr(s_log, "|WATCHING 3|"));
        om_room_wait(r, "FARKUS");
        om_room_unwait(r, "MAYU");                                    /* first in line */
        s_log[0] = 0;
        om_ondraw(&u, &l, &sty, 256, f++);
        CHECK(strstr(s_log, "|YOU|Next up|") != 0);
        CHECK(strstr(s_log, "|1   FARKUS|") != 0);
    }
    return th_done("test_chipvram");
}
