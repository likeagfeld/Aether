/* menu/src/cheatpak.c -- see cheatpak.h. Check order matches tools/omsat/cheatpak.py. BSD-3-Clause. */
#include <string.h>
#include "cheatpak.h"
#include "om_fmt.h"
#include "pergame.h"

int om_cp_header(const uint8_t *b, om_cp_hdr *h)
{
    uint32_t tsize, i;
    if (memcmp(b, "OMSATCHT", 8))
        return OM_E_MAGIC;
    if (om_be16(b + 8) < 1 || om_be16(b + 8) > OM_CP_VERSION)
        return OM_E_VERSION;
    if (om_be16(b + 10) != OM_HEADER_SIZE)
        return OM_E_HDRSIZE;
    h->count = om_be32(b + 0x0C);
    tsize = om_be32(b + 0x14);
    h->data_off = om_be32(b + 0x18);
    h->table_crc = om_be32(b + 0x24);
    if (om_be32(b + 0x10) != OM_HEADER_SIZE || h->count > OM_CP_MAX_FILE / OM_CP_ROW || tsize != h->count * OM_CP_ROW
        || h->data_off != OM_HEADER_SIZE + tsize)
        return OM_E_TABLESIZE;
    if (!om_in_range(h->data_off, om_be32(b + 0x1C), OM_CP_MAX_FILE))
        return OM_E_RANGE;
    h->data_end = h->data_off + om_be32(b + 0x1C);
    for (i = 0x28; i < OM_HEADER_SIZE; i++)
        if (b[i])
            return OM_E_RANGE;
    return OM_OK;
}

const uint8_t *om_cp_scan(const uint8_t *rows, uint32_t n, const char *key)
{
    char k[16];
    size_t len = strlen(key);
    if (len > 16)
        return 0;
    memset(k, 0, sizeof k);
    memcpy(k, key, len);
    for (; n; n--, rows += OM_CP_ROW)
        if (!memcmp(rows, k, 16))
            return rows;
    return 0;
}

static void key16(char k[16], const char *key)
{
    size_t n = strlen(key);
    memset(k, 0, 16);
    memcpy(k, key, n > 16 ? 16 : n);
}

void om_cp_tail_hdr(uint8_t out[OM_CP_TAIL_HDR], const char *key, uint32_t len, uint32_t crc)
{
    memcpy(out, "OMCT", 4);
    key16((char *)out + 4, key);
    om_put32(out + 20, len);
    om_put32(out + 24, crc);
}

static int rec_check(const uint8_t *rec, uint32_t len, uint32_t *on, uint32_t *n);

int om_cp_find(om_cp_rd_fn rd, void *ctx, uint32_t size, const char *key, uint8_t *stage, om_cp_hit *hit, int strict)
{
    om_cp_hdr h;
    uint32_t done = 0, crc = 0, n, p, off = 0, len = 0, wcrc = 0;
    const uint8_t *row;
    char k[16];
    int rc, found = 0, tail = 0;
    memset(hit, 0, sizeof *hit);
    if (size < OM_HEADER_SIZE)
        return OM_E_RANGE;
    if ((rc = rd(ctx, 0, stage, OM_HEADER_SIZE)) < 0 || (rc = om_cp_header(stage, &h)) < 0)
        return rc;
    hit->version = om_be16(stage + 8);
    if (h.data_end > size)
        return OM_E_RANGE;
    while (done < h.count) {
        n = h.count - done > OM_CP_PIECE / OM_CP_ROW ? OM_CP_PIECE / OM_CP_ROW : h.count - done;
        if ((rc = rd(ctx, OM_HEADER_SIZE + done * OM_CP_ROW, stage, n * OM_CP_ROW)) < 0)
            return rc;
        crc = om_crc32(crc, stage, n * OM_CP_ROW);
        if (!found && (row = om_cp_scan(stage, n, key)) != 0) {
            if ((rc = om_cp_row(&h, row, &off, &len)) < 0)
                return rc;
            found = 1;
        }
        done += n;
    }
    if (crc != h.table_crc)
        return OM_E_CRC;
    key16(k, key);
    p = h.data_end;
    if (hit->version >= 2)
        while (p + OM_CP_TAIL_HDR <= size) {         /* the first entry that does not check ends the tail */
            uint32_t el, ec;
            int mine;
            if ((rc = rd(ctx, p, stage, OM_CP_TAIL_HDR)) < 0)
                return rc;
            if (memcmp(stage, "OMCT", 4))
                break;
            el = om_be32(stage + 20);
            ec = om_be32(stage + 24);
            mine = !memcmp(stage + 4, k, 16);
            if (el > OM_CP_MAX_REC || (el & 3u) || el > size - p - OM_CP_TAIL_HDR)
                break;
            if (strict || mine) {
                if (el && (rc = rd(ctx, p + OM_CP_TAIL_HDR, stage, el)) < 0)
                    return rc;
                if (om_crc32(0, stage, el) != ec)
                    break;
                if (el) {                              /* a good CRC over a record that does not check ends the
                                                        * tail too, as the PC readers' (cheatpak.py read_tail) */
                    uint32_t a, b;
                    if (rec_check(stage, el, &a, &b) < 0)
                        break;
                }
            }
            if (mine) {
                found = el != 0;
                tail = 1;
                off = p + OM_CP_TAIL_HDR;
                len = el;
                wcrc = ec;
            }
            p += OM_CP_TAIL_HDR + el;
        }
    hit->end = p;
    if (!found)
        return 0;
    if ((rc = rd(ctx, off, stage, len)) < 0)
        return rc;
    if (tail && om_crc32(0, stage, len) != wcrc)
        return OM_E_CRC;
    hit->len = len;
    return 1;
}

