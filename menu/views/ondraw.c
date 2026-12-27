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
#define ARR "\xE2\x80\xBA"
#define ELL "\xE2\x80\xA6"

/* Z: in front of the menu (uiview.h Z_RC 143 is its frontmost); a dialog's layer 6 nearer (popups are never open with
 * an Online screen, so their band 141..128 is free) */
enum { ZO_BODY = 141, ZO_PANEL = 140, ZO_BAR = 139, ZO_DECO = 138, ZO_TXT = 137 };
static int s_zl;
#define ZZ(z) ((z) - s_zl)
char om_ondraw_why[40];

/* text slots by width class, handed out in drawing order each frame: a screen draws its strings in the same order
 * every frame, so a slot re-rasterises only when its string changes (uitext.h) */
#define POOL0 OM_VRAM_SAVER
#define POOL1 OM_VRAM_VERTAG_L
enum { K_T, K_W, K_M, K_S, K_N };
static const uint8_t k_order[K_N] = { K_T, K_M, K_S, K_W };
#define NT 2
#define NW 6
#define NM 16
#define NS 16
#define NI 21                                           /* colour tables for the tags and the pings: what the pool has left */
static om_ut s_t[NT], s_w[NW], s_m[NM], s_s[NS], s_bdg[7], s_dg[11];   /* s_dg: the ping's 0-9 and '-' */
static om_ut *const k_cls[K_N] = { s_t, s_w, s_m, s_s };
static const uint8_t k_n[K_N] = { NT, NW, NM, NS };
static const uint8_t k_cap8[K_N] = { 224 / 8, 304 / 8, 120 / 8, 80 / 8 };   /* W: the bar; S: a seat's tag */
#define SLOT(cap, h) (32u + (((cap) / 2u * (h) + 31u) & ~31u) + ((cap) >= 128u ? 96u : 0u))
typedef char pool_fits[NT * SLOT(224u, 18u) + NW * SLOT(304u, 14u) + NM * SLOT(120u, 14u) + NS * SLOT(80u, 14u) +
                       7u * SLOT(24u, 11u) + 11u * SLOT(8u, 14u) + NI * 32u <= POOL1 - POOL0 ? 1 : -1];
static om_ut s_ink[NI];                                 /* only their LUTs */
static uint8_t s_nink, s_tok;                           /* tables used this frame; the tags are in VRAM */
static uint8_t s_next[K_N], s_alloc;         /* s_alloc: 1 the slots are made, 2 they did not fit */
static const om_icon *s_bico[7];
static uint32_t s_last;
static uint8_t s_con;
static const om_style *S;
static uint16_t s_vis, s_base;

/* colours, worked out once a frame */
enum { C_TXT, C_ROW, C_DIM, C_ACC, C_ACC2, C_GRN, C_AMB, C_RED, C_LIT, C_PALE, C_BOX, C_EDGE, C_OV, C_N };
static uint16_t c[C_N];
#define BLACK 0x8000u
#define RGB(v) ((uint16_t)(0x8000u | (((v) >> 3) & 31u) << 10 | (((v) >> 11) & 31u) << 5 | (((v) >> 19) & 31u)))   /* 0xRRGGBB */

/* the pen: colours, alignment (0 left, 1 right, 2 centre) and cut width for the next text */
static uint16_t s_fg, s_bg;
static uint8_t s_al;
static int16_t s_clip;
static uint8_t s_mq;                                    /* the next text marquees when wider than s_clip (the menu's) */
static uint32_t s_frame, s_mq_t0, s_mq_key;            /* the frame; when the selection last changed (its restart) */
static uint32_t s_fps = 6000;
void om_ondraw_fps(uint32_t fps) { s_fps = fps; }

static uint16_t bgat(int x, int y) { return (uint16_t)(om_v2_bg_at(x, y) | 0x8000u); }
static uint16_t mix(uint16_t a, uint16_t b, uint32_t t) { return om_ui_mix(a, b, t); }

/* the body: a Gouraud quad through the theme background's colours at its corners (an offset is +-16 steps a
 * channel, VDP1_Manual 5.3: the Aether themes' backgrounds stay inside that over the body) */
typedef char gour_slots[OM_G_ON0 < OM_VRAM_GOUR_N ? 1 : -1];
static void bands(void)
{
    int i, ch, d[4][3], base[3];
    uint16_t k[4], g[4];
    k[0] = bgat(4, 34); k[1] = bgat(315, 34); k[2] = bgat(315, 202); k[3] = bgat(4, 202);
    for (ch = 0; ch < 3; ch++) {
        int sum = 0;
        for (i = 0; i < 4; i++) sum += (k[i] >> (5 * ch)) & 31;
        base[ch] = (sum + 2) >> 2;
        for (i = 0; i < 4; i++) d[i][ch] = ((k[i] >> (5 * ch)) & 31) - base[ch];
    }
    for (i = 0; i < 4; i++) g[i] = om_v1_gour_delta(d[i][0], d[i][1], d[i][2]);
    s_base = (uint16_t)(0x8000u | base[0] | base[1] << 5 | base[2] << 10);
    om_v1_gouraud(OM_VRAM_GOUR + 8u * OM_G_ON0, g[0], g[1], g[2], g[3]);
}

static void rect(int x0, int y0, int x1, int y1, uint16_t col, int z)
{
    om_v1_quad(x0, y0, x1, y1, col | 0x8000u, 0, 0, ZZ(z));
}
#define pill rect
static void box(int x0, int y0, int x1, int y1, uint16_t fill, uint16_t edge)
{   /* a panel: its 1 px edge, then its fill */
    rect(x0, y0, x1, y1, edge, ZO_PANEL);
    rect(x0 + 1, y0 + 1, x1 - 1, y1 - 1, fill, ZO_PANEL - 1);
}

static void pen(uint16_t fg, uint16_t bg) { s_fg = fg; s_bg = bg; }
static int sw(const char *s) { return om_uf_width(&om_face_small, s); }
static int other(int k, const char *s, int clip, int track)
{   /* a full class: a free slot of another one that holds the text, K_N if there is none */
    if ((k == K_W || k == K_S) && s_next[K_M] < NM) return K_M;
    return k == K_M && s_next[K_S] < NS && ((clip > 0 && clip <= 80) || sw(s) + (track ? (int)strlen(s) : 0) <= 80) ? K_S : K_N;
}
static uint32_t ink(uint16_t fg, uint16_t bg)
{   /* a colour table of these two for this frame */
    int i;
    for (i = 0; i < s_nink; i++) if (s_ink[i].fg == fg && s_ink[i].bg == bg) return s_ink[i].lut;
    if (s_nink < NI) s_nink++;
    om_ut_colors(&s_ink[s_nink - 1], fg, bg, s_vis);
    return s_ink[s_nink - 1].lut;
}
static void in_ink(om_ut t, int x, int base, uint32_t lut) { t.lut = lut; om_ut_draw_base(&t, x, base, 0, ZZ(ZO_TXT)); }
static int tx_face(int k, int face, const char *s, int x, int base, int track)
{
    om_ut *t;
    int clip = s_clip, al = s_al, mq = s_mq;
    s_clip = 0; s_al = 0; s_mq = 0;
    if (!s || !*s) return 0;
    if (s_next[k] >= k_n[k]) k = other(k, s, clip, track);
    if (k == K_N) return 0;
    t = &k_cls[k][s_next[k]++];
    if (mq && clip > 0 && !al && !track && s_fps) {     /* cut-off text scrolls, as the library's (marquee.c, uitext.h) */
        om_ut_text(t, face, s, t->cap);
        om_ut_colors(t, s_fg, s_bg, s_vis);
        om_ut_draw_box(t, x, x + clip - 1, base, 0, om_marquee_off(s_frame - s_mq_t0, t->w, clip, s_fps),
                       om_marquee_period(t->w, clip), 0, ZZ(ZO_TXT) + 1, ZZ(ZO_TXT));
        return t->w;
    }
    if (track) om_ut_text_tracked(t, face, s, track > 1 ? track : 8);
    else om_ut_text(t, face, s, clip <= 0 || clip > t->cap ? t->cap : clip);
    om_ut_colors(t, s_fg, s_bg, s_vis);
    if (al == 1) x = x + 1 - t->w;
    else if (al == 2) x -= t->w / 2;
    om_ut_draw_base(t, x, base, 0, ZZ(ZO_TXT));
    return t->w;
}
static int tx(int k, const char *s, int x, int base) { return tx_face(k, OM_FACE_SMALL, s, x, base, 0); }
static int caption(const char *s, int x, int base)
{   /* the boards' spaced capitals (ROOMS, MODEM, PLAYERS ...), on the pen's paper */
    s_fg = c[C_ACC2];
    return tx_face(K_M, OM_FACE_SMALL, s, x, base, 1);
}

static char *cat(char *o, const char *s) { while (*s) *o++ = *s++; *o = 0; return o; }
static char *catn(char *o, const char *s, uint32_t n)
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
static uint16_t selbar(int x0, int y0, int x1, int y1)
{
    om_v1_quad(x0, y0, x1, y1, S->ovbar_base, OM_VRAM_GOUR + 8u * OM_G_OVBAR, 0, ZZ(ZO_BAR));
    rect(x0, y0, x0 + 1, y1, c[C_ACC2], ZO_BAR - 1);
    return mix(S->ovbar_l, S->ovbar_r, 60);
}

