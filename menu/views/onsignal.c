/* menu/views/onsignal.c -- how a player is connected and their ping: words, bars, numbers. BSD-3-Clause. */
#include "onsignal.h"
#include <string.h>
#include "omlayout.h"
#include "ondraw.h"
#include "onpaint.h"
#include "v1.h"

/* ping bars (the canvas's): 3 bars + "NN ms"; ours, not the boards': <= 150 ms 3 bars green, <= 250 ms 2 amber, else
 * 1 red; none drawn while unknown (0 or 0xFFFF) */
static int ping_known(uint16_t ms) { return ms && ms != 0xFFFFu; }

#define PING_GOOD 150                                 /* the whole way between two Saturns, their own lines too */
#define PING_FAIR 250                                 /* two modems on a good line: some 230 ms */

uint16_t on_ping_colour(uint16_t ms) { return !ping_known(ms) ? g_colour[C_DIM] : ms <= PING_GOOD ? g_colour[C_GREEN]
                                       : ms <= PING_FAIR ? g_colour[C_AMBER] : g_colour[C_RED]; }

void on_ping_bars(int x, int bottom, uint16_t ms)
{
    int i, lit = ms <= PING_GOOD ? 3 : ms <= PING_FAIR ? 2 : 1;
    uint16_t ink = lit == 3 ? g_colour[C_GREEN] : lit == 2 ? g_colour[C_AMBER] : g_colour[C_RED];
    if (!ping_known(ms)) return;
    for (i = 0; i < 3; i++)
        on_rect(x + 3 * i, bottom - 3 - 2 * i, x + 3 * i + 1, bottom, i < lit ? ink : om_ui_mix(on_backdrop(x, bottom),
                                                                      g_colour[C_DIM], 90), Z_ON_DECO);
}

/* How a player is connected (sbc.h SB_CONN_*), a small framed tag that ends at x1: returns the px it takes, 0 for an
 * unknown one. */
static const char *const k_conn[5] = { "28k", "14k", "WiFi", "MSTR", "EMU" };

const char *on_conn_text(uint8_t conn) { return conn == 9u ? k_conn[0] : conn && conn < 5u ? k_conn[conn] : 0; }

#define CONN_H 8

typedef char conn_words_fit[OM_VRAM_CONN + 5u * 24u / 2u * CONN_H <= OM_VRAM_LOGO ? 1 : -1];
static uint8_t s_words_made;                            /* the words are in VRAM */
void on_conn_words_lost(void) { s_words_made = 0; }

void on_conn_word(uint8_t conn, int x, int base, uint16_t ink, uint16_t paper)
{   /* one texture a word, however many rows show it: they take no text slot */
    om_ut slot;
    int word = conn == 9u ? 0 : conn;
    if (!s_words_made) {
        uint8_t pixels[24 / 2 * CONN_H];
        int j;
        for (j = 0; j < 5; j++) {
            int w = (on_text_w(k_conn[j]) + 7) & ~7;
            memset(pixels, 0, sizeof pixels);
            om_uf_draw_tracked(&om_face_small, k_conn[j], pixels, w, w, CONN_H, 0, CONN_H, 0);
            om_v1_write_bytes(OM_VRAM_CONN + 96u * (uint32_t)j, pixels, (uint32_t)(w / 2 * CONN_H));
        }
        s_words_made = 1;
    }
    memset(&slot, 0, sizeof slot);
    slot.key = 1; slot.tex = OM_VRAM_CONN + 96u * (uint32_t)word;
    slot.w = (uint16_t)on_text_w(k_conn[word]); slot.w8 = (uint16_t)((slot.w + 7) & ~7);
    slot.h = slot.asc = CONN_H;
    on_text_in_table(slot, x, base, on_colour_table(ink, paper));
}

int on_conn_tag(uint8_t conn, int x1, int base, uint16_t ink, uint16_t paper)
{
    const char *word = on_conn_text(conn);
    int w;
    if (!word) return 0;
    w = on_text_w(word) + 5;
    on_rect(x1 - w + 1, base - 9, x1, base + 2, om_ui_mix(paper, ink, 110), Z_ON_DECO);
    on_rect(x1 - w + 2, base - 8, x1 - 1, base + 1, paper, Z_ON_DECO);
    on_conn_word(conn, x1 - w + 4, base, ink, paper);
    return w;
}

static void ping_digits(int right, int base, uint16_t ms, uint16_t ink, uint16_t paper)
{
    char digits[6];
    int i, n, x = right;
    uint32_t table = on_colour_table(ink, paper);
    if (ping_known(ms)) n = (int)(om_od_num(digits, ms) - digits);
    else { digits[0] = digits[1] = '-'; n = 2; }
    for (i = n - 1; i >= 0; i--) {
        const om_ut *glyph = on_digit(digits[i]);
        x -= glyph->w;
        on_text_in_table(*glyph, x, base, table);
    }
}

void on_ping_column(int x1, int y0, int y1, uint16_t ms, uint16_t ink, uint16_t paper)
{   /* bars, then the number, in the row's last PING_COLUMN_W px; bars dim while no ping has come */
    int i, bottom = y1 - (y1 - y0 > 11 ? 3 : 1), bars_x = x1 - PING_COLUMN_W + 2;
    if (ping_known(ms)) on_ping_bars(bars_x, bottom, ms);
    else for (i = 0; i < 3; i++)
        on_rect(bars_x + 3 * i, bottom - 3 - 2 * i, bars_x + 3 * i + 1, bottom, om_ui_mix(paper, g_colour[C_DIM], 70),
                Z_ON_DECO);
    ping_digits(x1 - 2, (y0 + y1) / 2 + 5, ms, ink, paper);
}
