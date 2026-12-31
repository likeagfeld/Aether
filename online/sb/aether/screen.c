/* screen.c - the panel's screen on VDP1: no SGL and no interrupts. Aether's variant.
 * Copyright (c) 2026 Farkus, BSD-3-Clause, docs/licences.md (Aether's notice).
 *
 * Two looks. The status card (the panel's busy and message screens, and panel_start_only's wait line): the menu's Saturn gradient
 * one colour per line on the VDP2 back screen, the Aether mark with AETHER over ONLINE, and a card with the game, the
 * step and a three-dot pulse, in the menu's anti-aliased Noto type (aether_mark.c, mkmark.py): every glyph a 4 bpp
 * VDP1 sprite through a lookup table that runs from the colour under it to the ink. Every line is measured and fitted
 * to the card (shortened with an ellipsis, a message wrapped), centred, inside the TV's safe area. The lists (the
 * lobby) keep R11's 8x8 window, moved inside the safe area; our room is drawn in the menu's type (end_room).
 *
 * Fades and the pulse need a call every field: main.c calls screen_vblank() from its frame clock once screen_live()
 * said so; without it the card is drawn at full brightness and stands still. screen_off() leaves both frame buffers
 * empty (blank_list): a game whose loader shows the sprite layer before drawing (Three Dirty Dwarves) no longer shows
 * the last panel over its load. */

#include <string.h>

#include <saturn_base/fonts.h>
#include <saturn_vdp1.h>
#include <saturn_vdp1/hw.h>
#include <saturn_vdp1/regs.h>
#include <saturn_vdp1/text.h>

#include "aether_icons.h"
#include "aether_mark.h"
#include "cover.h"
#include "screen.h"
#include "verline.h"

#ifndef SCREEN_HOST                                 /* aether/tests/shot.c renders this file on the host */
#define R16(a)        (*(volatile uint16_t*)(a))
#define VDP1_VRAM     0x25C00000u
#define VDP1_EDSR     R16(0x25D00010u)
#define VDP2_VRAM     0x25E00000u
#define VDP2_CRAM     0x25F00000u
#define VDP2_REG(off) R16(0x25F80000u + (off))
#define VDP1_PAL()    saturn_vdp1_register_regs_pal()
#endif
#define VDP1_TVMR     R16(0x25D00000u)
#define VDP1_FBCR     R16(0x25D00002u)
#define VDP1_PTMR     R16(0x25D00004u)
#define VDP1_EWDR     R16(0x25D00006u)
#define VDP1_EWLR     R16(0x25D00008u)
#define VDP1_EWRR     R16(0x25D0000Au)

/* The menu's Saturn theme (Aether's menu/src/theme.c): text, highlight, accent, panel (55 % over the gradient), dim text. */
#define C_TXT   0xE8EEF8u
#define C_HI    0x78C8FFu
#define C_ACC   0x409CFFu
#define C_PANEL 0x080C1Au
#define C_DIM   0x8C98AFu
#define C_LIT   0xC9D3EAu
/* A ping is the whole way between two Saturns, their own lines too: two modems on a good line make some 230 ms. */
#define WAY_GOOD 150
#define WAY_FAIR 250
#define C_GRN   0x45D483u                           /* the room's state dots and ping bars (Aether's onpaint.c) */
#define C_AMB   0xF5B942u
#define C_RED   0xFF7A6Bu
#define C_GOLD  0xF5C542u
#define PANEL_ALPHA 140u                                /* /256: the theme's 55 % */

/* VDP2 VRAM: the back screen's line colours (ST-058-R2 7.x, BKCLMD per line), above everything ui.c uses. */
#define BACK_TAB  0x7FC00u
/* VDP1 VRAM: lookup tables for the card (the library's own, 0x10000, serve the list screens) */
#define LUT_BASE  0x7E000u
#define LUT_MAX   128u
#ifndef SB_TWO_LISTS                                /* lists.h: set by the build */
#define LUT_AT    LUT_BASE
#define CMD_MAX   1400u
#define DOT_BG    s_dot_bg
#define DOT_Y     s_dot_y
#endif
/* the palette-coded pulse dots: VDP1 writes these codes, VDP2 colours them from CRAM (SPCTL 0x20: type 0, MSB 0 =
 * palette, ST-058-R2 9.1), so the pulse is three CRAM writes a field and never touches the command list */
#define DOT_CODE  0x0010u
#define FADE_IN   10u                               /* fields: short, so a stall right after (no frame clock) stays lit */
#define FADE_HOLD 6u                                /* fields "Starting..." stands lit before it fades */
#define FADE_OUT  12u

#define SAFE_X0 16
#define SAFE_X1 304
#define CARD_W  256
#define CARD_X  ((320 - CARD_W) / 2)
#define CARD_PAD 14
#define CREDIT  "FARKUS & RUDGER"


static struct { int x, y, w, h; } s_box;
static struct { int16_t x, y; uint16_t colour; char s[40]; } s_text[12];
static int s_ntext;
static panel_row_t s_rows[PANEL_LIST_ROWS];
static int s_nrows, s_list_x, s_list_y, s_cursor;
static panel_card_t s_card;
static char s_card_buf[4][104];
static int s_has_card;
#ifdef SB_P2LINK
static int s_bar = -1;                              /* the card's bar, in percent; -1: none */
#endif
static char s_room_game[40], s_room_line[PANEL_ROW_W + 1];
static int s_is_room;
static panel_lroom_t s_lr;
static panel_lname_t s_ln;
static int s_lroom, s_lname;
static const char* s_note;                          /* the page's extra line (panel_pad_line); NULL: none */
static panel_llobby_t s_ll;
static int s_llobby;

/* The iapetus font8x8 glyph 0x10: the Satiator menu's list cursor. */
static const uint8_t k_cursor_bits[8] = { 0x80, 0xE0, 0xF8, 0xFE, 0xF8, 0xE0, 0x80, 0x00 };
static const saturn_font_desc_t k_cursor_font = { "cursor", k_cursor_bits, 8, 8, 8, 0x10, 1, 1 };
static int s_cursor_font;

static uint32_t s_tex_img[3], s_tex_face[3];       /* VDP1 VRAM byte addresses */
static const ae_icon_t* const k_icons[8] = { &ae_icon_badge_a, &ae_icon_badge_b, &ae_icon_badge_c, &ae_icon_badge_x,
                                             &ae_icon_badge_y, &ae_icon_badge_st, &ae_icon_wordmark_s, &ae_icon_wordmark_online };
enum { I_A, I_B, I_C, I_X, I_Y, I_ST, I_WORD, I_ONLINE };
static uint32_t s_tex_icon[8], s_tex_logo;
#define LOGO_W 40                                   /* the menu's header logo (its layout.h LOGO box) */
#define LOGO_H 25
static uint16_t s_goff[3][AE_GLYPHS];               /* each glyph's place in its face's VRAM, in 8 bytes */
static const ae_img_t* const k_imgs[3] = { &ae_mark, &ae_word, &ae_online };
static const ae_face_t* const k_faces[3] = { &ae_face_title, &ae_face_body, &ae_face_small };
enum { F_TITLE, F_BODY, F_SMALL };

static uint32_t s_slot, s_luts;
static char s_game[40];
static const char *s_ver_full, *s_ver_mid;           /* verline.h: whole forms, longest first */
static uint32_t s_tex_end;                          /* VDP1 VRAM past the assets */
static uint32_t s_cover;                            /* the game's cover's pixels in VDP1 VRAM; 0: the NO ART card */
static uint16_t s_cover_w, s_cover_h;
static int s_live;                                  /* screen_vblank() is called every field */
static volatile int s_on;                           /* the card is up (screen_vblank animates it) */
static uint32_t s_t, s_fade;                        /* fields; the fade's level 0..256 */
static int s_fade_dir;                              /* +1 in, -1 out, 0 still */
static uint32_t s_hold;                             /* fields left before a fade-out starts */
static uint32_t s_blank;                            /* 0: the list draws; n: emptied, n - 1 frame changes ago */
static uint32_t s_dot_bg, s_dot_y;

/* ---- colour ---- */

static uint32_t mixc(uint32_t a, uint32_t b, uint32_t t)        /* 0xRRGGBB, t / 256 of the way to b */
{
    uint32_t o = 0;
    for (int s = 0; s <= 16; s += 8) {
        int ca = (int)((a >> s) & 255u), cb = (int)((b >> s) & 255u);
        o |= (uint32_t)(ca + ((cb - ca) * (int)t) / 256) << s;
    }
    return o;
}

static uint16_t c555(uint32_t x) { return (uint16_t)(0x8000u | ((x & 0xF8u) << 7) | ((x >> 6) & 0x3E0u) | ((x >> 19) & 31u)); }

static uint32_t grad(int y) { return mixc(AE_GRAD_TOP, AE_GRAD_BOT, (uint32_t)(y < 0 ? 0 : y > 223 ? 223 : y) * 256u / 223u); }
static uint32_t card_at(int y) { return mixc(grad(y), C_PANEL, PANEL_ALPHA); }

/* ---- VDP1 ---- */

/* (Aether) VDP1 and VDP2 VRAM are not cleared (R11's reset cleared both, 512 KB each, ~12 fields of black at every
 * boot, measured on the rig): VDP1 reads only the list, the tables and the art written here, and with BGON 0 VDP2 reads
 * only the back screen's line table. */
static void reset_vdp(void)
{
    volatile uint16_t* p;
    uint32_t i;
    for (i = 0; i < 0x200; i += 2) VDP2_REG(i) = 0;     /* also TVMD: display off */
    VDP1_PTMR = 0;
    *(volatile uint16_t*)VDP1_VRAM = 0x8000;            /* draw end */
    VDP1_TVMR = 0;                                       /* 16 bpp */
    VDP1_FBCR = 0;                                       /* erase and change every field */
    VDP1_EWDR = 0;
    VDP1_EWLR = 0;
    VDP1_EWRR = (320 / 8) << 9 | 223;
    VDP2_REG(0xE0) = 0x0020;                             /* SPCTL: sprite pixels palette or RGB by MSB, type 0 */
    VDP1_PTMR = 2;                                       /* draw the list at every frame change */
    for (p = (volatile uint16_t*)VDP2_CRAM, i = 0; i < 0x800; i++) p[i] = 0;
    for (i = 0; i < 224; i++)                            /* the back screen: the theme's gradient, a colour a line */
        *(volatile uint16_t*)(VDP2_VRAM + BACK_TAB + 2u * i) = c555(grad((int)i));
    VDP2_REG(0xAC) = (uint16_t)(0x8000u | (BACK_TAB >> 17));
    VDP2_REG(0xAE) = (uint16_t)(BACK_TAB >> 1);
    for (i = 0x010; i <= 0x01E; i += 2) VDP2_REG(i) = 0xFFFF;   /* VRAM cycle patterns: no access */
    VDP2_REG(0x010) = 0x15EE;
    VDP2_REG(0x012) = 0x44EE;
    VDP2_REG(0x020) = 0;                                 /* BGON: no backgrounds */
    for (i = 0xF0; i <= 0xF6; i += 2) VDP2_REG(i) = 0x0101;     /* sprite priorities */
}

/* The colour offset (ST-058-R2 13): sprites and the back screen, level 0 black .. 256 as drawn. */
static void offset(uint32_t level)
{
    int v = level >= 256u ? 0 : -(int)((256u - level) * 255u / 256u);
    VDP2_REG(0x112) = 0;                                 /* CLOFSL: offset A for both */
    VDP2_REG(0x114) = (uint16_t)(v & 0x1FF);
    VDP2_REG(0x116) = (uint16_t)(v & 0x1FF);
    VDP2_REG(0x118) = (uint16_t)(v & 0x1FF);
    VDP2_REG(0x110) = level >= 256u ? 0 : 0x0060;       /* CLOFEN: SPCOEN | BKCOEN */
}