int om_cp_row(const om_cp_hdr *h, const uint8_t *row, uint32_t *off, uint32_t *len)
{
    *off = om_be32(row + 16);
    *len = om_be32(row + 20);
    if ((*off & 3) || *len > OM_CP_MAX_REC || *off < h->data_off || !om_in_range(*off, *len, h->data_end))
        return OM_E_RANGE;
    return OM_OK;
}

static int name_ok(const uint8_t *p, uint32_t n)
{
    if (n < 1 || n > OM_CH_MAX_NAME)
        return 0;
    while (n--)
        if (p[n] < 0x20 || p[n] > 0x7E)
            return 0;
    return 1;
}

int om_cp_jhl_ok(const uint8_t *rec)
{
    (void)rec;          /* 0.2: the JHL arm takes the dispatcher's word and trapa #7 for every record (chkai.h) */
    return 1;
}

int om_cp_notice(uint8_t flags, int jhl, int cheats_on)
{
    if ((flags & OM_CP_G_JNOIGR) == OM_CP_G_JNOIGR)    /* the pair first: JHL arms its cheats, not its in-game reset */
        return jhl ? OM_CPN_NOIGR : OM_CPN_NONE;
    if ((flags & (OM_CP_G_JNOCH | OM_CP_G_NOCWX)) == (OM_CP_G_JNOCH | OM_CP_G_NOCWX))
        return OM_CPN_NOTSUP;
    if (!jhl)
        return OM_CPN_NONE;
    if (flags & OM_CP_G_JNOCH)
        return OM_CPN_NEEDCWX;
    if (flags & OM_CP_G_JONE)
        return cheats_on ? OM_CPN_IGROFF : OM_CPN_ONE;
    return OM_CPN_NONE;
}

/* version 3's pool, a variant cheat's block: u8 nvar, u8 kind (OM_CK_AMOUNTS), a mask per code, the ticks (TB(nvar)
 * bytes, variant v in byte v / 8, bit v % 8), with amounts AB(nvar) bytes of nibbles (variant v in byte v / 2, the low
 * nibble for an even v), then nvar variants of IW + the mask's fields each */
