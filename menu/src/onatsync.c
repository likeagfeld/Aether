/* menu/src/onatsync.c -- see onatsync.h. BSD-3-Clause. */
#include "onatsync.h"

enum { PH_NEW, PH_AT, PH_ATZ, PH_ATI, PH_READY, PH_LATE };

void om_atsync_begin(om_atsync *s, uint32_t now_ms) { s->ph = PH_NEW; s->at_only = 0; s->start = s->sent = now_ms; }
void om_atsync_begin_at(om_atsync *s, uint32_t now_ms) { om_atsync_begin(s, now_ms); s->at_only = 1; }
int om_atsync_ati(const om_atsync *s) { return s->ph == PH_ATI; }

int om_atsync_step(om_atsync *s, uint32_t now_ms, int res, const char **send)
{
    *send = 0;
    if (s->ph == PH_READY) return OM_ATS_READY;
    if (s->ph == PH_LATE) return OM_ATS_LATE;
    if (s->ph == PH_ATI) {
        if (res == OM_ATS_NONE && now_ms - s->sent < OM_ATS_ATI_MS) return OM_ATS_WAIT;
        s->ph = PH_READY;
        return OM_ATS_READY;
    }
    if (res == OM_ATS_OK && s->ph != PH_NEW) {
        if (s->at_only) { s->ph = PH_READY; return OM_ATS_READY; }
        s->sent = now_ms;
        *send = s->ph == PH_AT ? "ATZ" : "ATI0";
        s->ph = s->ph == PH_AT ? PH_ATZ : PH_ATI;
        return OM_ATS_WAIT;
    }
    if (now_ms - s->start >= (s->at_only ? OM_ATS_RATE_MS : OM_ATS_TOTAL_MS)) { s->ph = PH_LATE; return OM_ATS_LATE; }
    if (s->ph == PH_NEW || now_ms - s->sent >= (s->ph == PH_ATZ ? OM_ATS_ATZ_MS : OM_ATS_AT_MS)) {
        if (s->ph == PH_NEW) s->ph = PH_AT;
        s->sent = now_ms;
        *send = s->ph == PH_ATZ ? "ATZ" : "AT";
    }
    return OM_ATS_WAIT;
}
