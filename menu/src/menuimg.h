/* menu/src/menuimg.h -- where Aether's own image is on the card: the launcher's return and relaunch, the menu's popups.
 * The Card Manager and tools/omsat keep one of the two. BSD-3-Clause. */
#ifndef OM_MENUIMG_H
#define OM_MENUIMG_H
#define OM_IMG_ALT  "/aether/Aether.iso"      /* launched from another menu, which owns /autoboot.iso */
#define OM_IMG_MAIN "/autoboot.iso"           /* the Satiator's own menu boots it */
static inline const char *om_menu_image(int (*exists)(const char *path))
{
    return exists(OM_IMG_ALT) ? OM_IMG_ALT : OM_IMG_MAIN;
}
#endif
