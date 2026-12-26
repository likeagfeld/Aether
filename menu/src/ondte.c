/* menu/src/ondte.c -- see ondte.h. BSD-3-Clause. */
#include "ondte.h"

uint32_t om_dte_crc(const char *ati)
{
    uint32_t h = 2166136261u;
    if (!*ati) return 0;
    while (*ati) h = (h ^ (uint8_t)*ati++) * 16777619u;
    return h;
}

uint8_t om_dte_decide(const om_onini *i, const char *ati, char *src)
{
    uint8_t d = link_of_modem(ati);
    if (i->modem == LINK_28800 || i->modem == LINK_14400) { *src = LINK_SET; return i->modem; }
    *src = d ? LINK_ATI : LINK_DEFAULT;
    return d ? d : LINK_MODEM;
}

uint8_t om_dte_reattach_div(const om_onini *i) { return i->dte == LINK_28800 ? LINK_28800 : LINK_14400; }