static void tag(const char *s, uint16_t col, uint16_t bg, int x1, int y)
{   /* a pill, right edge x1, 11 px tall from y: the word in its colour on a tint of it */
    uint16_t f = mix(bg, col, 60);
    pill(x1 - sw(s) - 7, y, x1, y + 10, f, ZO_DECO);
    pen(col, f);
    s_al = 1;
    tx(K_S, s, x1 - 3, y + 9);
}
static void tile(int x0, int y0, int x1, int y1)
{   /* a game's cover stand-in: the library's NO ART card, no words */
    rect(x0, y0, x1, y1, RGB(0x78788C), ZO_DECO);
    rect(x0 + 1, y0 + 1, x1 - 1, y1 - 1, RGB(0x282830), ZO_DECO - 1);
}
static void thumb(int x0, int y0, int x1, int y1, uint16_t lib)
{
    uint32_t tex;
    int tall, d;
    if (!lib || !om_art_thumb((uint16_t)(lib - 1u), &tex, &tall)) { tile(x0, y0, x1, y1); return; }
    if (tall) { d = (x1 - x0 + 1 - (y1 - y0 + 1) * 16 / 25) / 2; x0 += d; x1 -= d; }   /* 128x200 */
    else { d = (y1 - y0 - (x1 - x0)) / 2; y0 += d; y1 -= d; }                        /* 160x160 */
    om_v1_scaled(x0, y0, x1, y1, tex, tall ? 128 : 160, tall ? 200 : 160, 0, 0, 0, ZZ(ZO_DECO));
}
static void letter(const char *s, int x, int y, int d, uint16_t fill)
{   /* a square of fill with one character centred: an avatar's initial, the create row's "+" */
    char t[2];
    t[0] = s[0]; t[1] = 0;
    pill(x, y, x + d - 1, y + d - 1, fill, ZO_DECO);
    pen(c[C_TXT], fill);
    s_al = 2;
    tx(K_S, t, x + d / 2, y + d / 2 + 4);
}

static const char *game_of(const om_onui *u, const om_odlobby *l)
{
    uint8_t n;
    const om_ongame *g = om_onui_card(&n);
    if (u->nogame && u->sess.in_room) return "No game yet";
    if (l->game) return l->game;
    return u->is_host && u->game < n ? g[u->game].title : "";
}

/* --- header chip, crumb, button bar ---------------------------------------------------------------------------- */
#define CHIP_X1 266
static void chip(const om_onui *u, const om_odlobby *l)
{
    char t[40], *o = t;
    uint16_t k = c[C_GRN], f;
    int w, x0;
    if (u->sess.st == OM_SS_OFF) { k = RGB(0x6F86B8); cat(o, "Offline"); }
    else if (u->sess.st != OM_SS_ONLINE && u->sc != OM_SC_NAME) {   /* at the name the lobby has answered (F1.4) */ k = c[C_AMB]; cat(o, u->sess.st == OM_SS_CONNECTING ? "Connecting" ELL : "Reconnecting" ELL); }
    else if (l->checking) cat(o, "Checking games" ELL);
    else if (u->sess.in_room) cat(o, "In room" DOT);     /* the game after it, scrolling (below) */
    else om_od_num(cat(o, "Online" DOT), l->online);
    w = sw(t) + (u->sess.in_room && u->sess.st == OM_SS_ONLINE && !l->checking ? sw(game_of(u, l)) : 0);
    if (w > 100) w = 100;
    x0 = CHIP_X1 - w - 20;                              /* the wordmark ends near 150, the clock starts near 280 */
    f = mix(bgat(x0, 18), BLACK, 110);
    rect(x0, 11, CHIP_X1, 25, k, ZO_PANEL);
    rect(x0 + 1, 12, CHIP_X1 - 1, 24, f, ZO_BAR);
    rect(x0 + 6, 16, x0 + 10, 20, k, ZO_DECO);
    pen(mix(k, 0xFFFF, 150), f);
    s_clip = 100;
    w = tx(s_con ? K_W : K_M, t, x0 + 14, 22);          /* the connect screen: a slot past the scene's logo */
    if (u->sess.in_room && u->sess.st == OM_SS_ONLINE && !l->checking) {
        pen(mix(k, 0xFFFF, 150), f);
        s_clip = (int16_t)(100 - w);
        s_mq = 1;
        tx(K_M, game_of(u, l), x0 + 14 + w, 22);
    }
}

static void crumb(const char *a, const char *b)
{
    char t[64];
    cat(cat(t, a), b ? b : "");
    pen(c[C_DIM], bgat(20, 40));
    tx(K_W, t, 12, 45);
}

/* OM_HK_* below R is the action whose default button is that key */
typedef char hk_acts[(int)OM_HK_C == (int)OM_ACT_INFO && (int)OM_HK_Z == (int)OM_ACT_FILTER ? 1 : -1];
static const om_icon *bico(uint8_t key)
{
    return key == OM_HK_ST ? &om_icon_badge_st : om_act_badge(key == OM_HK_R ? OM_ACT_PGDN : key);
}
static void hintbar(const om_onui *u)
{
    om_hint h[7];
    char t[96], *o = t;
    uint8_t n = om_hints(u, h), i, k, sp = (uint8_t)sw(" ");
    int tot = 0, gap;
    uint16_t band = mix(bgat(160, 213), BLACK, 190);
    for (i = 0; i < n; i++) tot += bico(h[i].key)->w + 4 + sw(h[i].label);
    gap = n > 1 ? (296 - tot - n * (sp - 1)) / (n - 1) : 0;   /* each item's blanks round up by up to sp - 1 */
    gap = gap > 16 ? 16 : gap < 4 ? 4 : gap;
    rect(0, 199, 319, 217, band, ZO_PANEL);   /* inside the menu's FOOTER (layout.h, ends at 215): 223 bled off */
    for (i = 0; i < n; i++) {
        const om_icon *ic = bico(h[i].key);
        uint8_t tone = h[i].tone;
        for (k = (uint8_t)((ic->w + 4 + (i ? gap : 0) + sp - 1) / sp); k; k--) *o++ = ' ';
        *o = 0;
        if (s_bico[i] != ic) { om_ut_icon(&s_bdg[i], ic); s_bico[i] = ic; s_bdg[i].lut_ok = 0; }
        om_ut_badge_colors(&s_bdg[i], band, tone == OM_HT_GREEN ? c[C_GRN] : tone == OM_HT_RED ? c[C_RED] :
                                            tone == OM_HT_DIM ? mix(band, c[C_DIM], 120) : c[C_LIT],
                           tone == OM_HT_GREEN ? RGB(0x06301B) : tone == OM_HT_RED ? RGB(0x3A0B06) :
                           tone == OM_HT_DIM ? band : RGB(0x0A1A4D));
        om_ut_draw(&s_bdg[i], 8 + sw(t) - ic->w - 4, 203, 0, ZZ(ZO_TXT));
        o = cat(o, h[i].label);
    }
    pen(c[C_LIT], band);
    s_clip = 304;                                       /* the wide slot's whole width: ends at 312 */
    tx(K_W, t, 8, 212);
}

/* --- connecting, the name -------------------------------------------------------------------------------------- */
static void title(const char *t)
{
    pen(c[C_TXT], bgat(60, 50));
    tx_face(K_T, OM_FACE_TITLE, t, 50, 58, 0);
}

static void dialing(const om_onui *u)
{
    static const char *const k_busy[3] = { "Looking for the modem" ELL, "Calling your DreamPi or PC" ELL,
                                           "Joining the lobby" ELL };
    static const char *const k_ft[3] = { "No modem found", "Your DreamPi or PC didn't answer", "Couldn't join the lobby" };
    static char t[56];
    int at = u->check_step > 2 ? 2 : u->check_step, f = u->sess.st == OM_SS_OFF;
    const char *line = f ? k_ft[at] : k_busy[at];
    if (f && !at && om_ondraw_why[0]) { strcpy(t, "No modem: "); strcat(t, om_ondraw_why); line = t; }
    om_istl_online_draw(f ? "NOT CONNECTED" : "GETTING YOU ONLINE", line, (uint32_t)(f ? at : at + 1) * 1024u);
}

