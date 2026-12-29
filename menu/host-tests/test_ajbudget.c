/* menu/host-tests/test_ajbudget.c -- the art job's reads per frame follow the measured SD rate: floor(8 ms / time of
 * one 2,048 B read), at least 1. BSD-3-Clause. */
#include "th.h"
#include "artjob.h"

int main(void)
{
    const uint32_t kbps = 245u;                                          /* the slow end of the user's readings */
    uint32_t t_read_us = (2048u * 1000000u) / (kbps * 1024u);           /* 8,163 us */
    uint32_t want = 8000u / t_read_us;
    if (want < 1u) want = 1u;
    CHECK_INT(t_read_us, 8163);
    CHECK_INT(OM_AJ_READS_PER_STEP, want);
    return th_done("test_ajbudget");
}
