/* menu/launcher/lgap.h -- the launcher's SD write gap. BSD-3-Clause. */
#ifndef OM_LGAP_H
#define OM_LGAP_H
void om_lgap(void);
#include <stdint.h>
uint32_t om_lnonce(void);         /* the marker's session nonce */
void om_lclock_slow(int on);
uint32_t om_lclock_us(void);
#endif
