/* menu/host-tests/fake_drive.c -- a card is in the drive, for tests of persist.c that link no drive.c. BSD-3-Clause. */
#include <stdlib.h>
#include "drive.h"
#include "keep.h"
static const om_drive k_card = { "card", OM_DRV_READS | OM_DRV_WRITES | OM_DRV_STARTS, 0, 0, 0, 0 };
const om_drive *om_drive_now = &k_card;
int om_keep_get(const char *name, void *buf, uint32_t cap, uint32_t *len) { (void)name; (void)buf; (void)cap; (void)len; abort(); }
int om_keep_put(const char *name, const void *data, uint32_t len) { (void)name; (void)data; (void)len; abort(); }
