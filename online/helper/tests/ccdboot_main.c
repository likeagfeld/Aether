/* ccdboot_main.c - cdboot.h's cdb_read on the host for test_cdboot against fakecd.c (argv: fake_args). Reads 3 sectors
 * at lba 100 and prints "ret R ok|bad S" (S: simulated seconds), then a failed read's report. unsigned long is 64 bits
 * here, so dst is an array of those. */
#include <stdint.h>
#include <stdio.h>

#include "fakecd.h"

static unsigned long rep[24];
static int reps;
static void host_report(unsigned long a, unsigned long b, unsigned long c, unsigned long d)
{
    unsigned long* p = rep + 4 * (reps++ % 6);
    p[0] = a & 0xFFFFFFFFUL; p[1] = b & 0xFFFFFFFFUL; p[2] = c & 0xFFFFFFFFUL; p[3] = d & 0xFFFFFFFFUL;
}
#include "cdboot.h"

int main(int argc, char** argv)
{
    static unsigned long out[3 * 512];
    fake_args(argc, argv);
    int r = cdb_read(100, 3 * 2048, out), good = cdb_crc32((const unsigned char*)"123456789", 9) == 0xCBF43926UL;
    for (uint32_t k = 0; k < 3 * 512; k++) good &= out[k] == fake_word(250u + k / 512, k % 512);
    printf("ret %d %s %.1f %08X", r, good ? "ok" : "bad", (double)now_ns / 1e9, (unsigned)trace);
    for (int i = 0; i < 4 * reps; i++) printf("%c%08lX", i % 4 ? ' ' : '\n', rep[i]);
    printf("\n");
    return 0;
}
