/* menu/views/istlscene.h -- see istlscene.c; interstitial.c decides when and where it shows. BSD-3-Clause. */
#ifndef OM_ISTLSCENE_H
#define OM_ISTLSCENE_H
#include <stdint.h>
#include "istlgeom.h"

#define LOGO_X0 (OM_ISTL_CX - OM_ISTL_LOGO_W / 2)       /* the logo's resting place, centred on the planet */
#define LOGO_Y0 (OM_ISTL_CY - OM_ISTL_LOGO_H / 2)
#define LOGO_X1 (LOGO_X0 + OM_ISTL_LOGO_W - 1)
#define LOGO_Y1 (LOGO_Y0 + OM_ISTL_LOGO_H - 1)

extern uint32_t g_istl_begin_vbl;                       /* the first frame: the comet's clock */
extern uint32_t g_istl_ui_vbl;                          /* the loading UI's first frame (0: not yet) */
extern int32_t g_istl_bar_q12;                          /* the bar as shown */
extern uint8_t g_istl_bar_full;                         /* all is loaded: the bar runs to its end */
extern uint8_t g_istl_quick;                            /* no 4 s minimum, this boot */
extern const char *g_istl_still;                         /* the way back: the line under the scene at rest (NULL: the boot) */
extern uint8_t g_istl_logo_ok;                          /* the logo is in VRAM */

void istl_scene_begin(void);                            /* nothing known, nothing shown yet */
int istl_logo_upload(uint8_t *scratch, uint32_t len);   /* scratch is handed back zeroed; 0, or the file's error */
uint32_t istl_ui_min_vbl(void);
/* now: om_v2_vblanks; ui, tag_strength: 0..256, the loading UI's and the version tag's; the box is the logo's */
void istl_draw_scene(uint32_t now, uint32_t ui, uint32_t tag_strength, int x0, int y0, int x1, int y1);
#endif