#ifdef SB_TWO_LISTS
#include "lists.h"
#endif

static void upload_assets(void)
{
    uint8_t row[AE_GLYPH_MAX];                       /* one glyph's 8 px rows (on the stack: .bss is tight) */
    uint32_t t = saturn_vdp1_text_tex_end();
    for (int i = 0; i < 3; i++) {
        const ae_img_t* m = k_imgs[i];
        uint32_t n = (uint32_t)m->w * m->h / 2u;
        (void)saturn_vdp1_upload(t, m->bits, n);
        s_tex_img[i] = SATURN_VDP1_HW_OWNED_TEX_ADDR + t;
        t = (t + n + 7u) & ~7u;
    }
    for (int i = 0; i < 8; i++) {                    /* the icons into 8 px rows */
        const ae_icon_t* ic = k_icons[i];
        uint32_t w8 = (ic->w + 7u) & ~7u, n = w8 / 2u * ic->h;
        uint8_t buf[24 / 2 * 11 > 64 / 2 * 9 ? 24 / 2 * 11 : 64 / 2 * 9];
        memset(buf, 0, sizeof(buf));
        for (uint32_t y = 0; y < ic->h; y++)
            for (uint32_t x = 0; x < ic->w; x++) {
                uint32_t v = (uint32_t)(ic->bits[y * ((ic->w + 1u) / 2u) + x / 2u] >> ((x & 1u) ? 0 : 4)) & 15u;
                buf[y * (w8 / 2u) + x / 2u] |= (uint8_t)(x & 1u ? v : v << 4);
            }
        (void)saturn_vdp1_upload(t, buf, n);
        s_tex_icon[i] = SATURN_VDP1_HW_OWNED_TEX_ADDR + t;
        t = (t + n + 7u) & ~7u;
    }
    {   /* the mark, area-averaged to the header's 40x25 by its ink's coverage (ae_at_mark's entry 1 the ink, 15 the paper) */
        uint8_t logo[LOGO_W / 2 * LOGO_H];
        int cov[16], g1 = (ae_at_mark.lut[1] >> 5) & 31, g15 = (ae_at_mark.lut[15] >> 5) & 31;
        for (int k = 0; k < 16; k++) cov[k] = k ? (((ae_at_mark.lut[k] >> 5) & 31) - g15) * 256 / (g1 - g15) : 0;
        memset(logo, 0, sizeof(logo));
        for (int y = 0; y < LOGO_H; y++)
            for (int x = 0; x < LOGO_W; x++) {
                int x0 = x * ae_mark.w / LOGO_W, x1 = (x + 1) * ae_mark.w / LOGO_W;
                int y0 = y * ae_mark.h / LOGO_H, y1 = (y + 1) * ae_mark.h / LOGO_H, sum = 0, n = 0, v = 0;
                for (int yy = y0; yy < y1; yy++)
                    for (int xx = x0; xx < x1; xx++, n++)
                        sum += cov[(ae_mark.bits[yy * (ae_mark.w / 2) + xx / 2] >> ((xx & 1) ? 0 : 4)) & 15];
                sum = n ? sum / n : 0;
                for (int k = 1; sum >= 24 && k < 16; k++)
                    if (!v || (cov[k] - sum) * (cov[k] - sum) < (cov[v] - sum) * (cov[v] - sum)) v = k;
                logo[y * (LOGO_W / 2) + x / 2] |= (uint8_t)(x & 1 ? v : v << 4);
            }
        (void)saturn_vdp1_upload(t, logo, sizeof(logo));
        s_tex_logo = SATURN_VDP1_HW_OWNED_TEX_ADDR + t;
        t = (t + sizeof(logo) + 7u) & ~7u;
    }
    for (int f = 0; f < 3; f++) {                    /* each glyph's nibbles into 8 px rows (aether_mark.h) */
        const ae_face_t* fc = k_faces[f];
        const uint8_t* src = fc->bits;
        s_tex_face[f] = SATURN_VDP1_HW_OWNED_TEX_ADDR + t;
        for (uint32_t g = 0, at = 0; g < AE_GLYPHS; g++) {
            uint32_t w = fc->g[g].w, h = fc->g[g].h, w8 = (w + 7u) & ~7u, n = w8 / 2u * h, k = 0;
            s_goff[f][g] = (uint16_t)(at >> 3);
            if (!w) continue;
            memset(row, 0, n);
            for (uint32_t y = 0; y < h; y++)
                for (uint32_t x = 0; x < w; x++, k++) {
                    uint32_t v = (uint32_t)(src[k >> 1] >> ((k & 1u) ? 0 : 4)) & 15u;
                    row[y * (w8 / 2u) + x / 2u] |= (uint8_t)(x & 1u ? v : v << 4);
                }
            (void)saturn_vdp1_upload(t + at, row, n);
            src += (w * h + 1u) / 2u;
            at += (n + 7u) & ~7u;
        }
        t = (t + fc->vram + 7u) & ~7u;
    }
    s_tex_end = SATURN_VDP1_HW_OWNED_TEX_ADDR + t;
}

void screen_cover_use(uint32_t vram, uint16_t w, uint16_t h)
{
    s_cover = vram ? vram + 16u : 0u;
    s_cover_w = w;
    s_cover_h = h;
}

void screen_cover(uint32_t (*now)(void), uint32_t fps)
{
    uint32_t at = (s_tex_end + 31u) & ~31u;
    uint16_t w, h;
    if (at + COVER_SLOT > LUT_BASE) return;
#ifndef SCREEN_HOST
    if (cover_load(at, &w, &h, now, fps)) screen_cover_use(at, w, h);
#else
    (void)w; (void)h; (void)now; (void)fps;
#endif
}

uint32_t screen_cover_vram(void) { return (s_tex_end + 31u) & ~31u; }

void screen_init(void)
{
    s_on = 0;
    s_blank = 0;
    reset_vdp();
    offset(s_live ? 0 : 256);
    s_fade = s_live ? 0 : 256;
    s_fade_dir = 0;
    VDP1_PAL();
    saturn_vdp1_init(320, 224);
    saturn_vdp1_text_reset();
    saturn_vdp1_font_add(&saturn_font_default);
    s_cursor_font = saturn_vdp1_font_add(&k_cursor_font);
    upload_assets();
#ifndef SB_TWO_LISTS
    saturn_vdp1_begin_frame();
    saturn_vdp1_end_frame();
#else
    lists_init();
#endif
    VDP2_REG(0x000) = 0x8000;                            /* TVMD: display on, 320x224 */
}

/* The empty list: VDP1 erases a buffer at each frame change and draws nothing into it (FBCR 0, PTMR 2), so two changes
 * later neither frame buffer holds the panel. A game's loader that shows the sprite layer before it draws anything
 * shows those buffers: Three Dirty Dwarves showed the last panel for 222 fields over its load (rig), and the panel's
 * last frame was still there with only the list emptied, so screen_off waits for the two changes; after a finished
 * fade-out they have already happened (screen_vblank counts them). */
#ifndef SB_TWO_LISTS
static void blank_list(void) { *(volatile uint16_t*)VDP1_VRAM = 0x8000; s_blank = 1; }
#else
static void blank_list(void) { *(volatile uint16_t*)VDP1_VRAM = 0x8000; s_blank = 1; switched(); }
#endif

/* The page and the gradient behind it to black at once; no colour offset left for the game. */
static void lights_out(void)
{
    for (uint32_t i = 0xF0; i <= 0xF6; i += 2) VDP2_REG(i) = 0;
    for (uint32_t i = 0; i < 224; i++) *(volatile uint16_t*)(VDP2_VRAM + BACK_TAB + 2u * i) = 0;
    VDP2_REG(0x110) = 0;
    VDP2_REG(0x114) = VDP2_REG(0x116) = VDP2_REG(0x118) = 0;
}

void screen_off(void)
{
    s_on = 0;
    if (!s_blank) blank_list();
    do {                                                 /* the changes still owed: at most two fields */
        uint32_t n = 0;
        while ((R16(0x25F80004u) & 8u) && ++n < 2000000u) {}
        n = 0;
        while (!(R16(0x25F80004u) & 8u) && ++n < 2000000u) {}
        s_blank++;
        lights_out();                                    /* in the V-blank before an empty buffer is shown */
    } while (s_blank < 3u);
#ifdef SB_TWO_LISTS
    s_due = 0;
    head_closed();                                       /* a game finds the head it always did */
#endif
}

void screen_live(const char* game)
{
    s_live = 1;
    s_game[0] = '\0';
    if (game) { strncpy(s_game, game, sizeof(s_game) - 1); s_game[sizeof(s_game) - 1] = '\0'; }
}

void screen_fade_out(void)
{
    if (!s_live || !s_on) return;
#ifdef SB_TWO_LISTS
    if (s_due) { s_next.out = 1; return; }               /* once the card is up */
#endif
    s_fade_dir = -1;
    s_hold = FADE_HOLD;
}

static void dots(uint32_t t)
{   /* a soft pulse that walks the three dots, 40 fields a round; still (the middle one lit) without screen_vblank */
    for (uint32_t i = 0; i < 3; i++) {
        uint32_t k = s_live ? (t + 40u - i * 13u) % 40u : (i == 1 ? 0u : 20u);
        uint32_t lv = k < 10u ? 256u - k * 16u : 96u;            /* lit, fading to a resting glow */
        *(volatile uint16_t*)(VDP2_CRAM + 2u * (DOT_CODE + i)) = (uint16_t)(c555(mixc(s_dot_bg, C_HI, lv)) & 0x7FFFu);
    }
}

void screen_version(const char* full, const char* mid) { s_ver_full = full; s_ver_mid = mid; }

void screen_vblank(void)
{
#ifdef SB_TWO_LISTS
    list_field();
#endif
    if (!s_on) return;
    s_t++;
    if (s_fade_dir > 0) {
        s_fade += 256u / FADE_IN;
        if (s_fade >= 256u) { s_fade = 256u; s_fade_dir = 0; }
        offset(s_fade);
    } else if (s_fade_dir < 0 && s_hold) {
        s_hold--;
    } else if (s_fade_dir < 0) {
        s_fade = s_fade > 256u / FADE_OUT ? s_fade - 256u / FADE_OUT : 0u;
        offset(s_fade);
#ifdef SB_TWO_LISTS
        if (s_due) {}                                    /* the list in place is the next page's */
        else
#endif
        if (!s_fade && !s_blank) blank_list();          /* black now: the buffers empty while the start goes on */
        else if (s_blank) s_blank++;
    }
    if (s_dot_y) dots(s_t);
}

/* ---- the card's command list ---- */

static void cmd_rect(int x, int y, int w, int h, uint16_t col)
{
    saturn_vdp1_hw_cmd_t c;
    if (w <= 0 || h <= 0 || s_slot >= CMD_MAX) return;
    saturn_vdp1_hw_encode_rect(&c, (int16_t)x, (int16_t)y, (uint16_t)w, (uint16_t)h, col);
    saturn_vdp1_hw_write_cmd((volatile uint16_t*)VDP1_VRAM, s_slot++, &c);
}

static void cmd_sprite(int x, int y, int w, int h, uint32_t tex, uint32_t lut)
{
    saturn_vdp1_hw_cmd_t c;
    if (!w || !h || s_slot >= CMD_MAX) return;
    saturn_vdp1_hw_encode_glyph(&c, (int16_t)x, (int16_t)y, (uint16_t)w, (uint16_t)h, tex, lut);
    saturn_vdp1_hw_write_cmd((volatile uint16_t*)VDP1_VRAM, s_slot++, &c);
}

