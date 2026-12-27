/* menu/views/ovdraw.h -- draws the overlays (om_overlay: Settings, Filter, a game's Launch Options) as one centered
 * panel (layout.h OVERLAY) over the dimmed menu. BSD-3-Clause. */
#ifndef OM_OVDRAW_H
#define OM_OVDRAW_H
#include "overlay.h"
#include "uitext.h"
#include "uiview.h"
void om_ovdraw_style(const om_style *s);
void om_ovdraw_alloc(void (*alloc)(om_ut *t, int cap, int h));
void om_ovdraw_prewarm(void);                  /* rasterise the fixed strings once (review-13a round 2 b) */
/* the overlays' hint lines name the mapped buttons: rasterized at boot (prewarm, default map), after
 * SETTINGS.INI is read, and whenever the map changes (OM_OV_PAD) -- never per frame */
void om_ovdraw_hints(const om_remap *m);
/* what the per-game panel shows; folders.c owns the data */
typedef struct {
    const om_pergame *g;                       /* the panel's game (edited in place by om_overlay_key_game) */
    const char *loader;                        /* its Loader value (loader.h om_loader_panel) */
    const char *disc;
    const char *pad_note;
    uint8_t igr_def;                           /* om_igr_want's result for a Default In Game Reset (1 = on) */
    uint8_t ch_notice;
    uint8_t ch_ok, ch_on, ch_n;
    uint8_t aonline;
    uint8_t only;                              /* only the rows A can use (o->count): no drive to have the others' options */
} om_ovgame;
/* The game's name after "Launch Options", rasterized once when the panel opens: with marquee, whole (a marquee when
 * wider than the room left of the panel's edge), else cut with a fade there */
void om_ovdraw_game_title(const char *title, int marquee);
extern const char om_ov_igr_note[];            /* 0.2: "In-game reset is off while cheats are on" (user wording) */
void om_ovdraw(const om_overlay *o, uint8_t kind, const om_settings *s, const char *theme_name, const char *genre_name,
               const om_ovgame *pg, int dx, uint16_t vis, uint32_t frame, uint32_t fps_x100, int marquee);
#endif
