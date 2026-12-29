/* menu/pop/onlineview.c -- the Aether Online popup drawn (pon.c opens it; ponline.h: its layout). DIAG.BIN's.
 * BSD-3-Clause. */
#include "pdraw.h"
#include "omlayout.h"
#include "om_fmt.h"
#include "popaint.h"
#include "v1.h"
#include "vdp2theme.h"

/* The Aether Online popup's view (layout: ponline.h). Only its own functions reach DIAG.BIN (--gc-sections) */
int om_pd_online_open(const om_pop_req *req, om_pon *online)
{
    uint32_t t, art;
    if (pop_paint_open(req, om_pd_slots_online) || !(art = pop_vram(OM_PO_NT * OM_PO_ART_BYTES))) return OM_E_FULL;
    for (t = 0; t < OM_PO_NT; t++) online->tex[t] = art + t * OM_PO_ART_BYTES;
    online->bg = (uint16_t)(g_style.ov_eff | 0x8000u);
    om_ut_icon(&g_slot.up, &om_icon_wordmark_s);
    om_ut_icon(&g_slot.down, &om_icon_wordmark_online);
    return 0;
}

/* a 0..256 breath over 2 s from the V-blank count (a triangle); 128 with Animations Off */
static uint32_t breath(void)
{
    uint32_t along = om_v2_vblanks() % 120u;
    return g_pop_fps ? (along < 60u ? along : 120u - along) * 256u / 60u : 128u;
}

/* an orbit: an ellipse, tilted -17 degrees as ring()'s or (tilt 0) level, pmod OM_V1_CLIP inside the user clip set
 * before; its comet with Animations, at the same z */
static void orbit(int cx, int cy, int rx, int ry, int tilt, uint16_t line_colour, uint16_t comet, uint16_t bg,
                  uint16_t pmod, int z)
{
    int tilt_cos = tilt ? 979 : 1024, tilt_sin = tilt ? 300 : 0;
    static const int16_t k_cosine[24] = { 1024, 989, 887, 724, 512, 265, 0, -265, -512, -724, -887, -989,
                                     -1024, -989, -887, -724, -512, -265, 0, 265, 512, 724, 887, 989 };
    int i, px = 0, py = 0;
    for (i = 0; i <= 24; i++) {
        int k = i % 24, ex = rx * k_cosine[k] / 1024, ey = ry * k_cosine[(k + 18) % 24] / 1024;
        int x = cx + (ex * tilt_cos + ey * tilt_sin) / 1024, y = cy + (ey * tilt_cos - ex * tilt_sin) / 1024;
        if (i) om_v1_line(px, py, x, y, line_colour | 0x8000u, pmod, z);
        px = x; py = y;
    }
    if (g_pop_fps) { /* the comet: once round every 4 s, a fading tail (ring()'s) */
        uint32_t along = om_v2_vblanks() % 240u, j;
        for (j = 0; j < 3; j++) {
            uint32_t point = (along / 10u + 24u - j) % 24u, tenths = along % 10u, sin_point = (point + 18u) % 24u;
            int cosine = k_cosine[point] + (k_cosine[(point + 1u) % 24u] - k_cosine[point]) * (int)tenths / 10;
            int sine = k_cosine[sin_point] + (k_cosine[(sin_point + 1u) % 24u] - k_cosine[sin_point])
                                            * (int)tenths / 10;
            int ex = rx * cosine / 1024, ey = ry * sine / 1024;
            int x = cx + (ex * tilt_cos + ey * tilt_sin) / 1024, y = cy + (ey * tilt_cos - ex * tilt_sin) / 1024;
            om_v1_quad(x - (j == 0), y - (j == 0), x, y, pop_mix(bg, comet, j == 0 ? 255u : j == 1 ? 140u
                                                                 : 70u) | 0x8000u, 0,
                       pmod, z);
        }
    }
}

static void thin_frame(int x0, int y0, int x1, int y1, uint16_t c, int z)
{
    pop_quad(x0, y0, x1, y0, c, z);
    pop_quad(x0, y1, x1, y1, c, z);
    pop_quad(x0, y0 + 1, x0, y1 - 1, c, z);
    pop_quad(x1, y0 + 1, x1, y1 - 1, c, z);
}

