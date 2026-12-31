/* menu/ui/uitext.h -- proportional anti-aliased text as VDP1 sprites. A slot is a texture and its own 16-colour LUT,
 * a ramp from the colour UNDER the text to the text's: VDP1 has no per-pixel alpha. BSD-3-Clause. */
#ifndef OM_UITEXT_H
#define OM_UITEXT_H
#include <stdint.h>
#include "uifont.h"
#include "v1.h"

typedef struct {
    uint32_t lut, tex;          /* VDP1 VRAM offsets */
    uint32_t blut;              /* 3 band LUTs (1/4, 2/4, 3/4 strength) for a marquee's faded edges; 0 = none */
    uint32_t key;               /* hash of face + string; 0 = nothing rasterised */
    uint16_t cap, h;            /* capacity: width (multiple of 8) and height in pixels */
    uint16_t w8, w;             /* the current texture width (multiple of 8) and the drawn width */
    uint16_t full_w;            /* the string's whole width (> w when it was cut to its clip width and faded) */
    uint16_t fg, bg, fade, c3;  /* LUT inputs last written (c3: the badge letter colour) */
    uint32_t whole_key;         /* the key without a clip width, when the whole text is in the texture; else 0 */
    uint32_t listed, taken;     /* the last command lists that draw it, and that om_ut_pick chose it for */
    uint32_t left_out;          /* the command list it is left out of: its new text could not be written yet */
    uint8_t face, asc, lut_ok, blut_ok;   /* blut_ok: the band LUTs match the main LUT (written on first marquee use) */
} om_ut;

/* the menu's work RAM lent to the Online screens (views/onpaint.c), whose own room (OM_LW_ONLINE_MAX) is full. It outlives
 * ONLINE.BIN's memory, which is cleared at each opening: the screens clear this then too */
#define OM_UT_LENT 32
extern om_ut om_ut_lent[OM_UT_LENT];

void om_ut_reset_pool(void);
uint32_t om_ut_pool_used(void);                         /* bytes of OM_VRAM_UI handed out */
/* swaps the pool's next byte and end with *pool / *end: om_ut_alloc hands out another range until swapped back
 * (the loading screen's slots, menu/src/ldtext.h) */
void om_ut_pool_swap(uint32_t *pool, uint32_t *end);
int om_ut_pool_cap(uint32_t end);                       /* no allocation past end from now on (OM_E_FULL if one is) */
int om_ut_alloc(om_ut *t, int cap, int h);              /* OM_E_FULL if the pool is out of room */
/* Rasterise s in face if anything changed: 1 done, 0 unchanged, -1 not now: the frame's raster time is spent, or the
 * texture is on screen in another width. This frame then draws no text there: ask again in the next one. clipw > 0: FADE, cut at clipw px; < 0: MARQUEE in a box of -clipw px; 0: FIT. Never an ellipsis */
#define OM_UT_FADE 12
int om_ut_text(om_ut *t, int face, const char *s, int clipw);
uint32_t om_ut_key(int face, const char *s, int clipw);
void om_ut_forget(om_ut *t);                            /* its texture was overwritten: written again at the next ask */
int om_ut_text_tracked(om_ut *t, int face, const char *s, int track8);   /* a FIT element, letter-spaced */
/* which of n slots to write s into: the one that has it already, else one that has been off screen the longest. No slot
 * twice in one frame */
om_ut *om_ut_pick(om_ut *slots, int n, int face, const char *s, int clipw, int track8);
/* Rasterisation is budgeted in time, not count. The view sets the frame's budget and asks in
 * priority order (selected row > details > visible rows > breadcrumb > prefetch); a request past it returns -1. */
void om_ut_budget_us(int32_t us);
int32_t om_ut_budget_left(void);
/* A double-buffered slot: text changes are rasterised into the back slot and swapped in when done. */
typedef struct { om_ut s[2]; uint8_t front; } om_ut2;
int om_ut2_alloc(om_ut2 *d, int cap, int h);
int om_ut2_text(om_ut2 *d, int face, const char *s, int clipw);
#define om_ut2_front(d) (&(d)->s[(d)->front])
/* Upload a 4 bpp icon once (it must fit the slot). */
void om_ut_icon(om_ut *t, const om_icon *ic);
/* A region flag in a 16x8 slot, and its LUT: the flag's palette faded toward bg by level (256 = full). */
void om_ut_flag(om_ut *t, const om_flag *f);
void om_ut_flag_colors(om_ut *t, const om_flag *f, uint16_t bg, uint16_t level256);
/* Text LUT: index i = mix(bg, fg, i/15), then dimmed toward bg by fade (256 = full text, 0 = all background). */
void om_ut_colors(om_ut *t, uint16_t fg, uint16_t bg, uint16_t fade256);
/* Badge LUT (uifont.py): 1..8 bg -> fill, 8..15 fill -> letter. */
void om_ut_badge_colors(om_ut *t, uint16_t bg, uint16_t fill, uint16_t letter);
/* Draw with the top-left at (x, y); om_ut_draw_base puts the baseline at `base` instead. */
/* t to draw in another text's colours (its LUTs), for this frame */
om_ut om_ut_in_colors_of(const om_ut *t, const om_ut *colors);
void om_ut_draw(const om_ut *t, int x, int y, uint16_t pmod, int z);
void om_ut_draw_base(const om_ut *t, int x, int base, uint16_t pmod, int z);
/* Draw inside x0..x1, baseline at `base`: fitting or fade-cut text plainly, left or right aligned (clipped at zclip
 * if pmod has OM_V1_CLIP); wider text as a marquee (off, period: menu/src/marquee.c), its clip at zclip (> z) */
void om_ut_draw_box(const om_ut *t, int x0, int x1, int base, int right, int32_t off, int32_t period, uint16_t pmod,
                    int zclip, int z);
/* A marquee: the text scrolled by off inside x0..x1 (clip rows y0..y1), copies every `period` px, clipped edges faded
 * by redrawing 4 px bands with weaker LUTs. All its parts share Z `z` and rely on submission order at equal Z */
void om_ut_marquee(const om_ut *t, int x, int x0, int x1, int y0, int y1, int base, int32_t off, int32_t period, int z);
/* Scaled into (x0,y0)-(x1,y1) inclusive: the favourite star's pop. */
void om_ut_draw_scaled(const om_ut *t, int x0, int y0, int x1, int y1, uint16_t pmod, int z);

/* Rasterisation timing (FRT, SH7604 hardware manual ch. 11): the last and the worst row, in us. */
uint32_t om_ut_last_us(void);
uint32_t om_ut_worst_us(void);
uint32_t om_ut_raster_count(void);
uint32_t om_ut_take_frame_us(void);                     /* rasterisation us since the last call (phase timing) */
uint16_t om_ut_frc(void);                               /* the FRT counter, for frame-cost measurements */
uint32_t om_ut_frc_us(uint16_t ticks);
#endif
