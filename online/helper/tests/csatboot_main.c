/* csatboot_main.c - satboot.c's disc_ip on the host for test_satboot against fakecd.c (argv: fake_args). Reads the
 * 16 IP sectors and puts them back; prints "ret R ok|bad S" (S: simulated seconds). */
#include <stdint.h>
#include <stdio.h>

#include "fakecd.h"
#include "satboot.c"

static void cdf_line(unsigned long a, unsigned long b, unsigned long c, unsigned long d)
{
    printf("%08lX %08lX %08lX %08lX\n", a & 0xFFFFFFFFul, b & 0xFFFFFFFFul, c & 0xFFFFFFFFul, d & 0xFFFFFFFFul);
}
#define CDF_HOST
#include "cdsay.h"

int main(int argc, char** argv)
{
    fake_args(argc, argv);
    int r = disc_ip(0);                                       /* area 0: no region rewrite */
    uint32_t sum = 0;
    int good = 1;
    for (uint32_t k = 0; k < IP_SECTORS * 512u; k++) {
        good &= IPBUF[k] == fake_word(150u + k / 512u, k % 512u);
        sum = sum * 31u + IPBUF[k];
    }
    good &= put_words == IP_SECTORS * 512u && put_sum == sum;
    printf("ret %d %s %.1f %08X\n", r, good ? "ok" : "bad", (double)now_ns / 1e9, (unsigned)trace);
    if (host_said.magic == CD_SAID) cd_say(CDF_SATBOOT, &host_said);
    return 0;
}
