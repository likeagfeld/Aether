/* br_vs.h on the host: one command per input line, one answer per line (test_br_vs.py). The match persists.
 *   new                    a fresh match; answers "ok"
 *   step HIT0 HIT1         one game step: seat N was hit (1) or not (0); answers -2 (playing), -1 (over: showing the
 *                          winner), 2 (to MODE SELECT, once) or 3 (left: nothing more to do)
 *   row CAP                MODE SELECT's VS MODE row for the init's cursor cap (-1: none)
 *   state                  hits0 hits1 winner (-1 none)
 *   box X Y Z W H D        the arena camera's position (16.16) kept inside a W x H x D cell map; answers X Y Z
 */
#include <stdio.h>
#include <string.h>

#include "br_vs.h"

int main(void)
{
    char cmd[32];
    unsigned int a, b;
    long p[3];
    int w, h, d;
    br_vs m;

    br_vs_new(&m);
    while (scanf("%31s", cmd) == 1) {
        if (!strcmp(cmd, "new")) {
            br_vs_new(&m);
            puts("ok");
        } else if (!strcmp(cmd, "step") && scanf("%u %u", &a, &b) == 2) {
            printf("%d\n", br_vs_step(&m, (int)a, (int)b));
        } else if (!strcmp(cmd, "row") && scanf("%u", &a) == 1) {
            printf("%d\n", br_vs_row((int)a));
        } else if (!strcmp(cmd, "box") && scanf("%ld %ld %ld %d %d %d", &p[0], &p[1], &p[2], &w, &h, &d) == 6) {
            br_vs_box(p, w, h, d);
            printf("%ld %ld %ld\n", p[0], p[1], p[2]);
        } else if (!strcmp(cmd, "state")) {
            printf("%u %u %d\n", m.hits[0], m.hits[1], br_vs_winner(&m));
        } else {
            puts("?");
            return 1;
        }
        fflush(stdout);
    }
    return 0;
}
