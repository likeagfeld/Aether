/* p2file_host.c - ../../../sb/p2file.c on the host. BLOCKS MATCH_ID IP: IP is put at 0x06002000 of a 64 KB memory at 0x06000000, the
 * adapter block is looked for and put in place; prints "none", "bad", "no" (a place holds something else) or "ok", then writes the memory to stdout's
 * file OUT (4th argument). test_adapterfile.py runs it. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define P2FILE_HOST
static unsigned char ram[0x10000];
static void *mem(unsigned a) { if (a < 0x06000000u || a >= 0x0600F000u) { printf("outside %X\n", a); exit(1); } return ram + (a & 0xFFFF); }

/* sbc.c's: zlib's CRC-32, 0 as 1. p begins at a turned long, so byte i of the file is at i ^ 3. */
static uint32_t sbc_disc_id(const uint8_t *p, uint32_t n)
{
    uint32_t c = 0xFFFFFFFFu, i;
    int k;

    for (i = 0; i < n; i++)
        for (c ^= p[i ^ 3u], k = 0; k < 8; k++)
            c = c >> 1 ^ (0xEDB88320u & (0u - (c & 1u)));
    c = ~c;
    return c ? c : 1u;
}
#include "../../../sb/p2file.c"

/* The Saturn's longs on this PC: the file's words are turned for the arithmetic, and their bytes kept for memory. */
int main(int argc, char **argv)
{
    static unsigned char raw[4u * P2FILE_MAX];
    static uint32_t w[P2FILE_MAX];
    const uint32_t *file;
    int how;
    FILE *f = fopen(argv[1], "rb");
    uint32_t n = (uint32_t)fread(raw, 1, sizeof raw, f), i;

    fclose(f);
    if (argc != 5)
        return 2;
    f = fopen(argv[3], "rb");
    i = (uint32_t)fread(ram + 0x2000, 1, 0x4000, f);
    fclose(f);
    for (i = 0; i < 0x10000; i += 4) {      /* memory as the turned longs see it */
        uint32_t v = (uint32_t)ram[i] << 24 | ram[i + 1] << 16 | ram[i + 2] << 8 | ram[i + 3];
        memcpy(ram + i, &v, 4);
    }
    for (i = 0; i < n / 4u; i++)
        w[i] = (uint32_t)raw[4 * i] << 24 | raw[4 * i + 1] << 16 | raw[4 * i + 2] << 8 | raw[4 * i + 3];
    file = p2file_find(w, n, (uint32_t)strtoul(argv[2], 0, 16), &how);
    if (!file != (how != P2FILE_GOOD)) { puts("find"); return 1; }
    if (!file) { puts(how == P2FILE_BAD ? "bad" : "none"); return 0; }
    {
        static unsigned char was[sizeof ram];

        memcpy(was, ram, sizeof ram);
        if (!p2file_put(file, mem)) { puts(memcmp(was, ram, sizeof ram) ? "half" : "no"); return 0; }
    }
    for (i = 0; i < 0x10000; i += 4) {
        uint32_t v;
        memcpy(&v, ram + i, 4);
        ram[i] = (unsigned char)(v >> 24), ram[i + 1] = (unsigned char)(v >> 16), ram[i + 2] = (unsigned char)(v >> 8), ram[i + 3] = (unsigned char)v;
    }
    f = fopen(argv[4], "wb");
    fwrite(ram, 1, sizeof ram, f);
    fclose(f);
    puts("ok");
    return 0;
}
