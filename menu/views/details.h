/* menu/views/details.h -- see details.c. BSD-3-Clause. */
#ifndef OM_DETAILS_H
#define OM_DETAILS_H
#include <stdint.h>
#include "card.h"
#include "layout.h"
#include "tree.h"

void draw_header(void);
void prepare_crumb(void);
void draw_crumb(void);
void prepare_details(const om_card *c, const om_tree *t);
void draw_details(void);
int placeholder_square(const om_card *c);
void cover_box(const om_card *c, const om_box **b, int *tall, int *ph);
void draw_cover(const om_card *c, int32_t vis, int ov_on, int ov_dx);
void details_alloc(void);
void cover_step(void);
void cover_new_art(void);
#endif
