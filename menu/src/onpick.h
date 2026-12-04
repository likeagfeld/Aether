/* menu/src/onpick.h -- Aether Online's Change game: the library's list of AetherOnlineGames for a room (browse.h
 * om_browse_open_fill), the games everyone in the room has first. ONLINE.BIN's, not the menu's. BSD-3-Clause. */
#ifndef OM_ONPICK_H
#define OM_ONPICK_H
#include <stdint.h>
#include "browse.h"

/* the room's games everyone has as library entries (0xFFFF: not on the card), room[0] the room's own; kept, not copied */
void om_onpick_set(const uint16_t *room, uint8_t n);
/* om_browse_fill_fn: AetherOnlineGames' games (any depth, one row a set): room[0] on top, the others of room[] in the
 * sort, then the folder's other games in the sort; returns how many rows are room[]'s */
uint16_t om_onpick_fill(om_browse *b);
/* a row's game (the browser's entry) as its place in room[] (-1: not one of them), by the browser last filled */
int om_onpick_find(uint16_t entry);
#endif