#define KEY_TR 96                                       /* the key rows' letter spacing (track8): about 19 px a key */
static int key_x(const char *row, int c)
{   /* the pen x of key c in a row drawn from x 68 (the spacing comes before every key but the first) */
    char p[11];
    memcpy(p, row, (size_t)c); p[c] = 0;
    return c ? 68 + om_uf_width_tracked(&om_face_small, p, KEY_TR) + KEY_TR / 8 : 68;
}
/* the name field: a sprite a letter from glyphs uploaded once, never a texture rewritten while VDP1 may draw it */
static uint16_t s_gofs[OM_KEY_LT + 1];                  /* each key's glyph texture (then '-'), VRAM offset / 8 */
static uint8_t s_gok;
static om_ut s_glut;
static void name_glyphs(void)
{
    uint32_t at = OM_VRAM_NAMEG_A, end = OM_VRAM_NAMEG_A_END;
    uint8_t px[16 / 2 * 18];
    unsigned i;
    for (i = 0; i <= OM_KEY_LT; i++) {
        const om_glyph *g = &om_face_title.g[(i < OM_KEY_LT ? om_onui_keys[i] : '-') - 0x20];
        unsigned w8 = (g->w + 7u) & ~7u, sw = (g->w + 1u) >> 1, r, n = w8 / 2u * g->h;
        if (at + n > end) { at = OM_VRAM_NAMEG_B; end = OM_VRAM_NAMEG_B_END; }
        memset(px, 0, sizeof px);
        for (r = 0; r < g->h; r++) memcpy(px + r * (w8 / 2u), om_face_title.bits + g->off + r * sw, sw);
        om_v1_write_bytes(at, px, n);
        s_gofs[i] = (uint16_t)(at >> 3);
        at += (n + 7u) & ~7u;
    }
    s_glut.lut = OM_VRAM_NAMEG_LUT;
    s_glut.lut_ok = 0;
    s_gok = 1;
}
static void name_field(const char *s, int x, int base, uint16_t bg)
{
    int pen8 = 0, i;
    if (!s_gok) name_glyphs();
    om_ut_colors(&s_glut, c[C_TXT], bg, s_vis);
    for (i = 0; s[i]; i++) {                             /* a name set elsewhere (RF-EMU) keeps its place: a letter
                                                         * with no glyph here is a blank of its width */
        const char *k = strchr(om_onui_keys, s[i]);
        int j = k ? (int)(k - om_onui_keys) : s[i] == '-' ? OM_KEY_LT : -1;
        const om_glyph *g;
        if (s[i] < 0x20 || s[i] > 0x7E) continue;
        g = &om_face_title.g[s[i] - 0x20];
        if (i) pen8 += 16;
        if (j >= 0 && g->w) om_v1_sprite(x + ((pen8 + 4) >> 3) + g->xoff, base + g->yoff, (uint32_t)s_gofs[j] << 3,
                               (g->w + 7) & ~7, g->h, OM_VRAM_NAMEG_LUT, 0, ZZ(ZO_TXT));
        pen8 += g->adv8;
    }
}
static void naming(const om_onui *u)
{
    static const char *const k_cap[4] = { "<", ">", "Delete", "Done" };
    static const uint8_t k_c0[5] = { 0, 1, 2, 6, 10 };   /* each cap's columns */
    int ren = u->sess.st == OM_SS_ONLINE, r, x;
    uint16_t nb = mix(bgat(80, 160), BLACK, 170);
    char p[OM_NAME_MAX + 1];
    crumb(ren ? "Settings " ARR " Online" : "Online" DOT "first time", 0);
    if (!u->dl) title(ren ? "Your name" : "Pick a name");   /* a dialog takes the title face's other slot */
    box(50, 64, 270, 87, nb, c[C_ACC2]);
    name_field(u->edit, 57, 82, nb);
    memcpy(p, u->edit, u->cur); p[u->cur] = 0;
    x = 57 + om_uf_width_tracked(&om_face_title, p, 16);
    rect(x, 68, x + 1, 84, c[C_ACC2], ZO_DECO);
    box(50, 91, 270, 191, nb, c[C_EDGE]);
    for (r = 0; r < 4; r++) {                           /* 1-0, A-J, K-T, U-Z _ */
        int k0 = r * 10, n = r < 3 ? 10 : 7, base = 108 + 18 * r;
        char row[11];
        memcpy(row, om_onui_keys + k0, (size_t)n); row[n] = 0;
        if (u->key >= k0 && u->key < k0 + n) {          /* the ring: its edge, then the panel's fill inside */
            char g[2] = { row[u->key - k0], 0 };
            x = key_x(row, u->key - k0);
            rect(x - 5, base - 12, x + om_uf_width(&om_face_small, g) + 4, base + 4, c[C_ACC2], ZO_DECO);
            rect(x - 4, base - 11, x + om_uf_width(&om_face_small, g) + 3, base + 3, nb, ZO_DECO);
        }
        pen(c[C_TXT], nb);
        tx_face(K_W, OM_FACE_SMALL, row, 68, base, KEY_TR);
    }
    for (r = 0; r < 4; r++) {                           /* the caps under the columns they answer for */
        int x0 = key_x(om_onui_keys, k_c0[r]) - 5, x1 = key_x(om_onui_keys, k_c0[r + 1]) - 9, on = u->key == OM_KEY_LT + r;
        uint16_t f = on ? c[C_ACC] : nb;
        pill(x0, 168, x1, 186, on ? f : mix(nb, c[C_ACC2], 90), ZO_BAR);
        if (!on) pill(x0 + 1, 169, x1 - 1, 185, nb, ZO_DECO);
        pen(r == 3 && !om_name_valid(u->edit) ? c[C_DIM] : c[C_TXT], f);   /* Done: only a name it takes */
        s_al = 2;
        tx(K_M, k_cap[r], (x0 + x1) / 2, 181);
    }
}

/* --- the Lobby (F1.5, F2.1) ------------------------------------------------------------------------------------ */
static uint8_t lobby_free(const om_odlobby *l)
{
    uint8_t i, k = 0;
    for (i = 0; i < l->np; i++) k += l->p[i].where == OM_ODP_LOBBY;
    return k;
}
uint8_t om_ondraw_lobby_players(const om_odlobby *l) { return (uint8_t)(l->nr + 1u); }
typedef char od_flags_agree[OM_ODR_PRIVATE == OM_HLF_PRIVATE && OM_ODR_PLAYING == OM_HLF_PLAYING && OM_ODR_MINE == OM_HLF_MINE &&
                            OM_ODP_ROOM == OM_HLP_ROOM && OM_ODP_PLAYING == OM_HLP_PLAYING &&
                            OM_ODP_OFFLINE == OM_HLP_OFFLINE ? 1 : -1];
static int top_of(int sel, int vis) { return sel >= vis ? sel - vis + 1 : 0; }
static void sbar(int x1, int y0, int y1, int top, int n, int vis)
{   /* a list's scroll thumb at its right edge when it scrolls, as the popups' (pdraw.c thumb) */
    int hh = y1 - y0 + 1;
    if (n > vis) rect(x1 - 1, y0 + hh * top / n, x1, y0 + hh * (top + vis) / n - 1, c[C_DIM], ZO_BAR - 1);
}
static const om_odpeer *lobby_peer(const om_odlobby *l, int j)
{   /* the Lobby's j-th player not in a room */
    uint8_t i;
    for (i = 0; i < l->np; i++)
        if (l->p[i].where == OM_ODP_LOBBY && !j--) return &l->p[i];
    return 0;
}

/* ping bars (the canvas's): 3 bars + "NN ms"; ours, not the boards': <= 150 ms 3 bars green, <= 250 ms 2 amber, else
 * 1 red; none drawn while unknown (0 or 0xFFFF) */
static int known(uint16_t ms) { return ms && ms != 0xFFFFu; }
#define OM_WAY_GOOD 150                                 /* the whole way between two Saturns, their own lines too */
#define OM_WAY_FAIR 250                                 /* two modems on a good line: some 230 ms */
static uint16_t way_ink(uint16_t ms) { return !known(ms) ? c[C_DIM] : ms <= OM_WAY_GOOD ? c[C_GRN] : ms <= OM_WAY_FAIR ? c[C_AMB] : c[C_RED]; }
static void bars(int x, int yb, uint16_t ms)
{
    int i, n = ms <= OM_WAY_GOOD ? 3 : ms <= OM_WAY_FAIR ? 2 : 1;
    uint16_t k = n == 3 ? c[C_GRN] : n == 2 ? c[C_AMB] : c[C_RED];
    if (!known(ms)) return;
    for (i = 0; i < 3; i++)
        rect(x + 3 * i, yb - 3 - 2 * i, x + 3 * i + 1, yb, i < n ? k : mix(bgat(x, yb), c[C_DIM], 90), ZO_DECO);
}

/* How a player is connected (sbc.h SB_CONN_*), a small framed tag that ends at x1: returns the px it takes, 0 for an unknown
 * one. k: the frame's and the text's colour. */
static const char *const k_conn[5] = { "28k", "14k", "WiFi", "MSTR", "EMU" };
static const char *conn_text(uint8_t v) { return v == 9u ? k_conn[0] : v && v < 5u ? k_conn[v] : 0; }
#define CONN_H 8
typedef char conn_fits[OM_VRAM_CONN + 5u * 24u / 2u * CONN_H <= OM_VRAM_LOGO ? 1 : -1];
static void conn_word(uint8_t v, int x, int base, uint16_t k, uint16_t bg)
{   /* one texture a word, however many rows show it: they take no text slot */
    om_ut t;
    int i = v == 9u ? 0 : v;
    if (!s_tok) {
        uint8_t px[24 / 2 * CONN_H];
        int j;
        for (j = 0; j < 5; j++) {
            int w = (sw(k_conn[j]) + 7) & ~7;
            memset(px, 0, sizeof px);
            om_uf_draw_tracked(&om_face_small, k_conn[j], px, w, w, CONN_H, 0, CONN_H, 0);
            om_v1_write_bytes(OM_VRAM_CONN + 96u * (uint32_t)j, px, (uint32_t)(w / 2 * CONN_H));
        }
        s_tok = 1;
    }
    memset(&t, 0, sizeof t);
    t.key = 1; t.tex = OM_VRAM_CONN + 96u * (uint32_t)i;
    t.w = (uint16_t)sw(k_conn[i]); t.w8 = (uint16_t)((t.w + 7) & ~7);
    t.h = t.asc = CONN_H;
    in_ink(t, x, base, ink(k, bg));
}
static int conn_tag(uint8_t v, int x1, int base, uint16_t k, uint16_t bg)
{
    const char *s = conn_text(v);
    int w;
    if (!s) return 0;
    w = sw(s) + 5;
    rect(x1 - w + 1, base - 9, x1, base + 2, mix(bg, k, 110), ZO_DECO);
    rect(x1 - w + 2, base - 8, x1 - 1, base + 1, bg, ZO_DECO);
    conn_word(v, x1 - w + 4, base, k, bg);
    return w;
}

