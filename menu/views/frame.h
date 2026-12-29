/* menu/views/frame.h -- see frame.c. BSD-3-Clause. */
#ifndef OM_FRAME_H
#define OM_FRAME_H
#include <stdint.h>
#include "anim.h"
#include "card.h"
#include "sgl.h"
#include "tree.h"
#include "uifont.h"
#include "uitext.h"
#include "viewstate.h"

extern uint8_t g_redraw_panels; /* the Safe area changed: NBG2 redraws every panel cell next frame */
static inline int baseline(int mid, int face) { return mid + om_face_get(face)->mid; }
static inline int marquee_on(int selected_or_error)
{
    return g_prefs.set.anim == OM_ANIM_FULL || (g_prefs.set.anim == OM_ANIM_REDUCED && selected_or_error);
}
uint16_t glide_frames(uint16_t ms);
void overlay_slide_in(uint8_t kind);
void overlay_slide_out(uint8_t kind);
void draw_panels(const om_card *c, int ov_on);
#define MENU_FADE_MASK   (NBG1ON | NBG2ON | SPRON | BACKON)   /* NBG0 stays: the fake build's diagnostics */
#define MENU_FADE_MS     250u
typedef struct { const om_card *c; const om_tree *t; int preload; uint32_t vb_last, misses; } fade_ctx;
void fade_draw(void *ctx);
void texture_alloc(om_ut *t, int cap, int h);
void texture2_alloc(om_ut2 *t, int h);
void icon_alloc(om_ut *t, const om_icon *icon, int w, int h);
void alloc_textures(void);
void show_frame(const om_card *c, const om_tree *t);
void draw_frame(const om_card *c, const om_tree *t);
#endif
