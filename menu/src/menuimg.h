/* menu/src/menuimg.h -- where Aether's own image is on the card: the launcher's return and relaunch, the menu's popups.
 * The Card Manager and tools/omsat keep one of the two. BSD-3-Clause. */
#ifndef OM_MENUIMG_H
#define OM_MENUIMG_H
#include <stdint.h>
#define OM_IMG_ALT  "/aether/Aether.iso"      /* launched from another menu, which owns /autoboot.iso */
#define OM_IMG_MAIN "/autoboot.iso"           /* the Satiator's own menu boots it */
static inline const char *om_menu_image(int (*exists)(const char *path))
{
    return exists(OM_IMG_ALT) ? OM_IMG_ALT : OM_IMG_MAIN;
}
/* The one-time saves note at a start (folders.c): shown when it was not shown yet, this is not the quick return to a
 * room (card.h om_card_return) and the image is the other-menu one; then marked and saved, here, so that neither can
 * be left out. known_alt: what this run's first read of the image found (popup.h om_pop_image_alt), so a start asks
 * the card nothing for the note; < 0 = nothing was read yet, and the card is asked once. Returns 1 when shown. */
static inline int om_img_note_run(uint8_t *shown, int room_return, int known_alt, int (*exists)(const char *path),
                                  void (*note)(void), void (*save)(void))
{
    if (*shown || room_return) return 0;
    if (!(known_alt >= 0 ? known_alt : exists(OM_IMG_ALT))) return 0;
    note();
    *shown = 1;
    save();
    return 1;
}
#endif
