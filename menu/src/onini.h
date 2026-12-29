/* menu/src/onini.h -- /aether/ONLINE.INI, one "key=value\n" a line, in a fixed order and width: older Aether builds
 * read at_start at byte 9, pop_all at 19, ret at 25, so new keys go after them. test_onini.c. BSD-3-Clause. */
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
