/* menu/app/popup.h -- the menu's side of the in-menu popups. BSD-3-Clause. */
#ifndef OM_POPUP_H
#define OM_POPUP_H
#include <stdint.h>
#include "popabi.h"

#define OM_POP_E_NONE  -170                 /* no POPUP.BIN in the menu's disc image (or no image) */
#define OM_POP_E_BUILD -171                 /* POPUP.BIN is another build's (its CRC is not this menu's) */

#define OM_POP_CRC_UNSET 0x504F5021u      /* "POP!": om_pop_crc before tools/sbuild.py patches it */
extern volatile uint32_t om_pop_crc;        /* patched by tools/sbuild.py: CRC-32 of this build's POPUP.BIN */
#define OM_DIAG_CRC_UNSET 0x44494121u     /* "DIA!": om_diag_crc before tools/sbuild.py patches it */
extern volatile uint32_t om_diag_crc;       /* the same for DIAG.BIN */

/* scratch: 4-aligned, >= 8 KB (the disc's directory; the caller's arena). 0 = open, < 0 = closed (why: a line) */
int om_pop_open(const om_pop_req *r, uint8_t *scratch, char *why, uint32_t why_cap);
int om_pop_active(void);
/* The file `name` of the menu's disc into dst (cache-through; at most max bytes, whole sectors): 0,
 * OM_POP_E_NONE (no disc image or no such file) or an rc. scratch as om_pop_open's. */
int om_disc_load(uint8_t *scratch, const char *name, uint32_t dst, uint32_t max);
int om_disc_read(uint8_t *scratch, const char *name, uint32_t dst, uint32_t max, uint32_t *len);   /* and its size */
/* a file too large for one read: where it is, then n sectors from lba */
int om_disc_find(uint8_t *scratch, const char *name, uint32_t *lba, uint32_t *size);
int om_disc_at(uint32_t lba, uint32_t dst, uint32_t n);
/* Which image om_disc_load reads in this run: 1 /aether/Aether.iso, 0 /autoboot.iso, -1 no load has found a file yet.
 * forget: asked again at the next load (the host tests change the card under a running menu; a console cannot). */
int om_pop_image_alt(void);
void om_pop_image_forget(void);
/* OM_LW_LBG is overwritten: the caller re-requests its art. */
#define OM_POP_E_ABORT -172
int om_pop_setup(om_pop_setup_req *q, int (*abort)(void));   /* popabi.h; trip_msg written by the run */
/* OM_LW_LBG is overwritten: the caller re-requests its art, and the next popup reads POPUP.BIN again. */
int om_pop_ready(uint8_t *scratch);
int om_pop_diag_ready(uint8_t *scratch, char *why, uint32_t why_cap);
int om_pop_diag(uint8_t area, void *work, uint32_t work_cap);   /* 0: shown and left */
uint32_t om_pop_key(uint16_t press, uint16_t rep);   /* OM_POP_*; OM_POP_CLOSED: closed (the stage is free again) */
void om_pop_draw(uint16_t vis, uint32_t frame);
void om_pop_abort(void);                    /* closed without its key (the soft reset): the working folder back to "/" */
#endif
