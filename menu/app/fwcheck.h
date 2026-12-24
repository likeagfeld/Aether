/* menu/app/fwcheck.h -- the Satiator firmware read once after API mode. BSD-3-Clause. */
#ifndef OM_FWCHECK_H
#define OM_FWCHECK_H
#include <stdint.h>

void om_fw_capture(void);             /* main.c, right after s_mode succeeds: s_get_fw_version into a static */
int om_fw_status(void);               /* OM_FW_* against OM_FW_MIN_TESTED */
const char *om_fw_string(void);       /* as read ("" on a read failure) */
int om_fw_rc(void);
/* After SETTINGS.INI is loaded and before the interstitial hands over: the blocking notice (OLD and fw_check on; msg
 * then ""), else a status message into msg ("" when there is nothing to say). */
void om_fw_decide(int fw_check, char *msg, uint32_t cap);
/* The one-time note when Aether runs from /aether/Aether.iso (another menu launched it), the same kind of screen:
 * A continues. The caller remembers it (SETTINGS.INI img_note=on). */
void om_img_note(void);
#endif
