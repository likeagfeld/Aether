/* menu/app/setup.h -- the console setup file /aether/DIAG.TXT. BSD-3-Clause. */
#ifndef OM_SETUP_H
#define OM_SETUP_H
#include <stdint.h>

int om_su_save(const char *text, uint32_t len, uint8_t *buf, uint32_t cap);
#endif
