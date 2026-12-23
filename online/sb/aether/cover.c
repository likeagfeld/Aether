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

#ifdef COVER_HOST                                  /* tests/test_cover.c: a CD block modelled behind these */
uint16_t cover_t_rd(uint32_t reg);
void cover_t_wr(uint32_t reg, uint16_t v);
uint32_t cover_t_data(void);
extern uint8_t cover_t_vram[];
#define RD(a)       cover_t_rd(a)
#define WR(a, v)    cover_t_wr((a), (v))
#define DATA        cover_t_data()
#define VRAM(off)   (cover_t_vram + (off))
#elif defined CDREAD_HOST                          /* helper/tests/test_cover_read.py: fakecd.c */
#include "cdread_host.h"
extern uint32_t host_vram[];
#define RD(a)       ((a) == HIRQ ? HIRQ_R() : CR_R(((a) - 0x25890018u) / 4u))
#define WR(a, v)    do { if ((a) == HIRQ) HIRQ_W(v); else CR_W(((a) - 0x25890018u) / 4u, v); } while (0)
#define DATA        DATA_R()
#define VRAM(off)   ((uint8_t *)host_vram + (off))
#else
#define RD(a)       (*(volatile uint16_t *)(a))
#define WR(a, v)    (*(volatile uint16_t *)(a) = (v))
#define DATA        (*(volatile uint32_t *)0x25818000u)
#define VRAM(off)   ((volatile uint8_t *)0x25C00000u + (off))
#endif
#define HIRQ    0x25890008u
#define CR(n)   (0x25890018u + 4u * (n))
#define CMOK 0x0001
#define DRDY 0x0002
#define PEND 0x0010
#define ESEL 0x0040
#define EHST 0x0080
#define EFLS 0x0200
#define ST_WAIT 0x80
#define ST_MOVING 0x0139u                           /* status codes 0 BUSY, 3 PLAY, 4 SEEK, 5 SCAN, 8 RETRY as bits */
#ifndef SETTLE_TURN
#define SETTLE_TURN() ((void)0)                      /* cdread_host.h: a turn takes time there */
#endif
#define SETTLE 256u                                 /* loop turns between CMOK and reading the answer */

cover_said_t cover_said;

static uint32_t (*s_now)(void);                     /* the caller's frame clock */
static uint32_t s_end;                              /* the frame the step under way gives up at */
static uint16_t s_ans[4];                           /* the last command's answer */
static int s_owed, s_open, s_left;                  /* an answer not read yet; a transfer not ended; the clean-up's failure */

static int late(void) { return (int32_t)(s_now() - s_end) >= 0; }

static int wait_bits(uint16_t bits)
{
    do {
        if (RD(HIRQ) & bits) return 0;
    } while (!late());
    return -1;
}

static void take_answer(void)
{
    for (uint32_t k = 0; k < 4; k++) s_ans[k] = RD(CR(k));
    s_owed = 0;
}

/* The answer is read SETTLE turns after CMOK (read at once it is still zeros, seen on the MiSTer), all four registers;
 * one that came after its wait ran out is read before the next command. A WAIT answer (not taken) is sent again. */
static int cmd(uint16_t a, uint16_t b, uint16_t c, uint16_t d, uint16_t clear)
{
    for (;;) {
        uint16_t s;
        if (wait_bits(CMOK)) return -1;
        if (s_owed) take_answer();
        WR(HIRQ, (uint16_t)~(CMOK | clear));
        s_owed = 1;
        WR(CR(0), a); WR(CR(1), b); WR(CR(2), c); WR(CR(3), d);
        if (wait_bits(CMOK)) return -1;
        for (volatile uint32_t k = SETTLE; k; k--) SETTLE_TURN();
        take_answer();
        s = (uint16_t)(s_ans[0] >> 8);
        if (s == 0xFF) return -2;
        if (!(s & ST_WAIT)) return 0;
        if (late()) return -1;
    }
}

static int cmd_wait(uint16_t a, uint16_t b, uint16_t c, uint16_t d, uint16_t done)
{
    return cmd(a, b, c, d, done) ? -1 : wait_bits(done);
}

static int end_transfer(void)
{
    if (cmd(0x0600, 0, 0, 0, 0)) return -1;
    WR(HIRQ, (uint16_t)~DRDY);
    s_open = 0;
    return wait_bits(EHST);
}

