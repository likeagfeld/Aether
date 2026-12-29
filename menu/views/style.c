/* menu/views/style.c -- the screen's colours: the theme over the backdrop, and the fades. BSD-3-Clause. */
#include "style.h"
#include "anim.h"
#include "art.h"
#include "layout.h"
#include "listrows.h"
#include "omlayout.h"
#include "ovdraw.h"
#include "safearea.h"
#include "theme.h"
#include "uiview.h"
#include "v1.h"
#include "vdp2theme.h"
#include "viewstate.h"

om_style g_style;

uint16_t om_ui_mix(uint16_t a, uint16_t b, uint32_t a255)
{
    uint32_t a256 = (a255 * 256u + 127u) / 255u;
    return (uint16_t)(om_c555_mix((uint16_t)(a | 0x8000u), (uint16_t)(b | 0x8000u), a256) | 0x8000u);
}

static uint16_t panel_over_backdrop(uint16_t panel, int x, int y)
{   /* a panel pixel as the screen shows it: NBG2 over NBG1 at the theme ratio */
    return (uint16_t)(om_c555_cc(panel, om_v2_bg_at(x, y), g_style.ratio) | 0x8000u);
}

static void gouraud_across(int slot, uint16_t l, uint16_t r, uint16_t *base)
{   /* a horizontal Gouraud fade l -> r: COLR = the midpoint, the table +-half the difference */
    int ch[3][2], i;
    uint16_t m = 0x8000u, gl, gr;
    for (i = 0; i < 3; i++) {
        int a = (l >> (5 * i)) & 31, b = (r >> (5 * i)) & 31, mid = (a + b + 1) / 2;
        m = (uint16_t)(m | (mid << (5 * i)));
        ch[i][0] = a - mid; ch[i][1] = b - mid;
    }
    gl = om_v1_gour_delta(ch[0][0], ch[1][0], ch[2][0]);
    gr = om_v1_gour_delta(ch[0][1], ch[1][1], ch[2][1]);
    om_v1_gouraud(OM_VRAM_GOUR + 8u * (uint32_t)slot, gl, gr, gr, gl);
    *base = m;
}

uint16_t g_bar_base, g_hair_base[2];
/* The start-up interstitial's sequenced fade-in (interstitial.h), 0..256, per frame: the wordmark, clock
 * and hairline (g_wordmark_in), then the panels (NBG2's ratio, interstitial.c), then everything else (g_content_in). */
uint16_t g_wordmark_in = 256, g_content_in = 256;

#define OV_VEIL   140
uint16_t g_content_in_full = 256;
int16_t g_veil[3];
/* the panel's opening (0..256) g_veil was made for; style_update forgets it */
uint16_t g_veil_opening = 0xFFFFu;

OM_COLD void veil_update(uint32_t op)
{
    uint16_t bg = op ? om_v2_bg_at(160, 112) : 0, g;
    int k;
    for (k = 0; k < 3; k++) g_veil[k] = (int16_t)-(int)((((uint32_t)bg >> (5 * k)) & 31u) * 8u * OV_VEIL * op >> 16);
    k = (g_veil[0] + g_veil[1] + g_veil[2]) / 24;             /* the logo: one grey step (per channel tints it) */
    g = om_v1_gour_delta(k, k, k);
    om_v1_gouraud(OM_VRAM_GOUR + 8u * OM_G_DIM, g, g, g, g);
    g_veil_opening = (uint16_t)op;
}

void hair_update(uint16_t f256)
{
    uint16_t hair[3];
    hair[0] = om_ui_mix(om_v2_bg_at(OM_BX(HAIR)->x0, OM_BX(HAIR)->y0), g_style.acc, (100u * f256) >> 8);
    hair[1] = om_ui_mix(om_v2_bg_at(OM_HAIR_PEAK, OM_BX(HAIR)->y0), g_style.acc, (200u * f256) >> 8);
    hair[2] = (uint16_t)(om_v2_bg_at(OM_BX(HAIR)->x1, OM_BX(HAIR)->y0) | 0x8000u);
    gouraud_across(OM_G_HAIR_L, hair[0], hair[1], &g_hair_base[0]);
    gouraud_across(OM_G_HAIR_R, hair[1], hair[2], &g_hair_base[1]);
}

void bar_update(uint16_t f256)
{   /* the cursor bar's Gouraud quad toward the list panel; 256 = as style_update set it */
    gouraud_across(OM_G_BAR, (uint16_t)(om_c555_mix(g_style.list_eff, g_style.bar_l, f256) | 0x8000u),
               (uint16_t)(om_c555_mix(g_style.list_eff, g_style.bar_r, f256) | 0x8000u), &g_bar_base);
}

OM_COLD void style_update(void)
{
    const om_theme *t = om_v2_theme();
    uint16_t panel = (uint16_t)(t->panel | 0x8000u), txt = (uint16_t)(t->text | 0x8000u);
    om_v2_set_safe(&g_om_safe);                                   /* sample the backdrop where it shows */
    g_style.panel = panel;
    g_veil_opening = 0xFFFFu;                                          /* a new backdrop: the veil follows it */
    g_style.ratio = t->panel_alpha >= 100 ? 0 : om_cc_ratio(t->panel_alpha);
    g_style.txt = txt;
    g_style.acc = (uint16_t)(t->cursor | 0x8000u);
    g_style.acc2 = (uint16_t)(t->text_hi | 0x8000u);
    g_style.row = om_ui_mix(txt, panel, 38);                          /* mockup (198,206,222) */
    g_style.dim = om_ui_mix(txt, panel, 97);                          /* mockup (140,152,175) */
    g_style.faint = om_ui_mix(txt, panel, 158);                       /* mockup (85,96,120) */
    g_style.gold = om_c555_rgb(0xFFD65A);                             /* the favourite star */
    g_style.folder = om_c555_rgb(0xF0BE5A);
    g_style.err = om_c555_rgb(0xFFA08C);
    g_style.list_eff = t->panel_alpha >= 100 ? panel : panel_over_backdrop(panel, 95, 107);
    g_style.det_eff = t->panel_alpha >= 100 ? panel : panel_over_backdrop(panel, 95, 185);
    g_style.ov_eff = t->panel_alpha >= 100 ? panel : panel_over_backdrop(panel, 250, 120);
    g_style.bar_l = om_ui_mix(g_style.list_eff, g_style.acc, 235); /* mockup: 235 * (1 - 0.55 t) over the panel */
    g_style.bar_r = om_ui_mix(g_style.list_eff, g_style.acc, 106);
    g_style.ovbar_l = om_ui_mix(g_style.ov_eff, g_style.acc, 235);
    g_style.ovbar_r = om_ui_mix(g_style.ov_eff, g_style.acc, 106);
    bar_update(g_content_in);
    gouraud_across(OM_G_OVBAR, g_style.ovbar_l, g_style.ovbar_r, &g_style.ovbar_base);
    hair_update(256);
    om_art_jp_lut(g_style.txt, g_style.det_eff);
    om_ovdraw_style(&g_style);
    g_content_serial++;
    rows_recolour();
    om_v2_set_safe(NULL);
}
