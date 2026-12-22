/* cdboot.h - a hook_boot's own read of its hook file, for a hook whose image is a file of its own (no retail file
 * carries it). Polled CD block commands, no library, no data: the command sequence and the waits of sb/cdwait.h and
 * sb/cdread.c (Rudger's), in the hook's .text2 so it runs before the image is in RAM. Include after the hook's types.
 *
 * cdb_read(lba, bytes, dst): 0 once `bytes` bytes from `lba` (2,048-byte sectors) are at dst (whole words; the last
 * sector's tail dropped), else -1, after up to CDB_TRIES tries and two lines to the helper (cdfail.h) that say where it
 * stopped. cdb_crc32: zlib's CRC-32 (no table, no multiply). */
#ifndef CDBOOT_H
#define CDBOOT_H

#define CDB_T2 __attribute__((section(".text2"), noinline, used))
#ifdef CDB_HOST
#include "cdread_host.h"
#define CDB_REPORT(a, b, c, d) host_report(a, b, c, d)
#else
#define HIRQ_R()      (*(volatile unsigned short *)0x25890008UL)
#define HIRQ_W(v)     (*(volatile unsigned short *)0x25890008UL = (unsigned short)(v))
#define CR_R(n)       (*(volatile unsigned short *)(0x25890018UL + 4UL * (n)))
#define CR_W(n, v)    (*(volatile unsigned short *)(0x25890018UL + 4UL * (n)) = (unsigned short)(v))
#define DATA_R()      (*(volatile unsigned long *)0x25818000UL)
#define TVSTAT_R()    (*(volatile unsigned short *)0x25F80004UL)
#define SETTLE_TURN() __asm__ volatile("nop")
#define CDF_FN static CDB_T2
#include "cdfail.h"
#define CDB_REPORT(a, b, c, d) cdf_line(a, b, c, d)
#endif
#define CDB_CMOK  0x0001u
#define CDB_DRDY  0x0002u
#define CDB_ESEL  0x0040u
#define CDB_EHST  0x0080u
#define CDB_EFLS  0x0200u
#define CDB_WAIT  0x80u                     /* status: the CD block did not take the command */
#define CDB_SETTLE 256UL                    /* loop turns between CMOK and reading the answer (cdwait.h) */
#define CDB_FIELDS_CMD    180UL             /* limits in display fields; the poll cap ends a wait whose clock is still */
#define CDB_FIELDS_SECTOR 600UL
#define CDB_POLLS         0x01000000UL
#define CDB_TRIES         3UL

struct cdb_clock { unsigned long fields, vb, polls; };
/* cdwait.h's s_cd: the last command's code and answer, its CR1:CR2 at CMOK, the last play's; early and WAIT answers. */
struct cdb_said { unsigned long op, early_n, busy_n, early, play, a12, a34; };

static void CDB_T2 cdb_from_now(struct cdb_clock *k)
{
    k->fields = 0;
    k->vb = 1;                              /* a VBlank already running is not counted */
    k->polls = 0;
}

static int CDB_T2 cdb_late(struct cdb_clock *k, unsigned long fields)
{
    unsigned long vb = TVSTAT_R() & 8u;
    if (vb && !k->vb)
        k->fields++;
    k->vb = vb;
    return k->fields >= fields || ++k->polls >= CDB_POLLS;
}

static int CDB_T2 cdb_wait(unsigned short bits)
{
    struct cdb_clock k;
    cdb_from_now(&k);
    do {
        if (HIRQ_R() & bits)
            return 0;
    } while (!cdb_late(&k, CDB_FIELDS_CMD));
    return -1;
}

/* CR1:CR2, or CR3:CR4 (CR4 last: reading it lets the CD block put its periodic report over the answer). */
static unsigned long CDB_T2 cdb_pair(int n)
{
    unsigned long hi = CR_R(n);
    return hi << 16 | CR_R(n + 1);
}

