/* menu/src/vrtile.h -- the virtual root folders' built-in art tiles. BSD-3-Clause. */
#ifndef OM_VRTILE_H
#define OM_VRTILE_H
#include <stdint.h>
#define OM_VRT_W 160u
#define OM_VRT_H 160u
#define OM_VRT_ROLES 5            /* 0 base, 1 accent, 2 highlight, 3 gold, 4 white */
#define OM_VRT_ONLINE 5           /* the tile after the five virtual roots': the Aether Online row (ui/art.c) */
int om_vrtile_open(const uint8_t *file, uint32_t len, const uint8_t **tiles, uint32_t *tiles_len);
int om_vrtile_decode(const uint8_t *blob, uint32_t len, unsigned i, const uint16_t roles[OM_VRT_ROLES], uint16_t *out);
#endif
