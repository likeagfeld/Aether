/* menu/views/listrows.h -- see listrows.c. BSD-3-Clause. */
#ifndef OM_LISTROWS_H
#define OM_LISTROWS_H
#include "card.h"

void rows_invalidate(void);
void rows_recolour(void);
void prepare_selected(const om_card *c, int full);
void prepare_rows(const om_card *c, int prefetch);
void draw_list(void);
void toggle_fav(const om_card *c);
void rows_alloc(void);
void icon_colors(void);
void follow_cursor(void);
void list_changed(int dir);
void rows_step(void);
void list_settle(void);
#endif