static void room_line(const om_odroom *r, char *t)
{   /* "RUDGER . 5 in room" */
    char *o = t;
    o = cat(o, r->flags & OM_ODR_PRIVATE ? "Private" : r->host);
    o = cat(om_od_num(cat(o, DOT), r->n), " in room");
    if (r->flags & OM_ODR_PLAYING) cat(o, DOT "playing");
}

static void lobby(const om_onui *u, const om_odlobby *l)
{
    char t[40];
    int k, i, j, nf = lobby_free(l), ncl = l->nr + 1 + nf, y, top, ps = u->sel - (l->nr + 1);
    crumb("Online" DOT "Lobby", 0);
    box(12, 48, 178, 170, c[C_BOX], c[C_EDGE]);
    box(191, 48, 308, 170, c[C_BOX], c[C_EDGE]);
    pen(0, c[C_BOX]);
    om_od_num(cat(t, "ROOMS" DOT), l->nr);
    caption(t, 18, 59);
    pen(0, c[C_BOX]);
    om_od_num(cat(t, "IN THE LOBBY" DOT), (uint32_t)nf);
    caption(t, 197, 59);
    top = u->sel <= l->nr ? top_of(u->sel, 4) : 0;
    for (i = top; i <= l->nr && i < top + 4; i++) {
        int sel = u->sel == i;
        uint16_t bg;
        y = 63 + 26 * (i - top);
        bg = sel ? selbar(14, y, 176, y + 24) : c[C_BOX];
        if (!i) {
            letter("+", 18, y + 6, 13, mix(bg, c[C_ACC], 120));
            pen(sel ? c[C_TXT] : c[C_ROW], bg);
            tx(K_M, "New room", 36, y + 16);
            continue;
        }
        thumb(18, y + 4, 30, y + 20, l->r[i - 1].lib);
        bars(164, y + 11, l->r[i - 1].ping);
        pen(sel ? c[C_TXT] : c[C_ROW], bg);
        tx(K_M, l->r[i - 1].game, 36, y + 11);
        *t = 0;
        room_line(&l->r[i - 1], t);
        k = conn_tag(l->r[i - 1].conn, 174, y + 22, sel ? c[C_TXT] : c[C_DIM], bg);           /* the host's */
        pen(sel ? c[C_LIT] : c[C_DIM], bg);
        s_clip = (int16_t)(k ? 174 - k - 3 - 36 : 136);
        tx(K_W, t, 36, y + 22);
    }
    sbar(176, 63, 63 + 26 * 4 - 2, top, l->nr + 1, 4);
    top = ps >= 0 && ps < nf ? top_of(ps, 6) : 0;
    for (i = j = 0; i < l->np; i++) {
        const om_odpeer *p = &l->p[i];
        uint16_t bg;
        if (p->where != OM_ODP_LOBBY) continue;
        if (j < top || j >= top + 6) { j++; continue; }
        y = 63 + 17 * (j - top);
        bg = ps == j ? selbar(193, y, 306, y + 15) : c[C_BOX];
        letter(p->name, 197, y + 3, 10, c[C_ACC]);
        bars(294, y + 12, p->ping);
        k = conn_tag(p->conn, 290, y + 12, ps == j ? c[C_TXT] : c[C_DIM], bg);
        pen(ps == j ? c[C_TXT] : c[C_ROW], bg);
        s_clip = (int16_t)(290 - k - 3 - 212);
        tx(K_M, p->name, 212, y + 12);
        j++;
    }
    sbar(306, 63, 63 + 17 * 6 - 2, top, nf, 6);
    {   /* the classic link (F11) */
        uint16_t lf = u->sel == ncl ? mix(c[C_BOX], c[C_ACC], 150) : c[C_BOX];
        box(12, 175, 308, 194, lf, u->sel == ncl ? c[C_ACC2] : c[C_EDGE]);
        pen(c[C_TXT], lf);
        i = tx(K_M, "Opponent not on Aether?", 20, 188);
        pen(c[C_LIT], lf);
        tx(K_M, "Classic Online", 28 + i, 188);
        pen(c[C_ACC2], lf);
        s_al = 1;
        tx(K_M, "Open folder " ARR, 300, 188);
    }
}

/* --- every list screen: Players, a player's card, Online settings -------------------------------------------------- */
typedef struct { const char *a, *b, *tg, *val; uint16_t tc; uint8_t kind; } om_odrow;
enum { RK_TEXT, RK_AVATAR };
static uint16_t s_lbg;                                  /* a list on a panel: its fill (0: the background) */
static const char *set_val(const om_onui *u, int i)
{
    static const char *const k[OM_ONUI_SET_ROWS] = { 0, 0, 0, 0, ARR, ARR, "" };
    return i == 0 ? (u->at_start == OM_AT_ALWAYS ? "Always" : u->at_start ? "On" : "Off")
         : i == 1 ? u->me : i == 2 ? (u->pop_all ? "Everywhere" : "In Online")
         : i == 3 ? (u->modem == 8 ? "14400" : u->modem == 4 ? "28800" : "Auto") : k[i];
}

static const char *peer_line(const om_odpeer *p, char t[LINE_CAP])
{
    switch (p->where) {
    case OM_ODP_LOBBY: return "In the lobby";
    case OM_ODP_RETURNING: return "Returning...";
    case OM_ODP_RECONNECTING: return "Reconnecting...";
    case OM_ODP_OFFLINE: return "Offline";
    case OM_ODP_ROOM:
        if (p->host) cat(cat(cat(t, "In "), p->host), "'s room");
        else catn(cat(t, "In "), p->what ? p->what : "a room", TITLE_SHOWN);
        return t;
    default:
        catn(cat(t, p->where == OM_ODP_LOADING ? "Loading " : "Playing "), p->what ? p->what : "a game", TITLE_SHOWN);
        return t;
    }
}

static int list_row(const om_onui *u, const om_odlobby *l, int i, om_odrow *r, char t[LINE_CAP])
{   /* row i of the screen showing; 0: none */
    static const char *const k_set[OM_ONUI_SET_ROWS] = { "Go online at start", "Your name", "Invites pop up", "Modem speed",
                                                         "Connection test", "Online terms", "Disconnect" };
    memset(r, 0, sizeof *r);
    switch (u->sc) {
    case OM_SC_PLAYER: {                                /* F2.3, F2.b1, F2.b2 */
        uint8_t k[3], m = om_onui_card_rows(u, k);
        const char *gm;
        if (i >= m) return 0;
        if (k[i] == OM_PR_NEW) { r->a = "Invite to a new room " ARR; return 1; }
        gm = game_of(u, l);
        if (k[i] == OM_PR_ASK) cat(cat(cat(t, "Ask to join "), u->card.name), "'s room");
        else cat(catn(cat(t, "Invite to my room ("), *gm ? gm : "it", TITLE_SHOWN), ")");
        r->a = t;
        return 1;
    }
    case OM_SC_SETTINGS:                                /* F1.b6 */
        if (i >= OM_ONUI_SET_ROWS) return 0;
        r->a = k_set[i]; r->val = set_val(u, i);
        return 1;
    case OM_SC_PLAYERS:
        if (i >= l->np) return 0;
        r->a = l->p[i].name; r->b = peer_line(&l->p[i], t); r->kind = RK_AVATAR;
        r->tg = l->p[i].where == OM_ODP_LOBBY ? "FREE" : l->p[i].where == OM_ODP_PLAYING ? "PLAYING" :
                l->p[i].where == OM_ODP_LOADING ? "LOADING" : l->p[i].where == OM_ODP_OFFLINE ? "OFFLINE" : 0;
        r->tc = l->p[i].where == OM_ODP_LOBBY ? RGB(0xC8F5DB) : l->p[i].where == OM_ODP_OFFLINE ? c[C_DIM] : RGB(0xFFD9A0);
        return 1;
    default:
        return 0;
    }
}

static void list(const om_onui *u, const om_odlobby *l, int y0, int x0, int x1, int vis)
{   /* rows of 22 px with a second line, 16 px without: the bar, an avatar, the words, a tag or a value */
    char t[LINE_CAP];
    om_odrow r;
    int i, n = 0, top = top_of(u->sel, vis), y = y0;
    for (i = top; i < top + vis && list_row(u, l, i, &r, t); i++) {
        int sel = u->sel == i, h = r.b ? 20 : 14, ax = r.kind ? x0 + 21 : x0 + 6;
        uint16_t bg = sel ? selbar(x0, y, x1, y + (r.b ? h + 2 : h)) : s_lbg ? s_lbg : bgat(x0 + 40, y + 8);   /* the second
                                                         * line's descent (to y + 22) under the bar too */
        if (r.kind) letter(r.a, x0 + 5, y + (h - 11) / 2, 11, mix(bg, c[C_ACC], 200));
        pen(sel ? c[C_TXT] : c[C_ROW], bg);
        s_clip = (int16_t)(x1 - ax - 30);
        s_mq = (uint8_t)sel;
        tx(K_M, r.a, ax, y + 11);
        if (r.b) {
            pen(sel ? c[C_LIT] : c[C_DIM], bg);
            s_clip = (int16_t)(x1 - ax - (r.tg ? sw(r.tg) + 13 : 4));   /* ends 2 px before the tag's pill */
            tx(K_M, r.b, ax, y + 21);
        }
        if (r.tg) tag(r.tg, r.tc | 0x8000u, bg, x1 - 4, y + 5);
        if (r.val) { pen(c[C_TXT], bg); s_al = 1; tx(K_S, r.val, x1 - 5, y + 11); }
        y += h + 2;
    }
    if (i == top + vis)                                 /* the window is full: count the rows past it */
        for (n = i; n < 32 && list_row(u, l, n, &r, t); n++) {}
    sbar(x1, y0, y - 2, top, i == top + vis ? n : i, vis);
}