/* cdwait.h's cmd: the settle before the answer is read, WAIT sent again, all zeros only for 0x51 and 0x06. */
static int CDB_T2 cdb_cmd(struct cdb_said *y, unsigned long ab, unsigned long cd, unsigned short clear)
{
    struct cdb_clock w;
    unsigned long k, s;
    int r;

    y->op = ab >> 24;
    cdb_from_now(&w);
    for (;;) {
        r = cdb_wait(CDB_CMOK);
        if (!r) {
            HIRQ_W(~(CDB_CMOK | clear));
            CR_W(0, ab >> 16);
            CR_W(1, ab);
            CR_W(2, cd >> 16);
            CR_W(3, cd);
            r = cdb_wait(CDB_CMOK);
        }
        y->early = cdb_pair(0);
        for (k = CDB_SETTLE; k; k--)
            SETTLE_TURN();
        y->a12 = cdb_pair(0);
        y->a34 = cdb_pair(2);
        if (r)
            return -1;
        if (!y->early && y->a12)
            y->early_n++;
        if (y->op == 0x10)
            y->play = y->a12;
        if (!(y->a12 | y->a34))
            return y->op == 0x51 || y->op == 0x06 ? 0 : -1;
        s = y->a12 >> 24;
        if (s == 0xFF)
            return -1;
        if (!(s & CDB_WAIT))
            return 0;
        y->busy_n++;
        if (cdb_late(&w, CDB_FIELDS_CMD))
            return -1;
    }
}

static int CDB_T2 cdb_cmd_wait(struct cdb_said *y, unsigned long ab)
{
    return cdb_cmd(y, ab, 0, CDB_ESEL) || cdb_wait(CDB_ESEL) ? -1 : 0;
}

/* One try: 0, or the step that failed (sb/cdread.h's CD_STEP_* numbers), *left the sectors still to come. */
static int CDB_T2 cdb_try(struct cdb_said *y, unsigned long fad, unsigned long n, unsigned long words,
                          volatile unsigned long *dst, unsigned long *left)
{
    struct cdb_clock c;
    unsigned long k, w;

    *left = n;
    (void)cdb_cmd(y, 0x75000000UL, 0, CDB_EFLS);                    /* abort any file read */
    (void)cdb_cmd(y, 0x06000000UL, 0, 0);
    HIRQ_W(~CDB_DRDY);
    if (cdb_cmd_wait(y, 0x48FC0000UL))
        return 1;
    if (cdb_cmd_wait(y, 0x60000000UL))
        return 2;
    if (cdb_cmd_wait(y, 0x30000000UL))
        return 3;
    if (cdb_cmd_wait(y, 0x46010000UL))
        return 4;
    if (cdb_cmd_wait(y, 0x48000000UL))
        return 5;
    if (cdb_cmd(y, 0x10800000UL | fad, 0x00800000UL | n, 0))
        return 6;
    for (; n; n--, *left = n) {
        cdb_from_now(&c);
        while (cdb_cmd(y, 0x51000000UL, 0, 0) || !(y->a34 & 0xFFFFUL))     /* sectors in partition 0 */
            if (cdb_late(&c, CDB_FIELDS_SECTOR))
                return 7;
        if (cdb_cmd(y, 0x63000000UL, 1, CDB_DRDY | CDB_EHST) || cdb_wait(CDB_DRDY))   /* get then delete one */
            return 8;
        for (k = 0; k < 2048UL / 4UL; k++) {
            w = DATA_R();
            if (words) {
                *dst++ = w;
                words--;
            }
        }
        (void)cdb_cmd(y, 0x06000000UL, 0, 0);
        HIRQ_W(~CDB_DRDY);
        if (cdb_wait(CDB_EHST))
            return 9;
    }
    return 0;
}

static int CDB_T2 cdb_read(unsigned long lba, unsigned long bytes, volatile unsigned long *dst)
{
    struct cdb_said y;
    unsigned long t, left, what;
    int step = 0;

    y.early_n = y.busy_n = y.play = 0;
    for (t = 1; t <= CDB_TRIES; t++) {
        step = cdb_try(&y, lba + 150UL, (bytes + 2047UL) / 2048UL, (bytes + 3UL) / 4UL, dst, &left);
        if (!step)
            return 0;
    }
    what = 0x00400000UL | (unsigned long)step << 16 | y.op << 8 | CDB_TRIES;        /* CDF_HOOK */
    CDB_REPORT(0xCD000000UL | what, (unsigned long)HIRQ_R() << 16 | y.a12 >> 16, y.a12 << 16 | y.a34 >> 16,
               y.a34 << 16 | (left & 0xFFFFUL));
    CDB_REPORT(0xCE000000UL | what, y.early, y.play, y.early_n << 16 | (y.busy_n & 0xFFFFUL));
    return -1;
}

static unsigned long CDB_T2 cdb_crc32(const volatile unsigned char *p, unsigned long n)
{
    unsigned long c = 0xFFFFFFFFUL;
    int k;

    while (n--) {
        c ^= *p++;
        for (k = 0; k < 8; k++)
            c = (c >> 1) ^ (0xEDB88320UL & (0UL - (c & 1UL)));
    }
    return ~c & 0xFFFFFFFFUL;          /* 32 bits on a 64-bit host too */
}

#endif
