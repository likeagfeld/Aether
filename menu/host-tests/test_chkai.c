/* menu/host-tests/test_chkai.c -- Kai's cheat method under CWX (menu/launcher/chkai.h) against simulated
 * memory: the place rule, the master opcode, code validation, the config layout Kai's handler reads, the 0x00 codes and
 * the displaced instruction (an LWRAM program translated into its HWRAM copy), the cap, and that no block, master or
 * code can reach VibeMenu's in-game-reset memory. A C model of Kai's in-RAM handler (cheat_codes_hdlr_ram.s:29-111,
 * read line by line) runs the built block; the real linked bytes run on the SH-2 model in sbuild check_chkai /
 * tools/tests/test_sh2kai.py. BSD-3-Clause. */
#include "th.h"
#include "chkai.h"
#include "cheatpak.h"
#include "om_fmt.h"

/* simulated RAM: HWRAM 0x06000000-0x060FFFFF and LWRAM 0x00200000-0x002FFFFF, big-endian */
static uint8_t hw[0x100000], lw[0x100000];
static uint8_t *at(uint32_t a)
{
    if (a >= 0x06000000u && a < 0x06100000u) return hw + (a - 0x06000000u);
    if (a >= 0x00200000u && a < 0x00300000u) return lw + (a - 0x00200000u);
    printf("FAIL access outside RAM %08X\n", a);
    exit(2);
}
static uint16_t rd16(uint32_t a) { return om_be16(at(a)); }
static void wr16(uint32_t a, uint16_t v) { om_put16(at(a), v); }
static const om_chk_mem mem = { rd16, wr16 };

/* stand-ins for the two Kai objects' bytes (the real ones are checked by sbuild); a recognisable fill */
static uint8_t boot[OM_CHK_BOOT], hdlr[OM_CHK_HDLR];

/* Kai's handler, as cheat_codes_hdlr_ram.s does it, reading the config at cfg in simulated RAM */
static void kai_handler(uint32_t cfg)
{
    uint32_t en = om_be32(at(cfg + 48)), n, p;
    if (en && rd16(en) != rd16(cfg + 52))
        return;
    n = rd16(cfg + 58);
    for (p = cfg + 64; n; n--, p += 8) {
        uint32_t a = om_be32(at(p));
        uint16_t v = rd16(p + 4);
        if (*at(p + 6) == 1) wr16(a, v);
        else *at(a) = (uint8_t)v;                        /* every other cached command: the low byte (M5) */
    }
}

static om_ch_file f;
static void file_reset(uint32_t master, uint16_t opc, uint32_t loc, uint16_t cache4)
{
    memset(&f, 0, sizeof f);
    f.master_addr = master;
    f.master_value = opc;
    f.location = loc;
    f.cache4 = cache4;
    f.flags = OM_CP_G_MASTER | OM_CP_G_CWX;
}
static void add_cheat(const char *name, int on, int n, const uint32_t *a, const uint16_t *v, const uint8_t *c)
{
    om_ch_cheat *ch = &f.cheat[f.ncheats++];
    int i;
    strcpy(ch->name, name);
    ch->flags = on ? OM_CH_ON : 0;
    ch->first = f.ncodes;
    ch->count = (uint16_t)n;
    for (i = 0; i < n; i++) {
        f.code[f.ncodes].addr = a[i];
        f.code[f.ncodes].value = v[i];
        f.code[f.ncodes].cmd = c[i];
        f.ncodes++;
    }
}
static void add1(const char *name, int on, uint32_t a, uint16_t v, uint8_t c) { add_cheat(name, on, 1, &a, &v, &c); }

static void place_rule(void)
{
    CHECK_INT(om_chk_place(0x06002800u), OM_RES_BASE);
    CHECK_INT(om_chk_place(0), OM_RES_BASE);
    CHECK_INT(om_chk_place(0x06002808u), OM_RES_BASE);
    CHECK_INT(om_chk_place(0x06002D44u), OM_RES_BASE);
    CHECK_INT(om_chk_place(0x060FF000u), 0x060FF000u);
    CHECK_INT(om_chk_place(0x06000B00u), 0x06000B00u);
    CHECK_INT(om_chk_place(0x0602B308u), 0x0602B308u);   /* Kai's Virtual Hydlide: 8-aligned, kept */
    CHECK_INT(om_chk_place(0x060FF002u), 0);              /* not long-word aligned */
    CHECK_INT(om_chk_place(0x06000040u), 0);              /* the vectors (and Task 27a's guard slots) */
    CHECK_INT(om_chk_place(0x060003C0u), 0);              /* SYS_EXECDMP's guard */
    CHECK_INT(om_chk_place(0x06000900u), 0);              /* the BIOS dispatcher */
    CHECK_INT(om_chk_place(0x060027F0u), 0);              /* would run into the stub */
    CHECK_INT(om_chk_place(0x06002200u), 0);              /* the IP's live code */
    CHECK_INT(om_chk_place(0x06003F00u), 0);              /* the IP area */
    CHECK_INT(om_chk_place(0x060FFF00u), 0);              /* past the end of HWRAM */
    CHECK_INT(om_chk_place(0x00280000u), 0);              /* LWRAM: the CWX tail's home, cleared by it */
    CHECK_INT(om_chk_place(0x06000C80u), 0);              /* runs into the BIOS slave stack */
    CHECK_INT(om_chk_place(0x06001800u), 0);              /* the master stack */
}

static void master_opc(void)
{
    CHECK_INT(om_chk_master_opc(0xC305), 0xC305);
    CHECK_INT(om_chk_master_opc(0xC30A), 0xC30A);
    CHECK_INT(om_chk_master_opc(0xC321), 0xC305);              /* trapa #0x21 is not vector 1 */
    CHECK_INT(om_chk_master_opc(0xFFFF), 0xC305);
    CHECK_INT(om_chk_master_opc(0x230B), 0xC305);
    CHECK_INT(om_chk_master_opc(0x0200), 0xC305);
}

