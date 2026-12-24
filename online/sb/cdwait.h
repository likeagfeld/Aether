/* cdwait.h - CD block commands with waits timed in display fields, shared by cdread.c and satboot.c. Each includer
 * gets its own static copy: satboot.c runs from low RAM and may not call out. */
#ifndef CDWAIT_H
#define CDWAIT_H
#include <stdint.h>
#include "cdread.h"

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
#define SETTLE_TURN() __asm__ volatile("nop")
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
#define SETTLE        256u          /* loop turns between CMOK and reading the answer */
#define POLLS_BIT     0x01000000u
#define POLLS_SECTOR  0x00400000u

/* = 0: satboot.o keeps them in .data, its .low copy */
static uint32_t s_fields = 0;
static int s_vb = 0;
static cd_said_t s_cd = { .magic = 0 };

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

static void copy4(uint16_t *to, const uint16_t *from)
{
    for (int i = 0; i < 4; i++) to[i] = from[i];
}

/* A stage begins: what the CD block holds before the stage's first command. CR1's bit 13 set: its periodic report, so
 * the drive as it is; clear: the answer to a command whose CR4 nobody read. */
static void stage_start(void)
{
    s_cd.magic = CD_SAID;
    s_cd.op = s_cd.tries = s_cd.early_n = s_cd.busy_n = s_cd.slow = 0;
    s_cd.first.step = s_cd.last.step = 0;
    s_cd.ready = s_cd.play[0] = s_cd.play[1] = s_cd.play[2] = s_cd.play[3] = 0;
    s_cd.pre[0] = HIRQ_R();
    for (int i = 0; i < 4; i++) s_cd.pre[1 + i] = CR_R(i);
}

/* The step that failed, with its command's raw answer. */
static int failed(uint32_t step, uint32_t left)
{
    cd_fail_t *f = s_cd.first.step ? &s_cd.last : &s_cd.first;
    f->step = step;
    f->op = s_cd.op;
    f->left = left;
    f->tries = s_cd.tries;
    f->hirq = HIRQ_R();
    copy4(f->cr, s_cd.ans);
    return -1;
}

static void answer_early(void)
{
    s_cd.early[0] = CR_R(0);
    s_cd.early[1] = CR_R(1);
}

/* CR4 last: reading it lets the CD block put its periodic report over the answer. */
static void answer_take(void)
{
    for (uint32_t k = SETTLE; k; k--) SETTLE_TURN();
    for (int i = 0; i < 4; i++) s_cd.ans[i] = CR_R(i);
}

/* Issues a command with `clear` cleared in HIRQ first; 0 once the CD block took it. The answer is read SETTLE turns
 * after CMOK: on a MiSTer it was zeros at once (waiting did not cure its failed starts; a Saturn is not measured), and a
 * WAIT answer read as zeros looks taken. All zeros is an
 * answer only to 0x51 (busy, no sector) and 0x06 (busy, nothing moved); the others send the CD report, with the track
 * of the disc in the drive, so zeros there are not a command taken: -1, not sent again (0x63 would drop a sector).
 * A busy (WAIT) answer is sent again until FIELDS_CMD. */
static int cmd(uint16_t a, uint16_t b, uint16_t c, uint16_t d, uint16_t clear)
{
    wait_t w;
    int r;
    s_cd.op = (uint32_t)a >> 8;
    wait_start(&w, FIELDS_CMD, POLLS_SECTOR);
    for (;;) {
        r = wait_bits(CMOK, FIELDS_CMD);
        if (!r) {
            HIRQ_W(~(CMOK | clear));
            CR_W(0, a); CR_W(1, b); CR_W(2, c); CR_W(3, d);
            r = wait_bits(CMOK, FIELDS_CMD);
        }
        answer_early();
        answer_take();
        if (r) return -1;
        uint32_t s = s_cd.ans[0], more = s_cd.ans[1] | s_cd.ans[2] | s_cd.ans[3];
        if (!(s_cd.early[0] | s_cd.early[1]) && (s | s_cd.ans[1])) s_cd.early_n++;
        if (!s_cd.first.step) {
            if (s_cd.op == 0x75) copy4(s_cd.abort, s_cd.ans);
            else if (s_cd.op == 0x10) copy4(s_cd.play, s_cd.ans);
            else if (a == 0x48FC) copy4(s_cd.reset, s_cd.ans);
        }
        if (!(s | more)) return s_cd.op == 0x51 || s_cd.op == 0x06 ? 0 : -1;
        s >>= 8;
        if (s == 0xFF) return -1;
        if (!(s & ST_WAIT)) return 0;
        s_cd.busy_n++;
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
    int r = 0;
    while (cmd(0x5100, 0, 0, 0, 0) || s_cd.ans[3] < n)
        if (!waiting(&w)) { r = -1; break; }
    uint32_t f = fields() - w.start;
    if (f > s_cd.slow) s_cd.slow = f;
    return r;
}

#endif
