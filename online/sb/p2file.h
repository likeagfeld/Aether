/* p2file.h - the adapter block, what a game's disc needs to play over the WiFi adapter on controller port 2 (p2file.c). */
#ifndef P2FILE_H
#define P2FILE_H

#include <stdint.h>

/* It is one of the blocks in the disc's payload behind the room program (tools/roomdisc.py), each with the same head of four longs; one with
 * a mark nobody here knows is passed over by its length. Big-endian longs, from tools/adapterfile.py:
 *   0 "P2A1"  1 the disc's match id  2 bytes in all  3 zlib's CRC-32 of all after it (0 as 1)
 *   4 the module's address  5 its bytes  6 patches once the IP is in place  7 patches of the game's first file
 *   the module, then per patch (the 6's, then the 7's): address, bytes, what is there (bytes), what comes there (bytes)
 * A game with no one place for the module has it in up to four pieces:
 *   0 "P2A2"  1-3 as above  4 pieces  5 patches once the IP is in place  6 patches of the first file  7 0
 *   per piece: address, bytes, the bytes; then the patches as above */
#define P2FILE_MAGIC 0x50324131u
#define P2FILE_SPLIT 0x50324132u
#define P2FILE_PIECES 4u
#define P2FILE_LOW   0x06000CC0u        /* a piece lies in the main RAM behind the module's rings */
#define P2FILE_TOP   0x06100000u
#define P2FILE_MAX   6144u
#define P2FILE_HEAD  8u

/* Piece i of a split block: address, bytes, the bytes; past the last one: its patches. */
static inline const uint32_t *p2file_split(const uint32_t *f, uint32_t i)
{
    const uint32_t *p = f + P2FILE_HEAD;

    while (i--)
        p += 2u + p[1] / 4u;
    return p;
}
/* Its patches: those of the IP and then the first file's; *ip and *all count them. */
static inline const uint32_t *p2file_patches(const uint32_t *f, uint32_t *ip, uint32_t *all)
{
    uint32_t split = f[0] == P2FILE_SPLIT;

    *ip = f[6u - split];
    *all = *ip + f[7u - split];
    return split ? p2file_split(f, f[4]) : f + P2FILE_HEAD + f[5] / 4u;
}
/* 1: file (got bytes) is this disc's and every length in it holds. */
int p2file_good(const uint32_t *file, uint32_t got, uint32_t match_id);
/* The IP's patches. 0: a place does not hold what the file says, and nothing was written. at() gives an address's memory. */
int p2file_put(const uint32_t *file, void *(*at)(uint32_t));
enum { P2FILE_NONE, P2FILE_GOOD, P2FILE_BAD };
/* The adapter block among these (bytes in all) and in *how what is to be said of it; BAD: it is damaged, another disc's, or the blocks' lengths
 * do not add up. 0: none, or a bad one. */
const uint32_t *p2file_find(const uint32_t *blocks, uint32_t bytes, uint32_t match_id, int *how);
void p2file_here(const uint32_t *blocks, uint32_t bytes, uint32_t match_id);    /* the payload's */
int p2file_how(void);           /* P2FILE_* of this disc's */
int p2file_apply(void);         /* the IP's patches, with the game's IP in place */
void p2file_hand(uint32_t *to); /* the file, for the launcher: the first file's patches and the module are its part */

#endif
