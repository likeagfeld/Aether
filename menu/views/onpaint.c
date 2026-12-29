/* menu/views/onpaint.c -- the Aether Online screens' text slots, colours, boxes and marks. BSD-3-Clause. */
#include "onpaint.h"
#include <string.h>
#include "art.h"
#include "marquee.h"
#include "omlayout.h"
#include "ondraw.h"
#include "uiline.h"
#include "v1.h"
#include "vdp2theme.h"

int g_layer;

/* text slots by width class, handed out in drawing order each frame: a screen draws its strings in the same order
 * every frame, so a slot re-rasterises only when its string changes (uitext.h) */
#define POOL_START OM_VRAM_SAVER

#define POOL_END OM_VRAM_VERTAG_L

static const uint8_t k_alloc_order[SLOT_CLASSES] = { SLOT_TITLE, SLOT_MEDIUM, SLOT_SMALL, SLOT_WIDE };

#define N_TITLE 2
#define N_WIDE 6
#define N_MEDIUM 16
#define N_SMALL 16
#define N_TABLES 21 /* colour tables for the tags and the pings: what the pool has left */
#define N_BADGES 7
#define N_DIGITS 11                                     /* the ping's 0-9 and '-' */

static om_ut s_title_slot[N_TITLE], s_wide_slot[N_WIDE], s_medium_slot[N_MEDIUM], s_small_slot[N_SMALL],
    s_badge[N_BADGES], s_digit[N_DIGITS];
static om_ut *const k_slots[SLOT_CLASSES] = { s_title_slot, s_wide_slot, s_medium_slot, s_small_slot };
static const uint8_t k_slot_count[SLOT_CLASSES] = { N_TITLE, N_WIDE, N_MEDIUM, N_SMALL };
/* wide: the bar; small: a seat's tag */
static const uint8_t k_slot_cap8[SLOT_CLASSES] = { 224 / 8, 304 / 8, 120 / 8, 80 / 8 };

#define SLOT_BYTES(cap, h) (32u + (((cap) / 2u * (h) + 31u) & ~31u) + ((cap) >= 128u ? 96u : 0u))

typedef char pool_fits[N_TITLE * SLOT_BYTES(224u, 18u) + N_WIDE * SLOT_BYTES(304u, 14u) + N_MEDIUM * SLOT_BYTES(120u,
                                                                      14u) + N_SMALL * SLOT_BYTES(80u, 14u) +
                       N_BADGES * SLOT_BYTES(24u, 11u) + N_DIGITS * SLOT_BYTES(8u,
                                                                      14u) + N_TABLES * 32u <= POOL_END - POOL_START
                                                                      ? 1 : -1];

static om_ut s_table[N_TABLES];                         /* only their LUTs */
static uint8_t s_tables_used, s_next_slot[SLOT_CLASSES];   /* this frame's */
enum { SLOTS_NOT_MADE, SLOTS_MADE, SLOTS_TOO_MANY };
static uint8_t s_slots;
#define WIDE_PAST_SCENE   3 /* the connect screen: its scene's logo and lines lie over the first ones */
#define CONNECT_SCENE_END (OM_VRAM_SAVER + 0x85E0u)     /* interstitial.c VRAM_END */
static const om_icon *s_badge_shown[N_BADGES];

static uint32_t s_last_frame;
static uint8_t s_connecting;
static const om_style *s_style;
uint16_t g_text_fade;
uint16_t g_colour[C_COUNT];
static uint16_t s_pen_ink, s_pen_paper;
uint8_t g_text_align;
int16_t g_text_max_w;
uint8_t g_text_scroll; /* the next text marquees when wider than g_text_max_w (the menu's) */
uint32_t g_on_frame;
static uint32_t s_selected_at, s_selected_key;          /* when the selection last changed: the marquees restart */
uint32_t g_on_fps = 6000;