static void validation(void)
{
    CHECK_INT(om_chk_code_ok(0x0607FFFFu, 0x01), OM_CHV_ODD);
    CHECK_INT(om_chk_code_ok(0x0607FFFFu, 0x03), OM_CHV_OK);   /* 8-bit: any address */
    CHECK_INT(om_chk_code_ok(0x0607FFFFu, 0x0D), OM_CHV_ODD);  /* the handler reads a word there */
    CHECK_INT(om_chk_code_ok(0x0607FFFFu, 0x00), OM_CHV_ODD);
    CHECK_INT(om_chk_code_ok(0x06002600u, 0x01), OM_CHV_BLOB);
    CHECK_INT(om_chk_code_ok(0x06002900u, 0x01), OM_CHV_BLOB);
    CHECK_INT(om_chk_code_ok(0x06000040u, 0x01), OM_CHV_GUARD);
    CHECK_INT(om_chk_code_ok(0x060003C0u, 0x03), OM_CHV_GUARD);
    CHECK_INT(om_chk_code_ok(0x06000914u, 0x01), OM_CHV_GUARD);
    CHECK_INT(om_chk_code_ok(0x05000000u, 0x01), OM_CHV_RANGE);
    CHECK_INT(om_chk_code_ok(0x06100000u, 0x01), OM_CHV_RANGE);
    CHECK_INT(om_chk_code_ok(0x26070000u, 0x01), OM_CHV_RANGE);   /* the cache-through alias is refused too */
    CHECK_INT(om_chk_code_ok(0x06070000u, 0x08), OM_CHV_CMD);
    CHECK_INT(om_chk_code_ok(0x06070000u, 0x02), OM_CHV_CMD);
    CHECK_INT(om_chk_code_ok(0x0020126Au, 0x01), OM_CHV_OK);      /* Kai's LWRAM codes (10 in the shipped table) */
    CHECK_INT(om_chk_code_ok(0x06004000u, 0x01), OM_CHV_OK);
    CHECK_INT(om_chk_code_ok(0x060FFFFEu, 0x01), OM_CHV_OK);
    CHECK(strlen(om_chk_why(OM_CHV_BLOB)) <= 38 && strlen(om_chk_why(OM_CHV_RANGE)) <= 38);
    /* 0.2: only ours and the BIOS's are refused -- up to the IGR stub's end; the IP's own code past it is the game's
     * (Panzer Dragoon Saga's bypass, GameHacking.org: 06002EB0 USA/PAL, 06002ED0 JP) */
    CHECK_INT(om_chk_code_ok(0x06002D46u, 0x01), OM_CHV_BLOB);
    CHECK_INT(om_chk_code_ok(0x06002D47u, 0x03), OM_CHV_BLOB);
    CHECK_INT(om_chk_code_ok(0x06002D48u, 0x01), OM_CHV_OK);
    CHECK_INT(om_chk_code_ok(0x06002EB0u, 0x01), OM_CHV_OK);
    CHECK_INT(om_chk_code_ok(0x06002ED0u, 0x01), OM_CHV_OK);
    CHECK_INT(om_chk_code_ok(0x06003FFEu, 0x01), OM_CHV_OK);
    CHECK_INT(om_chk_code_ok(0x06001000u, 0x01), OM_CHV_GUARD);
    CHECK_INT(om_chk_code_ok(0x06002270u, 0x01), OM_CHV_GUARD);   /* the security code's read cell (the hook) */
    CHECK(strstr(om_chk_why(OM_CHV_GUARD), "06002D47") != 0 && strlen(om_chk_why(OM_CHV_GUARD)) <= 38);
}

/* 0.2: a required cheat (OM_CH_REQ, "Required: bypass check") is armed first whenever any other cheat is, never on its
 * own; its own on flag means nothing; the cap never drops it */
static void required(void)
{
    om_chk_plan p;
    int jhl, i;
    for (jhl = 0; jhl < 2; jhl++) {
        file_reset(0x06000914u, 0xC305, 0x06002800u, 39);
        add1("Required: bypass check", 0, 0x06002EB0u, 0x0009, 1);
        f.cheat[0].flags = OM_CH_REQ;
        add1("HP", 0, 0x0604A6CCu, 0x270F, 1);
        CHECK_INT(jhl ? om_chk_plan_jhl(&f, &p) : om_chk_plan_make(&f, &p), OM_CHS_NONE);
        CHECK_INT(om_chk_active(&f), 0);
        f.cheat[0].flags = OM_CH_REQ | OM_CH_ON;           /* a stale tick: still not armed alone */
        CHECK_INT(jhl ? om_chk_plan_jhl(&f, &p) : om_chk_plan_make(&f, &p), OM_CHS_NONE);
        f.cheat[1].flags = OM_CH_ON;
        CHECK_INT(jhl ? om_chk_plan_jhl(&f, &p) : om_chk_plan_make(&f, &p), OM_CHS_ARMED);
        CHECK_INT(p.ncache, 2);
        CHECK_INT(p.cache[0].addr, 0x06002EB0u);
        CHECK_INT(p.cache[0].value, 0x0009);
        CHECK_INT(p.cache[1].addr, 0x0604A6CCu);
        CHECK_INT(om_chk_active(&f), 2);
        f.cheat[0].flags = OM_CH_REQ;
        CHECK_INT(om_chk_active(&f), 2);
        file_reset(0x06000914u, 0xC305, 0x06002800u, 39);   /* 30 one-code cheats on: the required one still goes in */
        for (i = 0; i < 30; i++) add1("X", 1, 0x06070000u + 2u * (uint32_t)i, 1, 1);
        add1("Required: bypass check", 0, 0x06002EB0u, 0x0009, 1);
        f.cheat[30].flags = OM_CH_REQ;
        CHECK_INT(jhl ? om_chk_plan_jhl(&f, &p) : om_chk_plan_make(&f, &p), OM_CHS_ARMED);
        CHECK_INT(p.ncache, 30);
        CHECK_INT(p.cache[0].addr, 0x06002EB0u);
        CHECK_INT(p.cache[29].addr, 0x06070000u + 2u * 28u);
    }
}

/* the layout Kai's handler reads (M5: enable address +48, value +52, count +58, codes from +64, handler after) */
static void layout(void)
{
    static uint8_t img[OM_CHK_MAX];
    om_chk_plan p;
    uint32_t n, i;
    file_reset(0x06000914u, 0xC305, 0x06002800u, 39);
    add1("BOOT", 1, 0x06050000u, 0x1234, 0x00);
    {
        uint32_t a[3] = { 0x06060000u, 0x06060010u, 0x06061000u };
        uint16_t v[3] = { 0x0380, 0x0063, 0x0001 };
        uint8_t c[3] = { 0x01, 0x03, 0x0D };
        add_cheat("TWO", 1, 3, a, v, c);
    }
    add1("OFF", 0, 0x06062000u, 0x0001, 0x01);
    add1("ENABLE2", 1, 0x06063000u, 0x0002, 0x0D);
    CHECK_INT(om_chk_plan_make(&f, &p), OM_CHS_ARMED);
    CHECK_INT(p.place, OM_RES_BASE);
    CHECK_INT(p.ncache, 2);                               /* no 0x00 / 0x0D in the cache */
    CHECK_INT(p.nboot, 1);
    CHECK_INT(p.en_addr, 0x06063000u);                    /* the LAST enable code */
    CHECK_INT(p.en_val, 2);
    CHECK_INT(p.vec, 5);
    CHECK_INT(p.len, 64 + 16 + 96);
    p.saved = 0x224B;
    n = om_chk_build(img, sizeof img, &p, boot, sizeof boot, hdlr, sizeof hdlr);
    CHECK_INT(n, 64 + 16 + 96);
    CHECK(!memcmp(img, boot, 32));                        /* the bootstrap's header half */
    CHECK_INT(om_be16(img + 32), 0x224B);                 /* the displaced instruction, in the bootstrap's nop slot */
    CHECK(!memcmp(img + 34, boot + 34, 6));               /* nop, rte, nop */
    CHECK_INT(om_be32(img + 40), OM_RES_BASE + 64 + 16);  /* the handler, right after the codes */
    CHECK_INT(om_be32(img + 44), OM_RES_BASE);
    CHECK_INT(om_be32(img + 48), 0x06063000u);
    CHECK_INT(om_be16(img + 52), 2);
    CHECK_INT(om_be16(img + 58), 2);
    CHECK_INT(om_be32(img + 64), 0x06060000u);
    CHECK_INT(om_be16(img + 68), 0x0380);
    CHECK_INT(img[70], 0x01);
    CHECK_INT(om_be32(img + 72), 0x06060010u);
    CHECK_INT(img[78], 0x03);
    CHECK(!memcmp(img + 80, hdlr, sizeof hdlr));
    for (i = 54; i < 58; i++) CHECK_INT(img[i], 0);
    CHECK_INT(om_chk_build(img, n - 1, &p, boot, sizeof boot, hdlr, sizeof hdlr), 0);   /* too small a cap */
    CHECK_INT(om_chk_build(img, sizeof img, &p, boot, 38, hdlr, sizeof hdlr), 0);       /* not Kai's bootstrap */
}

