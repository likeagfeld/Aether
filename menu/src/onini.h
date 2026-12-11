/* menu/src/onini.h -- /aether/ONLINE.INI, key-based (the per-console divisor plan, task A1, #20). One line a key,
 * "key=value\n", in a fixed order and width, so the bytes older Aether builds read stay put: at_start at 9, pop_all at
 * 19, ret at 25; then dte (the divisor the call was dialled at, 4|8), modem (Online settings' Modem speed: 0 Auto, 8,
 * 4) and ati (the modem's ATI0 answer's FNV-1a, 8 hex digits). Parse takes the keys present (the old 21- and 27-byte
 * files too) and ignores a bad value; compose writes every key. Pure; host-tested: test_onini.c. BSD-3-Clause. */
#ifndef OM_ONINI_H
#define OM_ONINI_H
#include <stdint.h>

#define OM_INI_PATH "/aether/ONLINE.INI"
#define OM_INI_MAX  64u
typedef struct { uint8_t at_start, pop_all, ret, dte, modem; uint32_t ati; } om_onini;

void om_onini_defaults(om_onini *i);                          /* 0, 1, 0, 8, 0, 0 (pop_all 1 as om_onui_init) */
void om_onini_parse(om_onini *i, const char *t, uint32_t n);  /* keys present only */
uint32_t om_onini_compose(const om_onini *i, char *out);      /* 54 bytes, OM_INI_MAX room */
#endif
