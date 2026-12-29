/* menu/views/screensaver.h -- see screensaver.c. BSD-3-Clause. */
#ifndef OM_SCREENSAVER_H
#define OM_SCREENSAVER_H
#include "card.h"
#include "idle.h"
#include "tree.h"

extern om_idle g_idle;
void idle_rearm(void);
void saver_start(const om_card *c, const om_tree *t);
void saver_frame(void);
void saver_stop(const om_card *c, const om_tree *t);
#endif
