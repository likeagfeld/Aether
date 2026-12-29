/* menu/pop/onlineview.c -- the Aether Online popup drawn (pon.c opens it; ponline.h: its layout). DIAG.BIN's.
 * BSD-3-Clause. */
#include "pdraw.h"
#include "om_fmt.h"
#include "omlayout.h"
#include "popaint.h"
#include "v1.h"
#include "vdp2theme.h"

int om_pd_online_open(const om_pop_req *req, om_pon *online)
{
    uint32_t t, art;
    if (pop_paint_open(req, om_pd_slots_online) || !(art = pop_vram(OM_PO_NT * OM_PO_ART_BYTES))) return OM_E_FULL;
    for (t = 0; t < OM_PO_NT; t++) online->tex[t] = art + t * OM_PO_ART_BYTES;
    online->bg = (uint16_t)(g_pop_style.ov_eff | 0x8000u);
    om_ut_icon(&g_slot.up, &om_icon_wordmark_s);
    om_ut_icon(&g_slot.down, &om_icon_wordmark_online);
    return 0;
}

/* --- small parts --- */
static uint32_t breath(void)
{   /* 0 to 256 and back in 2 s; 128 with Animations Off */
    uint32_t along = om_v2_vblanks() % 120u;
    return g_pop_fps ? (along < 60u ? along : 120u - along) * 256u / 60u : 128u;
}

static uint16_t breathing_edge(uint16_t bg) { return pop_mix(bg, g_pop_style.acc2, 150 + breath() * 105u / 256u); }

static void thin_frame(int x0, int y0, int x1, int y1, uint16_t colour, int z)
{
    pop_quad(x0, y0, x1, y0, colour, z);
    pop_quad(x0, y1, x1, y1, colour, z);
    pop_quad(x0, y0 + 1, x0, y1 - 1, colour, z);
    pop_quad(x1, y0 + 1, x1, y1 - 1, colour, z);
}

static void aether_mark(int x, int y, int z)
{
    om_v1_sprite(x, y, OM_VRAM_FOOTLOGO, OM_FOOTLOGO_W, OM_FOOTLOGO_H, 0, 0, z);
}

/* --- the header --- */
static void status_pill(int on)
{   /* "ONLINE" with a green dot, or "OFFLINE", its right edge fixed */
    int x0, x1 = OM_PO_PILL_X1, y0 = OM_PO_PILL_Y0, y1 = OM_PO_PILL_Y1, mid = (y0 + y1) / 2;
    uint16_t bg = pop_mix(pop_header_bg(), on ? GREEN : g_pop_style.txt, on ? 70 : 34), dot = on ? GREEN : g_pop_style.dim;
    om_ut_text(&g_slot.label, OM_FACE_SMALL, on ? "ONLINE" : "OFFLINE", 0);
    x0 = x1 - g_slot.label.w - 20;
    pop_quad(x0 + 1, y0, x1 - 1, y1, bg, Z_POP_BAR);
    pop_quad(x0, y0 + 1, x1, y1 - 1, bg, Z_POP_BAR);
    pop_quad(x0 + 6, mid - 1, x0 + 10, mid + 1, dot, Z_POP_ICON);
    pop_quad(x0 + 7, mid - 2, x0 + 9, mid + 2, dot, Z_POP_ICON);
    om_ut_colors(&g_slot.label, on ? g_pop_style.txt : g_pop_style.row, bg, g_pop_vis);
    om_ut_draw_base(&g_slot.label, x0 + 15, (y0 + y1 + 1) / 2 + om_face_small.mid, 0, Z_POP_TEXT);
}

static void online_header(int on)
{
    const om_pbox *header = BOX(PB_HDR);
    uint16_t bg = pop_header_bg();
    pop_orbit orbit = { 214, 29, 96, 10, 0, pop_mix(bg, g_pop_style.acc2, 90), g_pop_style.txt, bg, OM_V1_CLIP, Z_POP_ORBIT,
                        Z_POP_ORBIT };
    aether_mark(OM_PO_LOGO_X, OM_PO_LOGO_Y, Z_POP_ICON);
    om_ut_colors(&g_slot.up, g_pop_style.txt, bg, g_pop_vis);
    om_ut_colors(&g_slot.down, g_pop_style.acc2, bg, g_pop_vis);
    om_ut_draw(&g_slot.up, OM_PO_MARK_X, OM_PO_MARK_Y0, 0, Z_POP_TEXT);
    om_ut_draw(&g_slot.down, OM_PO_MARK_X, OM_PO_MARK_Y1, 0, Z_POP_TEXT);
    om_v1_clip(OM_PO_MARK_X + g_slot.up.w + 10, header->y0 + 1, header->x1 - 1, OM_PO_HDR_Y1 - 1, Z_POP_CLIP);
    pop_orbit_draw(&orbit);
    status_pill(on);
}

