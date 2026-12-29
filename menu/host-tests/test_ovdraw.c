/* menu/host-tests/test_ovdraw.c -- the overlay's hint line over the real ovdraw.c: each page has its own pair,
 * rasterised only on a change; one the frame's budget refuses is asked again. BSD-3-Clause. */
#include "th.h"
#include "ovdraw.h"
#include "layout.h"
#include "uitext.h"

/* stubs. The hint slots are the ones prewarm gives the default hints; on them every om_ut_text call and every raster
 * is counted, and a refusal (s_refuse) returns -1 and keeps the old text */
static const char *const k_def[4] = { "L/R or A: change", "\xC2\xB7 B/Start: close, save", "L/R or A: change",
                                      "\xC2\xB7 Z/B: close, apply" };
static char s_last[4][OM_OVHINT_MAX];
static int s_calls[4], s_ras[4], s_refuse, s_refuse_all, s_names;
static const om_ut *s_hslot[4];
static void alloc(om_ut *t, int cap, int h)
{
    memset(t, 0, sizeof *t);
    t->cap = (uint16_t)cap; t->h = (uint16_t)h;
}
static int hslot(const om_ut *t, const char *s)
{   /* the first pair and the Filter's begin alike: prewarm gives the Filter's first */
    static const int k_order[4] = { 2, 3, 0, 1 };
    int i, k;
    for (i = 0; i < 4; i++) if (s_hslot[i] == t) return i;
    for (k = 0; k < 4; k++) if (!s_hslot[i = k_order[k]] && !strcmp(s, k_def[i])) { s_hslot[i] = t; return i; }
    return -1;
}
int om_ut_text(om_ut *t, int face, const char *s, int clipw)
{
    uint32_t k = om_ut_key(face, s, clipw);
    int i = hslot(t, s);
    if (i >= 0) s_calls[i]++;
    if (k == t->key) return 0;
    if (s_refuse_all || (s_refuse && i >= 0)) return -1;
    s_names += !strcmp(s, "Sega Rally");
    t->key = k;
    t->w = (uint16_t)om_uf_width(face == OM_FACE_TITLE ? &om_face_title : &om_face_small, s);
    t->full_w = t->w;
    if (i >= 0) { s_ras[i]++; snprintf(s_last[i], sizeof s_last[i], "%s", s); }
    return 1;
}
uint32_t om_ut_key(int face, const char *s, int clipw)
{
    uint32_t h = 2166136261u ^ (uint32_t)face ^ ((uint32_t)clipw << 8);
    for (; *s; s++) h = (h ^ (uint8_t)*s) * 16777619u;
    return h;
}


static om_overlay o;
static om_settings st;
void om_ut_colors(om_ut *t, uint16_t fg, uint16_t bg, uint16_t fade256) { (void)t; (void)fg; (void)bg; (void)fade256; }
void om_ut_draw(const om_ut *t, int x, int y, uint16_t pmod, int z) { (void)t; (void)x; (void)y; (void)pmod; (void)z; }
static int s_drawn;                                                   /* texts put on the screen */
void om_ut_draw_base(const om_ut *t, int x, int base, uint16_t pmod, int z) { s_drawn++; (void)t; (void)x; (void)base; (void)pmod; (void)z; }
void om_ut_draw_box(const om_ut *t, int x0, int x1, int base, int right, int32_t off, int32_t period, uint16_t pmod,
                    int zclip, int z)
{ s_drawn++; (void)t; (void)x0; (void)x1; (void)base; (void)right; (void)off; (void)period; (void)pmod; (void)zclip; (void)z; }
void om_ut_marquee(const om_ut *t, int x, int x0, int x1, int y0, int y1, int base, int32_t off, int32_t period, int z)
{ s_drawn++; (void)t; (void)x; (void)x0; (void)x1; (void)y0; (void)y1; (void)base; (void)off; (void)period; (void)z; }
void om_ut_flag(om_ut *t, const om_flag *f) { (void)t; (void)f; }
void om_ut_flag_colors(om_ut *t, const om_flag *f, uint16_t bg, uint16_t level256) { (void)t; (void)f; (void)bg; (void)level256; }
void om_v1_quad(int x0, int y0, int x1, int y1, uint16_t color, uint32_t gour, uint16_t pmod, int z)
{ (void)x0; (void)y0; (void)x1; (void)y1; (void)color; (void)gour; (void)pmod; (void)z; }
void om_v1_clip(int x0, int y0, int x1, int y1, int z) { (void)x0; (void)y0; (void)x1; (void)y1; (void)z; }
void om_v1_scaled(int x0, int y0, int x1, int y1, uint32_t tex, int w, int h, uint32_t lut, uint32_t gour, uint16_t pmod,
                  int z)
{ (void)x0; (void)y0; (void)x1; (void)y1; (void)tex; (void)w; (void)h; (void)lut; (void)gour; (void)pmod; (void)z; }
uint16_t om_v2_bg_at(int x, int y) { (void)x; (void)y; return 0x1084u; }
uint16_t om_ui_mix(uint16_t a, uint16_t b, uint32_t t) { (void)t; return (uint16_t)(a ^ b); }
int om_art_hero(uint32_t *tex, int *w, int *h, int *tall) { *tex = 0; *w = *h = 0; *tall = 0; return 0; }
int om_art_loading(void) { return 0; }
char om_act_letter(uint8_t act) { return om_btn_letter(st.pad.btn[act]); }   /* status.c's */

