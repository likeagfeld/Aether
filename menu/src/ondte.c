/* menu/src/ondte.c -- see ondte.h. BSD-3-Clause. */
#include <string.h>
#include "ondte.h"

/* ATI0 answers of a SEGA NetLink (relayed by R11, #20 7587204468; unverified on our hardware). A new firmware's string
 * is one more line here; anything else, our Japanese XBAND modem included, stays at div 8 */
static const char *const k_fast[] = { "SEGA NetLink Adapter MP1.00" };

int om_dte_is_netlink(const char *ati)
{
    size_t n, i;
    while (*ati == ' ') ati++;
    n = strlen(ati);
    while (n && ati[n - 1] == ' ') n--;
    for (i = 0; i < sizeof k_fast / sizeof k_fast[0]; i++)
        if (strlen(k_fast[i]) == n && !memcmp(k_fast[i], ati, n)) return 1;
    return 0;
}

uint32_t om_dte_crc(const char *ati)
{
    uint32_t h = 2166136261u;
    if (!*ati) return 0;
    while (*ati) h = (h ^ (uint8_t)*ati++) * 16777619u;
    return h;
}

uint8_t om_dte_open_div(const om_onini *i)
{
    return i->modem == 4 || i->modem == 8 ? i->modem : i->dte == 4 ? OM_DTE_FAST : OM_DTE_SLOW;
}

uint8_t om_dte_decide(const om_onini *i, const char *ati, char *src)
{
    if (i->modem == 4 || i->modem == 8) { *src = 'M'; return i->modem; }
    if (om_dte_is_netlink(ati)) { *src = 'A'; return OM_DTE_FAST; }
    *src = 'D';
    return OM_DTE_SLOW;
}

uint8_t om_dte_reattach_div(const om_onini *i) { return i->dte == 4 ? OM_DTE_FAST : OM_DTE_SLOW; }
