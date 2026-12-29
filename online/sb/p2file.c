/* p2file.c - see p2file.h. It came with the room program: nobody reads the disc for it. Without it the game's hook would talk to a
 * NetLink that is not there, so an adapter that answers is not used and everything is as with none. */
#include <string.h>

#include "p2file.h"
#ifndef P2FILE_HOST
#include "sbc.h"
#endif

/* n bytes at a and m at b do not touch. */
static int apart(uint32_t a, uint32_t n, uint32_t b, uint32_t m)
{
    return a >= b + m || b >= a + n;
}

/* Each piece lies in the main RAM, and over no other piece and no patch. */
static int pieces_apart(const uint32_t *f)
{
    uint32_t i, k, ip, all;
    const uint32_t *q = p2file_patches(f, &ip, &all);

    for (i = 0; i < f[4]; i++) {
        const uint32_t *p = p2file_split(f, i), *r = q;

        if (p[0] & 3u || p[0] < P2FILE_LOW || p[0] > P2FILE_TOP - p[1])
            return 0;
        for (k = 0; k < i; k++)
            if (!apart(p[0], p[1], p2file_split(f, k)[0], p2file_split(f, k)[1]))
                return 0;
        for (k = 0; k < all; k++, r += 2u + r[1] / 2u)
            if (!apart(p[0], p[1], r[0], r[1]))
                return 0;
    }
    return 1;
}

int p2file_good(const uint32_t *f, uint32_t got, uint32_t match_id)
{
    uint32_t n = f[2], i, at, split = f[0] == P2FILE_SPLIT;

    if (got < P2FILE_HEAD * 4u || (f[0] != P2FILE_MAGIC && !split) || f[1] != match_id || n > got || n > P2FILE_MAX || n & 3u || n < P2FILE_HEAD * 4u)
        return 0;
    if (f[3] != sbc_disc_id((const uint8_t *)(f + 4), n - 16u) || f[6] > n / 4u || f[7] > n / 4u)
        return 0;                       /* each count by itself: their sum may wrap */
    at = P2FILE_HEAD;
    if (split) {
        if (!f[4] || f[4] > P2FILE_PIECES || f[5] > n / 4u || f[7])
            return 0;
        for (i = 0; i < f[4]; i++) {
            if (at + 2u > n / 4u || !f[at + 1u] || f[at + 1u] & 3u || f[at + 1u] > n)
                return 0;
            at += 2u + f[at + 1u] / 4u;
        }
    } else {
        if (f[5] & 3u || f[5] > n)
            return 0;
        at += f[5] / 4u;
    }
    for (i = 0; i < f[6] + f[split ? 5 : 7]; i++) {
        if (at + 2u > n / 4u || f[at + 1u] & 3u || f[at + 1u] > n)
            return 0;
        at += 2u + f[at + 1u] / 2u;
    }
    return at == n / 4u && (!split || pieces_apart(f));
}

const uint32_t *p2file_find(const uint32_t *b, uint32_t left, uint32_t match_id, int *how)
{
    const uint32_t *file = 0;

    *how = P2FILE_BAD;
    while (left) {
        uint32_t n = left < 16u ? 0 : b[2];

        if (n < 16u || n & 3u || n > left)
            return 0;
        if (b[0] == P2FILE_MAGIC || b[0] == P2FILE_SPLIT) {
            if (file || !p2file_good(b, n, match_id))
                return 0;
            file = b;
        }
        b += n / 4u;
        left -= n;
    }
    *how = file ? P2FILE_GOOD : P2FILE_NONE;
    return file;
}

int p2file_put(const uint32_t *f, void *(*mem)(uint32_t))
{
    const uint32_t *p;
    uint32_t pass, i, ip, all;

    for (pass = 0; pass < 2u; pass++) {
        p = p2file_patches(f, &ip, &all);
        for (i = 0; i < ip; i++) {
            uint32_t n = p[1];

            if (!pass && memcmp(mem(p[0]), p + 2, n))
                return 0;
            if (pass)
                memcpy(mem(p[0]), p + 2u + n / 4u, n);
            p += 2u + n / 2u;
        }
    }
    return 1;
}

#ifndef P2FILE_HOST
/* Says in the built program that it walks the blocks: the disc tools put no program without it on a disc with some (tools/roomdisc.py
 * READER). Nothing uses it: the Makefile keeps it. */
extern const char p2file_reads[8];
const char p2file_reads[8] = "ADBLKRD1";
static const uint32_t *file;
static int state;

void p2file_here(const uint32_t *b, uint32_t bytes, uint32_t match_id)
{
    file = p2file_find(b, bytes, match_id, &state);
}

int p2file_how(void)
{
    return state;
}

static void *ram(uint32_t a)
{
    return (void *)a;
}

int p2file_apply(void)
{
    return file && p2file_put(file, ram);
}

void p2file_hand(uint32_t *to)
{
    memcpy(to, file, file[2]);
}
#endif
