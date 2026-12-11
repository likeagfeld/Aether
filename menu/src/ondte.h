/* menu/src/ondte.h -- the per-console UART divisor (the plan's task A2; R11's approved rule, #20 7587590910): the
 * manual Modem speed if set, else the modem's ATI0 answer naming a SEGA NetLink (an exact list) -> div 4 (28800 at the
 * 1.8432 MHz UART clock, per netlink-reference.md), else div 8 (14400). A re-attach to a kept call uses the divisor it
 * was dialled at (ONLINE.INI dte). Pure; host-tested: test_ondte.c. BSD-3-Clause. */
#ifndef OM_ONDTE_H
#define OM_ONDTE_H
#include <stdint.h>
#include "onini.h"

#define OM_DTE_SLOW 8u
#define OM_DTE_FAST 4u
#define OM_ATI_MAX  40u
int om_dte_is_netlink(const char *ati);                 /* an exact match after trimming spaces */
uint32_t om_dte_crc(const char *ati);                   /* FNV-1a 32, 0 for "" */
uint8_t om_dte_open_div(const om_onini *i);             /* before ATI0: the manual setting, else the last dial's */
uint8_t om_dte_decide(const om_onini *i, const char *ati, char *src);   /* src 'M' manual, 'A' ATI0, 'D' default */
uint8_t om_dte_reattach_div(const om_onini *i);         /* a kept call: the dial's (dte), never the manual */
#endif
