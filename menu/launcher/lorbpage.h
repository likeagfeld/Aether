/* menu/launcher/lorbpage.h -- the orbiting logo's pages (lorbpage.c, .lui: never after launch step 9): its art and the
 * step-9 stash (lorb.h). BSD-3-Clause. */
#ifndef OM_LORBPAGE_H
#define OM_LORBPAGE_H
#include <stdint.h>

/* the eye frame now shown on NBG1 (VRAM and CRAM), averaged over the scene's area: what the logo and text blend into */
uint16_t om_orbp_bg(int compact);
/* the logo blended over bg into NBG0's hidden columns and halved into the stash, with three faces and the CRC; 0 = done */
int om_orbp_stash(uint16_t bg);
#endif
