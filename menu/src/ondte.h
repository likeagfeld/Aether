/* menu/src/ondte.h -- the speed of the menu's own dial (online/linkspeed.h): Online settings' Modem speed if set, else the
 * modem's by its ATI0 answer. Pure; host-tested: test_ondte.c. BSD-3-Clause. */
#ifndef OM_ONDTE_H
#define OM_ONDTE_H
#include <stdint.h>
#include "linkspeed.h"
#include "onini.h"

uint32_t om_dte_crc(const char *ati);                   /* FNV-1a 32, 0 for "" */
uint8_t om_dte_decide(const om_onini *i, const char *ati, char *src);   /* src: LINK_SET, LINK_ATI, LINK_DEFAULT */
/* a kept call whose UART does not say: ONLINE.INI's dte, never the manual setting */
uint8_t om_dte_reattach_div(const om_onini *i);
#endif
