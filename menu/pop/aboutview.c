/* menu/pop/aboutview.c -- the About popup (pabout.h: its layout and the credits). BSD-3-Clause. */
#include "popviews.h"
#include <string.h>
#include "om_fmt.h"
#include "popaint.h"
#include "v1.h"
#include "version.h"

static uint32_t s_logo;                     /* About: the logo's LUT, its texture 32 B on */

#define LOGO_BYTES (OM_PA_LOGO_W * OM_PA_LOGO_H / 2u)

static int about_text_width(int kind, const char *s, int len)
{   /* pabout.h om_pa_width: a name in the label face (9 px SemiBold), its project line in the small face */
    char name[256];
    if (len > 255) len = 255;
    memcpy(name, s, (size_t)len);
    name[len] = 0;
    return om_uf_width(kind == OM_PA_NAME ? &om_face_label : &om_face_small, name);
}

static int about_slots(om_pd_slotfn make, void *ctx) { return om_pd_slots(1, make, ctx); }

int about_open(om_pop_state *g)
{   /* its own slots, the logo (LUT and texture, written once), the credits wrapped to the list */
    if (pop_paint_open(&g->req, about_slots) || !(s_logo = pop_vram(32u + LOGO_BYTES))) return OM_E_FULL;
    om_v1_write(s_logo, om_pa_logo_lut, 16);
    om_v1_write_bytes(s_logo + 32u, om_pa_logo, LOGO_BYTES);
    om_pa_open(&g->pa, OM_PA_LIST_X1 - OM_PA_LIST_X0 + 1, OM_PA_ROWS, about_text_width);
    return 0;
}

void draw_about(om_pop_state *g, uint16_t vis)
{
    const om_pa *about = &g->pa;
    uint16_t bg = pop_header_bg(), i;
    int x = OM_PA_TEXT_X, w = OM_PA_TEXT_X1 - OM_PA_TEXT_X + 1, list_w = OM_PA_LIST_X1 - OM_PA_LIST_X0 + 1;
    char text[256];
    pop_panel_to(OM_PA_HDR_Y1);
    om_v1_sprite(OM_PA_LOGO_X, OM_PA_LOGO_Y, s_logo + 32u, OM_PA_LOGO_W, OM_PA_LOGO_H, s_logo, 0, Z_POP_ICON);
    pop_spaced_text(&g_slot.label, "ABOUT", g_style.acc2, bg, vis, x, OM_PA_BASE_LABEL);
    pop_text(&g_slot.by, OM_FACE_LABEL, OM_PA_BY, w, g_style.txt, bg, vis, x, OM_PA_BASE_BY, 0);
    pop_text(&g_slot.link, OM_FACE_SMALL, OM_PA_LINK, w, g_style.acc2, bg, vis, x, OM_PA_BASE_LINK, 0);
    /* a link */
    pop_quad(x, OM_PA_BASE_LINK + 2, x + g_slot.link.w - 1, OM_PA_BASE_LINK + 2, pop_mix(bg, g_style.acc2, 150),
             Z_POP_BAR);
    pop_text(&g_slot.title, OM_FACE_TITLE, OM_VERSION_TAG, w, g_style.txt, bg, vis, x, OM_PA_BASE_VER, 0);
    /* the version: About has no meter */
    pop_text(&g_slot.meter, OM_FACE_SMALL, OM_VERSION_LINE2, w, g_style.row, bg, vis, x, OM_PA_BASE_VER2, 0);
    pop_spaced_text(&g_slot.heading, OM_PA_HEADING, g_style.acc2, g_style.ov_eff, vis, OM_PA_LIST_X0,
                    pop_base(OM_PA_HEAD_Y));
    for (i = 0; i < about->rows && about->top + i < about->n; i++) {
        const om_pa_line *line = &about->line[about->top + i];
        int name = line->kind == OM_PA_NAME;
        memcpy(text, line->s, line->len);
        text[line->len] = 0;
        pop_text(&g_slot.about_row[(about->top + i) % OM_PA_ROWS], name ? OM_FACE_LABEL : OM_FACE_SMALL, text, list_w,
                 name ? g_style.txt : g_style.row, g_style.ov_eff,
             vis, OM_PA_LIST_X0, pop_base(OM_PA_LIST_Y0 + i * OM_PA_ROW_H), 0);
    }
    if (about->n > about->rows) {                                         /* the scroll thumb */
        int height = (int)about->rows * OM_PA_ROW_H, thumb_y = OM_PA_LIST_Y0 + height * about->top / about->n,
            thumb_h = height * about->rows / about->n;
        pop_quad(OM_PA_THUMB_X, OM_PA_LIST_Y0, OM_PA_THUMB_X + 1, OM_PA_LIST_Y0 + height - 1,
                 pop_mix(g_style.ov_eff, g_style.txt, 40), Z_POP_BAR);
        pop_quad(OM_PA_THUMB_X, thumb_y, OM_PA_THUMB_X + 1, thumb_y + thumb_h - 1, g_style.dim, Z_POP_BAR - 1);
    }
    pop_footer(PF_ABOUT, vis);
}