static void cmd_scaled(int x0, int y0, int x1, int y1, uint32_t tex, int w, int h)
{   /* an RGB texture scaled to the box (ST-013-R3 scaled sprite, two corners; end codes off, 32K colours) */
    saturn_vdp1_hw_cmd_t c;
    if (s_slot >= CMD_MAX) return;
    memset(&c, 0, sizeof(c));
    c.ctrl = 0x0001;
    c.pmod = 0x00A8;
    c.srca = (uint16_t)(tex >> 3);
    c.size = (uint16_t)(((w >> 3) << 8) | (h & 0xFF));
    c.xa = (int16_t)x0; c.ya = (int16_t)y0; c.xc = (int16_t)x1; c.yc = (int16_t)y1;
    saturn_vdp1_hw_write_cmd((volatile uint16_t*)VDP1_VRAM, s_slot++, &c);
}

static uint32_t lut_put(const uint16_t* t)
{
    uint32_t a = LUT_AT + (s_luts < LUT_MAX ? s_luts++ : LUT_MAX - 1u) * 32u;
    for (int k = 0; k < 16; k++) *(volatile uint16_t*)(VDP1_VRAM + a + 2u * (uint32_t)k) = t[k];
    return a;
}

static uint32_t lut_ramp(uint32_t bg, uint32_t ink)
{
    uint16_t t[16];
    t[0] = 0;
    for (uint32_t k = 1; k < 16; k++) t[k] = c555(mixc(bg, ink, k * 256u / 15u));
    return lut_put(t);
}

static struct { uint32_t bg, ink, lut; } s_lc[96];
static int s_nlc;

static uint32_t lut_for(uint32_t bg, uint32_t ink)
{
    for (int i = 0; i < s_nlc; i++)
        if (s_lc[i].bg == bg && s_lc[i].ink == ink) return s_lc[i].lut;
    uint32_t l = lut_ramp(bg, ink);
    if (s_nlc < (int)(sizeof(s_lc) / sizeof(s_lc[0]))) { s_lc[s_nlc].bg = bg; s_lc[s_nlc].ink = ink; s_lc[s_nlc++].lut = l; }
    return l;
}

static int glyph(unsigned char ch) { return ch >= 0x20 && ch <= 0x80 ? ch - 0x20 : 0; }

static int text_w(int f, const char* s)
{
    uint32_t w = 0;
    for (; *s; s++) w += k_faces[f]->g[glyph((unsigned char)*s)].adv8;
    return (int)((w + 4u) >> 3);
}

static void text_at(int f, int x, int base, const char* s, uint32_t lut)
{
    const ae_face_t* fc = k_faces[f];
    uint32_t pen = (uint32_t)x << 3;
    for (; *s; s++) {
        const ae_glyph_t* g = &fc->g[glyph((unsigned char)*s)];
        if (g->w) cmd_sprite((int)((pen + 4u) >> 3) + g->xoff, base + g->yoff, (g->w + 7) & ~7, g->h,
                             s_tex_face[f] + 8u * s_goff[f][glyph((unsigned char)*s)], lut);
        pen += g->adv8;
    }
}

/* s cut to fit w with an ellipsis; out holds 104 */
static const char* fit(int f, const char* s, int w, char* out)
{
    size_t n = strlen(s);
    if (n > 100) n = 100;
    memcpy(out, s, n);
    out[n] = '\0';
    if (text_w(f, out) <= w) return out;
    while (n > 0) {
        n--;
        while (n > 0 && out[n - 1] == ' ') n--;
        out[n] = '\x80';
        out[n + 1] = '\0';
        if (text_w(f, out) <= w) break;
    }
    return out;
}

static int s_mid = 160;                              /* the card's text is centred here: right of the game's cover */

static void centred(int f, int base, const char* s, uint32_t ink, uint32_t bg, int w)
{
    char b[104];
    const char* t = fit(f, s, w, b);
    text_at(f, s_mid - text_w(f, t) / 2, base, t, lut_ramp(bg, ink));
}

/* A game's title as the menu writes it: an all-capitals disc title in title case ("THREE DIRTY DWARVES 3P" ->
 * "Three Dirty Dwarves 3P"); words with a digit and Roman numerals stay as they are. */
static void pretty(const char* in, char* out, size_t cap)
{
    size_t n = 0;
    int lower = 0, first = 1;
    for (const char* p = in; *p; p++) lower |= *p >= 'a' && *p <= 'z';
    while (*in && n + 1 < cap) {
        if (*in == ' ') { out[n++] = *in++; continue; }
        const char* e = in;
        int digit = 0, roman = 1, len = 0;
        while (*e && *e != ' ') { digit |= *e >= '0' && *e <= '9'; roman &= *e == 'I' || *e == 'V' || *e == 'X'; e++; len++; }
        static const char* const k_small[] = { "OF", "THE", "AND", "A", "AN", "IN", "ON", "TO", "VS", "VS." };
        int small = 0;
        for (unsigned k = 0; k < sizeof(k_small) / sizeof(k_small[0]); k++)
            if ((int)strlen(k_small[k]) == len && !strncmp(in, k_small[k], (size_t)len)) small = 1;
        for (int i = 0; i < len && n + 1 < cap; i++) {
            char c = in[i];
            if (!lower && !digit && !(roman && len <= 4) && c >= 'A' && c <= 'Z' && (i > 0 || (small && !first)))
                c = (char)(c - 'A' + 'a');
            out[n++] = c;
        }
        first = 0;
        in = e;
    }
    out[n] = '\0';
}

/* "..." at the end of a step becomes the ellipsis */
static void ell(char* s)
{
    size_t n = strlen(s);
    if (n >= 3 && !strcmp(s + n - 3, "...")) { s[n - 3] = '\x80'; s[n - 2] = '\0'; }
}

static void draw_card_box(int y0, int h)
{   /* the panel: the theme's 55 % over the gradient (one strip per colour), a 1 px accent edge, corners cut */
    int x0 = CARD_X, w = CARD_W;
    for (int r = 0; r < h;) {
        int y = y0 + r, in = r == 0 || r == h - 1 ? 2 : r == 1 || r == h - 2 ? 1 : 0;
        uint16_t edge = c555(mixc(card_at(y), C_ACC, 110));
        if (in || r == 0 || r == h - 1) {
            cmd_rect(x0 + in, y, w - 2 * in, 1, in == 2 || r == 0 || r == h - 1 ? edge : c555(card_at(y)));
            if (in == 1) { cmd_rect(x0 + 1, y, 1, 1, edge); cmd_rect(x0 + w - 2, y, 1, 1, edge); }
            r++;
            continue;
        }
        uint16_t col = c555(card_at(y));
        int k = r;
        while (k < h - 2 && c555(card_at(y0 + k)) == col) k++;
        cmd_rect(x0 + 1, y, w - 2, k - r, col);
        cmd_rect(x0, y, 1, k - r, edge);
        cmd_rect(x0 + w - 1, y, 1, k - r, edge);
        r = k;
    }
    cmd_rect(x0 + 24, y0 + 1, w - 48, 1, c555(mixc(card_at(y0 + 1), C_HI, 150)));   /* a highlight along the top */
}

/* Wraps s into lines of at most w pixels (at most max lines; the last is cut with an ellipsis). */
static int wrap(int f, const char* s, int w, char lines[][104], int max)
{
    int n = 0;
    while (*s && n < max) {
        size_t len = strlen(s), cut = len;
        char b[104];
        if (len > 100) len = cut = 100;
        memcpy(b, s, len);
        b[len] = '\0';
        if (text_w(f, b) > w && n < max - 1) {
            for (cut = len; cut > 0; cut--) {
                if (s[cut] != ' ' && s[cut] != '\0') continue;
                b[cut] = '\0';
                if (text_w(f, b) <= w) break;
            }
            if (!cut) cut = len;
        }
        memcpy(lines[n], s, cut);
        lines[n][cut] = '\0';
        n++;
        s += cut;
        while (*s == ' ') s++;
    }
    return n;
}

static void place(const ae_place_t* p, int i)
{
    cmd_sprite((320 - p->img->w) / 2, p->y, p->img->w, p->img->h, s_tex_img[i], lut_put(p->lut));
}

/* The status card: the header, the card and its lines, the credit. Each line is a box (its height, its baseline in it);
 * the card is the boxes plus 8 px above and below, centred under the header. A card too tall for that (a long
 * message) drops the mark and stands under AETHER over ONLINE alone. A game that starts or loads has its cover at the
 * card's left, once the lobby has read it (screen_cover). */
enum { L_TITLE, L_STATUS, L_LINE, L_DETAIL, L_DOTS, L_HINT, L_NOTE, L_BAR };
static const struct { uint8_t face, h, base; } k_line[] = {
    { F_TITLE, 20, 15 }, { F_BODY, 16, 12 }, { F_BODY, 14, 11 }, { F_SMALL, 13, 10 }, { 0, 12, 3 }, { F_SMALL, 15, 12 },
    { F_SMALL, 11, 9 },
#ifdef SB_P2LINK
    { 0, 18, 6 },
#endif
};
#define BAR_W       160
#define CREDIT_BASE 208                             /* the credit's baseline: inside the title-safe 212 */
#define ART_H       72                              /* the cover's height; a square one is as wide */
#define BAND_BOT    196                             /* the card ends here, above the credit */

