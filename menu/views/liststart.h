/* menu/views/liststart.h -- see liststart.c. BSD-3-Clause. */
#ifndef OM_LISTSTART_H
#define OM_LISTSTART_H
#include "card.h"
#include "tree.h"

void start_screen(om_card *c, const om_tree *t, const om_card_bufs *bufs);
void relist(om_card *c, om_tree *t);
#endif
