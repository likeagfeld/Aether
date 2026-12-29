/* menu/views/onconnect.c -- Aether Online's first screens: connecting, and the player's name. BSD-3-Clause. */
#include "onviews.h"
#include <string.h>
#include "omlayout.h"
#include "v1.h"

void om_istl_online_draw(const char *label, const char *line, uint32_t q12);   /* interstitial.h (it pulls sgl.h) */

char om_ondraw_why[40];

void on_connect_view(const om_onui *ui)
{   /* the start-up's scene again, its line and its bar telling how far the call has come */
    static const char *const k_busy[3] = { "Looking for the modem" ELLIPSIS, "Calling your DreamPi or PC" ELLIPSIS,
                                           "Joining the lobby" ELLIPSIS };
    static const char *const k_failed[3] = { "No WiFi adapter or modem", "Your DreamPi or PC didn't answer",
                                             "Couldn't join the lobby" };
    static char why[64];
    int adapter = om_on_via == OM_VIA_ADAPTER || om_on_via == OM_VIA_BOTH;
    int modem = om_on_via == OM_VIA_HELD || om_on_via == OM_VIA_PICKED;     /* with an adapter there: it says so */
    int step = ui->check_step > 2 ? 2 : ui->check_step;
    const char *line = k_failed[step];
    if (ui->sess.st != OM_SS_OFF) {
        line = step != 1 ? k_busy[step] : adapter ? "Calling over the WiFi adapter" ELLIPSIS
             : modem ? "Calling over the modem" ELLIPSIS : k_busy[1];
        om_istl_online_draw("GETTING YOU ONLINE", line, (uint32_t)(step + 1) * 1024u);
        return;
    }
    if (step == 1 && adapter) line = "Your WiFi adapter got no answer";
    if (!step && om_on_via == OM_VIA_OLD) line = "Update your WiFi adapter";
    else if (!step && om_ondraw_why[0]) {
        strcat(strcpy(why, "No adapter or modem: "), om_ondraw_why);
        line = why;
    }
    om_istl_online_draw("NOT CONNECTED", line, (uint32_t)step * 1024u);
}

#define KEY_SPACING 96                                  /* the key rows' letter spacing (track8): about 19 px a key */

static int key_x(const char *row, int key)
{   /* the pen x of a key in a row drawn from x 68 (the spacing comes before every key but the first) */
    char before[11];
    memcpy(before, row, (size_t)key); before[key] = 0;
    return key ? 68 + om_uf_width_tracked(&om_face_small, before, KEY_SPACING) + KEY_SPACING / 8 : 68;
}

/* the name field: a sprite a letter from glyphs uploaded once, never a texture rewritten while VDP1 may draw it */
static uint16_t s_letter_tex[OM_KEY_LT + 1];            /* each key's, then the '-': VRAM offset / 8 */
static uint8_t s_letters_made;
static om_ut s_letter_table;

void on_name_letters_lost(void) { s_letters_made = 0; }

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
        for (row = 0; row < glyph->h; row++)
            memcpy(pixels + row * (w8 / 2u), om_face_title.bits + glyph->off + row * row_bytes, row_bytes);
        om_v1_write_bytes(at, pixels, bytes);
        s_letter_tex[i] = (uint16_t)(at >> 3);
        at += (bytes + 7u) & ~7u;
    }
    s_letter_table.lut = OM_VRAM_NAMEG_LUT;
    s_letter_table.lut_ok = 0;
    s_letters_made = 1;
}

static void name_field(const char *s, int x, int base, uint16_t paper)
{   /* a name set elsewhere (RF-EMU) keeps its place: a character with no letter here is a blank of its width */
    int pen_x8 = 0, i;
    if (!s_letters_made) name_letters_make();
    om_ut_colors(&s_letter_table, g_colour[C_TEXT], paper, g_text_fade);
    for (i = 0; s[i]; i++) {
        const char *key = strchr(om_onui_keys, s[i]);
        int letter = key ? (int)(key - om_onui_keys) : s[i] == '-' ? OM_KEY_LT : -1;
        const om_glyph *glyph;
        if (s[i] < 0x20 || s[i] > 0x7E) continue;
        glyph = &om_face_title.g[s[i] - 0x20];
        if (i) pen_x8 += 16;
        if (letter >= 0 && glyph->w)
            om_v1_sprite(x + ((pen_x8 + 4) >> 3) + glyph->xoff, base + glyph->yoff, (uint32_t)s_letter_tex[letter] << 3,
                         (glyph->w + 7) & ~7, glyph->h, OM_VRAM_NAMEG_LUT, 0, LAYER(Z_ON_TEXT));
        pen_x8 += glyph->adv8;
    }
}

