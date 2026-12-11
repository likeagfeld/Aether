/* menu/host-tests/test_ondte.c -- the per-console divisor rule (ondte.h; the plan's task A2, R11's approved rule on #20
 * 7587590910): the manual Modem speed if set, else ATI0 naming a SEGA NetLink -> div 4 (28800), else div 8 (14400).
 * A re-attach uses the divisor the call was dialled at (ONLINE.INI dte), never the manual setting. BSD-3-Clause. */
#include "th.h"
#include "onini.h"
#include "ondte.h"

static void t_rule_table(void)
{
    om_onini i;
    char s;
    om_onini_defaults(&i);
    CHECK_INT(om_dte_decide(&i, "SEGA NetLink Adapter MP1.00", &s), 4); CHECK_INT(s, 'A');
    CHECK_INT(om_dte_decide(&i, "  SEGA NetLink Adapter MP1.00 ", &s), 4);
    CHECK_INT(om_dte_decide(&i, "", &s), 8); CHECK_INT(s, 'D');                 /* no answer */
    CHECK_INT(om_dte_decide(&i, "RC144ACL", &s), 8);                             /* an unknown modem */
    CHECK_INT(om_dte_decide(&i, "NetLink", &s), 8);                              /* the exact list, not a substring */
    i.modem = 8; CHECK_INT(om_dte_decide(&i, "SEGA NetLink Adapter MP1.00", &s), 8); CHECK_INT(s, 'M');
    i.modem = 4; CHECK_INT(om_dte_decide(&i, "", &s), 4); CHECK_INT(s, 'M');   /* the manual setting wins */
}

static void t_open_and_reattach(void)
{
    om_onini i;
    om_onini_defaults(&i);
    CHECK_INT(om_dte_open_div(&i), 8);
    i.dte = 4;
    CHECK_INT(om_dte_open_div(&i), 4);                                          /* the last dial's */
    i.modem = 8;
    CHECK_INT(om_dte_open_div(&i), 8);
    CHECK_INT(om_dte_reattach_div(&i), 4);                                      /* the dial's, not the manual */
}

static void t_crc(void)
{
    CHECK_INT(om_dte_crc(""), 0);
    CHECK(om_dte_crc("SEGA NetLink Adapter MP1.00") != om_dte_crc("SEGA NetLink Adapter MP1.01"));
}

int main(void)
{
    t_rule_table();
    t_open_and_reattach();
    t_crc();
    return th_done("test_ondte");
}
