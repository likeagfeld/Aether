/* menu/pop/aboutview.c -- the About popup (pabout.h: its layout and the credits). BSD-3-Clause. */
#include "popviews.h"
#include "om_fmt.h"
#include "popaint.h"
#include "v1.h"
#include "version.h"

static uint32_t s_logo;                                 /* its colour table, its texture 32 bytes on */
#define LOGO_BYTES (OM_PA_LOGO_W * OM_PA_LOGO_H / 2u)
#define LINE_CAP   256u

static int credit_width(int kind, const char *s, int len)
{   /* pabout.h om_pa_width: a name is in the label face */
    char line[LINE_CAP];
    pop_cat_max(line, s, len < (int)LINE_CAP ? (uint32_t)len : LINE_CAP - 1u);
    return om_uf_width(kind == OM_PA_NAME ? &om_face_label : &om_face_small, line);
}

static int about_slots(om_pd_slotfn make, void *ctx) { return om_pd_slots(1, make, ctx); }

int about_open(om_pop_state *g)
{
    if (pop_paint_open(&g->req, about_slots) || !(s_logo = pop_vram(32u + LOGO_BYTES))) return OM_E_FULL;
    om_v1_write(s_logo, om_pa_logo_lut, 16);
    om_v1_write_bytes(s_logo + 32u, om_pa_logo, LOGO_BYTES);
    om_pa_open(&g->pa, OM_PA_LIST_X1 - OM_PA_LIST_X0 + 1, OM_PA_ROWS, credit_width);
    return 0;
}

static void header_line(om_ut *slot, int face, const char *s, uint16_t ink, int base)
{
    pop_text(slot, face, s, OM_PA_TEXT_X1 - OM_PA_TEXT_X + 1, ink, pop_header_bg(), OM_PA_TEXT_X, base, 0);
}

static void about_header(void)
{
    uint16_t bg = pop_header_bg();
    om_v1_sprite(OM_PA_LOGO_X, OM_PA_LOGO_Y, s_logo + 32u, OM_PA_LOGO_W, OM_PA_LOGO_H, s_logo, 0, Z_POP_ICON);
    pop_spaced_text(&g_slot.label, "ABOUT", g_pop_style.acc2, bg, OM_PA_TEXT_X, OM_PA_BASE_LABEL);
    header_line(&g_slot.by, OM_FACE_LABEL, OM_PA_BY, g_pop_style.txt, OM_PA_BASE_BY);
    header_line(&g_slot.link, OM_FACE_SMALL, OM_PA_LINK, g_pop_style.acc2, OM_PA_BASE_LINK);
    pop_quad(OM_PA_TEXT_X, OM_PA_BASE_LINK + 2, OM_PA_TEXT_X + g_slot.link.w - 1, OM_PA_BASE_LINK + 2,
             pop_mix(bg, g_pop_style.acc2, 150), Z_POP_BAR);
    header_line(&g_slot.title, OM_FACE_TITLE, OM_VERSION_TAG, g_pop_style.txt, OM_PA_BASE_VER);
    header_line(&g_slot.meter, OM_FACE_SMALL, OM_VERSION_LINE2, g_pop_style.row, OM_PA_BASE_VER2);
}

static void credit_line(const om_pa *about, int i)
{   /* a line keeps its slot while the list scrolls: one new raster a step */
    const om_pa_line *line = &about->line[about->top + i];
    int name = line->kind == OM_PA_NAME;
    char text[LINE_CAP];
    pop_cat_max(text, line->s, line->len);
    pop_text(&g_slot.about_row[(about->top + i) % OM_PA_ROWS], name ? OM_FACE_LABEL : OM_FACE_SMALL, text,
             OM_PA_LIST_X1 - OM_PA_LIST_X0 + 1, name ? g_pop_style.txt : g_pop_style.row, g_pop_style.ov_eff, OM_PA_LIST_X0,
             pop_base(OM_PA_LIST_Y0 + i * OM_PA_ROW_H), 0);
}

static void credits_thumb(const om_pa *about)
{
    int height = (int)about->rows * OM_PA_ROW_H, y = OM_PA_LIST_Y0 + height * about->top / about->n;
    pop_quad(OM_PA_THUMB_X, OM_PA_LIST_Y0, OM_PA_THUMB_X + 1, OM_PA_LIST_Y0 + height - 1, pop_tint(g_pop_style.txt, 40),
             Z_POP_BAR);
    pop_quad(OM_PA_THUMB_X, y, OM_PA_THUMB_X + 1, y + height * about->rows / about->n - 1, g_pop_style.dim, Z_POP_BAR - 1);
}

void draw_about(const om_pa *about)
{
    int i;
    pop_panel_to(OM_PA_HDR_Y1);
    about_header();
    pop_spaced_text(&g_slot.heading, OM_PA_HEADING, g_pop_style.acc2, g_pop_style.ov_eff, OM_PA_LIST_X0,
                    pop_base(OM_PA_HEAD_Y));
    for (i = 0; i < about->rows && about->top + i < about->n; i++) credit_line(about, i);
    if (about->n > about->rows) credits_thumb(about);
    pop_footer(PF_ABOUT);
}
