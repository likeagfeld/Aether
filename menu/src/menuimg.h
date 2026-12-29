/* menu/src/menuimg.h -- where Aether's own image is on the card. The Card Manager and tools/omsat keep one of the two.
 * The launcher's return and relaunch look for OM_IMG_ALT first (relaunch.c menu_disc); the menu's loader reads
 * OM_IMG_MAIN first and goes to OM_IMG_ALT for a file that is not in it (popup.c om_disc_load). BSD-3-Clause. */
#ifndef OM_MENUIMG_H
#define OM_MENUIMG_H
#include <stdint.h>
#define OM_IMG_ALT  "/aether/Aether.iso"      /* launched from another menu, which owns /autoboot.iso */
#define OM_IMG_MAIN "/autoboot.iso"           /* the Satiator's own menu boots it */
/* Aether's image by its ISO volume identifier (tools/sbuild.py -volid; ECMA-119 8.4.6: 32 bytes at 40 of the PVD,
 * space-padded): the loader reads that sector anyway, so telling another menu's /autoboot.iso from Aether's costs no
 * card command. Kai's reads "SatiatorMenuKai", Rings' "SaturnApp". */
#define OM_IMG_VOLID "AETHER"
/* Is this run the one launched from another menu? known_alt as below; nothing read yet (< 0): the card is asked
 * only when ask (a launch, a settings screen), and a start asks nothing. Per-game saves follow it (settings.h). */
static inline int om_img_other(int known_alt, int ask, int (*exists)(const char *path))
{
    return known_alt >= 0 ? known_alt : ask ? exists(OM_IMG_ALT) != 0 : 0;
}
/* The one-time saves note at a start (liststart.c): shown when it was not shown yet, this is not the quick return to a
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
