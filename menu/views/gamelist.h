/* menu/views/gamelist.h -- the game list screen, the menu's only one. BSD-3-Clause. */
#ifndef OM_GAMELIST_H
#define OM_GAMELIST_H
#include "card.h"
#include "sgl.h"
#include "tree.h"

void om_gamelist_run(om_card *c, om_tree *t, Uint8 area_code, const om_card_bufs *bufs);
#endif
