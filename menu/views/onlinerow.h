/* menu/views/onlinerow.h -- see onlinerow.c. BSD-3-Clause. */
#ifndef OM_ONLINEROW_H
#define OM_ONLINEROW_H
#include <stdint.h>
#include "card.h"

extern int8_t g_boot_online; /* the boot's Online start (onboot.h), read once: -1 not yet */
int om_online_boot_back(void);
void boot_online_read(void);
void online_sfx(uint32_t f);
void write_online_return(int room);          /* room: its start, not an online disc from the library */
void open_online(const om_card_bufs *bufs, uint16_t key);
#endif