/* the whole arming on simulated RAM: Golden Axe: The Duel's "Unl Energy for P1" (Kai 2024: 06078A5C:0080:01, master
 * 06000914:C305) as a user-added cheat on a record with no master: the energy holds while the cheat is on and drains
 * while it is off -- the hardware row's own check, on the model */
static int ga_run(int on)
{
    static uint8_t img[OM_CHK_MAX];
    om_chk_plan p;
    uint32_t n, frame;
    memset(hw, 0, sizeof hw);
    wr16(0x06000914u, 0x224B);                            /* the dispatcher's `or r4,r2` (plan Task 27a M1) */
    memset(&f, 0, sizeof f);                              /* the game Kai's 2016 table lacks */
    om_chk_default_master(&f);
    add1("P1 ENERGY", on, 0x06078A5Cu, 0x0080, 0x01);
    if (om_chk_plan_make(&f, &p) != OM_CHS_ARMED) {
        wr16(0x06078A5Cu, 0x0080);                        /* nothing armed: the game alone */
        for (frame = 0; frame < 120; frame++)
            wr16(0x06078A5Cu, (uint16_t)(rd16(0x06078A5Cu) - 1));
        return rd16(0x06078A5Cu) == 0x0080 ? -1 : rd16(0x06078A5Cu);
    }
    n = om_chk_arm(&p, &mem, 0x06004000u, 0x06004000u, 0x80000u, img, sizeof img, boot, sizeof boot, hdlr,
                   sizeof hdlr);
    if (!n || p.saved != 0x224B || p.place != OM_RES_BASE || p.master != 0x06000914u || p.opc != 0xC305)
        return -2;
    memcpy(at(p.place), img, n);                          /* the hook's copy */
    wr16(p.master, p.opc);                                /* then the master */
    wr16(0x06078A5Cu, 0x0080);                            /* full energy */
    for (frame = 0; frame < 120; frame++) {
        wr16(0x06078A5Cu, (uint16_t)(rd16(0x06078A5Cu) - 1));   /* the game hurts P1 */
        if (rd16(p.master) == 0xC305)                     /* the dispatcher's trapa #5 -> the bootstrap */
            kai_handler(om_be32(at(p.place + OM_CHK_P_CFG)));
    }
    return rd16(0x06078A5Cu);
}

static void arm_ga(void)
{
    om_chk_plan p;
    CHECK_INT(ga_run(1), 0x0080);                         /* held */
    CHECK_INT(ga_run(0), 0x0080 - 120);                   /* off: nothing armed, it drains ... */
    memset(&f, 0, sizeof f);
    om_chk_default_master(&f);
    add1("P1 ENERGY", 0, 0x06078A5Cu, 0x0080, 0x01);
    add1("OTHER", 1, 0x06070000u, 0x0001, 0x03);
    CHECK_INT(om_chk_plan_make(&f, &p), OM_CHS_ARMED);
    CHECK_INT(p.ncache, 1);
    CHECK_INT(p.cache[0].addr, 0x06070000u);              /* ... and with another cheat on, P1's is not in the cache */
    CHECK_INT(f.master_addr, OM_CHK_DEF_MASTER);
    CHECK_INT(f.flags & (OM_CP_G_MASTER | OM_CP_G_CWX), OM_CP_G_MASTER | OM_CP_G_CWX);
}

/* the enable code: the codes run only while the word there equals the value */
static void enable_code(void)
{
    static uint8_t img[OM_CHK_MAX];
    om_chk_plan p;
    uint32_t n;
    memset(hw, 0, sizeof hw);
    file_reset(0x06000914u, 0xC305, 0x060FF000u, 125);
    {
        uint32_t a[2] = { 0x06070000u, 0x06070100u };
        uint16_t v[2] = { 0x0007, 0xBEEF };
        uint8_t c[2] = { 0x0D, 0x01 };
        add_cheat("COND", 1, 2, a, v, c);
    }
    CHECK_INT(om_chk_plan_make(&f, &p), OM_CHS_ARMED);
    n = om_chk_arm(&p, &mem, 0x06004000u, 0x06004000u, 0x1000u, img, sizeof img, boot, sizeof boot, hdlr, sizeof hdlr);
    CHECK_INT(p.place, 0x060FF000u);
    memcpy(at(p.place), img, n);
    wr16(0x06070000u, 0x0006);
    kai_handler(p.place);
    CHECK_INT(rd16(0x06070100u), 0);
    wr16(0x06070000u, 0x0007);
    kai_handler(p.place);
    CHECK_INT(rd16(0x06070100u), 0xBEEF);
}

/* an LWRAM program (read to 0x06004000, copied to exec by the tail): 0x00 codes and the displaced instruction go
 * through the HWRAM copy, the master poke (in the hook, after the copy) uses the real address */
static void lwram_program(void)
{
    static uint8_t img[OM_CHK_MAX];
    om_chk_plan p;
    memset(hw, 0, sizeof hw);
    memset(lw, 0, sizeof lw);
    file_reset(0x00201000u, 0xC305, 0x060FF000u, 125);    /* a master in the game's own code (Astal-like) */
    add1("BOOT", 1, 0x00202000u, 0x5555, 0x00);
    add1("RUN", 1, 0x06070000u, 0x0001, 0x01);
    wr16(0x06004000u + 0x1000u, 0x6E03);                  /* the instruction at exec + 0x1000, in the HWRAM copy */
    CHECK_INT(om_chk_xlat(0x00202000u, 0x00200000u, 0x06004000u, 0x10000u), 0x06006000u);
    CHECK_INT(om_chk_xlat(0x00212000u, 0x00200000u, 0x06004000u, 0x10000u), 0x00212000u);   /* past the file */
    CHECK_INT(om_chk_xlat(0x06070000u, 0x06004000u, 0x06004000u, 0x10000u), 0x06070000u);   /* read in place */
    CHECK_INT(om_chk_plan_make(&f, &p), OM_CHS_ARMED);
    CHECK(om_chk_arm(&p, &mem, 0x00200000u, 0x06004000u, 0x10000u, img, sizeof img, boot, sizeof boot, hdlr,
                     sizeof hdlr) > 0);
    CHECK_INT(rd16(0x06006000u), 0x5555);                 /* the 0x00 code, in the copy the tail moves */
    CHECK_INT(rd16(0x00202000u), 0);                      /* not at exec (the tail's copy would erase it) */
    CHECK_INT(p.saved, 0x6E03);
    CHECK_INT(p.master, 0x00201000u);
    CHECK_INT(om_be16(img + OM_CHK_SLOT), 0x6E03);
}