/* centred in x0..x1 when it fits, else from x0 (a marquee when selected, a fade otherwise: pop_scroll_text) */
static void tile_text(om_ut *slot, uint32_t scroll[2], const char *s, int x0, int x1, int base, int sel, uint16_t fg,
                      uint16_t bg,
                      uint16_t vis, int z)
{
    int box_w = x1 - x0 + 1, w = om_uf_width(&om_face_small, s);
    if (w <= box_w) pop_text(slot, OM_FACE_SMALL, s, 0, fg, bg, vis, x0 + (box_w - w) / 2, base, 0);
    else if (sel) pop_scroll_text(slot, scroll, OM_FACE_SMALL, s, x0, x1, base, fg, bg, vis, z);
    else pop_text(slot, OM_FACE_SMALL, s, box_w, fg, bg, vis, x0, base, 0);
}

static void online_header(const om_pon *online, uint16_t vis)
{
    uint16_t bg = pop_header_bg(), on = online->m.online, pill = pop_mix(bg, on ? GREEN : g_style.txt, on ? 70 : 34),
        dot = on ? GREEN : g_style.dim;
    int pw, x1 = OM_PO_PILL_X1, x0, y0 = OM_PO_PILL_Y0, y1 = OM_PO_PILL_Y1;
    om_v1_sprite(OM_PO_LOGO_X, OM_PO_LOGO_Y, OM_VRAM_FOOTLOGO, OM_FOOTLOGO_W, OM_FOOTLOGO_H, 0, 0, Z_POP_ICON);
    om_ut_colors(&g_slot.up, g_style.txt, bg, vis);
    om_ut_colors(&g_slot.down, g_style.acc2, bg, vis);
    om_ut_draw(&g_slot.up, OM_PO_MARK_X, OM_PO_MARK_Y0, 0, Z_POP_TEXT);
    om_ut_draw(&g_slot.down, OM_PO_MARK_X, OM_PO_MARK_Y1, 0, Z_POP_TEXT);
    /* the orbit, right of the lockup, behind the pill */
    om_v1_clip(OM_PO_MARK_X + g_slot.up.w + 10, BOX(PB_HDR)->y0 + 1, BOX(PB_HDR)->x1 - 1, OM_PO_HDR_Y1 - 1, Z_POP_CLIP);
    /* a level ring, behind the pill */
    orbit(214, 29, 96, 10, 0, pop_mix(bg, g_style.acc2, 90), g_style.txt, bg, OM_V1_CLIP, Z_POP_ORBIT);
    /* the pill: "ONLINE" with a green dot, or "OFFLINE" */
    om_ut_text(&g_slot.label, OM_FACE_SMALL, on ? "ONLINE" : "OFFLINE", 0);
    pw = 6 + 5 + 4 + g_slot.label.w + 6;
    x0 = x1 - pw + 1;
    pop_quad(x0 + 1, y0, x1 - 1, y1, pill, Z_POP_BAR);
    pop_quad(x0, y0 + 1, x1, y1 - 1, pill, Z_POP_BAR);
    pop_quad(x0 + 6, (y0 + y1) / 2 - 1, x0 + 10, (y0 + y1) / 2 + 1, dot, Z_POP_ICON);
    pop_quad(x0 + 7, (y0 + y1) / 2 - 2, x0 + 9, (y0 + y1) / 2 + 2, dot, Z_POP_ICON);
    om_ut_colors(&g_slot.label, on ? g_style.txt : g_style.row, pill, vis);
    om_ut_draw_base(&g_slot.label, x0 + 15, (y0 + y1 + 1) / 2 + om_face_small.mid, 0, Z_POP_TEXT);
}

