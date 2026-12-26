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
    for (int i = 0; i < 4; i++) {
        uint32_t c = sb_hello_caps(i & 1, i & 2);
        CHECK(c & SB_CAP_PINGS);
        CHECK(c & 0x800000u);           /* the rooms' own seats: every game disc asks */
        CHECK(!(i & 1) == !!(c & SB_CAP_MENU_RETURN));
        CHECK(!(c & SB_CAP_LOADS_DISCS));
        CHECK((c & (SB_CAP_SAVE | SB_CAP_SAVE_PACKED)) == (i & 2 ? SB_CAP_SAVE | SB_CAP_SAVE_PACKED : 0));
    }
    CHECK(SB_CAP_ROOM_SEATS == 0x800000u && !(SB_CAPS & 0x800000u));    /* Aether's menu uses SB_CAPS too */
    printf("test_look: %d checks, %d failed\n", checks, fails);
    return fails != 0;
}
