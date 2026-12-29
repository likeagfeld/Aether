/* menu/views/frametime.h -- see frametime.c. BSD-3-Clause. */
#ifndef OM_FRAMETIME_H
#define OM_FRAMETIME_H
#include <stdint.h>
#include "boottime.h"
#include "text.h"
#include "uitext.h"
#include "vdp2theme.h"
#include "viewstate.h"

/* A missed frame (more than one V-blank between two slSynch returns) is charged to the iteration's
 * costliest phase. */
enum { PH_INPUT, PH_THEME, PH_SAVE, PH_ART, PH_RASTER, PH_DRAW, PH_COUNT };
extern uint32_t g_phase_us[PH_COUNT]; /* this frame's */
typedef struct { uint16_t frc; uint32_t vb; } time_mark;
static inline time_mark time_now(void) { time_mark m; m.frc = om_ut_frc(); m.vb = om_v2_vblanks(); return m; }
uint32_t us_since(time_mark m);
void phase_add(int ph, time_mark m);
void phase_add_rest(int ph, time_mark m, uint32_t others);
void frames_not_counted(void);
void phases_close(void);
#ifdef OMSAT_FAKECARD
extern uint8_t g_diag_redraw;   /* another screen wrote rows 24-27: all of diag_rows' are written again */
void frame_cost(uint32_t us);
void diag_rows(void);
#endif
void om_frames_missed(uint32_t *total, char *worst_tag, uint32_t *worst_count);
#endif
