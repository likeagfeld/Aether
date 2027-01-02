/* menu/views/onpaint.c -- the Aether Online screens' text slots, colours, boxes and marks. BSD-3-Clause. */
#include "onpaint.h"
#include <string.h>
#include "art.h"
#include "marquee.h"
#include "omlayout.h"
#include "ondraw.h"
#include "v1.h"
#include "vdp2theme.h"

int g_layer;

/* Text slots by width class, handed out in drawing order each frame: a screen draws its strings in the same order
 * every frame, so a slot re-rasterises only when its string changes (uitext.h). */
#define POOL_START OM_VRAM_SAVER
#define POOL_END   OM_VRAM_VERTAG_L
#define N_TITLE  2
#define N_WIDE   6
#define N_MEDIUM 16
#define N_SMALL  16
#define N_TABLES 21                                     /* what the pool has left */
#define N_BADGES 7
#define N_DIGITS 11                                     /* '0' to '9' and '-' */
#define W_TITLE  224u
#define W_WIDE   304u                                   /* the button bar */
#define W_MEDIUM 120u
#define W_SMALL  80u                                    /* a seat's tag */
#define SLOT_BYTES(w, h) (32u + (((w) / 2u * (h) + 31u) & ~31u) + ((w) >= 128u ? 96u : 0u))
typedef char pool_fits[N_TITLE * SLOT_BYTES(W_TITLE, 18u) + N_WIDE * SLOT_BYTES(W_WIDE, 14u) +
                       N_MEDIUM * SLOT_BYTES(W_MEDIUM, 14u) + N_SMALL * SLOT_BYTES(W_SMALL, 14u) +
                       N_BADGES * SLOT_BYTES(24u, 11u) + N_DIGITS * SLOT_BYTES(8u, 14u) +
                       N_TABLES * 32u <= POOL_END - POOL_START ? 1 : -1];

static om_ut s_title_slot[N_TITLE], s_wide_slot[N_WIDE];
static om_ut s_medium_slot[N_MEDIUM] ON_SECOND_BSS, s_small_slot[N_SMALL] ON_SECOND_BSS;
static om_ut *const k_slots[SLOT_CLASSES] = { s_title_slot, s_wide_slot, s_medium_slot, s_small_slot };
static const uint8_t k_slot_count[SLOT_CLASSES] = { N_TITLE, N_WIDE, N_MEDIUM, N_SMALL };
static const uint8_t k_slot_w8[SLOT_CLASSES] = { W_TITLE / 8, W_WIDE / 8, W_MEDIUM / 8, W_SMALL / 8 };
static om_ut s_badge[N_BADGES];
static const om_icon *s_badge_shown[N_BADGES];
/* in the menu's work RAM: colour tables alone (these have no texture), then the digits */
#define s_table om_ut_lent
#define s_digit (&om_ut_lent[N_TABLES])
typedef char lent_fits[N_TABLES + N_DIGITS <= OM_UT_LENT ? 1 : -1];
static uint8_t s_first_slot[SLOT_CLASSES], s_next_slot[SLOT_CLASSES], s_tables_used;   /* this frame's */
enum { SLOTS_NOT_MADE, SLOTS_MADE, SLOTS_TOO_MANY };
static uint8_t s_slots;

/* the connect screen: its scene's logo and lines (istlscene.c) lie over the first slots of each class. Past them there is room for
 * the chip, the bar and a box with a title and two buttons, or with a title and a line (test_onconbox) */
static const uint8_t k_past_scene[SLOT_CLASSES] = { [SLOT_TITLE] = 1, [SLOT_WIDE] = 4, [SLOT_MEDIUM] = 14, [SLOT_SMALL] = N_SMALL };
#define CONNECT_SCENE_END (OM_VRAM_SAVER + 0x85E0u)

uint16_t g_colour[C_COUNT];
static const om_style *s_style;
uint32_t g_on_frame, g_on_fps = 6000;
static uint32_t s_last_frame;
static uint8_t s_connecting;
static uint32_t s_selected_at, s_selected_key;          /* when the selection last changed: the marquees restart */
static uint16_t s_pen_ink, s_pen_paper;
uint16_t g_text_fade;
int16_t g_text_max_w;
uint8_t g_text_align, g_text_scroll;

void om_ondraw_fps(uint32_t fps) { g_on_fps = fps; }