/* what may run moved (review of 27b, I3) and the 0x00 codes that never reach the game (I1) */
static void arm_refusals(void)
{
    static uint8_t img[OM_CHK_MAX];
    static const uint16_t ok[] = { 0x224B, 0x6E03, 0x2122, 0x7004, 0xE001, 0x5123, 0x1234, 0x0124, 0xC901, 0x8012,
                                   0x312C, 0x4F1F & 0xF0FF, 0x0009 };
    static const uint16_t bad[] = { 0x9001, 0xD001, 0xA000, 0xB000, 0x8901, 0x8B01, 0x8D01, 0x8F01, 0x412B, 0x410B,
                                    0x000B, 0x002B, 0x0123, 0x0103, 0x6F03, 0x2F06, 0x4F22, 0x3120, 0x8800, 0xC801,
                                    0x0029, 0x0008, 0x0018, 0x4100, 0x4124, 0x400E, 0x0002, 0xC700,
                                    0xC305, 0x6A0A & 0xF0FF, 0x312E, 0xF000, 0x2128 };
    uint32_t i;
    om_chk_plan p;
    for (i = 0; i < sizeof ok / sizeof ok[0]; i++) CHECK(om_chk_op_safe(ok[i], 0x0009));
    for (i = 0; i < sizeof bad / sizeof bad[0]; i++) CHECK(!om_chk_op_safe(bad[i], 0x0009));
    CHECK(!om_chk_op_safe(0x224B, 0xA123));               /* a bra's delay slot */
    CHECK(!om_chk_op_safe(0x224B, 0x000B));               /* rts's */
    CHECK(!om_chk_op_safe(0x224B, 0x8D02));               /* bt/s's */
    CHECK(om_chk_op_safe(0x224B, 0x8902));                /* bt has none */
    /* an unsafe master instruction: nothing armed, nothing written */
    memset(hw, 0, sizeof hw);
    file_reset(0x06000914u, 0xC305, 0, 8);
    add1("BOOT", 1, 0x06070000u, 0x1234, 0x00);
    wr16(0x06000914u, 0xD001);
    CHECK_INT(om_chk_plan_make(&f, &p), OM_CHS_ARMED);
    CHECK_INT(om_chk_arm(&p, &mem, 0x06004000u, 0x06004000u, 0x1000u, img, sizeof img, boot, sizeof boot, hdlr,
                         sizeof hdlr), 0);
    CHECK_INT(p.status, OM_CHS_NOTSUP);
    CHECK_INT(rd16(0x06070000u), 0);
    /* Kai's place inside the program just read: refused */
    memset(hw, 0, sizeof hw);
    file_reset(0x06000914u, 0xC305, 0x060FF000u, 125);
    add1("RUN", 1, 0x06070000u, 0x0001, 0x01);
    wr16(0x06000914u, 0x224B);
    CHECK_INT(om_chk_plan_make(&f, &p), OM_CHS_ARMED);
    CHECK_INT(om_chk_arm(&p, &mem, 0x06004000u, 0x06004000u, 0xFC000u, img, sizeof img, boot, sizeof boot, hdlr,
                         sizeof hdlr), 0);
    CHECK_INT(p.status, OM_CHS_NOTSUP);
    /* an HWRAM program: a 0x00 code in LWRAM (the launcher, until the tail clears it) is dropped, HWRAM's is written */
    memset(hw, 0, sizeof hw);
    memset(lw, 0, sizeof lw);
    file_reset(0x06000914u, 0xC305, 0, 8);
    add1("LW", 1, 0x00202000u, 0x5555, 0x00);
    add1("HW", 1, 0x06070000u, 0x6666, 0x00);
    wr16(0x06000914u, 0x224B);
    CHECK_INT(om_chk_plan_make(&f, &p), OM_CHS_ARMED);
    CHECK(om_chk_arm(&p, &mem, 0x06004000u, 0x06004000u, 0x1000u, img, sizeof img, boot, sizeof boot, hdlr,
                     sizeof hdlr) > 0);
    CHECK_INT(rd16(0x00202000u), 0);
    CHECK_INT(rd16(0x06070000u), 0x6666);
    /* an LWRAM program: an HWRAM 0x00 code inside its temporary copy is dropped */
    memset(hw, 0, sizeof hw);
    memset(lw, 0, sizeof lw);
    file_reset(0x06000914u, 0xC305, 0, 8);
    add1("COPY", 1, 0x06004800u, 0x7777, 0x00);
    wr16(0x06000914u, 0x224B);
    CHECK_INT(om_chk_plan_make(&f, &p), OM_CHS_ARMED);
    CHECK(om_chk_arm(&p, &mem, 0x00200000u, 0x06004000u, 0x10000u, img, sizeof img, boot, sizeof boot, hdlr,
                     sizeof hdlr) > 0);
    CHECK_INT(rd16(0x06004800u), 0);
}

/* the cap: 30 codes, or Kai's own cache size at Kai's own place; a cheat that does not fit is left out whole */
static void cap(void)
{
    om_chk_plan p;
    uint32_t a[4] = { 0x06070000u, 0x06070002u, 0x06070004u, 0x06070006u };
    uint16_t v[4] = { 1, 2, 3, 4 };
    uint8_t c[4] = { 1, 1, 1, 1 };
    int i;
    file_reset(0x06000914u, 0xC305, 0x06002800u, 1);      /* Kai cache=1 at 0x06002800: moved to ours, 30 */
    CHECK_INT(om_chk_cap(&f), 30);
    file_reset(0x06000914u, 0xC305, 0x060FF000u, 1);      /* Kai cache=1 at Kai's own place: 4 */
    CHECK_INT(om_chk_cap(&f), 4);
    add_cheat("THREE", 1, 3, a, v, c);
    add_cheat("TWO", 1, 2, a, v, c);
    add_cheat("ONE", 1, 1, a + 3, v, c);
    CHECK_INT(om_chk_active(&f), 6);
    CHECK_INT(om_chk_plan_make(&f, &p), OM_CHS_ARMED);
    CHECK_INT(p.ncache, 3);                               /* THREE fits, TWO does not; Kai stops there */
    file_reset(0x06000914u, 0xC305, 0x060FF000u, 125);
    CHECK_INT(om_chk_cap(&f), 30);
    for (i = 0; i < 8; i++) add_cheat("FOUR", 1, 4, a, v, c);
    CHECK_INT(om_chk_active(&f), 32);
    CHECK_INT(om_chk_plan_make(&f, &p), OM_CHS_ARMED);
    CHECK_INT(p.ncache, 28);
    CHECK(p.len <= OM_CHK_MAX);
}

