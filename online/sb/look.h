/* look.h - what a disc shows apart from how it goes back: Aether's screens whenever it runs its own online screens
 * (not a MiSTer helper that loads discs: that one keeps the list lobby); the Lite return only with no Aether guard. */
#ifndef SB_LOOK_H
#define SB_LOOK_H
#include <stdint.h>

#include "igrkeep.h"
#include "sbc.h"

static inline int sb_aether_look(uint32_t helper_caps) { return !(helper_caps & SB_CAP_LAUNCH); }
static inline int sb_lite_return(uint32_t igr_why, uint32_t helper_caps)
{
    return igr_why == IGR_WHY_NO_GUARD && sb_aether_look(helper_caps);
}

/* HELLO's caps: pings, the Ready mask and the rooms' seats for Aether's screens always; a menu to go back to only
 * with a guard. Never SB_CAP_LOADS_DISCS: a running disc cannot reach the Satiator's SD card */
static inline uint32_t sb_hello_caps(int no_guard, int has_save)
{
    uint32_t c = SB_CAPS | SB_CAP_ROOMS | SB_CAP_ROOM_SEATS | SB_CAP_PINGS | SB_CAP_LINKS | (has_save ? SB_CAP_SAVE | SB_CAP_SAVE_PACKED : 0);
    return no_guard ? c : c | SB_CAP_MENU_RETURN;
}

#endif
