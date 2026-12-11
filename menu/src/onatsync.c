/* menu/src/onatsync.c -- see onatsync.h. BSD-3-Clause. */
#include "onatsync.h"

enum { PH_NEW, PH_AT, PH_ATZ, PH_READY, PH_LATE };

void om_atsync_begin(om_atsync *s, uint32_t now_ms) { s->ph = PH_NEW; s->start = s->sent = now_ms; }

int om_atsync_step(om_atsync *s, uint32_t now_ms, int ok, const char **send)
{
    *send = 0;
    if (s->ph == PH_READY) return OM_ATS_READY;
    if (s->ph == PH_LATE) return OM_ATS_LATE;
    if (ok && s->ph == PH_ATZ) { s->ph = PH_READY; return OM_ATS_READY; }
    if (ok && s->ph == PH_AT) { s->ph = PH_ATZ; s->sent = now_ms; *send = "ATZ"; return OM_ATS_WAIT; }
    if (now_ms - s->start >= OM_ATS_TOTAL_MS) { s->ph = PH_LATE; return OM_ATS_LATE; }
    if (s->ph == PH_NEW || now_ms - s->sent >= (s->ph == PH_ATZ ? OM_ATS_ATZ_MS : OM_ATS_AT_MS)) {
        if (s->ph == PH_NEW) s->ph = PH_AT;
        s->sent = now_ms;
        *send = s->ph == PH_ATZ ? "ATZ" : "AT";
    }
    return OM_ATS_WAIT;
}
