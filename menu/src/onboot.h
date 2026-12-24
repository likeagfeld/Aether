/* menu/src/onboot.h -- the boot's Online start (folders.c), pure: going online is the user's choice (2026-12-10). b/n:
 * ONLINE.INI's bytes ("at_start=X\npop_all=Y\nret=Z\n", onnet.c and folders.c online_ret write it; have: it was read),
 * debug: /aether/DEBUG.INI is there (our test cards and kit only). OM_OB_BACK: the boot after a room's game (ret=1,
 * byte 25), *clear_ret = 1: the caller writes '0' there (read once); OM_OB_AUTO: "Go online at start" (at_start=1,
 * byte 9) or DEBUG.INI; OM_OB_NONE: nothing is dialled. Host-tested: test_onboot.c. BSD-3-Clause. */
#ifndef OM_ONBOOT_H
#define OM_ONBOOT_H
#include <stdint.h>

enum { OM_OB_NONE, OM_OB_AUTO, OM_OB_BACK };

/* The warm return's mark (omlayout.h OM_WARM_MARK): the two longs as read. Power-on RAM never passes. */
static inline int om_warm_mark(uint32_t a, uint32_t b) { return a == 0x4F4D5752u && b == ~0x4F4D5752u; }

/* The quick boot (no folder check, no 4 s loading screen): only the return to a room after its game. ret=1 alone may be
 * days old (the console switched off inside the game), so it needs a sign from this same power-on: the warm return's mark
 * (the BIOS clears that memory at every start) or the NetLink still holding the game's call (nlpower.h). */
static inline int om_boot_quick(int ob, int warm, int kept) { return ob == OM_OB_BACK && (warm || kept); }

/* The boot's loading screen stays up this long, in V-blanks (interstitial.c): the owner's 4 s, or the quick boot's 0.4 s,
 * when it shows at all. */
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
