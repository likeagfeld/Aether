/* cdboot.h - a hook_boot's own read of its hook file, for a hook whose image is a file of its own (no retail file
 * carries it). Polled CD block commands, no library, no data: the command sequence of sb/cdread.c's cd_start and
 * cd_read (Rudger's), in the hook's .text2 so it runs before the image is in RAM. Include after the hook's types.
 *
 * cdb_read(lba, bytes, dst): 0 once `bytes` bytes from `lba` (2,048-byte sectors) are at dst (whole words; the last
 * sector's tail dropped), else -1. cdb_crc32: zlib's CRC-32 (no table, no multiply). */
#ifndef CDBOOT_H
#define CDBOOT_H

#define CDB_T2 __attribute__((section(".text2"), noinline, used))
#define CDB_HIRQ  (*(volatile unsigned short *)0x25890008UL)
#define CDB_CR(n) (*(volatile unsigned short *)(0x25890018UL + 4UL * (n)))
#define CDB_DATA  (*(volatile unsigned long *)0x25818000UL)
#define CDB_CMOK  0x0001u
#define CDB_DRDY  0x0002u
#define CDB_ESEL  0x0040u
#define CDB_EHST  0x0080u
#define CDB_EFLS  0x0200u
#define CDB_SPINS 0x00400000UL

static int CDB_T2 cdb_wait(unsigned short bits)
{
    unsigned long n;
    for (n = CDB_SPINS; n; n--)
        if (CDB_HIRQ & bits)
            return 0;
    return -1;
}

static int CDB_T2 cdb_cmd(unsigned short a, unsigned short b, unsigned short c, unsigned short d, unsigned short clear)
{
    if (cdb_wait(CDB_CMOK))
        return -1;
    CDB_HIRQ = (unsigned short)~(CDB_CMOK | clear);
    CDB_CR(0) = a;
    CDB_CR(1) = b;
    CDB_CR(2) = c;
    CDB_CR(3) = d;
    return cdb_wait(CDB_CMOK) || (CDB_CR(0) >> 8) == 0xFF ? -1 : 0;
}

static int CDB_T2 cdb_cmd_wait(unsigned short a, unsigned short done)
{
    return cdb_cmd(a, 0, 0, 0, done) || cdb_wait(done) ? -1 : 0;
}

static int CDB_T2 cdb_read(unsigned long lba, unsigned long bytes, volatile unsigned long *dst)
{
    unsigned long fad = lba + 150UL, n = (bytes + 2047UL) / 2048UL, words = (bytes + 3UL) / 4UL, k, t, w;

    (void)cdb_cmd(0x7500, 0, 0, 0, CDB_EFLS);                       /* abort any file read */
    (void)cdb_cmd(0x0600, 0, 0, 0, 0);
    CDB_HIRQ = (unsigned short)~CDB_DRDY;
    if (cdb_cmd_wait(0x48FC, CDB_ESEL) || cdb_cmd_wait(0x6000, CDB_ESEL) || cdb_cmd_wait(0x3000, CDB_ESEL) ||
        cdb_cmd_wait(0x4601, CDB_ESEL) || cdb_cmd_wait(0x4800, CDB_ESEL))
        return -1;
    if (cdb_cmd((unsigned short)(0x1080 | fad >> 16), (unsigned short)fad, (unsigned short)(0x0080 | n >> 16),
                (unsigned short)n, 0))
        return -1;
    while (n--) {
        for (t = 0; cdb_cmd(0x5100, 0, 0, 0, 0) || CDB_CR(3) == 0;)   /* sectors in partition 0 */
            if (++t > 0x40000UL)
                return -1;
        if (cdb_cmd(0x6300, 0, 0, 1, CDB_DRDY | CDB_EHST) || cdb_wait(CDB_DRDY))   /* get then delete one sector */
            return -1;
        for (k = 0; k < 2048UL / 4UL; k++) {
            w = CDB_DATA;
            if (words) {
                *dst++ = w;
                words--;
            }
        }
        (void)cdb_cmd(0x0600, 0, 0, 0, 0);
        CDB_HIRQ = (unsigned short)~CDB_DRDY;
        if (cdb_wait(CDB_EHST))
            return -1;
    }
    return 0;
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
