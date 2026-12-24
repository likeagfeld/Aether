/* ast_logic.h and ast_gate.h on the host, driven by test_astal.py: one command per line, one answer per line.
 *   local D0..D7 I0..I3     this console's pad from the library's answer (hex)
 *   put PAD                 the four bytes a port gets for a bundle's pad
 *   gate                    both consoles' gates at the start
 *   ask K Q YES             console K's game asks question Q, its own answer YES: 1 when it opens
 *   say K                   the bits its pad carries at the next run
 *   take K SEATS P0 P1      the run's bundle */
#include <stdio.h>
#include <string.h>

#include "ast_gate.h"
#include "ast_logic.h"

int main(void)
{
    static struct gate g[2];
    unsigned v[12], i;
    unsigned char b[12];
    unsigned short row[2];
    char cmd[16];

    while (scanf("%15s", cmd) == 1) {
        if (!strcmp(cmd, "local")) {
            for (i = 0; i < 12 && scanf("%x", &v[i]) == 1; i++)
                b[i] = (unsigned char)v[i];
            printf("%04x\n", (unsigned)ast_local(b, b + 8));
        } else if (!strcmp(cmd, "put") && scanf("%x", &v[0]) == 1) {
            ast_put(b, v[0]);
            printf("%02x%02x%02x%02x\n", b[0], b[1], b[2], b[3]);
        } else if (!strcmp(cmd, "gate")) {
            memset(g, 0, sizeof g);
            printf("ok\n");
        } else if (!strcmp(cmd, "ask") && scanf("%u %u %u", &v[0], &v[1], &v[2]) == 3) {
            printf("%d\n", gate_ask(&g[v[0]], (int)v[1], (int)v[2]));
        } else if (!strcmp(cmd, "say") && scanf("%u", &v[0]) == 1) {
            printf("%x\n", gate_say(&g[v[0]]));
        } else if (!strcmp(cmd, "take") && scanf("%u %u %x %x", &v[0], &v[1], &v[2], &v[3]) == 4) {
            row[0] = (unsigned short)v[2];
            row[1] = (unsigned short)v[3];
            gate_take(&g[v[0]], row, (int)v[1]);
            printf("ok\n");
        } else {
            printf("?\n");
        }
        fflush(stdout);
    }
    return 0;
}