#define TB(nv) (((uint32_t)(nv) + 7u) >> 3)
#define AB(nv) (((uint32_t)(nv) + 1u) >> 1)
static const uint8_t k_amt[OM_CH_AMOUNTS] = { 0, 1, 10, 50, 99 };   /* 0: the source's own value */
static uint32_t fld_w(uint8_t m) { return ((m & OM_CV_A16) ? 2u : (m & OM_CV_A32) ? 4u : 0u) + ((m & OM_CV_VAL) ? 2u : 0u); }
static uint32_t idx_w(uint32_t nlabels) { return nlabels > 255u ? 2u : 1u; }
/* one variant's bytes, from the block's masks (blk at its nvar byte, n codes) */
static uint32_t blk_w(const uint8_t *blk, uint32_t n, uint32_t iw)
{
    uint32_t w = iw, j;
    for (j = 0; j < n; j++) w += fld_w(blk[2u + j]);
    return w;
}
/* the block's bytes before its variants: nvar, kind, the masks, the ticks, the amounts */
static uint32_t blk_head(const uint8_t *blk, uint32_t n)
{
    return 2u + n + TB(blk[0]) + ((blk[1] & OM_CK_AMOUNTS) ? AB(blk[0]) : 0u);
}
static uint32_t lab_idx(const uint8_t *vb, uint32_t iw)
{
    return iw == 2u ? om_be16(vb) : (vb[0] == 0xFFu ? 0xFFFFu : vb[0]);
}
/* code j of a variant (vb its bytes past the label index) over the template code t */
static om_ch_code fields(om_ch_code t, uint8_t m, const uint8_t **q)
{
    if (m & OM_CV_A16) { t.addr = (t.addr & 0xFFFF0000u) | om_be16(*q); *q += 2; }
    else if (m & OM_CV_A32) { t.addr = om_be32(*q); *q += 4; }
    if (m & OM_CV_VAL) { t.value = om_be16(*q); *q += 2; }
    return t;
}
static om_ch_code code_at(const uint8_t *p)
{
    om_ch_code c;
    c.addr = om_be32(p);
    c.value = om_be16(p + 4);
    c.cmd = p[6];
    return c;
}

/* The one check of a record, on its bytes (om_cp_count; om_cp_decode before it fills om_ch_file): what one accepts
 * the other does. *on / *n: the cheats on / not label rows (a variant cheat is on while any variant is ticked). */
