/* cdwait.h - CD block commands with waits timed in display fields, shared by cdread.c and satboot.c. Each includer
 * gets its own static copy: satboot.c runs from low RAM and may not call out. */
#ifndef CDWAIT_H
#define CDWAIT_H
#include <stdint.h>

#ifdef CDREAD_HOST
#include "cdread_host.h"
#else
#define HIRQ_R()     (*(volatile uint16_t *)0x25890008u)
#define HIRQ_W(v)    (*(volatile uint16_t *)0x25890008u = (uint16_t)(v))
#define CR_R(n)      (*(volatile uint16_t *)(0x25890018u + 4u * (n)))
#define CR_W(n, v)   (*(volatile uint16_t *)(0x25890018u + 4u * (n)) = (uint16_t)(v))
#define DATA_R()     (*(volatile uint32_t *)0x25818000u)
#define DATA_W(v)    (*(volatile uint32_t *)0x25818000u = (uint32_t)(v))
#define TVSTAT_R()   (*(volatile uint16_t *)0x25F80004u)
#endif

#define CMOK 0x0001
#define DRDY 0x0002
#define PEND 0x0010
#define DCHG 0x0020
#define ESEL 0x0040
#define EHST 0x0080
#define EFLS 0x0200
#define ST_WAIT 0x80
/* Limits in display fields (VDP2 TVSTAT), so a wait lasts as long on every CPU; a drive in standby (after 180 s
 * paused) spins up before its first sector. A poll cap only ends a wait whose field clock never moves. */
#define FIELDS_CMD    180u
#define FIELDS_SECTOR 600u
#define READ_TRIES    3u
#define POLLS_BIT     0x01000000u
#define POLLS_SECTOR  0x00400000u

static uint32_t s_fields = 0;                    /* = 0: satboot.o keeps it in .data, its .low copy */
static int s_vb = 0;

static uint32_t fields(void)
{
    int vb = (TVSTAT_R() & 8u) != 0;
    if (vb && !s_vb) s_fields++;
    s_vb = vb;
    return s_fields;
}

typedef struct { uint32_t start, limit, polls, cap; } wait_t;

static void wait_start(wait_t *w, uint32_t limit, uint32_t cap)
{
    w->start = fields();
    w->limit = limit;
    w->polls = 0;
    w->cap = cap;
}

static int waiting(wait_t *w)
{
    return fields() - w->start < w->limit && ++w->polls < w->cap;
}

static int wait_bits(uint16_t bits, uint32_t limit)
{
    wait_t w;
    wait_start(&w, limit, POLLS_BIT);
    do {
        if (HIRQ_R() & bits) return 0;
    } while (waiting(&w));
    return -1;
}

/* Issues a command with `clear` cleared in HIRQ first; 0 once the CD block took it. A busy (WAIT) answer is sent
 * again until FIELDS_CMD. */
static int cmd(uint16_t a, uint16_t b, uint16_t c, uint16_t d, uint16_t clear)
{
    wait_t w;
    wait_start(&w, FIELDS_CMD, POLLS_SECTOR);
    for (;;) {
        if (wait_bits(CMOK, FIELDS_CMD)) return -1;
        HIRQ_W(~(CMOK | clear));
        CR_W(0, a); CR_W(1, b); CR_W(2, c); CR_W(3, d);
        if (wait_bits(CMOK, FIELDS_CMD)) return -1;
        uint16_t s = (uint16_t)(CR_R(0) >> 8);
        if (s == 0xFF) return -1;
        if (!(s & ST_WAIT)) return 0;
        if (!waiting(&w)) return -1;
    }
}

static int cmd_wait(uint16_t a, uint16_t b, uint16_t c, uint16_t d, uint16_t done)
{
    return cmd(a, b, c, d, done) || wait_bits(done, FIELDS_CMD) ? -1 : 0;
}

/* Waits up to FIELDS_SECTOR for `n` sectors in partition 0. */
static int sectors_in(uint32_t n)
{
    wait_t w;
    wait_start(&w, FIELDS_SECTOR, POLLS_SECTOR);
    while (cmd(0x5100, 0, 0, 0, 0) || CR_R(3) < n)
        if (!waiting(&w)) return -1;
    return 0;
}

#endif
