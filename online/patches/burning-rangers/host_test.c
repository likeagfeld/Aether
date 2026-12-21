/* br_logic.h on the host: one command per input line, one answer per line (test_br_logic.py). The team persists.
 *   new POOL               a fresh team with POOL crystals; answers "ok"
 *   step DOWN0 DOWN1       one game step with each seat down (1) or up (0); answers -1 (game over) or the respawn mask
 *   collect SEAT N         SEAT picks up N crystals
 *   rescue SEAT            SEAT rescues a survivor
 *   state                  pool rescues got0 got1 saved0 saved1
 *   view SEAT              the seat this console's camera, HUD and navigation follow
 *   down PARTNER           a seat goes down (its partner down: 1): answers 1 if that ends the run, else 0
 */
#include <stdio.h>
#include <string.h>

#include "br_logic.h"

int main(void)
{
    char cmd[32];
    unsigned int a, b;
    br_team t;

    memset(&t, 0, sizeof t);
    while (scanf("%31s", cmd) == 1) {
        if (!strcmp(cmd, "new") && scanf("%u", &a) == 1) {
            memset(&t, 0, sizeof t);
            t.pool = (unsigned short)a;
            puts("ok");
        } else if (!strcmp(cmd, "step") && scanf("%u %u", &a, &b) == 2) {
            printf("%d\n", br_step(&t, (int)a, (int)b));
        } else if (!strcmp(cmd, "collect") && scanf("%u %u", &a, &b) == 2) {
            br_collect(&t, (int)a, (int)b);
            puts("ok");
        } else if (!strcmp(cmd, "rescue") && scanf("%u", &a) == 1) {
            br_rescue(&t, (int)a);
            puts("ok");
        } else if (!strcmp(cmd, "state")) {
            printf("%u %u %u %u %u %u\n", t.pool, t.rescues, t.got[0], t.got[1], t.saved[0], t.saved[1]);
        } else if (!strcmp(cmd, "down") && scanf("%u", &a) == 1) {
            printf("%d\n", br_down_ends(&t, (int)a));
        } else if (!strcmp(cmd, "view") && scanf("%u", &a) == 1) {
            printf("%d\n", br_view_seat((int)a));
        } else {
            puts("?");
            return 1;
        }
        fflush(stdout);
    }
    return 0;
}