static int rec_check(const uint8_t *rec, uint32_t len, uint32_t *on, uint32_t *n)
{
    uint8_t cnt[OM_CH_MAX_CHEATS], fl[OM_CH_MAX_CHEATS];
    uint32_t p = OM_CP_REC_HDR, i, j, k, nch, ln, sum = 0, cp, ci = 0;
    int var = 0;
    *on = *n = 0;
    if (len < OM_CP_REC_HDR || (len & 3) || len > OM_CP_MAX_REC)
        return OM_E_FIELD;
    if (om_crc32(0, rec + 4, len - 4) != om_be32(rec))
        return OM_E_CRC;
    if ((nch = rec[11]) > OM_CH_MAX_CHEATS || om_be16(rec + 16) > OM_CH_MAX_CODES)
        return OM_E_FIELD;
    for (i = 0; i < nch; i++, p += 3 + ln) {
        uint8_t f, c;
        if (p + 3 > len || p + 3 + (ln = rec[p + 2]) > len || !name_ok(rec + p + 3, ln))
            return OM_E_FIELD;
        f = rec[p];
        c = rec[p + 1];
        if (c ? (f & OM_CH_HEADER) != 0 : (f & (OM_CH_HEADER | OM_CH_ON)) != OM_CH_HEADER)
            return OM_E_FIELD;
        if (f & OM_CH_VAR) {
            if (!(rec[10] & OM_CP_G_VAR) || (f & (OM_CH_HEADER | OM_CH_USER)))
                return OM_E_FIELD;
            var = 1;
        }
        cnt[i] = c;
        fl[i] = f;
        sum += c;
        if (!(f & (OM_CH_HEADER | OM_CH_REQ))) {         /* 0.2: a required cheat is not one of the user's */
            ++*n;
            if (f & OM_CH_ON) ++*on;
        }
    }
    if (sum != om_be16(rec + 16) || p + 8u * sum > len)
        return OM_E_FIELD;
    cp = p;
    p += 8u * sum;
    if (rec[10] & OM_CP_G_VAR) {
        const uint8_t *pool;
        uint32_t np, q = 2, nl, iw;
        if (!var || p + 2u > len || (np = om_be16(rec + p)) < 2u || np > OM_CH_MAX_POOL || np > len - p - 2u)
            return OM_E_FIELD;
        pool = rec + p + 2;
        if ((nl = om_be16(pool)) == 0xFFFFu)
            return OM_E_FIELD;
        for (k = 0; k < nl; k++, q += 1u + ln)
            if (q >= np || q + 1u + (ln = pool[q]) > np || !name_ok(pool + q + 1, ln))
                return OM_E_FIELD;
        iw = idx_w(nl);
        for (i = 0; i < nch; ci += cnt[i], i++) {
            uint32_t c = cnt[i], nv, w, tb, any = 0;
            const uint8_t *vb;
            if (!(fl[i] & OM_CH_VAR))
                continue;
            if (q + 2u + c > np || (nv = pool[q]) < 2u || (pool[q + 1u] & (uint8_t)~OM_CK_AMOUNTS))
                return OM_E_FIELD;
            for (j = 0; j < c; j++)
                if ((pool[q + 2u + j] & ~7u) || (pool[q + 2u + j] & 3u) == 3u)
                    return OM_E_FIELD;
            w = blk_w(pool + q, c, iw);
            tb = TB(nv);
            if (q + 2u + c + tb > np)
                return OM_E_FIELD;
            for (k = 0; k < tb; k++) any |= pool[q + 2u + c + k];
            if ((nv & 7u) && (pool[q + 1u + c + tb] >> (nv & 7u)))
                return OM_E_FIELD;                      /* a tick past the variants */
            if (!any != !(fl[i] & OM_CH_ON))
                return OM_E_FIELD;                      /* on is "a variant ticked" */
            if (pool[q + 1u] & OM_CK_AMOUNTS) {         /* amounts: one code of command 01 or 03, each nibble one of
                                                         * k_amt, the spare nibble 0 */
                const uint8_t *ab = pool + q + 2u + c + tb;
                uint8_t cmd = rec[cp + 8u * ci + 6u];
                if (c != 1u || (cmd != 0x01u && cmd != 0x03u) || q + 2u + c + tb + AB(nv) > np)
                    return OM_E_FIELD;
                for (k = 0; k < nv; k++)
                    if (((ab[k >> 1] >> (4u * (k & 1u))) & 15u) >= OM_CH_AMOUNTS)
                        return OM_E_FIELD;
                if ((nv & 1u) && (ab[nv >> 1] >> 4))
                    return OM_E_FIELD;
            }
            vb = pool + q + blk_head(pool + q, c);
            if (nv * w > np - (q + blk_head(pool + q, c)))
                return OM_E_FIELD;
            for (k = 0; k < nv; k++) {
                uint32_t li = lab_idx(vb + k * w, iw);
                if (li != 0xFFFFu && li >= nl)
                    return OM_E_FIELD;
            }
            {   /* the code table is the first variant's (the template) */
                const uint8_t *f0 = vb + iw;
                for (j = 0; j < c; j++) {
                    om_ch_code t = code_at(rec + cp + 8u * (ci + j)), v = fields(t, pool[q + 2u + j], &f0);
                    if (v.addr != t.addr || v.value != t.value)
                        return OM_E_FIELD;
                }
            }
            q += blk_head(pool + q, c) + nv * w;
        }
        if (q != np)
            return OM_E_FIELD;
        p += 2u + np;
    } else if (var)
        return OM_E_FIELD;
    if (len - p > 3)
        return OM_E_FIELD;
    for (; p < len; p++)
        if (rec[p])
            return OM_E_FIELD;
    return OM_OK;
}

int om_cp_count(const uint8_t *rec, uint32_t len, uint32_t *on, uint32_t *n)
{
    return rec_check(rec, len, on, n);
}

/* a decoded variant cheat's pieces (its block in f->pool) */
static const uint8_t *ticks_of(const om_ch_file *f, const om_ch_cheat *c) { return f->pool + c->voff + 2u + c->count; }
static const uint8_t *var_at(const om_ch_file *f, const om_ch_cheat *c, uint32_t v)
{
    return f->pool + c->voff + blk_head(f->pool + c->voff, c->count)
           + v * blk_w(f->pool + c->voff, c->count, idx_w(f->nlabels));
}

