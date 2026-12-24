/* savepack.c - see savepack.h. */

#include <string.h>

#include "savepack.h"

#define PLAIN_MAX 128
#define COPY_MIN  4
#define COPY_MAX  (COPY_MIN + 0x7F)
#define LOOKS     16                    /* earlier places tried for each copy: the bound on the time */

static uint32_t hash(const uint8_t* p)
{
    uint32_t v = (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3];
    return (v * 2654435761u) >> 22;     /* 10 bits: SAVEPACK_HASH */
}

int savepack(const uint8_t* in, int n, uint8_t* out, int max, savepack_work_t* w)
{
    int at = 0, plain = 0, o = 0;       /* plain: the bytes before `at` not written yet */

    if (n > SAVEPACK_MAX) return 0;
    memset(w->head, 0, sizeof(w->head));
    while (at < n) {
        int room = n - at < COPY_MAX ? n - at : COPY_MAX, len = 0, back = 0;
        if (room >= COPY_MIN) {
            int c = w->head[hash(in + at)];
            for (int looks = LOOKS; c && looks && len < room; looks--, c = w->prev[c - 1]) {
                const uint8_t* p = in + c - 1;
                int k = 0;
                if (p[len] != in[at + len]) continue;
                while (k < room && p[k] == in[at + k]) k++;
                if (k > len) { len = k; back = at - (c - 1); }
            }
        }
        int step = len >= COPY_MIN ? len : 1;
        for (int i = at; i < at + step && i + COPY_MIN <= n; i++) {
            uint16_t* h = &w->head[hash(in + i)];
            w->prev[i] = *h;
            *h = (uint16_t)(i + 1);
        }
        if (step == 1) plain++;
        if (plain && (step > 1 || plain == PLAIN_MAX || at + 1 == n)) {
            if (o + 1 + plain > max) return 0;
            out[o++] = (uint8_t)(plain - 1);
            memcpy(out + o, in + at + (step == 1) - plain, (size_t)plain);
            o += plain;
            plain = 0;
        }
        if (step > 1) {
            if (o + 3 > max) return 0;
            out[o++] = (uint8_t)(0x80 + len - COPY_MIN);
            out[o++] = (uint8_t)(back >> 8);
            out[o++] = (uint8_t)back;
        }
        at += step;
    }
    return o;
}

int savepack_unpack(const uint8_t* in, int n, uint8_t* out, int max)
{
    int i = 0, at = 0;

    while (i < n) {
        int c = in[i++];
        if (c < 0x80) {
            c++;
            if (c > n - i || c > max - at) return -1;
            memcpy(out + at, in + i, (size_t)c);
            i += c;
            at += c;
        } else {
            c += COPY_MIN - 0x80;
            if (n - i < 2 || c > max - at) return -1;
            int back = in[i] << 8 | in[i + 1];
            i += 2;
            if (!back || back > at) return -1;
            for (; c; c--, at++) out[at] = out[at - back];
        }
    }
    return at;
}