/* n 2048-byte sectors from lba into dst, a word at a time */
static int read_sectors(uint32_t lba, uint32_t n, volatile uint32_t* dst)
{
    uint32_t fad = lba + 150u;
    if (cmd_wait(0x4800, 0, 0, 0, ESEL)) return -1;                       /* clear partition 0 */
    if (cmd_wait(0x3000, 0, 0, 0, ESEL)) return -2;                       /* CD device to filter 0 */
    if (cmd_wait(0x4601, 0, 0, 0, ESEL)) return -3;                       /* filter 0 to partition 0 */
    if (cmd((uint16_t)(0x1080u | ((fad >> 16) & 0x7Fu)), (uint16_t)fad, 0x0080, (uint16_t)n, PEND)) return -4;
    while (cmd(0x5100, 0, 0, 0, 0) || s_ans[3] < n)
        if (late()) return -5;
    s_open = 1;                                                           /* before it goes out: its answer may not come */
    if (cmd(0x6300, 0, 0, (uint16_t)n, DRDY | EHST) || wait_bits(DRDY)) return -6;
    for (uint32_t k = n * 512u; k; k--) *dst++ = DATA;
    return end_transfer() ? -7 : 0;
}

/* The first read that fails is the one told. */
static int read_told(uint32_t lba, uint32_t n, volatile uint32_t* dst)
{
    int r = read_sectors(lba, n, dst);
    if (!r) cover_said.reads++;
    else if (!cover_said.step) cover_said.step = (uint32_t)-r;
    return r;
}

/* What the CD block says once the reads are over, long after the last command and before the clean-up. */
static void say(void)
{
    for (volatile uint32_t k = SETTLE; k; k--) SETTLE_TURN();
    cover_said.hirq = RD(HIRQ);
    for (uint32_t k = 0; k < 4; k++) cover_said.cr[k] = RD(CR(k));
}

/* The CD block as the game's launch and a fresh GFS expect it: no transfer open, the drive paused, the selectors reset.
 * The order is igrstub.c's. 0, or the first step that failed. */
static int quiet(uint32_t frames)
{
    int r = 0;
    s_end = s_now() + frames;
    if (s_open) {
        (void)end_transfer();                                             /* no EHST when 0x6300 was never taken */
        s_end = s_now() + frames;
        if (s_open) r = -1;
    }
    if (cmd(0x11FF, 0xFFFF, 0x00FF, 0xFFFF, 0) && !r) r = -2;             /* seek to FAD 0xFFFFFF: pause */
    if (cmd_wait(0x48FC, 0, 0, 0, ESEL) && !r) r = -3;
    while (cmd(0x0000, 0, 0, 0, 0) || (ST_MOVING >> (s_ans[0] >> 8 & 0x0F) & 1u))
        if (late()) return r ? r : -4;
    return r;
}

int cover_left(void) { return s_left; }

int cover_clean(uint32_t (*now)(void), uint32_t fps)
{
    if (!s_left) return 0;
    s_now = now;
    s_left = quiet(fps / 4u);
    cover_said.left = (uint32_t)-s_left;
    return s_left;
}

int cover_load(uint32_t vram, uint16_t* w, uint16_t* ht, uint32_t (*now)(void), uint32_t fps)
{
    uint32_t sec[512], lba = 0, size = 0, rl, rs, found = 0;
    uint8_t h[16];
    const uint8_t* b = (const uint8_t*)sec;
    uint32_t began = now();
    s_now = now;
    s_end = began + COVER_FRAMES(fps);
    cover_said.tried = 1;
    s_open = s_owed = 0;
    (void)cmd(0x7500, 0, 0, 0, EFLS);                                   /* abort file */
    (void)cmd(0x0600, 0, 0, 0, 0);                                      /* end transfer */
    WR(HIRQ, (uint16_t)~DRDY);
    (void)cmd_wait(0x48FC, 0, 0, 0, ESEL);                              /* reset every selector */
    (void)cmd_wait(0x6000, 0, 0, 0, ESEL);                              /* 2048-byte sectors both ways */
    if (!read_told(16, 1, sec) && b[1] == 'C' && b[2] == 'D' && b[3] == '0' && b[4] == '0' && b[5] == '1') {
        rl = le32(b + 158);
        rs = le32(b + 166);
        for (uint32_t k = 0; !found && k < (rs + 2047u) / 2048u && k < 8u; k++)
            found = !read_told(rl + k, 1, sec) && cover_find(b, 2048, &lba, &size);
    }
    if (found) found = !read_told(lba, COVER_SLOT / 2048u, (volatile uint32_t*)VRAM(vram));
    cover_said.frames = now() - began;
    if (!found && !cover_said.step) cover_said.step = COVER_STEP_NONE;
    say();
    s_left = 1;                                                         /* every way out: cleaned, and once more if that failed */
    if (cover_clean(now, fps)) (void)cover_clean(now, fps);
    if (!found) return 0;
    for (int k = 0; k < 16; k++) h[k] = VRAM(vram)[k];
    return (int)(cover_said.drawn = (uint32_t)cover_ok(h, w, ht));
}
