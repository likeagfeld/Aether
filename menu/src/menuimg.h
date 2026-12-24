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
/* The one-time saves note is due: not shown yet, not the quick return to a room (card.h om_card_return), and the image
 * is the other-menu one. One path check at most, none in the first two cases. */
static inline int om_img_note_due(int shown, int room_return, int (*exists)(const char *path))
{
    return !shown && !room_return && exists(OM_IMG_ALT);
}
#endif
