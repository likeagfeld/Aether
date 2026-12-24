/* Host driver for savepack.c, for test_saves.py. One command per stdin line, one result line on stdout:
 *   pack MAX HEX   -> "N PAST HEX": savepack's answer, bytes written past MAX, what it packed
 *   unpack MAX HEX -> the same of savepack_unpack; "READ" when bytes past the input changed the answer */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "savepack.h"

#define ROOM 0x8000

static char line[4 * ROOM];
static uint8_t in[ROOM + 256], out[2][ROOM + 256];

static int hex(const char* h)
{
    int n = 0;
    unsigned v;
    for (; h[0] && h[1] && n < ROOM && sscanf(h, "%2x", &v) == 1; h += 2) in[n++] = (uint8_t)v;
    return n;
}

int main(void)
{
    static savepack_work_t w;
    setvbuf(stdout, 0, _IOLBF, 0);
    while (fgets(line, sizeof(line), stdin)) {
        char cmd[16];
        int max = 0, at = 0, r[2], past = 0;
        if (sscanf(line, "%15s %d %n", cmd, &max, &at) < 2) continue;
        int n = hex(line + at);
        for (int k = 0; k < 2; k++) {           /* twice, with other bytes after the input and work left as it was */
            memset(in + n, k ? 0xFF : 0, 256);
            memset(out[k], 0xEE, sizeof(out[k]));
            r[k] = cmd[0] == 'p' ? savepack(in, n, out[k], max, &w) : savepack_unpack(in, n, out[k], max);
        }
        for (int i = max; i < (int)sizeof(out[0]); i++) past += out[0][i] != 0xEE;
        if (r[0] != r[1] || memcmp(out[0], out[1], sizeof(out[0]))) { printf("READ\n"); continue; }
        printf("%d %d ", r[0], past);
        for (int i = 0; i < r[0]; i++) printf("%02x", out[0][i]);
        printf("\n");
    }
    return 0;
}
