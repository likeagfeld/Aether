/* menu/src/onboot.h -- the boot's Online start (onlinerow.c), pure. b/n: ONLINE.INI's bytes (onini.h; have: it was
 * read); debug: /aether/DEBUG.INI is there (test cards only). *clear_ret = 1: the caller clears ret. BSD-3-Clause. */
#ifndef OM_ONBOOT_H
#define OM_ONBOOT_H
#include <stdint.h>

enum { OM_OB_NONE, OM_OB_AUTO, OM_OB_BACK };

/* The warm return's mark (omlayout.h OM_WARM_MARK): the two longs as read. Power-on RAM never passes. */
static inline int om_warm_mark(uint32_t a, uint32_t b) { return a == 0x4F4D5752u && b == ~0x4F4D5752u; }

/* Where a warm return goes; the launcher's line for it stands on its picture, and the menu goes on with both (omlayout.h
 * OM_WARM_NOTE: a byte, then the line) */
enum { OM_BACK_NONE, OM_BACK_LIST, OM_BACK_ROOM };
#define OM_BACK_LINE   47u
#define OM_BACK_PATH   "/aether/BACK.TXT"   /* the room's line, written as its game starts; only ret=1 makes it count */

/* The quick boot (no folder check, no 4 s loading screen): only after a room's game. ret=1 may be days old, so it
 * needs a sign from this power-on: the warm return's mark (a BIOS start clears it) or a kept call (nlpower.h) */
static inline int om_boot_quick(int ob, int warm, int kept) { return ob == OM_OB_BACK && (warm || kept); }

/* The boot's loading screen stays up this long, in V-blanks (interstitial.c): 4 s, or the quick boot's 0.4 s, when it
 * shows at all. */
#define OM_BOOT_UI_NTSC  240u
#define OM_BOOT_UI_PAL   200u
#define OM_BOOT_UI_QUICK 24u
static inline uint32_t om_boot_min_ui(int quick, int tv50)
{
    return quick ? OM_BOOT_UI_QUICK : tv50 ? OM_BOOT_UI_PAL : OM_BOOT_UI_NTSC;
}

static inline int om_onboot(const char *b, uint32_t n, int have, int debug, int *clear_ret)
{
    int r = OM_OB_NONE;
    *clear_ret = 0;
    if (have && n >= 10) {
        r = b[9] == '1' ? OM_OB_AUTO : OM_OB_NONE;
        if (n >= 26 && b[25] == '1') {
            *clear_ret = 1;
            r = OM_OB_BACK;
        }
    }
    if (r == OM_OB_NONE && debug) r = OM_OB_AUTO;
    return r;
}
#endif
