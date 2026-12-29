/* menu/views/popups.h -- see popups.c. BSD-3-Clause. */
#ifndef OM_POPUPS_H
#define OM_POPUPS_H
#include <stdint.h>
#include "card.h"

enum popup { POPUP_CHEATS, POPUP_GAME_SAVES, POPUP_ALL_SAVES, POPUP_ABOUT, POPUP_ONLINE };
int open_popup(const om_card *c, const om_card_bufs *bufs, enum popup which);
void popup_closed(const om_card_bufs *bufs, int saved);
extern uint8_t g_setup_done;
void check_setup(om_card *c, const om_card_bufs *bufs);
#endif
