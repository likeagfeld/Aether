/* menu/host-tests/test_cwx.c -- the pure half of the CWX boot (menu/launcher/cwxplan.h). BSD-3-Clause. */
#include "th.h"
#include "cwxplan.h"

static void be32(uint8_t *p, uint32_t v) { p[0] = (uint8_t)(v >> 24); p[1] = (uint8_t)(v >> 16); p[2] = (uint8_t)(v >> 8); p[3] = (uint8_t)v; }
static void le32(uint8_t *p, uint32_t v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); p[2] = (uint8_t)(v >> 16); p[3] = (uint8_t)(v >> 24); }

/* one ECMA-119 §9.1 directory record at r: length, extent (both-endian), data length (both-endian), flags, name */
static uint32_t rec(uint8_t *r, uint32_t lba, uint32_t size, uint8_t flags, const char *name, uint8_t nl)
{
    uint32_t len = 33u + nl + (nl % 2 == 0);
    memset(r, 0, len);
    r[0] = (uint8_t)len;
    le32(r + 2, lba); be32(r + 6, lba);
    le32(r + 10, size); be32(r + 14, size);
    r[25] = flags;
    r[32] = nl;
    memcpy(r + 33, name, nl);
    return len;
}

static uint8_t ip[0x8000], dir[4096];   /* ip: the launcher's 16-sector read */

static void mk_ip(const char *hdr, uint32_t ip_size, uint32_t first)
{
    memset(ip, 0, sizeof ip);
    memset(ip, ' ', 0x100);
    memcpy(ip, hdr, 16);
    be32(ip + 0xE0, ip_size);
    be32(ip + 0xF0, first);
}

/* --- the direct boot's hand-off against a model of the BIOS start and of SYS_INIT: SYS_INIT copies its patch to *0x260,
 * keeps the old *0x2DC in the copy's last long and points *0x2DC at the copy; the Reset button's NMI calls *0x2DC, and the
 * copy calls the long it kept. Discs carry two forms: 22 longs (Aether's too), and 21. */
#define HOME 0x06000D00u
#define HOOK 0x00002650u
static uint8_t rom[OM_BIOS_ROM_N], hw[0x1000], aeip[0x1000];
static uint32_t get32(const uint8_t *p) { return (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3]; }
static void mk_rom(void)
{
    uint32_t i;
    for (i = 0; i < sizeof rom; i++) rom[i] = (uint8_t)(i * 7u + 3u);
    be32(rom + 0x344, 0x238); be32(rom + 0x348, 0x06000220); be32(rom + 0x34C, 0x20000820);
    be32(rom + 0x35C, 8); be32(rom + 0x360, 0x060002C0); be32(rom + 0x364, 0x20001100);
    be32(rom + 0x860, HOME);                                 /* 0x06000260 */
    be32(rom + 0x111C, HOOK);                                /* 0x060002DC */
}
static void bios_start(void)
{
    memset(hw, 0, sizeof hw);
    memcpy(hw + 0x220, rom + 0x820, 0x8E0);
    memcpy(hw + 0x2C0, rom + 0x1100, 0x20);
}
static void sys_init(uint32_t longs)
{
    uint32_t home = get32(hw + 0x260) - 0x06000000u, old = get32(hw + 0x2DC), kept = 4u * (longs - 1u);
    memset(hw + home, 0xEE, 4u * longs);
    be32(hw + home, kept);                                   /* the model's own: where this copy looks for its long */
    be32(hw + home + kept, old);
    be32(hw + 0x2DC, 0x06000000u + home);
}
static int reset_calls(void)
{   /* the calls from *0x2DC until the ROM's own; -1: never */
    uint32_t at = get32(hw + 0x2DC), kept;
    int n;
    for (n = 0; n < 8; n++) {
        if (at == HOOK) return n;
        if (at < 0x06000000u || at >= 0x06000FA0u) return -2;
        at -= 0x06000000u;
        kept = get32(hw + at);
        if (kept != 0x54 && kept != 0x50) return -2;
        at = get32(hw + at + kept);
    }
    return -1;
}
#define AETHER 22u
static void game_boot(void) { om_cwx_cells(hw, rom, NULL); }     /* cwxboot.c's hand-off to a game */
static void warm_boot(void) { om_cwx_cells(hw, rom, aeip); sys_init(AETHER); }   /* ... and the return's */
static void only_these_cells(int warm)
{
    static uint8_t was[0x1000];
    uint32_t i, bad = 0;
    memset(hw, 0x80, sizeof hw);
    memcpy(was, hw, sizeof hw);
    om_cwx_cells(hw, rom, warm ? aeip : NULL);
    for (i = 0; i < sizeof hw; i++) {
        uint8_t w = was[i];
        if (i >= 0x2DC && i < 0x2E0) w = rom[0x1100 + i - 0x2C0];
        if (warm) {
            if (i >= 0x260 && i < 0x264) w = rom[0x600 + i];
            if (i >= 0x2A0 && i < 0x2C0) w = aeip[0xE0 + i - 0x2A0];
            if (i >= 0xA80 && i < 0xB00) w = rom[0x600 + i];
            if (i >= 0xB00 && i < 0xC00) w = 0;
        }
        bad += hw[i] != w;
    }
    CHECK_INT(bad, 0);
}
static void unknown_bios(void)
{   /* the warm entry is refused before the hand-off (cwxboot.c); a game boots, and either way nothing is written */
    static uint8_t was[0x1000];
    CHECK_INT(om_cwx_bios_known(rom), 0);
    memcpy(was, hw, sizeof hw);
    om_cwx_cells(hw, rom, NULL);
    CHECK_INT(memcmp(was, hw, sizeof hw), 0);
    om_cwx_cells(hw, rom, aeip);
    CHECK_INT(memcmp(was, hw, sizeof hw), 0);
}