int om_ch_has_amounts(const om_ch_file *f, uint32_t i)
{
    return i < f->ncheats && f->cheat[i].nvar && (f->pool[f->cheat[i].voff + 1u] & OM_CK_AMOUNTS) != 0;
}

uint32_t om_ch_amount(const om_ch_file *f, uint32_t i, uint32_t v)
{
    const om_ch_cheat *c = &f->cheat[i];
    if (!om_ch_has_amounts(f, i) || v >= c->nvar)
        return 0;
    return (ticks_of(f, c)[TB(c->nvar) + (v >> 1)] >> (4u * (v & 1u))) & 15u;
}

uint16_t om_ch_amount_value(const om_ch_file *f, uint32_t i, uint32_t v)
{
    const om_ch_cheat *c = &f->cheat[i];
    uint32_t a = om_ch_amount(f, i, v);
    om_ch_code k;
    if (i >= f->ncheats || !c->nvar || v >= c->nvar)
        return 0;
    {
        const uint8_t *q = var_at(f, c, v) + idx_w(f->nlabels);
        k = fields(f->code[c->first], f->pool[c->voff + 2u], &q);
    }
    if (!a)
        return k.value;
    return (uint16_t)(k_amt[a] > (k.cmd == 0x03u ? 0xFFu : 0xFFFFu) ? (k.cmd == 0x03u ? 0xFFu : 0xFFFFu) : k_amt[a]);
}

int om_ch_amount_step(om_ch_file *f, uint32_t i, uint32_t v, int dir)
{
    /* the choices in order of the value they write; one the same as the source's is shown once (as the source's) */
    om_ch_cheat *c;
    uint8_t idx[OM_CH_AMOUNTS], *t;
    uint16_t val[OM_CH_AMOUNTS], src, x;
    uint32_t n = 0, k, m, a, pos = 0;
    if (!om_ch_has_amounts(f, i) || v >= (c = &f->cheat[i])->nvar)
        return OM_E_FIELD;
    a = om_ch_amount(f, i, v);
    t = f->pool + c->voff + 2u + c->count + TB(c->nvar) + (v >> 1);
    *t = (uint8_t)(*t & ~(15u << (4u * (v & 1u))));
    src = om_ch_amount_value(f, i, v);                 /* the nibble cleared: the source's value */
    for (k = 0; k < OM_CH_AMOUNTS; k++) {
        if (k) {
            *t = (uint8_t)(*t | (k << (4u * (v & 1u))));
            x = om_ch_amount_value(f, i, v);          /* clamped as the launch writes it */
            *t = (uint8_t)(*t & ~(15u << (4u * (v & 1u))));
            if (x == src) continue;
        } else
            x = src;
        for (m = n; m && val[m - 1] > x; m--) { val[m] = val[m - 1]; idx[m] = idx[m - 1]; }
        val[m] = x;
        idx[m] = (uint8_t)k;
        n++;
    }
    for (k = 0; k < n; k++) if (idx[k] == 0u) pos = k; /* a choice shown as the source's (hidden: the same value):
                                                         * from the source's place */
    for (k = 0; k < n; k++) if (idx[k] == a) pos = k;
    pos = dir > 0 ? (pos + 1u) % n : (pos + n - 1u) % n;
    *t = (uint8_t)(*t | (idx[pos] << (4u * (v & 1u))));
    return OM_OK;
}

int om_ch_ticked(const om_ch_file *f, uint32_t i, uint32_t v)
{
    const om_ch_cheat *c;
    if (i >= f->ncheats || !(c = &f->cheat[i])->nvar || v >= c->nvar)
        return 0;
    return (ticks_of(f, c)[v >> 3] >> (v & 7u)) & 1u;
}

uint32_t om_ch_nticked(const om_ch_file *f, uint32_t i)
{
    uint32_t v, n = 0;
    for (v = 0; i < f->ncheats && v < f->cheat[i].nvar; v++)
        n += (uint32_t)om_ch_ticked(f, i, v);
    return n;
}

