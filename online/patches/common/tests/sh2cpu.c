/* An SH-2 for host tests (sh2cpu.py): the instructions a built hook uses, over work RAM high and low. No interrupts, no
 * cache, no devices (their registers read 0). sh2_run stops below 0x1000 (a BIOS call or a return to the test), at one of
 * stop[], or outside inside[] when that is set, and returns 0; an instruction it does not have returns it. */
#include <stdint.h>
#include <string.h>

typedef uint32_t u32;
struct cpu {
    u32 r[16], pc, pr, gbr, vbr, mach, macl, sr, t, q, m;
    u32 stop[16], nstop, fixed[16][2], nfixed, inside[16][2], ninside;      /* fixed: writes there are dropped */
    uint8_t hi[0x100000], lo[0x100000];
};

static uint8_t *ram(struct cpu *c, u32 a)
{
    a &= 0x1FFFFFFF;
    return a >= 0x06000000 && a < 0x06100000 ? c->hi + (a - 0x06000000)
         : a >= 0x00200000 && a < 0x00300000 ? c->lo + (a - 0x00200000) : 0;
}

static int in(u32 (*k)[2], u32 n, u32 a)
{
    while (n--)
        if (a >= k[n][0] && a < k[n][1])
            return 1;
    return 0;
}

static u32 rd(struct cpu *c, u32 a, int n)
{
    uint8_t *p = ram(c, a);
    u32 v = 0;

    while (p && n--)
        v = v << 8 | *p++;
    return v;
}

static u32 rds(struct cpu *c, u32 a, int n)
{
    u32 v = rd(c, a, n);

    return n == 1 ? (u32)(int8_t)v : n == 2 ? (u32)(int16_t)v : v;
}

static void wr(struct cpu *c, u32 a, int n, u32 v)
{
    uint8_t *p = ram(c, a);

    if (p && !in(c->fixed, c->nfixed, a & 0x1FFFFFFF))
        while (n--)
            *p++ = (uint8_t)(v >> 8 * n);
}

static u32 step(struct cpu *c);

static void slot(struct cpu *c, u32 to)
{
    c->pc += 2;
    step(c);
    c->pc = to;
}