static om_settings st;
static om_style sty;
static void frames(int n, uint8_t kind) { while (n--) om_ovdraw(&o, kind, &st, "saturn", "All", 0, 0, 256, 0, 5994, 2); }
static int sum(const int *a) { return a[0] + a[1]; }

int main(void)
{
    int c, r;
    om_ovdraw_style(&sty);
    om_ovdraw_alloc(alloc);
    om_ovdraw_prewarm();
    for (c = 0; c < 4; c++) { CHECK(s_hslot[c] != 0); CHECK_STR(s_last[c], k_def[c]); }
    om_settings_default(&st);
    om_overlay_open(&o, OM_OV_SETTINGS, 0, 2, -1, 0);
    c = sum(s_calls); r = sum(s_ras);
    frames(5, OM_OV_SETTINGS);                                        /* Settings: the prewarmed pair, untouched */
    CHECK_INT(sum(s_calls), c); CHECK_INT(sum(s_ras), r);
    o.page = OM_OVP_CONTROLS;                                         /* Controls: its pair once */
    frames(1, OM_OV_SETTINGS);
    CHECK_INT(sum(s_ras), r + 2);
    CHECK_STR(s_last[0], "A/\xE2\x80\xBA set"); CHECK_STR(s_last[1], "\xC2\xB7 B back \xC2\xB7 ST close");
    c = sum(s_calls);
    frames(5, OM_OV_SETTINGS);
    CHECK_INT(sum(s_calls), c);                                       /* then no calls at all */
    o.bind = 1;                                                       /* a wait: B binds, so B is not offered */
    frames(3, OM_OV_SETTINGS);
    CHECK_INT(sum(s_ras), r + 4);
    CHECK_STR(s_last[0], "Press a button"); CHECK_STR(s_last[1], "\xC2\xB7 ST cancel");
    /* a bind (prefs.c: the map changes, pad_map_changed rebuilds the hints, the wait ends): one raster per slot */
    om_remap_assign(&st.pad, OM_ACT_OK, OM_BTN_C);
    o.bind = 0;
    r = sum(s_ras);
    om_ovdraw_hints(&st.pad);
    frames(3, OM_OV_SETTINGS);
    CHECK_INT(sum(s_ras), r + 2);
    CHECK_STR(s_last[0], "C/\xE2\x80\xBA set");
    CHECK_STR(s_last[2], "L/R or C: change");             /* the Filter's pair follows the map at once */
    /* a raster the frame's budget refuses is asked again until it lands */
    o.page = OM_OVP_MAIN;
    s_refuse = 1;
    frames(2, OM_OV_SETTINGS);
    CHECK_STR(s_last[0], "C/\xE2\x80\xBA set");
    s_refuse = 0;
    frames(1, OM_OV_SETTINGS);
    CHECK_STR(s_last[0], "L/R or C: change"); CHECK_STR(s_last[1], "\xC2\xB7 B/Start: close, save");
    c = sum(s_calls);
    frames(5, OM_OV_SETTINGS);
    CHECK_INT(sum(s_calls), c);
    /* the Filter draws its own pair (slots 2 and 3) and leaves 0 and 1 alone */
    om_overlay_open(&o, OM_OV_FILTER, 0, 2, -1, 0);
    r = sum(s_ras);
    frames(3, OM_OV_FILTER);
    CHECK_INT(sum(s_ras), r);
    {   /* a game's panel: every row with a drive; with none (only), the title, the game's name and the one row A takes */
        om_pergame g;
        om_ovgame pg;
        int all;
        memset(&g, 0, sizeof g);
        memset(&pg, 0, sizeof pg);
        pg.g = &g; pg.loader = "Auto"; pg.disc = ""; pg.aonline = 1;
        om_overlay_open_game(&o, &g);
        s_drawn = 0;
        om_ovdraw(&o, OM_OV_GAME, &st, "saturn", "All", &pg, 0, 256, 0, 5994, 0);
        all = s_drawn;
        s_refuse_all = 1;                                             /* no time for the name as the panel opens */
        om_ovdraw_game_title("Sega Rally", 0);
        s_refuse_all = 0;
        om_ovdraw(&o, OM_OV_GAME, &st, "saturn", "All", &pg, 0, 256, 0, 5994, 0);
        CHECK_INT(s_names, 1);
        pg.only = 1;
        s_drawn = 0;
        om_ovdraw(&o, OM_OV_GAME, &st, "saturn", "All", &pg, 0, 256, 0, 5994, 0);
        printf("DBG texts in the panel: %d with a drive, %d without\n", all, s_drawn);
        CHECK(all > 12);
        CHECK_INT(s_drawn, 3);
        om_overlay_game_held(&o, 0);
        CHECK_INT(om_overlay_key_game(&o, OM_K_DOWN, &g), 0); CHECK_INT(o.row, 0);
        CHECK_INT(om_overlay_key_game(&o, OM_K_A, &g), OM_OV_LAUNCH);
    }
    return th_done("test_ovdraw");
}
