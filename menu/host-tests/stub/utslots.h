/* menu/host-tests/stub/utslots.h -- uitext.h's choice of a slot, for the tests that draw with a uitext.c of their
 * own: the slot that holds the text already, else the next free one. BSD-3-Clause. */
#include <string.h>
#include "uitext.h"
extern uint32_t g_on_frame;

void om_ut_forget(om_ut *t) { t->key = t->whole_key = 0; t->lut_ok = 0; }

om_ut *om_ut_pick(om_ut *slots, int n, int face, const char *s, int clipw, int track8)
{
    static struct { const om_ut *slot; char text[128]; } s_held[128];
    om_ut *best = 0;
    int i, k, at = -1, free_at = -1;
    (void)face; (void)clipw; (void)track8;
    for (i = 0; i < n; i++) {
        om_ut *t = &slots[i];
        if (t->taken == g_on_frame + 1u) continue;
        for (k = 0; k < 128 && s_held[k].slot && s_held[k].slot != t; k++) {}
        if (k == 128) continue;
        if (s_held[k].slot == t && t->key && !strcmp(s_held[k].text, s)) { best = t; at = k; break; }
        if (!best) { best = t; free_at = k; }
    }
    if (!best) return 0;
    if (at < 0) at = free_at;
    s_held[at].slot = best;
    strncpy(s_held[at].text, s, sizeof s_held[at].text - 1);
    best->taken = g_on_frame + 1u;
    return best;
}