static void draw_card(void)
{
    const panel_card_t* c = &s_card;
    char title[40], status[104], detail[104], lines[5][104];
    const char *txt[10], *hint = c->hint;
    uint8_t kind[10];
    int n = 0, nl = 0, h = 16, y, iw = CARD_W - 2 * CARD_PAD, top, bot = BAND_BOT, art = 0, in = 0, go = c->kind == PANEL_CARD_START;
    const ae_place_t *word = &ae_at_word, *onl = &ae_at_online;

    title[0] = status[0] = detail[0] = '\0';
    if (c->title && c->title[0]) pretty(c->title, title, sizeof(title));
    if (c->status) { strncpy(status, c->status, sizeof(status) - 1); status[sizeof(status) - 1] = '\0'; }
    if (c->detail) { strncpy(detail, c->detail, sizeof(detail) - 1); detail[sizeof(detail) - 1] = '\0'; }
    if (c->kind == PANEL_CARD_BUSY) {
        /* main.c's captions: "Starting <game> with <name>" (cut at 36), "Starting with <name>", "Loading <game>...",
         * "Joining Aether Online...", "Back to Aether...": the game goes on the title line, the step under it */
        size_t len = strlen(status);
        char* b = strstr(status, " (B: ");
        if (b && text_w(F_BODY, status) > iw) {         /* "... (B: stop)" too wide for one line: the button under it */
            status[len - 1u] = '\0';
            hint = b + 2;
            *b = '\0';
        }
        go = !strncmp(status, "Starting ", 9) || !strncmp(status, "Loading ", 8);
        if (!strncmp(status, "Starting ", 9)) {
            char* w = strstr(status + 8, " with ");
            if (w && w[6]) { strcpy(detail, "with "); strncat(detail, w + 6, 40); }
            if (w) *w = '\0';
            if (!title[0]) pretty(s_game[0] || !w ? s_game : status + 9, title, sizeof(title));
            strcpy(status, "Starting...");
        } else if (!strncmp(status, "Loading ", 8) && len > 8) {
            if (len > 11 && !strcmp(status + len - 3, "...")) status[len - 3] = '\0';
            pretty(status + 8, title, sizeof(title));
            strcpy(status, "Loading...");
        } else if (!title[0] && s_game[0]) {
            pretty(s_game, title, sizeof(title));
        }
    }
    ell(status);
    ell(detail);
    if (s_cover && go) {
        art = s_cover_h > s_cover_w ? ART_H * 16 / 25 : ART_H;
        iw -= art + 4;
    }

    if (title[0]) { txt[n] = title; kind[n++] = L_TITLE; }
    if (c->kind == PANEL_CARD_MESSAGE) {
        nl = wrap(F_BODY, status, iw, lines, 5);
        for (int i = 0; i < nl; i++) { txt[n] = lines[i]; kind[n++] = L_LINE; }
    } else if (status[0]) {
        txt[n] = status; kind[n++] = L_STATUS;
    }
    if (detail[0]) { txt[n] = detail; kind[n++] = L_DETAIL; }
    if (c->kind == PANEL_CARD_BUSY || c->kind == PANEL_CARD_START) { txt[n] = 0; kind[n++] = L_DOTS; }
#ifdef SB_P2LINK
    if (s_bar >= 0) { txt[n] = 0; kind[n++] = L_BAR; }
#endif
    if (hint && hint[0]) { txt[n] = hint; kind[n++] = L_HINT; }
    if (s_note) { txt[n] = s_note; kind[n++] = L_NOTE; }
    for (int i = 0; i < n; i++) h += k_line[kind[i]].h;
    if (art && h < ART_H + 16) { in = (ART_H + 16 - h) / 2; h = ART_H + 16; }

    top = ae_at_online.y + ae_online.h + 10;
    if (s_note) { top -= 4; bot += 2; }                  /* its line, and the mark stays */
    if (h > bot - top) { word = &ae_at_word_c; onl = &ae_at_online_c; top = ae_at_online_c.y + ae_online.h + 12; }
    y = (top + bot) / 2 - h / 2;
    if (y < top) y = top;

    /* the header (each image composited on the gradient where it stands, mkmark.py) */
    if (word == &ae_at_word) place(&ae_at_mark, 0);
    place(word, 1);
    place(onl, 2);

    draw_card_box(y, h);
    if (art) {
        int ay = y + (h - ART_H) / 2;
        cmd_scaled(CARD_X + 10, ay, CARD_X + 9 + art, ay + ART_H - 1, s_cover, s_cover_w, s_cover_h);
        s_mid = (CARD_X + 10 + art + CARD_X + CARD_W) / 2;
    }
    DOT_Y = 0;
    for (int i = 0, ly = y + 8 + in; i < n; ly += k_line[kind[i]].h, i++) {
        int b = ly + k_line[kind[i]].base;
        uint32_t ink = kind[i] == L_TITLE ? C_TXT : kind[i] == L_STATUS ? C_HI : kind[i] == L_LINE ? C_TXT :
                       kind[i] == L_NOTE ? C_AMB : C_DIM;
#ifdef SB_P2LINK
        if (kind[i] == L_BAR) {
            cmd_rect(s_mid - BAR_W / 2, b, BAR_W, 6, c555(mixc(card_at(b), C_DIM, 90)));
            cmd_rect(s_mid - BAR_W / 2, b, BAR_W * s_bar / 100, 6, c555(C_HI));
            continue;
        }
#endif
        if (kind[i] != L_DOTS) { centred(k_line[kind[i]].face, b, txt[i], ink, card_at(b - 4), iw); continue; }
        DOT_BG = card_at(b + 3);
        for (int d = 0; d < 3; d++) {
            int x = s_mid - 13 + 10 * d;
            cmd_rect(x + 1, b, 4, 6, (uint16_t)(DOT_CODE + (uint32_t)d));       /* a 6x6 dot, its corners cut */
            cmd_rect(x, b + 1, 6, 4, (uint16_t)(DOT_CODE + (uint32_t)d));
        }
        DOT_Y = (uint32_t)b;
#ifndef SB_TWO_LISTS
        dots(s_t);
#endif
    }
    s_mid = 160;
    {
        uint32_t ink = mixc(grad(CREDIT_BASE - 3), C_DIM, 200), bg = grad(CREDIT_BASE - 3);
        if (!s_ver_full) { centred(F_SMALL, CREDIT_BASE, CREDIT, ink, bg, SAFE_X1 - SAFE_X0); return; }
        text_at(F_SMALL, SAFE_X0, CREDIT_BASE, s_ver_full, lut_for(bg, ink));     /* the credit moves right of it */
        text_at(F_SMALL, SAFE_X1 - text_w(F_SMALL, CREDIT), CREDIT_BASE, CREDIT, lut_for(bg, ink));
    }
}

/* ---- the panel's draw ops ---- */

static void d_begin(void* u)
{
    (void)u;
    s_box.w = 0;
    s_ntext = s_nrows = 0;
    s_cursor = -1;
    s_has_card = 0;
    s_is_room = 0;
    s_lroom = s_lname = s_llobby = 0;
    s_note = 0;
#ifdef SB_P2LINK
    s_bar = -1;
#endif
}

static void d_note(void* u, const char* line) { (void)u; s_note = line; }
#ifdef SB_P2LINK
void screen_bar(int percent) { s_bar = percent; }
#endif

static void d_room(void* u, const char* game, const char* line)
{
    (void)u;
    pretty(game ? game : "", s_room_game, sizeof(s_room_game));
    strncpy(s_room_line, line ? line : "", sizeof(s_room_line) - 1);
    s_room_line[sizeof(s_room_line) - 1] = '\0';
    s_is_room = 1;
}

static void d_window(void* u, int x, int y, int w, int h)
{
    (void)u;
    s_box.x = x; s_box.y = y; s_box.w = w; s_box.h = h;
}

static void d_text(void* u, int x, int y, int c, const char* s)
{
    (void)u;
    if (s_ntext == (int)(sizeof(s_text) / sizeof(s_text[0]))) return;
    s_text[s_ntext].x = (int16_t)x;
    s_text[s_ntext].y = (int16_t)y;
    s_text[s_ntext].colour = c555(c == PANEL_CAPTION ? C_TXT : c == PANEL_GREY ? C_DIM : 0xC9D3EAu);
    strncpy(s_text[s_ntext].s, s, sizeof(s_text[0].s) - 1);
    s_text[s_ntext].s[sizeof(s_text[0].s) - 1] = '\0';
    s_ntext++;
}

static void d_list(void* u, int x, int y, const panel_row_t* rows, int n, int cursor)
{
    (void)u;
    if (n > PANEL_LIST_ROWS) n = PANEL_LIST_ROWS;
    memcpy(s_rows, rows, sizeof(*rows) * (size_t)n);
    s_nrows = n;
    s_list_x = x;
    s_list_y = y;
    s_cursor = cursor;
}

static void keep(char* dst, const char* s)
{
    dst[0] = '\0';
    if (s) { strncpy(dst, s, 103); dst[103] = '\0'; }
}

static void d_card(void* u, const panel_card_t* c)
{
    (void)u;
    s_card = *c;
    keep(s_card_buf[0], c->title); s_card.title = s_card_buf[0];
    keep(s_card_buf[1], c->status); s_card.status = s_card_buf[1];
    keep(s_card_buf[2], c->detail); s_card.detail = s_card_buf[2];
    keep(s_card_buf[3], c->hint); s_card.hint = s_card_buf[3];
    s_has_card = 1;
}

#ifdef SB_TWO_LISTS
static void end_card(void)
{
    list_open();
    s_nlc = 0;
    draw_card();
    list_show(0);
}

/* The note in the small face on a list's last row, which the panel left free. */
static void list_note(uint32_t bg)
{
    int base = PANEL_LIST_Y + PANEL_LIST_PITCH * (PANEL_LIST_ROWS - 1) + 7;
    if (s_note) text_at(F_SMALL, PANEL_LIST_X, base, s_note, lut_for(bg, C_AMB));
}

/* The library's frame, its text in one colour a table. */
static void list_frame(void)
{
    const saturn_vdp1_prim_t* p = saturn_vdp1_prims();
    uint16_t t[16];
    list_open();
    s_nlc = 0;
    for (int n = saturn_vdp1_prim_count(); n--; p++) {
        int i = 0;
        if (p->kind != SATURN_VDP1_PRIM_GLYPH) { cmd_rect(p->x, p->y, p->w, p->h, p->color); continue; }
        while (i < s_nlc && s_lc[i].ink != p->color) i++;
        if (i == s_nlc) {
            saturn_vdp1_hw_lut(t, p->color);
            s_lc[s_nlc].ink = p->color;
            s_lc[s_nlc++].lut = lut_put(t);          /* at most SATURN_VDP1_MAX_COLORS */
        }
        cmd_sprite(p->x, p->y, p->w, p->h, SATURN_VDP1_HW_OWNED_TEX_ADDR + p->tex, s_lc[i].lut);
    }
    list_note(card_at(s_box.y + s_box.h / 2));
    list_show(1);
}
#else
static void end_card(void)
{
    uint32_t n = 0;
    while (!(VDP1_EDSR & 2u) && ++n < 400000u) {}       /* the field's draw ends before the list is rewritten */
    s_on = 0;
    s_blank = 0;
    saturn_vdp1_hw_write_header((volatile uint16_t*)VDP1_VRAM, 320, 224);
    s_slot = SATURN_VDP1_HW_OWNED_FIRST_SLOT;
    s_luts = 0;
    draw_card();
    saturn_vdp1_hw_write_end((volatile uint16_t*)VDP1_VRAM, s_slot);
    if (s_live && s_fade < 256u && s_fade_dir <= 0) s_fade_dir = 1;   /* up from black (or back from a fade-out) */
    if (!s_live) offset(256);
    s_on = 1;
}
#endif

/* The lists: R11's window, its title bar and 8x8 rows, inside the safe area. */
static void end_list(void)
{
    const uint16_t fill = c555(card_at(s_box.y + s_box.h / 2)), light = c555(C_ACC), dark = c555(0x1C3C8Cu);
#ifndef SB_TWO_LISTS
    s_on = 0;
    s_blank = 0;
    s_dot_y = 0;
    if (s_live) { s_fade = 256u; s_fade_dir = 0; }
    offset(256);
#endif
    saturn_vdp1_begin_frame();
    if (s_box.w) {
        int x = s_box.x, y = s_box.y, w = s_box.w, h = s_box.h;
        saturn_vdp1_submit_quad((int16_t)x, (int16_t)y, (uint16_t)w, (uint16_t)h, fill);
        saturn_vdp1_submit_quad((int16_t)x, (int16_t)y, (uint16_t)w, 1, light);
        saturn_vdp1_submit_quad((int16_t)x, (int16_t)y, 1, (uint16_t)h, dark);
        saturn_vdp1_submit_quad((int16_t)x, (int16_t)(y + h - 1), (uint16_t)w, 1, dark);
        saturn_vdp1_submit_quad((int16_t)(x + w - 1), (int16_t)y, 1, (uint16_t)h, dark);
        saturn_vdp1_submit_quad((int16_t)(x + 2), (int16_t)(y + 2), (uint16_t)(w - 4), 12, dark);
        saturn_vdp1_submit_quad((int16_t)(x + 2), (int16_t)(y + 14), (uint16_t)(w - 4), 1, c555(C_HI));
        int cap = 0;                             /* AETHER ONLINE at the title bar's right, when the caption leaves room */
        for (int i = 0; i < s_ntext; i++)
            if (s_text[i].y == y + 4 && s_text[i].x < x + 16) cap = (int)strlen(s_text[i].s);
        int tx = x + w - 6 - 8 * 13;
        if (x + 6 + 8 * cap + 16 <= tx) saturn_vdp1_draw_text((int16_t)tx, (int16_t)(y + 4), "AETHER ONLINE", c555(C_HI));
    }
    for (int i = 0; i < s_ntext; i++) saturn_vdp1_draw_text(s_text[i].x, s_text[i].y, s_text[i].s, s_text[i].colour);
    for (int r = 0; r < s_nrows; r++) {
        int16_t y = (int16_t)(s_list_y + PANEL_LIST_PITCH * r);
        saturn_vdp1_draw_text((int16_t)s_list_x, y, s_rows[r].text, c555(s_rows[r].grey ? C_DIM : 0xC9D3EAu));
        if (r == s_cursor) {
            saturn_vdp1_font_select(s_cursor_font);
            saturn_vdp1_draw_text((int16_t)(s_list_x - 16), y, "\x10", c555(C_HI));
            saturn_vdp1_font_select(0);
        }
    }
#ifndef SB_TWO_LISTS
    saturn_vdp1_end_frame();
#else
    list_frame();
#endif
}

