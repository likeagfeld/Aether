/* menu/src/onpick.h -- Aether Online's Change game: the library's list of AetherOnlineGames for a room (browse.h
 * om_browse_open_fill), the games everyone in the room has first. ONLINE.BIN's, not the menu's. BSD-3-Clause. */
#ifndef OM_ONPICK_H
#define OM_ONPICK_H
#include <stdint.h>
#include "browse.h"

/* who in the room has a game of ours. UNREAD: its row did not come, or not yet */
enum { OM_HAS_UNREAD, OM_HAS_ALL, OM_HAS_WE, OM_HAS_SOME };    /* WE: nobody else; SOME: others too, not all */

/* lib[k]: a game's library entry (0xFFFF: not on the card), has[k]: OM_HAS_*; kept, not copied. own: the room's game's
 * entry. whole: every row came, so an UNREAD game is not in the room's list; else it may be everyone's and is listed there */
void om_onpick_set(const uint16_t *lib, const uint8_t *has, uint8_t n, uint16_t own, uint8_t whole);
uint16_t om_onpick_fill(om_browse *b);
/* a row's game (the browser's entry) as its place in lib[] (-1: none), by the browser last filled */
int om_onpick_place(uint16_t entry);
int om_onpick_lacked(uint16_t entry);       /* 1: under "Not everyone has these" */
#endif
