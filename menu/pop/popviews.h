/* menu/pop/popviews.h -- the popups in POPUP.BIN, each drawn by the file named here; pdraw.c picks. BSD-3-Clause. */
#ifndef OM_POPVIEWS_H
#define OM_POPVIEWS_H
#include <stdint.h>
#include "pdraw.h"

void draw_cheats(om_pop_state *g, uint16_t vis, uint32_t frame);   /* cheatview.c */
void draw_saves(om_pop_state *g, uint16_t vis, uint32_t frame);    /* saveview.c */
void draw_import(om_pop_state *g, uint16_t vis, uint32_t frame);   /* importview.c: Manage saves' import page */
int about_open(om_pop_state *g);                                   /* aboutview.c */
void draw_about(om_pop_state *g, uint16_t vis);
#endif
