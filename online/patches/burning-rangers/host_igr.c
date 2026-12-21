/* br_igr.h on the host (test_br_igr.py): a fake stub home and three parts of the sizes argv[1..3] give. One command per
 * line, one answer per line:
 *   seal       the home holds 0x152 longs summing to the seal; answers "ok"
 *   keep       br_igr_keep (hook_boot's); answers "ok"
 *   load       the game's loader writes over the home; answers "ok"
 *   damage I   long I of the copy (parts in order) changes; answers "ok"
 *   put        br_igr_put (ls_sysres's, before the guard); answers 1 (put back) or 0
 *   home       1 if the home is the sealed one again, else 0; then the home's sum (hex)
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "br_igr.h"

static unsigned int home[BR_IGR_LONGS], sealed[BR_IGR_LONGS];

int main(int argc, char **argv)
{
    char cmd[16];
    unsigned int n[BR_IGR_PARTS], s, i;
    br_igr_part pt[BR_IGR_PARTS];
    int k;

    for (k = 0; k < BR_IGR_PARTS; k++) {
        n[k] = argc > 1 + k ? (unsigned int)atoi(argv[1 + k]) : 0;
        pt[k].p = calloc(n[k] ? n[k] : 1, sizeof(unsigned int));
        pt[k].n = n[k];
    }
    while (scanf("%15s", cmd) == 1) {
        if (!strcmp(cmd, "seal")) {
            for (i = 0, s = 0; i < BR_IGR_LONGS - 1; i++)
                s += sealed[i] = 0x4F4D0000u + i * 0x01010101u;
            sealed[BR_IGR_LONGS - 1] = BR_IGR_SEAL - s;
            memcpy(home, sealed, sizeof home);
            puts("ok");
        } else if (!strcmp(cmd, "keep")) {
            br_igr_keep(home, pt);
            puts("ok");
        } else if (!strcmp(cmd, "load")) {
            for (i = 0; i < BR_IGR_LONGS; i++)
                home[i] = 0xC0DE0000u ^ i;
            puts("ok");
        } else if (!strcmp(cmd, "damage") && scanf("%u", &i) == 1) {
            for (k = 0; k < BR_IGR_PARTS && i >= pt[k].n; k++)
                i -= pt[k].n;
            if (k < BR_IGR_PARTS)
                pt[k].p[i] ^= 0x10u;
            puts("ok");
        } else if (!strcmp(cmd, "put")) {
            printf("%d\n", br_igr_put(home, pt));
        } else if (!strcmp(cmd, "home")) {
            for (i = 0, s = 0; i < BR_IGR_LONGS; i++)
                s += home[i];
            printf("%d %08x\n", !memcmp(home, sealed, sizeof home), s);
        } else {
            puts("?");
            return 1;
        }
        fflush(stdout);
    }
    return 0;
}
