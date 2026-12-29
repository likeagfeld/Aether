/* menu/views/launchgame.h -- see launchgame.c. BSD-3-Clause. */
#ifndef OM_LAUNCHGAME_H
#define OM_LAUNCHGAME_H
#include <stdint.h>
#include "card.h"
#include "sgl.h"
#include "tree.h"

extern uint8_t g_reset_latch; /* A+B+C+Start canceled a launch: no return to the official menu until released */
extern uint16_t g_room_row; /* Aether Online: the room's game (the helper's LOAD), else the row's */
void launch_selected(om_card *c, const om_tree *t, Uint8 area, const om_card_bufs *bufs);
void resume_pending_launch(om_card *c, const om_tree *t, const om_card_bufs *bufs, uint32_t of);
#endif
