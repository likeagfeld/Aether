/* menu/launcher/le.h -- little-endian conversions for the Satiator .desc format. BSD-3-Clause. */
#ifndef OM_LE_H
#define OM_LE_H
#include <stdint.h>
#include <string.h>
static inline uint16_t om_le16(uint16_t v) { uint8_t b[2] = { (uint8_t)v, (uint8_t)(v >> 8) }; uint16_t r; memcpy(&r, b, 2); return r; }
static inline uint32_t om_le32(uint32_t v)
{
    uint8_t b[4] = { (uint8_t)v, (uint8_t)(v >> 8), (uint8_t)(v >> 16), (uint8_t)(v >> 24) };
    uint32_t r;
    memcpy(&r, b, 4);
    return r;
}
#undef htole16
#undef htole32
#define htole16(x) om_le16((uint16_t)(x))
#define htole32(x) om_le32((uint32_t)(x))
#endif