void om_ondraw_fps(uint32_t fps) { g_on_fps = fps; }
static int slots_make(void)
{   /* 1: they fit */
    int k, i, full = 0, small_h = om_uf_height(&om_face_small);
    uint32_t pool = POOL_START, end = POOL_END;
    om_ut_pool_swap(&pool, &end);                       /* om_ut_alloc hands out the saver range until swapped back */
    for (k = 0; k < SLOT_CLASSES; k++) {
        int class = k_alloc_order[k], h = class == SLOT_TITLE ? om_uf_height(&om_face_title) : small_h;
        for (i = 0; i < k_slot_count[class]; i++)
            full |= om_ut_alloc(&k_slots[class][i], k_slot_cap8[class] * 8, h);
    }
    if (s_wide_slot[WIDE_PAST_SCENE].lut < CONNECT_SCENE_END) full = 1;
    for (i = 0; i < N_BADGES; i++) full |= om_ut_alloc(&s_badge[i], 24, 11);
    for (i = 0; i < N_DIGITS; i++) full |= om_ut_alloc(&s_digit[i], 8, small_h);
    om_ut_pool_swap(&pool, &end);
    for (i = 0; i < N_TABLES; i++) s_table[i].lut = pool + 32u * (uint32_t)i;
    return !full;
}

static void slots_lost(void)
{
    int k, i;
    for (k = 0; k < SLOT_CLASSES; k++)
        for (i = 0; i < k_slot_count[k]; i++) { k_slots[k][i].key = 0; k_slots[k][i].lut_ok = 0; }
    for (i = 0; i < N_BADGES; i++) { s_badge_shown[i] = 0; s_badge[i].lut_ok = 0; }
    for (i = 0; i < N_DIGITS; i++) { s_digit[i].key = 0; s_digit[i].lut_ok = 0; }
    for (i = 0; i < N_TABLES; i++) s_table[i].lut_ok = 0;
}

static void colours_set(const om_style *style)
{
    g_colour[C_TEXT] = style->txt;
    g_colour[C_ROW] = style->row;
    g_colour[C_DIM] = style->dim;
    g_colour[C_ACCENT] = style->acc;
    g_colour[C_ACCENT2] = style->acc2;
    g_colour[C_GREEN] = ON_RGB(0x45D483);
    g_colour[C_AMBER] = ON_RGB(0xF5B942);
    g_colour[C_RED] = ON_RGB(0xFF7A6B);
    g_colour[C_LIGHT] = ON_RGB(0xC9D3EA);
    g_colour[C_PALE] = ON_RGB(0xD5E2FF);
    g_colour[C_PANEL] = style->list_eff;
    g_colour[C_EDGE] = om_ui_mix(style->list_eff, style->acc2, 80);
    g_colour[C_DIALOG] = style->ov_eff;
}

int on_paint_begin(const om_style *style, uint16_t fade, uint32_t frame, uint32_t selection, int connecting)
{
    int lost;
    if (!s_slots) s_slots = slots_make() ? SLOTS_MADE : SLOTS_TOO_MANY;
    if (s_slots != SLOTS_MADE) return -1;
    s_style = style;
    g_text_fade = fade;
    /* after a gap the saver range may hold another owner's pixels; the connect screen's logo is there too */
    lost = frame != s_last_frame + 1u || connecting != s_connecting;
    if (lost) slots_lost();
    s_connecting = (uint8_t)connecting;
    s_last_frame = g_on_frame = frame;
    if (selection != s_selected_key) { s_selected_key = selection; s_selected_at = frame; }
    memset(s_next_slot, 0, sizeof s_next_slot);
    if (connecting) s_next_slot[SLOT_WIDE] = WIDE_PAST_SCENE;
    s_tables_used = 0;
    g_layer = 0;
    colours_set(style);
    return lost;
}

uint16_t on_backdrop(int x, int y) { return (uint16_t)(om_v2_bg_at(x, y) | 0x8000u); }

void on_rect(int x0, int y0, int x1, int y1, uint16_t col, int z)
{
    om_v1_quad(x0, y0, x1, y1, col | 0x8000u, 0, 0, LAYER(z));
}

void on_box(int x0, int y0, int x1, int y1, uint16_t fill, uint16_t edge)
{   /* a panel: its 1 px edge, then its fill */
    on_rect(x0, y0, x1, y1, edge, Z_ON_PANEL);
    on_rect(x0 + 1, y0 + 1, x1 - 1, y1 - 1, fill, Z_ON_PANEL - 1);
}

void on_pen(uint16_t ink, uint16_t paper) { s_pen_ink = ink; s_pen_paper = paper; }

int on_text_w(const char *s) { return om_uf_width(&om_face_small, s); }