/* Our room as Aether's room screen draws it: the game and whose room on the title bar, every row in the menu's type,
 * the cursor row on an accent bar, and a member row's mark, state dot (host gold, ready green, playing amber, out dim)
 * and signal bars with its ping in the right-hand columns. */
static int ping_w(uint16_t ms);
static void ping_col(int x1, int y, uint16_t ms, uint32_t bg)
{
    int known = ms && ms != SB_PING_NONE, n = ms <= WAY_GOOD ? 3 : ms <= WAY_FAIR ? 2 : 1, xb = x1 - ping_w(ms) + 2, yb = y + 7;
    uint32_t k = n == 3 ? C_GRN : n == 2 ? C_AMB : C_RED;
    char t[6];
    int len = 0;
    for (int i = 0; i < 3; i++)
        cmd_rect(xb + 3 * i, yb - 2 - 2 * i, 2, 3 + 2 * i, c555(known && i < n ? k : mixc(bg, C_DIM, 70)));
    if (known) {
        char d[6];
        int m = 0;
        unsigned v = ms > 9999u ? 9999u : ms;
        do d[m++] = (char)('0' + v % 10u); while ((v /= 10u) && m < 5);
        while (m) t[len++] = d[--m];
    } else {
        t[len++] = '-';
        t[len++] = '-';
    }
    t[len] = '\0';
    text_at(F_SMALL, x1 - text_w(F_SMALL, t), yb, t, lut_for(bg, C_DIM));
}

static void end_room(void)
{
    const uint32_t fill = card_at(s_box.y + s_box.h / 2), bar = 0x1C3C8Cu, sel = mixc(fill, C_ACC, 120);
    const int x = s_box.x, y = s_box.y, w = s_box.w, h = s_box.h, right = x + w - 8;
    char b[104];
#ifndef SB_TWO_LISTS
    uint32_t n = 0;
    while (!(VDP1_EDSR & 2u) && ++n < 400000u) {}       /* the field's draw ends before the list is rewritten */
    s_on = 0;
    s_blank = 0;
    s_dot_y = 0;
    if (s_live) { s_fade = 256u; s_fade_dir = 0; }
    offset(256);
    saturn_vdp1_hw_write_header((volatile uint16_t*)VDP1_VRAM, 320, 224);
    s_slot = SATURN_VDP1_HW_OWNED_FIRST_SLOT;
    s_luts = 0;
#else
    list_open();
#endif
    s_nlc = 0;
    cmd_rect(x, y, w, h, c555(fill));
    cmd_rect(x, y, w, 1, c555(C_ACC));
    cmd_rect(x, y + h - 1, w, 1, c555(bar));
    cmd_rect(x, y, 1, h, c555(bar));
    cmd_rect(x + w - 1, y, 1, h, c555(bar));
    cmd_rect(x + 2, y + 2, w - 4, 15, c555(bar));
    cmd_rect(x + 2, y + 17, w - 4, 1, c555(C_HI));
    int lw = text_w(F_SMALL, s_room_line);
    text_at(F_SMALL, right - lw, y + 13, s_room_line, lut_for(bar, C_HI));
    text_at(F_BODY, x + 6, y + 14, fit(F_BODY, s_room_game, right - lw - 10 - (x + 6), b), lut_for(bar, C_TXT));
    for (int i = 0; i < s_ntext; i++) {                 /* the hints and the footer; the caption gives way to the game */
        if (s_text[i].y == y + 4) continue;
        uint32_t ink = s_text[i].colour == c555(C_DIM) ? C_DIM : C_LIT;
        text_at(F_SMALL, s_text[i].x, s_text[i].y + 7, s_text[i].s, lut_for(fill, ink));
    }
    for (int r = 0; r < s_nrows; r++) {
        const panel_row_t* row = &s_rows[r];
        int ry = s_list_y + PANEL_LIST_PITCH * r, base = ry + 7, tx = right;
        uint32_t bg = fill, ink = row->grey ? C_DIM : C_LIT;
        if (r == s_cursor) {
            bg = sel;
            ink = C_TXT;
            cmd_rect(s_list_x - 8, ry - 1, right + 2 - (s_list_x - 8), PANEL_LIST_PITCH + 1, c555(sel));
        }
        if (row->dot) {
            static const uint32_t k_dot[] = { 0, 0, C_GOLD, C_GRN, C_AMB, C_DIM };
            ping_col(right, ry, row->ping, bg);
            tx = right - ping_w(row->ping) - 4;
            if (row->dot != PANEL_DOT_PLAIN) cmd_rect(tx - 4, ry + 2, 4, 4, c555(k_dot[row->dot]));
            tx -= 8;
        }
        int cut = row->mark && row->mark < (int)sizeof(row->text) ? row->mark : (int)strlen(row->text);
        if (row->mark) {
            const char* m = row->text + row->mark;
            int mw = text_w(F_SMALL, m);
            text_at(F_SMALL, tx - mw, base, m, lut_for(bg, row->dot == PANEL_DOT_READY ? C_GRN : C_HI));
            tx -= mw + 6;
        }
        char left[PANEL_ROW_W + 1];
        memcpy(left, row->text, (size_t)cut);
        while (cut > 0 && left[cut - 1] == ' ') cut--;
        left[cut] = '\0';
        text_at(F_SMALL, s_list_x, base, fit(F_SMALL, left, tx - s_list_x, b), lut_for(bg, ink));
    }
#ifndef SB_TWO_LISTS
    saturn_vdp1_hw_write_end((volatile uint16_t*)VDP1_VRAM, s_slot);
    s_on = 1;
#else
    list_note(fill);
    list_show(1);
#endif
}

/* ---- Aether's own screens: a Lite disc's room and the name keyboard (Aether's menu/views/onroomview.c, onconnect.c) ---- */



#define C_PALE  0xD5E2FFu
#define BLACK   0x000000u
#define A_PING_W 24

static int s_al;                                    /* the next text: 0 left, 1 right (x its last pixel), 2 centred */
static int s_clip;                                  /* the next text's width (0: none); cut with an ellipsis */
static int s_track;                                 /* the next text's letter spacing, 1/8 px */

static uint32_t bgat(int y) { return grad(y); }
static uint32_t c_box(void) { return card_at(107); }
static uint32_t c_ov(void) { return card_at(120); }
static uint32_t c_edge(void) { return mixc(c_box(), C_HI, 80); }

static void rect(int x0, int y0, int x1, int y1, uint32_t c) { cmd_rect(x0, y0, x1 - x0 + 1, y1 - y0 + 1, c555(c)); }
static void box(int x0, int y0, int x1, int y1, uint32_t fill, uint32_t edge)
{
    rect(x0, y0, x1, y1, edge);
    rect(x0 + 1, y0 + 1, x1 - 1, y1 - 1, fill);
}

static int tw(int f, const char* s, int track)
{
    uint32_t w = 0;
    int n = 0;
    for (; *s; s++, n++) w += k_faces[f]->g[glyph((unsigned char)*s)].adv8;
    return (int)((w + (uint32_t)(track * (n ? n - 1 : 0)) + 4u) >> 3);
}

static void tracked_at(int f, int x, int base, const char* s, uint32_t lut, int track)
{
    const ae_face_t* fc = k_faces[f];
    uint32_t pen = (uint32_t)x << 3;
    for (; *s; s++) {
        const ae_glyph_t* g = &fc->g[glyph((unsigned char)*s)];
        if (g->w) cmd_sprite((int)((pen + 4u) >> 3) + g->xoff, base + g->yoff, (g->w + 7) & ~7, g->h,
                             s_tex_face[f] + 8u * s_goff[f][glyph((unsigned char)*s)], lut);
        pen += g->adv8 + (uint32_t)track;
    }
}

/* the pen: face f, ink on paper bg; s_al, s_clip and s_track apply to this text only. Returns its width. */
static int tx(int f, const char* s, int x, int base, uint32_t ink, uint32_t bg)
{
    char b[104];
    int al = s_al, clip = s_clip, track = s_track, w;
    s_al = s_clip = s_track = 0;
    if (!s || !*s) return 0;
    if (clip > 0 && !track) s = fit(f, s, clip, b);
    w = tw(f, s, track);
    if (al == 1) x = x + 1 - w;
    else if (al == 2) x -= w / 2;
    tracked_at(f, x, base, s, lut_for(bg, ink), track);
    return w;
}

static void icon(int i, int x, int y, uint32_t lut)
{
    cmd_sprite(x, y, (k_icons[i]->w + 7) & ~7, k_icons[i]->h, s_tex_icon[i], lut);
}

/* the cursor bar: the overlays' bar, accent at 235 fading to 106 from the left, a 2 px stripe; its text's paper */
static uint32_t selbar(int x0, int y0, int x1, int y1)
{
    uint32_t l = mixc(c_ov(), C_ACC, 235), r = mixc(c_ov(), C_ACC, 106);
    int w = x1 - x0 + 1, n = (w + 15) / 16;
    for (int i = 0; i < n; i++) {
        int a = x0 + w * i / n, b = x0 + w * (i + 1) / n - 1;
        rect(a, y0, b, y1, mixc(l, r, (uint32_t)(256 * (2 * i + 1) / (2 * n))));
    }
    rect(x0, y0, x0 + 1, y1, C_HI);
    return mixc(l, r, 60);
}

static void tile(int x0, int y0, int x1, int y1)
{   /* the game's cover stand-in: the library's NO ART card */
    rect(x0, y0, x1, y1, 0x78788Cu);
    rect(x0 + 1, y0 + 1, x1 - 1, y1 - 1, 0x282830u);
}

static void thumb(int x0, int y0, int x1, int y1)
{   /* the game's cover fitted to the box, as onpaint.c on_thumb(); NO ART without one */
    int d;
    if (!s_cover) { tile(x0, y0, x1, y1); return; }
    if (s_cover_h > s_cover_w) { d = (x1 - x0 + 1 - (y1 - y0 + 1) * 16 / 25) / 2; x0 += d; x1 -= d; }
    else { d = (y1 - y0 - (x1 - x0)) / 2; y0 += d; y1 -= d; }
    cmd_scaled(x0, y0, x1, y1, s_cover, s_cover_w, s_cover_h);
}

static void cover(void)
{   /* the room's head, as onroomview.c room_cover() */
    if (!s_cover) { tile(12, 48, 43, 79); return; }
    if (s_cover_h > s_cover_w) cmd_scaled(12, 48, 41, 93, s_cover, s_cover_w, s_cover_h);
    else cmd_scaled(12, 52, 41, 81, s_cover, s_cover_w, s_cover_h);
}

static void chevron(int x, int base, uint32_t c)
{   /* the crumb's separator */
    static const int8_t k[5][2] = { { 0, -6 }, { 1, -5 }, { 2, -4 }, { 1, -3 }, { 0, -2 } };
    for (int i = 0; i < 5; i++) rect(x + k[i][0], base + k[i][1], x + k[i][0], base + k[i][1], c);
}

static int crumb(const char* a, const char* b)
{
    uint32_t bg = bgat(40);
    int w = tx(F_SMALL, a, 12, 45, C_DIM, bg);
    if (!b) return 12 + w;
    chevron(12 + w + 4, 45, C_DIM);
    return 12 + w + 11 + tx(F_SMALL, b, 12 + w + 11, 45, C_DIM, bg);
}

/* The version line on the crumb's row, right-aligned: the longest whole form that clears the crumb by 10 px, else none. */
static int ver_w(const char* s) { return tw(F_SMALL, s, 0); }

static void version_row(int crumb_end)
{
    const char* v = sb_ver_pick(s_ver_full, s_ver_mid, 299 - crumb_end, ver_w);
    if (!v) return;
    s_al = 1;
    tx(F_SMALL, v, 308, 45, C_DIM, bgat(40));
}

