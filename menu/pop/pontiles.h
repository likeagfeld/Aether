/* menu/pop/pontiles.h -- the Aether Online popup's baked folder tiles (DIAG.BIN): the 64 x 64 tile of each of the Card
 * Manager's three shipped bucket logos (Aether Online Games, Classic Online, Online Homebrew), made at build time by
 * tools/omsat/pontiles.py from manager/VibeMenuCardManager.Core/Online/Art/ (pontiles.c, generated). A folder whose
 * ART.PAK row is one of these logos (hero alone, 160 x 160, its blob CRC the bake's) is drawn from here at open, with
 * no card read (pon.c). The tile: a palette of RGB555 words (0x0000 transparent) and the 4,096 palette indices in
 * PackBits (a byte n < 128: n + 1 literal indices follow; n > 128: the next index 257 - n times). BSD-3-Clause. */
#ifndef OM_PONTILES_H
#define OM_PONTILES_H
#include <stdint.h>

#define OM_PON_NBAKE 3u
typedef struct {
    uint32_t crc;                           /* the hero's CRC-32: its ART.PAK row's blob_crc */
    uint16_t ncolors, nbytes;               /* the palette's words, the indices' PackBits bytes */
    const uint16_t *pal;
    const uint8_t *rle;
} om_pon_bake;
extern const om_pon_bake om_pon_bakes[OM_PON_NBAKE];
#endif