/* One instruction, the pc past it; 0, or the instruction it is when not known. */
static u32 step(struct cpu *c)
{
    u32 p = c->pc, x = rd(c, p, 2), n = x >> 8 & 15, m = x >> 4 & 15, d = x & 15, i = x & 255, *r = c->r, a = r[n], b = r[m], v;
    int32_t si = (int8_t)i;
    int64_t w;

    c->pc = p + 2;
    switch (x >> 12) {
    case 0x0:
        switch (d) {
        case 4: case 5: case 6: wr(c, a + r[0], 1 << (d - 4), b); return 0;
        case 7: c->macl = a * b; return 0;
        case 12: case 13: case 14: r[n] = rds(c, b + r[0], 1 << (d - 12)); return 0;
        }
        switch (x) {
        case 0x0008: c->t = 0; return 0;
        case 0x0018: c->t = 1; return 0;
        case 0x0019: c->t = c->q = c->m = 0; return 0;
        case 0x0028: c->mach = c->macl = 0; return 0;
        case 0x0009: return 0;
        case 0x000B: c->pc = p; slot(c, c->pr); return 0;
        case 0x002B: v = rd(c, r[15] + 4, 4); c->sr = v & 0x3F0; c->t = v & 1; v = rd(c, r[15], 4); r[15] += 8; c->pc = p; slot(c, v); return 0;
        }
        switch (i) {
        case 0x02: r[n] = c->sr | c->t; return 0;
        case 0x12: r[n] = c->gbr; return 0;
        case 0x22: r[n] = c->vbr; return 0;
        case 0x0A: r[n] = c->mach; return 0;
        case 0x1A: r[n] = c->macl; return 0;
        case 0x2A: r[n] = c->pr; return 0;
        case 0x29: r[n] = c->t; return 0;
        case 0x03: c->pr = p + 4;       /* fall through */
        case 0x23: c->pc = p; slot(c, p + 4 + a); return 0;
        }
        return x;
    case 0x1: wr(c, a + d * 4, 4, b); return 0;
    case 0x2:
        switch (d) {
        case 0: case 1: case 2: wr(c, a, 1 << d, b); return 0;
        case 4: case 5: case 6: r[n] = a - (1u << (d - 4)); wr(c, r[n], 1 << (d - 4), b); return 0;
        case 7: c->q = a >> 31; c->m = b >> 31; c->t = c->q ^ c->m; return 0;
        case 8: c->t = !(a & b); return 0;
        case 9: r[n] = a & b; return 0;
        case 10: r[n] = a ^ b; return 0;
        case 11: r[n] = a | b; return 0;
        case 12: v = a ^ b; c->t = !(v & 0xFF) || !(v & 0xFF00) || !(v & 0xFF0000) || !(v >> 24); return 0;
        case 13: r[n] = b << 16 | a >> 16; return 0;
        case 14: c->macl = (a & 0xFFFF) * (b & 0xFFFF); return 0;
        case 15: c->macl = (u32)((int16_t)a * (int16_t)b); return 0;
        }
        return x;
    case 0x3:
        switch (d) {
        case 0: c->t = a == b; return 0;
        case 2: c->t = a >= b; return 0;
        case 3: c->t = (int32_t)a >= (int32_t)b; return 0;
        case 6: c->t = a > b; return 0;
        case 7: c->t = (int32_t)a > (int32_t)b; return 0;
        case 4:
            v = c->q;
            c->q = a >> 31;
            a = a << 1 | c->t;
            w = v == c->m ? (int64_t)a - b : (int64_t)a + b;
            r[n] = (u32)w;
            c->q ^= c->m ^ (w < 0 || w > 0xFFFFFFFFLL);
            c->t = c->q == c->m;
            return 0;
        case 5: w = (int64_t)((uint64_t)a * b); goto mul;
        case 13: w = (int64_t)(int32_t)a * (int32_t)b;
        mul: c->mach = (u32)((uint64_t)w >> 32); c->macl = (u32)w; return 0;
        case 8: r[n] = a - b; return 0;
        case 10: w = (int64_t)a - b - c->t; r[n] = (u32)w; c->t = w < 0; return 0;
        case 12: r[n] = a + b; return 0;
        case 14: w = (int64_t)a + b + c->t; r[n] = (u32)w; c->t = w > 0xFFFFFFFFLL; return 0;
        }
        return x;
    case 0x4:
        switch (i) {
        case 0x00: case 0x20: c->t = a >> 31; r[n] = a << 1; return 0;
        case 0x04: c->t = a >> 31; r[n] = a << 1 | a >> 31; return 0;
        case 0x24: r[n] = a << 1 | c->t; c->t = a >> 31; return 0;
        case 0x01: c->t = a & 1; r[n] = a >> 1; return 0;
        case 0x21: c->t = a & 1; r[n] = a >> 1 | (a & 0x80000000); return 0;
        case 0x05: c->t = a & 1; r[n] = a >> 1 | a << 31; return 0;
        case 0x25: r[n] = a >> 1 | c->t << 31; c->t = a & 1; return 0;
        case 0x08: r[n] = a << 2; return 0;
        case 0x18: r[n] = a << 8; return 0;
        case 0x28: r[n] = a << 16; return 0;
        case 0x09: r[n] = a >> 2; return 0;
        case 0x19: r[n] = a >> 8; return 0;
        case 0x29: r[n] = a >> 16; return 0;
        case 0x10: r[n] = a - 1; c->t = !r[n]; return 0;
        case 0x11: c->t = (int32_t)a >= 0; return 0;
        case 0x15: c->t = (int32_t)a > 0; return 0;
        case 0x1B: v = rd(c, a, 1); c->t = !v; wr(c, a, 1, v | 0x80); return 0;
        case 0x0B: c->pr = p + 4;       /* fall through */
        case 0x2B: c->pc = p; slot(c, a); return 0;
        case 0x02: v = c->mach; goto push;
        case 0x12: v = c->macl; goto push;
        case 0x22: v = c->pr; goto push;
        case 0x03: v = c->sr | c->t; goto push;
        case 0x13: v = c->gbr; goto push;
        case 0x23: v = c->vbr;
        push: r[n] = a - 4; wr(c, r[n], 4, v); return 0;
        case 0x06: case 0x16: case 0x26: case 0x07: case 0x17: case 0x27: r[n] = a + 4; a = rd(c, a, 4); break;
        case 0x0A: case 0x1A: case 0x2A: case 0x0E: case 0x1E: case 0x2E: break;
        default: return x;
        }
        switch (i) {
        case 0x06: case 0x0A: c->mach = a; return 0;
        case 0x16: case 0x1A: c->macl = a; return 0;
        case 0x26: case 0x2A: c->pr = a; return 0;
        case 0x17: case 0x1E: c->gbr = a; return 0;
        case 0x27: case 0x2E: c->vbr = a; return 0;
        }
        c->sr = a & 0x3F2;
        c->t = a & 1;
        return 0;
    case 0x5: r[n] = rd(c, b + d * 4, 4); return 0;
    case 0x6:
        switch (d) {
        case 0: case 1: case 2: r[n] = rds(c, b, 1 << d); return 0;
        case 3: r[n] = b; return 0;
        case 4: case 5: case 6: v = rds(c, b, 1 << (d - 4)); r[m] = b + (1u << (d - 4)); r[n] = v; return 0;
        case 7: r[n] = ~b; return 0;
        case 8: r[n] = (b & 0xFFFF0000) | (b & 0xFF) << 8 | (b >> 8 & 0xFF); return 0;
        case 9: r[n] = b << 16 | b >> 16; return 0;
        case 10: w = -(int64_t)b - c->t; r[n] = (u32)w; c->t = w < 0; return 0;
        case 11: r[n] = 0 - b; return 0;
        case 12: r[n] = b & 0xFF; return 0;
        case 13: r[n] = b & 0xFFFF; return 0;
        case 14: r[n] = (u32)(int8_t)b; return 0;
        case 15: r[n] = (u32)(int16_t)b; return 0;
        }
        return x;
    case 0x7: r[n] = a + (u32)si; return 0;
    case 0x8:
        switch (n) {
        case 0: case 1: wr(c, b + (d << n), 1 << n, r[0]); return 0;
        case 4: case 5: r[0] = rds(c, b + (d << (n - 4)), 1 << (n - 4)); return 0;
        case 8: c->t = r[0] == (u32)si; return 0;
        case 9: case 11: if (c->t == (n == 9)) c->pc = p + 4 + (u32)(si * 2); return 0;
        case 13: case 15: v = c->t == (n == 13) ? p + 4 + (u32)(si * 2) : p + 4; c->pc = p; slot(c, v); return 0;
        }
        return x;
    case 0x9: r[n] = rds(c, p + 4 + i * 2, 2); return 0;
    case 0xB: c->pr = p + 4;            /* fall through */
    case 0xA: v = x & 0xFFF; c->pc = p; slot(c, p + 4 + (v & 0x800 ? v - 0x1000 : v) * 2); return 0;
    case 0xC:
        switch (n) {
        case 0: case 1: case 2: wr(c, c->gbr + (i << n), 1 << n, r[0]); return 0;
        case 4: case 5: case 6: r[0] = rds(c, c->gbr + (i << (n - 4)), 1 << (n - 4)); return 0;
        case 7: r[0] = (p & ~3u) + 4 + i * 4; return 0;
        case 8: c->t = !(r[0] & i); return 0;
        case 9: r[0] &= i; return 0;
        case 10: r[0] ^= i; return 0;
        case 11: r[0] |= i; return 0;
        case 12: c->t = !(rd(c, c->gbr + r[0], 1) & i); return 0;
        case 13: wr(c, c->gbr + r[0], 1, rd(c, c->gbr + r[0], 1) & i); return 0;
        case 14: wr(c, c->gbr + r[0], 1, rd(c, c->gbr + r[0], 1) ^ i); return 0;
        case 15: wr(c, c->gbr + r[0], 1, rd(c, c->gbr + r[0], 1) | i); return 0;
        }
        return x;
    case 0xD: r[n] = rd(c, (p & ~3u) + 4 + i * 4, 4); return 0;
    case 0xE: r[n] = (u32)si; return 0;
    }
    return x;
}

u32 sh2_run(struct cpu *c, u32 limit)
{
    u32 x, k;

    while (limit--) {
        if (c->pc < 0x1000 || (c->ninside && !in(c->inside, c->ninside, c->pc)))
            return 0;
        for (k = 0; k < c->nstop; k++)
            if (c->stop[k] == c->pc)
                return 0;
        x = step(c);
        if (x)
            return x;
    }
    return 0xFFFFFFFF;
}

u32 sh2_size(void)
{
    return sizeof(struct cpu);
}