/* The lobby's: fixed just right of the crumb, whichever form fits before the status. */
static void version_lobby(int crumb_end, const char* status)
{
    const char* v = sb_ver_pick(s_ver_full, s_ver_mid, sb_ver_lobby_avail(crumb_end, status[0] ? ver_w(status) : 0), ver_w);
    if (v) tx(F_SMALL, v, crumb_end + 10, 45, C_DIM, bgat(40));
}

static void header(void)
{   /* the menu's: its logo, AETHER over ONLINE, the hairline under them */
    cmd_sprite(10, 8, LOGO_W, LOGO_H, s_tex_logo, lut_put(ae_at_mark.lut));
    icon(I_WORD, 57, 10, lut_ramp(bgat(14), C_TXT));
    icon(I_ONLINE, 57, 22, lut_ramp(bgat(26), C_TXT));
    for (int i = 0; i < 20; i++) {                   /* the accent peaks at x 110 */
        int a = 10 + 15 * i, x = a + 7;
        uint32_t t = x < 110 ? 100u + (uint32_t)(x - 10) : (uint32_t)(200 * (310 - x) / 200);
        rect(a, 33, a + 14, 33, mixc(bgat(33), C_ACC, t));
    }
}

static void chip(const char* game)
{   /* the status chip: In room, then the game */
    const char* t = "In room \x7F ";
    int w = tw(F_SMALL, t, 0) + tw(F_SMALL, game, 0), x0;
    uint32_t k = C_GRN, f;
    if (w > 100) w = 100;
    x0 = 266 - w - 20;
    f = mixc(bgat(18), BLACK, 110);
    rect(x0, 11, 266, 25, k);
    rect(x0 + 1, 12, 265, 24, f);
    rect(x0 + 6, 16, x0 + 10, 20, k);
    s_clip = 100;
    w = tx(F_SMALL, t, x0 + 14, 22, mixc(k, 0xFFFFFFu, 150), f);
    s_clip = 100 - w;
    tx(F_SMALL, game, x0 + 14 + w, 22, mixc(k, 0xFFFFFFu, 150), f);
}

#ifdef SB_LOBBY_DISC
static int key_badge(char key, int x, uint32_t fill, uint32_t ink);
#endif

static void hintbar(const panel_hint_t* h, int n)
{
    static const int8_t k_icon[8] = { I_A, I_B, I_C, I_X, I_Y, -1, -1, I_ST };
    uint32_t band = mixc(bgat(213), BLACK, 190);
    int tot = 0, gap, x = 8;
    rect(0, 199, 319, 217, band);
    for (int i = 0; i < n; i++) {
        int ic = k_icon[h[i].key & 7];
        tot += (ic >= 0 ? k_icons[ic]->w : 12) + 4 + tw(F_SMALL, h[i].label, 0);
    }
    gap = n > 1 ? (296 - tot) / (n - 1) : 0;
    gap = gap > 16 ? 16 : gap < 4 ? 4 : gap;
    for (int i = 0; i < n; i++) {
        int ic = k_icon[h[i].key & 7], tone = h[i].tone;
        uint32_t fill = tone == PANEL_TONE_GREEN ? C_GRN : tone == PANEL_TONE_RED ? C_RED :
                        tone == PANEL_TONE_DIM ? mixc(band, C_DIM, 120) : C_LIT;
        uint32_t ink = tone == PANEL_TONE_GREEN ? 0x06301Bu : tone == PANEL_TONE_RED ? 0x3A0B06u :
                       tone == PANEL_TONE_DIM ? band : 0x0A1A4Du;
        if (ic >= 0) {
            uint16_t t[16];
            t[0] = 0;
            for (uint32_t k = 1; k < 16; k++)
                t[k] = c555(k <= 8 ? mixc(band, fill, k * 256u / 8u) : mixc(fill, ink, (k - 8u) * 256u / 7u));
            icon(ic, x, 203, lut_put(t));
            x += k_icons[ic]->w + 4;
        }
#ifdef SB_LOBBY_DISC
        else x += key_badge("ABCXYZRS"[h[i].key & 7], x, fill, ink);
#endif
        x += tx(F_SMALL, h[i].label, x, 212, C_LIT, band) + gap;
    }
}

/* ping bars: <= 150 ms 3 green, <= 250 ms 2 amber, else 1 red; dim while unknown; then the ms or "--" */
static int known(uint16_t ms) { return ms && ms != SB_PING_NONE; }
#define CHIP_PAD 11                                 /* "IN ROOM 10 / 16" and SAVE end 2 px before ROOM */

static void num(char* o, unsigned v)
{
    char d[6];
    int n = 0;
    do d[n++] = (char)('0' + v % 10u); while ((v /= 10u) && n < 5);
    o += strlen(o);
    while (n) *o++ = d[--n];
    *o = '\0';
}

/* A ping's column: wider by the digits past two, so its bars, the dot and the name make room for them. */
static int ping_w(uint16_t ms)
{
    int n = !known(ms) || ms < 100 ? 2 : ms < 1000 ? 3 : 4;
    return A_PING_W + tw(F_SMALL, &"0000"[4 - n], 0) - tw(F_SMALL, "00", 0);
}

static void number(char* o, uint16_t ms) { o[0] = '\0'; num(o, ms > 9999u ? 9999u : ms); }

static int two_columns(const panel_lroom_t* r) { return r->seats > 5; }

/* How a player is connected (SB_CONN_*), a small framed tag that ends at x1: the px it takes, 0 for an unknown one. */
static const char* conn_text(uint8_t v)
{
    static const char* const k_conn[] = { 0, "14k", "WiFi", "MSTR", "EMU" };
    return v == (SB_CONN_MODEM | SB_CONN_FAST) ? "28k" : v < 5u ? k_conn[v] : 0;
}
static int conn_w(uint8_t v) { return conn_text(v) ? tw(F_SMALL, conn_text(v), 0) + 5 : 0; }
static int conn_tag(uint8_t v, int x1, int base, uint32_t k, uint32_t bg)
{
    int w = conn_w(v);
    if (!w) return 0;
    rect(x1 - w + 1, base - 9, x1, base + 2, mixc(bg, k, 110));
    rect(x1 - w + 2, base - 8, x1 - 1, base + 1, bg);
    s_al = 1;
    tx(F_SMALL, conn_text(v), x1 - 2, base, k, bg);
    return w;
}
static uint32_t way_ink(uint16_t ms) { return !known(ms) ? C_DIM : ms <= WAY_GOOD ? C_GRN : ms <= WAY_FAIR ? C_AMB : C_RED; }

/* A seat of two columns from 100 ms on: the number alone, in its bars' colour, and the name has the bars' place. */
static int bare(const panel_lroom_t* r, const panel_lseat_t* c)
{
    return two_columns(r) && c->taken && !conn_text(c->conn) && known(c->ping) && c->ping >= 100;
}

/* A seat's column at its right end; the dot's place is before it, with a dot or not. */
static int seat_w(const panel_lroom_t* r, const panel_lseat_t* c)
{
    char t[8];
    if (two_columns(r) && c->taken && conn_text(c->conn)) return conn_w(c->conn) - 5;    /* its text, in the way's colour */
    if (!bare(r, c)) return ping_w(c->taken ? c->ping : SB_PING_NONE) - (two_columns(r) ? 2 : 0);
    number(t, c->ping);
    return tw(F_SMALL, t, 0) + 2;
}

static int seat_number(const panel_lroom_t* r, const panel_lseat_t* c, int x1, int base, uint32_t bg)
{
    char t[8];
    if (!bare(r, c)) return 0;
    number(t, c->ping);
    s_al = 1;
    tx(F_SMALL, t, x1 - 2, base, c->ping <= WAY_GOOD ? C_GRN : c->ping <= WAY_FAIR ? C_AMB : C_RED, bg);
    return 1;
}

static uint32_t s_bar_ink;                               /* the number's ink on the cursor's bar, where dim is lost */
/* w: the column's width */
static void ping_col2(int x1, int y0, int y1, uint16_t ms, uint32_t bg, int w)
{
    int yb = y1 - (y1 - y0 > 11 ? 3 : 1), xb = x1 - w + 2, n = ms <= WAY_GOOD ? 3 : ms <= WAY_FAIR ? 2 : 1;
    uint32_t k = n == 3 ? C_GRN : n == 2 ? C_AMB : C_RED;
    char t[6];
    int len = 0;
    for (int i = 0; i < 3; i++)
        rect(xb + 3 * i, yb - 3 - 2 * i, xb + 3 * i + 1, yb, known(ms) ? (i < n ? k : mixc(bg, C_DIM, 90)) : mixc(bg, C_DIM, 70));
    if (known(ms)) {
        char d[6];
        int m = 0;
        unsigned v = ms > 9999u ? 9999u : ms;
        do d[m++] = (char)('0' + v % 10u); while ((v /= 10u) && m < 5);
        while (m) t[len++] = d[--m];
    } else {
        t[len++] = '-';
        t[len++] = '-';
    }
    t[len] = '\0';
    s_al = 1;
    tx(F_SMALL, t, x1 - 2, (y0 + y1) / 2 + 5, s_bar_ink ? s_bar_ink : C_DIM, bg);
}

static void chiplet(const char* k, const char* v, int* x, int y)
{
    int w = tw(F_SMALL, k, 0) + tw(F_SMALL, v, 0) + CHIP_PAD;
    uint32_t f = mixc(bgat(y + 7), BLACK, 120);
    rect(*x, y, *x + w, y + 14, f);
    tx(F_SMALL, k, *x + 4, y + 11, C_HI, f);
    s_al = 1;
    tx(F_SMALL, v, *x + w - 3, y + 11, C_TXT, f);
    *x += w + 3;
}

static void setting(const panel_lroom_t* r, int cur, const char* k, const char* v, int y)
{
    uint32_t f;
    int on = r->is_host && r->cur == cur;
    if (on) f = selbar(200, y, 308, y + 10);
    else rect(200, y, 308, y + 10, f = mixc(bgat(y + 7), BLACK, 120));
    tx(F_SMALL, k, 204, y + 8, on ? C_TXT : C_HI, f);
    s_al = 1;
    tx(F_SMALL, v, 304, y + 8, C_TXT, f);
}

static const uint32_t k_dot[] = { 0, 0, C_GOLD, C_GRN, C_AMB, C_DIM };

static void seat_cell(const panel_lroom_t* r, int s, int x0, int y0, int x1, int y1, int sel)
{
    const panel_lseat_t* c = &r->seat[s - 1];
    uint32_t bg = mixc(bgat(y0 + 4), C_HI, c->taken ? 34 : 10);
    char p[24];
    int mid = (y0 + y1) / 2, w = seat_w(r, c), two = two_columns(r), near = two && !bare(r, c);
    if (sel) bg = selbar(x0, y0, x1, y1);
    else rect(x0, y0, x1, y1, bg);
    p[0] = 'P';
    p[1] = (char)(s >= 10 ? '0' + s / 10 : '0' + s);
    p[2] = s >= 10 ? (char)('0' + s % 10) : ' ';
    p[3] = ' ';
    p[4] = s >= 10 ? '\0' : ' ';
    p[5] = '\0';
    strcat(p, c->taken ? c->name : "Open");
    x0 += 4 - two;
    s_clip = x1 - x0 - w - (near ? (conn_text(c->conn) ? 3 : 5) : 8) - (!two && conn_w(c->conn) ? conn_w(c->conn) + 3 : 0);              /* near: "P1   RUDGER", the dot and the bars, a pixel apart */
    tx(F_SMALL, p, x0, mid + 5, !c->taken ? C_DIM : c->mine && !sel ? C_PALE : C_TXT, bg);
    if (!c->taken) return;
    if (c->dot > PANEL_DOT_PLAIN) rect(x1 - w - 5 + near, mid - 2, x1 - w - 2 + near, mid + 1, k_dot[c->dot]);
    if (two && conn_text(c->conn)) {                     /* no room for a frame beside six letters */
        s_al = 1;
        tx(F_SMALL, conn_text(c->conn), x1, mid + 5, sel ? C_TXT : way_ink(c->ping), bg);
        return;
    }
    if (!two) (void)conn_tag(c->conn, x1 - w - 8, mid + 5, sel ? C_TXT : C_DIM, bg);
    if (seat_number(r, c, x1, mid + 5, bg)) return;
    s_bar_ink = sel ? C_TXT : 0;
    ping_col2(x1, y0, y1, c->ping, bg, w);
    s_bar_ink = 0;
}

