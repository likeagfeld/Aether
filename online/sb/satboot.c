// SPDX-License-Identifier: MIT
/* satboot.c - the region-free BIOS boot of the disc in the drive, linked into .low (0x002F0000) and run from there:
 * the BIOS writes the target's IP over 0x06002000-0x06009FFF, where the switchboard runs. The CD block steps follow
 * the user's own ownhw/cdb.c (satiator-menu, MIT). Nothing here may call code outside .low. */
#include <stdint.h>
#include "satlaunch.h"
#include "cdwait.h"

#define IP_SECTORS 16u
#define FIELDS_AUTH 1800u
#ifdef CDREAD_HOST
static uint32_t IPBUF[IP_SECTORS * 512u];
static cd_said_t host_said;
#define SAID (&host_said)
#else
#define IPBUF ((uint32_t *)0x002E0000u)
#define SAID SAT_SAID
#endif

static int read_ip_once(void)
{
    uint32_t* p = IPBUF;
    if (cmd_wait(0x4800, 0, 0, 0, ESEL)) return -10;                     /* clear partition 0 */
    if (cmd_wait(0x3000, 0, 0, 0, ESEL)) return -11;                     /* CD device to filter 0 */
    if (cmd_wait(0x4601, 0, 0, 0, ESEL)) return -12;                     /* filter 0 to partition 0 */
    if (cmd(0x1080, 150, 0x0080, IP_SECTORS, PEND)) return -13;          /* play FAD 150, 16 sectors */
    if (sectors_in(IP_SECTORS)) return -14;
    if (cmd(0x6300, 0, 0, IP_SECTORS, DRDY | EHST) || wait_bits(DRDY, FIELDS_CMD)) return -15;
    for (uint32_t n = IP_SECTORS * 512u; n; n--) *p++ = DATA_R();
    (void)cmd(0x0600, 0, 0, 0, 0);
    HIRQ_W(~DRDY);
    return wait_bits(EHST, FIELDS_CMD) ? -16 : 0;
}

/* A failed read is played again from a cleared partition: a play the drive dropped is sent again. */
static int read_ip(void)
{
    static const uint8_t steps[] = { CD_STEP_EMPTY, CD_STEP_DEVICE, CD_STEP_FILTER, CD_STEP_PLAY, CD_STEP_SECTOR,
                                     CD_STEP_GET, CD_STEP_END };
    int r = -10;
    for (uint32_t t = 0; t < READ_TRIES && r; t++) {
        s_cd.tries = t + 1u;
        r = read_ip_once();
        if (r) (void)failed(steps[-r - 10], 0);
    }
    return r;
}

static int put_ip(void)
{
    const uint32_t* p = IPBUF;
    if (cmd(0x6400, 0, 0, IP_SECTORS, DRDY | EHST) || wait_bits(DRDY, FIELDS_CMD)) return -20;
    for (uint32_t n = IP_SECTORS * 512u; n; n--) DATA_W(*p++);
    (void)cmd(0x0600, 0, 0, 0, 0);
    HIRQ_W(~DRDY);
    return wait_bits(EHST, FIELDS_CMD) ? -21 : 0;
}

/* The IP's area letters and the area sector's text for this console's area, when the image lacks its letter. */
static void region(uint8_t* ip, uint8_t area)
{
    static const char names[] = "JJAPAN\0TTAIWAN and PHILIPINES\0UUSA and CANADA\0BBRAZIL\0KKOREA\0AASIA PAL area\0"
                                "EEUROPE\0LLATIN AMERICA\0";
    static const uint8_t ids[] = { 1, 2, 4, 5, 6, 10, 12, 13 };
    const char* n = names;
    int k = 0;
    while (k < 8 && ids[k] != area) {
        while (*n) n++;
        n++;
        k++;
    }
    if (k == 8) return;
    for (int i = 0; i < 16; i++) if (ip[0x40 + i] == (uint8_t)n[0]) return;
    for (int i = 0; i < 16; i++) ip[0x40 + i] = ' ';
    ip[0x40] = (uint8_t)n[0];
    uint8_t* f = ip + 0xE00;
    for (int i = 0; i < 0x20; i++) f[i] = ' ';
    f[0] = 0xA0; f[1] = 0x0E; f[2] = 0x00; f[3] = 0x09;
    f[4] = 'F'; f[5] = 'o'; f[6] = 'r'; f[7] = ' ';
    int j = 8;
    for (const char* c = n + 1; *c && j < 0x1F; c++) f[j++] = (uint8_t)*c;
    f[j] = '.';
}

/* The stage's record where the next disc's switchboard finds it (cdread.h). */
static void said(void)
{
    const uint32_t* s = (const uint32_t*)&s_cd;
    volatile uint32_t* d = (volatile uint32_t*)SAID;
    for (uint32_t k = 0; k < sizeof s_cd / 4u; k++) d[k] = s[k];
}

/* The disc authenticated and its IP read, fitted to `area` and put back for the BIOS boot. */
static int disc_ip(uint32_t area)
{
    int r;
    stage_start();
    (void)cmd(0x7500, 0, 0, 0, EFLS);                                   /* abort file */
    (void)cmd(0x0600, 0, 0, 0, 0);                                      /* end transfer */
    HIRQ_W(~DRDY);
    (void)cmd_wait(0x48FC, 0, 0, 0, ESEL);                              /* reset every selector */
    (void)cmd_wait(0x6000, 0, 0, 0, ESEL);                              /* 2048-byte sectors both ways */
    HIRQ_W(~(DCHG | EFLS));
    if (!cmd(0xE000, 0, 0, 0, EFLS) && !wait_bits(EFLS, FIELDS_AUTH)) { /* authenticate the disc, let it settle */
        wait_t w;
        wait_start(&w, FIELDS_SECTOR, POLLS_SECTOR);
        while ((cmd(0x0000, 0, 0, 0, 0) || (s_cd.ans[0] >> 8 & 0x0F) != 0x01) && waiting(&w)) {}
    }
    r = read_ip();
    s_cd.ready = HIRQ_R();
    said();
    if (r) return r;
    region((uint8_t*)IPBUF, (uint8_t)area);
    return put_ip();
}

#ifndef CDREAD_HOST
int sat_boot(uint32_t area)
{
    int r;
    *(volatile uint32_t *)0x06000278u = 0;
    *(volatile uint32_t *)0x0600027Cu = 0;
    if ((r = disc_ip(area))) return r;
    if (*(uint16_t**)0x2174u == (uint16_t*)0x06000380u) *(volatile uint16_t*)0x06000380u = 1;
    else if (*(uint16_t**)0x2A04u == (uint16_t*)0x060003A0u) *(volatile uint16_t*)0x060003A0u = 1;
    else return -30;                                                    /* a BIOS we do not know */
    do {
        r = (*(int (**)(void))0x06000288u)();
    } while (r == 1);
    return -40;
}
#endif