static int s_cx;                                        /* the next chip's x */
static void chiplet(const char *const *kv, int x, int y)
{
    uint16_t f;
    int w = sw(kv[0]) + sw(kv[1]) + 12;
    if (x < 0) x = s_cx;
    f = mix(bgat(x, y + 7), BLACK, 120);
    rect(x, y, x + w, y + 14, f, ZO_PANEL);
    pen(c[C_ACC2], f);
    tx(K_S, kv[0], x + 4, y + 11);
    pen(c[C_TXT], f);
    s_al = 1;
    tx(K_S, kv[1], x + w - 3, y + 11);
    s_cx = x + w + 3;
}

static void cover(void)
{
    uint32_t tex;
    int w, h, tall;
    if (om_art_want_lib && om_art_shows((uint16_t)(om_art_want_lib - 1u)) && !om_art_loading() &&
        om_art_hero(&tex, &w, &h, &tall))
        om_v1_scaled(12, tall ? 48 : 52, 41, tall ? 93 : 81, tex, w, h, 0, 0, 0, ZZ(ZO_DECO));
    else
        tile(12, 48, 43, 79);
}

static void head(const om_onui *u, const om_odlobby *l, const char *const *ch, int n)
{   /* a room's head: the cover, the game, the chips (IN ROOM 2 / 16, SAVE Host's) */
    int i;
    cover();
    pen(c[C_TXT], bgat(60, 54));
    s_clip = 250;
    s_mq = 1;
    tx_face(K_T, OM_FACE_TITLE, game_of(u, l), 50, 61, 0);
    for (i = 0; i < n; i++) chiplet(ch + 2 * i, i ? -1 : 50, 65);
}

/* Every row ends in the same column: its signal bars and ping ("--" before one has come). */
#define PING_W 30                                       /* the column: 3 bars (8 px), a gap, "120" or "--" */
static const char *const k_grp[3] = { "NEXT UP", "WATCHING", "INVITED" };
static int grp_of(const om_member *p) { return p->role == OM_RM_INVITED ? 2 : p->queue ? 0 : 1; }
static int ks(void) { return s_next[K_S] < NS ? K_S : K_M; }
static uint16_t s_dig;                                  /* the digits' ink, 0: dim */
static void digits(int xr, int base, uint16_t ms, uint16_t bg)
{   /* ms right-aligned at xr, from the 0-9 and '-' glyphs (one texture each, rasterised once a screen) */
    char t[6];
    int i, n, x = xr;
    uint32_t lut = ink(s_dig ? s_dig : c[C_DIM], bg);
    if (known(ms)) n = (int)(om_od_num(t, ms) - t);
    else { t[0] = t[1] = '-'; n = 2; }
    for (i = n - 1; i >= 0; i--) {
        om_ut *g = &s_dg[t[i] == '-' ? 10 : t[i] - '0'];
        char s[2] = { t[i], 0 };
        om_ut_text(g, OM_FACE_SMALL, s, 0);
        x -= g->w;
        in_ink(*g, x, base, lut);
    }
}
static void ping_col(int x1, int y0, int y1, uint16_t ms, uint16_t bg)
{   /* bars, then the number, in the row's last PING_W px; bars dim while no ping has come */
    int i, yb = y1 - (y1 - y0 > 11 ? 3 : 1), xb = x1 - PING_W + 2;
    if (known(ms)) bars(xb, yb, ms);
    else for (i = 0; i < 3; i++) rect(xb + 3 * i, yb - 3 - 2 * i, xb + 3 * i + 1, yb, mix(bg, c[C_DIM], 70), ZO_DECO);
    digits(x1 - 2, (y0 + y1) / 2 + 5, ms, bg);
}
static void eye(int x, int y, uint16_t f)
{   /* 7 x 5: its white, then its iris */
    rect(x, y + 1, x + 6, y + 3, mix(f, c[C_LIT], 210), ZO_DECO);
    rect(x + 2, y, x + 4, y + 4, mix(f, BLACK, 150), ZO_TXT);
}
static uint16_t seat_dot(const om_room *r, int m)
{   /* a seat's state: the host gold, ready green, playing amber, left / idle dim, else none (0) */
    int st = r->m[m].st;
    return (uint8_t)m == r->host ? RGB(0xF5C542) : st == OM_ST_READY ? c[C_GRN] :
           st == OM_ST_PLAYING || st == OM_ST_LOADING ? c[C_AMB] :
           st == OM_ST_LEFT || st == OM_ST_IDLE || st >= OM_ST_RETURNING ? c[C_DIM] : 0;
}
/* one seat: the bar when selected, "P1  NAME" (ours in the pale accent; sideways when selected and long), the state
 * dot, the ping column */
static void seat_cell(const om_onui *u, int s, int x0, int y0, int x1, int y1, int sel)
{
    const om_room *r = &u->room;
    int i, m = -1;
    uint16_t bg, dot;
    char p[24];
    int tag = 0, right, two = x1 - x0 < 120;
    for (i = 0; i < r->n; i++)
        if (r->m[i].role == OM_RM_PLAYER && ((r->m[i].seats >> (s - 1)) & 1u)) m = i;
    bg = mix(bgat(x0 + 30, y0 + 4), c[C_ACC2], m < 0 ? 10 : 34);
    if (sel) bg = selbar(x0, y0, x1, y1);
    else rect(x0, y0, x1, y1, bg, ZO_DECO);
    cat(cat(om_od_num(cat(p, "P"), (uint32_t)s), s < 10 ? "  " : " "), m < 0 ? "Open" : r->m[m].name);
    if (m >= 0 && two && conn_text(r->m[m].conn)) {      /* two columns: the text alone, in the way's colour, for the bars */
        tag = sw(conn_text(r->m[m].conn));
        conn_word(r->m[m].conn, x1 + 1 - tag, (y0 + y1) / 2 + 5, sel ? c[C_TXT] : way_ink(r->m[m].ping), bg);
    } else if (m >= 0) tag = conn_tag(r->m[m].conn, x1 - PING_W - 8, (y0 + y1) / 2 + 5, sel ? c[C_TXT] : c[C_DIM], bg);
    right = two && tag ? x1 - 1 - tag : x1 - PING_W - 2;
    i = two && tag ? right - 3 - (x0 + 3) : right - 6 - x0 - 4 - (tag ? tag + 3 : 0);  /* the name stops short of the dot, or of the tag */
    pen(m < 0 ? c[C_DIM] : !strcmp(r->m[m].name, u->me) && !sel ? c[C_PALE] : c[C_TXT], bg);
    s_clip = (int16_t)i;
    s_mq = (uint8_t)sel;
    tx(K_M, p, x0 + (two ? 3 : 4), (y0 + y1) / 2 + 5);
    if (m < 0) return;
    if ((dot = seat_dot(r, m)) != 0) rect(right - 3, (y0 + y1) / 2 - 2, right, (y0 + y1) / 2 + 1, dot,
                                          ZO_TXT);
    s_dig = sel ? c[C_TXT] : 0;                         /* dim is lost on the bar */
    if (!two || !tag) ping_col(x1, y0, y1, r->m[m].ping, bg);
    s_dig = 0;
}
/* a member's row: "1   MAYU" in the line (its fill in the accent, the first brighter), an eye and the name watching */
static void member_row(const om_room *r, int m, int k, int x, int y, int w, int sel)
{
    const om_member *p = &r->m[m];
    int g = grp_of(p), e = g == 1 ? 11 : 0;
    uint16_t f = c[C_BOX];
    char t[20];
    if (sel) f = selbar(x, y, x + w, y + 9);
    else if (!g) rect(x, y, x + w, y + 9, (f = mix(f, c[C_ACC], k ? 46 : 96)), ZO_DECO);
    if (e) eye(x + 3, y + 2, f);
    cat(g ? t : cat(om_od_num(t, (uint32_t)k + 1u), "   "), p->name);
    pen(sel || !g ? c[C_TXT] : c[C_LIT], f);
    s_clip = (int16_t)(w - 4 - e - PING_W - 1);
    s_mq = (uint8_t)sel;
    tx(sel ? K_M : ks(), t, x + 4 + e, y + 9);
    ping_col(x + w, y, y + 9, p->ping, f);
}
/* Returns the window's height; the window is masked above and below afterwards (lists_mask). */
#define SCROLL_F 5u
static int s_win[3][2], s_nwin;                         /* the windows drawn this frame (y0, y1), for their masks */
static int group_list(const om_room *r, int g, int n, int k0, int y, int rows, int sel)
{
    int k, j, first = 0, in = -1, off = 0, m, cyc, loop;
    y += 12;
    for (k = 0; k < n; k++)
        if (om_onui_room_nth(r, (uint8_t)(k0 + k)) == sel) in = k;
    loop = n > rows && in < 0 && s_fps;                 /* Animations Off (s_fps 0): the first rows, still */
    if (loop) {                                         /* a loop of n rows and a blank one, 11 px each */
        cyc = (n + 1) * 11;
        off = (int)((s_frame / SCROLL_F) % (uint32_t)cyc);
        first = off / 11;
        off %= 11;
    } else if (in >= rows) first = in - rows + 1;
    for (j = 0; j <= rows; j++) {                       /* one row more: the one coming in */
        int i = first + j;
        if (loop) i %= n + 1;
        if (i >= n || (j == rows && !off) || y + 11 * j - off + 9 > 194) continue;   /* none below the panel: the
                                                         * last list's next row comes in whole */
        m = om_onui_room_nth(r, (uint8_t)(k0 + i));
        member_row(r, m, g ? i : k0 + i, 204, y + 11 * j - off, 100, m == sel);
    }
    if (s_nwin < 3) {                                   /* a scrolling window keeps 2 px clear under its caption */
        s_win[s_nwin][0] = y + (loop ? 2 : 0);
        s_win[s_nwin++][1] = y + 11 * rows - 2;
    }
    return 12 + 11 * rows;
}
static void lists_mask(int top, int bottom)
{   /* the panel's fill over what scrolled out of each window (in front of the rows: drawn after them) */
    int i, y = top;
    for (i = 0; i < s_nwin; i++) {
        if (s_win[i][0] - 1 >= y) rect(201, y, 307, s_win[i][0] - 1, c[C_BOX], ZO_TXT);
        y = s_win[i][1] + 1;
    }
    if (y <= bottom) rect(201, y, 307, bottom, c[C_BOX], ZO_TXT);
}
/* the room's settings, the host's to change (onui.h OM_RROW_*), everyone's to read: option rows in the head's right
 * column, the caption left and the value right as Aether's other option rows */