static void handoff_cells(void)
{
    static const uint32_t form[2] = { 22, 21 };
    uint32_t i;
    int k, f;
    mk_rom();
    for (i = 0; i < sizeof aeip; i++) aeip[i] = (uint8_t)(i ^ 0x5A);
    CHECK_INT(om_cwx_bios_known(rom), 1);
    for (f = 0; f < 2; f++) {
        bios_start(); sys_init(AETHER);
        CHECK_INT(reset_calls(), 1);                          /* the menu, started by the BIOS */
        sys_init(form[f]);
        CHECK_INT(reset_calls(), -1);                         /* the fault: the game's on top, the patch calls itself */
        bios_start(); sys_init(AETHER);
        game_boot(); sys_init(form[f]);
        CHECK_INT(reset_calls(), 1);                          /* menu, then a game booted directly */
        for (k = 0; k < 3; k++) {
            warm_boot();
            CHECK_INT(reset_calls(), 1);                      /* the return after it */
            game_boot(); sys_init(form[f]);
            CHECK_INT(reset_calls(), 1);                      /* and the next game */
        }
        bios_start(); sys_init(form[f]);                      /* a game the BIOS booted, then the return */
        warm_boot();
        CHECK_INT(reset_calls(), 1);
    }
    /* a game without SYS_INIT: the BIOS's own routine, then the return */
    bios_start(); sys_init(AETHER);
    game_boot();
    CHECK_INT(reset_calls(), 0);
    warm_boot();
    CHECK_INT(reset_calls(), 1);
    /* a game that moved the patch's home, or whose memory is gone from under it */
    bios_start(); sys_init(22);
    be32(hw + 0x260, 0x06000E00); sys_init(22); memset(hw + 0xD00, 0xEE, 0x200);
    warm_boot();
    CHECK_INT(reset_calls(), 1);
    CHECK_INT(get32(hw + 0x2DC), HOME);

    only_these_cells(0);
    only_these_cells(1);

    /* another start-up table, or words that cannot be the hook or the home */
    {
        static const struct { uint16_t at; uint32_t v; } t[] = {
            { 0x344, 0x237 }, { 0x348, 0x06000200 }, { 0x34C, 0x20000840 }, { 0x35C, 7 }, { 0x360, 0x060002E0 },
            { 0x364, 0x20001200 }, { 0x111C, 0 }, { 0x111C, 0x2651 }, { 0x111C, 0x00080000 }, { 0x111C, HOME },
            { 0x860, 0 }, { 0x860, 0x06000D02 }, { 0x860, 0x06001000 }, { 0x860, 0x06000B00 }, { 0x860, 0x06002000 } };
        static const uint16_t row[] = { 0x344, 0x348, 0x34C, 0x35C, 0x360, 0x364 };
        for (i = 0; i < sizeof t / sizeof t[0]; i++) {
            mk_rom();
            be32(rom + t[i].at, t[i].v);
            unknown_bios();
        }
        for (i = 0; i < sizeof row / sizeof row[0]; i++) {
            mk_rom();
            rom[row[i] + 3] ^= 4;
            unknown_bios();
        }
    }
}

