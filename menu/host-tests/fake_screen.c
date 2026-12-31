/* menu/host-tests/fake_screen.c -- drawing, text slots and cover art that do nothing, for a test of a view: what it wants to see it
 * defines itself, and its own is taken (all here are weak). A function a view newly calls gets its stand-in here. BSD-3-Clause. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "art.h"
#include "ondraw.h"
#include "uifont.h"
#include "uitext.h"
#include "v1.h"
#include "vdp2theme.h"

#pragma GCC diagnostic ignored "-Wunused-parameter"
#define FAKE __attribute__((weak))

/* a shape a test didn't expect would escape its layout checks: it says so and stops. A test that looks at no shapes sets this to 1 */
FAKE int fake_shapes_ignored;
#define UNSEEN(name) do { if (fake_shapes_ignored) return; printf("FAIL %s drawn, and this test has no " name " of its own\n", name); exit(1); } while (0)
FAKE void om_v1_sprite(int x, int y, uint32_t tex, int w, int h, uint32_t lut, uint16_t pmod, int z) { UNSEEN("om_v1_sprite"); }
FAKE void om_v1_scaled(int x0, int y0, int x1, int y1, uint32_t tex, int w, int h, uint32_t lut, uint32_t gour, uint16_t pmod,
                       int z) { UNSEEN("om_v1_scaled"); }
FAKE void om_v1_quad(int x0, int y0, int x1, int y1, uint16_t color, uint32_t gour, uint16_t pmod, int z) { UNSEEN("om_v1_quad"); }
FAKE void om_v1_line(int xa, int ya, int xb, int yb, uint16_t color, uint16_t pmod, int z) { UNSEEN("om_v1_line"); }
FAKE void om_v1_clip(int x0, int y0, int x1, int y1, int z) { UNSEEN("om_v1_clip"); }

FAKE om_ut om_ut_lent[OM_UT_LENT];
FAKE void om_v1_gouraud(uint32_t at, uint16_t a, uint16_t b, uint16_t c, uint16_t d) { }
FAKE uint16_t om_v1_gour_delta(int dr, int dg, int db) { return (uint16_t)(dr + dg + db); }
FAKE void om_v1_write(uint32_t off, const uint16_t *src, uint32_t n) { }
FAKE void om_v1_write_bytes(uint32_t off, const uint8_t *src, uint32_t bytes) { }
FAKE uint16_t om_v2_bg_at(int x, int y) { return 0x1084u; }
FAKE uint16_t om_ui_mix(uint16_t a, uint16_t b, uint32_t t) { return (uint16_t)(a ^ b); }
FAKE void om_istl_online_draw(const char *label, const char *line, uint32_t q12) { }
FAKE const om_icon *om_act_badge(uint8_t act) { return act ? &om_icon_badge_b : &om_icon_badge_a; }

FAKE int om_ut_text_tracked(om_ut *t, int face, const char *s, int track8) { return om_ut_text(t, face, s, 0); }
FAKE void om_ut_colors(om_ut *t, uint16_t fg, uint16_t bg, uint16_t fade256) { }
FAKE void om_ut_badge_colors(om_ut *t, uint16_t bg, uint16_t fill, uint16_t letter) { }
FAKE void om_ut_icon(om_ut *t, const om_icon *ic) { }
FAKE void om_ut_flag(om_ut *t, const om_flag *f) { }
FAKE void om_ut_flag_colors(om_ut *t, const om_flag *f, uint16_t bg, uint16_t level256) { }
FAKE void om_ut_draw(const om_ut *t, int x, int y, uint16_t pmod, int z) { }
FAKE void om_ut_budget_us(int32_t us) { }

/* the pool as uitext.c lays it out: a LUT, the texture 32 B on, band LUTs from 128 px */
static uint32_t s_pool, s_pool_end;
FAKE void om_ut_pool_swap(uint32_t *pool, uint32_t *end)
{
    uint32_t p = s_pool, e = s_pool_end;
    s_pool = *pool; s_pool_end = *end; *pool = p; *end = e;
}
FAKE int om_ut_alloc(om_ut *t, int cap, int h)
{
    uint32_t c = ((uint32_t)cap + 7u) & ~7u, bytes = 32u + ((c / 2u * (uint32_t)h + 31u) & ~31u) + (c >= 128u ? 96u : 0u);
    if (s_pool + bytes > s_pool_end) return -9;
    memset(t, 0, sizeof *t);
    t->lut = s_pool; t->tex = s_pool + 32u; t->blut = c >= 128u ? s_pool + bytes - 96u : 0;
    t->cap = (uint16_t)c; t->h = (uint16_t)h; t->w8 = 8;
    s_pool += bytes;
    return 0;
}

/* the slot that holds the text already, else the next free one */
FAKE uint32_t g_on_frame;                               /* onpaint.c's, where it is linked */
FAKE void om_ut_forget(om_ut *t) { t->key = t->whole_key = 0; t->lut_ok = 0; }

FAKE om_ut *om_ut_pick(om_ut *slots, int n, int face, const char *s, int clipw, int track8)
{
    static struct { const om_ut *slot; char text[128]; } s_held[128];
    om_ut *best = 0;
    int i, k, at = -1, free_at = -1;
    for (i = 0; i < n; i++) {
        om_ut *t = &slots[i];
        if (t->taken == g_on_frame + 1u) continue;
        for (k = 0; k < 128 && s_held[k].slot && s_held[k].slot != t; k++) {}
        if (k == 128) continue;
        if (s_held[k].slot == t && t->key && !strcmp(s_held[k].text, s)) { best = t; at = k; break; }
        if (!best) { best = t; free_at = k; }
    }
    if (!best) return 0;
    if (at < 0) at = free_at;
    s_held[at].slot = best;
    strncpy(s_held[at].text, s, sizeof s_held[at].text - 1);
    best->taken = g_on_frame + 1u;
    return best;
}

FAKE uint16_t om_art_want_lib, om_art_want_near[2];
FAKE uint8_t om_art_hold;
FAKE int om_art_shows(uint16_t idx) { return 0; }
FAKE int om_art_loading(void) { return 0; }
FAKE int om_art_hero(uint32_t *tex, int *w, int *h, int *tall) { *tex = 0; *w = *h = *tall = 0; return 0; }
FAKE int om_art_thumb(uint16_t idx, uint32_t *tex, int *tall) { return 0; }