static void setting(const om_onui *u, uint8_t row, const char *k, const char *v, int y)
{
    uint16_t f;
    int on = u->is_host && u->sel == row;
    if (on) f = selbar(200, y, 308, y + 10);
    else rect(200, y, 308, y + 10, (f = mix(bgat(254, y + 7), BLACK, 120)), ZO_PANEL);
    pen(on ? c[C_TXT] : c[C_ACC2], f);
    tx(K_S, k, 204, y + 8);
    pen(c[C_TXT], f);
    s_al = 1;
    tx(K_S, v, 304, y + 8);
}

/* the waiting area's button, on top of its panel as a seat is in its own: where A takes us (onui.c om_onui_wait_label) */
#define WAIT_Y1 114
static void wait_btn(const om_onui *u)
{
    const char *w = om_onui_wait_label(u);
    uint16_t f;
    if (!w) return;
    if (u->sel == OM_RROW_WAIT) f = selbar(204, 102, 304, WAIT_Y1 - 1);
    else rect(204, 102, 304, WAIT_Y1 - 1, (f = mix(c[C_BOX], c[C_ACC2], 34)), ZO_DECO);
    pen(c[C_TXT], f);
    s_al = 2;
    tx(K_W, w, 254, WAIT_Y1 - 3);
}

/* our own place as a chiplet under the room's chips: YOU 2nd in line / YOU next up / YOU watching / YOU P3 */
static void me_chip(const om_onui *u)
{
    const om_room *r = &u->room;
    int i = om_room_find(r, u->me), k;
    char v[16];
    const char *kv[2] = { "YOU", v };
    if (i < 0) return;
    if (r->m[i].role == OM_RM_PLAYER) om_od_num(cat(v, "P"), (uint32_t)om_member_seat(&r->m[i]));
    else if (r->m[i].role != OM_RM_WATCHER) return;
    else if (!r->m[i].queue) cat(v, "Watching");
    else if ((k = om_onui_room_place(r, i) + 1) == 1) cat(v, "Next up");
    else cat(om_od_num(v, (uint32_t)k), k == 2 ? "nd in line" : k == 3 ? "rd in line" : "th in line");
    chiplet(kv, 50, 81);
}

#define PICK_SEAT "Pick a seat for "
static void room(const om_onui *u, const om_odlobby *l)
{
    const om_room *r = &u->room;
    const char *ch[4] = { "IN ROOM", 0, "SAVE", "Host's" };
    char t[32], in[8], ping[10];
    _Static_assert(sizeof t >= sizeof PICK_SEAT + OM_NAME_MAX, "the longest name does not fit its line");
    int seats = r->g.seats > OM_SEATS_MAX ? OM_SEATS_MAX : r->g.seats, n[3] = { 0, 0, 0 }, y, g, k0, i;
    int cols = seats > 5 ? 2 : 1, rows = (seats + cols - 1) / cols, pitch = 79 / (rows ? rows : 1), cw, s, wr[3];
    uint8_t xs;
    int xm = om_onui_room_at(u, u->sel, &xs), sel = xs == 0xFFu ? xm : -1;
    om_od_num(cat(om_od_num(in, om_room_in_room(r)), " / "), OM_ROOM_SLOTS);   /* the helper's cap (ROOM_MEMBERS 16) */
    ch[1] = in;
    cat(cat(t, om_room_host(r)), "'s room");
    crumb("Online " ARR " ", t);
    head(u, l, ch, om_room_in_room(r) > 1 ? 2 : 1);       /* SAVE: with others in */
    setting(u, OM_RROW_PRIV, "ROOM", r->priv ? "Private" : "Public", 65);
    setting(u, OM_RROW_DELAY, "DELAY", om_onui_dmode_name(r->dmode), 76);
    if (r->ping_max) cat(om_od_num(ping, r->ping_max), " ms");
    setting(u, OM_RROW_PING, "PING LIMIT", r->ping_max ? ping : "Off", 87);
    if (u->mv) {                                            /* the host's "Move to a seat": which seat */
        pen(c[C_AMB], bgat(80, 88));
        s_clip = 146;
        catn(cat(t, PICK_SEAT), r->m[u->mv - 1].name, OM_NAME_MAX);
        tx(K_W, t, 50, 93);
    } else if (u->news_n && u->news) {                      /* the room's news (onglue.c our_room), for a few seconds */
        pen(c[C_AMB], bgat(80, 88));
        s_clip = 146;                                       /* clear of the settings column */
        s_mq = 1;
        tx(K_W, u->news, 50, 93);
    } else
        me_chip(u);
    for (i = 0; i < r->n; i++)
        if (r->m[i].role != OM_RM_PLAYER) n[grp_of(&r->m[i])]++;
    if (pitch > 16) pitch = 16;
    box(12, 99, 196, 196, c[C_BOX], c[C_EDGE]);
    box(200, 99, 308, 196, c[C_BOX], c[C_EDGE]);
    cw = (193 - 16 + 3) / cols;                             /* the seats: 1 column up to 5, else 2 */
    for (s = 1; s <= seats; s++) {
        int cx = 16 + (s - 1) % cols * cw, cy = 114 + (s - 1) / cols * pitch;
        seat_cell(u, s, cx, cy, cx + cw - 4, cy + pitch - 2, xs == s - 1);
    }
    wait_btn(u);
    wr[0] = n[2] ? 1 : 2; wr[1] = n[2] ? 1 : 2; wr[2] = 1;  /* rows a window: 2 + 2, or 1 + 1 + 1 with the invited */
    if (!n[0]) { wr[1] += wr[0]; wr[0] = 0; }               /* an empty group gives its rows to the next */
    if (!n[1]) { wr[2 - !n[2]] += wr[1]; wr[1] = 0; }
    s_nwin = 0;
    for (g = 0, k0 = 0, y = WAIT_Y1 + 3; g < 3; k0 += n[g++])
        if (n[g]) y += group_list(r, g, n[g], k0, y, wr[g], sel) + 3;
    lists_mask(WAIT_Y1 + 2, 194);                           /* then the captions, in front of the masks */
    pen(0, c[C_BOX]);
    om_od_num(cat(om_od_num(cat(t, "PLAYERS "), om_room_players(r)), " / "), (uint32_t)seats);
    caption(t, 18, 110);
    for (g = 0, y = WAIT_Y1 + 3; g < 3; g++)
        if (n[g]) {
            om_od_num(cat(cat(t, k_grp[g]), " "), (uint32_t)n[g]);
            pen(0, c[C_BOX]);
            caption(t, 204, y + 9);
            y += 15 + 11 * wr[g];
        }
    if (!n[0] && !n[1] && !n[2]) { pen(c[C_DIM], c[C_BOX]); tx(K_W, "No one waiting", 206, WAIT_Y1 + 13); }
}

/* --- dialogs and the help bubble ------------------------------------------------------------------------------- */
static void bubble(const om_onui *u)
{   /* G.1 / G.2: the highlighted item's term, its line in up to three lines broken at spaces */
    const char *s = om_term_line(u->dl_title);         /* TERMS.TXT's, read on a quiet frame (onnet.c terms_tick) */
    char ln[128], r[2][128];               /* om_title_wrap leaves a string longer than its buffer unwrapped */
    int base = 138, i = 0;
    s_zl = 6;                                           /* in front of the cells' words */
    box(157, 112, 297, 162, c[C_OV], c[C_ACC2]);
    pen(c[C_TXT], c[C_OV]);
    tx(K_M, u->dl_title, 164, 125);
    pen(c[C_PALE], c[C_OV]);
    while (*s && base < 170) {
        int n = om_title_wrap(&om_face_small, s, 126, ln, sizeof ln, r[i], sizeof r[i]);
        tx(K_W, ln, 164, base);
        base += 12;
        if (n < 2) break;
        s = r[i];
        i ^= 1;
    }
}