static void connect_button(const om_pon *online, uint16_t vis)
{
    int sel = online->m.sel == 0, y0 = OM_PO_GO_Y0, y1 = OM_PO_GO_Y1, x0 = OM_PO_X0, x1 = OM_PO_X1;
    int orb_x = x0 + 4, orb_y = (y0 + y1 + 1) / 2 - OM_PO_ORB / 2, half = OM_PO_ORB / 2;
    /* a white mark */
    uint16_t bg = sel ? pop_bar_bg() : pop_mix(g_style.ov_eff, g_style.txt, 22), orb_bg = pop_mix(g_style.ov_eff,
                                                                      0x8000u, 120);
    pop_quad(x0, y0, x1, y1, bg, Z_POP_BAR);
    /* z: the fill (Z_POP_BAR), in front of it the frame and the emblem (Z_POP_ICON),
        then the mark and text (Z_POP_TEXT): no two
     * overlapping parts share a z (VDP1 sorts equal ones in no set order) */
    if (sel) {
        thin_frame(x0, y0, x1, y1, pop_mix(bg, g_style.acc2, 150 + breath() * 105u / 256u), Z_POP_ICON);
        pop_quad(x0, y0 + 1, x0 + 1, y1 - 1, g_style.acc2, Z_POP_TEXT);
    } else
        thin_frame(x0, y0, x1, y1, pop_mix(g_style.ov_eff, g_style.txt, 45), Z_POP_ICON);
    /* the emblem: the Aether mark (the loading footer's logo) on a rounded accent tile */
    pop_quad(orb_x + 2, orb_y, orb_x + OM_PO_ORB - 3, orb_y + OM_PO_ORB - 1, orb_bg, Z_POP_ICON);
    pop_quad(orb_x, orb_y + 2, orb_x + OM_PO_ORB - 1, orb_y + OM_PO_ORB - 3, orb_bg, Z_POP_ICON);
    pop_quad(orb_x + 1, orb_y + 1, orb_x + OM_PO_ORB - 2, orb_y + OM_PO_ORB - 2, orb_bg, Z_POP_ICON);
    /* its rim */
    if (sel)
        thin_frame(orb_x, orb_y, orb_x + OM_PO_ORB - 1, orb_y + OM_PO_ORB - 1, pop_mix(orb_bg, g_style.acc2, 110),
                   Z_POP_TEXT);
    om_v1_sprite(orb_x + half - OM_FOOTLOGO_W / 2, orb_y + half - OM_FOOTLOGO_H / 2, OM_VRAM_FOOTLOGO, OM_FOOTLOGO_W,
                 OM_FOOTLOGO_H, 0, 0, Z_POP_TEXT);
    /* its line, and an arrow at the right */
    pop_text(&g_slot.title, OM_FACE_TITLE, om_po_title(&online->m), 0, g_style.txt, bg, vis, OM_PO_GO_TX,
         (y0 + y1 + 1) / 2 + om_face_title.mid, 0);
    {
        int tip_x = x1 - 10, tip_y = (y0 + y1 + 1) / 2;
        uint16_t arrow = (sel ? g_style.acc2 : g_style.dim) | 0x8000u;
        om_v1_line(tip_x - 3, tip_y - 4, tip_x, tip_y, arrow, 0, Z_POP_TEXT);
        om_v1_line(tip_x, tip_y, tip_x - 3, tip_y + 4, arrow, 0, Z_POP_TEXT);
        om_v1_line(tip_x - 4, tip_y - 4, tip_x - 1, tip_y, arrow, 0, Z_POP_TEXT);
        om_v1_line(tip_x - 1, tip_y, tip_x - 4, tip_y + 4, arrow, 0, Z_POP_TEXT);
    }
}

