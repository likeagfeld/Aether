/* menu/views/launchask.h -- see launchask.c. BSD-3-Clause. */
#ifndef OM_LAUNCHASK_H
#define OM_LAUNCHASK_H
#include <stdint.h>
#include "menuimg.h"

int pad_warn(const char *note);
int slot_pick(const char *gid, uint8_t *slot);
#endif