int main(void)
{
    uint32_t lba = 0, size = 0, o;
    om_cwx_plan p;
    /* headers */
    mk_ip("SEGA SEGASATURN ", 0x1800, 0x06004000);
    CHECK_INT(om_cwx_header(ip), 0);
    mk_ip("PSEUDO SATURN   ", 0x1800, 0x06004000);
    CHECK_INT(om_cwx_header(ip), 0);
    mk_ip("SEGA SEGASATURN!", 0x1800, 0x06004000);
    CHECK_INT(om_cwx_header(ip), OM_CWX_E_HEADER);
    /* the 1st Read File: file identifier [2], the third record */
    memset(dir, 0, sizeof dir);
    o = rec(dir, 20, 2048, 2, "\0", 1);
    o += rec(dir + o, 20, 2048, 2, "\1", 1);
    rec(dir + o, 25, 123456, 0, "0.BIN;1", 7);
    CHECK_INT(om_cwx_first(dir, 2048, &lba, &size), 0);
    CHECK_INT(lba, 25); CHECK_INT(size, 123456);
    CHECK_INT(om_cwx_first(dir, (uint32_t)o, &lba, &size), OM_CWX_E_FIRST);      /* only "." and ".." */
    memset(dir, 0, sizeof dir);
    o = rec(dir, 20, 4096, 2, "\0", 1);
    o += rec(dir + o, 20, 4096, 2, "\1", 1);
    rec(dir + o, 30, 2048, 2, "SUBDIR", 6);
    CHECK_INT(om_cwx_first(dir, 4096, &lba, &size), OM_CWX_E_FIRST);            /* a folder is not a program */
    memset(dir, 0, sizeof dir);                                                   /* records continue in sector 2 */
    o = rec(dir, 20, 4096, 2, "\0", 1);
    rec(dir + o, 20, 4096, 2, "\1", 1);
    rec(dir + 2048, 31, 777, 0, "A.BIN;1", 7);
    CHECK_INT(om_cwx_first(dir, 4096, &lba, &size), 0);
    CHECK_INT(lba, 31); CHECK_INT(size, 777);
    CHECK_INT(om_cwx_first(dir, 2048, &lba, &size), OM_CWX_E_FIRST);
    dir[0] = 200;                                                                 /* a record past the buffer */
    CHECK_INT(om_cwx_first(dir, 150, &lba, &size), OM_CWX_E_FIRST);
    /* the plan: HWRAM program read in place */
    mk_ip("SEGA SEGASATURN ", 0x1800, 0x06004000);
    CHECK_INT(om_cwx_plan_make(ip, sizeof ip, 25, 0x10000, &p), 0);
    CHECK_INT(p.exec, 0x06004000); CHECK_INT(p.data, 0x06004000); CHECK_INT(p.size, 0x10000);
    CHECK_INT(p.fad, 175); CHECK_INT(p.ip_size, 0x1800);
    CHECK_INT(om_cwx_plan_make(ip, sizeof ip, 25, OM_CWX_HW_END - 0x06004000, &p), 0);      /* up to the end of HWRAM */
    CHECK_INT(om_cwx_plan_make(ip, sizeof ip, 25, OM_CWX_HW_END - 0x06004000 + 4, &p), OM_CWX_E_SIZE);
    mk_ip("SEGA SEGASATURN ", 0x1800, 0x26004000);                               /* the cache-through alias */
    CHECK_INT(om_cwx_plan_make(ip, sizeof ip, 25, 0x1000, &p), 0);
    CHECK_INT(p.data, 0x26004000);
    mk_ip("SEGA SEGASATURN ", 0x1800, 0x06003800);                               /* right after a 6 KB IP */
    CHECK_INT(om_cwx_plan_make(ip, sizeof ip, 25, 0x1000, &p), 0);
    mk_ip("SEGA SEGASATURN ", 0x1800, 0x06003400);                               /* over its zero last 1 KB */
    CHECK_INT(om_cwx_plan_make(ip, sizeof ip, 25, 0x1000, &p), 0);
    memset(ip + 0x1000, 0xA5, 0x500);                                            /* used up to +0x1500 */
    CHECK_INT(om_cwx_plan_make(ip, sizeof ip, 25, 0x1000, &p), OM_CWX_E_SIZE);
    memset(ip + 0x1400, 0, 0x100);                                               /* now used up to +0x1400 */
    CHECK_INT(om_cwx_plan_make(ip, sizeof ip, 25, 0x1000, &p), 0);
    mk_ip("SEGA SEGASATURN ", 0x1800, 0x06003200);
    memset(ip + 0x1000, 0xA5, 0x400);                                            /* used up to +0x1400 */
    CHECK_INT(om_cwx_plan_make(ip, sizeof ip, 25, 0x1000, &p), OM_CWX_E_SIZE);
    CHECK_INT(om_cwx_plan_make(ip, 0x1200, 25, 0x1000, &p), 0);                 /* only ip_len bytes are looked at */
    CHECK_INT(om_cwx_plan_make(ip, 0x1203, 25, 0x1000, &p), 0);                 /* a partial long is not looked at */
    CHECK_INT(om_cwx_plan_make(ip, 0x204, 25, 0x1000, &p), 0);                  /* under 1000H: 1000H */
    mk_ip("SEGA SEGASATURN ", 0x1800, 0x06003400);
    ip[0x1200] = 1;                                                              /* one byte of a long: that long */
    CHECK_INT(om_cwx_plan_make(ip, sizeof ip, 25, 0x1000, &p), 0);
    mk_ip("SEGA SEGASATURN ", 0x1800, 0x06003200);
    ip[0x1203] = 1;                                                              /* its last byte: up to +0x1204 */
    CHECK_INT(om_cwx_plan_make(ip, sizeof ip, 25, 0x1000, &p), OM_CWX_E_SIZE);
    mk_ip("SEGA SEGASATURN ", 0x1800, 0x06003800);
    memset(ip + 0x1800, 0xA5, 0x100);                                            /* past the IP size: not the IP */
    CHECK_INT(om_cwx_plan_make(ip, sizeof ip, 25, 0x1000, &p), 0);
    mk_ip("SEGA SEGASATURN ", 0x1800, 0x06002C00);                               /* inside the first 1000H */
    CHECK_INT(om_cwx_plan_make(ip, sizeof ip, 25, 0x1000, &p), OM_CWX_E_SIZE);
    mk_ip("SEGA SEGASATURN ", 0x8000, 0x06002FFC);                               /* one long short of it */
    CHECK_INT(om_cwx_plan_make(ip, sizeof ip, 25, 0x1000, &p), OM_CWX_E_SIZE);
    /* Daytona USA (USA), MK-81200 V1.000 (hardware 2026-11-25: step 9 rc -94): IP size 8000H, 1st Read Address
     * 0x06003000, the IP's last non-zero byte at +0xE8A, APROG.BIN (the third root record) at LBA 21, 394,896 B */
    mk_ip("SEGA SEGASATURN ", 0x8000, 0x06003000);
    memcpy(ip + 0x10, "SEGA ENTERPRISESMK-81200  V1.000", 32);
    memset(ip + 0x100, 0xA5, 0xE8B - 0x100);
    CHECK_INT(om_cwx_plan_make(ip, sizeof ip, 21, 394896, &p), 0);
    CHECK_INT(p.exec, 0x06003000); CHECK_INT(p.data, 0x06003000); CHECK_INT(p.size, 394896);
    CHECK_INT(p.fad, 171); CHECK_INT(p.ip_size, 0x8000);
    be32(ip + 0xF0, 0x26003000);                                                 /* the cache-through alias */
    CHECK_INT(om_cwx_plan_make(ip, sizeof ip, 21, 394896, &p), 0);
    CHECK_INT(p.data, 0x26003000);
    ip[0x1000] = 1;                                                              /* an IP byte under the program */
    CHECK_INT(om_cwx_plan_make(ip, sizeof ip, 21, 394896, &p), OM_CWX_E_SIZE);
    be32(ip + 0xF0, 0x06003000);
    CHECK_INT(om_cwx_plan_make(ip, sizeof ip, 21, 394896, &p), OM_CWX_E_SIZE);
    /* LWRAM program: read to OM_CWX_HW_LO, copied by the tail, never reaching the tail */
    mk_ip("SEGA SEGASATURN ", 0x1000, 0x00200000);
    CHECK_INT(om_cwx_plan_make(ip, sizeof ip, 40, 0x20000, &p), 0);
    CHECK_INT(p.exec, 0x00200000); CHECK_INT(p.data, OM_CWX_HW_LO); CHECK_INT(p.fad, 190);
    CHECK_INT(om_cwx_plan_make(ip, sizeof ip, 40, OM_CWX_TAIL - 0x00200000, &p), OM_CWX_E_SIZE);   /* fits LWRAM, not HWRAM */
    mk_ip("SEGA SEGASATURN ", 0x1000, 0x002F0000);
    CHECK_INT(om_cwx_plan_make(ip, sizeof ip, 40, OM_CWX_TAIL - 0x002F0000, &p), 0);
    CHECK_INT(om_cwx_plan_make(ip, sizeof ip, 40, OM_CWX_TAIL - 0x002F0000 + 4, &p), OM_CWX_E_SIZE);
    mk_ip("SEGA SEGASATURN ", 0x8000, 0x00200000);                               /* the copy at 0x06004000 is */
    memset(ip + 0x1F00, 0xA5, 0x100);                                            /* zeroed before the IP runs: */
    CHECK_INT(om_cwx_plan_make(ip, sizeof ip, 40, 0x1000, &p), 0);              /* the IP must end by +0x2000 */
    ip[0x2000] = 1;
    CHECK_INT(om_cwx_plan_make(ip, sizeof ip, 40, 0x1000, &p), OM_CWX_E_SIZE);
    /* addresses */
    mk_ip("SEGA SEGASATURN ", 0x1000, 0x06004002);
    CHECK_INT(om_cwx_plan_make(ip, sizeof ip, 40, 16, &p), OM_CWX_E_ADDR);
    mk_ip("SEGA SEGASATURN ", 0x1000, 0x00100000);                               /* not work RAM */
    CHECK_INT(om_cwx_plan_make(ip, sizeof ip, 40, 16, &p), OM_CWX_E_ADDR);
    mk_ip("SEGA SEGASATURN ", 0x1000, 0x06100000);
    CHECK_INT(om_cwx_plan_make(ip, sizeof ip, 40, 16, &p), OM_CWX_E_ADDR);
    mk_ip("SEGA SEGASATURN ", 0x1000, 0);                                        /* no 1st Read File: nothing read */
    CHECK_INT(om_cwx_plan_make(ip, sizeof ip, 40, 999, &p), 0);
    CHECK_INT(p.exec, 0); CHECK_INT(p.size, 0);
    /* IP size */
    mk_ip("SEGA SEGASATURN ", 0, 0x06004000);
    CHECK_INT(om_cwx_plan_make(ip, sizeof ip, 40, 16, &p), OM_CWX_E_IPSIZE);
    mk_ip("SEGA SEGASATURN ", 0x8004, 0x0600C000);
    CHECK_INT(om_cwx_plan_make(ip, sizeof ip, 40, 16, &p), OM_CWX_E_IPSIZE);
    mk_ip("SEGA SEGASATURN ", 0x1002, 0x06004000);
    CHECK_INT(om_cwx_plan_make(ip, sizeof ip, 40, 16, &p), OM_CWX_E_IPSIZE);
    mk_ip("JUNK JUNK JUNK J", 0x1000, 0x06004000);
    CHECK_INT(om_cwx_plan_make(ip, sizeof ip, 40, 16, &p), OM_CWX_E_HEADER);
    CHECK_STR(om_cwx_strerror(OM_CWX_E_SIZE), "CWX: program does not fit in work RAM");
    CHECK(om_cwx_strerror(-1) == NULL);
    {   /* the return's warm entry: SYS_INIT of Aether's own IP (maker, our AIP stub to the 1st Read), no other IP */
        static uint8_t w[0x1000];
        static const uint8_t aip[12] = { 0xD0, 0x01, 0x40, 0x2B, 0x00, 0x09, 0x00, 0x09, 0x06, 0x00, 0x40, 0x00 };
        memset(w, 0, sizeof w);
        memcpy(w, "SEGA SEGASATURN SEGA TP OMSAT   ", 32);
        w[0xF0] = 0x06; w[0xF2] = 0x40;
        w[0xE80] = 0xD7;
        memcpy(w + 0xF00, aip, sizeof aip);
        CHECK_INT(om_cwx_warm_entry(w, sizeof w), 0x06002E80);
        w[0x14] = 'X';                                        /* another maker: a game's IP boots the ordinary way */
        CHECK_INT(om_cwx_warm_entry(w, sizeof w), 0);
        w[0x14] = ' ';
        w[0xF0A] = 0x50;                                      /* the stub does not jump to the 1st Read address */
        CHECK_INT(om_cwx_warm_entry(w, sizeof w), 0);
        w[0xF0A] = 0x40;
        w[0xE80] = 0;                                         /* no SYS_INIT where it should be */
        CHECK_INT(om_cwx_warm_entry(w, sizeof w), 0);
        w[0xE80] = 0xD7;
        CHECK_INT(om_cwx_warm_entry(w, 0xF00), 0);            /* a short read */
        for (int k = 0; k < 8; k++) {                         /* each byte of the stub's code */
            w[0xF00 + k] ^= 1;
            CHECK_INT(om_cwx_warm_entry(w, sizeof w), 0);
            w[0xF00 + k] ^= 1;
        }
        CHECK_INT(om_cwx_warm_entry(w, sizeof w), 0x06002E80);
    }
    handoff_cells();
    return th_done("test_cwx");
}
