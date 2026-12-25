/* savepack.h - a save packed for the modem. Pure C; sbhelper.py's save_pack and save_unpack are its twins.
 *
 * Packed bytes are steps, one after the other to the end. A step's first byte c says what follows:
 *   c < 0x80    c + 1 bytes (1-128), to be taken as they are
 *   c >= 0x80   two bytes d, big-endian: take c - 0x80 + 4 bytes (4-131) from d bytes back in what is unpacked so far;
 *               d may be less than the length (d = 1 repeats one byte)
 * So 05 "ABCDEF" 82 00 03 is "ABCDEFDEFDEF", and 00 00 FF 00 01 is 132 zeros. */

#ifndef SAVEPACK_H
#define SAVEPACK_H

#include <stdint.h>

#define SAVEPACK_MAX  (36 + 0x3000)     /* the longest save packed: bupraw.h's BUPRAW_DIR and data (helper SAVE_MAX) */
#define SAVEPACK_HASH 1024

typedef struct {
    uint16_t head[SAVEPACK_HASH];       /* the last place + 1 whose 4 bytes have this hash, 0: none */
    uint16_t prev[SAVEPACK_MAX];        /* ... and the one before it */
} savepack_work_t;

/* in (n bytes) packed into out; its length, or 0 when it takes more than max (or n is over SAVEPACK_MAX). */
int savepack(const uint8_t* in, int n, uint8_t* out, int max, savepack_work_t* w);

/* in (n bytes, from anyone) unpacked into out; its length, or -1 when it is broken or longer than max. Never writes
 * past out + max nor reads past in + n. */
int savepack_unpack(const uint8_t* in, int n, uint8_t* out, int max);

#endif