int om_ch_tick(om_ch_file *f, uint32_t i, uint32_t v, int on)
{
    om_ch_cheat *c;
    uint8_t *t;
    if (i >= f->ncheats || !(c = &f->cheat[i])->nvar || v >= c->nvar)
        return OM_E_FIELD;
    t = f->pool + c->voff + 2u + c->count + (v >> 3);
    if (on) *t = (uint8_t)(*t | (1u << (v & 7u)));
    else *t = (uint8_t)(*t & ~(1u << (v & 7u)));
    if (om_ch_nticked(f, i)) c->flags |= OM_CH_ON;
    else c->flags &= (uint8_t)~OM_CH_ON;
    return OM_OK;
}

om_ch_code om_ch_code_of(const om_ch_file *f, uint32_t i, uint32_t v, uint32_t j)
{
    const om_ch_cheat *c;
    const uint8_t *q;
    om_ch_code r = { 0, 0, 0 };
    uint32_t k;
    if (i >= f->ncheats || j >= (c = &f->cheat[i])->count)
        return r;                                      /* no such code: an address of 0 (om_chk_code_ok refuses it) */
    r = f->code[c->first + j];
    if (!c->nvar || v >= c->nvar)
        return r;
    q = var_at(f, c, v) + idx_w(f->nlabels);
    for (k = 0; k <= j; k++) {
        om_ch_code t = fields(f->code[c->first + k], f->pool[c->voff + 2u + k], &q);
        if (k == j) r = t;
    }
    if (om_ch_has_amounts(f, i))
        r.value = om_ch_amount_value(f, i, v);       /* the chosen amount: the value only, the address as it is */
    return r;
}

int om_ch_label(const om_ch_file *f, uint32_t i, uint32_t v, char out[OM_CH_MAX_NAME + 1])
{
    const om_ch_cheat *c;
    uint32_t li, p = 2, k;
    out[0] = 0;
    if (i >= f->ncheats || !(c = &f->cheat[i])->nvar || v >= c->nvar)
        return 0;
    if ((li = lab_idx(var_at(f, c, v), idx_w(f->nlabels))) == 0xFFFFu || li >= f->nlabels)
        return 0;
    for (k = 0; k < li; k++)
        p += 1u + f->pool[p];
    if (p >= f->npool || f->pool[p] > OM_CH_MAX_NAME || p + 1u + f->pool[p] > f->npool)
        return 0;                                      /* only a decoded record's pool reaches here: never true */
    memcpy(out, f->pool + p + 1, f->pool[p]);
    out[f->pool[p]] = 0;
    return 1;
}

int om_cp_decode(const uint8_t *rec, uint32_t len, om_ch_file *f)
{
    uint32_t p = OM_CP_REC_HDR, i, j, sum = 0, on, n;
    int rc;
    memset(f, 0, sizeof *f);
    if ((rc = rec_check(rec, len, &on, &n)) < 0)
        return rc == OM_E_CRC ? OM_E_CRC : OM_E_FIELD;
    f->master_addr = om_be32(rec + 4);
    f->master_value = om_be16(rec + 8);
    f->flags = rec[10];
    f->ncheats = rec[11];
    f->location = om_be32(rec + 12);
    f->ncodes = om_be16(rec + 16);
    f->cache4 = om_be16(rec + 18);
    for (i = 0; i < f->ncheats; i++) {
        om_ch_cheat *c = &f->cheat[i];
        uint32_t ln = rec[p + 2];
        c->flags = (uint8_t)(rec[p] & ~OM_CH_VAR);
        c->nvar = (rec[p] & OM_CH_VAR) ? 1u : 0u;      /* its count from the pool, below */
        memcpy(c->name, rec + p + 3, ln);
        c->first = (uint16_t)sum;
        c->count = rec[p + 1];
        sum += c->count;
        p += 3 + ln;
    }
    for (j = 0; j < sum; j++, p += 8)
        f->code[j] = code_at(rec + p);
    if (f->flags & OM_CP_G_VAR) {                      /* checked: walk the blocks for each one's place */
        uint32_t q = 2, k, iw;
        f->npool = om_be16(rec + p);
        memcpy(f->pool, rec + p + 2, f->npool);
        f->nlabels = om_be16(f->pool);
        for (k = 0; k < f->nlabels; k++)
            q += 1u + f->pool[q];
        iw = idx_w(f->nlabels);
        for (i = 0; i < f->ncheats; i++) {
            om_ch_cheat *c = &f->cheat[i];
            if (!c->nvar)
                continue;
            c->voff = (uint16_t)q;
            c->nvar = f->pool[q];
            q += blk_head(f->pool + q, c->count) + c->nvar * blk_w(f->pool + q, c->count, iw);
        }
    }
    return OM_OK;
}

