/* Host build of bupraw.c for test_bupraw.py: reads a 32 KB logical image from stdin, prints the save as hex.
 * Args: NAME [MAX [DEFAULT_HEX]]: with DEFAULT_HEX, what bupraw_share offers a session instead.
 * Args: --own MINE GOT OWN [MINE_CRC GOT_CRC]: bupraw_own's answer.
 * Args: --session NAME MAX GOT OWN [SAVE_HEX]: bupraw_session's answer, then bupraw_block's block written over an
 * earlier session's (a 16-byte save, own). */
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include "bupraw.h"

static int session(char** a, int argc)
{
    static uint8_t save[16384], block[16384 + 64];
    int max = atoi(a[1]), got = atoi(a[2]), own = atoi(a[3]), k = 0;
    for (const char* h = argc > 4 ? a[4] : ""; h[0] && h[1] && k < (int)sizeof(save); h += 2) {
        unsigned v;
        if (sscanf(h, "%2x", &v) != 1) return 2;
        save[k++] = (uint8_t)v;
    }
    memset(block, 0xEE, sizeof(block));
    memcpy(block, "SAV1\0\x10\0\1", 8);
    int n = bupraw_session(save, got, a[0], max);
    int len = bupraw_block(block, save, n, own);
    printf("%d ", n);
    for (int i = 0; i < len; i++) printf("%02x", block[i]);
    printf("\n");
    return 0;
}

static uint8_t img[32768];
static uint8_t rd(uint32_t i) { return img[i % sizeof(img)]; }

int main(int argc, char** argv)
{
    static uint8_t out[8192];
    if (argc > 5 && !strcmp(argv[1], "--session")) return session(argv + 2, argc - 2);
    if (argc > 4 && !strcmp(argv[1], "--own"))
        return !printf("%d\n", bupraw_own(atoi(argv[2]), argc > 6 ? (uint32_t)strtoul(argv[5], 0, 16) : 7u,
                                          atoi(argv[3]), argc > 6 ? (uint32_t)strtoul(argv[6], 0, 16) : 7u, atoi(argv[4])));
    if (fread(img, 1, sizeof(img), stdin) != sizeof(img)) return 2;
    static uint8_t def[8192];
    int max = argc > 2 ? atoi(argv[2]) : (int)sizeof(out), deflen = 0;
    int n = bupraw_find(rd, argv[1], out, max);
    if (argc > 3) {
        for (const char* h = argv[3]; h[0] && h[1] && deflen < (int)sizeof(def); h += 2) {
            unsigned v;
            if (sscanf(h, "%2x", &v) != 1) return 2;
            def[deflen++] = (uint8_t)v;
        }
        n = bupraw_share(out, n, max, deflen ? def : 0, deflen);
    }
    printf("%d ", n);
    for (int i = 0; i < n; i++) printf("%02x", out[i]);
    printf("\n");
    return 0;
}
