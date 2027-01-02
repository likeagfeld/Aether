/* menu/views/onpaint.h -- what every Aether Online screen is drawn with, see onpaint.c. BSD-3-Clause. */
#ifndef OM_ONPAINT_H
#define OM_ONPAINT_H
#include <stdint.h>
#include "uifont.h"
#include "uitext.h"
#include "uiview.h"

/* ONLINE.BIN's .bss2 (menu/app/online.ld), for large arrays; onnet.c's init zeroes it */
#ifdef __sh__
#define ON_SECOND_BSS __attribute__((section(".bss2,\"aw\",@nobits!")))
#else
#define ON_SECOND_BSS
#endif

#define DOT      " \xC2\xB7 "
#define ARROW    "\xE2\x80\xBA"
#define ELLIPSIS "\xE2\x80\xA6"

/* Z: in front of the menu (uiview.h Z_RC 143 is its frontmost); a dialog's layer 6 nearer (popups are never open with
 * an Online screen, so their band 141..128 is free), and in front of the connect screen's scene (istlscene.c: down to 126) there */
enum { Z_ON_BODY = 141, Z_ON_PANEL = 140, Z_ON_BAR = 139, Z_ON_DECO = 138, Z_ON_TEXT = 137 };
extern int g_layer;
#define DIALOG_LAYER 6
#define CONNECT_LAYER 20
#define LAYER(z) ((z) - g_layer)

/* colours, worked out once a frame */
enum { C_TEXT, C_ROW, C_DIM, C_ACCENT, C_ACCENT2, C_GREEN, C_AMBER, C_RED, C_LIGHT, C_PALE, C_PANEL, C_EDGE, C_DIALOG,
       C_COUNT };
extern uint16_t g_colour[C_COUNT];
#define ON_BLACK 0x8000u
#define ON_RGB(rrggbb) ((uint16_t)(0x8000u | (((rrggbb) >> 3) & 31u) << 10 | (((rrggbb) >> 11) & 31u) << 5 | \
                                   (((rrggbb) >> 19) & 31u)))
uint16_t on_backdrop(int x, int y);                     /* the theme background's colour there */

/* A frame begins: -1 there is no room for the text slots, 1 their textures are to be made again (as are the textures
 * another file keeps in VRAM), 0 all is as it was. selection: what a change of restarts the marquees */
int on_paint_begin(const om_style *style, uint16_t fade, uint32_t frame, uint32_t selection, int connecting);
extern uint32_t g_on_frame, g_on_fps;                   /* g_on_fps 0: nothing scrolls */
extern uint16_t g_text_fade;

/* text slots by width class */
enum { SLOT_TITLE, SLOT_WIDE, SLOT_MEDIUM, SLOT_SMALL, SLOT_CLASSES };
int on_small_slot(void);                                /* SLOT_SMALL while one is left, else SLOT_MEDIUM */

/* the next text's, each back to 0 once it is drawn: how it hangs on its x, its width cut, scrolling when cut */
enum { TEXT_LEFT, TEXT_RIGHT, TEXT_CENTRE };
extern uint8_t g_text_align, g_text_scroll;
extern int16_t g_text_max_w;
void on_pen(uint16_t ink, uint16_t paper);              /* the texts' colour from here, and what is under them */
int on_text(int class, const char *s, int x, int base);                                 /* returns the width drawn */
int on_text_face(int class, int face, const char *s, int x, int base, int spacing);     /* spacing: track8, 1 means 8 */
int on_caption(const char *s, int x, int base);         /* the boards' spaced capitals (ROOMS, PLAYERS ...) */
int on_text_w(const char *s);
void on_crumb(const char *a, const char *b);
/* a texture of the caller's with a colour table of these two for this frame: it takes no slot */
uint32_t on_colour_table(uint16_t ink, uint16_t paper);
void on_text_in_table(om_ut slot, int x, int base, uint32_t table);
om_ut *on_badge(int i, const om_icon *icon);            /* the button bar's i-th badge, holding icon */
const om_ut *on_digit(char c);                          /* a ping's '0' to '9' or '-' */

/* words put together; each returns the new end */
#define TITLE_SHOWN 64u                                 /* a title from the card is any length */
#define LINE_CAP    (TITLE_SHOWN + 40u)                 /* a line with one title, and the words around it */
char *on_cat(char *o, const char *s);
char *on_cat_max(char *o, const char *s, uint32_t n);   /* at most n bytes, never part of a character */

void on_rect(int x0, int y0, int x1, int y1, uint16_t col, int z);
void on_box(int x0, int y0, int x1, int y1, uint16_t fill, uint16_t edge);   /* a panel in its 1 px edge */
uint16_t on_cursor_bar(int x0, int y0, int x1, int y1);                      /* returns the colour under its text */
void on_scroll_mark(int x1, int y0, int y1, int top, int n, int shown);
static inline int on_list_top(int selected, int shown) { return selected >= shown ? selected - shown + 1 : 0; }
void on_tag(const char *s, uint16_t ink, uint16_t paper, int x1, int y);     /* a pill, 11 px tall, ending at x1 */
void on_letter(const char *s, int x, int y, int size, uint16_t fill);
void on_thumb(int x0, int y0, int x1, int y1, uint16_t lib_plus1);           /* 0: a game that isn't on the card */
void on_no_art_card(int x0, int y0, int x1, int y1);
#endif
