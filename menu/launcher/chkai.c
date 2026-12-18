/* menu/launcher/chkai.c -- see chkai.h. BSD-3-Clause. */
#include <string.h>
#include "chkai.h"
#include "om_fmt.h"
#include "igr.h"                                    /* OM_IGR_STAGE: the JHL place keeps clear of it */

#define HW_LO   0x06000000u
#define HW_HI   0x06100000u
#define LW_LO   0x00200000u
#define LW_HI   0x00300000u
#define STUB    0x06002800u            /* igr.h OM_IGR_STUB .. OM_IGR_STUB_END */
#define STUB_E  0x06002D48u
#define LOW_E   0x06004000u            /* BIOS work area, vectors, the IGR guard, the dispatcher, stacks, the IP: no
                                        * block or master goes here (a code may go past STUB_E: the IP's own code) */
#define PLACE_LO 0x06000B00u           /* Kai's lowest location: just past the BIOS dispatcher table (0x06000900+4v) */
#define STACKS_LO 0x06000D00u          /* the BIOS's slave and master stacks, up to the IP: the CWX tail and the security
                                        * code run on them, so no block goes there */

static int in(uint32_t a, uint32_t lo, uint32_t hi) { return a >= lo && a < hi; }
static int over(uint32_t a, uint32_t n, uint32_t lo, uint32_t hi) { return a < hi && a + n > lo; }

int om_chk_code_ok(uint32_t addr, uint8_t cmd)
{
    if (cmd != 0x00 && cmd != 0x01 && cmd != 0x03 && cmd != 0x0D)
        return OM_CHV_CMD;
    if (!in(addr, HW_LO, HW_HI) && !in(addr, LW_LO, LW_HI))
        return OM_CHV_RANGE;
    if (cmd != 0x03 && (addr & 1u))
        return OM_CHV_ODD;
    if (in(addr, OM_RES_BASE, STUB_E))
        return OM_CHV_BLOB;
    if (in(addr, HW_LO, STUB_E))                    /* 0.2: was LOW_E; past the stub it is the game's IP */
        return OM_CHV_GUARD;
    return OM_CHV_OK;
}

const char *om_chk_why(int v)
{
    switch (v) {
    case OM_CHV_OK:    return "OK";
    case OM_CHV_CMD:   return "TYPE MUST BE 00, 01, 03 OR 0D";
    case OM_CHV_RANGE: return "NOT GAME RAM (06xxxxxx OR 002xxxxx)";
    case OM_CHV_ODD:   return "16-BIT CODE NEEDS AN EVEN ADDRESS";
    case OM_CHV_GUARD: return "06000000-06002D47 IS BIOS/BOOT AREA";
    case OM_CHV_BLOB:  return "IN GAME RESET/CHEAT AREA, NOT GAME";
    default:           return "BAD CODE";
    }
}

uint32_t om_chk_place(uint32_t location)
{
    uint32_t a = location;
    if (!a || in(a, STUB, STUB_E))
        return OM_RES_BASE;
    /* Kai's ct_config_t starts with its bootstrap, whose two mov.l @(disp,pc) literals sit at +40/+44: the block needs
     * long-word alignment only (the brief asked for 16; 4 keeps Kai's 0x0602B308, Virtual Hydlide JP) */
    if ((a & 3u) || a < PLACE_LO || a + OM_CHK_MAX > HW_HI || over(a, OM_CHK_MAX, STACKS_LO, 0x06002000u))
        return 0;
    if (a != OM_RES_BASE && over(a, OM_CHK_MAX, 0x06002000u, LOW_E))   /* the IP and the stub: only our block */
        return 0;
    return a;
}

uint16_t om_chk_master_opc(uint16_t value)
{
    return (value & 0xFFF0u) == 0xC300u ? value : (uint16_t)0xC305u;   /* trapa #0..15: the vector is value & 0xF */
}

uint32_t om_chk_jhl_place(const om_ch_file *f)
{
    uint32_t a, i, j, v;
    if (!(f->flags & OM_CP_G_LOCJHL) || (a = om_chk_place(f->location)) == 0 || a == OM_RES_BASE)
        return OM_RES_BASE;
    if (over(a, OM_CHK_MAX, 0x06000000u, 0x06000400u) || over(a, OM_CHK_MAX, OM_IGR_STAGE, OM_IGR_STAGE_END)
        || over(a, OM_CHK_MAX, OM_CHK_JHL_MASTER, OM_CHK_JHL_MASTER + 2u))
        return OM_RES_BASE;                          /* the vectors and both guards, the hook's staging, the master */
    for (i = 0; i < f->ncheats; i++) {               /* a code the launch arms may not write into the block */
        const om_ch_cheat *c = &f->cheat[i];
        if (!(c->flags & (OM_CH_ON | OM_CH_REQ)))
            continue;
        for (v = 0; v < (c->nvar ? c->nvar : 1u); v++) {
            if (c->nvar && !om_ch_ticked(f, i, v))
                continue;
            for (j = 0; j < c->count; j++)
                if (over(om_ch_code_of(f, i, v, j).addr, 2u, a, a + OM_CHK_MAX))
                    return OM_RES_BASE;
        }
    }
    return a;
}

uint32_t om_chk_cap(const om_ch_file *f)
{
    uint32_t place = om_chk_place(f->location), kai = 4u * f->cache4;
    if (place == OM_RES_BASE || kai >= OM_CH_MAX_ACTIVE)
        return OM_CH_MAX_ACTIVE;
    return kai;
}

/* is cheat c armed: a required one when any other is (any), else its own on flag */
static int armed(const om_ch_cheat *c, int any)
{
    return (c->flags & OM_CH_REQ) ? any : (c->flags & OM_CH_ON) != 0;
}

static int any_on(const om_ch_file *f)
{
    uint32_t i;
    for (i = 0; i < f->ncheats; i++)
        if (armed(&f->cheat[i], 0) && f->cheat[i].count)
            return 1;
    return 0;
}

uint32_t om_chk_active(const om_ch_file *f)
{
    uint32_t i, n = 0;
    int any = any_on(f);
    for (i = 0; i < f->ncheats; i++)                  /* a variant cheat: each ticked variant's codes */
        if (armed(&f->cheat[i], any))
            n += f->cheat[i].count * (f->cheat[i].nvar ? om_ch_nticked(f, i) : 1u);
    return n;
}

void om_chk_default_master(om_ch_file *f)
{
    if (f->flags & OM_CP_G_MASTER)
        return;
    f->master_addr = OM_CHK_DEF_MASTER;
    f->master_value = OM_CHK_DEF_OPC;
    f->location = 0;
    f->cache4 = 8;
    f->flags |= OM_CP_G_MASTER | OM_CP_G_CWX;
}

static int master_ok(uint32_t a, uint32_t place)
{
    if ((a & 1u) || (!in(a, HW_LO, HW_HI) && !in(a, LW_LO, LW_HI)))
        return 0;
    if (in(a, HW_LO, 0x06000400u) || in(a, 0x06002000u, LOW_E))      /* vectors, cells, the IGR guard, IP, stub */
        return 0;
    return !in(a, place, place + OM_CHK_MAX);
}

static int plan(const om_ch_file *f, om_chk_plan *p, int jhl)
{
    uint32_t i, j, v, cap = jhl ? OM_CH_MAX_ACTIVE : om_chk_cap(f), used = 0, pass;
    uint32_t master = jhl ? OM_CHK_JHL_MASTER : f->master_addr;
    int full = 0, any = any_on(f);
    memset(p, 0, sizeof *p);
    if (!(f->flags & OM_CP_G_MASTER))
        return p->status = OM_CHS_NOREC;
    if (!jhl && (f->flags & OM_CP_G_JHL))
        return p->status = OM_CHS_JHL_ONLY;
    if (!(p->place = jhl ? om_chk_jhl_place(f) : om_chk_place(f->location)) || !master_ok(master, p->place))
        return p->status = OM_CHS_NOTSUP;
    p->master = master;
    p->opc = jhl ? (uint16_t)OM_CHK_JHL_OPC : om_chk_master_opc(f->master_value);
    p->vec = (uint8_t)(p->opc & 0xFu);
    /* each enabled cheat -- a variant cheat's every ticked variant, in order, each as a cheat of its own: its codes
     * the variant's (om_ch_code_of), through the same checks and the same cap */
    for (pass = 0; pass < 2; pass++)                   /* the required cheats first: the cap never drops them */
    for (i = 0; i < f->ncheats && !full; i++) {
        const om_ch_cheat *c = &f->cheat[i];
        if (!(c->flags & OM_CH_REQ) != (pass == 1) || !armed(c, any) || !c->count)
            continue;
        for (v = 0; v < (c->nvar ? c->nvar : 1u); v++) {
            int ok = 1;
            if (c->nvar && !om_ch_ticked(f, i, v))
                continue;
            if (jhl) {
                for (j = 0; j < c->count && om_ch_code_of(f, i, v, j).cmd != 0x00; j++)
                    ;
                if (j < c->count) {
                    p->nskip++;                        /* a one-shot write into a game not in RAM yet */
                    continue;
                }
            }
            if (used + c->count > cap) {
                full = 1;                              /* Kai: the cache is full, no later cheat goes in */
                break;
            }
            for (j = 0; j < c->count; j++) {
                om_ch_code k = om_ch_code_of(f, i, v, j);
                if (om_chk_code_ok(k.addr, k.cmd) || in(k.addr, p->place, p->place + OM_CHK_MAX))
                    ok = 0;
            }
            if (!ok)
                continue;                              /* a refused code drops its whole cheat */
            for (j = 0; j < c->count; j++) {
                om_ch_code k = om_ch_code_of(f, i, v, j);
                if (k.cmd == 0x00)
                    p->boot[p->nboot++] = k;
                else if (k.cmd == 0x0D) {
                    p->en_addr = k.addr;               /* only the last enable code counts (cheat.c:2691-2702) */
                    p->en_val = k.value;
                } else
                    p->cache[p->ncache++] = k;
            }
            used += c->count;
        }
    }
    if (!p->ncache && !p->nboot)
        return p->status = OM_CHS_NONE;
    p->len = OM_CHK_CFG + 8u * p->ncache + OM_CHK_HDLR;
    return p->status = OM_CHS_ARMED;
}

int om_chk_plan_make(const om_ch_file *f, om_chk_plan *p) { return plan(f, p, 0); }
int om_chk_plan_jhl(const om_ch_file *f, om_chk_plan *p) { return plan(f, p, 1); }

int om_chk_jhl_check(om_chk_plan *p, uint16_t (*rom16)(uint32_t))
{
    uint32_t rm = p->master - OM_CHK_ROM_OFF;
    if (p->status != OM_CHS_ARMED)
        return p->status;
    if (!in(p->master, OM_CHK_DISP_LO, OM_CHK_DISP_HI) || rom16(OM_CHK_DISP_LO - OM_CHK_ROM_OFF) != 0x2F16u ||
        rom16(OM_CHK_DISP_LO - OM_CHK_ROM_OFF + 2u) != 0xD118u)
        return p->status = OM_CHS_NOTSUP;              /* not the retail BIOS's dispatcher (research F1) */
    p->saved = rom16(rm);
    if (!om_chk_op_safe(p->saved, rom16(rm - 2u)))
        return p->status = OM_CHS_NOTSUP;
    return p->status;
}

static const uint16_t k_guard[30] = {
    0x2F06, 0x2F16, 0x2F26, 0x2F36,              /* push r0-r3 */
    0xD10D, 0xE300, 0xE000,                      /* r1 = place; r3 = longs (below); r0 = 0 */
    0x6216, 0x4310, 0x8FFC, 0x302C,              /* 1: r2 = @r1+; dt r3; bf.s 1b; r0 += r2 */
    0xD10B, 0x3010, 0x8B05,                      /* r1 = sum; cmp/eq r1,r0; bf bad */
    0x63F6, 0x62F6, 0x61F6,                      /* pop r3-r1 */
    0xD007, 0x402B, 0x60F6,                      /* r0 = place; jmp @r0; pop r0 (the target is read at the jmp) */
    0xD107, 0x9207, 0x2121, 0x1F14,              /* bad: r1 = master; r2 = saved; @r1 = r2; the return PC = master */
    0x63F6, 0x62F6, 0x61F6, 0x60F6,              /* pop r3-r0 */
    0x002B, 0x0009 };                            /* rte */

void om_chk_guard(uint8_t out[OM_CHK_GUARD], uint32_t place, uint32_t sum, uint32_t master, uint16_t saved, uint32_t longs)
{
    uint32_t i;
    for (i = 0; i < 30u; i++)
        om_put16(out + 2u * i, k_guard[i]);
    om_put16(out + 0x0A, (uint16_t)(0xE300u | (longs & 0x7Fu)));
    om_put16(out + 0x3C, saved);
    om_put16(out + 0x3E, 0);
    om_put32(out + 0x40, place);
    om_put32(out + 0x44, sum);
    om_put32(out + 0x48, master);
}

uint32_t om_chk_arm_jhl(om_chk_plan *p, uint16_t (*rom16)(uint32_t), uint8_t *img, uint32_t cap, const uint8_t *boot,
                        uint32_t boot_len, const uint8_t *hdlr, uint32_t hdlr_len)
{
    uint32_t n, i, sum = 0;
    if (om_chk_jhl_check(p, rom16) != OM_CHS_ARMED)
        return 0;
    if (cap < OM_CHK_GUARD || !(n = om_chk_build(img, cap - OM_CHK_GUARD, p, boot, boot_len, hdlr, hdlr_len))) {
        p->status = OM_CHS_ERR;
        return 0;
    }
    for (i = 0; i < n; i += 4u)                    /* the block's sum, as the guard checks it (a multiple of 4 B) */
        sum += om_be32(img + i);
    om_chk_guard(img + n, p->place, sum, p->master, p->saved, n / 4u);   /* staged right after the block */
    return n;
}

uint32_t om_chk_build(uint8_t *img, uint32_t cap, const om_chk_plan *p, const uint8_t *boot, uint32_t boot_len,
                      const uint8_t *hdlr, uint32_t hdlr_len)
{
    uint32_t i, len = OM_CHK_CFG + 8u * p->ncache + OM_CHK_HDLR, h = OM_CHK_CFG + 8u * p->ncache;
    if (len > cap || boot_len != OM_CHK_BOOT || hdlr_len > OM_CHK_HDLR || p->ncache > OM_CH_MAX_ACTIVE)
        return 0;
    memset(img, 0, len);
    memcpy(img, boot, boot_len);
    om_put16(img + OM_CHK_SLOT, p->saved);
    om_put32(img + OM_CHK_P_HDLR, p->place + h);
    om_put32(img + OM_CHK_P_CFG, p->place);
    om_put32(img + OM_CHK_EN_ADDR, p->en_addr);
    om_put16(img + OM_CHK_EN_VAL, p->en_val);
    om_put16(img + OM_CHK_COUNT, p->ncache);
    for (i = 0; i < p->ncache; i++) {
        om_put32(img + OM_CHK_CFG + 8u * i, p->cache[i].addr);
        om_put16(img + OM_CHK_CFG + 8u * i + 4u, p->cache[i].value);
        img[OM_CHK_CFG + 8u * i + 6u] = p->cache[i].cmd;
    }
    memcpy(img + h, hdlr, hdlr_len);
    return len;
}

uint32_t om_chk_xlat(uint32_t a, uint32_t exec, uint32_t data, uint32_t size)
{
    if (exec != data && size && a >= exec && a - exec < size)
        return data + (a - exec);
    return a;
}

/* The master's instruction runs out of place, in Kai's bootstrap: after the handler (T clobbered), with r15 on the
 * trapa's frame, at another PC, and an rte puts the game's SR (its T) back. So it must not read or set T or SR, use
 * r15 or the PC, branch, or sit in a branch's delay slot (prev: the instruction before it). SH-2 opcode map,
 * SH7604 programming manual. 1 = safe. */
int om_chk_op_safe(uint16_t op, uint16_t prev)
{
    uint32_t hi = op >> 12, n = (op >> 8) & 15u, m = (op >> 4) & 15u, lo = op & 15u, lb = op & 0xFFu;
    uint32_t ph = prev >> 12, pl = prev & 0xFFu;
    if (ph == 0xA || ph == 0xB || (ph == 4 && (pl == 0x0B || pl == 0x2B)) || prev == 0x000B || prev == 0x002B ||
        (ph == 0 && (pl & 0xDFu) == 0x03u) || (prev >> 8) == 0x8D || (prev >> 8) == 0x8F)
        return 0;                                          /* a delayed branch: op is its slot */
    switch (hi) {
    case 0x0:
        if (n == 15 || m == 15 || lo == 3 || lb == 0x0B || lb == 0x2B || lb == 0x1B || lb == 0x08 || lb == 0x18 ||
            lb == 0x19 || lb == 0x29 || lb == 0x02)
            return 0;
        return 1;
    case 0x1: case 0x5:
        return n != 15 && m != 15;
    case 0x2:
        return n != 15 && m != 15 && lo != 7 && lo != 8 && lo != 0xC;
    case 0x3:
        return n != 15 && m != 15 && (lo == 5 || lo == 8 || lo == 0xC || lo == 0xD);
    case 0x4:
        if (lo == 0xF) return n != 15 && m != 15;          /* mac.w */
        if (n == 15) return 0;
        switch (lb) {
        case 0x00: case 0x01: case 0x04: case 0x05: case 0x10: case 0x11: case 0x15: case 0x1B: case 0x20: case 0x21:
        case 0x24: case 0x25: case 0x0B: case 0x2B: case 0x0E: case 0x07: case 0x03:
            return 0;
        default:
            return 1;
        }
    case 0x6:
        return n != 15 && m != 15 && lo != 0xA;
    case 0x7: case 0xE:
        return n != 15;
    case 0x8:
        if (n == 0 || n == 1) return m != 15;              /* mov.b/w R0,@(disp,Rn) */
        if (n == 4 || n == 5) return m != 15;              /* mov.b/w @(disp,Rm),R0 */
        return 0;                                          /* cmp/eq #imm (T), the conditional branches */
    case 0xC:
        return n != 3 && n != 7 && n != 8 && n != 0xC;     /* not trapa, mova, tst #imm, tst.b */
    default:
        return 0;                                          /* 9, D: PC-relative; A, B: branches; F: none on the SH-2 */
    }
}

uint32_t om_chk_arm(om_chk_plan *p, const om_chk_mem *m, uint32_t exec, uint32_t data, uint32_t size, uint8_t *img,
                    uint32_t cap, const uint8_t *boot, uint32_t boot_len, const uint8_t *hdlr, uint32_t hdlr_len)
{
    uint32_t i, n;
    uint32_t ma = om_chk_xlat(p->master, exec, data, size);
    if (p->status != OM_CHS_ARMED)
        return 0;
    p->saved = m->rd16(ma);
    if (!om_chk_op_safe(p->saved, m->rd16(ma - 2u)) ||                      /* the master's instruction runs moved */
        over(p->place, p->len, exec, exec + size) || (data != exec && over(p->place, p->len, data, data + size))) {
        p->status = OM_CHS_NOTSUP;                     /* no trapa, no block, no code written */
        return 0;
    }
    for (i = 0; i < p->nboot; i++) {                   /* cheat_codes.c:372-440: once, at boot */
        uint32_t a = p->boot[i].addr;
        /* LWRAM holds the launcher until the CWX tail clears it: only an LWRAM program's own bytes take a code there;
         * an HWRAM code inside an LWRAM program's temporary copy would move with it */
        if (in(a, LW_LO, LW_HI) ? !(in(exec, LW_LO, LW_HI) && a - exec < size && a >= exec)
                                : (data != exec && a >= data && a - data < size))
            continue;
        m->wr16(om_chk_xlat(a, exec, data, size), p->boot[i].value);
    }
    if (!(n = om_chk_build(img, cap, p, boot, boot_len, hdlr, hdlr_len)))
        p->status = OM_CHS_ERR;
    return n;
}