static int spare_class(int class, const char *s, int max_w, int spaced)
{   /* a full class: a free slot of another one that holds the text, SLOT_CLASSES if there is none */
    if ((class == SLOT_WIDE || class == SLOT_SMALL) && s_next_slot[SLOT_MEDIUM] < N_MEDIUM) return SLOT_MEDIUM;
    return class == SLOT_MEDIUM && s_next_slot[SLOT_SMALL] < N_SMALL && ((max_w > 0 && max_w <= 80) ||
                                                                      on_text_w(s) + (spaced ? (int)strlen(s)
                                                                      : 0) <= 80) ? SLOT_SMALL : SLOT_CLASSES;
}

int on_small_slot(void) { return s_next_slot[SLOT_SMALL] < N_SMALL ? SLOT_SMALL : SLOT_MEDIUM; }

uint32_t on_colour_table(uint16_t ink, uint16_t paper)
{   /* a colour table of these two for this frame */
    int i;
    for (i = 0; i < s_tables_used; i++) if (s_table[i].fg == ink && s_table[i].bg == paper) return s_table[i].lut;
    if (s_tables_used < N_TABLES) s_tables_used++;
    om_ut_colors(&s_table[s_tables_used - 1], ink, paper, g_text_fade);
    return s_table[s_tables_used - 1].lut;
}

void on_text_in_table(om_ut slot, int x, int base, uint32_t table) { slot.lut = table;
                                                                     om_ut_draw_base(&slot, x, base, 0,
                                                                      LAYER(Z_ON_TEXT)); }

int on_text_face(int class, int face, const char *s, int x, int base, int spacing)
{
    om_ut *slot;
    int max_w = g_text_max_w, align = g_text_align, scroll = g_text_scroll;
    g_text_max_w = 0; g_text_align = TEXT_LEFT; g_text_scroll = 0;
    if (!s || !*s) return 0;
    if (s_next_slot[class] >= k_slot_count[class]) class = spare_class(class, s, max_w, spacing);
    if (class == SLOT_CLASSES) return 0;
    slot = &k_slots[class][s_next_slot[class]++];
    /* cut-off text scrolls, as the library's (marquee.c, uitext.h) */
    if (scroll && max_w > 0 && !align && !spacing && g_on_fps) {
        om_ut_text(slot, face, s, slot->cap);
        om_ut_colors(slot, s_pen_ink, s_pen_paper, g_text_fade);
        om_ut_draw_box(slot, x, x + max_w - 1, base, 0, om_marquee_off(g_on_frame - s_selected_at, slot->w, max_w,
                                                                      g_on_fps),
                       om_marquee_period(slot->w, max_w), 0, LAYER(Z_ON_TEXT) + 1, LAYER(Z_ON_TEXT));
        return slot->w;
    }
    if (spacing) om_ut_text_tracked(slot, face, s, spacing > 1 ? spacing : 8);
    else om_ut_text(slot, face, s, max_w <= 0 || max_w > slot->cap ? slot->cap : max_w);
    om_ut_colors(slot, s_pen_ink, s_pen_paper, g_text_fade);
    if (align == TEXT_RIGHT) x = x + 1 - slot->w;
    else if (align == TEXT_CENTRE) x -= slot->w / 2;
    om_ut_draw_base(slot, x, base, 0, LAYER(Z_ON_TEXT));
    return slot->w;
}

int on_text(int class, const char *s, int x, int base) { return on_text_face(class, OM_FACE_SMALL, s, x, base, 0); }

int on_caption(const char *s, int x, int base)
{   /* the boards' spaced capitals (ROOMS, MODEM, PLAYERS ...), on the pen's paper */
    s_pen_ink = g_colour[C_ACCENT2];
    return on_text_face(SLOT_MEDIUM, OM_FACE_SMALL, s, x, base, 1);
}

void on_crumb(const char *a, const char *b)
{
    char text[64];
    on_cat(on_cat(text, a), b ? b : "");
    on_pen(g_colour[C_DIM], on_backdrop(20, 40));
    on_text(SLOT_WIDE, text, 12, 45);
}
om_ut *on_badge(int i, const om_icon *icon)
{
    if (s_badge_shown[i] != icon) { om_ut_icon(&s_badge[i], icon); s_badge_shown[i] = icon; s_badge[i].lut_ok = 0; }
    return &s_badge[i];
}

