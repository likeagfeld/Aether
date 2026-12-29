/* menu/host-tests/test_oncall.c -- what the player reads while a call is made and when it failed. BSD-3-Clause. */
#include <string.h>
#include "th.h"
#include "oncall.h"

#define DOTS "\xE2\x80\xA6"

static void lines(uint8_t step, uint8_t via, const char *busy, const char *failed)
{
    om_call_at(step);
    om_call_goes_over(via);
    CHECK_STR(om_call_busy_line(), busy);
    CHECK_STR(om_call_failed_line(), failed);
}

int main(void)
{
    uint8_t via;
    for (via = OM_VIA_NETLINK; via <= OM_VIA_OLD; via++) {
        lines(OM_STEP_MODEM, via, "Looking for the modem" DOTS,
              via == OM_VIA_OLD ? "Update your WiFi adapter" : "No WiFi adapter or modem");
        lines(OM_STEP_LOBBY, via, "Joining the lobby" DOTS, "Couldn't join the lobby");
        lines(OM_STEP_NAME, via, "Joining the lobby" DOTS, "Couldn't join the lobby");
    }
    lines(OM_STEP_PC, OM_VIA_NETLINK, "Calling your DreamPi or PC" DOTS, "Your DreamPi or PC didn't answer");
    lines(OM_STEP_PC, OM_VIA_OLD, "Calling your DreamPi or PC" DOTS, "Your DreamPi or PC didn't answer");
    lines(OM_STEP_PC, OM_VIA_HELD, "Calling over the modem" DOTS, "Your DreamPi or PC didn't answer");
    lines(OM_STEP_PC, OM_VIA_PICKED, "Calling over the modem" DOTS, "Your DreamPi or PC didn't answer");
    lines(OM_STEP_PC, OM_VIA_ADAPTER, "Calling over the WiFi adapter" DOTS, "Your WiFi adapter got no answer");
    lines(OM_STEP_PC, OM_VIA_BOTH, "Calling over the WiFi adapter" DOTS, "Your WiFi adapter got no answer");

    om_call_modem_error('N', 0, 0x00, 0x40);
    lines(OM_STEP_MODEM, OM_VIA_NETLINK, "Looking for the modem" DOTS, "No adapter or modem: N0 00 40");
    lines(OM_STEP_PC, OM_VIA_NETLINK, "Calling your DreamPi or PC" DOTS, "Your DreamPi or PC didn't answer");
    lines(OM_STEP_MODEM, OM_VIA_OLD, "Looking for the modem" DOTS, "Update your WiFi adapter");
    om_call_modem_error('O', -15, 0x63, 0xCF);                     /* the longest */
    lines(OM_STEP_MODEM, OM_VIA_NETLINK, "Looking for the modem" DOTS, "No adapter or modem: O-15 63 CF");
    om_call_modem_sought();
    lines(OM_STEP_MODEM, OM_VIA_NETLINK, "Looking for the modem" DOTS, "No WiFi adapter or modem");
    return th_done("test_oncall");
}
