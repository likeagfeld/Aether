/* menu/pop/popviews.h -- the popups in POPUP.BIN, each drawn by the file named here; pdraw.c picks. BSD-3-Clause. */
#ifndef OM_POPVIEWS_H
#define OM_POPVIEWS_H
#include "pdraw.h"

void draw_cheats(const om_pop_state *g);                /* cheatview.c */
void draw_saves(const om_pop_state *g);                 /* saveview.c */
void draw_import(const om_pop_state *g);                /* importview.c: Manage saves' import page */
int about_open(om_pop_state *g);                        /* aboutview.c */
void draw_about(const om_pa *about);
#endif
