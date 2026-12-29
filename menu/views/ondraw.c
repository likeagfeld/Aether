/* menu/views/ondraw.c -- see ondraw.h. BSD-3-Clause. */
#include <string.h>
#include "anim.h"
#include "art.h"
#include "omlayout.h"
#include "ondraw.h"
#include "onhint.h"
#include "onterms.h"
#include "remap.h"
#include "uifont.h"
#include "uitext.h"
#include "uiline.h"
#include "marquee.h"
#include "v1.h"
#include "vdp2theme.h"

void om_istl_online_draw(const char *label, const char *line, uint32_t q12);   /* interstitial.h (it pulls sgl.h) */

#define DOT " \xC2\xB7 "
#define ARROW "\xE2\x80\xBA"
#define ELLIPSIS "\xE2\x80\xA6"

/* Z: in front of the menu (uiview.h Z_RC 143 is its frontmost); a dialog's layer 6 nearer (popups are never open with
 * an Online screen, so their band 141..128 is free) */
enum { Z_ON_BODY = 141, Z_ON_PANEL = 140, Z_ON_BAR = 139, Z_ON_DECO = 138, Z_ON_TEXT = 137 };
static int g_layer;
#define LAYER(z) ((z) - g_layer)
char om_ondraw_why[40];

/* text slots by width class, handed out in drawing order each frame: a screen draws its strings in the same order
 * every frame, so a slot re-rasterises only when its string changes (uitext.h) */
#define POOL_START OM_VRAM_SAVER
#define POOL_END OM_VRAM_VERTAG_L
enum { SLOT_TITLE, SLOT_WIDE, SLOT_MEDIUM, SLOT_SMALL, SLOT_CLASSES };
static const uint8_t k_alloc_order[SLOT_CLASSES] = { SLOT_TITLE, SLOT_MEDIUM, SLOT_SMALL, SLOT_WIDE };
#define N_TITLE 2
#define N_WIDE 6
#define N_MEDIUM 16
#define N_SMALL 16
#define N_TABLES 21                                           /* colour tables for the tags and the pings: what the pool has left */
static om_ut s_title_slot[N_TITLE], s_wide_slot[N_WIDE], s_medium_slot[N_MEDIUM], s_small_slot[N_SMALL], g_badge[7], g_digit[11];   /* g_digit: the ping's 0-9 and '-' */
static om_ut *const k_slots[SLOT_CLASSES] = { s_title_slot, s_wide_slot, s_medium_slot, s_small_slot };
static const uint8_t k_slot_count[SLOT_CLASSES] = { N_TITLE, N_WIDE, N_MEDIUM, N_SMALL };
static const uint8_t k_slot_cap8[SLOT_CLASSES] = { 224 / 8, 304 / 8, 120 / 8, 80 / 8 };   /* wide: the bar; small: a seat's tag */
#define SLOT_BYTES(cap, h) (32u + (((cap) / 2u * (h) + 31u) & ~31u) + ((cap) >= 128u ? 96u : 0u))
typedef char pool_fits[N_TITLE * SLOT_BYTES(224u, 18u) + N_WIDE * SLOT_BYTES(304u, 14u) + N_MEDIUM * SLOT_BYTES(120u, 14u) + N_SMALL * SLOT_BYTES(80u, 14u) +
                       7u * SLOT_BYTES(24u, 11u) + 11u * SLOT_BYTES(8u, 14u) + N_TABLES * 32u <= POOL_END - POOL_START ? 1 : -1];
static om_ut s_table[N_TABLES];                                 /* only their LUTs */
static uint8_t s_tables_used, g_conn_words_made;                           /* tables used this frame; the tags are in VRAM */
static uint8_t s_next_slot[SLOT_CLASSES], s_slots_made;         /* s_slots_made: 1 the slots are made, 2 they did not fit */
static const om_icon *g_badge_shown[7];
static uint32_t s_last_frame;
static uint8_t s_connecting;
static const om_style *s_style;
static uint16_t g_text_fade, s_body_colour;

/* colours, worked out once a frame */
enum { C_TEXT, C_ROW, C_DIM, C_ACCENT, C_ACCENT2, C_GREEN, C_AMBER, C_RED, C_LIGHT, C_PALE, C_PANEL, C_EDGE, C_DIALOG, C_COUNT };
static uint16_t g_colour[C_COUNT];
#define ON_BLACK 0x8000u
#define ON_RGB(v) ((uint16_t)(0x8000u | (((v) >> 3) & 31u) << 10 | (((v) >> 11) & 31u) << 5 | (((v) >> 19) & 31u)))   /* 0xRRGGBB */

/* the pen: colours, alignment and cut width for the next text */
enum { TEXT_LEFT, TEXT_RIGHT, TEXT_CENTRE };
static uint16_t s_pen_ink, s_pen_paper;
static uint8_t g_text_align;
static int16_t g_text_max_w;
static uint8_t g_text_scroll;                                    /* the next text marquees when wider than g_text_max_w (the menu's) */
static uint32_t g_on_frame, s_selected_at, s_selected_key;            /* the frame; when the selection last changed (its restart) */
static uint32_t g_on_fps = 6000;
void om_ondraw_fps(uint32_t fps) { g_on_fps = fps; }

static uint16_t on_backdrop(int x, int y) { return (uint16_t)(om_v2_bg_at(x, y) | 0x8000u); }

/* the body: a Gouraud quad through the theme background's colours at its corners (an offset is +-16 steps a
 * channel, VDP1_Manual 5.3: the Aether themes' backgrounds stay inside that over the body) */
typedef char body_table_fits[OM_G_ON0 < OM_VRAM_GOUR_N ? 1 : -1];
static void body_shade(void)
{
    int i, channel, offset[4][3], base[3];
    uint16_t corner[4], delta[4];
    corner[0] = on_backdrop(4, 34); corner[1] = on_backdrop(315, 34); corner[2] = on_backdrop(315, 202); corner[3] = on_backdrop(4, 202);
    for (channel = 0; channel < 3; channel++) {
        int sum = 0;
        for (i = 0; i < 4; i++) sum += (corner[i] >> (5 * channel)) & 31;
        base[channel] = (sum + 2) >> 2;
        for (i = 0; i < 4; i++) offset[i][channel] = ((corner[i] >> (5 * channel)) & 31) - base[channel];
    }
    for (i = 0; i < 4; i++) delta[i] = om_v1_gour_delta(offset[i][0], offset[i][1], offset[i][2]);
    s_body_colour = (uint16_t)(0x8000u | base[0] | base[1] << 5 | base[2] << 10);
    om_v1_gouraud(OM_VRAM_GOUR + 8u * OM_G_ON0, delta[0], delta[1], delta[2], delta[3]);
}

static void on_rect(int x0, int y0, int x1, int y1, uint16_t col, int z)
{
    om_v1_quad(x0, y0, x1, y1, col | 0x8000u, 0, 0, LAYER(z));
}
static void on_box(int x0, int y0, int x1, int y1, uint16_t fill, uint16_t edge)
{   /* a panel: its 1 px edge, then its fill */
    on_rect(x0, y0, x1, y1, edge, Z_ON_PANEL);
    on_rect(x0 + 1, y0 + 1, x1 - 1, y1 - 1, fill, Z_ON_PANEL - 1);
}