static int slots_make(void)
{   /* 1: they fit. First what the connect screen's scene lies over, then what it leaves */
    static const uint8_t k_order[SLOT_CLASSES] = { SLOT_TITLE, SLOT_SMALL, SLOT_MEDIUM, SLOT_WIDE };
    int past, k, i, full = 0, small_h = om_uf_height(&om_face_small);
    uint32_t pool = POOL_START, end = POOL_END;
    memset(om_ut_lent, 0, sizeof om_ut_lent);           /* the last visit's */
    om_ut_pool_swap(&pool, &end);                       /* om_ut_alloc hands out the saver range until swapped back */
    for (i = 0; i < N_DIGITS; i++) full |= om_ut_alloc(&s_digit[i], 8, small_h);
    for (past = 0; past < 2; past++)
        for (k = 0; k < SLOT_CLASSES; k++) {
            int class = k_order[k], h = class == SLOT_TITLE ? om_uf_height(&om_face_title) : small_h;
            int end = past ? k_slot_count[class] : k_past_scene[class];
            for (i = past ? k_past_scene[class] : 0; i < end; i++)
                full |= om_ut_alloc(&k_slots[class][i], k_slot_w8[class] * 8, h);
        }
    if (s_title_slot[k_past_scene[SLOT_TITLE]].lut < CONNECT_SCENE_END) full = 1;
    for (i = 0; i < N_BADGES; i++) full |= om_ut_alloc(&s_badge[i], 24, 11);
    om_ut_pool_swap(&pool, &end);
    for (i = 0; i < N_TABLES; i++) s_table[i].lut = pool + 32u * (uint32_t)i;
    return !full;
}

static void slots_lost(void)
{
    int k, i;
    for (k = 0; k < SLOT_CLASSES; k++)
        for (i = 0; i < k_slot_count[k]; i++) { om_ut_forget(&k_slots[k][i]); }
    for (i = 0; i < N_BADGES; i++) { s_badge_shown[i] = 0; s_badge[i].lut_ok = 0; }
    for (i = 0; i < N_DIGITS; i++) { om_ut_forget(&s_digit[i]); }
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
    memset(s_first_slot, 0, sizeof s_first_slot);
    if (connecting) memcpy(s_first_slot, k_past_scene, sizeof s_first_slot);
    memcpy(s_next_slot, s_first_slot, sizeof s_next_slot);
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
    if (class != SLOT_MEDIUM || s_next_slot[SLOT_SMALL] >= N_SMALL) return SLOT_CLASSES;
    if (max_w > 0 && max_w <= (int)W_SMALL) return SLOT_SMALL;
    return on_text_w(s) + (spaced ? (int)strlen(s) : 0) <= (int)W_SMALL ? SLOT_SMALL : SLOT_CLASSES;
}

int on_small_slot(void) { return s_next_slot[SLOT_SMALL] < N_SMALL ? SLOT_SMALL : SLOT_MEDIUM; }

uint32_t on_colour_table(uint16_t ink, uint16_t paper)
{
    int i;
    for (i = 0; i < s_tables_used; i++)
        if (s_table[i].fg == ink && s_table[i].bg == paper) return s_table[i].lut;
    if (s_tables_used < N_TABLES) s_tables_used++;
    om_ut_colors(&s_table[s_tables_used - 1], ink, paper, g_text_fade);
    return s_table[s_tables_used - 1].lut;
}

void on_text_in_table(om_ut slot, int x, int base, uint32_t table)
{
    slot.lut = table;
    om_ut_draw_base(&slot, x, base, 0, LAYER(Z_ON_TEXT));
}

