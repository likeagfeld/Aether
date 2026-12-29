/* menu/pop/pdraw.c -- see pdraw.h: which popup is open. BSD-3-Clause. */
#include "pdraw.h"
#include "popaint.h"
#include "popviews.h"

static int list_slots(om_pd_slotfn make, void *ctx) { return om_pd_slots(0, make, ctx); }

int om_pd_open(om_pop_state *g)
{
    int rc;
    if (g->kind == OM_POP_ABOUT) return about_open(g);
    rc = pop_paint_open(&g->req, list_slots);
    if (!rc) om_ut_icon(&g_slot.star, &om_icon_star);
    return rc;
}

void om_pd_draw(om_pop_state *g, uint16_t vis, uint32_t frame)
{
    (void)frame;
    pop_paint_begin(vis);
    if (g->kind == OM_POP_CHEATS) draw_cheats(g);
    else if (g->kind == OM_POP_ABOUT) draw_about(&g->pa);
    else draw_saves(g);
}