int om_cp_encode(const om_ch_file *f, uint8_t *out, uint32_t cap, uint32_t *n)
{
    uint32_t p = OM_CP_REC_HDR, i, j, sum = 0;
    int var = 0;
    if (f->ncheats > OM_CH_MAX_CHEATS || f->ncodes > OM_CH_MAX_CODES)
        return OM_E_FIELD;
    for (i = 0; i < f->ncheats; i++) {
        const om_ch_cheat *c = &f->cheat[i];
        uint32_t ln = (uint32_t)strlen(c->name);
        if (!name_ok((const uint8_t *)c->name, ln) || c->count > 255 || c->first != sum || (c->flags & OM_CH_VAR)
            || (c->count ? (c->flags & OM_CH_HEADER) != 0 : (c->flags & (OM_CH_HEADER | OM_CH_ON)) != OM_CH_HEADER)
            || (c->nvar && ((c->flags & (OM_CH_HEADER | OM_CH_USER)) || !f->npool
                            || !om_ch_nticked(f, i) != !(c->flags & OM_CH_ON))))
            return OM_E_FIELD;
        if (p + 3 + ln > cap)
            return OM_E_FULL;
        out[p] = (uint8_t)(c->flags | (c->nvar ? OM_CH_VAR : 0u));
        out[p + 1] = (uint8_t)c->count;
        out[p + 2] = (uint8_t)ln;
        memcpy(out + p + 3, c->name, ln);
        p += 3 + ln;
        if (c->nvar)
            var = 1;
        sum += c->count;
    }
    if (sum != f->ncodes)
        return OM_E_FIELD;
    if (p + 8 * sum + 3 + (var ? 2u + f->npool : 0u) > cap)
        return OM_E_FULL;
    for (j = 0; j < sum; j++, p += 8) {
        om_put32(out + p, f->code[j].addr);
        om_put16(out + p + 4, f->code[j].value);
        out[p + 6] = f->code[j].cmd;
        out[p + 7] = 0;
    }
    if (var) {                                         /* version 3: the pool as read (only the ticks change) */
        om_put16(out + p, f->npool);
        memcpy(out + p + 2, f->pool, f->npool);
        p += 2u + f->npool;
    }
    while (p & 3)
        out[p++] = 0;
    if (p > OM_CP_MAX_REC)
        return OM_E_FULL;
    om_put32(out + 4, f->master_addr);
    om_put16(out + 8, f->master_value);
    out[10] = (uint8_t)((f->flags & ~OM_CP_G_VAR) | (var ? OM_CP_G_VAR : 0u));
    out[11] = (uint8_t)f->ncheats;
    om_put32(out + 12, f->location);
    om_put16(out + 16, f->ncodes);
    om_put16(out + 18, f->cache4);
    om_put32(out, om_crc32(0, out + 4, p - 4));
    *n = p;
    return OM_OK;
}

uint32_t om_ch_enabled_codes(const om_ch_file *f, uint8_t out8[][8], uint32_t cap)
{
    uint32_t n = 0, i, j, v;
    for (i = 0; i < f->ncheats; i++) {
        const om_ch_cheat *c = &f->cheat[i];
        for (v = 0; v < (c->nvar ? c->nvar : 1u); v++) {
            if (c->nvar ? !om_ch_ticked(f, i, v) : !(c->flags & OM_CH_ON))
                continue;
            for (j = 0; j < c->count; j++) {
                om_ch_code cd = om_ch_code_of(f, i, v, j);
                if (n >= cap)
                    return n;
                om_put32(out8[n], cd.addr);
                om_put16(out8[n] + 4, cd.value);
                out8[n][6] = cd.cmd;
                out8[n][7] = 0;
                n++;
            }
        }
    }
    return n;
}

int om_ch_want(int global_on, uint8_t per_game)
{
    if (per_game == OM_PG_ON)
        return 1;
    if (per_game == OM_PG_OFF)
        return 0;
    return global_on != 0;
}