static void refusals(void)
{
    om_chk_plan p;
    file_reset(0x06000914u, 0xC305, 0x06002800u, 39);
    f.flags |= OM_CP_G_JHL;
    add1("X", 1, 0x06070000u, 1, 1);
    CHECK_INT(om_chk_plan_make(&f, &p), OM_CHS_JHL_ONLY);
    file_reset(0x06000914u, 0xC305, 0x06002800u, 39);
    CHECK_INT(om_chk_plan_make(&f, &p), OM_CHS_NONE);     /* no cheat on */
    f.flags = 0;
    CHECK_INT(om_chk_plan_make(&f, &p), OM_CHS_NOREC);    /* no master */
    file_reset(0x06000915u, 0xC305, 0x06002800u, 39);     /* odd master */
    add1("X", 1, 0x06070000u, 1, 1);
    CHECK_INT(om_chk_plan_make(&f, &p), OM_CHS_NOTSUP);
    file_reset(0x06002900u, 0xC305, 0x06002800u, 39);     /* a master inside the IGR stub */
    add1("X", 1, 0x06070000u, 1, 1);
    CHECK_INT(om_chk_plan_make(&f, &p), OM_CHS_NOTSUP);
    file_reset(0x060003C4u, 0xC305, 0x06002800u, 39);     /* inside SYS_EXECDMP's guard */
    add1("X", 1, 0x06070000u, 1, 1);
    CHECK_INT(om_chk_plan_make(&f, &p), OM_CHS_NOTSUP);
    file_reset(0x06000914u, 0xC305, 0x060FF004u + 2u, 39); /* an unusable location */
    add1("X", 1, 0x06070000u, 1, 1);
    CHECK_INT(om_chk_plan_make(&f, &p), OM_CHS_NOTSUP);
    file_reset(0x06000914u, 0xC305, 0x060FF000u, 125);    /* a code into the block itself */
    add1("SELF", 1, 0x060FF010u, 1, 1);
    add1("OK", 1, 0x06070000u, 1, 1);
    CHECK_INT(om_chk_plan_make(&f, &p), OM_CHS_ARMED);
    CHECK_INT(p.ncache, 1);
    CHECK_INT(p.cache[0].addr, 0x06070000u);
    file_reset(0x06000914u, 0xC305, 0x060FF000u, 125);    /* a refused code drops only its own cheat */
    add1("GUARD", 1, 0x060003C0u, 1, 1);
    CHECK_INT(om_chk_plan_make(&f, &p), OM_CHS_NONE);
}

/* no overlap with the in-game reset: every place the rule can return, with its largest block, stays clear of the
 * stub home, SYS_EXECDMP's guard and cell, the security-code cell, the vector table, the BIOS dispatcher and the IP's
 * live bytes; and no master the plan accepts is inside any of them */
static int hits(uint32_t a, uint32_t n)
{
    static const uint32_t own[][2] = {
        { 0x06002800u, 0x06002D48u },   /* IGR stub (igr.h) */
        { 0x060003C0u, 0x06000400u },   /* SYS_EXECDMP's guard (igrguard.c) */
        { 0x0600026Cu, 0x06000270u },   /* SYS_EXECDMP's cell */
        { 0x06002270u, 0x06002274u },   /* the security code's read cell (the hook) */
        { 0x06000000u, 0x06000400u },   /* VBR's vector table (vector 5 at +0x14) and the BIOS cells */
        { 0x06000900u, 0x06000B00u },   /* the BIOS dispatcher and its table */
        { 0x06002000u, 0x06002580u },   /* the IP's live code */
        { 0x06002D48u, 0x06004000u },   /* the IP's live cells and the rest of the IP */
        { 0x002FF000u, 0x00300000u },   /* the CWX tail */
    };
    uint32_t i;
    for (i = 0; i < sizeof own / sizeof own[0]; i++)
        if (a < own[i][1] && a + n > own[i][0])
            return 1;
    return 0;
}

static void no_overlap(void)
{
    uint32_t a, bad = 0, places = 0, masters = 0;
    om_chk_plan p;
    for (a = 0x06000000u; a < 0x06100000u; a += 2u) {
        uint32_t pl = om_chk_place(a);
        if (pl) {
            places++;
            if (hits(pl, OM_CHK_MAX)) bad++;
        }
    }
    CHECK_INT(bad, 0);
    CHECK(places > 200000u);                              /* the denominator: every even HWRAM location tried */
    bad = 0;
    for (a = 0x06000000u; a < 0x06006000u; a += 2u) {     /* the low 24 KB, where every VibeMenu cell lives */
        file_reset(a, 0xC305, 0x060FF000u, 125);
        add1("X", 1, 0x06070000u, 1, 1);
        if (om_chk_plan_make(&f, &p) == OM_CHS_ARMED) {
            masters++;
            if (hits(a, 2) && !(a >= 0x06000900u && a < 0x06000B00u))   /* the dispatcher is Kai's master home */
                bad++;
        }
    }
    CHECK_INT(bad, 0);
    CHECK(masters > 1000u);
    bad = 0;
    for (a = 0x06000000u; a < 0x06006000u; a += 1u) {     /* every code address the validator accepts: 0.2, a code may
                                                           * write the IP's own bytes past the stub (the game's, not
                                                           * ours: Panzer Dragoon Saga's bypass), nothing else listed */
        uint8_t c;
        for (c = 0; c < 0x10; c++)
            if (!om_chk_code_ok(a, c) && !(a >= 0x06002D48u && a < 0x06004000u) &&
                (hits(a, c == 3 ? 1 : 2) || (a >= 0x06000900u && a < 0x06000B00u)))
                bad++;
            else if (!om_chk_code_ok(a, c) && a + (c == 3 ? 1u : 2u) > 0x06002D48u && a < 0x06002D48u)
                bad++;                                    /* none reaches back into the stub */
    }
    CHECK_INT(bad, 0);
    CHECK_INT(om_chk_place(0x06002800u) + OM_CHK_MAX <= OM_RES_END, 1);   /* our block ends below the stub */
}

/* 0.2 (Task C): Kai's method under JHL. The hook runs after the BIOS warm re-init and before the game's first read, so
 * the master must be in the BIOS SCU dispatcher (RAM = ROM + 0x05FFFA00, the same bytes on every retail BIOS: its
 * displaced instruction is read from the ROM), the block always goes to our place (the 1st read may cover Kai's), and a
 * cheat with a 0x00 code (a one-shot write into the game, not in RAM yet) is left out whole. */