/* --- the connect item ---
 * no two overlapping parts share a z: VDP1 sorts equal ones in no set order */
static void connect_emblem(int x, int y, int sel)
{   /* the Aether mark on a rounded tile, with a rim when selected */
    int x1 = x + OM_PO_ORB - 1, y1 = y + OM_PO_ORB - 1, half = OM_PO_ORB / 2;
    uint16_t bg = pop_tint(POP_BLACK, 120);
    pop_quad(x + 2, y, x1 - 2, y1, bg, Z_POP_ICON);
    pop_quad(x, y + 2, x1, y1 - 2, bg, Z_POP_ICON);
    pop_quad(x + 1, y + 1, x1 - 1, y1 - 1, bg, Z_POP_ICON);
    if (sel) thin_frame(x, y, x1, y1, pop_mix(bg, g_pop_style.acc2, 110), Z_POP_TEXT);
    aether_mark(x + half - OM_FOOTLOGO_W / 2, y + half - OM_FOOTLOGO_H / 2, Z_POP_TEXT);
}

static void connect_arrow(int tip_x, int tip_y, uint16_t colour)
{   /* two pixels thick */
    int x;
    for (x = tip_x; x >= tip_x - 1; x--) {
        om_v1_line(x - 3, tip_y - 4, x, tip_y, colour | 0x8000u, 0, Z_POP_TEXT);
        om_v1_line(x, tip_y, x - 3, tip_y + 4, colour | 0x8000u, 0, Z_POP_TEXT);
    }
}

static void connect_item(const om_po *model)
{
    int x0 = OM_PO_X0, x1 = OM_PO_X1, y0 = OM_PO_GO_Y0, y1 = OM_PO_GO_Y1, mid = (y0 + y1 + 1) / 2;
    int sel = model->sel == 0;
    uint16_t bg = sel ? pop_bar_bg() : pop_tint(g_pop_style.txt, 22);
    pop_quad(x0, y0, x1, y1, bg, Z_POP_BAR);
    thin_frame(x0, y0, x1, y1, sel ? breathing_edge(bg) : pop_tint(g_pop_style.txt, 45), Z_POP_ICON);
    if (sel) pop_quad(x0, y0 + 1, x0 + 1, y1 - 1, g_pop_style.acc2, Z_POP_TEXT);
    connect_emblem(x0 + 4, mid - OM_PO_ORB / 2, sel);
    pop_text(&g_slot.title, OM_FACE_TITLE, om_po_title(model), 0, g_pop_style.txt, bg, OM_PO_GO_TX, mid + om_face_title.mid,
             0);
    connect_arrow(x1 - 10, mid, sel ? g_pop_style.acc2 : g_pop_style.dim);
}

/* --- a folder's tile --- */
static void tile_box(int x0, int sel, int ready, uint16_t bg)
{
    int x1 = x0 + OM_PO_TILE_W - 1, y0 = OM_PO_TILE_Y0, y1 = OM_PO_TILE_Y1;
    uint16_t edge = pop_tint(g_pop_style.txt, ready ? 45 : 28);
    if (sel) edge = ready ? breathing_edge(bg) : pop_mix(bg, g_pop_style.gold, 150);
    pop_quad(x0, y0, x1, y1, bg, Z_POP_BAR);
    thin_frame(x0, y0, x1, y1, edge, Z_POP_ICON);
    if (sel) pop_quad(x0 + 1, y1 - 2, x1 - 1, y1 - 1, ready ? g_pop_style.acc2 : g_pop_style.gold, Z_POP_ICON);
}

static void no_art(int x, int y, int ready, uint16_t well)
{   /* the Aether mark in its orbit */
    pop_orbit orbit = { x + OM_PO_ART / 2, y + OM_PO_ART / 2, 28, 9, 1,
                        pop_mix(well, ready ? g_pop_style.acc2 : g_pop_style.dim, 150), g_pop_style.txt, well, 0, Z_POP_TEXT,
                        Z_POP_TEXT };
    pop_orbit_draw(&orbit);
    aether_mark(x + (OM_PO_ART - OM_FOOTLOGO_W) / 2, y + (OM_PO_ART - OM_FOOTLOGO_H) / 2, Z_POP_TEXT - 1);
}