static void eye(int x, int y, uint32_t f)
{
    rect(x, y + 1, x + 6, y + 3, mixc(f, C_LIT, 210));
    rect(x + 2, y, x + 4, y + 4, mixc(f, BLACK, 150));
}

static void member_row(const panel_lplace_t* m, int k, int x, int y, int w, int sel)
{
    int e = m->group == PANEL_LG_WATCH ? 11 : 0;
    uint32_t f = c_box();
    char t[24];
    if (sel) f = selbar(x, y, x + w, y + 9);
    else if (m->group == PANEL_LG_NEXT) rect(x, y, x + w, y + 9, f = mixc(f, C_ACC, k ? 46 : 96));
    if (e) eye(x + 3, y + 2, f);
    t[0] = '\0';
    if (m->group == PANEL_LG_NEXT) {
        t[0] = (char)('1' + k % 9);
        t[1] = '\0';
        strcat(t, "   ");
    }
    strcat(t, m->name);
    s_clip = w - 4 - e - ping_w(m->ping) - 1;
    tx(F_SMALL, t, x + 4 + e, y + 9, sel || m->group == PANEL_LG_NEXT ? C_TXT : C_LIT, f);
    ping_col2(x + w, y, y + 9, m->ping, f, ping_w(m->ping));
}

static void caption(const char* s, int x, int base)
{   /* the boards' spaced capitals */
    s_track = 8;
    tx(F_SMALL, s, x, base, C_HI, c_box());
}

/* The end of s that a cut keeps, for its number: " needs 2 players", " (45 s)". NULL: s fits w, or has none. */
static const char* kept_end(const char* s, int w)
{
    const char* end = strstr(s, " needs ");
    if (!end && s[0] && s[strlen(s) - 1u] == ')') end = strrchr(s, '(');
    if (end && end > s && end[-1] == ' ') end--;
    return end && end > s && end - s < 104 && tw(F_SMALL, s, 0) > w && tw(F_SMALL, end, 0) < w ? end : 0;
}

/* One line of at most w px, from x or (right) up to x. */
static void end_line(const char* s, int x, int base, int w, int right, uint32_t ink)
{
    const char* end = kept_end(s, w);
    uint32_t bg = bgat(base - 5);
    if (end) {
        char a[104];
        int ew = tw(F_SMALL, end, 0);
        memcpy(a, s, (size_t)(end - s));
        a[end - s] = '\0';
        s_al = right;
        s_clip = w - ew;
        ew = tx(F_SMALL, a, right ? x - ew : x, base, ink, bg);
        s = end;
        if (!right) { x += ew; w -= ew; }
    }
    s_al = right;
    s_clip = w;
    tx(F_SMALL, s, x, base, ink, bg);
}

static void room_news(const char* s) { end_line(s, 50, 93, 146, 0, C_AMB); }

#ifdef SB_LOBBY_DISC
#include "../lobby/pages.h"
#endif

/* The note in the middle of the page's own ground. */
static void page_note(int base)
{
    s_al = 2;
    tx(F_SMALL, s_note, 160, base, C_AMB, bgat(base - 4));
}

static void dialog(const panel_lroom_t* r)
{
#ifdef SB_LOBBY_DISC
    if (r->dl == PANEL_LDL_START) { start_dialog(r); return; }
#endif
    uint32_t f = c_ov(), edge = mixc(f, C_HI, 140);
    int y = 67;
    if (r->dl == PANEL_LDL_ACTS) {
        int x = r->dl_line[0] ? 50 : 90, w = r->dl_line[0] ? 200 : 130;     /* a question with a line under its title: the wide box */
        if (r->dl_line[0]) y += 15;
        box(x, 57, 320 - x, y + 22 + 16 * r->n_opt, f, edge);     /* four rows need the last 6 */
        s_clip = w;
        tx(F_TITLE, r->dl_title, x + 10, 80, C_TXT, f);
        if (r->dl_line[0]) { s_clip = w; tx(F_SMALL, r->dl_line, x + 10, 94, C_PALE, f); }
        for (int i = 0; i < r->n_opt; i++) {
            int yy = y + 20 + 16 * i;
            uint32_t bf = i == r->dl_sel ? selbar(x + 6, yy, 314 - x, yy + 13) : f;
            tx(F_SMALL, r->opt[i], x + 12, yy + 11, i == r->dl_sel ? C_TXT : C_LIT, bf);
        }
        return;
    }
    if (r->dl == PANEL_LDL_COUNT) {
        box(50, 57, 270, 57 + 82, f, edge);
        s_clip = 200;
        tx(F_TITLE, r->game, 60, y + 13, C_TXT, f);
        tx(F_SMALL, r->dl_line, 60, y + 29, C_HI, f);
        s_clip = 200;
        tx(F_SMALL, r->count[0], 60, y + 44, C_PALE, f);
        s_clip = 200;
        tx(F_SMALL, r->count[1], 60, y + 56, C_PALE, f);
        if (r->watching) tx(F_SMALL, "You're watching", 60, y + 68, C_LIT, f);
        return;
    }
    box(50, 57, 270, 57 + 54 + (r->dl_line[0] ? 15 : 0), f, edge);
    tx(F_TITLE, r->dl_title, 60, y + 13, C_TXT, f);
    y += 18;
    if (r->dl_line[0]) { s_clip = 200; tx(F_SMALL, r->dl_line, 60, y + 11, C_PALE, f); y += 15; }
    for (int i = 0, x = 60; i < r->n_opt && i < 2; i++) {   /* the highlighted one filled, the other edged */
        int w = tw(F_SMALL, r->opt[i], 0) + 16, on = i == r->dl_sel;
        uint32_t bf = on ? C_ACC : f;
        rect(x, y + 2, x + w, y + 16, on ? bf : mixc(f, C_HI, 90));
        if (!on) rect(x + 1, y + 3, x + w - 1, y + 15, f);
        tx(F_SMALL, r->opt[i], x + 8, y + 13, on ? C_TXT : C_LIT, bf);
        x += w + 5;
    }
}

static void list_begin(void)
{
#ifndef SB_TWO_LISTS
    uint32_t n = 0;
    while (!(VDP1_EDSR & 2u) && ++n < 400000u) {}       /* the field's draw ends before the list is rewritten */
    s_on = 0;
    s_blank = 0;
    s_dot_y = 0;
    if (s_live) { s_fade = 256u; s_fade_dir = 0; }
    offset(256);
    saturn_vdp1_hw_write_header((volatile uint16_t*)VDP1_VRAM, 320, 224);
    s_slot = SATURN_VDP1_HW_OWNED_FIRST_SLOT;
    s_luts = 0;
#else
    list_open();
#endif
    s_nlc = 0;
    s_al = s_clip = s_track = 0;
}

static void list_end(void)
{
#ifndef SB_TWO_LISTS
    saturn_vdp1_hw_write_end((volatile uint16_t*)VDP1_VRAM, s_slot);
    s_on = 1;
#else
    list_show(1);
#endif
}

static void end_lroom(void)
{
    const panel_lroom_t* r = &s_lr;
    static const char* const k_grp[3] = { "NEXT UP", "WATCHING", "INVITED" };
    static const char* const k_dm[4] = { "Adaptive", "Fixed", "At breaks", "Per player" };
    char t[48], in[12];
    int seats = r->seats, cols = seats > 5 ? 2 : 1, rows = (seats + cols - 1) / cols, pitch, cw, n[3] = { 0, 0, 0 }, wr[3];
    list_begin();
    header();
    chip(r->game);
    hintbar(r->hint, r->n_hint);
    if (r->dl) {                                         /* a dialog stands alone over the body, as Aether's */
        dialog(r);
        page_note(190);
        version_row(12);
        list_end();
        return;
    }
    strcpy(t, r->host);
    strcat(t, "'s room");
    version_row(crumb("Online", t));
#ifndef SB_LOBBY_DISC
    cover();
#else
    game_mark(r->game, 12, 52, 32);
#endif
    s_clip = 250;
    tx(F_TITLE, r->game, 50, 61, C_TXT, bgat(54));
    in[0] = '\0';
    num(in, r->in_room);
    strcat(in, " / 16");
    int cx = 50;
    chiplet("IN ROOM", in, &cx, 65);
    if (r->in_room > 1) chiplet("SAVE", "Host's", &cx, 65);
    setting(r, PANEL_LC_PRIV, "ROOM", r->priv ? "Private" : "Public", 65);
    if (r->dmode < 4) setting(r, PANEL_LC_DELAY, "DELAY", k_dm[r->dmode], 76);
    if (r->limits) {
        char ms[12] = "Off";
        if (r->ping_max) { number(ms, r->ping_max); strcat(ms, " ms"); }
        setting(r, PANEL_LC_PINGS, "PING LIMIT", ms, 87);
    }
    if (r->news[0]) {
        room_news(r->news);
    } else if (r->you[0]) {
        cx = 50;
        chiplet("YOU", r->you, &cx, 81);
    }
    for (int i = 0; i < r->n_place; i++) n[r->place[i].group]++;
    box(12, 99, 196, 196, c_box(), c_edge());
    box(200, 99, 308, 196, c_box(), c_edge());
    pitch = rows ? 79 / rows : 16;
    if (pitch > 16) pitch = 16;
    cw = (193 - 16 + 3) / cols;
    for (int s = 1; s <= seats; s++) {
        int x = 16 + (s - 1) % cols * cw, y = 114 + (s - 1) / cols * pitch;
        seat_cell(r, s, x, y, x + cw - (cols == 2 ? 3 : 4), y + pitch - 2, r->cur == PANEL_LC_SEAT && r->cur_arg == s - 1);
    }
    if (s_note && rows < 4) {                            /* under the seats: every game with this line has at most three */
        char l[2][104];
        int k = wrap(F_SMALL, s_note, 130, l, 2);
        for (int i = 0; i < k; i++) tx(F_SMALL, l[i], 18, 181 + 11 * i, C_AMB, c_box());
    }
    if (r->wait) {                                       /* the waiting area's button */
        uint32_t f;
        if (r->cur == PANEL_LC_WAIT) f = selbar(204, 102, 304, 113);
        else rect(204, 102, 304, 113, f = mixc(c_box(), C_HI, 34));
        s_al = 2;
        tx(F_SMALL, r->wait, 254, 111, C_TXT, f);
    }
    wr[0] = n[2] ? 1 : 2; wr[1] = n[2] ? 1 : 2; wr[2] = 1;
    if (!n[0]) { wr[1] += wr[0]; wr[0] = 0; }
    if (!n[1]) { wr[2 - !n[2]] += wr[1]; wr[1] = 0; }
    for (int g = 0, k0 = 0, y = 117; g < 3; k0 += n[g++]) {
        if (!n[g]) continue;
        int sel = r->cur == PANEL_LC_PLACE && r->cur_arg >= k0 && r->cur_arg < k0 + n[g] ? r->cur_arg - k0 : -1;
        int first = sel >= wr[g] ? sel - wr[g] + 1 : 0;
        strcpy(t, k_grp[g]);
        strcat(t, " ");
        num(t, (unsigned)n[g]);
        caption(t, 204, y + 9);
        for (int j = 0; j < wr[g] && first + j < n[g]; j++)
            member_row(&r->place[k0 + first + j], first + j, 204, y + 12 + 11 * j, 100, first + j == sel);
        y += 15 + 11 * wr[g];
    }
    if (!n[0] && !n[1] && !n[2]) tx(F_SMALL, "No one waiting", 206, 127, C_DIM, c_box());
    strcpy(t, "PLAYERS ");
    num(t, r->players);
    strcat(t, " / ");
    num(t, (unsigned)seats);
    caption(t, 18, 110);
    list_end();
}