static uint16_t rom[0x80000 / 2];
static uint16_t rom16(uint32_t a) { return rom[(a & 0x7FFFFu) / 2u]; }
static void rom_dispatcher(void)
{
    static const uint16_t disp[] = { 0x2F16, 0xD118 };        /* ROM 0xEF4 (= RAM 0x060008F4): the signature */
    memset(rom, 0, sizeof rom);
    rom[0xEF4 / 2] = disp[0];
    rom[0xEF6 / 2] = disp[1];
    rom[0xF12 / 2] = 0x644F;                                  /* exts.w r4,r4 (0x06000912) */
    rom[0xF14 / 2] = 0x224B;                                  /* or r4,r2     (0x06000914, Kai's usual master) */
}
static void jhl_mode(void)
{
    om_chk_plan p;
    uint8_t img[OM_CHK_MAX], ref[OM_CHK_MAX];
    uint32_t n, m;
    /* armed: Kai's own location is ignored (the block is ours), 0x00 cheats are left out, the cap is ours */
    file_reset(0x06000914u, 0xC305, 0x060FF000u, 2);
    add1("BOOT", 1, 0x06070000u, 0x0009, 0x00);
    add1("RUN", 1, 0x06070010u, 0x0001, 0x01);
    CHECK_INT(om_chk_plan_jhl(&f, &p), OM_CHS_ARMED);
    CHECK_INT(p.place, OM_RES_BASE);
    CHECK_INT(p.nboot, 0);
    CHECK_INT(p.ncache, 1);
    CHECK_INT(p.cache[0].addr, 0x06070010u);
    CHECK_INT(p.nskip, 1);
    CHECK_INT(om_chk_plan_make(&f, &p), OM_CHS_ARMED);       /* CWX: the same record keeps Kai's place and its 0x00 */
    CHECK_INT(p.place, 0x060FF000u);
    CHECK_INT(p.nboot, 1);
    /* only 0x00 cheats on: none to run */
    file_reset(0x06000914u, 0xC305, 0x06002800u, 39);
    add1("BOOT", 1, 0x06070000u, 0x0009, 0x00);
    CHECK_INT(om_chk_plan_jhl(&f, &p), OM_CHS_NONE);
    /* 0.2 (the sweep, Mednafen 2026-11-30: Panzer Dragoon Saga rewrites VBR slot 5 after the arm and trapa #5 hung it;
     * trapa #7 survived): under JHL every record arms the BIOS dispatcher's 0x06000914 with trapa #7, whatever its
     * own master -- one in the game's code, one just past the dispatcher, Kai's 06000924:FFFF (whose word may not
     * run moved) -- and CWX keeps the record's own */
    file_reset(0x060B6C12u, 0xC305, 0x06002800u, 39);
    add1("RUN", 1, 0x06070010u, 0x0001, 0x01);
    CHECK_INT(om_chk_plan_jhl(&f, &p), OM_CHS_ARMED);
    CHECK_INT(p.master, OM_CHK_JHL_MASTER);
    CHECK_INT(p.opc, OM_CHK_JHL_OPC);
    CHECK_INT(p.vec, 7);
    CHECK_INT(om_chk_plan_make(&f, &p), OM_CHS_ARMED);
    CHECK_INT(p.master, 0x060B6C12u);
    CHECK_INT(p.opc, 0xC305);
    file_reset(0x06000950u, 0xC305, 0x06002800u, 39);         /* just past the dispatcher */
    add1("RUN", 1, 0x06070010u, 0x0001, 0x01);
    CHECK_INT(om_chk_plan_jhl(&f, &p), OM_CHS_ARMED);
    CHECK_INT(p.master, OM_CHK_JHL_MASTER);
    file_reset(0x06000924u, 0xFFFF, 0x06002800u, 39);         /* Street Fighter Alpha's record */
    add1("RUN", 1, 0x06070010u, 0x0001, 0x01);
    rom_dispatcher();
    CHECK_INT(om_chk_plan_jhl(&f, &p), OM_CHS_ARMED);
    CHECK_INT(p.master, OM_CHK_JHL_MASTER);
    CHECK_INT(p.vec, 7);
    CHECK(om_chk_arm_jhl(&p, rom16, img, sizeof img, boot, OM_CHK_BOOT, hdlr, OM_CHK_HDLR) > 0);
    CHECK_INT(p.status, OM_CHS_ARMED);
    CHECK_INT(p.saved, 0x224B);
    CHECK_INT(om_chk_plan_make(&f, &p), OM_CHS_ARMED);       /* CWX: Kai's own */
    CHECK_INT(p.master, 0x06000924u);
    CHECK_INT(p.opc, 0xC305);
    /* Kai's "JHL only" games are exactly the ones this mode serves */
    file_reset(0x06000914u, 0xC305, 0x06002800u, 39);
    f.flags |= OM_CP_G_JHL;
    add1("RUN", 1, 0x06070010u, 0x0001, 0x01);
    CHECK_INT(om_chk_plan_jhl(&f, &p), OM_CHS_ARMED);
    CHECK_INT(om_chk_plan_make(&f, &p), OM_CHS_JHL_ONLY);
    /* the cap: 30 codes, whole cheats */
    file_reset(0x06000914u, 0xC305, 0x060FF000u, 125);
    for (n = 0; n < 7; n++) {
        uint32_t a[5] = { 0x06070000u + 16u * n, 0x06070002u + 16u * n, 0x06070004u + 16u * n, 0x06070006u + 16u * n,
                          0x06070008u + 16u * n };
        uint16_t v[5] = { 1, 1, 1, 1, 1 };
        uint8_t c[5] = { 1, 1, 1, 1, 1 };
        add_cheat("FIVE", 1, 5, a, v, c);
    }
    CHECK_INT(om_chk_plan_jhl(&f, &p), OM_CHS_ARMED);
    CHECK_INT(p.ncache, 30);
    /* arming: the displaced instruction from the ROM; the block is the one the CWX path builds for the same plan */
    rom_dispatcher();
    file_reset(0x06000914u, 0xFFFF, 0x06002800u, 39);
    add1("RUN", 1, 0x06070010u, 0x0001, 0x01);
    CHECK_INT(om_chk_plan_jhl(&f, &p), OM_CHS_ARMED);
    CHECK_INT(p.opc, 0xC307);
    n = om_chk_arm_jhl(&p, rom16, img, sizeof img, boot, OM_CHK_BOOT, hdlr, OM_CHK_HDLR);
    CHECK_INT(p.status, OM_CHS_ARMED);
    CHECK_INT(p.saved, 0x224B);
    m = om_chk_build(ref, sizeof ref, &p, boot, OM_CHK_BOOT, hdlr, OM_CHK_HDLR);
    CHECK(n && n == m && !memcmp(img, ref, n));
    CHECK_INT(om_be16(img + OM_CHK_SLOT), 0x224B);
    CHECK_INT(om_be32(img + OM_CHK_P_CFG), OM_RES_BASE);
    /* a BIOS whose dispatcher is not where the retail ones have it (the dev j1003): refused, nothing built */
    rom[0xEF4 / 2] = 0x0009;
    CHECK_INT(om_chk_plan_jhl(&f, &p), OM_CHS_ARMED);
    CHECK_INT(om_chk_arm_jhl(&p, rom16, img, sizeof img, boot, OM_CHK_BOOT, hdlr, OM_CHK_HDLR), 0);
    CHECK_INT(p.status, OM_CHS_NOTSUP);
    /* an instruction that may not run moved (here a branch's delay slot): refused */
    rom_dispatcher();
    rom[0xF12 / 2] = 0xA000;                                  /* bra */
    CHECK_INT(om_chk_plan_jhl(&f, &p), OM_CHS_ARMED);
    CHECK_INT(om_chk_arm_jhl(&p, rom16, img, sizeof img, boot, OM_CHK_BOOT, hdlr, OM_CHK_HDLR), 0);
    CHECK_INT(p.status, OM_CHS_NOTSUP);
    /* the built block runs as Kai's handler reads it */
    rom_dispatcher();
    CHECK_INT(om_chk_plan_jhl(&f, &p), OM_CHS_ARMED);
    n = om_chk_arm_jhl(&p, rom16, img, sizeof img, boot, OM_CHK_BOOT, hdlr, OM_CHK_HDLR);
    memcpy(at(p.place), img, n);
    wr16(0x06070010u, 0);
    kai_handler(p.place);
    CHECK_INT(rd16(0x06070010u), 1);
    CHECK(p.place + n <= OM_RES_END);                         /* below the in-game-reset stub */
}

/* version 3: a variant cheat arms every ticked variant's codes, only those, each through the same checks and the cap
 * (make_fixtures.py's GS-9010: PLAYER 1 IS with KEN ticked, INFINITE HP with its 2nd and 4th, MY CODE) */
