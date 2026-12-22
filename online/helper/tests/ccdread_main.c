/* ccdread_main.c - cdread.c on the host for test_cdread against fakecd.c (argv: fake_args). Reads 3 sectors at
 * lba 100 and prints "ret R ok|bad S H" (S: simulated seconds, H: fakecd.h trace), then the stage's lines. */
#include <stdint.h>
#include <stdio.h>

#include "cdread.h"
#include "fakecd.h"

static void cdf_line(unsigned long a, unsigned long b, unsigned long c, unsigned long d)
{
    printf("%08lX %08lX %08lX %08lX\n", a & 0xFFFFFFFFul, b & 0xFFFFFFFFul, c & 0xFFFFFFFFul, d & 0xFFFFFFFFul);
}
#define CDF_HOST
#include "cdsay.h"

int main(int argc, char** argv)
{
    static uint32_t out[3 * 512];
    fake_args(argc, argv);
    int r = cd_start();
    if (!r) r = cd_read(100, 3, out, sizeof out);
    int good = 1;
    for (uint32_t k = 0; k < 3 * 512; k++) good &= out[k] == fake_word(250u + k / 512, k % 512);
    printf("ret %d %s %.1f %08X\n", r, good ? "ok" : "bad", (double)now_ns / 1e9, (unsigned)trace);
    cd_say(CDF_LAUNCHER, cd_said());
    return 0;
}
