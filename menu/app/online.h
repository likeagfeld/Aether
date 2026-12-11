/* menu/app/online.h -- the menu's side of Aether Online. BSD-3-Clause. */
#ifndef OM_ONLINE_H
#define OM_ONLINE_H
#include <stdint.h>
#include "onabi.h"

#define OM_ON_CRC_UNSET 0x4F4E4C21u       /* "ONL!": om_online_crc before tools/sbuild.py patches it */
extern volatile uint32_t om_online_crc;    /* patched by tools/sbuild.py: CRC-32 of this build's ONLINE.BIN */

/* ONLINE.BIN loaded (unless the copy in OM_LW_ONLINE is intact), .bss zeroed, init called. scratch:
 * 4-aligned, >= 8 KB (the disc's directory; the card-scan work area). */
int om_online_open(uint8_t *scratch);
uint32_t om_online_flags(void);            /* OM_ON_F_* of the last tick or press; 0 when not open */
uint32_t om_online_tick(uint32_t frame);   /* every frame while OM_ON_F_ON */
uint32_t om_online_press(uint16_t press, uint16_t rep);   /* OM_ON_KEY_ROW: A on the Online row (opens it first) */
void om_online_draw(const om_style *s, uint16_t vis, uint32_t frame, uint32_t fps);   /* while OM_ON_F_SCREEN; s: the
                                                     * theme; fps as om_pop_req.fps (0: Animations Off) */
const char *om_online_badge(void);         /* the Online row's line ("OFF" when not open) */
uint32_t om_online_launch(uint8_t kind);
/* after a failed launch: the overlay in OM_LW_ONLINE may be gone; if it was open it is read and started again */
int om_online_reload(uint8_t *scratch);
#endif