/* the name keyboard: the field in the title face, the rows 1-0 A-J K-T U-Z _, then < > Delete Done */
#define KEY_TR 96
static int key_x(const char* row, int c)
{
    char p[11];
    memcpy(p, row, (size_t)c);
    p[c] = '\0';
    return c ? 68 + tw(F_SMALL, p, KEY_TR) + KEY_TR / 8 : 68;
}

static void end_lname(void)
{
    static const char* const k_cap[4] = { "<", ">", "Delete", "Done" };
    static const uint8_t k_c0[5] = { 0, 1, 2, 6, 10 };
    const panel_lname_t* v = &s_ln;
    uint32_t nb = mixc(bgat(160), BLACK, 170);
    char p[13];
    int x, up = s_note ? 6 : 0;                          /* with the note under the keys: 2 px less a row */
    list_begin();
    header();
    hintbar(v->hint, v->n_hint);
    version_row(crumb(v->crumb, 0));
    tx(F_TITLE, v->title, 50, 58, C_TXT, bgat(50));
    box(50, 64, 270, 87, nb, C_HI);
    s_track = 16;
    tx(F_TITLE, v->edit, 57, 82, C_TXT, nb);
    memcpy(p, v->edit, v->cur);
    p[v->cur] = '\0';
    x = 57 + (v->cur ? tw(F_TITLE, p, 16) + 2 : 0);
    rect(x, 68, x + 1, 84, C_HI);
    box(50, 91, 270, up ? 184 : 191, nb, c_edge());
    page_note(195);
    for (int r = 0; r < 4; r++) {
        int k0 = r * 10, n = r < 3 ? 10 : 7, base = 108 + (18 - up / 3) * r;
        char row[11];
        memcpy(row, panel_keys + k0, (size_t)n);
        row[n] = '\0';
        if (v->key >= k0 && v->key < k0 + n) {          /* the ring: its edge, then the panel's fill inside */
            char g[2] = { row[v->key - k0], 0 };
            x = key_x(row, v->key - k0);
            rect(x - 5, base - 12, x + tw(F_SMALL, g, 0) + 4, base + 4, C_HI);
            rect(x - 4, base - 11, x + tw(F_SMALL, g, 0) + 3, base + 3, nb);
        }
        s_track = KEY_TR;
        tx(F_SMALL, row, 68, base, C_TXT, nb);
    }
    for (int r = 0; r < 4; r++) {
        int x0 = key_x(panel_keys, k_c0[r]) - 5, x1 = key_x(panel_keys, k_c0[r + 1]) - 9, on = v->key == PANEL_KEY_LT + r;
        uint32_t f = on ? C_ACC : nb;
        rect(x0, 168 - up, x1, 186 - up, on ? f : mixc(nb, C_HI, 90));
        if (!on) rect(x0 + 1, 169 - up, x1 - 1, 185 - up, nb);
        s_al = 2;
        tx(F_SMALL, k_cap[r], (x0 + x1) / 2, 181 - up, r == 3 && !v->valid ? C_DIM : C_TXT, f);
    }
    list_end();
}

/* a square of fill with one character centred: a player's initial, New room's "+" (onpaint.c on_letter) */
static void letter(const char* s, int x, int y, int d, uint32_t fill)
{
    char t[2];
    t[0] = s[0];
    t[1] = '\0';
    rect(x, y, x + d - 1, y + d - 1, fill);
    s_al = 2;
    tx(F_SMALL, t, x + d / 2, y + d / 2 + 4, C_TXT, fill);
}

/* onsignal.c on_ping_bars: 3 bars, none while the ping is unknown */
static void bars(int x, int yb, uint16_t ms, uint32_t bg)
{
    int n = ms <= WAY_GOOD ? 3 : ms <= WAY_FAIR ? 2 : 1;
    uint32_t k = n == 3 ? C_GRN : n == 2 ? C_AMB : C_RED;
    if (!known(ms)) return;
    for (int i = 0; i < 3; i++) rect(x + 3 * i, yb - 3 - 2 * i, x + 3 * i + 1, yb, i < n ? k : mixc(bg, C_DIM, 90));
}

static int top_of(int sel, int vis) { return sel >= vis ? sel - vis + 1 : 0; }

/* A Lite disc's lobby as onlobby.c: ROOMS (New room, then this disc's rooms with the cover) and IN THE LOBBY;
 * the panel's More row in the menu's classic-link bar; a room's join choice as the room's dialog over it. */
static void end_llobby(void)
{
    const panel_llobby_t* l = &s_ll;
    char t[48];
    int first = l->can_create ? 0 : 1, n = l->nr + 1, sel, top;
    list_begin();
    header();
    {   /* the status chip: Online, then the players */
        uint32_t k = C_GRN, f;
        strcpy(t, "Online \x7F ");
        num(t, l->online);
        int w = tw(F_SMALL, t, 0), x0 = 266 - w - 20;
        f = mixc(bgat(18), BLACK, 110);
        rect(x0, 11, 266, 25, k);
        rect(x0 + 1, 12, 265, 24, f);
        rect(x0 + 6, 16, x0 + 10, 20, k);
        tx(F_SMALL, t, x0 + 14, 22, mixc(k, 0xFFFFFFu, 150), f);
    }
    hintbar(l->hint, l->n_hint);
    version_lobby(crumb("Online", "Lobby"), l->status);
    end_line(l->status, 308, 45, 170, 1, C_DIM);
    box(12, 48, 178, 170, c_box(), c_edge());
    box(191, 48, 308, 170, c_box(), l->cur == PANEL_LL_PLAYERS && !l->dl ? C_ACC : c_edge());
    strcpy(t, "ROOMS \x7F ");
    num(t, l->nr);
    caption(t, 18, 59);
    strcpy(t, "IN THE LOBBY \x7F ");
    num(t, l->np);
    caption(t, 197, 59);
    sel = l->cur == PANEL_LL_NEW ? 0 : l->cur == PANEL_LL_ROOM ? l->cur_arg + 1 : -1;
    top = sel >= first ? top_of(sel - first, 4) + first : first;
    for (int i = top; i < n && i < top + 4; i++) {
        int y = 63 + 26 * (i - top), on = i == sel;
        uint32_t bg = on ? selbar(14, y, 176, y + 24) : c_box();
        if (!i) {
            letter("+", 18, y + 6, 13, mixc(bg, C_ACC, 120));
            tx(F_BODY, "New room", 36, y + 16, on ? C_TXT : C_LIT, bg);
            continue;
        }
        const panel_llroom_t* r = &l->room[i - 1];
#ifndef SB_LOBBY_DISC
        thumb(18, y + 4, 30, y + 20);
#else
        game_mark(l->disc.game[i - 1], 18, y + 6, 13);
#endif
        bars(164, y + 11, r->ping, bg);
        int tag = conn_tag(r->conn, 174, y + 22, on ? C_TXT : C_DIM, bg);                        /* the host's */
        s_clip = 120;
#ifndef SB_LOBBY_DISC
        tx(F_BODY, l->game, 36, y + 11, on ? C_TXT : C_LIT, bg);
#else
        tx(F_BODY, l->disc.game[i - 1], 36, y + 11, on ? C_TXT : C_LIT, bg);
#endif
        strcpy(t, r->priv ? "Private" : r->host);
        strcat(t, r->seats > 9 && tw(F_SMALL, t, 0) > 94 ? " " : " \x7F ");     /* "10/10" clear of the bars */
        num(t, r->n);
        if (r->seats) { strcat(t, "/"); num(t, r->seats); }
        else strcat(t, " in room");
        if (r->playing) strcat(t, " \x7F playing");
        s_clip = tag ? 174 - tag - 3 - 36 : 136;
        tx(F_SMALL, t, 36, y + 22, on ? C_LIT : C_DIM, bg);
    }
    for (int j = 0; j < l->np && j < 6; j++) {
        int y = 63 + 17 * j;
        letter(l->peer[j].name, 197, y + 3, 10, C_ACC);
        bars(294, y + 12, l->peer[j].ping, c_box());
        int tag = conn_tag(l->peer[j].conn, 290, y + 12, C_DIM, c_box());
        s_clip = tag ? 290 - tag - 3 - 212 : 76;
        tx(F_BODY, l->peer[j].name, 212, y + 12, C_LIT, c_box());
    }
    if (l->more[0]) {   /* the classic link's bar: the panel's More row */
        int on = l->cur == PANEL_LL_MORE && !l->dl;
        uint32_t lf = on ? mixc(c_box(), C_ACC, 150) : c_box();
        int base = s_note ? 183 : 188;                   /* a lower bar, and the note under it */
        box(12, s_note ? 172 : 175, 308, s_note ? 185 : 194, lf, on ? C_HI : c_edge());
        s_clip = 220;
        tx(F_BODY, l->more, 20, base, C_TXT, lf);
        s_al = 1;
        tx(F_BODY, "Open", 300, base, C_HI, lf);
    }
    page_note(195);
#ifdef SB_LOBBY_DISC
    if (l->dl) { join_dialog(l); list_end(); return; }
#endif
    if (l->dl) {
        uint32_t f = c_ov(), edge = mixc(f, C_HI, 140);
        int x = l->dl_seats ? 84 : 90, y = l->dl_seats ? 79 : 67;      /* its longest: "Seats 10/10: Play waits in line" */
        box(x, 57, 320 - x, y + 22 + 16 * l->n_opt, f, edge);
        s_clip = 310 - 2 * x;
        tx(F_TITLE, l->dl_title, x + 10, 80, C_TXT, f);
        if (l->dl_seats) { s_clip = 310 - 2 * x; tx(F_SMALL, l->dl_seats, x + 10, 92, C_PALE, f); }
        for (int i = 0; i < l->n_opt; i++) {
            int yy = y + 20 + 16 * i;
            uint32_t bf = i == l->dl_sel ? selbar(x + 6, yy, 314 - x, yy + 13) : f;
            tx(F_SMALL, l->opt[i], x + 12, yy + 11, i == l->dl_sel ? C_TXT : C_LIT, bf);
        }
    }
    list_end();
}

static char s_lgame[40];
static void d_llobby(void* u, const panel_llobby_t* l)
{
    (void)u;
    s_ll = *l;
    pretty(l->game ? l->game : "", s_lgame, sizeof(s_lgame));
    s_ll.game = s_lgame;
    s_llobby = 1;
}

static void d_lroom(void* u, const panel_lroom_t* r)
{
    (void)u;
    s_lr = *r;
    pretty(r->game ? r->game : "", s_lgame, sizeof(s_lgame));
    s_lr.game = s_lgame;
    s_lroom = 1;
}
static void d_lname(void* u, const panel_lname_t* n) { (void)u; s_ln = *n; s_lname = 1; }

static void d_end(void* u)
{
    (void)u;
#ifdef SB_LOBBY_DISC
    if (s_lpage) { s_lpage = 0; end_lpage(); return; }
#endif
    if (s_has_card) end_card();
    else if (s_lroom) end_lroom();
    else if (s_llobby) end_llobby();
    else if (s_lname) end_lname();
    else if (s_is_room) end_room();
    else end_list();
}

const panel_draw_t screen_ops = { 0, d_begin, d_window, d_text, d_list, d_end, d_card, d_room, d_lroom, d_lname,
                                   d_llobby, d_note,
#ifdef SB_LOBBY_DISC
                                   d_lpage,
#endif
};
