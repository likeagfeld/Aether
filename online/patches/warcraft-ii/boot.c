/* boot.c - the disc's way into the retail game. Our launcher loads the retail /1.BIN (1,032,192 bytes, 0x06004000 to
 * 0x06100000) as the game directory's first file; the AIP's jump literal (WC2IP.BIN +0xE28) names hook_boot, in
 * WC2IP.BIN's tail (.text2, 0x06003000). hook_boot takes the front end's mailbox, zeroes low RAM, reads HOOK.BIN (the
 * image: link, glue, port, this file's .text) to its home at 0x002D0100 and checks its CRC-32, puts 1.BIN's words in
 * RAM (sites.h) and enters 1.BIN. 1.BIN's own loader then reads 2.BIN into 0x00200000: wc2_bin2_open caps the read
 * at 0xD0000 bytes (all of 2.BIN past +0xB0720 is zero), so the load ends below the home, and wc2_bin2_close puts
 * 2.BIN's words in. A word that is not the retail one, a failed read or a bad CRC goes to *0x0600026C (Aether's guard
 * when launched from Aether, else the BIOS), as our launcher's failed read does. */
#include "glue/xb_types.h"
#include "game/wc2_abi.h"
#include "cdboot.h"
#include "sites.h"

#define T2 __attribute__((section(".text2"), noinline, used))
#define EXE           0x06004000UL                       /* 1.BIN's load address and entry (sets its own SP) */
#define LWRAM_LO      0x00200000UL
#define LWRAM_HI      0x00300000UL
#define BIN2_CAP      0xD0000UL                          /* 2.BIN bytes read: 26 of the loader's 0x8000-byte chunks */
#define BIN2_LEFT     (*(volatile u32 *)0x060D3188UL)    /* the 2.BIN loader's remaining count (0x0604B1A8) */
#define EXECDMP_VEC   (*(void (*volatile *)(void))0x0600026CUL)
#define MAILBOX_IP    ((volatile u32 *)0x06003FF8UL)    /* mkdisc.py --mailbox 06003FFC: session seed, START seed */

extern u32 hook_start[], image_end[];                    /* wc2.ld */
extern volatile u32 link_mailbox[2];                     /* link.c */

/* HOOK.BIN's LBA, size and CRC-32, written by mkwc2.py into .text2's last 12 bytes. */
const volatile u32 wc2_hookfile[3] __attribute__((section(".text2.zdesc"), used)) = {0, 0, 0};

/* Game routines through volatile pointers, never a constant cast at the call (D24). */
typedef u32 (*wc2_fn4)(u32, u32, u32, u32);
static wc2_fn4 const volatile g_fopen = (wc2_fn4)0x06041EBCUL;
static wc2_fn4 const volatile g_fclose = (wc2_fn4)0x06041EA0UL;

volatile u32 wc2_boot_state;    /* 1: 1.BIN's words in; 2: 2.BIN's load capped; 3: 2.BIN's words in */

/* Every site holds its retail word, then every site is written: 1, or 0 (nothing written) on any other word. */
static u32 wc2_apply(const struct wc2_site *t, u32 n)
{
    u32 i;

    for (i = 0; i < n; i++)
        if (*(volatile u32 *)t[i].addr != t[i].orig)
            return 0;
    for (i = 0; i < n; i++)
        *(volatile u32 *)t[i].addr = t[i].val;
    return 1;
}

/* After HOOK.BIN is in: 1.BIN's words. */
u32 wc2_boot_apply(void)
{
    if (!wc2_apply(wc2_sites_1bin, WC2_NSITES(wc2_sites_1bin)))
        return 0;
    wc2_boot_state = 1;
    return 1;
}

/* 2.BIN's loader opens it (pool 0x0604B27C): then the remaining count is capped, so the 0x8000-byte reads stop at
 * 0x002D0000. Only that loader holds this word (its sole loader 0x0604B19E). */
u32 wc2_bin2_open(u32 a0, u32 a1, u32 a2, u32 a3)
{
    u32 r;
    WC2_MAC_SAVE;
    r = g_fopen(a0, a1, a2, a3);
    if (BIN2_LEFT > BIN2_CAP)
        BIN2_LEFT = BIN2_CAP;
    wc2_boot_state = 2;
    WC2_MAC_RESTORE;
    return r;
}

/* 2.BIN's loader closes it (pool 0x0604B298, sole loader 0x0604B1D6): 2.BIN is in RAM; its words go in. */
u32 wc2_bin2_close(u32 a0, u32 a1, u32 a2, u32 a3)
{
    u32 r;
    WC2_MAC_SAVE;
    r = g_fclose(a0, a1, a2, a3);
    if (!wc2_apply(wc2_sites_2bin, WC2_NSITES(wc2_sites_2bin)))
        EXECDMP_VEC();
    wc2_boot_state = 3;
    WC2_MAC_RESTORE;
    return r;
}

/* Called by the AIP in place of 1.BIN (which our launcher loaded). Only .text2 runs before HOOK.BIN is in. */
void T2 hook_boot(void)
{
    void (*volatile g_exe)(void) = (void (*)(void))EXE;
    u32 (*volatile g_apply)(void) = wc2_boot_apply;
    volatile u32 *p;
    u32 sseed = MAILBOX_IP[0], seed = MAILBOX_IP[1], n = (u32)image_end - (u32)hook_start;

    MAILBOX_IP[0] = MAILBOX_IP[1] = 0;
    for (p = (volatile u32 *)LWRAM_LO; p < (volatile u32 *)LWRAM_HI; p++)
        *p = 0;
    if (wc2_hookfile[1] != n || cdb_read(wc2_hookfile[0], n, (volatile unsigned long *)hook_start) ||
        cdb_crc32((const volatile unsigned char *)hook_start, n) != wc2_hookfile[2])
        EXECDMP_VEC();
    link_mailbox[0] = sseed;
    link_mailbox[1] = seed;
    if (!g_apply())
        EXECDMP_VEC();
    g_exe();
}