static int plan_has(const om_chk_plan *p, uint32_t a, uint16_t v)
{
    uint32_t i;
    for (i = 0; i < p->ncache; i++) if (p->cache[i].addr == a && p->cache[i].value == v) return 1;
    for (i = 0; i < p->nboot; i++) if (p->boot[i].addr == a && p->boot[i].value == v) return 1;
    return 0;
}
static void variants(void)
{
    static om_ch_file vf;
    static om_chk_plan p;
    uint32_t n, off, len, v;
    uint8_t *d = th_load(FIX("tiny.cheats.var.pak"), &n);
    om_cp_hdr h;
    const uint8_t *row;
    CHECK_INT(om_cp_header(d, &h), OM_OK);
    CHECK((row = om_cp_scan(d + 64, h.count, "GS-9010")) != 0);
    if (!row) return;
    CHECK_INT(om_cp_row(&h, row, &off, &len), OM_OK);
    CHECK_INT(om_cp_decode(d + off, len, &vf), OM_OK);
    CHECK_INT(om_chk_active(&vf), 6);                               /* KEN 1 + HP 2 x 2 + MY CODE 1 */
    CHECK_INT(om_chk_plan_make(&vf, &p), OM_CHS_ARMED);
    CHECK_INT(p.ncache, 6);
    CHECK(plan_has(&p, 0x0604F626u, 0x0100));
    CHECK(!plan_has(&p, 0x0604F626u, 0x0B00) && !plan_has(&p, 0x0604F626u, 0x0000));   /* the template: not armed */
    CHECK(plan_has(&p, 0x0601110Cu + 0x54u, 0x03E6) && plan_has(&p, 0x0601110Eu + 0x54u, 0x03E7));
    CHECK(plan_has(&p, 0x0601110Cu + 0xFCu, 0x03E4));
    CHECK(!plan_has(&p, 0x0601110Cu, 0x03E7));
    CHECK_INT(om_ch_tick(&vf, 1, 2, 1), OM_OK);                     /* SAGAT too: two values for one place, both */
    CHECK_INT(om_chk_plan_jhl(&vf, &p), OM_CHS_ARMED);
    CHECK(plan_has(&p, 0x0604F626u, 0x0B00) && plan_has(&p, 0x0604F626u, 0x0100));
    CHECK_INT(om_chk_active(&vf), 7);
    /* the cap: 30 codes. T-0300G's CHARACTER A has 150 one-code variants: tick all, 30 are armed, then the rest
     * left out whole as Kai does (the editors refuse the 31st: test_chedit) */
    CHECK((row = om_cp_scan(d + 64, h.count, "T-0300G")) != 0);
    if (!row) return;
    CHECK_INT(om_cp_row(&h, row, &off, &len), OM_OK);
    CHECK_INT(om_cp_decode(d + off, len, &vf), OM_OK);
    om_chk_default_master(&vf);                                     /* no master: the default, as lcheat.c gives */
    for (v = 0; v < 150; v++) om_ch_tick(&vf, 0, v, 1);
    CHECK_INT(om_chk_active(&vf), 150);
    CHECK_INT(om_chk_plan_make(&vf, &p), OM_CHS_ARMED);
    CHECK_INT(p.ncache, OM_CH_MAX_ACTIVE);
    CHECK(plan_has(&p, 0x06020000u, 0) && plan_has(&p, 0x06020000u, 29) && !plan_has(&p, 0x06020000u, 30));
    /* a ticked variant whose code is refused (the BIOS area) drops that variant alone */
    CHECK_INT(om_cp_decode(d + off, len, &vf), OM_OK);
    om_chk_default_master(&vf);
    om_ch_tick(&vf, 0, 0, 0);
    om_ch_tick(&vf, 0, 149, 0);
    vf.code[vf.cheat[0].first].addr = 0x06000100u;                  /* the template's high half is every variant's */
    om_ch_tick(&vf, 0, 3, 1);
    CHECK_INT(om_chk_plan_make(&vf, &p), OM_CHS_NONE);
    free(d);
}

/* amounts: the launch writes each ticked variant's chosen value at its own address, through the same checks */
static void amounts(void)
{
    static om_ch_file af;
    static om_chk_plan p;
    uint32_t n, off, len;
    uint8_t *d = th_load(FIX("tiny.cheats.var.pak"), &n);
    om_cp_hdr h;
    const uint8_t *row;
    CHECK_INT(om_cp_header(d, &h), OM_OK);
    CHECK((row = om_cp_scan(d + 64, h.count, "T-0050G")) != 0);
    if (!row) return;
    CHECK_INT(om_cp_row(&h, row, &off, &len), OM_OK);
    CHECK_INT(om_cp_decode(d + off, len, &af), OM_OK);
    CHECK_INT(om_chk_plan_make(&af, &p), OM_CHS_ARMED);
    CHECK_INT(p.ncache, 3);
    CHECK(plan_has(&p, 0x0604A671u, 0x32));                        /* the source's 50 */
    CHECK(plan_has(&p, 0x0604A674u, 99));                          /* x 99 */
    CHECK(plan_has(&p, 0x06050000u, 10));                          /* MONEY x 10 */
    CHECK(!plan_has(&p, 0x0604A674u, 0x32));
    CHECK_INT(om_ch_amount_step(&af, 0, 4, 1), OM_OK);            /* 99 -> 1 */
    CHECK_INT(om_chk_plan_jhl(&af, &p), OM_CHS_ARMED);
    CHECK(plan_has(&p, 0x0604A674u, 1));
    CHECK_INT(om_chk_active(&af), 3);                              /* an amount is the same one code */
    free(d);
}

/* 0.2, the JHL guard: om_chk_guard's bytes are tools/omsat/sh2kai.py's (test_sh2kai.py runs those: intact, damaged,
 * one long changed), and om_chk_arm_jhl stages it right after the block with the block's sum */
static void jhl_guard(void)
{
    static const char want[] = "2f062f162f262f36d10de334e000621643108ffc302cd10b30108b0563f662f661f6d007402b60f6d107920721"
                               "211f1463f662f661f660f6002b0009224b0000060025801234567806000914";
    static uint8_t img[OM_CHK_STAGE];
    uint8_t g[OM_CHK_GUARD];
    char hex[2 * OM_CHK_GUARD + 1];
    uint32_t i, n, sum = 0;
    static om_ch_file jf;
    static om_chk_plan p;
    om_chk_guard(g, 0x06002580u, 0x12345678u, 0x06000914u, 0x224B, 52);
    for (i = 0; i < OM_CHK_GUARD; i++) sprintf(hex + 2 * i, "%02x", g[i]);
    CHECK_STR(hex, want);
    rom_dispatcher();
    file_reset(0x06000914u, 0xC305, 0x06002800u, 39);
    add1("ONE", 1, 0x06070000u, 0x0063, 0x01);
    jf = f;
    CHECK_INT(om_chk_plan_jhl(&jf, &p), OM_CHS_ARMED);
    n = om_chk_arm_jhl(&p, rom16, img, sizeof img, boot, OM_CHK_BOOT, hdlr, OM_CHK_HDLR);
    CHECK(n > 0 && n + OM_CHK_GUARD <= sizeof img);
    for (i = 0; i < n; i += 4) sum += om_be32(img + i);
    CHECK_INT(om_be32(img + n + 0x40), p.place);                     /* the guard's place, sum, master, saved */
    CHECK_INT(om_be32(img + n + 0x44), sum);
    CHECK_INT(om_be32(img + n + 0x48), p.master);
    CHECK_INT(om_be16(img + n + 0x3C), p.saved);
    CHECK_INT(om_be16(img + n + 0x0A), 0xE300u | (n / 4u));
    CHECK_INT(om_chk_arm_jhl(&p, rom16, img, n + OM_CHK_GUARD - 4u, boot, OM_CHK_BOOT, hdlr, OM_CHK_HDLR), 0);
}

