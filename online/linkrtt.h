/* linkrtt.h - a Saturn's word on its own line: how long its POLLs' answers take, "SBRTT <ms> <sum>\r\n" (linkspeed.h's
 * form, DteDiag reads it). The helper cannot measure it: every request is the Saturn's. */
#ifndef LINKRTT_H
#define LINKRTT_H

#include <stdint.h>

#define LINK_RTT_MAX 20u
#define LINK_RTT_STEP 40u       /* ms off what was last said: said again */

typedef struct { uint8_t t[4], n; uint16_t said; } link_rtt_t;      /* zeroed by a new call */

/* An answer after `fields`: its line's length in out (LINK_RTT_MAX), or 0. The third of the last four, so that one slow
 * answer is not the line's. */
static inline int link_rtt(link_rtt_t *r, char *out, uint32_t fields, uint32_t fps)
{
    static const char hx[] = "0123456789ABCDEF";
    uint8_t s[4];
    uint32_t ms, sum = 0;
    int i, k, n = 0;
    char d[6], *o = out;
    r->t[r->n & 3u] = (uint8_t)(fields > 255u ? 255u : fields);
    r->n = (uint8_t)(r->n == 7u ? 4u : r->n + 1u);
    if (r->n < 4u) return 0;
    for (i = 0; i < 4; i++) {
        for (k = i; k > 0 && s[k - 1] > r->t[i]; k--) s[k] = s[k - 1];
        s[k] = r->t[i];
    }
    ms = (s[2] ? s[2] : 1u) * 1000u / fps;
    if (r->said && ms < r->said + LINK_RTT_STEP && ms + LINK_RTT_STEP > r->said) return 0;
    r->said = (uint16_t)ms;
    for (i = 0; i < 6; i++) *o++ = "SBRTT "[i];
    do d[n++] = (char)('0' + ms % 10u); while ((ms /= 10u) && n < 5);
    while (n) *o++ = d[--n];
    for (i = 0; i < (int)(o - out); i++) sum += (uint8_t)out[i];
    *o++ = ' '; *o++ = hx[(sum >> 4) & 15u]; *o++ = hx[sum & 15u];
    *o++ = '\r'; *o++ = '\n';
    return (int)(o - out);
}
#endif