static void on_pen(uint16_t ink, uint16_t paper) { s_pen_ink = ink; s_pen_paper = paper; }
static int on_text_w(const char *s) { return om_uf_width(&om_face_small, s); }
static int spare_class(int class, const char *s, int max_w, int spaced)
{   /* a full class: a free slot of another one that holds the text, SLOT_CLASSES if there is none */
    if ((class == SLOT_WIDE || class == SLOT_SMALL) && s_next_slot[SLOT_MEDIUM] < N_MEDIUM) return SLOT_MEDIUM;
    return class == SLOT_MEDIUM && s_next_slot[SLOT_SMALL] < N_SMALL && ((max_w > 0 && max_w <= 80) || on_text_w(s) + (spaced ? (int)strlen(s) : 0) <= 80) ? SLOT_SMALL : SLOT_CLASSES;
}
static uint32_t on_colour_table(uint16_t ink, uint16_t paper)
{   /* a colour table of these two for this frame */
    int i;
    for (i = 0; i < s_tables_used; i++) if (s_table[i].fg == ink && s_table[i].bg == paper) return s_table[i].lut;
    if (s_tables_used < N_TABLES) s_tables_used++;
    om_ut_colors(&s_table[s_tables_used - 1], ink, paper, g_text_fade);
    return s_table[s_tables_used - 1].lut;
}
static void on_text_in_table(om_ut slot, int x, int base, uint32_t table) { slot.lut = table; om_ut_draw_base(&slot, x, base, 0, LAYER(Z_ON_TEXT)); }
static int on_text_face(int class, int face, const char *s, int x, int base, int spacing)
{
    om_ut *slot;
    int max_w = g_text_max_w, align = g_text_align, scroll = g_text_scroll;
    g_text_max_w = 0; g_text_align = TEXT_LEFT; g_text_scroll = 0;
    if (!s || !*s) return 0;
    if (s_next_slot[class] >= k_slot_count[class]) class = spare_class(class, s, max_w, spacing);
    if (class == SLOT_CLASSES) return 0;
    slot = &k_slots[class][s_next_slot[class]++];
    if (scroll && max_w > 0 && !align && !spacing && g_on_fps) {     /* cut-off text scrolls, as the library's (marquee.c, uitext.h) */
        om_ut_text(slot, face, s, slot->cap);
        om_ut_colors(slot, s_pen_ink, s_pen_paper, g_text_fade);
        om_ut_draw_box(slot, x, x + max_w - 1, base, 0, om_marquee_off(g_on_frame - s_selected_at, slot->w, max_w, g_on_fps),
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
static int on_text(int class, const char *s, int x, int base) { return on_text_face(class, OM_FACE_SMALL, s, x, base, 0); }
static int on_caption(const char *s, int x, int base)
{   /* the boards' spaced capitals (ROOMS, MODEM, PLAYERS ...), on the pen's paper */
    s_pen_ink = g_colour[C_ACCENT2];
    return on_text_face(SLOT_MEDIUM, OM_FACE_SMALL, s, x, base, 1);
}

static char *on_cat(char *o, const char *s) { while (*s) *o++ = *s++; *o = 0; return o; }
static char *on_cat_max(char *o, const char *s, uint32_t n)
{   /* at most n bytes, never part of a character */
    const char *e = s;
    while (*e && (uint32_t)(e - s) < n) e++;
    while (e > s && ((uint8_t)*e & 0xC0u) == 0x80u) e--;
    while (s < e) *o++ = *s++;
    *o = 0;
    return o;
}
#define TITLE_SHOWN 64u                                 /* a title from the card is any length */
#define LINE_CAP    (TITLE_SHOWN + 40u)                 /* a line with one title, and the words around it */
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
static uint16_t on_cursor_bar(int x0, int y0, int x1, int y1)
{
    om_v1_quad(x0, y0, x1, y1, s_style->ovbar_base, OM_VRAM_GOUR + 8u * OM_G_OVBAR, 0, LAYER(Z_ON_BAR));
    on_rect(x0, y0, x0 + 1, y1, g_colour[C_ACCENT2], Z_ON_BAR - 1);
    return om_ui_mix(s_style->ovbar_l, s_style->ovbar_r, 60);
}

static void on_tag(const char *s, uint16_t ink, uint16_t paper, int x1, int y)
{   /* a pill, right edge x1, 11 px tall from y: the word in its colour on a tint of it */
    uint16_t fill = om_ui_mix(paper, ink, 60);
    on_rect(x1 - on_text_w(s) - 7, y, x1, y + 10, fill, Z_ON_DECO);
    on_pen(ink, fill);
    g_text_align = TEXT_RIGHT;
    on_text(SLOT_SMALL, s, x1 - 3, y + 9);
}
static void no_art_card(int x0, int y0, int x1, int y1)
{   /* a game's cover stand-in: the library's NO ART card, no words */
    on_rect(x0, y0, x1, y1, ON_RGB(0x78788C), Z_ON_DECO);
    on_rect(x0 + 1, y0 + 1, x1 - 1, y1 - 1, ON_RGB(0x282830), Z_ON_DECO - 1);
}
static void on_thumb(int x0, int y0, int x1, int y1, uint16_t lib_plus1)
{
    uint32_t tex;
    int tall, inset;
    if (!lib_plus1 || !om_art_thumb((uint16_t)(lib_plus1 - 1u), &tex, &tall)) { no_art_card(x0, y0, x1, y1); return; }
    if (tall) { inset = (x1 - x0 + 1 - (y1 - y0 + 1) * 16 / 25) / 2; x0 += inset; x1 -= inset; }   /* 128x200 */
    else { inset = (y1 - y0 - (x1 - x0)) / 2; y0 += inset; y1 -= inset; }                        /* 160x160 */
    om_v1_scaled(x0, y0, x1, y1, tex, tall ? 128 : 160, tall ? 200 : 160, 0, 0, 0, LAYER(Z_ON_DECO));
}
static void on_letter(const char *s, int x, int y, int size, uint16_t fill)
{   /* a square of fill with one character centred: an avatar's initial, the create row's "+" */
    char one[2];
    one[0] = s[0]; one[1] = 0;
    on_rect(x, y, x + size - 1, y + size - 1, fill, Z_ON_DECO);
    on_pen(g_colour[C_TEXT], fill);
    g_text_align = TEXT_CENTRE;
    on_text(SLOT_SMALL, one, x + size / 2, y + size / 2 + 4);
}

static const char *on_room_game(const om_onui *ui, const om_odlobby *lobby)
{
    uint8_t n;
    const om_ongame *games = om_onui_card(&n);
    if (ui->nogame && ui->sess.in_room) return "No game yet";
    if (lobby->game) return lobby->game;
    return ui->is_host && ui->game < n ? games[ui->game].title : "";
}

/* --- header chip, crumb, button bar ---------------------------------------------------------------------------- */
#define CHIP_X1 266
static void status_chip(const om_onui *ui, const om_odlobby *lobby)
{
    char text[40], *end = text;
    uint16_t ink = g_colour[C_GREEN], fill;
    int w, x0;
    if (ui->sess.st == OM_SS_OFF) { ink = ON_RGB(0x6F86B8); on_cat(end, "Offline"); }
    else if (ui->sess.st != OM_SS_ONLINE && ui->sc != OM_SC_NAME) {   /* at the name the lobby has answered (F1.4) */ ink = g_colour[C_AMBER]; on_cat(end, ui->sess.st == OM_SS_CONNECTING ? "Connecting" ELLIPSIS : "Reconnecting" ELLIPSIS); }
    else if (lobby->checking) on_cat(end, "Checking games" ELLIPSIS);
    else if (ui->sess.in_room) on_cat(end, "In room" DOT);     /* the game after it, scrolling (below) */
    else om_od_num(on_cat(end, "Online" DOT), lobby->online);
    w = on_text_w(text) + (ui->sess.in_room && ui->sess.st == OM_SS_ONLINE && !lobby->checking ? on_text_w(on_room_game(ui, lobby)) : 0);
    if (w > 100) w = 100;
    x0 = CHIP_X1 - w - 20;                              /* the wordmark ends near 150, the clock starts near 280 */
    fill = om_ui_mix(on_backdrop(x0, 18), ON_BLACK, 110);
    on_rect(x0, 11, CHIP_X1, 25, ink, Z_ON_PANEL);
    on_rect(x0 + 1, 12, CHIP_X1 - 1, 24, fill, Z_ON_BAR);
    on_rect(x0 + 6, 16, x0 + 10, 20, ink, Z_ON_DECO);
    on_pen(om_ui_mix(ink, 0xFFFF, 150), fill);
    g_text_max_w = 100;
    w = on_text(s_connecting ? SLOT_WIDE : SLOT_MEDIUM, text, x0 + 14, 22);          /* the connect screen: a slot past the scene's logo */
    if (ui->sess.in_room && ui->sess.st == OM_SS_ONLINE && !lobby->checking) {
        on_pen(om_ui_mix(ink, 0xFFFF, 150), fill);
        g_text_max_w = (int16_t)(100 - w);
        g_text_scroll = 1;
        on_text(SLOT_MEDIUM, on_room_game(ui, lobby), x0 + 14 + w, 22);
    }
}

static void on_crumb(const char *a, const char *b)
{
    char text[64];
    on_cat(on_cat(text, a), b ? b : "");
    on_pen(g_colour[C_DIM], on_backdrop(20, 40));
    on_text(SLOT_WIDE, text, 12, 45);
}

/* OM_HK_* below R is the action whose default button is that key */
typedef char hint_keys_agree[(int)OM_HK_C == (int)OM_ACT_INFO && (int)OM_HK_Z == (int)OM_ACT_FILTER ? 1 : -1];
static const om_icon *badge_icon(uint8_t key)
{
    return key == OM_HK_ST ? &om_icon_badge_st : om_act_badge(key == OM_HK_R ? OM_ACT_PGDN : key);
}
static void hint_bar(const om_onui *ui)
{
    om_hint hints[7];
    char text[96], *end = text;
    uint8_t n = om_hints(ui, hints), i, blanks, blank_w = (uint8_t)on_text_w(" ");
    int total = 0, gap;
    uint16_t band = om_ui_mix(on_backdrop(160, 213), ON_BLACK, 190);
    for (i = 0; i < n; i++) total += badge_icon(hints[i].key)->w + 4 + on_text_w(hints[i].label);
    gap = n > 1 ? (296 - total - n * (blank_w - 1)) / (n - 1) : 0;   /* each item's blanks round up by up to sp - 1 */
    gap = gap > 16 ? 16 : gap < 4 ? 4 : gap;
    on_rect(0, 199, 319, 217, band, Z_ON_PANEL);   /* inside the menu's FOOTER (layout.h, ends at 215): 223 bled off */
    for (i = 0; i < n; i++) {
        const om_icon *icon = badge_icon(hints[i].key);
        uint8_t tone = hints[i].tone;
        for (blanks = (uint8_t)((icon->w + 4 + (i ? gap : 0) + blank_w - 1) / blank_w); blanks; blanks--) *end++ = ' ';
        *end = 0;
        if (g_badge_shown[i] != icon) { om_ut_icon(&g_badge[i], icon); g_badge_shown[i] = icon; g_badge[i].lut_ok = 0; }
        om_ut_badge_colors(&g_badge[i], band, tone == OM_HT_GREEN ? g_colour[C_GREEN] : tone == OM_HT_RED ? g_colour[C_RED] :
                                            tone == OM_HT_DIM ? om_ui_mix(band, g_colour[C_DIM], 120) : g_colour[C_LIGHT],
                           tone == OM_HT_GREEN ? ON_RGB(0x06301B) : tone == OM_HT_RED ? ON_RGB(0x3A0B06) :
                           tone == OM_HT_DIM ? band : ON_RGB(0x0A1A4D));
        om_ut_draw(&g_badge[i], 8 + on_text_w(text) - icon->w - 4, 203, 0, LAYER(Z_ON_TEXT));
        end = on_cat(end, hints[i].label);
    }
    on_pen(g_colour[C_LIGHT], band);
    g_text_max_w = 304;                                       /* the wide slot's whole width: ends at 312 */
    on_text(SLOT_WIDE, text, 8, 212);
}

/* --- connecting, the name -------------------------------------------------------------------------------------- */
static void big_title(const char *text)
{
    on_pen(g_colour[C_TEXT], on_backdrop(60, 50));
    on_text_face(SLOT_TITLE, OM_FACE_TITLE, text, 50, 58, 0);
}

static void on_connect_view(const om_onui *ui)
{
    static const char *const k_busy[3] = { "Looking for the modem" ELLIPSIS, "Calling your DreamPi or PC" ELLIPSIS,
                                           "Joining the lobby" ELLIPSIS };
    static const char *const k_failed[3] = { "No modem found", "Your DreamPi or PC didn't answer", "Couldn't join the lobby" };
    static char why[56];
    int step = ui->check_step > 2 ? 2 : ui->check_step, failed = ui->sess.st == OM_SS_OFF;
    const char *line = failed ? k_failed[step] : k_busy[step];
    if (failed && !step && om_ondraw_why[0]) { strcpy(why, "No modem: "); strcat(why, om_ondraw_why); line = why; }
    om_istl_online_draw(failed ? "NOT CONNECTED" : "GETTING YOU ONLINE", line, (uint32_t)(failed ? step : step + 1) * 1024u);
}

#define KEY_SPACING 96                                       /* the key rows' letter spacing (track8): about 19 px a key */
static int key_x(const char *row, int key)
{   /* the pen x of key c in a row drawn from x 68 (the spacing comes before every key but the first) */
    char before[11];
    memcpy(before, row, (size_t)key); before[key] = 0;
    return key ? 68 + om_uf_width_tracked(&om_face_small, before, KEY_SPACING) + KEY_SPACING / 8 : 68;
}
/* the name field: a sprite a letter from glyphs uploaded once, never a texture rewritten while VDP1 may draw it */
static uint16_t s_letter_tex[OM_KEY_LT + 1];                  /* each key's glyph texture (then '-'), VRAM offset / 8 */
static uint8_t s_letters_made;
static om_ut s_letter_table;
static void name_letters_make(void)
{
    uint32_t at = OM_VRAM_NAMEG_A, end = OM_VRAM_NAMEG_A_END;
    uint8_t pixels[16 / 2 * 18];
    unsigned i;
    for (i = 0; i <= OM_KEY_LT; i++) {
        const om_glyph *glyph = &om_face_title.g[(i < OM_KEY_LT ? om_onui_keys[i] : '-') - 0x20];
        unsigned w8 = (glyph->w + 7u) & ~7u, row_bytes = (glyph->w + 1u) >> 1, row, bytes = w8 / 2u * glyph->h;
        if (at + bytes > end) { at = OM_VRAM_NAMEG_B; end = OM_VRAM_NAMEG_B_END; }
        memset(pixels, 0, sizeof pixels);
        for (row = 0; row < glyph->h; row++) memcpy(pixels + row * (w8 / 2u), om_face_title.bits + glyph->off + row * row_bytes, row_bytes);
        om_v1_write_bytes(at, pixels, bytes);
        s_letter_tex[i] = (uint16_t)(at >> 3);
        at += (bytes + 7u) & ~7u;
    }
    s_letter_table.lut = OM_VRAM_NAMEG_LUT;
    s_letter_table.lut_ok = 0;
    s_letters_made = 1;
}
static void name_field(const char *s, int x, int base, uint16_t paper)
{
    int pen_x8 = 0, i;
    if (!s_letters_made) name_letters_make();
    om_ut_colors(&s_letter_table, g_colour[C_TEXT], paper, g_text_fade);
    for (i = 0; s[i]; i++) {                             /* a name set elsewhere (RF-EMU) keeps its place: a letter
                                                         * with no glyph here is a blank of its width */
        const char *key = strchr(om_onui_keys, s[i]);
        int letter = key ? (int)(key - om_onui_keys) : s[i] == '-' ? OM_KEY_LT : -1;
        const om_glyph *glyph;
        if (s[i] < 0x20 || s[i] > 0x7E) continue;
        glyph = &om_face_title.g[s[i] - 0x20];
        if (i) pen_x8 += 16;
        if (letter >= 0 && glyph->w) om_v1_sprite(x + ((pen_x8 + 4) >> 3) + glyph->xoff, base + glyph->yoff, (uint32_t)s_letter_tex[letter] << 3,
                               (glyph->w + 7) & ~7, glyph->h, OM_VRAM_NAMEG_LUT, 0, LAYER(Z_ON_TEXT));
        pen_x8 += glyph->adv8;
    }
}
static void on_name_view(const om_onui *ui)
{
    static const char *const k_cap[4] = { "<", ">", "Delete", "Done" };
    static const uint8_t k_cap_column[5] = { 0, 1, 2, 6, 10 };   /* each cap's columns */
    int renaming = ui->sess.st == OM_SS_ONLINE, row, x;
    uint16_t paper = om_ui_mix(on_backdrop(80, 160), ON_BLACK, 170);
    char before[OM_NAME_MAX + 1];
    on_crumb(renaming ? "Settings " ARROW " Online" : "Online" DOT "first time", 0);
    if (!ui->dl) big_title(renaming ? "Your name" : "Pick a name");   /* a dialog takes the title face's other slot */
    on_box(50, 64, 270, 87, paper, g_colour[C_ACCENT2]);
    name_field(ui->edit, 57, 82, paper);
    memcpy(before, ui->edit, ui->cur); before[ui->cur] = 0;
    x = 57 + om_uf_width_tracked(&om_face_title, before, 16);
    on_rect(x, 68, x + 1, 84, g_colour[C_ACCENT2], Z_ON_DECO);
    on_box(50, 91, 270, 191, paper, g_colour[C_EDGE]);
    for (row = 0; row < 4; row++) {                           /* 1-0, A-J, K-T, U-Z _ */
        int first = row * 10, n = row < 3 ? 10 : 7, base = 108 + 18 * row;
        char keys[11];
        memcpy(keys, om_onui_keys + first, (size_t)n); keys[n] = 0;
        if (ui->key >= first && ui->key < first + n) {          /* the ring: its edge, then the panel's fill inside */
            char under[2] = { keys[ui->key - first], 0 };
            x = key_x(keys, ui->key - first);
            on_rect(x - 5, base - 12, x + om_uf_width(&om_face_small, under) + 4, base + 4, g_colour[C_ACCENT2], Z_ON_DECO);
            on_rect(x - 4, base - 11, x + om_uf_width(&om_face_small, under) + 3, base + 3, paper, Z_ON_DECO);
        }
        on_pen(g_colour[C_TEXT], paper);
        on_text_face(SLOT_WIDE, OM_FACE_SMALL, keys, 68, base, KEY_SPACING);
    }
    for (row = 0; row < 4; row++) {                           /* the caps under the columns they answer for */
        int x0 = key_x(om_onui_keys, k_cap_column[row]) - 5, x1 = key_x(om_onui_keys, k_cap_column[row + 1]) - 9, selected = ui->key == OM_KEY_LT + row;
        uint16_t fill = selected ? g_colour[C_ACCENT] : paper;
        on_rect(x0, 168, x1, 186, selected ? fill : om_ui_mix(paper, g_colour[C_ACCENT2], 90), Z_ON_BAR);
        if (!selected) on_rect(x0 + 1, 169, x1 - 1, 185, paper, Z_ON_DECO);
        on_pen(row == 3 && !om_name_valid(ui->edit) ? g_colour[C_DIM] : g_colour[C_TEXT], fill);   /* Done: only a name it takes */
        g_text_align = TEXT_CENTRE;
        on_text(SLOT_MEDIUM, k_cap[row], (x0 + x1) / 2, 181);
    }
}

/* --- the Lobby (F1.5, F2.1) ------------------------------------------------------------------------------------ */
static uint8_t on_free_players(const om_odlobby *lobby)
{
    uint8_t i, free = 0;
    for (i = 0; i < lobby->np; i++) free += lobby->p[i].where == OM_ODP_LOBBY;
    return free;
}
uint8_t om_ondraw_lobby_players(const om_odlobby *lobby) { return (uint8_t)(lobby->nr + 1u); }
typedef char on_flags_agree[OM_ODR_PRIVATE == OM_HLF_PRIVATE && OM_ODR_PLAYING == OM_HLF_PLAYING && OM_ODR_MINE == OM_HLF_MINE &&
                            OM_ODP_ROOM == OM_HLP_ROOM && OM_ODP_PLAYING == OM_HLP_PLAYING &&
                            OM_ODP_OFFLINE == OM_HLP_OFFLINE ? 1 : -1];
static int on_list_top(int selected, int shown) { return selected >= shown ? selected - shown + 1 : 0; }
static void on_scroll_mark(int x1, int y0, int y1, int top, int n, int shown)
{   /* a list's scroll thumb at its right edge when it scrolls, as the popups' (pdraw.c thumb) */
    int height = y1 - y0 + 1;
    if (n > shown) on_rect(x1 - 1, y0 + height * top / n, x1, y0 + height * (top + shown) / n - 1, g_colour[C_DIM], Z_ON_BAR - 1);
}
static const om_odpeer *on_free_player(const om_odlobby *lobby, int j)
{   /* the Lobby's j-th player not in a room */
    uint8_t i;
    for (i = 0; i < lobby->np; i++)
        if (lobby->p[i].where == OM_ODP_LOBBY && !j--) return &lobby->p[i];
    return 0;
}

/* ping bars (the canvas's): 3 bars + "NN ms"; ours, not the boards': <= 150 ms 3 bars green, <= 250 ms 2 amber, else
 * 1 red; none drawn while unknown (0 or 0xFFFF) */
static int ping_known(uint16_t ms) { return ms && ms != 0xFFFFu; }
#define PING_GOOD 150                                 /* the whole way between two Saturns, their own lines too */
#define PING_FAIR 250                                 /* two modems on a good line: some 230 ms */
static uint16_t ping_colour(uint16_t ms) { return !ping_known(ms) ? g_colour[C_DIM] : ms <= PING_GOOD ? g_colour[C_GREEN] : ms <= PING_FAIR ? g_colour[C_AMBER] : g_colour[C_RED]; }
static void on_ping_bars(int x, int bottom, uint16_t ms)
{
    int i, lit = ms <= PING_GOOD ? 3 : ms <= PING_FAIR ? 2 : 1;
    uint16_t ink = lit == 3 ? g_colour[C_GREEN] : lit == 2 ? g_colour[C_AMBER] : g_colour[C_RED];
    if (!ping_known(ms)) return;
    for (i = 0; i < 3; i++)
        on_rect(x + 3 * i, bottom - 3 - 2 * i, x + 3 * i + 1, bottom, i < lit ? ink : om_ui_mix(on_backdrop(x, bottom), g_colour[C_DIM], 90), Z_ON_DECO);
}

/* How a player is connected (sbc.h SB_CONN_*), a small framed tag that ends at x1: returns the px it takes, 0 for an
 * unknown one. */
static const char *const k_conn[5] = { "28k", "14k", "WiFi", "MSTR", "EMU" };
static const char *conn_text(uint8_t conn) { return conn == 9u ? k_conn[0] : conn && conn < 5u ? k_conn[conn] : 0; }
#define CONN_H 8
typedef char conn_words_fit[OM_VRAM_CONN + 5u * 24u / 2u * CONN_H <= OM_VRAM_LOGO ? 1 : -1];
static void on_conn_word(uint8_t conn, int x, int base, uint16_t ink, uint16_t paper)
{   /* one texture a word, however many rows show it: they take no text slot */
    om_ut slot;
    int word = conn == 9u ? 0 : conn;
    if (!g_conn_words_made) {
        uint8_t pixels[24 / 2 * CONN_H];
        int j;
        for (j = 0; j < 5; j++) {
            int w = (on_text_w(k_conn[j]) + 7) & ~7;
            memset(pixels, 0, sizeof pixels);
            om_uf_draw_tracked(&om_face_small, k_conn[j], pixels, w, w, CONN_H, 0, CONN_H, 0);
            om_v1_write_bytes(OM_VRAM_CONN + 96u * (uint32_t)j, pixels, (uint32_t)(w / 2 * CONN_H));
        }
        g_conn_words_made = 1;
    }
    memset(&slot, 0, sizeof slot);
    slot.key = 1; slot.tex = OM_VRAM_CONN + 96u * (uint32_t)word;
    slot.w = (uint16_t)on_text_w(k_conn[word]); slot.w8 = (uint16_t)((slot.w + 7) & ~7);
    slot.h = slot.asc = CONN_H;
    on_text_in_table(slot, x, base, on_colour_table(ink, paper));
}
static int on_conn_tag(uint8_t conn, int x1, int base, uint16_t ink, uint16_t paper)
{
    const char *word = conn_text(conn);
    int w;
    if (!word) return 0;
    w = on_text_w(word) + 5;
    on_rect(x1 - w + 1, base - 9, x1, base + 2, om_ui_mix(paper, ink, 110), Z_ON_DECO);
    on_rect(x1 - w + 2, base - 8, x1 - 1, base + 1, paper, Z_ON_DECO);
    on_conn_word(conn, x1 - w + 4, base, ink, paper);
    return w;
}

static void room_line(const om_odroom *room, char *text)
{   /* "RUDGER . 5 in room" */
    char *end = text;
    end = on_cat(end, room->flags & OM_ODR_PRIVATE ? "Private" : room->host);
    end = on_cat(om_od_num(on_cat(end, DOT), room->n), " in room");
    if (room->flags & OM_ODR_PLAYING) on_cat(end, DOT "playing");
}

static void on_lobby_view(const om_onui *ui, const om_odlobby *lobby)
{
    char t[40];
    int k, i, j, nf = on_free_players(lobby), ncl = lobby->nr + 1 + nf, y, top, ps = ui->sel - (lobby->nr + 1);
    on_crumb("Online" DOT "Lobby", 0);
    on_box(12, 48, 178, 170, g_colour[C_PANEL], g_colour[C_EDGE]);
    on_box(191, 48, 308, 170, g_colour[C_PANEL], g_colour[C_EDGE]);
    on_pen(0, g_colour[C_PANEL]);
    om_od_num(on_cat(t, "ROOMS" DOT), lobby->nr);
    on_caption(t, 18, 59);
    on_pen(0, g_colour[C_PANEL]);
    om_od_num(on_cat(t, "IN THE LOBBY" DOT), (uint32_t)nf);
    on_caption(t, 197, 59);
    top = ui->sel <= lobby->nr ? on_list_top(ui->sel, 4) : 0;
    for (i = top; i <= lobby->nr && i < top + 4; i++) {
        int sel = ui->sel == i;
        uint16_t bg;
        y = 63 + 26 * (i - top);
        bg = sel ? on_cursor_bar(14, y, 176, y + 24) : g_colour[C_PANEL];
        if (!i) {
            on_letter("+", 18, y + 6, 13, om_ui_mix(bg, g_colour[C_ACCENT], 120));
            on_pen(sel ? g_colour[C_TEXT] : g_colour[C_ROW], bg);
            on_text(SLOT_MEDIUM, "New room", 36, y + 16);
            continue;
        }
        on_thumb(18, y + 4, 30, y + 20, lobby->r[i - 1].lib);
        on_ping_bars(164, y + 11, lobby->r[i - 1].ping);
        on_pen(sel ? g_colour[C_TEXT] : g_colour[C_ROW], bg);
        on_text(SLOT_MEDIUM, lobby->r[i - 1].game, 36, y + 11);
        *t = 0;
        room_line(&lobby->r[i - 1], t);
        k = on_conn_tag(lobby->r[i - 1].conn, 174, y + 22, sel ? g_colour[C_TEXT] : g_colour[C_DIM], bg);           /* the host's */
        on_pen(sel ? g_colour[C_LIGHT] : g_colour[C_DIM], bg);
        g_text_max_w = (int16_t)(k ? 174 - k - 3 - 36 : 136);
        on_text(SLOT_WIDE, t, 36, y + 22);
    }
    on_scroll_mark(176, 63, 63 + 26 * 4 - 2, top, lobby->nr + 1, 4);
    top = ps >= 0 && ps < nf ? on_list_top(ps, 6) : 0;
    for (i = j = 0; i < lobby->np; i++) {
        const om_odpeer *p = &lobby->p[i];
        uint16_t bg;
        if (p->where != OM_ODP_LOBBY) continue;
        if (j < top || j >= top + 6) { j++; continue; }
        y = 63 + 17 * (j - top);
        bg = ps == j ? on_cursor_bar(193, y, 306, y + 15) : g_colour[C_PANEL];
        on_letter(p->name, 197, y + 3, 10, g_colour[C_ACCENT]);
        on_ping_bars(294, y + 12, p->ping);
        k = on_conn_tag(p->conn, 290, y + 12, ps == j ? g_colour[C_TEXT] : g_colour[C_DIM], bg);
        on_pen(ps == j ? g_colour[C_TEXT] : g_colour[C_ROW], bg);
        g_text_max_w = (int16_t)(290 - k - 3 - 212);
        on_text(SLOT_MEDIUM, p->name, 212, y + 12);
        j++;
    }
    on_scroll_mark(306, 63, 63 + 17 * 6 - 2, top, nf, 6);
    {   /* the classic link (F11) */
        uint16_t lf = ui->sel == ncl ? om_ui_mix(g_colour[C_PANEL], g_colour[C_ACCENT], 150) : g_colour[C_PANEL];
        on_box(12, 175, 308, 194, lf, ui->sel == ncl ? g_colour[C_ACCENT2] : g_colour[C_EDGE]);
        on_pen(g_colour[C_TEXT], lf);
        i = on_text(SLOT_MEDIUM, "Opponent not on Aether?", 20, 188);
        on_pen(g_colour[C_LIGHT], lf);
        on_text(SLOT_MEDIUM, "Classic Online", 28 + i, 188);
        on_pen(g_colour[C_ACCENT2], lf);
        g_text_align = TEXT_RIGHT;
        on_text(SLOT_MEDIUM, "Open folder " ARROW, 300, 188);
    }
}

/* --- every list screen: Players, a player's card, Online settings -------------------------------------------------- */
typedef struct { const char *name, *detail, *tag, *value; uint16_t tag_colour; uint8_t kind; } on_row;
enum { ROW_TEXT, ROW_AVATAR };
static uint16_t g_list_paper;                                  /* a list on a panel: its fill (0: the background) */
static const char *setting_value(const om_onui *ui, int row)
{
    static const char *const k_fixed[OM_ONUI_SET_ROWS] = { 0, 0, 0, 0, ARROW, ARROW, "" };
    return row == 0 ? (ui->at_start == OM_AT_ALWAYS ? "Always" : ui->at_start ? "On" : "Off")
         : row == 1 ? ui->me : row == 2 ? (ui->pop_all ? "Everywhere" : "In Online")
         : row == 3 ? (ui->modem == 8 ? "14400" : ui->modem == 4 ? "28800" : "Auto") : k_fixed[row];
}

static const char *peer_line(const om_odpeer *p, char text[LINE_CAP])
{
    switch (p->where) {
    case OM_ODP_LOBBY: return "In the lobby";
    case OM_ODP_RETURNING: return "Returning...";
    case OM_ODP_RECONNECTING: return "Reconnecting...";
    case OM_ODP_OFFLINE: return "Offline";
    case OM_ODP_ROOM:
        if (p->host) on_cat(on_cat(on_cat(text, "In "), p->host), "'s room");
        else on_cat_max(on_cat(text, "In "), p->what ? p->what : "a room", TITLE_SHOWN);
        return text;
    default:
        on_cat_max(on_cat(text, p->where == OM_ODP_LOADING ? "Loading " : "Playing "), p->what ? p->what : "a game", TITLE_SHOWN);
        return text;
    }
}

static int on_list_row(const om_onui *ui, const om_odlobby *lobby, int i, on_row *row, char text[LINE_CAP])
{   /* row i of the screen showing; 0: none */
    static const char *const k_set[OM_ONUI_SET_ROWS] = { "Go online at start", "Your name", "Invites pop up", "Modem speed",
                                                         "Connection test", "Online terms", "Disconnect" };
    memset(row, 0, sizeof *row);
    switch (ui->sc) {
    case OM_SC_PLAYER: {                                /* F2.3, F2.b1, F2.b2 */
        uint8_t acts[3], count = om_onui_card_rows(ui, acts);
        const char *game;
        if (i >= count) return 0;
        if (acts[i] == OM_PR_NEW) { row->name = "Invite to a new room " ARROW; return 1; }
        game = on_room_game(ui, lobby);
        if (acts[i] == OM_PR_ASK) on_cat(on_cat(on_cat(text, "Ask to join "), ui->card.name), "'s room");
        else on_cat(on_cat_max(on_cat(text, "Invite to my room ("), *game ? game : "it", TITLE_SHOWN), ")");
        row->name = text;
        return 1;
    }
    case OM_SC_SETTINGS:                                /* F1.b6 */
        if (i >= OM_ONUI_SET_ROWS) return 0;
        row->name = k_set[i]; row->value = setting_value(ui, i);
        return 1;
    case OM_SC_PLAYERS:
        if (i >= lobby->np) return 0;
        row->name = lobby->p[i].name; row->detail = peer_line(&lobby->p[i], text); row->kind = ROW_AVATAR;
        row->tag = lobby->p[i].where == OM_ODP_LOBBY ? "FREE" : lobby->p[i].where == OM_ODP_PLAYING ? "PLAYING" :
                lobby->p[i].where == OM_ODP_LOADING ? "LOADING" : lobby->p[i].where == OM_ODP_OFFLINE ? "OFFLINE" : 0;
        row->tag_colour = lobby->p[i].where == OM_ODP_LOBBY ? ON_RGB(0xC8F5DB) : lobby->p[i].where == OM_ODP_OFFLINE ? g_colour[C_DIM] : ON_RGB(0xFFD9A0);
        return 1;
    default:
        return 0;
    }
}

static void on_list(const om_onui *ui, const om_odlobby *lobby, int y0, int x0, int x1, int shown)
{   /* rows of 22 px with a second line, 16 px without: the bar, an avatar, the words, a tag or a value */
    char text[LINE_CAP];
    on_row row;
    int i, rows = 0, top = on_list_top(ui->sel, shown), y = y0;
    for (i = top; i < top + shown && on_list_row(ui, lobby, i, &row, text); i++) {
        int selected = ui->sel == i, height = row.detail ? 20 : 14, text_x = row.kind ? x0 + 21 : x0 + 6;
        uint16_t paper = selected ? on_cursor_bar(x0, y, x1, y + (row.detail ? height + 2 : height)) : g_list_paper ? g_list_paper : on_backdrop(x0 + 40, y + 8);   /* the second
                                                         * line's descent (to y + 22) under the bar too */
        if (row.kind) on_letter(row.name, x0 + 5, y + (height - 11) / 2, 11, om_ui_mix(paper, g_colour[C_ACCENT], 200));
        on_pen(selected ? g_colour[C_TEXT] : g_colour[C_ROW], paper);
        g_text_max_w = (int16_t)(x1 - text_x - 30);
        g_text_scroll = (uint8_t)selected;
        on_text(SLOT_MEDIUM, row.name, text_x, y + 11);
        if (row.detail) {
            on_pen(selected ? g_colour[C_LIGHT] : g_colour[C_DIM], paper);
            g_text_max_w = (int16_t)(x1 - text_x - (row.tag ? on_text_w(row.tag) + 13 : 4));   /* ends 2 px before the tag's pill */
            on_text(SLOT_MEDIUM, row.detail, text_x, y + 21);
        }
        if (row.tag) on_tag(row.tag, row.tag_colour | 0x8000u, paper, x1 - 4, y + 5);
        if (row.value) { on_pen(g_colour[C_TEXT], paper); g_text_align = TEXT_RIGHT; on_text(SLOT_SMALL, row.value, x1 - 5, y + 11); }
        y += height + 2;
    }
    if (i == top + shown)                                 /* the window is full: count the rows past it */
        for (rows = i; rows < 32 && on_list_row(ui, lobby, rows, &row, text); rows++) {}
    on_scroll_mark(x1, y0, y - 2, top, i == top + shown ? rows : i, shown);
}


static int s_chip_x;                                        /* the next chip's x */
static void room_chip(const char *const *words, int x, int y)
{
    uint16_t fill;
    int w = on_text_w(words[0]) + on_text_w(words[1]) + 12;
    if (x < 0) x = s_chip_x;
    fill = om_ui_mix(on_backdrop(x, y + 7), ON_BLACK, 120);
    on_rect(x, y, x + w, y + 14, fill, Z_ON_PANEL);
    on_pen(g_colour[C_ACCENT2], fill);
    on_text(SLOT_SMALL, words[0], x + 4, y + 11);
    on_pen(g_colour[C_TEXT], fill);
    g_text_align = TEXT_RIGHT;
    on_text(SLOT_SMALL, words[1], x + w - 3, y + 11);
    s_chip_x = x + w + 3;
}

static void room_cover(void)
{
    uint32_t tex;
    int w, h, tall;
    if (om_art_want_lib && om_art_shows((uint16_t)(om_art_want_lib - 1u)) && !om_art_loading() &&
        om_art_hero(&tex, &w, &h, &tall))
        om_v1_scaled(12, tall ? 48 : 52, 41, tall ? 93 : 81, tex, w, h, 0, 0, 0, LAYER(Z_ON_DECO));
    else
        no_art_card(12, 48, 43, 79);
}

static void room_head(const om_onui *ui, const om_odlobby *lobby, const char *const *chips, int count)
{   /* a room's head: the cover, the game, the chips (IN ROOM 2 / 16, SAVE Host's) */
    int i;
    room_cover();
    on_pen(g_colour[C_TEXT], on_backdrop(60, 54));
    g_text_max_w = 250;
    g_text_scroll = 1;
    on_text_face(SLOT_TITLE, OM_FACE_TITLE, on_room_game(ui, lobby), 50, 61, 0);
    for (i = 0; i < count; i++) room_chip(chips + 2 * i, i ? -1 : 50, 65);
}

/* Every row ends in the same column: its signal bars and ping ("--" before one has come). */
#define PING_COLUMN_W 30                                       /* the column: 3 bars (8 px), a gap, "120" or "--" */
static const char *const k_group[3] = { "NEXT UP", "WATCHING", "INVITED" };
static int group_of(const om_member *p) { return p->role == OM_RM_INVITED ? 2 : p->queue ? 0 : 1; }
static int small_slot(void) { return s_next_slot[SLOT_SMALL] < N_SMALL ? SLOT_SMALL : SLOT_MEDIUM; }
static uint16_t g_digit_colour;                                  /* the digits' ink, 0: dim */
static void ping_digits(int right, int base, uint16_t ms, uint16_t paper)
{   /* ms right-aligned at xr, from the 0-9 and '-' glyphs (one texture each, rasterised once a screen) */
    char digits[6];
    int i, n, x = right;
    uint32_t table = on_colour_table(g_digit_colour ? g_digit_colour : g_colour[C_DIM], paper);
    if (ping_known(ms)) n = (int)(om_od_num(digits, ms) - digits);
    else { digits[0] = digits[1] = '-'; n = 2; }
    for (i = n - 1; i >= 0; i--) {
        om_ut *glyph = &g_digit[digits[i] == '-' ? 10 : digits[i] - '0'];
        char one[2] = { digits[i], 0 };
        om_ut_text(glyph, OM_FACE_SMALL, one, 0);
        x -= glyph->w;
        on_text_in_table(*glyph, x, base, table);
    }
}
static void on_ping_column(int x1, int y0, int y1, uint16_t ms, uint16_t paper)
{   /* bars, then the number, in the row's last PING_COLUMN_W px; bars dim while no ping has come */
    int i, bottom = y1 - (y1 - y0 > 11 ? 3 : 1), bars_x = x1 - PING_COLUMN_W + 2;
    if (ping_known(ms)) on_ping_bars(bars_x, bottom, ms);
    else for (i = 0; i < 3; i++) on_rect(bars_x + 3 * i, bottom - 3 - 2 * i, bars_x + 3 * i + 1, bottom, om_ui_mix(paper, g_colour[C_DIM], 70), Z_ON_DECO);
    ping_digits(x1 - 2, (y0 + y1) / 2 + 5, ms, paper);
}
static void eye(int x, int y, uint16_t paper)
{   /* 7 x 5: its white, then its iris */
    on_rect(x, y + 1, x + 6, y + 3, om_ui_mix(paper, g_colour[C_LIGHT], 210), Z_ON_DECO);
    on_rect(x + 2, y, x + 4, y + 4, om_ui_mix(paper, ON_BLACK, 150), Z_ON_TEXT);
}
static uint16_t seat_colour(const om_room *room, int member)
{   /* a seat's state: the host gold, ready green, playing amber, left / idle dim, else none (0) */
    int state = room->m[member].st;
    return (uint8_t)member == room->host ? ON_RGB(0xF5C542) : state == OM_ST_READY ? g_colour[C_GREEN] :
           state == OM_ST_PLAYING || state == OM_ST_LOADING ? g_colour[C_AMBER] :
           state == OM_ST_LEFT || state == OM_ST_IDLE || state >= OM_ST_RETURNING ? g_colour[C_DIM] : 0;
}
/* one seat: the bar when selected, "P1  NAME" (ours in the pale accent; sideways when selected and long), the state
 * dot, the ping column */
static void seat_cell(const om_onui *ui, int seat, int x0, int y0, int x1, int y1, int selected)
{
    const om_room *room = &ui->room;
    int i, member = -1;
    uint16_t paper, dot;
    char text[24];
    int tag_w = 0, right, two_columns = x1 - x0 < 120;
    for (i = 0; i < room->n; i++)
        if (room->m[i].role == OM_RM_PLAYER && ((room->m[i].seats >> (seat - 1)) & 1u)) member = i;
    paper = om_ui_mix(on_backdrop(x0 + 30, y0 + 4), g_colour[C_ACCENT2], member < 0 ? 10 : 34);
    if (selected) paper = on_cursor_bar(x0, y0, x1, y1);
    else on_rect(x0, y0, x1, y1, paper, Z_ON_DECO);
    on_cat(on_cat(om_od_num(on_cat(text, "P"), (uint32_t)seat), seat < 10 ? "  " : " "), member < 0 ? "Open" : room->m[member].name);
    if (member >= 0 && two_columns && conn_text(room->m[member].conn)) {      /* two columns: the text alone, in the way's colour, for the bars */
        tag_w = on_text_w(conn_text(room->m[member].conn));
        on_conn_word(room->m[member].conn, x1 + 1 - tag_w, (y0 + y1) / 2 + 5, selected ? g_colour[C_TEXT] : ping_colour(room->m[member].ping), paper);
    } else if (member >= 0) tag_w = on_conn_tag(room->m[member].conn, x1 - PING_COLUMN_W - 8, (y0 + y1) / 2 + 5, selected ? g_colour[C_TEXT] : g_colour[C_DIM], paper);
    right = two_columns && tag_w ? x1 - 1 - tag_w : x1 - PING_COLUMN_W - 2;
    i = two_columns && tag_w ? right - 3 - (x0 + 3) : right - 6 - x0 - 4 - (tag_w ? tag_w + 3 : 0);  /* the name stops short of the dot, or of the tag */
    on_pen(member < 0 ? g_colour[C_DIM] : !strcmp(room->m[member].name, ui->me) && !selected ? g_colour[C_PALE] : g_colour[C_TEXT], paper);
    g_text_max_w = (int16_t)i;
    g_text_scroll = (uint8_t)selected;
    on_text(SLOT_MEDIUM, text, x0 + (two_columns ? 3 : 4), (y0 + y1) / 2 + 5);
    if (member < 0) return;
    if ((dot = seat_colour(room, member)) != 0) on_rect(right - 3, (y0 + y1) / 2 - 2, right, (y0 + y1) / 2 + 1, dot,
                                          Z_ON_TEXT);
    g_digit_colour = selected ? g_colour[C_TEXT] : 0;                         /* dim is lost on the bar */
    if (!two_columns || !tag_w) on_ping_column(x1, y0, y1, room->m[member].ping, paper);
    g_digit_colour = 0;
}
/* a member's row: "1   MAYU" in the line (its fill in the accent, the first brighter), an eye and the name watching */
static void member_row(const om_room *room, int member, int place, int x, int y, int w, int selected)
{
    const om_member *who = &room->m[member];
    int group = group_of(who), eye_w = group == 1 ? 11 : 0;
    uint16_t fill = g_colour[C_PANEL];
    char text[20];
    if (selected) fill = on_cursor_bar(x, y, x + w, y + 9);
    else if (!group) on_rect(x, y, x + w, y + 9, (fill = om_ui_mix(fill, g_colour[C_ACCENT], place ? 46 : 96)), Z_ON_DECO);
    if (eye_w) eye(x + 3, y + 2, fill);
    on_cat(group ? text : on_cat(om_od_num(text, (uint32_t)place + 1u), "   "), who->name);
    on_pen(selected || !group ? g_colour[C_TEXT] : g_colour[C_LIGHT], fill);
    g_text_max_w = (int16_t)(w - 4 - eye_w - PING_COLUMN_W - 1);
    g_text_scroll = (uint8_t)selected;
    on_text(selected ? SLOT_MEDIUM : small_slot(), text, x + 4 + eye_w, y + 9);
    on_ping_column(x + w, y, y + 9, who->ping, fill);
}
/* Returns the window's height; the window is masked above and below afterwards (lists_mask). */
#define FRAMES_PER_PX 5u
static int s_window[3][2], s_windows;                         /* the windows drawn this frame (y0, y1), for their masks */
static int group_list(const om_room *room, int group, int count, int first_place, int y, int rows, int selected)
{
    int k, line, first = 0, at = -1, scrolled = 0, member, cycle, loop;
    y += 12;
    for (k = 0; k < count; k++)
        if (om_onui_room_nth(room, (uint8_t)(first_place + k)) == selected) at = k;
    loop = count > rows && at < 0 && g_on_fps;                 /* Animations Off (g_on_fps 0): the first rows, still */
    if (loop) {                                         /* a loop of n rows and a blank one, 11 px each */
        cycle = (count + 1) * 11;
        scrolled = (int)((g_on_frame / FRAMES_PER_PX) % (uint32_t)cycle);
        first = scrolled / 11;
        scrolled %= 11;
    } else if (at >= rows) first = at - rows + 1;
    for (line = 0; line <= rows; line++) {                       /* one row more: the one coming in */
        int i = first + line;
        if (loop) i %= count + 1;
        if (i >= count || (line == rows && !scrolled) || y + 11 * line - scrolled + 9 > 194) continue;   /* none below the panel: the
                                                         * last list's next row comes in whole */
        member = om_onui_room_nth(room, (uint8_t)(first_place + i));
        member_row(room, member, group ? i : first_place + i, 204, y + 11 * line - scrolled, 100, member == selected);
    }
    if (s_windows < 3) {                                   /* a scrolling window keeps 2 px clear under its caption */
        s_window[s_windows][0] = y + (loop ? 2 : 0);
        s_window[s_windows++][1] = y + 11 * rows - 2;
    }
    return 12 + 11 * rows;
}
static void lists_mask(int top, int bottom)
{   /* the panel's fill over what scrolled out of each window (in front of the rows: drawn after them) */
    int i, y = top;
    for (i = 0; i < s_windows; i++) {
        if (s_window[i][0] - 1 >= y) on_rect(201, y, 307, s_window[i][0] - 1, g_colour[C_PANEL], Z_ON_TEXT);
        y = s_window[i][1] + 1;
    }
    if (y <= bottom) on_rect(201, y, 307, bottom, g_colour[C_PANEL], Z_ON_TEXT);
}
/* the room's settings, the host's to change (onui.h OM_RROW_*), everyone's to read: option rows in the head's right
 * column, the caption left and the value right as Aether's other option rows */
static void room_setting(const om_onui *ui, uint8_t row, const char *name, const char *value, int y)
{
    uint16_t fill;
    int selected = ui->is_host && ui->sel == row;
    if (selected) fill = on_cursor_bar(200, y, 308, y + 10);
    else on_rect(200, y, 308, y + 10, (fill = om_ui_mix(on_backdrop(254, y + 7), ON_BLACK, 120)), Z_ON_PANEL);
    on_pen(selected ? g_colour[C_TEXT] : g_colour[C_ACCENT2], fill);
    on_text(SLOT_SMALL, name, 204, y + 8);
    on_pen(g_colour[C_TEXT], fill);
    g_text_align = TEXT_RIGHT;
    on_text(SLOT_SMALL, value, 304, y + 8);
}

/* the waiting area's button, on top of its panel as a seat is in its own: where A takes us (onui.c om_onui_wait_label) */
#define WAIT_BOTTOM 114
static void wait_button(const om_onui *ui)
{
    const char *label = om_onui_wait_label(ui);
    uint16_t fill;
    if (!label) return;
    if (ui->sel == OM_RROW_WAIT) fill = on_cursor_bar(204, 102, 304, WAIT_BOTTOM - 1);
    else on_rect(204, 102, 304, WAIT_BOTTOM - 1, (fill = om_ui_mix(g_colour[C_PANEL], g_colour[C_ACCENT2], 34)), Z_ON_DECO);
    on_pen(g_colour[C_TEXT], fill);
    g_text_align = TEXT_CENTRE;
    on_text(SLOT_WIDE, label, 254, WAIT_BOTTOM - 3);
}

/* our own place as a room_chip under the room's chips: YOU 2nd in line / YOU next up / YOU watching / YOU P3 */
static void own_place_chip(const om_onui *ui)
{
    const om_room *room = &ui->room;
    int own = om_room_find(room, ui->me), place;
    char value[16];
    const char *words[2] = { "YOU", value };
    if (own < 0) return;
    if (room->m[own].role == OM_RM_PLAYER) om_od_num(on_cat(value, "P"), (uint32_t)om_member_seat(&room->m[own]));
    else if (room->m[own].role != OM_RM_WATCHER) return;
    else if (!room->m[own].queue) on_cat(value, "Watching");
    else if ((place = om_onui_room_place(room, own) + 1) == 1) on_cat(value, "Next up");
    else on_cat(om_od_num(value, (uint32_t)place), place == 2 ? "nd in line" : place == 3 ? "rd in line" : "th in line");
    room_chip(words, 50, 81);
}

#define PICK_SEAT "Pick a seat for "
static void on_room_view(const om_onui *ui, const om_odlobby *lobby)
{
    const om_room *room = &ui->room;
    const char *chips[4] = { "IN ROOM", 0, "SAVE", "Host's" };
    char text[32], in_room[8], limit[10];
    _Static_assert(sizeof text >= sizeof PICK_SEAT + OM_NAME_MAX, "the longest name does not fit its line");
    int seats = room->g.seats > OM_SEATS_MAX ? OM_SEATS_MAX : room->g.seats, waiting[3] = { 0, 0, 0 }, y, group, first_place, i;
    int cols = seats > 5 ? 2 : 1, rows = (seats + cols - 1) / cols, pitch = 79 / (rows ? rows : 1), column_w, seat, rows_of[3];
    uint8_t seat_at;
    int member_at = om_onui_room_at(ui, ui->sel, &seat_at), selected = seat_at == 0xFFu ? member_at : -1;
    om_od_num(on_cat(om_od_num(in_room, om_room_in_room(room)), " / "), OM_ROOM_SLOTS);   /* the helper's cap (ROOM_MEMBERS 16) */
    chips[1] = in_room;
    on_cat(on_cat(text, om_room_host(room)), "'s room");
    on_crumb("Online " ARROW " ", text);
    room_head(ui, lobby, chips, om_room_in_room(room) > 1 ? 2 : 1);       /* SAVE: with others in */
    room_setting(ui, OM_RROW_PRIV, "ROOM", room->priv ? "Private" : "Public", 65);
    room_setting(ui, OM_RROW_DELAY, "DELAY", om_onui_dmode_name(room->dmode), 76);
    if (room->ping_max) on_cat(om_od_num(limit, room->ping_max), " ms");
    room_setting(ui, OM_RROW_PING, "PING LIMIT", room->ping_max ? limit : "Off", 87);
    if (ui->mv) {                                            /* the host's "Move to a seat": which seat */
        on_pen(g_colour[C_AMBER], on_backdrop(80, 88));
        g_text_max_w = 146;
        on_cat_max(on_cat(text, PICK_SEAT), room->m[ui->mv - 1].name, OM_NAME_MAX);
        on_text(SLOT_WIDE, text, 50, 93);
    } else if (ui->news_n && ui->news) {                      /* the room's news (onglue.c our_room), for a few seconds */
        on_pen(g_colour[C_AMBER], on_backdrop(80, 88));
        g_text_max_w = 146;                                       /* clear of the settings column */
        g_text_scroll = 1;
        on_text(SLOT_WIDE, ui->news, 50, 93);
    } else
        own_place_chip(ui);
    for (i = 0; i < room->n; i++)
        if (room->m[i].role != OM_RM_PLAYER) waiting[group_of(&room->m[i])]++;
    if (pitch > 16) pitch = 16;
    on_box(12, 99, 196, 196, g_colour[C_PANEL], g_colour[C_EDGE]);
    on_box(200, 99, 308, 196, g_colour[C_PANEL], g_colour[C_EDGE]);
    column_w = (193 - 16 + 3) / cols;                             /* the seats: 1 column up to 5, else 2 */
    for (seat = 1; seat <= seats; seat++) {
        int cx = 16 + (seat - 1) % cols * column_w, cy = 114 + (seat - 1) / cols * pitch;
        seat_cell(ui, seat, cx, cy, cx + column_w - 4, cy + pitch - 2, seat_at == seat - 1);
    }
    wait_button(ui);
    rows_of[0] = waiting[2] ? 1 : 2; rows_of[1] = waiting[2] ? 1 : 2; rows_of[2] = 1;  /* rows a window: 2 + 2, or 1 + 1 + 1 with the invited */
    if (!waiting[0]) { rows_of[1] += rows_of[0]; rows_of[0] = 0; }               /* an empty group gives its rows to the next */
    if (!waiting[1]) { rows_of[2 - !waiting[2]] += rows_of[1]; rows_of[1] = 0; }
    s_windows = 0;
    for (group = 0, first_place = 0, y = WAIT_BOTTOM + 3; group < 3; first_place += waiting[group++])
        if (waiting[group]) y += group_list(room, group, waiting[group], first_place, y, rows_of[group], selected) + 3;
    lists_mask(WAIT_BOTTOM + 2, 194);                           /* then the captions, in front of the masks */
    on_pen(0, g_colour[C_PANEL]);
    om_od_num(on_cat(om_od_num(on_cat(text, "PLAYERS "), om_room_players(room)), " / "), (uint32_t)seats);
    on_caption(text, 18, 110);
    for (group = 0, y = WAIT_BOTTOM + 3; group < 3; group++)
        if (waiting[group]) {
            om_od_num(on_cat(on_cat(text, k_group[group]), " "), (uint32_t)waiting[group]);
            on_pen(0, g_colour[C_PANEL]);
            on_caption(text, 204, y + 9);
            y += 15 + 11 * rows_of[group];
        }
    if (!waiting[0] && !waiting[1] && !waiting[2]) { on_pen(g_colour[C_DIM], g_colour[C_PANEL]); on_text(SLOT_WIDE, "No one waiting", 206, WAIT_BOTTOM + 13); }
}

/* --- dialogs and the help bubble ------------------------------------------------------------------------------- */
static void on_term_bubble(const om_onui *ui)
{   /* G.1 / G.2: the highlighted item's term, its line in up to three lines broken at spaces */
    const char *rest = om_term_line(ui->dl_title);         /* TERMS.TXT's, read on a quiet frame (onnet.c terms_tick) */
    char line[128], next[2][128];               /* om_title_wrap leaves a string longer than its buffer unwrapped */
    int base = 138, i = 0;
    g_layer = 6;                                           /* in front of the cells' words */
    on_box(157, 112, 297, 162, g_colour[C_DIALOG], g_colour[C_ACCENT2]);
    on_pen(g_colour[C_TEXT], g_colour[C_DIALOG]);
    on_text(SLOT_MEDIUM, ui->dl_title, 164, 125);
    on_pen(g_colour[C_PALE], g_colour[C_DIALOG]);
    while (*rest && base < 170) {
        int lines = om_title_wrap(&om_face_small, rest, 126, line, sizeof line, next[i], sizeof next[i]);
        on_text(SLOT_WIDE, line, 164, base);
        base += 12;
        if (lines < 2) break;
        rest = next[i];
        i ^= 1;
    }
}

static void on_dialog(const om_onui *ui, const om_odlobby *lobby)
{
    const char *title = ui->dl_title, *line = ui->dl_line, *button[2] = { "OK", 0 };
    char text[48], text2[LINE_CAP], title1[128];
    uint16_t paper = g_colour[C_DIALOG], edge = om_ui_mix(paper, g_colour[C_ACCENT2], 140), line_colour = g_colour[C_PALE];
    int i, x, y = 67;
    switch (ui->dl) {
    case OM_DL_GO_ONLINE: button[0] = "Go online"; button[1] = "Not now"; break;
    case OM_DL_DISCONNECT: button[0] = "Disconnect"; button[1] = "Cancel"; break;
    case OM_DL_DISCONNECT_TO_PLAY: button[0] = "Disconnect and play"; button[1] = "Cancel"; break;
    case OM_DL_INVITE:                                  /* F6.2, F6.b1 */
        on_cat(on_cat(text, ui->inv), " invites you");
        title = text;
        line = 0;
        for (i = 0; i < lobby->nr; i++)
            if (!strcmp(lobby->r[i].host, ui->inv)) { on_cat(om_od_num(on_cat(on_cat_max(text2, lobby->r[i].game, TITLE_SHOWN), DOT), lobby->r[i].n), " in room"); line = text2; }
        if (ui->sess.in_room) {
            on_cat(on_cat(on_cat(text2, "You'll leave "), om_room_host(&ui->room)), "'s room.");
            line = text2; line_colour = edge = g_colour[C_AMBER];
        }
        button[0] = "Accept"; button[1] = "Decline";
        break;
    case OM_DL_HOST_LEAVE:                              /* Host online from a room */
    case OM_DL_LEAVE_ROOM:                              /* F3.b3, F5.b5 */
        button[0] = "Leave"; button[1] = "Stay";
        if (ui->is_host) {
            title = "Leave your room?";
            line = 0;
            for (i = 0; i < ui->room.n && !line; i++)
                if ((uint8_t)i != ui->room.host && ui->room.m[i].role == OM_RM_PLAYER) {
                    on_cat(on_cat(text2, ui->room.m[i].name), " becomes host.");
                    line = text2;
                }
        }
        break;
    case OM_DL_NAME_TAKEN: on_cat(on_cat(text, ui->me[0] ? ui->me : ui->edit), " is taken"); title = text; button[0] = "Pick another"; break;
#if OM_ON_COUNTDOWN
    case OM_DL_COUNT: {
        const om_room *r = &ui->room;
        int k = om_room_find(r, ui->me), s, ln2 = 0;
        g_layer = 6;
        on_box(50, 57, 270, 57 + 82, paper, edge);
        on_pen(g_colour[C_TEXT], paper);
        g_text_max_w = 200;
        on_text_face(SLOT_TITLE, OM_FACE_TITLE, *on_room_game(ui, lobby) ? on_room_game(ui, lobby) : "The game", 60, y + 13, 0);
        om_od_num(on_cat(text2, "Starting in "), ui->count);
        on_pen(g_colour[C_ACCENT2], paper);
        on_text(SLOT_WIDE, text2, 60, y + 29);
        *text = *text2 = 0;
        for (s = 1; s <= OM_SEATS_MAX; s++)             /* seat order */
            for (i = 0; i < r->n; i++)
                if (r->m[i].role == OM_RM_PLAYER && om_member_seat(&r->m[i]) == s) {
                    char p[24], *d;
                    on_cat(on_cat(om_od_num(on_cat(p, "P"), (uint32_t)s), " "), r->m[i].name);
                    if (!ln2 && *text && on_text_w(text) + on_text_w(DOT) + on_text_w(p) > 196) ln2 = 1;
                    d = ln2 ? text2 : text;
                    if ((*d && on_text_w(d) + on_text_w(DOT) + on_text_w(p) > 196) || strlen(d) + strlen(p) + 5 > 48) continue;
                    if (*d) strcat(d, DOT);
                    strcat(d, p);
                }
        on_pen(line_colour, paper);
        on_text(SLOT_WIDE, text, 60, y + 44);
        on_text(SLOT_WIDE, text2, 60, y + 56);
        if (k >= 0 && r->m[k].role != OM_RM_PLAYER) { on_pen(g_colour[C_LIGHT], paper); on_text(SLOT_WIDE, "You're watching", 60, y + 68); }
        return;
    }
#endif
    case OM_DL_RECONNECT_FAILED: title = "Couldn't reconnect"; button[0] = "Try again"; button[1] = "Stay offline"; break;
    case OM_DL_REJOIN:                                  /* a redial, the helper held our room */
        on_cat(on_cat(on_cat(text, "Rejoin "), om_room_host(&ui->room)), "'s room?");
        title = text; button[0] = "Rejoin"; button[1] = "Leave it";
        break;
    case OM_DL_REMOVE:                                  /* the host picked a game one player lacks. The name first:
                                                         * what the wrap and the box cut is the title, never it */
        on_cat_max(on_cat(on_cat(text2, ui->rm), OM_ONUI_LACKS), lobby->pick && *lobby->pick ? lobby->pick : OM_ONUI_LACKS_IT, TITLE_SHOWN);
        on_cat(on_cat(on_cat(text, OM_ONUI_REMOVE_1), ui->rm), OM_ONUI_REMOVE_2);
        title = text2; line = text; button[0] = "Remove"; button[1] = "Cancel";
        break;
    case OM_DL_CONNTEST:
        if (ui->sess.st != OM_SS_ONLINE || !lobby->bps) { line = "Go online first."; break; }
        on_cat(on_cat(on_cat(om_od_num(on_cat(on_cat(om_od_num(text2, lobby->bps), " bps"), DOT "answers in "), lobby->rtt ? (uint32_t)lobby->rtt * 17u : 17u),
                " ms"), lobby->rtt ? "" : " or less"), lobby->waits ? " (W)" : "");
        line = text2;
        break;
    case OM_DL_JOINQ: {
        static const char *const k_q[3] = { "Play", "Watch", "Cancel" };
        const om_odroom *rm = ui->sel >= 1 && ui->sel <= lobby->nr ? &lobby->r[ui->sel - 1] : 0;
        const char *sub[3] = { 0, "No seat: you see the game", 0 };
        int yy = 72;
        if (!rm) break;
        if (rm->flags & OM_ODR_PLAYING) sub[0] = "A game is on: you watch, then play";
        else if (!rm->seats) sub[0] = OM_ONUI_PLAY_ANY;   /* the game's seats not known (onnet.c lobby_of) */
        else if (rm->taken < rm->seats) {
            on_cat(om_od_num(on_cat(text2, "Takes an open seat" DOT), (uint32_t)(rm->seats - rm->taken)), " free");
            sub[0] = text2;
        } else sub[0] = "Joins the wait line for the next game";
        g_layer = 6;
        on_box(64, 50, 256, 160, paper, edge);
        on_pen(g_colour[C_TEXT], paper);
        g_text_max_w = 176;
        on_text_face(SLOT_TITLE, OM_FACE_TITLE, rm->game, 74, 64, 0);
        on_cat(on_cat(text, rm->flags & OM_ODR_PRIVATE ? "Private" : rm->host), "'s room");
        on_pen(line_colour, paper);
        on_text(SLOT_WIDE, text, 74, yy + 3);
        yy += 10;
        for (i = 0; i < 3; i++) {
            int h = sub[i] ? 24 : 15, on = i == ui->dl_sel;
            uint16_t bf = on ? on_cursor_bar(70, yy, 250, yy + h - 2) : paper;
            on_pen(on ? g_colour[C_TEXT] : g_colour[C_ROW], bf);
            on_text(SLOT_MEDIUM, k_q[i], 78, yy + 11);
            if (sub[i]) { on_pen(on ? g_colour[C_LIGHT] : g_colour[C_DIM], bf); g_text_max_w = 168; on_text(SLOT_WIDE, sub[i], 78, yy + 21); }
            yy += h + 2;
        }
        return;
    }
    case OM_DL_ROOM_ACT: {                              /* a room place's actions: a list, Up / Down, A takes one */
        g_layer = 6;
        on_box(90, 57, 230, 57 + 33 + 16 * ui->n_acts, paper, edge);
        on_pen(g_colour[C_TEXT], paper);
        g_text_max_w = 130;
        on_text_face(SLOT_TITLE, OM_FACE_TITLE, title, 100, y + 13, 0);
        for (i = 0; i < ui->n_acts; i++) {
            int yy = y + 20 + 16 * i;
            uint16_t bf = i == ui->dl_sel ? on_cursor_bar(96, yy, 224, yy + 13) : paper;
            on_pen(i == ui->dl_sel ? g_colour[C_TEXT] : g_colour[C_LIGHT], bf);
            on_text(SLOT_MEDIUM, om_onui_ra_name(ui->acts[i]), 102, yy + 11);
        }
        return;
    }
    default: break;
    }
    g_layer = 6;
    {
        char title2[128];
        int two = om_uf_width(&om_face_title, title) > 200;
        if (two) om_title_wrap(&om_face_small, title, 200, title1, sizeof title1, title2, sizeof title2);   /* whole on line 1 if it fits */
        on_box(50, 57, 270, 57 + 54 + (line && *line ? 15 : 0) + (two ? 10 : 0), paper, edge);
        on_pen(g_colour[C_TEXT], paper);
        if (!two) on_text_face(SLOT_TITLE, OM_FACE_TITLE, title, 60, y + 13, 0);
        else {
            on_text(SLOT_WIDE, title1, 60, y + 11);
            g_text_max_w = 200;
            on_text(SLOT_WIDE, title2, 60, y + 23);
            y += 10;
        }
    }
    y += 18;
    if (line && *line) { on_pen(line_colour, paper); g_text_max_w = 200; on_text(SLOT_WIDE, line, 60, y + 11); y += 15; }
    for (i = 0, x = 60; i < 2 && button[i]; i++) {           /* the highlighted one filled (A takes it), the other edged */
        int w = on_text_w(button[i]) + 16, on = i == (button[1] ? ui->dl_sel : 0);
        uint16_t bf = on ? g_colour[C_ACCENT] : paper;
        on_rect(x, y + 2, x + w, y + 16, on ? bf : om_ui_mix(paper, g_colour[C_ACCENT2], 90), Z_ON_BAR);
        if (!on) on_rect(x + 1, y + 3, x + w - 1, y + 15, paper, Z_ON_DECO);
        on_pen(on ? g_colour[C_TEXT] : g_colour[C_LIGHT], bf);
        on_text(SLOT_MEDIUM, button[i], x + 8, y + 13);
        x += w + 5;
    }
}

/* --- rows and the frame ---------------------------------------------------------------------------------------- */
uint8_t om_ondraw_rows(const om_onui *ui, const om_odlobby *lobby)
{
    on_row row;
    char text[LINE_CAP];
    uint8_t rows = 0;
    if (ui->sc == OM_SC_LOBBY) return (uint8_t)(lobby->nr + 2u + on_free_players(lobby));
    if (ui->sc == OM_SC_TERMS) return om_term_count();
    if (ui->sc == OM_SC_ROOM) return om_onui_room_rows(ui);
    while (rows < 32 && on_list_row(ui, lobby, rows, &row, text)) rows++;
    return rows;
}

void om_ondraw_hl(om_onui *ui, const om_odlobby *lobby)
{
    om_onhl *hl = &ui->hl;
    const om_odpeer *peer = 0;
    int i = ui->sel;
    memset(hl, 0, sizeof *hl);
    if (ui->sc == OM_SC_LOBBY) {
        if (!i) hl->kind = OM_HL_CREATE;
        else if (i <= lobby->nr) {
            hl->kind = OM_HL_ROOM; hl->id = lobby->r[i - 1].handle; hl->flags = lobby->r[i - 1].flags;
            strcpy(hl->name, lobby->r[i - 1].host);
        } else if (!(peer = on_free_player(lobby, i - lobby->nr - 1))) hl->kind = OM_HL_CLASSIC;
    } else if (ui->sc == OM_SC_PLAYERS && i < lobby->np)
        peer = &lobby->p[i];
    if (peer) { hl->kind = OM_HL_PEER; hl->id = peer->idx; hl->flags = peer->where; strcpy(hl->name, peer->name); }
}

/* --- the player's card (F2.3), Online settings (F1.b6), Online terms (G.4) ----------------------------------------- */
static const om_odpeer *peer_named(const om_odlobby *lobby, const char *name)
{
    uint8_t i;
    for (i = 0; i < lobby->np; i++)
        if (!strcmp(lobby->p[i].name, name)) return &lobby->p[i];
    return 0;
}

static void on_player_view(const om_onui *ui, const om_odlobby *lobby)
{
    const om_odpeer *peer = peer_named(lobby, ui->card.name);
    uint8_t acts[3], n = om_onui_card_rows(ui, acts);
    int y1 = 99 + 17 * n;                               /* no "games you both have" stand-ins (no data: art audit) */
    char text[LINE_CAP];
    on_crumb("Online " ARROW " Players", 0);
    on_box(40, 48, 280, y1, g_colour[C_PANEL], g_colour[C_ACCENT2]);         /* below the heading's line (its descent ends at 47) */
    on_letter(ui->card.name, 50, 58, 21, g_colour[C_ACCENT]);
    on_pen(g_colour[C_TEXT], g_colour[C_PANEL]);
    on_text_face(SLOT_TITLE, OM_FACE_TITLE, ui->card.name, 77, 69, 0);
    on_pen(g_colour[C_DIM], g_colour[C_PANEL]);
    if (peer) on_text(SLOT_WIDE, peer_line(peer, text), 77, 80);
    if (peer) { on_ping_bars(262, 68, peer->ping); (void)on_conn_tag(peer->conn, 258, 68, g_colour[C_DIM], g_colour[C_PANEL]); }
    g_list_paper = g_colour[C_PANEL];
    on_list(ui, lobby, 98, 50, 270, 3);
    g_list_paper = 0;
}

static void on_settings_view(const om_onui *ui, const om_odlobby *lobby)
{
    on_crumb("Settings", 0);
    on_box(24, 48, 296, 193, g_colour[C_PANEL], g_colour[C_ACCENT2]);         /* below the heading's line (its descent ends at 47) */
    on_pen(g_colour[C_TEXT], g_colour[C_PANEL]);
    on_text_face(SLOT_TITLE, OM_FACE_TITLE, "Online", 33, 68, 0);
    g_list_paper = g_colour[C_PANEL];
    on_list(ui, lobby, 75, 33, 287, OM_ONUI_SET_ROWS);
    g_list_paper = 0;
}

static void on_terms_view(const om_onui *ui)
{   /* four terms at a time (the text pool's wide slots), the highlighted one barred; Up / Down scroll */
    int i, top = on_list_top(ui->sel, 4), y;
    on_crumb("Settings " ARROW " Online " ARROW " Online terms", 0);
    on_box(13, 48, 307, 196, g_colour[C_PANEL], g_colour[C_ACCENT2]);         /* below the heading's line (its descent ends at 47) */
    for (i = top; i < top + 4 && i < om_term_count(); i++) {
        const om_term *term = om_term_at((uint8_t)i);
        uint16_t paper = g_colour[C_PANEL];
        y = 52 + 36 * (i - top);
        if (i == ui->sel) paper = on_cursor_bar(15, y, 305, y + 34);
        on_pen(g_colour[C_ACCENT2], paper);
        on_text(SLOT_MEDIUM, term->term, 22, y + 13);
        on_pen(g_colour[C_PALE], paper);
        g_text_max_w = 280;
        g_text_scroll = i == ui->sel;                             /* the highlighted term's line scrolls when cut */
        on_text(SLOT_WIDE, term->line, 22, y + 28);
    }
    on_scroll_mark(305, 52, 52 + 36 * 4 - 3, top, om_term_count(), 4);
}

void om_ondraw(const om_onui *ui, const om_odlobby *lobby, const om_style *style, uint16_t fade, uint32_t frame)
{
    if (!s_slots_made) {
        int k, i, full = 0, small_h = om_uf_height(&om_face_small);
        uint32_t pool = POOL_START, end = POOL_END;
        om_ut_pool_swap(&pool, &end);                  /* om_ut_alloc hands out the saver range until swapped back */
        for (k = 0; k < SLOT_CLASSES; k++) {
            int class = k_alloc_order[k];
            for (i = 0; i < k_slot_count[class]; i++) full |= om_ut_alloc(&k_slots[class][i], k_slot_cap8[class] * 8, class ? small_h : om_uf_height(&om_face_title));
        }
        if (s_wide_slot[3].lut < OM_VRAM_SAVER + 0x85E0u) full = 1;   /* W 3.. past V_END (interstitial.c 0x32A00) */
        for (i = 0; i < 7; i++) full |= om_ut_alloc(&g_badge[i], 24, 11);
        for (i = 0; i < 11; i++) full |= om_ut_alloc(&g_digit[i], 8, small_h);
        om_ut_pool_swap(&pool, &end);
        for (i = 0; i < N_TABLES; i++) s_table[i].lut = pool + 32u * (uint32_t)i;
        s_slots_made = full ? 2 : 1;
    }
    if (s_slots_made != 1) return;
    s_style = style;
    g_text_fade = fade;
    if (frame != s_last_frame + 1u || (ui->sc == OM_SC_CONNECT) != s_connecting) {   /* a gap: the saver range may hold another
                                                         * owner's pixels; the connect screen's logo is there too */
        s_connecting = ui->sc == OM_SC_CONNECT;
        int k, i;
        for (k = 0; k < SLOT_CLASSES; k++)
            for (i = 0; i < k_slot_count[k]; i++) { k_slots[k][i].key = 0; k_slots[k][i].lut_ok = 0; }
        for (i = 0; i < 7; i++) { g_badge_shown[i] = 0; g_badge[i].lut_ok = 0; }
        for (i = 0; i < 11; i++) { g_digit[i].key = 0; g_digit[i].lut_ok = 0; }
        for (i = 0; i < N_TABLES; i++) s_table[i].lut_ok = 0;
        g_conn_words_made = 0;
        s_letters_made = 0;                                     /* the name glyphs and their LUT again */
        body_shade();
    }
    s_last_frame = frame;
    g_on_frame = frame;
    if (((uint32_t)ui->sc << 8 | ui->sel) != s_selected_key) { s_selected_key = (uint32_t)ui->sc << 8 | ui->sel; s_selected_at = frame; }
    memset(s_next_slot, 0, sizeof s_next_slot);
    s_tables_used = 0;
    g_layer = 0;
    g_colour[C_TEXT] = style->txt; g_colour[C_ROW] = style->row; g_colour[C_DIM] = style->dim; g_colour[C_ACCENT] = style->acc; g_colour[C_ACCENT2] = style->acc2;
    g_colour[C_GREEN] = ON_RGB(0x45D483); g_colour[C_AMBER] = ON_RGB(0xF5B942);
    g_colour[C_RED] = ON_RGB(0xFF7A6B); g_colour[C_LIGHT] = ON_RGB(0xC9D3EA);
    g_colour[C_PALE] = ON_RGB(0xD5E2FF); g_colour[C_PANEL] = style->list_eff; g_colour[C_EDGE] = om_ui_mix(style->list_eff, style->acc2, 80);
    g_colour[C_DIALOG] = style->ov_eff;
    om_ut_budget_us(40000);                             /* a new screen's words at once (a frame or two late) */
    if ((ui->sc == OM_SC_LIBRARY || (ui->sc == OM_SC_CHANGE_GAME && lobby->room_ok)) &&
        ui->dl == OM_DL_NONE) { status_chip(ui, lobby); return; }   /* online in the library (frame.c,
                                                         * OM_ON_F_CHIP): only the status chip over its header */
    /* submitted first what must not be dropped when the command list fills (Z orders them, not submission): the body,
     * the bar, a dialog or the bubble; then the screen */
    if (ui->sc != OM_SC_LIBRARY) om_v1_quad(0, 34, 319, 202, s_body_colour, OM_VRAM_GOUR + 8u * OM_G_ON0, 0, Z_ON_BODY);
    if (s_connecting) s_next_slot[SLOT_WIDE] = 3;                         /* the connect screen: only the wide slots past the scene's */
    hint_bar(ui);                                         /* logo and lines (pool order T M S W badges, see alloc) */
    if (ui->dl == OM_DL_HELP) on_term_bubble(ui);
    else if (ui->dl != OM_DL_NONE) on_dialog(ui, lobby);
    g_layer = 0;
    if (ui->sc != OM_SC_LIBRARY) status_chip(ui, lobby);
    if (ui->dl && ui->dl != OM_DL_HELP && ui->dl != OM_DL_CANT_JOIN && ui->sc > OM_SC_NAME) return;
    switch (ui->sc) {
    case OM_SC_CONNECT: on_connect_view(ui); break;
    case OM_SC_NAME: on_name_view(ui); break;
    case OM_SC_LOBBY: on_lobby_view(ui, lobby); break;
    case OM_SC_PLAYERS: {
        char k[16];
        om_od_num(on_cat(k, DOT), lobby->online);
        on_crumb(ui->sess.in_room ? "Online " ARROW " Invite" : "Online " ARROW " Players", ui->sess.in_room ? 0 : k);
        on_list(ui, lobby, 48, 10, 196, 7);
        break;
    }
    case OM_SC_ROOM: case OM_SC_CHANGE_GAME: on_room_view(ui, lobby); break;   /* CHANGE_GAME: until the library's list is read */
    case OM_SC_PLAYER: on_player_view(ui, lobby); break;
    case OM_SC_SETTINGS: on_settings_view(ui, lobby); break;
    case OM_SC_TERMS: on_terms_view(ui); break;
    default: break;
    }
}