/* 0.2, the JHL place: the record's location when the sweep verified it under JHL (OM_CP_G_LOCJHL) and it clears what
 * the boot and the in-game reset own and the codes it arms; else OM_RES_BASE (the guard makes a clobber inert) */
static void jhl_place(void)
{
    static om_chk_plan p;
    file_reset(0x06000914u, 0xC305, 0x06000B00u, 16);                /* Burning Rangers' Kai location */
    add1("ONE", 1, 0x06070000u, 0x0063, 0x01);
    CHECK_INT(om_chk_jhl_place(&f), OM_RES_BASE);                    /* not verified under JHL: ours */
    f.flags |= OM_CP_G_LOCJHL;
    CHECK_INT(om_chk_jhl_place(&f), 0x06000B00u);
    CHECK_INT(om_chk_plan_jhl(&f, &p), OM_CHS_ARMED);
    CHECK_INT(p.place, 0x06000B00u);
    f.location = 0x060FF000u;
    CHECK_INT(om_chk_jhl_place(&f), 0x060FF000u);
    f.location = 0x06000300u;                                        /* the vectors and both guards: refused */
    CHECK_INT(om_chk_jhl_place(&f), OM_RES_BASE);
    f.location = 0x06002900u;                                        /* the IGR stub */
    CHECK_INT(om_chk_jhl_place(&f), OM_RES_BASE);
    f.location = 0x06009C00u;                                        /* the hook's staging (its copy's source) */
    CHECK_INT(om_chk_jhl_place(&f), OM_RES_BASE);
    f.location = 0x06000880u;                                        /* the block would cover the master word */
    CHECK_INT(om_chk_jhl_place(&f), OM_RES_BASE);
    f.location = 0x0606FF00u;                                        /* the block would cover the code at 06070000 */
    CHECK_INT(om_chk_jhl_place(&f), OM_RES_BASE);
    f.location = 0x060FFF00u;                                        /* past HWRAM's end */
    CHECK_INT(om_chk_jhl_place(&f), OM_RES_BASE);
    f.location = 0x06030002u;                                        /* unaligned */
    CHECK_INT(om_chk_jhl_place(&f), OM_RES_BASE);
    f.location = 0x00240000u;                                        /* LWRAM: om_chk_place's rule, never */
    CHECK_INT(om_chk_jhl_place(&f), OM_RES_BASE);
    f.location = 0;                                                  /* none */
    CHECK_INT(om_chk_jhl_place(&f), OM_RES_BASE);
}

/* 0.2, the sweep's stamps (tools/data/cheats/jhl_places.json, built into the repo's CHEATS.PAK by omsat.cheatpak): every
 * record marked OM_CP_G_LOCJHL gets its own location from om_chk_jhl_place -- with no cheat on and with every cheat on
 * (each code clear of the block, as the Python stamp refuses otherwise) -- and runs under JHL (om_cp_jhl_ok); the
 * launcher reads the same place the sweep measured */
/* 0.2: the menu's JHL promise (om_cp_jhl_ok, the launch panel's "Needs CWX loader") is what the launcher arms: every
 * record of the repo's CHEATS.PAK, every cheat on, through om_chk_plan_jhl and the arm on a retail dispatcher */
static void repo_jhl_agree(void)
{
    static om_ch_file g;
    static om_chk_plan p;
    uint32_t n, k, off, len, i, armed = 0, ok = 0, agree = 0, refused = 0;
    uint8_t img[OM_CHK_STAGE];
    uint8_t *d = th_load("../../tools/data/cheats/CHEATS.PAK", &n);
    om_cp_hdr h;
    rom_dispatcher();
    CHECK_INT(om_cp_header(d, &h), OM_OK);
    for (k = 0; k < h.count; k++) {
        int arms;
        if (om_cp_row(&h, d + 64 + k * OM_CP_ROW, &off, &len) || om_cp_decode(d + off, len, &g))
            continue;
        om_chk_default_master(&g);
        for (i = 0; i < g.ncheats; i++)
            if (!(g.cheat[i].flags & OM_CH_HEADER)) g.cheat[i].flags |= OM_CH_ON;
        arms = om_chk_plan_jhl(&g, &p) == OM_CHS_ARMED &&
               om_chk_arm_jhl(&p, rom16, img, sizeof img, boot, OM_CHK_BOOT, hdlr, OM_CHK_HDLR) > 0;
        armed += (uint32_t)arms;
        refused += (uint32_t)(p.status == OM_CHS_NEED_CWX || p.status == OM_CHS_NOTSUP);
        ok += (uint32_t)(om_cp_jhl_ok(d + off) != 0);
        agree += (uint32_t)((arms || p.status == OM_CHS_NONE) == (om_cp_jhl_ok(d + off) != 0));
    }
    printf("repo CHEATS.PAK: %u records, %u armed under JHL with every cheat on, %u refused, %u promised" "\n",
           h.count, armed, refused, ok);
    CHECK_INT(refused, 0);
    CHECK_INT(agree, h.count);
    free(d);
}

static void repo_stamps(void)
{
    static om_ch_file g;
    uint32_t n, k, off, len, stamped = 0, i;
    uint8_t *d = th_load("../../tools/data/cheats/CHEATS.PAK", &n);
    om_cp_hdr h;
    CHECK_INT(om_cp_header(d, &h), OM_OK);
    for (k = 0; k < h.count; k++) {
        if (om_cp_row(&h, d + 64 + k * OM_CP_ROW, &off, &len) || om_cp_decode(d + off, len, &g))
            continue;
        if (!(g.flags & OM_CP_G_LOCJHL))
            continue;
        stamped++;
        CHECK(om_cp_jhl_ok(d + off));
        CHECK(g.flags & OM_CP_G_MASTER);
        CHECK(g.location != OM_RES_BASE);
        CHECK_INT(om_chk_jhl_place(&g), g.location);
        for (i = 0; i < g.ncheats; i++) {
            g.cheat[i].flags |= OM_CH_ON;
            if (g.cheat[i].nvar) {
                uint32_t v;
                for (v = 0; v < g.cheat[i].nvar; v++) om_ch_tick(&g, i, v, 1);
            }
        }
        CHECK_INT(om_chk_jhl_place(&g), g.location);
    }
    printf("repo CHEATS.PAK: %u records with a JHL place\n", stamped);
    CHECK(stamped > 0);
    free(d);
}

int main(void)
{
    uint32_t i;
    for (i = 0; i < sizeof boot; i++) boot[i] = (uint8_t)(0xB0 + i);
    for (i = 0; i < sizeof hdlr; i++) hdlr[i] = (uint8_t)(0x40 + i);
    place_rule();
    master_opc();
    validation();
    required();
    layout();
    arm_ga();
    arm_refusals();
    enable_code();
    lwram_program();
    cap();
    refusals();
    no_overlap();
    jhl_mode();
    variants();
    amounts();
    jhl_guard();
    jhl_place();
    repo_stamps();
    repo_jhl_agree();
    printf("test_chkai: %d passed, %d failed\n", th_pass, th_fail);
    return th_fail || !th_pass;
}
