/* ccdread_main.c - cdread.c on the host for test_cdread against fakecd.c (argv: fake_args). Reads 3 sectors at
 * lba 100 and prints "ret R ok|bad S" (S: simulated seconds). */
#include <stdint.h>
#include <stdio.h>

#include "cdread.h"
#include "fakecd.h"

int main(int argc, char** argv)
{
    static uint32_t out[3 * 512];
    fake_args(argc, argv);
    int r = cd_start();
    if (!r) r = cd_read(100, 3, out, sizeof out);
    int good = 1;
    for (uint32_t k = 0; k < 3 * 512; k++) good &= out[k] == fake_word(250u + k / 512, k % 512);
    const cd_report_t* p = &cd_report;
    printf("ret %d %s %.1f %u %02X %04X%04X%04X%04X %04X%04X %u %u\n", r, good ? "ok" : "bad", (double)now_ns / 1e9,
           (unsigned)p->step, (unsigned)p->op, p->cr[0], p->cr[1], p->cr[2], p->cr[3], p->play[0], p->play[1],
           (unsigned)p->early_n, (unsigned)p->busy_n);
    return 0;
}
