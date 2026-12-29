/* menu/pop/pontiles.h -- the Aether Online popup's baked tiles: the Card Manager's shipped logos, for a folder whose
 * ART.PAK row is one of them (its CRC). pontiles.c is made by tools/omsat/pontiles.py. BSD-3-Clause. */
#ifndef OM_PONTILES_H
#define OM_PONTILES_H
#include <stdint.h>

#define OM_PON_NBAKE 3u
typedef struct {
    uint32_t crc;                           /* the hero's CRC-32: its ART.PAK row's blob_crc */
    uint16_t ncolors, nbytes;               /* the palette's words, the indices' PackBits bytes */
    const uint16_t *pal;                    /* RGB555 words, 0x0000 transparent */
    const uint8_t *rle;                     /* 64 x 64 indices, PackBits (n < 128: n + 1 literals; n > 128: 257 - n
                                             * times) */
} om_pon_bake;
extern const om_pon_bake om_pon_bakes[OM_PON_NBAKE];
#endif