static void key_rows(const om_onui *ui, uint16_t paper)
{   /* 1-0, A-J, K-T, U-Z _ */
    int row;
    for (row = 0; row < 4; row++) {
        int first = row * 10, n = row < 3 ? 10 : 7, base = 108 + 18 * row, at = ui->key - first;
        char keys[11];
        memcpy(keys, om_onui_keys + first, (size_t)n);
        keys[n] = 0;
        if (at >= 0 && at < n) {                        /* the ring: its edge, then the panel's fill inside */
            char under[2] = { keys[at], 0 };
            int x0 = key_x(keys, at) - 5, x1 = x0 + 9 + on_text_w(under);
            on_rect(x0, base - 12, x1, base + 4, g_colour[C_ACCENT2], Z_ON_DECO);
            on_rect(x0 + 1, base - 11, x1 - 1, base + 3, paper, Z_ON_DECO);
        }
        on_pen(g_colour[C_TEXT], paper);
        on_text_face(SLOT_WIDE, OM_FACE_SMALL, keys, 68, base, KEY_SPACING);
    }
}

static void key_caps(const om_onui *ui, uint16_t paper)
{   /* under the columns they answer for */
    static const char *const k_cap[4] = { "<", ">", "Delete", "Done" };
    static const uint8_t k_first_column[5] = { 0, 1, 2, 6, 10 };
    int i;
    for (i = 0; i < 4; i++) {
        int x0 = key_x(om_onui_keys, k_first_column[i]) - 5, x1 = key_x(om_onui_keys, k_first_column[i + 1]) - 9;
        int selected = ui->key == OM_KEY_LT + i, refused = i == 3 && !om_name_valid(ui->edit);
        uint16_t fill = selected ? g_colour[C_ACCENT] : paper;
        on_rect(x0, 168, x1, 186, selected ? fill : om_ui_mix(paper, g_colour[C_ACCENT2], 90), Z_ON_BAR);
        if (!selected) on_rect(x0 + 1, 169, x1 - 1, 185, paper, Z_ON_DECO);
        on_pen(refused ? g_colour[C_DIM] : g_colour[C_TEXT], fill);
        g_text_align = TEXT_CENTRE;
        on_text(SLOT_MEDIUM, k_cap[i], (x0 + x1) / 2, 181);
    }
}

void on_name_view(const om_onui *ui)
{
    int renaming = ui->sess.st == OM_SS_ONLINE, cursor_x;
    uint16_t paper = om_ui_mix(on_backdrop(80, 160), ON_BLACK, 170);
    char before[OM_NAME_MAX + 1];
    on_crumb(renaming ? "Settings " ARROW " Online" : "Online" DOT "first time", 0);
    if (!ui->dl) {                                      /* a dialog takes the title face's other slot */
        on_pen(g_colour[C_TEXT], on_backdrop(60, 50));
        on_text_face(SLOT_TITLE, OM_FACE_TITLE, renaming ? "Your name" : "Pick a name", 50, 58, 0);
    }
    on_box(50, 64, 270, 87, paper, g_colour[C_ACCENT2]);
    name_field(ui->edit, 57, 82, paper);
    memcpy(before, ui->edit, ui->cur);
    before[ui->cur] = 0;
    cursor_x = 57 + om_uf_width_tracked(&om_face_title, before, 16);
    on_rect(cursor_x, 68, cursor_x + 1, 84, g_colour[C_ACCENT2], Z_ON_DECO);
    on_box(50, 91, 270, 191, paper, g_colour[C_EDGE]);
    key_rows(ui, paper);
    key_caps(ui, paper);
}
