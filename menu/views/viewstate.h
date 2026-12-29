/* menu/views/viewstate.h -- what the parts of the game list screen share (gamelist.c owns it). BSD-3-Clause. */
#ifndef OM_VIEWSTATE_H
#define OM_VIEWSTATE_H
#include <stdint.h>
#include "browse.h"
#include "card.h"
#include "clock.h"
#include "drive.h"
#include "libsort.h"
#include "overlay.h"
#include "persist.h"
#include "tree.h"

/* code that runs once per event (a launch, a key press, a list load), never per frame,
 * is optimized for size, out of line (their files are otherwise -O2) */
#define OM_COLD __attribute__((cold, noinline, optimize("Os")))
extern om_sortctx g_sort;
extern om_browse g_list;
extern om_persist g_prefs;
extern om_overlay g_overlay;
extern om_clock g_clock;
#define DRIVE_CAN(what) ((om_drive_now->can & (what)) != 0)       /* OM_DRV_* */
extern uint32_t g_fps_x100, g_frame;
extern uint32_t g_content_serial; /* bumped when favourites or the card data under the view change */
extern uint8_t g_overlay_shown, g_scroll_held; /* the overlay drawn, on its way out too; Up or Down held */
void sd_quiet(void);
extern uint16_t g_loop_frc; /* this loop iteration's start (om_ut_frc): the panel preload's deadline */
extern uint32_t g_loop_vblank; /* and its V-blank (the static panel's read budget) */
extern const om_card *g_view_card;
extern const om_tree *g_view_tree;
#endif
