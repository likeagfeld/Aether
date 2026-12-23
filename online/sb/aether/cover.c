/* cover.c - a Lite disc's COVER.BIN read from the drive into VDP1 VRAM once, before the call.
 * Copyright (c) 2026 Farkus, BSD-3-Clause, docs/licences.md (Aether's notice).
 * The CD block steps are satboot.c read_ip's (the user's own ownhw/cdb.c, satiator-menu, MIT). */

#include "cover.h"

static uint32_t le32(const uint8_t* p) { return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24; }

int cover_find(const uint8_t* dir, uint32_t len, uint32_t* lba, uint32_t* size)
{
    static const char name[] = "COVER.BIN";
    uint32_t i = 0;
    while (i < len) {
        const uint8_t* e = dir + i;
        uint32_t n = e[0], k;
        if (!n) { i = (i / 2048u + 1u) * 2048u; continue; }     /* the rest of a sector is empty */
        if (n < 34 || i + n > len) return 0;
        for (k = 0; k < 9 && k < e[32] && e[33 + k] == (uint8_t)name[k]; k++) {}
        if (k == 9 && (e[32] == 9 || (e[32] > 9 && e[33 + 9] == ';')) && !(e[25] & 2) && le32(e + 10) == COVER_SLOT) {
            *lba = le32(e + 2);
            *size = le32(e + 10);
            return 1;
        }
        i += n;
    }
    return 0;
}

int cover_ok(const uint8_t* h, uint16_t* w, uint16_t* ht)
{
    uint16_t x = (uint16_t)(h[4] << 8 | h[5]), y = (uint16_t)(h[6] << 8 | h[7]);
    if (h[0] != 'A' || h[1] != 'E' || h[2] != 'C' || h[3] != 'V') return 0;
    if (!((x == 160 && y == 160) || (x == 128 && y == 200))) return 0;
    *w = x;
    *ht = y;
    return 1;
}

#ifndef COVER_HOST
#define HIRQ    (*(volatile uint16_t *)0x25890008u)
#define CR(n)   (*(volatile uint16_t *)(0x25890018u + 4u * (n)))
#define DATA    (*(volatile uint32_t *)0x25818000u)
#define CMOK 0x0001
#define DRDY 0x0002
#define PEND 0x0010
#define ESEL 0x0040
#define EHST 0x0080
#define EFLS 0x0200
#define ST_WAIT 0x80
#define SETTLE 256u                                 /* loop turns between CMOK and reading the answer */
#define VDP1_VRAM 0x25C00000u

static uint32_t (*s_now)(void);                     /* the caller's frame clock */
static uint32_t s_end;                              /* the frame the whole read gives up at */

static int late(void) { return (int32_t)(s_now() - s_end) >= 0; }

static int wait_bits(uint16_t bits)
{
    do {
        if (HIRQ & bits) return 0;
    } while (!late());
    return -1;
}

/* The answer is read SETTLE turns after CMOK: read at once, it is still zeros (seen on the MiSTer's CD block).
 * A WAIT answer (the command was not taken) is sent again. */
static int cmd(uint16_t a, uint16_t b, uint16_t c, uint16_t d, uint16_t clear)
{
    for (;;) {
        uint16_t s;
        if (wait_bits(CMOK)) return -1;
        HIRQ = (uint16_t)~(CMOK | clear);
        CR(0) = a; CR(1) = b; CR(2) = c; CR(3) = d;
        if (wait_bits(CMOK)) return -1;
        for (volatile uint32_t k = SETTLE; k; k--) {}
        s = (uint16_t)(CR(0) >> 8);
        if (s == 0xFF) return -2;
        if (!(s & ST_WAIT)) return 0;
        if (late()) return -1;
    }
}

static int cmd_wait(uint16_t a, uint16_t b, uint16_t c, uint16_t d, uint16_t done)
{
    return cmd(a, b, c, d, done) ? -1 : wait_bits(done);
}

/* n 2048-byte sectors from lba into dst, a word at a time */
static int read_sectors(uint32_t lba, uint32_t n, volatile uint32_t* dst)
{
    uint32_t fad = lba + 150u;
    if (cmd_wait(0x4800, 0, 0, 0, ESEL)) return -1;                       /* clear partition 0 */
    if (cmd_wait(0x3000, 0, 0, 0, ESEL)) return -2;                       /* CD device to filter 0 */
    if (cmd_wait(0x4601, 0, 0, 0, ESEL)) return -3;                       /* filter 0 to partition 0 */
    if (cmd((uint16_t)(0x1080u | ((fad >> 16) & 0x7Fu)), (uint16_t)fad, 0x0080, (uint16_t)n, PEND)) return -4;
    while (cmd(0x5100, 0, 0, 0, 0) || CR(3) < n)
        if (late()) return -5;
    if (cmd(0x6300, 0, 0, (uint16_t)n, DRDY | EHST) || wait_bits(DRDY)) return -6;
    for (uint32_t k = n * 512u; k; k--) *dst++ = DATA;
    (void)cmd(0x0600, 0, 0, 0, 0);
    HIRQ = (uint16_t)~DRDY;
    return wait_bits(EHST) ? -7 : 0;
}

int cover_load(uint32_t vram, uint16_t* w, uint16_t* ht, uint32_t (*now)(void), uint32_t frames)
{
    uint32_t sec[512], lba = 0, size = 0, rl, rs, found = 0;
    uint8_t h[16];
    const uint8_t* b = (const uint8_t*)sec;
    s_now = now;
    s_end = now() + frames;
    (void)cmd(0x7500, 0, 0, 0, EFLS);                                   /* abort file */
    (void)cmd(0x0600, 0, 0, 0, 0);                                      /* end transfer */
    HIRQ = (uint16_t)~DRDY;
    (void)cmd_wait(0x48FC, 0, 0, 0, ESEL);                              /* reset every selector */
    (void)cmd_wait(0x6000, 0, 0, 0, ESEL);                              /* 2048-byte sectors both ways */
    if (!read_sectors(16, 1, sec) && b[1] == 'C' && b[2] == 'D' && b[3] == '0' && b[4] == '0' && b[5] == '1') {
        rl = le32(b + 158);
        rs = le32(b + 166);
        for (uint32_t k = 0; !found && k < (rs + 2047u) / 2048u && k < 8u; k++)
            found = !read_sectors(rl + k, 1, sec) && cover_find(b, 2048, &lba, &size);
    }
    if (found) found = !read_sectors(lba, COVER_SLOT / 2048u, (volatile uint32_t*)(VDP1_VRAM + vram));
    s_end = now() + 6u;                                                 /* a read that ran out still cleans up */
    (void)cmd_wait(0x48FC, 0, 0, 0, ESEL);                              /* the selectors as a fresh GFS finds them */
    if (!found) return 0;
    for (int k = 0; k < 16; k++) h[k] = *(volatile uint8_t*)(VDP1_VRAM + vram + (uint32_t)k);
    return cover_ok(h, w, ht);
}
#endif
