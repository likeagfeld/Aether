/* menu/app/popup.h -- the menu's side of the in-menu popups (popabi.h): POPUP.BIN read from the menu's own disc
 * image into OM_LW_LBG, checked against the CRC-32 tools/sbuild.py patched into om_pop_crc, then called through its
 * header. The caller (folders.c) lends the card-scan work area and keeps OM_LW_STAGE untouched while it is open (no
 * art job, no LOADBG preload, no theme or settings write). Any failure leaves the popup closed: the caller falls back
 * to LAUNCHER.BIN's editor and save manager (the hand-off). BSD-3-Clause. */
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
/* the console setup file (/aether/DIAG.TXT, psetup.c) through DIAG.BIN (0.2; it was POPUP.BIN's), not while a popup
 * is open: loaded (scratch the arena) unless still intact, then run at once; the next popup reads POPUP.BIN. abort is asked between the load's sector reads: 1 stops it
 * (OM_POP_E_ABORT; the caller tries again later). OM_LW_LBG is overwritten: the caller re-requests its art. */
#define OM_POP_E_ABORT -172
int om_pop_setup(om_pop_setup_req *q, int (*abort)(void));   /* popabi.h; trip_msg written by the run */
/* not while a popup is open: om_pop_ready loads POPUP.BIN (scratch as om_pop_open's) unless it is still intact and
 * zeroes its .bss: 0, or < 0 (not loaded; the caller names the rc). om_pop_diag_ready does the same with DIAG.BIN (the
 * diagnostics, popabi.h), why its line when < 0: "No DIAG.BIN on the menu's disc" (OM_POP_E_NONE) or "DIAG.BIN is
 * another build's" (OM_POP_E_BUILD), else "DIAG.BIN could not be read". Their sector reads refill the music (om_audio_tick), so a caller that needs the SD
 * quiet quiets it after this, before the run. om_pop_diag checks DIAG.BIN is still there and this build's
 * (OM_POP_E_BUILD: never entered) and returns when the screen is left. OM_LW_LBG is overwritten: the caller re-requests
 * its art, and the next popup reads POPUP.BIN again. */
int om_pop_ready(uint8_t *scratch);
int om_pop_diag_ready(uint8_t *scratch, char *why, uint32_t why_cap);
int om_pop_diag(uint8_t area, void *work, uint32_t work_cap);   /* 0: shown and left */
uint32_t om_pop_key(uint16_t press, uint16_t rep);   /* OM_POP_*; OM_POP_CLOSED: closed (the stage is free again) */
void om_pop_draw(uint16_t vis, uint32_t frame);
void om_pop_abort(void);                    /* closed without its key (the soft reset): the working folder back to "/" */
#endif
