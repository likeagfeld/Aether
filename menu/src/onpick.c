/* menu/src/onpick.c -- see onpick.h. BSD-3-Clause. */
#include "onpick.h"
#include "discset.h"

static const uint16_t *s_lib;
static const uint8_t *s_has;
static uint16_t s_own;
static uint8_t s_n, s_whole;
static const om_browse *s_b;

void om_onpick_set(const uint16_t *lib, const uint8_t *has, uint8_t n, uint16_t own, uint8_t whole)
{
    s_lib = lib;
    s_has = has;
    s_n = n;
    s_own = own;
    s_whole = whole;
}

static uint16_t row_of(const om_browse *b, uint16_t e)
{   /* a set's other disc: the set's row */
    return e < b->sort->n && om_sort_hidden(b->sort, e) ? (uint16_t)om_discset_row(b->lib, e) : e;
}

int om_onpick_place(uint16_t entry)
{   /* of a set's discs one that everyone has, if there is one */
    int k, found = -1;
    for (k = 0; s_b && k < s_n; k++) {
        if (s_lib[k] == 0xFFFFu || row_of(s_b, s_lib[k]) != entry) continue;
        if (s_has[k] == OM_HAS_ALL) return k;
        if (found < 0) found = k;
    }
    return found;
}

int om_onpick_lacked(uint16_t entry)
{
    int k = om_onpick_place(entry), has = k < 0 ? OM_HAS_UNREAD : s_has[k];
    return has == OM_HAS_UNREAD ? s_whole : has != OM_HAS_ALL;
}

uint16_t om_onpick_fill(om_browse *b)
{
    uint32_t i, k, n, pass;
    uint16_t on = 0, r0 = s_own != 0xFFFFu ? row_of(b, s_own) : 0xFFFFu;
    s_b = b;
    if (om_onpick_lacked(r0)) r0 = 0xFFFFu;
    if (r0 < b->sort->n && om_browse_in_aether(b, r0)) { om_browse_add(b, OM_IT_GAME, r0); on = 1; }
    for (pass = 0; pass < 2; pass++) {                     /* everyone's and the unread, then the rest */
        for (i = n = 0; i < b->sort->n; i++)
            if (i != r0 && !om_sort_hidden(b->sort, (uint16_t)i) && om_browse_in_aether(b, (uint16_t)i) &&
                om_onpick_lacked((uint16_t)i) == (int)pass)
                b->scratch[n++] = (uint16_t)i;
        om_sort_entries(b->sort, b->sort_mode, b->scratch, n, b->tmp);
        if (pass && n) om_browse_add(b, OM_IT_HEAD, 0);   /* the rest under their heading */
        for (k = 0; k < n; k++) om_browse_add(b, OM_IT_GAME, b->scratch[k]);
        if (!pass) on = (uint16_t)(on + n);
    }
    return on;
}