static void dialog(const om_onui *u, const om_odlobby *l)
{
    const char *ti = u->dl_title, *ln = u->dl_line, *b[2] = { "OK", 0 };
    char t[48], t2[LINE_CAP], t3[128];
    uint16_t f = c[C_OV], edge = mix(f, c[C_ACC2], 140), lc = c[C_PALE];
    int i, x, y = 67;
    switch (u->dl) {
    case OM_DL_GO_ONLINE: b[0] = "Go online"; b[1] = "Not now"; break;
    case OM_DL_DISCONNECT: b[0] = "Disconnect"; b[1] = "Cancel"; break;
    case OM_DL_DISCONNECT_TO_PLAY: b[0] = "Disconnect and play"; b[1] = "Cancel"; break;
    case OM_DL_INVITE:                                  /* F6.2, F6.b1 */
        cat(cat(t, u->inv), " invites you");
        ti = t;
        ln = 0;
        for (i = 0; i < l->nr; i++)
            if (!strcmp(l->r[i].host, u->inv)) { cat(om_od_num(cat(catn(t2, l->r[i].game, TITLE_SHOWN), DOT), l->r[i].n), " in room"); ln = t2; }
        if (u->sess.in_room) {
            cat(cat(cat(t2, "You'll leave "), om_room_host(&u->room)), "'s room.");
            ln = t2; lc = edge = c[C_AMB];
        }
        b[0] = "Accept"; b[1] = "Decline";
        break;
    case OM_DL_HOST_LEAVE:                              /* Host online from a room */
    case OM_DL_LEAVE_ROOM:                              /* F3.b3, F5.b5 */
        b[0] = "Leave"; b[1] = "Stay";
        if (u->is_host) {
            ti = "Leave your room?";
            ln = 0;
            for (i = 0; i < u->room.n && !ln; i++)
                if ((uint8_t)i != u->room.host && u->room.m[i].role == OM_RM_PLAYER) {
                    cat(cat(t2, u->room.m[i].name), " becomes host.");
                    ln = t2;
                }
        }
        break;
    case OM_DL_NAME_TAKEN: cat(cat(t, u->me[0] ? u->me : u->edit), " is taken"); ti = t; b[0] = "Pick another"; break;
#if OM_ON_COUNTDOWN
    case OM_DL_COUNT: {
        const om_room *r = &u->room;
        int k = om_room_find(r, u->me), s, ln2 = 0;
        s_zl = 6;
        box(50, 57, 270, 57 + 82, f, edge);
        pen(c[C_TXT], f);
        s_clip = 200;
        tx_face(K_T, OM_FACE_TITLE, *game_of(u, l) ? game_of(u, l) : "The game", 60, y + 13, 0);
        om_od_num(cat(t2, "Starting in "), u->count);
        pen(c[C_ACC2], f);
        tx(K_W, t2, 60, y + 29);
        *t = *t2 = 0;
        for (s = 1; s <= OM_SEATS_MAX; s++)             /* seat order */
            for (i = 0; i < r->n; i++)
                if (r->m[i].role == OM_RM_PLAYER && om_member_seat(&r->m[i]) == s) {
                    char p[24], *d;
                    cat(cat(om_od_num(cat(p, "P"), (uint32_t)s), " "), r->m[i].name);
                    if (!ln2 && *t && sw(t) + sw(DOT) + sw(p) > 196) ln2 = 1;
                    d = ln2 ? t2 : t;
                    if ((*d && sw(d) + sw(DOT) + sw(p) > 196) || strlen(d) + strlen(p) + 5 > 48) continue;
                    if (*d) strcat(d, DOT);
                    strcat(d, p);
                }
        pen(lc, f);
        tx(K_W, t, 60, y + 44);
        tx(K_W, t2, 60, y + 56);
        if (k >= 0 && r->m[k].role != OM_RM_PLAYER) { pen(c[C_LIT], f); tx(K_W, "You're watching", 60, y + 68); }
        return;
    }
#endif
    case OM_DL_RECONNECT_FAILED: ti = "Couldn't reconnect"; b[0] = "Try again"; b[1] = "Stay offline"; break;
    case OM_DL_REJOIN:                                  /* a redial, the helper held our room */
        cat(cat(cat(t, "Rejoin "), om_room_host(&u->room)), "'s room?");
        ti = t; b[0] = "Rejoin"; b[1] = "Leave it";
        break;
    case OM_DL_REMOVE:                                  /* the host picked a game one player lacks. The name first:
                                                         * what the wrap and the box cut is the title, never it */
        catn(cat(cat(t2, u->rm), OM_ONUI_LACKS), l->pick && *l->pick ? l->pick : OM_ONUI_LACKS_IT, TITLE_SHOWN);
        cat(cat(cat(t, OM_ONUI_REMOVE_1), u->rm), OM_ONUI_REMOVE_2);
        ti = t2; ln = t; b[0] = "Remove"; b[1] = "Cancel";
        break;
    case OM_DL_CONNTEST:
        if (u->sess.st != OM_SS_ONLINE || !l->bps) { ln = "Go online first."; break; }
        cat(cat(cat(om_od_num(cat(cat(om_od_num(t2, l->bps), " bps"), DOT "answers in "), l->rtt ? (uint32_t)l->rtt * 17u : 17u),
                " ms"), l->rtt ? "" : " or less"), l->waits ? " (W)" : "");
        ln = t2;
        break;
    case OM_DL_JOINQ: {
        static const char *const k_q[3] = { "Play", "Watch", "Cancel" };
        const om_odroom *rm = u->sel >= 1 && u->sel <= l->nr ? &l->r[u->sel - 1] : 0;
        const char *sub[3] = { 0, "No seat: you see the game", 0 };
        int yy = 72;
        if (!rm) break;
        if (rm->flags & OM_ODR_PLAYING) sub[0] = "A game is on: you watch, then play";
        else if (!rm->seats) sub[0] = OM_ONUI_PLAY_ANY;   /* the game's seats not known (onnet.c lobby_of) */
        else if (rm->taken < rm->seats) {
            cat(om_od_num(cat(t2, "Takes an open seat" DOT), (uint32_t)(rm->seats - rm->taken)), " free");
            sub[0] = t2;
        } else sub[0] = "Joins the wait line for the next game";
        s_zl = 6;
        box(64, 50, 256, 160, f, edge);
        pen(c[C_TXT], f);
        s_clip = 176;
        tx_face(K_T, OM_FACE_TITLE, rm->game, 74, 64, 0);
        cat(cat(t, rm->flags & OM_ODR_PRIVATE ? "Private" : rm->host), "'s room");
        pen(lc, f);
        tx(K_W, t, 74, yy + 3);
        yy += 10;
        for (i = 0; i < 3; i++) {
            int h = sub[i] ? 24 : 15, on = i == u->dl_sel;
            uint16_t bf = on ? selbar(70, yy, 250, yy + h - 2) : f;
            pen(on ? c[C_TXT] : c[C_ROW], bf);
            tx(K_M, k_q[i], 78, yy + 11);
            if (sub[i]) { pen(on ? c[C_LIT] : c[C_DIM], bf); s_clip = 168; tx(K_W, sub[i], 78, yy + 21); }
            yy += h + 2;
        }
        return;
    }
    case OM_DL_ROOM_ACT: {                              /* a room place's actions: a list, Up / Down, A takes one */
        s_zl = 6;
        box(90, 57, 230, 57 + 33 + 16 * u->n_acts, f, edge);
        pen(c[C_TXT], f);
        s_clip = 130;
        tx_face(K_T, OM_FACE_TITLE, ti, 100, y + 13, 0);
        for (i = 0; i < u->n_acts; i++) {
            int yy = y + 20 + 16 * i;
            uint16_t bf = i == u->dl_sel ? selbar(96, yy, 224, yy + 13) : f;
            pen(i == u->dl_sel ? c[C_TXT] : c[C_LIT], bf);
            tx(K_M, om_onui_ra_name(u->acts[i]), 102, yy + 11);
        }
        return;
    }
    default: break;
    }
    s_zl = 6;
    {
        char t4[128];
        int two = om_uf_width(&om_face_title, ti) > 200;
        if (two) om_title_wrap(&om_face_small, ti, 200, t3, sizeof t3, t4, sizeof t4);   /* whole on line 1 if it fits */
        box(50, 57, 270, 57 + 54 + (ln && *ln ? 15 : 0) + (two ? 10 : 0), f, edge);
        pen(c[C_TXT], f);
        if (!two) tx_face(K_T, OM_FACE_TITLE, ti, 60, y + 13, 0);
        else {
            tx(K_W, t3, 60, y + 11);
            s_clip = 200;
            tx(K_W, t4, 60, y + 23);
            y += 10;
        }
    }
    y += 18;
    if (ln && *ln) { pen(lc, f); s_clip = 200; tx(K_W, ln, 60, y + 11); y += 15; }
    for (i = 0, x = 60; i < 2 && b[i]; i++) {           /* the highlighted one filled (A takes it), the other edged */
        int w = sw(b[i]) + 16, on = i == (b[1] ? u->dl_sel : 0);
        uint16_t bf = on ? c[C_ACC] : f;
        pill(x, y + 2, x + w, y + 16, on ? bf : mix(f, c[C_ACC2], 90), ZO_BAR);
        if (!on) pill(x + 1, y + 3, x + w - 1, y + 15, f, ZO_DECO);
        pen(on ? c[C_TXT] : c[C_LIT], bf);
        tx(K_M, b[i], x + 8, y + 13);
        x += w + 5;
    }
}

/* --- rows and the frame ---------------------------------------------------------------------------------------- */
uint8_t om_ondraw_rows(const om_onui *u, const om_odlobby *l)
{
    om_odrow r;
    char t[LINE_CAP];
    uint8_t n = 0;
    if (u->sc == OM_SC_LOBBY) return (uint8_t)(l->nr + 2u + lobby_free(l));
    if (u->sc == OM_SC_TERMS) return om_term_count();
    if (u->sc == OM_SC_ROOM) return om_onui_room_rows(u);
    while (n < 32 && list_row(u, l, n, &r, t)) n++;
    return n;
}