const om_ut *on_digit(char c)
{   /* one texture each, rasterised once a screen */
    om_ut *glyph = &s_digit[c == '-' ? 10 : c - '0'];
    char one[2] = { c, 0 };
    om_ut_text(glyph, OM_FACE_SMALL, one, 0);
    return glyph;
}

char *on_cat(char *o, const char *s) { while (*s) *o++ = *s++; *o = 0; return o; }

char *on_cat_max(char *o, const char *s, uint32_t n)
{   /* at most n bytes, never part of a character */
    const char *e = s;
    while (*e && (uint32_t)(e - s) < n) e++;
    while (e > s && ((uint8_t)*e & 0xC0u) == 0x80u) e--;
    while (s < e) *o++ = *s++;
    *o = 0;
    return o;
}

char *om_od_num(char *o, uint32_t v)
{
    char t[10];
    int n = 0;
    do { t[n++] = (char)('0' + v % 10u); v /= 10u; } while (v);
    while (n) *o++ = t[--n];
    *o = 0;
    return o;
}

/* the cursor bar (the overlays' Gouraud bar, uiview.h OM_G_OVBAR); returns the colour under its text */
uint16_t on_cursor_bar(int x0, int y0, int x1, int y1)
{
    om_v1_quad(x0, y0, x1, y1, s_style->ovbar_base, OM_VRAM_GOUR + 8u * OM_G_OVBAR, 0, LAYER(Z_ON_BAR));
    on_rect(x0, y0, x0 + 1, y1, g_colour[C_ACCENT2], Z_ON_BAR - 1);
    return om_ui_mix(s_style->ovbar_l, s_style->ovbar_r, 60);
}

void on_scroll_mark(int x1, int y0, int y1, int top, int n, int shown)
{   /* a list's scroll thumb at its right edge when it scrolls, as the popups' (pdraw.c thumb) */
    int height = y1 - y0 + 1;
    if (n > shown)
        on_rect(x1 - 1, y0 + height * top / n, x1, y0 + height * (top + shown) / n - 1, g_colour[C_DIM], Z_ON_BAR - 1);
}

void on_tag(const char *s, uint16_t ink, uint16_t paper, int x1, int y)
{   /* a pill, right edge x1, 11 px tall from y: the word in its colour on a tint of it */
    uint16_t fill = om_ui_mix(paper, ink, 60);
    on_rect(x1 - on_text_w(s) - 7, y, x1, y + 10, fill, Z_ON_DECO);
    on_pen(ink, fill);
    g_text_align = TEXT_RIGHT;
    on_text(SLOT_SMALL, s, x1 - 3, y + 9);
}

void on_no_art_card(int x0, int y0, int x1, int y1)
{   /* a game's cover stand-in: the library's NO ART card, no words */
    on_rect(x0, y0, x1, y1, ON_RGB(0x78788C), Z_ON_DECO);
    on_rect(x0 + 1, y0 + 1, x1 - 1, y1 - 1, ON_RGB(0x282830), Z_ON_DECO - 1);
}

void on_thumb(int x0, int y0, int x1, int y1, uint16_t lib_plus1)
{
    uint32_t tex;
    int tall, inset;
    if (!lib_plus1 || !om_art_thumb((uint16_t)(lib_plus1 - 1u), &tex, &tall)) { on_no_art_card(x0, y0, x1, y1); return;
                                                                      }
    if (tall) { inset = (x1 - x0 + 1 - (y1 - y0 + 1) * 16 / 25) / 2; x0 += inset; x1 -= inset; }   /* 128x200 */
    else { inset = (y1 - y0 - (x1 - x0)) / 2; y0 += inset; y1 -= inset; }                        /* 160x160 */
    om_v1_scaled(x0, y0, x1, y1, tex, tall ? 128 : 160, tall ? 200 : 160, 0, 0, 0, LAYER(Z_ON_DECO));
}

void on_letter(const char *s, int x, int y, int size, uint16_t fill)
{   /* a square of fill with one character centred: an avatar's initial, the create row's "+" */
    char one[2];
    one[0] = s[0]; one[1] = 0;
    on_rect(x, y, x + size - 1, y + size - 1, fill, Z_ON_DECO);
    on_pen(g_colour[C_TEXT], fill);
    g_text_align = TEXT_CENTRE;
    on_text(SLOT_SMALL, one, x + size / 2, y + size / 2 + 4);
}
