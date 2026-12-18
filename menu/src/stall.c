/* menu/src/stall.c -- see stall.h. BSD-3-Clause. */
#include "stall.h"

__attribute__((optimize("Os"))) int om_stall_step(om_stall *s, uint32_t beat, int busy)
{
    uint8_t was = s->shown;
    if (beat != s->beat) {
        s->beat = beat;
        s->n = s->b = 0;
        s->shown = 0;
        return was == 2 ? OM_STALL_CLEAR : was ? OM_STALL_UNHINT : OM_STALL_NONE;
    }
    if (was == 2) return OM_STALL_NONE;               /* the HANG stays until the beat moves */
    if (busy) {
        if (++s->b >= OM_STALL_BUSY_VB) { s->shown = 2; return OM_STALL_SHOW; }
        if (s->b >= OM_STALL_HINT_VB && !was) { s->shown = 1; return OM_STALL_HINT; }
        return OM_STALL_NONE;
    }
    s->b = 0;
    if (++s->n >= OM_STALL_VB) { s->shown = 2; return OM_STALL_SHOW; }
    if (was) { s->shown = 0; return OM_STALL_UNHINT; }
    return OM_STALL_NONE;
}

__attribute__((cold, optimize("Os"))) void om_stall_hex(char *out, const char *label, const uint32_t *v, int n)
{
    int i, b;
    while (*label) *out++ = *label++;
    for (i = 0; i < n; i++) {
        *out++ = ' ';
        for (b = 28; b >= 0; b -= 4) *out++ = "0123456789ABCDEF"[(v[i] >> b) & 15u];
    }
    *out = 0;
}
