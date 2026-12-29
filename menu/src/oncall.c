/* menu/src/oncall.c -- see oncall.h. BSD-3-Clause. */
#include "oncall.h"
#include <string.h>

#define ELLIPSIS "\xE2\x80\xA6"
#define NO_MODEM "No adapter or modem: "

static uint8_t s_step, s_via;
static char s_no_modem[sizeof NO_MODEM + 10];           /* with "N-15 00 40"; empty: no error known */

void om_call_at(uint8_t step) { s_step = step; }
uint8_t om_call_step(void) { return s_step; }
void om_call_goes_over(uint8_t via) { s_via = via; }
uint8_t om_call_via(void) { return s_via; }
void om_call_modem_sought(void) { s_no_modem[0] = 0; }

static char *put_hex(char *o, uint8_t v)
{
    static const char k_digit[] = "0123456789ABCDEF";
    *o++ = ' ';
    *o++ = k_digit[v >> 4];
    *o++ = k_digit[v & 15u];
    *o = 0;
    return o;
}

void om_call_modem_error(char what, int status, uint8_t sf, uint8_t sr)
{
    char *o = s_no_modem + sizeof NO_MODEM - 1;
    memcpy(s_no_modem, NO_MODEM, sizeof NO_MODEM - 1);
    *o++ = what;
    if (status < 0) { *o++ = '-'; status = -status; }
    if (status >= 10) *o++ = (char)('0' + status / 10 % 10);
    *o++ = (char)('0' + status % 10);
    put_hex(put_hex(o, sf), sr);
}

static int over_adapter(void) { return s_via == OM_VIA_ADAPTER || s_via == OM_VIA_BOTH; }

const char *om_call_busy_line(void)
{
    if (s_step == OM_STEP_MODEM) return "Looking for the modem" ELLIPSIS;
    if (s_step != OM_STEP_PC) return "Joining the lobby" ELLIPSIS;
    if (over_adapter()) return "Calling over the WiFi adapter" ELLIPSIS;
    if (s_via == OM_VIA_HELD || s_via == OM_VIA_PICKED) return "Calling over the modem" ELLIPSIS;   /* an adapter is there */
    return "Calling your DreamPi or PC" ELLIPSIS;
}

const char *om_call_failed_line(void)
{
    if (s_step == OM_STEP_PC) return over_adapter() ? "Your WiFi adapter got no answer" : "Your DreamPi or PC didn't answer";
    if (s_step != OM_STEP_MODEM) return "Couldn't join the lobby";
    if (s_via == OM_VIA_OLD) return "Update your WiFi adapter";
    return s_no_modem[0] ? s_no_modem : "No WiFi adapter or modem";
}