static void folder_tile(const om_pon *online, uint32_t t, uint16_t vis)
{
    int x0 = om_po_tile_x0(t), x1 = x0 + OM_PO_TILE_W - 1, y0 = OM_PO_TILE_Y0, y1 = OM_PO_TILE_Y1;
    int sel = online->m.sel == t + 1u, ready = om_po_ready(&online->m, t);
    int art_x = x0 + (OM_PO_TILE_W - OM_PO_ART) / 2, art_y = y0 + OM_PO_ART_DY;
    uint16_t bg = sel ? pop_bar_bg() : ready ? pop_mix(g_style.ov_eff, g_style.txt, 18) : pop_mix(g_style.ov_eff,
                                                                      0x8000u, 60);
    char count[16];
    pop_quad(x0, y0, x1, y1, bg, Z_POP_BAR);
    if (sel) {
        thin_frame(x0, y0, x1, y1, ready ? pop_mix(bg, g_style.acc2, 150 + breath() * 105u / 256u)
                   : pop_mix(bg, g_style.gold, 150), Z_POP_ICON);
        pop_quad(x0 + 1, y1 - 2, x1 - 1, y1 - 1, ready ? g_style.acc2 : g_style.gold, Z_POP_ICON);   /* the lit edge */
    } else
        thin_frame(x0, y0, x1, y1, pop_mix(g_style.ov_eff, g_style.txt, ready ? 45 : 28), Z_POP_ICON);
    if (online->art[t] != OM_PON_NONE && online->rows[t])          /* the folder's art, as far as it is read */
        om_v1_sprite(art_x, art_y, online->tex[t], OM_PO_ART, online->rows[t], 0, 0, Z_POP_ICON);
    if (online->art[t] == OM_PON_NONE || online->rows[t] < OM_PO_ART) {
        int well_y = online->art[t] == OM_PON_NONE ? art_y : art_y + online->rows[t];
        uint16_t well = pop_mix(bg, 0x8000u, 90);
        /* a soft pulse */
        if (online->art[t] == OM_PON_LOADING) well = pop_mix(well, g_style.txt, 10 + breath() * 24u / 256u);
        pop_quad(art_x, well_y, art_x + OM_PO_ART - 1, art_y + OM_PO_ART - 1, well, Z_POP_ICON);
        if (online->art[t] == OM_PON_NONE) { /* no art: the Aether mark in its orbit (inside the well) */
            orbit(art_x + OM_PO_ART / 2, art_y + OM_PO_ART / 2, 28, 9, 1, pop_mix(well, ready ? g_style.acc2
                                                                      : g_style.dim, 150), g_style.txt, well, 0,
                  Z_POP_TEXT);
            om_v1_sprite(art_x + (OM_PO_ART - OM_FOOTLOGO_W) / 2, art_y + (OM_PO_ART - OM_FOOTLOGO_H) / 2,
                         OM_VRAM_FOOTLOGO,
                         OM_FOOTLOGO_W, OM_FOOTLOGO_H, 0, 0, Z_POP_TEXT - 1);
        }
    }
    tile_text(&g_slot.row[t], g_scroll[SCROLL_ROW + t], om_po_name[t], x0 + 4, x1 - 4, OM_PO_NAME_BASE, sel,
              ready ? (sel ? g_style.txt : g_style.row) : g_style.dim, bg, vis, Z_POP_MARQUEE - 2 * (int)t);
    om_po_count(&online->m, t, count);
    tile_text(&g_slot.row_value[t], g_scroll[SCROLL_SIDE], count, x0 + 4, x1 - 4, OM_PO_COUNT_BASE, 0,
              ready ? (sel ? g_style.acc2 : g_style.dim) : pop_mix(bg, g_style.dim, 170), bg, vis, Z_POP_MARQUEE - 8);
}

void om_pd_online_draw(const om_pon *online, uint16_t vis, uint32_t frame)
{
    const char *note = om_po_note(&online->m);
    uint32_t t;
    int ready = !online->m.sel || om_po_ready(&online->m, online->m.sel - 1u), w;
    (void)frame;
    om_ut_budget_us(6000);
    pop_panel_to(OM_PO_HDR_Y1);
    online_header(online, vis);
    connect_button(online, vis);
    for (t = 0; t < OM_PO_NT; t++) folder_tile(online, t, vis);
    /* the note: what the selection does, or why a dimmed folder cannot open */
    w = om_uf_width(&om_face_small, note);
    pop_scroll_text(&g_slot.message, g_scroll[SCROLL_TITLE], OM_FACE_SMALL, note, w < OM_PO_X1 - OM_PO_X0 + 1
                    ? (OM_PO_X0 + OM_PO_X1 + 1 - w) / 2
            : OM_PO_X0, OM_PO_X1, OM_PO_NOTE_BASE, ready ? g_style.row : g_style.gold, g_style.ov_eff, vis,
                Z_POP_MARQUEE - 10);
    pop_footer(PF_ONLINE, vis);
}