static void tile_art(const om_pon *online, uint32_t t, int x, int ready, uint16_t bg)
{   /* the folder's art as far as it is read, and a well in place of the rest */
    int y = OM_PO_TILE_Y0 + OM_PO_ART_DY, none = online->art[t] == OM_PON_NONE, rows = none ? 0 : online->rows[t];
    uint16_t well = pop_mix(bg, POP_BLACK, 90);
    if (rows) om_v1_sprite(x, y, online->tex[t], OM_PO_ART, rows, 0, 0, Z_POP_ICON);
    if (rows >= OM_PO_ART) return;
    if (online->art[t] == OM_PON_LOADING) well = pop_mix(well, g_pop_style.txt, 10 + breath() * 24u / 256u);
    pop_quad(x, y + rows, x + OM_PO_ART - 1, y + OM_PO_ART - 1, well, Z_POP_ICON);
    if (none) no_art(x, y, ready, well);
}

static void tile_text(om_ut *slot, uint32_t scroll[2], const char *s, int tile_x0, int base, int scrolls, uint16_t fg,
                      uint16_t bg, int z)
{   /* centred; wider than the tile: a marquee, or cut with a fade */
    int x0 = tile_x0 + 4, x1 = tile_x0 + OM_PO_TILE_W - 5, box_w = x1 - x0 + 1, w = om_uf_width(&om_face_small, s);
    if (w <= box_w) pop_text(slot, OM_FACE_SMALL, s, 0, fg, bg, x0 + (box_w - w) / 2, base, 0);
    else if (scrolls) pop_scroll_text(slot, scroll, OM_FACE_SMALL, s, x0, x1, base, fg, bg, z);
    else pop_text(slot, OM_FACE_SMALL, s, box_w, fg, bg, x0, base, 0);
}

static void folder_tile(const om_pon *online, uint32_t t)
{
    int x0 = om_po_tile_x0(t), sel = online->m.sel == t + 1u, ready = om_po_ready(&online->m, t);
    uint16_t bg = sel ? pop_bar_bg() : ready ? pop_tint(g_pop_style.txt, 18) : pop_tint(POP_BLACK, 60);
    uint16_t name_ink = g_pop_style.dim, count_ink = pop_mix(bg, g_pop_style.dim, 170);
    char count[16];
    if (ready) {
        name_ink = sel ? g_pop_style.txt : g_pop_style.row;
        count_ink = sel ? g_pop_style.acc2 : g_pop_style.dim;
    }
    tile_box(x0, sel, ready, bg);
    tile_art(online, t, x0 + (OM_PO_TILE_W - OM_PO_ART) / 2, ready, bg);
    tile_text(&g_slot.row[t], g_scroll[SCROLL_ROW + t], om_po_name[t], x0, OM_PO_NAME_BASE, sel, name_ink, bg,
              Z_POP_MARQUEE - 2 * (int)t);
    om_po_count(&online->m, t, count);
    tile_text(&g_slot.row_value[t], g_scroll[SCROLL_SIDE], count, x0, OM_PO_COUNT_BASE, 0, count_ink, bg,
              Z_POP_MARQUEE - 8);
}

/* --- the popup --- */
static void note_line(const om_po *model)
{   /* what the selection does, or why a dimmed folder cannot open */
    const char *note = om_po_note(model);
    int ready = !model->sel || om_po_ready(model, model->sel - 1u), w = om_uf_width(&om_face_small, note);
    int x0 = w < OM_PO_X1 - OM_PO_X0 + 1 ? (OM_PO_X0 + OM_PO_X1 + 1 - w) / 2 : OM_PO_X0;
    pop_scroll_text(&g_slot.message, g_scroll[SCROLL_TITLE], OM_FACE_SMALL, note, x0, OM_PO_X1, OM_PO_NOTE_BASE,
                    ready ? g_pop_style.row : g_pop_style.gold, g_pop_style.ov_eff, Z_POP_MARQUEE - 10);
}

void om_pd_online_draw(const om_pon *online, uint16_t vis, uint32_t frame)
{
    uint32_t t;
    (void)frame;
    pop_paint_begin(vis);
    pop_panel_to(OM_PO_HDR_Y1);
    online_header(online->m.online);
    connect_item(&online->m);
    for (t = 0; t < OM_PO_NT; t++) folder_tile(online, t);
    note_line(&online->m);
    pop_footer(PF_ONLINE);
}
