/* menu/src/onpick.c -- see onpick.h. BSD-3-Clause. */
#include "onpick.h"
#include "discset.h"

static const uint16_t *s_room;
static uint8_t s_n;
static const om_browse *s_b;

void om_onpick_set(const uint16_t *room, uint8_t n)
{
    s_room = room;
    s_n = n;
}

static uint16_t row_of(const om_browse *b, uint16_t e)
{   /* a set's other disc: the set's row */
    return e < b->sort->n && om_sort_hidden(b->sort, e) ? (uint16_t)om_discset_row(b->lib, e) : e;
}

int om_onpick_find(uint16_t entry)
{
    uint8_t k;
    for (k = 0; s_b && k < s_n; k++)
        if (s_room[k] != 0xFFFFu && row_of(s_b, s_room[k]) == entry) return k;
    return -1;
}

uint16_t om_onpick_fill(om_browse *b)
{
    uint32_t i, k, n, pass;
    uint16_t on = 0, r0 = s_n && s_room[0] != 0xFFFFu ? row_of(b, s_room[0]) : 0xFFFFu;
    s_b = b;
    if (r0 < b->sort->n && om_browse_in_aether(b, r0)) { om_browse_add(b, OM_IT_GAME, r0); on = 1; }
    for (pass = 0; pass < 2; pass++) {                     /* everyone's, then the rest */
        for (i = n = 0; i < b->sort->n; i++)
            if (i != r0 && !om_sort_hidden(b->sort, (uint16_t)i) && om_browse_in_aether(b, (uint16_t)i) &&
                (om_onpick_find((uint16_t)i) > 0) == !pass)
                b->scratch[n++] = (uint16_t)i;
        om_sort_entries(b->sort, b->sort_mode, b->scratch, n, b->tmp);
        for (k = 0; k < n; k++) om_browse_add(b, OM_IT_GAME, b->scratch[k]);
        if (!pass) on = (uint16_t)(on + n);
    }
    return on;
}
