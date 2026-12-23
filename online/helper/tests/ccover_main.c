/* ccover_main.c - aether/cover.c's read on the host for test_cover_read against fakecd.c (argv: fake_args). Prints
 * "ret R S H" (S: simulated seconds, H: fakecd.h trace), then its line to the helper. */
#include <stdint.h>
#include <stdio.h>

#include "aether/cover.h"
#include "fakecd.h"

uint32_t host_vram[53248 / 4];

static void cdf_line(unsigned long a, unsigned long b, unsigned long c, unsigned long d)
{
    printf("%08lX %08lX %08lX %08lX\n", a & 0xFFFFFFFFul, b & 0xFFFFFFFFul, c & 0xFFFFFFFFul, d & 0xFFFFFFFFul);
}
#define CDF_HOST
#include "aether/coversay.h"

int main(int argc, char** argv)
{
    uint16_t w, h;
    fake_args(argc, argv);
    int r = cover_load(0, &w, &h);
    printf("ret %d %.1f %08X\n", r, (double)now_ns / 1e9, (unsigned)trace);
    (void)cd_say;                       /* the other stages' lines */
    cd_say_cover(&cover_said);
    return 0;
}
