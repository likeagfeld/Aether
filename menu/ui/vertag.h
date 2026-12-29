/* menu/ui/vertag.h -- the "FARKUS & RUDGER" / "0.3 BETA N" tag of the startup screens (bootplay.c, interstitial.c),
 * never in the menu. Its VRAM slot (OM_VRAM_VERTAG) is outside the range they overwrite. BSD-3-Clause. */
#ifndef OM_VERTAG_H
#define OM_VERTAG_H
#include <stdint.h>
void om_vertag_init(void);      /* rasterise once; cheap to call again (does nothing the second time) */
/* Draw right-aligned inside the 8 px safe area. bg: the RGB555 under the tag; a256: 256 = the tag's full (40 %) level,
 * 0 = not drawn. */
void om_vertag_draw(uint16_t bg, uint32_t a256, int z);
#endif