void om_ondraw_hl(om_onui *u, const om_odlobby *l)
{
    om_onhl *h = &u->hl;
    const om_odpeer *p = 0;
    int i = u->sel;
    memset(h, 0, sizeof *h);
    if (u->sc == OM_SC_LOBBY) {
        if (!i) h->kind = OM_HL_CREATE;
        else if (i <= l->nr) {
            h->kind = OM_HL_ROOM; h->id = l->r[i - 1].handle; h->flags = l->r[i - 1].flags;
            strcpy(h->name, l->r[i - 1].host);
        } else if (!(p = lobby_peer(l, i - l->nr - 1))) h->kind = OM_HL_CLASSIC;
    } else if (u->sc == OM_SC_PLAYERS && i < l->np)
        p = &l->p[i];
    if (p) { h->kind = OM_HL_PEER; h->id = p->idx; h->flags = p->where; strcpy(h->name, p->name); }
}

/* --- the player's card (F2.3), Online settings (F1.b6), Online terms (G.4) ----------------------------------------- */
static const om_odpeer *peer_named(const om_odlobby *l, const char *n)
{
    uint8_t i;
    for (i = 0; i < l->np; i++)
        if (!strcmp(l->p[i].name, n)) return &l->p[i];
    return 0;
}

static void card(const om_onui *u, const om_odlobby *l)
{
    const om_odpeer *p = peer_named(l, u->card.name);
    uint8_t r[3], n = om_onui_card_rows(u, r);
    int y1 = 99 + 17 * n;                               /* no "games you both have" stand-ins (no data: art audit) */
    char t[LINE_CAP];
    crumb("Online " ARR " Players", 0);
    box(40, 48, 280, y1, c[C_BOX], c[C_ACC2]);         /* below the heading's line (its descent ends at 47) */
    letter(u->card.name, 50, 58, 21, c[C_ACC]);
    pen(c[C_TXT], c[C_BOX]);
    tx_face(K_T, OM_FACE_TITLE, u->card.name, 77, 69, 0);
    pen(c[C_DIM], c[C_BOX]);
    if (p) tx(K_W, peer_line(p, t), 77, 80);
    if (p) { bars(262, 68, p->ping); (void)conn_tag(p->conn, 258, 68, c[C_DIM], c[C_BOX]); }
    s_lbg = c[C_BOX];
    list(u, l, 98, 50, 270, 3);
    s_lbg = 0;
}

static void settings(const om_onui *u, const om_odlobby *l)
{
    crumb("Settings", 0);
    box(24, 48, 296, 193, c[C_BOX], c[C_ACC2]);         /* below the heading's line (its descent ends at 47) */
    pen(c[C_TXT], c[C_BOX]);
    tx_face(K_T, OM_FACE_TITLE, "Online", 33, 68, 0);
    s_lbg = c[C_BOX];
    list(u, l, 75, 33, 287, OM_ONUI_SET_ROWS);
    s_lbg = 0;
}

static void terms(const om_onui *u)
{   /* four terms at a time (the text pool's wide slots), the highlighted one barred; Up / Down scroll */
    int i, top = top_of(u->sel, 4), y;
    crumb("Settings " ARR " Online " ARR " Online terms", 0);
    box(13, 48, 307, 196, c[C_BOX], c[C_ACC2]);         /* below the heading's line (its descent ends at 47) */
    for (i = top; i < top + 4 && i < om_term_count(); i++) {
        const om_term *k = om_term_at((uint8_t)i);
        uint16_t bg = c[C_BOX];
        y = 52 + 36 * (i - top);
        if (i == u->sel) bg = selbar(15, y, 305, y + 34);
        pen(c[C_ACC2], bg);
        tx(K_M, k->term, 22, y + 13);
        pen(c[C_PALE], bg);
        s_clip = 280;
        s_mq = i == u->sel;                             /* the highlighted term's line scrolls when cut */
        tx(K_W, k->line, 22, y + 28);
    }
    sbar(305, 52, 52 + 36 * 4 - 3, top, om_term_count(), 4);
}

void om_ondraw(const om_onui *u, const om_odlobby *l, const om_style *s, uint16_t vis, uint32_t frame)
{
    if (!s_alloc) {
        int k, i, e = 0, hs = om_uf_height(&om_face_small);
        uint32_t pool = POOL0, end = POOL1;
        om_ut_pool_swap(&pool, &end);                  /* om_ut_alloc hands out the saver range until swapped back */
        for (k = 0; k < K_N; k++) {
            int o = k_order[k];
            for (i = 0; i < k_n[o]; i++) e |= om_ut_alloc(&k_cls[o][i], k_cap8[o] * 8, o ? hs : om_uf_height(&om_face_title));
        }
        if (s_w[3].lut < OM_VRAM_SAVER + 0x85E0u) e = 1;   /* W 3.. past V_END (interstitial.c 0x32A00) */
        for (i = 0; i < 7; i++) e |= om_ut_alloc(&s_bdg[i], 24, 11);
        for (i = 0; i < 11; i++) e |= om_ut_alloc(&s_dg[i], 8, hs);
        om_ut_pool_swap(&pool, &end);
        for (i = 0; i < NI; i++) s_ink[i].lut = pool + 32u * (uint32_t)i;
        s_alloc = e ? 2 : 1;
    }
    if (s_alloc != 1) return;
    S = s;
    s_vis = vis;
    if (frame != s_last + 1u || (u->sc == OM_SC_CONNECT) != s_con) {   /* a gap: the saver range may hold another
                                                         * owner's pixels; the connect screen's logo is there too */
        s_con = u->sc == OM_SC_CONNECT;
        int k, i;
        for (k = 0; k < K_N; k++)
            for (i = 0; i < k_n[k]; i++) { k_cls[k][i].key = 0; k_cls[k][i].lut_ok = 0; }
        for (i = 0; i < 7; i++) { s_bico[i] = 0; s_bdg[i].lut_ok = 0; }
        for (i = 0; i < 11; i++) { s_dg[i].key = 0; s_dg[i].lut_ok = 0; }
        for (i = 0; i < NI; i++) s_ink[i].lut_ok = 0;
        s_tok = 0;
        s_gok = 0;                                     /* the name glyphs and their LUT again */
        bands();
    }
    s_last = frame;
    s_frame = frame;
    if (((uint32_t)u->sc << 8 | u->sel) != s_mq_key) { s_mq_key = (uint32_t)u->sc << 8 | u->sel; s_mq_t0 = frame; }
    memset(s_next, 0, sizeof s_next);
    s_nink = 0;
    s_zl = 0;
    c[C_TXT] = s->txt; c[C_ROW] = s->row; c[C_DIM] = s->dim; c[C_ACC] = s->acc; c[C_ACC2] = s->acc2;
    c[C_GRN] = RGB(0x45D483); c[C_AMB] = RGB(0xF5B942);
    c[C_RED] = RGB(0xFF7A6B); c[C_LIT] = RGB(0xC9D3EA);
    c[C_PALE] = RGB(0xD5E2FF); c[C_BOX] = s->list_eff; c[C_EDGE] = mix(s->list_eff, s->acc2, 80);
    c[C_OV] = s->ov_eff;
    om_ut_budget_us(40000);                             /* a new screen's words at once (a frame or two late) */
    if ((u->sc == OM_SC_LIBRARY || (u->sc == OM_SC_CHANGE_GAME && l->room_ok)) &&
        u->dl == OM_DL_NONE) { chip(u, l); return; }   /* online in the library (folders.c,
                                                         * OM_ON_F_CHIP): only the status chip over its header */
    /* submitted first what must not be dropped when the command list fills (Z orders them, not submission): the body,
     * the bar, a dialog or the bubble; then the screen */
    if (u->sc != OM_SC_LIBRARY) om_v1_quad(0, 34, 319, 202, s_base, OM_VRAM_GOUR + 8u * OM_G_ON0, 0, ZO_BODY);
    if (s_con) s_next[K_W] = 3;                         /* the connect screen: only the wide slots past the scene's */
    hintbar(u);                                         /* logo and lines (pool order T M S W badges, see alloc) */
    if (u->dl == OM_DL_HELP) bubble(u);
    else if (u->dl != OM_DL_NONE) dialog(u, l);
    s_zl = 0;
    if (u->sc != OM_SC_LIBRARY) chip(u, l);
    if (u->dl && u->dl != OM_DL_HELP && u->dl != OM_DL_CANT_JOIN && u->sc > OM_SC_NAME) return;
    switch (u->sc) {
    case OM_SC_CONNECT: dialing(u); break;
    case OM_SC_NAME: naming(u); break;
    case OM_SC_LOBBY: lobby(u, l); break;
    case OM_SC_PLAYERS: {
        char k[16];
        om_od_num(cat(k, DOT), l->online);
        crumb(u->sess.in_room ? "Online " ARR " Invite" : "Online " ARR " Players", u->sess.in_room ? 0 : k);
        list(u, l, 48, 10, 196, 7);
        break;
    }
    case OM_SC_ROOM: case OM_SC_CHANGE_GAME: room(u, l); break;   /* CHANGE_GAME: until the library's list is read */
    case OM_SC_PLAYER: card(u, l); break;
    case OM_SC_SETTINGS: settings(u, l); break;
    case OM_SC_TERMS: terms(u); break;
    default: break;
    }
}
