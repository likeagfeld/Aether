/* menu/src/padgest.h -- the error screens' "C. BSD-3-Clause. */
#ifndef OM_PADGEST_H
#define OM_PADGEST_H
#include <stdint.h>
typedef struct { uint16_t prev; uint8_t armed, spoiled; } om_cgest;
void om_cgest_init(om_cgest *g, uint16_t held);
/* One sample per frame (held: pressed = 1). Returns 1 on the frame C-alone is released. */
int om_cgest_step(om_cgest *g, uint16_t held, uint16_t c_mask);
#endif
