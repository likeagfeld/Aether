/* menu/host-tests/fake_cdstream.c -- the disc in the drive for the cover loader (cdblk.h's stream calls): a play brings
 * fake_cd_rate sectors a count, sectors nobody took stay in front of the next play's. BSD-3-Clause. */
#include <string.h>
#include "cdblk.h"
const uint8_t *fake_cd_disc;                /* its first sector at FAD 150 */
int fake_cd_rate = 2, fake_cd_dead, fake_cd_starts, fake_cd_takes;
static int32_t s_q[200], s_n, s_at, s_left;

int om_cd_stream_start(int32_t fad, int32_t n) { fake_cd_starts++; s_at = fad; s_left = n; return 0; }
int32_t om_cd_stream_count(void)
{
    int k;
    for (k = 0; k < fake_cd_rate && !fake_cd_dead && s_left && s_n < 200; k++) { s_q[s_n++] = s_at++; s_left--; }
    return s_n;
}
int om_cd_take(uint8_t *dst, int32_t n)
{
    if (n > s_n) return OM_CD_E_CDC;
    fake_cd_takes += n;
    for (; n; n--, dst += 2048) {
        memcpy(dst, fake_cd_disc + (s_q[0] - 150) * 2048, 2048);
        memmove(s_q, s_q + 1, (size_t)--s_n * sizeof s_q[0]);
    }
    return 0;
}
int om_cd_pause(void) { s_left = 0; return 0; }
int om_cd_reset(int rc_out[4]) { memset(rc_out, 0, 4 * sizeof *rc_out); s_n = 0; return 0; }