int on_text_face(int class, int face, const char *s, int x, int base, int spacing)
{
    om_ut *slot;
    int clip_w, max_w = g_text_max_w, align = g_text_align, scroll = g_text_scroll;
    g_text_max_w = 0; g_text_align = TEXT_LEFT; g_text_scroll = 0;
    if (!s || !*s) return 0;
    if (s_next_slot[class] >= k_slot_count[class]) class = spare_class(class, s, max_w, spacing);
    if (class == SLOT_CLASSES) return 0;
    scroll = scroll && max_w > 0 && !align && !spacing && g_on_fps;
    if (spacing == 1) spacing = 8;
    clip_w = spacing ? 0 : scroll || max_w <= 0 || max_w > (int)k_slot_w8[class] * 8 ? (int)k_slot_w8[class] * 8 : max_w;
    slot = om_ut_pick(k_slots[class] + s_first_slot[class], k_slot_count[class] - s_first_slot[class], face, s, clip_w, spacing);
    if (!slot) return 0;
    s_next_slot[class]++;
    if (scroll) {   /* as the library's (marquee.c, uitext.h) */
        int32_t offset;
        om_ut_text(slot, face, s, clip_w);
        om_ut_colors(slot, s_pen_ink, s_pen_paper, g_text_fade);
        offset = om_marquee_off(g_on_frame - s_selected_at, slot->w, max_w, g_on_fps);
        om_ut_draw_box(slot, x, x + max_w - 1, base, 0, offset, om_marquee_period(slot->w, max_w), 0,
                       LAYER(Z_ON_TEXT) + 1, LAYER(Z_ON_TEXT));
        return slot->w;
    }
    if (spacing) om_ut_text_tracked(slot, face, s, spacing);
    else om_ut_text(slot, face, s, clip_w);
    om_ut_colors(slot, s_pen_ink, s_pen_paper, g_text_fade);
    if (align == TEXT_RIGHT) x = x + 1 - slot->w;
    else if (align == TEXT_CENTRE) x -= slot->w / 2;
    om_ut_draw_base(slot, x, base, 0, LAYER(Z_ON_TEXT));
    return slot->w;
}

int on_text(int class, const char *s, int x, int base) { return on_text_face(class, OM_FACE_SMALL, s, x, base, 0); }

int on_caption(const char *s, int x, int base)
{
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
{   /* rasterised once a screen */
    om_ut *glyph = &s_digit[c == '-' ? 10 : c - '0'];
    char one[2] = { c, 0 };
    om_ut_text(glyph, OM_FACE_SMALL, one, 0);
    return glyph;
}

char *on_cat(char *o, const char *s) { while (*s) *o++ = *s++; *o = 0; return o; }

char *on_cat_max(char *o, const char *s, uint32_t n)
{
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

/* the overlays' Gouraud bar */
uint16_t on_cursor_bar(int x0, int y0, int x1, int y1)
{
    om_v1_quad(x0, y0, x1, y1, s_style->ovbar_base, OM_VRAM_GOUR + 8u * OM_G_OVBAR, 0, LAYER(Z_ON_BAR));
    on_rect(x0, y0, x0 + 1, y1, g_colour[C_ACCENT2], Z_ON_BAR - 1);
    return om_ui_mix(s_style->ovbar_l, s_style->ovbar_r, 60);
}

#define THUMB_MIN 6                                     /* px: a list of hundreds still shows where it is */
void on_scroll_mark(int x1, int y0, int y1, int top, int n, int shown)
{   /* a list's scroll thumb at its right edge when it scrolls, as the popups' (popaint.c) */
    int height = y1 - y0 + 1, from, to;
    if (n <= shown) return;
    from = height * top / n;
    to = height * (top + shown) / n;
    if (to - from < THUMB_MIN) {
        from = (height - THUMB_MIN) * top / (n - shown);
        to = from + THUMB_MIN;
    }
    on_rect(x1 - 1, y0 + from, x1, y0 + to - 1, g_colour[C_DIM], Z_ON_BAR - 1);
}

void on_tag(const char *s, uint16_t ink, uint16_t paper, int x1, int y)
{   /* the word in its colour on a tint of it */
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
    if (!lib_plus1 || !om_art_thumb((uint16_t)(lib_plus1 - 1u), &tex, &tall)) {
        on_no_art_card(x0, y0, x1, y1);
        return;
    }
    if (tall) {                                         /* 128 x 200, else 160 x 160 */
        inset = (x1 - x0 + 1 - (y1 - y0 + 1) * 16 / 25) / 2;
        x0 += inset;
        x1 -= inset;
    } else {
        inset = (y1 - y0 - (x1 - x0)) / 2;
        y0 += inset;
        y1 -= inset;
    }
    om_v1_scaled(x0, y0, x1, y1, tex, tall ? 128 : 160, tall ? 200 : 160, 0, 0, 0, LAYER(Z_ON_DECO));
}

void on_letter(const char *s, int x, int y, int size, uint16_t fill)
{   /* a square of fill with one character centred: an avatar's initial, the create row's "+" */
    char one[2] = { s[0], 0 };
    on_rect(x, y, x + size - 1, y + size - 1, fill, Z_ON_DECO);
    on_pen(g_colour[C_TEXT], fill);
    g_text_align = TEXT_CENTRE;
    on_text(SLOT_SMALL, one, x + size / 2, y + size / 2 + 4);
}
