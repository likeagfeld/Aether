/* menu/pop/popaint.h -- what every popup is drawn with, see popaint.c. BSD-3-Clause. */
#ifndef OM_POPAINT_H
#define OM_POPAINT_H
#include <stdint.h>
#include "pabout.h"
#include "pdraw.h"
#include "pgeom.h"
#include "uifont.h"
#include "uitext.h"
#include "uiview.h"

#define BOX(i) (&om_pd_box[i])

/* Z: in front of every band the menu uses (uiview.h: Z_RC 143 is its frontmost) */
enum { Z_POP_CLIP = 141, Z_POP_BODY = 140, Z_POP_HEADER = 139, Z_POP_ORBIT = 138, Z_POP_BAR = 137, Z_POP_ICON = 136,
       Z_POP_TEXT = 135, Z_POP_MARQUEE = 128 };

/* the text slots, in VDP1 VRAM's saver range (pgeom.c om_pd_slots: which a popup has, and their widths) */
#define N_ROWS  OM_PD_NROW
#define N_SIDE  OM_PD_NSIDE
#define N_FOOT  OM_PD_NFOOT
typedef struct {
    om_ut label, title, meter, tab[3], row[N_ROWS], row_value[N_ROWS], side[N_SIDE], side_wide[OM_PD_NSMQ],
        foot[N_FOOT], badge[N_FOOT], message, star, up, down, typed;
    om_ut by, link, heading, about_row[OM_PA_ROWS];     /* About */
} pop_slots;
extern pop_slots g_slot;
extern om_style g_pop_style;                                /* the theme's colours */
extern uint32_t g_pop_fps;                              /* x100; 0: Animations Off, nothing scrolls */
extern uint16_t g_pop_vis;                              /* the frame's: 256 the texts are fully there, 0 not at all */
int pop_paint_open(const om_pop_req *req, int (*slots)(om_pd_slotfn make, void *ctx));   /* 0 or OM_E_FULL */
uint32_t pop_vram(uint32_t bytes);                      /* a texture after the slots; 0: no room */
void pop_paint_begin(uint16_t vis);                     /* a frame */

/* colours */
#define GREEN ((uint16_t)(0x8000u | (6u << 10) | (24u << 5) | 9u))   /* RGB555 (72, 196, 80) */
#define POP_BLACK 0x8000u
uint16_t pop_mix(uint16_t under, uint16_t over, uint32_t t);   /* t of 256 of over */
uint16_t pop_tint(uint16_t over, uint32_t t);           /* over the panel's colour */
uint16_t pop_header_bg(void);
uint16_t pop_bar_bg(void);

void pop_quad(int x0, int y0, int x1, int y1, uint16_t colour, int z);
/* clip_w > 0: cut with a fade there; right: x is the text's right edge */
void pop_text(om_ut *slot, int face, const char *s, int clip_w, uint16_t fg, uint16_t bg, int x, int base, int right);
void pop_spaced_text(om_ut *slot, const char *s, uint16_t fg, uint16_t bg, int x, int base);
static inline int pop_base(int y) { return y + 1 + om_face_small.asc; }   /* a small-face line whose box starts at y */
/* a line in x..x1: whole, and a marquee when wider (scroll: its own of g_scroll; z its own); with Animations Off, or
 * wider than the slot, cut with a fade at x1 */
enum { SCROLL_TITLE, SCROLL_ROW, SCROLL_SIDE = SCROLL_ROW + N_ROWS };
extern uint32_t g_scroll[2 + N_ROWS + OM_PD_NSMQ][2];
void pop_scroll_text(om_ut *slot, uint32_t scroll[2], int face, const char *s, int x, int x1, int base, uint16_t fg,
                     uint16_t bg, int z);

/* words put together; each returns the new end */
char *pop_cat(char *o, const char *s);
char *pop_cat_n(char *o, uint32_t n);
char *pop_cat_count(char *o, uint32_t n, const char *one, const char *many);   /* "1 save", "12 saves" */
char *pop_cat_max(char *o, const char *s, uint32_t max);        /* its first max bytes at most */
char *pop_cat_quoted(char *o, const char *s, uint32_t max);
const char *pop_keys(const char *tpl);                  /* pgeom.h om_pd_keys; one at a time: the buffer is shared */

/* an ellipse, tilted -17 degrees or level, and its comet, once round every 4 s; pmod OM_V1_CLIP: inside the clip set
 * before */
typedef struct { int cx, cy, rx, ry, tilted; uint16_t line, comet, under, pmod; int z, comet_z; } pop_orbit;
void pop_orbit_draw(const pop_orbit *orbit);

/* the panel and its parts */
void pop_panel_to(int header_y1);                       /* its header band down to there */
void pop_panel(void);
void pop_header(const om_pop_state *g, const char *label, const char *title);   /* title 0: the game's name */
void pop_meter(const char *words, uint32_t used, uint32_t total, uint16_t bar_colour);   /* total 0: no bar */
void pop_footer(int which);                             /* PF_* */
void pop_message(const char *words, uint16_t colour);   /* in the footer's place */
int pop_message_due(void);                              /* the last frame had no room for it yet: draw one more */

/* a list's rows */
typedef struct { int slot, y, sel; uint16_t bg; } pop_row;  /* bg: the colour under its text */
pop_row pop_row_bar(const om_pbox *list, int i, int item, int sel);   /* the i-th shown; its item keeps its slot when the list scrolls */
void pop_row_name(const pop_row *row, const char *s, int x, int x1, uint16_t fg);
void pop_row_value(const pop_row *row, const char *s, int x1, uint16_t fg);      /* it ends at x1 */
static inline uint16_t pop_row_ink(const pop_row *row) { return row->sel ? g_pop_style.txt : g_pop_style.row; }
void pop_note(const char *s, const om_pbox *list);      /* an empty list's */
void pop_scroll_thumb(const om_pbox *list, uint32_t top, uint32_t n, uint32_t shown);

/* the side panel's lines, one after another, never past its box */
typedef struct { const om_pbox *box; int y, n; } pop_side;
void pop_side_open(pop_side *side, int box);            /* PB_SIDE_*; its divider */
int pop_side_fits(const pop_side *side);                /* one more line */
void pop_side_title(pop_side *side, const char *s, uint16_t fg);
void pop_side_line(pop_side *side, const char *s, uint16_t fg);
void pop_side_wrap(pop_side *side, const char *s, uint16_t fg);   /* on two lines at most */
#endif
