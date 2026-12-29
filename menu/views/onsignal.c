/* menu/views/onsignal.c -- how a player is connected and their ping: words, bars, numbers. BSD-3-Clause. */
#include "onsignal.h"
#include <string.h>
#include "omlayout.h"
#include "ondraw.h"
#include "onpaint.h"
#include "v1.h"

/* ours, not the boards': the whole way between two Saturns, their own lines too; two modems on a good line are some
 * 230 ms apart */
#define PING_GOOD 150
#define PING_FAIR 250

static int ping_known(uint16_t ms) { return ms && ms != 0xFFFFu; }

uint16_t on_ping_colour(uint16_t ms)
{
    if (!ping_known(ms)) return g_colour[C_DIM];
    return ms <= PING_GOOD ? g_colour[C_GREEN] : ms <= PING_FAIR ? g_colour[C_AMBER] : g_colour[C_RED];
}

static void three_bars(int x, int bottom, int lit, uint16_t ink, uint16_t unlit)
{
    int i;
    for (i = 0; i < 3; i++)
        on_rect(x + 3 * i, bottom - 3 - 2 * i, x + 3 * i + 1, bottom, i < lit ? ink : unlit, Z_ON_DECO);
}

void on_ping_bars(int x, int bottom, uint16_t ms)
{
    if (!ping_known(ms)) return;
    three_bars(x, bottom, ms <= PING_GOOD ? 3 : ms <= PING_FAIR ? 2 : 1, on_ping_colour(ms),
               om_ui_mix(on_backdrop(x, bottom), g_colour[C_DIM], 90));
}

#define FAST_MODEM 9u                                   /* sbc.h SB_CONN_MODEM | SB_CONN_FAST; 1 to 4 are SB_CONN_* */
static const char *const k_conn[5] = { "28k", "14k", "WiFi", "MSTR", "EMU" };
static int conn_index(uint8_t conn) { return conn == FAST_MODEM ? 0 : conn && conn < 5u ? conn : -1; }

const char *on_conn_text(uint8_t conn)
{
    int i = conn_index(conn);
    return i < 0 ? 0 : k_conn[i];
}

/* one texture a word, however many rows show it: they take no text slot */
#define WORD_H     8
#define WORD_BYTES (24u / 2u * WORD_H)
typedef char conn_words_fit[OM_VRAM_CONN + 5u * WORD_BYTES <= OM_VRAM_LOGO ? 1 : -1];
static uint8_t s_words_made;                            /* they are in VRAM */

void on_conn_words_lost(void) { s_words_made = 0; }

static void conn_words_make(void)
{
    uint8_t pixels[WORD_BYTES];
    int i;
    for (i = 0; i < 5; i++) {
        int w = (on_text_w(k_conn[i]) + 7) & ~7;
        memset(pixels, 0, sizeof pixels);
        om_uf_draw_tracked(&om_face_small, k_conn[i], pixels, w, w, WORD_H, 0, WORD_H, 0);
        om_v1_write_bytes(OM_VRAM_CONN + WORD_BYTES * (uint32_t)i, pixels, (uint32_t)(w / 2 * WORD_H));
    }
    s_words_made = 1;
}

void on_conn_word(uint8_t conn, int x, int base, uint16_t ink, uint16_t paper)
{
    int i = conn_index(conn);
    om_ut word;
    if (!s_words_made) conn_words_make();
    memset(&word, 0, sizeof word);
    word.key = 1;
    word.tex = OM_VRAM_CONN + WORD_BYTES * (uint32_t)i;
    word.w = (uint16_t)on_text_w(k_conn[i]);
    word.w8 = (uint16_t)((word.w + 7) & ~7);
    word.h = word.asc = WORD_H;
    on_text_in_table(word, x, base, on_colour_table(ink, paper));
}

int on_conn_tag(uint8_t conn, int x1, int base, uint16_t ink, uint16_t paper)
{   /* the word in a 1 px frame */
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
{   /* a row's last PING_COLUMN_W px: the bars, then the number; dim bars and "--" while no ping has come */
    int bottom = y1 - (y1 - y0 > 11 ? 3 : 1), bars_x = x1 - PING_COLUMN_W + 2;
    if (ping_known(ms)) on_ping_bars(bars_x, bottom, ms);
    else three_bars(bars_x, bottom, 0, 0, om_ui_mix(paper, g_colour[C_DIM], 70));
    ping_digits(x1 - 2, (y0 + y1) / 2 + 5, ms, ink, paper);
}
