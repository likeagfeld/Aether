/* What a disc shows and how it goes back, apart (look.h): Aether's screens whenever it runs its own online screens
 * (anything but a MiSTer helper that loads discs); the Lite return only with no Aether guard. aether/tests/run.sh. */
#include <stdio.h>

#include "look.h"

static int fails, checks;
#define CHECK(c) do { checks++; if (!(c)) { fails++; printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); } } while (0)

int main(void)
{
    CHECK(sb_aether_look(0) && sb_lite_return(IGR_WHY_NO_GUARD, 0));            /* booted from any drive or menu */
    CHECK(sb_aether_look(0) && !sb_lite_return(IGR_WHY_SEAL, 0));               /* from Aether, In Game Reset off */
    CHECK(sb_aether_look(0) && !sb_lite_return(IGR_WHY_KEPT, 0));               /* from Aether, In Game Reset on */
    CHECK(!sb_aether_look(SB_CAP_LAUNCH) && !sb_lite_return(IGR_WHY_NO_GUARD, SB_CAP_LAUNCH));   /* a MiSTer helper */
    CHECK(sb_aether_look(SB_CAP_ROOMS | SB_CAP_PINGS));
    /* the HELLO caps: Aether's room needs the pings and the Ready mask, guard or not; only the return differs */
    CHECK(sb_hello_caps(1, 0, 0) & SB_CAP_PINGS);
    CHECK(sb_hello_caps(0, 0, 0) & SB_CAP_PINGS);
    CHECK(sb_hello_caps(0, 1, 1) & SB_CAP_PINGS);
    CHECK(!(sb_hello_caps(1, 0, 0) & SB_CAP_MENU_RETURN) && (sb_hello_caps(0, 0, 0) & SB_CAP_MENU_RETURN));
    CHECK(!(sb_hello_caps(1, 1, 0) & SB_CAP_LOADS_DISCS) && (sb_hello_caps(0, 1, 0) & SB_CAP_LOADS_DISCS) &&
          !(sb_hello_caps(0, 0, 0) & SB_CAP_LOADS_DISCS));
    CHECK((sb_hello_caps(1, 0, 1) & SB_CAP_SAVE) && (sb_hello_caps(0, 0, 1) & SB_CAP_SAVE) && !(sb_hello_caps(0, 0, 0) & SB_CAP_SAVE));
    /* the rooms' own seats: every game disc asks; Aether's menu, which uses SB_CAPS too, is not made to */
    CHECK(SB_CAP_ROOM_SEATS == 0x800000u && !(SB_CAPS & 0x800000u));
    for (int i = 0; i < 8; i++) CHECK(sb_hello_caps(i & 1, i & 2, i & 4) & 0x800000u);
    CHECK((sb_hello_caps(1, 0, 1) & SB_CAP_SAVE_PACKED) && !(sb_hello_caps(0, 1, 0) & SB_CAP_SAVE_PACKED));
    printf("test_look: %d checks, %d failed\n", checks, fails);
    return fails != 0;
}
