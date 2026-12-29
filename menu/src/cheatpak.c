/* menu/src/cheatpak.c -- see cheatpak.h. Check order matches tools/omsat/cheatpak.py. BSD-3-Clause. */
#include <string.h>
#include "cheatpak.h"
#include "om_fmt.h"
#include "pergame.h"

int om_cp_header(const uint8_t *head, om_cp_hdr *out)
{
    uint32_t table_size, i;
    if (memcmp(head, "OMSATCHT", 8))
        return OM_E_MAGIC;
    if (om_be16(head + 8) < 1 || om_be16(head + 8) > OM_CP_VERSION)
        return OM_E_VERSION;
    if (om_be16(head + 10) != OM_HEADER_SIZE)
        return OM_E_HDRSIZE;
    out->count = om_be32(head + 0x0C);
    table_size = om_be32(head + 0x14);
    out->data_off = om_be32(head + 0x18);
    out->table_crc = om_be32(head + 0x24);
    if (om_be32(head + 0x10) != OM_HEADER_SIZE || out->count > OM_CP_MAX_FILE / OM_CP_ROW ||
        table_size != out->count * OM_CP_ROW
        || out->data_off != OM_HEADER_SIZE + table_size)
        return OM_E_TABLESIZE;
    if (!om_in_range(out->data_off, om_be32(head + 0x1C), OM_CP_MAX_FILE))
        return OM_E_RANGE;
    out->data_end = out->data_off + om_be32(head + 0x1C);
    for (i = 0x28; i < OM_HEADER_SIZE; i++)
        if (head[i])
            return OM_E_RANGE;
    return OM_OK;
}

const uint8_t *om_cp_scan(const uint8_t *rows, uint32_t n, const char *key)
{
    char padded[16];
    size_t len = strlen(key);
    if (len > 16)
        return 0;
    memset(padded, 0, sizeof padded);
    memcpy(padded, key, len);
    for (; n; n--, rows += OM_CP_ROW)
        if (!memcmp(rows, padded, 16))
            return rows;
    return 0;
}

static void pad_key(char padded[16], const char *key)
{
    size_t len = strlen(key);
    memset(padded, 0, 16);
    memcpy(padded, key, len > 16 ? 16 : len);
}

void om_cp_tail_hdr(uint8_t out[OM_CP_TAIL_HDR], const char *key, uint32_t len, uint32_t crc)
{
    memcpy(out, "OMCT", 4);
    pad_key((char *)out + 4, key);
    om_put32(out + 20, len);
    om_put32(out + 24, crc);
}

static int check_record(const uint8_t *rec, uint32_t len, uint32_t *on, uint32_t *n);

int om_cp_find(om_cp_rd_fn rd, void *ctx, uint32_t size, const char *key, uint8_t *stage, om_cp_hit *hit, int strict)
{
    om_cp_hdr head;
    uint32_t done = 0, crc = 0, rows, at, rec_at = 0, rec_len = 0, tail_crc = 0;
    const uint8_t *row;
    char padded[16];
    int rc, found = 0, in_tail = 0;
    memset(hit, 0, sizeof *hit);
    if (size < OM_HEADER_SIZE)
        return OM_E_RANGE;
    if ((rc = rd(ctx, 0, stage, OM_HEADER_SIZE)) < 0 || (rc = om_cp_header(stage, &head)) < 0)
        return rc;
    hit->version = om_be16(stage + 8);
    if (head.data_end > size)
        return OM_E_RANGE;
    while (done < head.count) {
        rows = head.count - done > OM_CP_PIECE / OM_CP_ROW ? OM_CP_PIECE / OM_CP_ROW : head.count - done;
        if ((rc = rd(ctx, OM_HEADER_SIZE + done * OM_CP_ROW, stage, rows * OM_CP_ROW)) < 0)
            return rc;
        crc = om_crc32(crc, stage, rows * OM_CP_ROW);
        if (!found && (row = om_cp_scan(stage, rows, key)) != 0) {
            if ((rc = om_cp_row(&head, row, &rec_at, &rec_len)) < 0)
                return rc;
            found = 1;
        }
        done += rows;
    }
    if (crc != head.table_crc)
        return OM_E_CRC;
    pad_key(padded, key);
    at = head.data_end;
    if (hit->version >= 2)
        while (at + OM_CP_TAIL_HDR <= size) {         /* the first entry that does not check ends the tail */
            uint32_t entry_len, entry_crc;
            int mine;
            if ((rc = rd(ctx, at, stage, OM_CP_TAIL_HDR)) < 0)
                return rc;
            if (memcmp(stage, "OMCT", 4))
                break;
            entry_len = om_be32(stage + 20);
            entry_crc = om_be32(stage + 24);
            mine = !memcmp(stage + 4, padded, 16);
            if (entry_len > OM_CP_MAX_REC || (entry_len & 3u) || entry_len > size - at - OM_CP_TAIL_HDR)
                break;
            if (strict || mine) {
                if (entry_len && (rc = rd(ctx, at + OM_CP_TAIL_HDR, stage, entry_len)) < 0)
                    return rc;
                if (om_crc32(0, stage, entry_len) != entry_crc)
                    break;
                if (entry_len) {
                    uint32_t on, total;
                    if (check_record(stage, entry_len, &on, &total) < 0)
                        break;
                }
            }
            if (mine) {
                found = entry_len != 0;
                in_tail = 1;
                rec_at = at + OM_CP_TAIL_HDR;
                rec_len = entry_len;
                tail_crc = entry_crc;
            }
            at += OM_CP_TAIL_HDR + entry_len;
        }
    hit->end = at;
    if (!found)
        return 0;
    if ((rc = rd(ctx, rec_at, stage, rec_len)) < 0)
        return rc;
    if (in_tail && om_crc32(0, stage, rec_len) != tail_crc)
        return OM_E_CRC;
    hit->len = rec_len;
    return 1;
}

int om_cp_row(const om_cp_hdr *head, const uint8_t *row, uint32_t *off, uint32_t *len)
{
    *off = om_be32(row + 16);
    *len = om_be32(row + 20);
    if ((*off & 3) || *len > OM_CP_MAX_REC || *off < head->data_off || !om_in_range(*off, *len, head->data_end))
        return OM_E_RANGE;
    return OM_OK;
}

static int name_ok(const uint8_t *name, uint32_t len)
{
    if (len < 1 || len > OM_CH_MAX_NAME)
        return 0;
    while (len--)
        if (name[len] < 0x20 || name[len] > 0x7E)
            return 0;
    return 1;
}

int om_cp_jhl_ok(const uint8_t *rec)
{
    (void)rec;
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

#define TICK_BYTES(nv) (((uint32_t)(nv) + 7u) >> 3)
#define AMOUNT_BYTES(nv) (((uint32_t)(nv) + 1u) >> 1)
static const uint8_t k_amounts[OM_CH_AMOUNTS] = { 0, 1, 10, 50, 99 };   /* 0: the source's own value */
static uint32_t field_bytes(uint8_t m) { return ((m & OM_CV_A16) ? 2u : (m & OM_CV_A32) ? 4u : 0u) + ((m & OM_CV_VAL)
                                                                      ? 2u : 0u); }
static uint32_t index_bytes(uint32_t nlabels) { return nlabels > 255u ? 2u : 1u; }
/* one variant's bytes, from the block's masks (blk at its nvar byte, n codes) */
static uint32_t variant_bytes(const uint8_t *block, uint32_t codes, uint32_t index_size)
{
    uint32_t bytes = index_size, j;
    for (j = 0; j < codes; j++) bytes += field_bytes(block[2u + j]);
    return bytes;
}
/* the block's bytes before its variants: nvar, kind, the masks, the ticks, the amounts */
static uint32_t head_bytes(const uint8_t *block, uint32_t codes)
{
    return 2u + codes + TICK_BYTES(block[0]) + ((block[1] & OM_CK_AMOUNTS) ? AMOUNT_BYTES(block[0]) : 0u);
}
static uint32_t label_index(const uint8_t *variant, uint32_t index_size)
{
    return index_size == 2u ? om_be16(variant) : (variant[0] == 0xFFu ? 0xFFFFu : variant[0]);
}
/* code j of a variant (vb its bytes past the label index) over the template code t */
static om_ch_code variant_code(om_ch_code code, uint8_t mask, const uint8_t **at)
{
    if (mask & OM_CV_A16) { code.addr = (code.addr & 0xFFFF0000u) | om_be16(*at); *at += 2; }
    else if (mask & OM_CV_A32) { code.addr = om_be32(*at); *at += 4; }
    if (mask & OM_CV_VAL) { code.value = om_be16(*at); *at += 2; }
    return code;
}
static om_ch_code code_at(const uint8_t *p)
{
    om_ch_code code;
    code.addr = om_be32(p);
    code.value = om_be16(p + 4);
    code.cmd = p[6];
    return code;
}

static int check_record(const uint8_t *rec, uint32_t len, uint32_t *on, uint32_t *n)
{
    uint8_t counts[OM_CH_MAX_CHEATS], flags[OM_CH_MAX_CHEATS];
    uint32_t at = OM_CP_REC_HDR, i, j, k, n_cheats, name_len, sum = 0, codes_at, first_code = 0;
    int has_variants = 0;
    *on = *n = 0;
    if (len < OM_CP_REC_HDR || (len & 3) || len > OM_CP_MAX_REC)
        return OM_E_FIELD;
    if (om_crc32(0, rec + 4, len - 4) != om_be32(rec))
        return OM_E_CRC;
    if ((n_cheats = rec[11]) > OM_CH_MAX_CHEATS || om_be16(rec + 16) > OM_CH_MAX_CODES)
        return OM_E_FIELD;
    for (i = 0; i < n_cheats; i++, at += 3 + name_len) {
        uint8_t f, c;
        if (at + 3 > len || at + 3 + (name_len = rec[at + 2]) > len || !name_ok(rec + at + 3, name_len))
            return OM_E_FIELD;
        f = rec[at];
        c = rec[at + 1];
        if (c ? (f & OM_CH_HEADER) != 0 : (f & (OM_CH_HEADER | OM_CH_ON)) != OM_CH_HEADER)
            return OM_E_FIELD;
        if (f & OM_CH_VAR) {
            if (!(rec[10] & OM_CP_G_VAR) || (f & (OM_CH_HEADER | OM_CH_USER)))
                return OM_E_FIELD;
            has_variants = 1;
        }
        counts[i] = c;
        flags[i] = f;
        sum += c;
        if (!(f & (OM_CH_HEADER | OM_CH_REQ))) {
            ++*n;
            if (f & OM_CH_ON) ++*on;
        }
    }
    if (sum != om_be16(rec + 16) || at + 8u * sum > len)
        return OM_E_FIELD;
    codes_at = at;
    at += 8u * sum;
    if (rec[10] & OM_CP_G_VAR) {
        const uint8_t *pool;
        uint32_t pool_len, pool_at = 2, n_labels, index_size;
        if (!has_variants || at + 2u > len || (pool_len = om_be16(rec + at)) < 2u || pool_len > OM_CH_MAX_POOL ||
            pool_len > len - at - 2u)
            return OM_E_FIELD;
        pool = rec + at + 2;
        if ((n_labels = om_be16(pool)) == 0xFFFFu)
            return OM_E_FIELD;
        for (k = 0; k < n_labels; k++, pool_at += 1u + name_len)
            if (pool_at >= pool_len || pool_at + 1u + (name_len = pool[pool_at]) > pool_len ||
                !name_ok(pool + pool_at + 1, name_len))
                return OM_E_FIELD;
        index_size = index_bytes(n_labels);
        for (i = 0; i < n_cheats; first_code += counts[i], i++) {
            uint32_t c = counts[i], n_variants, size, tick_bytes, any = 0;
            const uint8_t *variants;
            if (!(flags[i] & OM_CH_VAR))
                continue;
            if (pool_at + 2u + c > pool_len || (n_variants = pool[pool_at]) < 2u ||
                (pool[pool_at + 1u] & (uint8_t)~OM_CK_AMOUNTS))
                return OM_E_FIELD;
            for (j = 0; j < c; j++)
                if ((pool[pool_at + 2u + j] & ~7u) || (pool[pool_at + 2u + j] & 3u) == 3u)
                    return OM_E_FIELD;
            size = variant_bytes(pool + pool_at, c, index_size);
            tick_bytes = TICK_BYTES(n_variants);
            if (pool_at + 2u + c + tick_bytes > pool_len)
                return OM_E_FIELD;
            for (k = 0; k < tick_bytes; k++) any |= pool[pool_at + 2u + c + k];
            if ((n_variants & 7u) && (pool[pool_at + 1u + c + tick_bytes] >> (n_variants & 7u)))
                return OM_E_FIELD;                      /* a tick past the variants */
            if (!any != !(flags[i] & OM_CH_ON))
                return OM_E_FIELD;                      /* on is "a variant ticked" */
            if (pool[pool_at + 1u] & OM_CK_AMOUNTS) { /* amounts: one code of command 01 or 03, each nibble one of
                                                         * k_amounts, the spare nibble 0 */
                const uint8_t *amounts = pool + pool_at + 2u + c + tick_bytes;
                uint8_t cmd = rec[codes_at + 8u * first_code + 6u];
                if (c != 1u || (cmd != 0x01u && cmd != 0x03u) ||
                    pool_at + 2u + c + tick_bytes + AMOUNT_BYTES(n_variants) > pool_len)
                    return OM_E_FIELD;
                for (k = 0; k < n_variants; k++)
                    if (((amounts[k >> 1] >> (4u * (k & 1u))) & 15u) >= OM_CH_AMOUNTS)
                        return OM_E_FIELD;
                if ((n_variants & 1u) && (amounts[n_variants >> 1] >> 4))
                    return OM_E_FIELD;
            }
            variants = pool + pool_at + head_bytes(pool + pool_at, c);
            if (n_variants * size > pool_len - (pool_at + head_bytes(pool + pool_at, c)))
                return OM_E_FIELD;
            for (k = 0; k < n_variants; k++) {
                uint32_t label = label_index(variants + k * size, index_size);
                if (label != 0xFFFFu && label >= n_labels)
                    return OM_E_FIELD;
            }
            {   /* the code table is the first variant's (the template) */
                const uint8_t *first = variants + index_size;
                for (j = 0; j < c; j++) {
                    om_ch_code code = code_at(rec + codes_at + 8u * (first_code + j)), varied = variant_code(code,
                                                                      pool[pool_at + 2u + j], &first);
                    if (varied.addr != code.addr || varied.value != code.value)
                        return OM_E_FIELD;
                }
            }
            pool_at += head_bytes(pool + pool_at, c) + n_variants * size;
        }
        if (pool_at != pool_len)
            return OM_E_FIELD;
        at += 2u + pool_len;
    } else if (has_variants)
        return OM_E_FIELD;
    if (len - at > 3)
        return OM_E_FIELD;
    for (; at < len; at++)
        if (rec[at])
            return OM_E_FIELD;
    return OM_OK;
}

int om_cp_count(const uint8_t *rec, uint32_t len, uint32_t *on, uint32_t *n)
{
    return check_record(rec, len, on, n);
}

/* a decoded variant cheat's pieces (its block in f->pool) */
static const uint8_t *ticks_of(const om_ch_file *file,
                               const om_ch_cheat *cheat) { return file->pool + cheat->voff + 2u + cheat->count; }
static const uint8_t *variant_at(const om_ch_file *file, const om_ch_cheat *cheat, uint32_t variant)
{
    return file->pool + cheat->voff + head_bytes(file->pool + cheat->voff, cheat->count)
           + variant * variant_bytes(file->pool + cheat->voff, cheat->count, index_bytes(file->nlabels));
}

int om_ch_has_amounts(const om_ch_file *file, uint32_t i)
{
    return i < file->ncheats && file->cheat[i].nvar && (file->pool[file->cheat[i].voff + 1u] & OM_CK_AMOUNTS) != 0;
}

uint32_t om_ch_amount(const om_ch_file *file, uint32_t i, uint32_t v)
{
    const om_ch_cheat *cheat = &file->cheat[i];
    if (!om_ch_has_amounts(file, i) || v >= cheat->nvar)
        return 0;
    return (ticks_of(file, cheat)[TICK_BYTES(cheat->nvar) + (v >> 1)] >> (4u * (v & 1u))) & 15u;
}

uint16_t om_ch_amount_value(const om_ch_file *file, uint32_t i, uint32_t v)
{
    const om_ch_cheat *cheat = &file->cheat[i];
    uint32_t amount = om_ch_amount(file, i, v);
    om_ch_code code;
    if (i >= file->ncheats || !cheat->nvar || v >= cheat->nvar)
        return 0;
    {
        const uint8_t *fields_at = variant_at(file, cheat, v) + index_bytes(file->nlabels);
        code = variant_code(file->code[cheat->first], file->pool[cheat->voff + 2u], &fields_at);
    }
    if (!amount)
        return code.value;
    return (uint16_t)(k_amounts[amount] > (code.cmd == 0x03u ? 0xFFu : 0xFFFFu) ? (code.cmd == 0x03u ? 0xFFu : 0xFFFFu)
                      : k_amounts[amount]);
}

int om_ch_amount_step(om_ch_file *file, uint32_t i, uint32_t v, int dir)
{
    /* the choices in order of the value they write; one the same as the source's is shown once (as the source's) */
    om_ch_cheat *cheat;
    uint8_t choice[OM_CH_AMOUNTS], *nibbles;
    uint16_t value[OM_CH_AMOUNTS], own_value, written;
    uint32_t n = 0, k, m, amount, pos = 0;
    if (!om_ch_has_amounts(file, i) || v >= (cheat = &file->cheat[i])->nvar)
        return OM_E_FIELD;
    amount = om_ch_amount(file, i, v);
    nibbles = file->pool + cheat->voff + 2u + cheat->count + TICK_BYTES(cheat->nvar) + (v >> 1);
    *nibbles = (uint8_t)(*nibbles & ~(15u << (4u * (v & 1u))));
    own_value = om_ch_amount_value(file, i, v);                 /* the nibble cleared: the source's value */
    for (k = 0; k < OM_CH_AMOUNTS; k++) {
        if (k) {
            *nibbles = (uint8_t)(*nibbles | (k << (4u * (v & 1u))));
            written = om_ch_amount_value(file, i, v);          /* clamped as the launch writes it */
            *nibbles = (uint8_t)(*nibbles & ~(15u << (4u * (v & 1u))));
            if (written == own_value) continue;
        } else
            written = own_value;
        for (m = n; m && value[m - 1] > written; m--) { value[m] = value[m - 1]; choice[m] = choice[m - 1]; }
        value[m] = written;
        choice[m] = (uint8_t)k;
        n++;
    }
    for (k = 0; k < n; k++) if (choice[k] == 0u) pos = k; /* a choice shown as the source's (hidden: the same value):
                                                         * from the source's place */
    for (k = 0; k < n; k++) if (choice[k] == amount) pos = k;
    pos = dir > 0 ? (pos + 1u) % n : (pos + n - 1u) % n;
    *nibbles = (uint8_t)(*nibbles | (choice[pos] << (4u * (v & 1u))));
    return OM_OK;
}

int om_ch_ticked(const om_ch_file *file, uint32_t i, uint32_t v)
{
    const om_ch_cheat *cheat;
    if (i >= file->ncheats || !(cheat = &file->cheat[i])->nvar || v >= cheat->nvar)
        return 0;
    return (ticks_of(file, cheat)[v >> 3] >> (v & 7u)) & 1u;
}

uint32_t om_ch_nticked(const om_ch_file *file, uint32_t i)
{
    uint32_t v, n = 0;
    for (v = 0; i < file->ncheats && v < file->cheat[i].nvar; v++)
        n += (uint32_t)om_ch_ticked(file, i, v);
    return n;
}

int om_ch_tick(om_ch_file *file, uint32_t i, uint32_t v, int on)
{
    om_ch_cheat *cheat;
    uint8_t *ticks;
    if (i >= file->ncheats || !(cheat = &file->cheat[i])->nvar || v >= cheat->nvar)
        return OM_E_FIELD;
    ticks = file->pool + cheat->voff + 2u + cheat->count + (v >> 3);
    if (on) *ticks = (uint8_t)(*ticks | (1u << (v & 7u)));
    else *ticks = (uint8_t)(*ticks & ~(1u << (v & 7u)));
    if (om_ch_nticked(file, i)) cheat->flags |= OM_CH_ON;
    else cheat->flags &= (uint8_t)~OM_CH_ON;
    return OM_OK;
}

om_ch_code om_ch_code_of(const om_ch_file *file, uint32_t i, uint32_t v, uint32_t j)
{
    const om_ch_cheat *cheat;
    const uint8_t *fields_at;
    om_ch_code code = { 0, 0, 0 };
    uint32_t k;
    if (i >= file->ncheats || j >= (cheat = &file->cheat[i])->count)
        return code; /* no such code: an address of 0 (om_chk_code_ok refuses it) */
    code = file->code[cheat->first + j];
    if (!cheat->nvar || v >= cheat->nvar)
        return code;
    fields_at = variant_at(file, cheat, v) + index_bytes(file->nlabels);
    for (k = 0; k <= j; k++) {
        om_ch_code varied = variant_code(file->code[cheat->first + k], file->pool[cheat->voff + 2u + k], &fields_at);
        if (k == j) code = varied;
    }
    if (om_ch_has_amounts(file, i))
        code.value = om_ch_amount_value(file, i, v);       /* the chosen amount: the value only, the address as it is */
    return code;
}

int om_ch_label(const om_ch_file *file, uint32_t i, uint32_t v, char out[OM_CH_MAX_NAME + 1])
{
    const om_ch_cheat *cheat;
    uint32_t label, at = 2, k;
    out[0] = 0;
    if (i >= file->ncheats || !(cheat = &file->cheat[i])->nvar || v >= cheat->nvar)
        return 0;
    if ((label = label_index(variant_at(file, cheat, v), index_bytes(file->nlabels))) == 0xFFFFu ||
        label >= file->nlabels)
        return 0;
    for (k = 0; k < label; k++)
        at += 1u + file->pool[at];
    if (at >= file->npool || file->pool[at] > OM_CH_MAX_NAME || at + 1u + file->pool[at] > file->npool)
        return 0;                                      /* only a decoded record's pool reaches here: never true */
    memcpy(out, file->pool + at + 1, file->pool[at]);
    out[file->pool[at]] = 0;
    return 1;
}

int om_cp_decode(const uint8_t *rec, uint32_t len, om_ch_file *file)
{
    uint32_t at = OM_CP_REC_HDR, i, j, sum = 0, on, n;
    int rc;
    memset(file, 0, sizeof *file);
    if ((rc = check_record(rec, len, &on, &n)) < 0)
        return rc == OM_E_CRC ? OM_E_CRC : OM_E_FIELD;
    file->master_addr = om_be32(rec + 4);
    file->master_value = om_be16(rec + 8);
    file->flags = rec[10];
    file->ncheats = rec[11];
    file->location = om_be32(rec + 12);
    file->ncodes = om_be16(rec + 16);
    file->cache4 = om_be16(rec + 18);
    for (i = 0; i < file->ncheats; i++) {
        om_ch_cheat *cheat = &file->cheat[i];
        uint32_t name_len = rec[at + 2];
        cheat->flags = (uint8_t)(rec[at] & ~OM_CH_VAR);
        cheat->nvar = (rec[at] & OM_CH_VAR) ? 1u : 0u;      /* its count from the pool, below */
        memcpy(cheat->name, rec + at + 3, name_len);
        cheat->first = (uint16_t)sum;
        cheat->count = rec[at + 1];
        sum += cheat->count;
        at += 3 + name_len;
    }
    for (j = 0; j < sum; j++, at += 8)
        file->code[j] = code_at(rec + at);
    if (file->flags & OM_CP_G_VAR) {                      /* checked: walk the blocks for each one's place */
        uint32_t pool_at = 2, k, index_size;
        file->npool = om_be16(rec + at);
        memcpy(file->pool, rec + at + 2, file->npool);
        file->nlabels = om_be16(file->pool);
        for (k = 0; k < file->nlabels; k++)
            pool_at += 1u + file->pool[pool_at];
        index_size = index_bytes(file->nlabels);
        for (i = 0; i < file->ncheats; i++) {
            om_ch_cheat *cheat = &file->cheat[i];
            if (!cheat->nvar)
                continue;
            cheat->voff = (uint16_t)pool_at;
            cheat->nvar = file->pool[pool_at];
            pool_at += head_bytes(file->pool + pool_at,
                                  cheat->count) + cheat->nvar * variant_bytes(file->pool + pool_at, cheat->count,
                                                                      index_size);
        }
    }
    return OM_OK;
}

int om_cp_encode(const om_ch_file *file, uint8_t *out, uint32_t cap, uint32_t *n)
{
    uint32_t at = OM_CP_REC_HDR, i, j, sum = 0;
    int has_variants = 0;
    if (file->ncheats > OM_CH_MAX_CHEATS || file->ncodes > OM_CH_MAX_CODES)
        return OM_E_FIELD;
    for (i = 0; i < file->ncheats; i++) {
        const om_ch_cheat *cheat = &file->cheat[i];
        uint32_t name_len = (uint32_t)strlen(cheat->name);
        if (!name_ok((const uint8_t *)cheat->name, name_len) || cheat->count > 255 || cheat->first != sum ||
            (cheat->flags & OM_CH_VAR)
            || (cheat->count ? (cheat->flags & OM_CH_HEADER) != 0
                : (cheat->flags & (OM_CH_HEADER | OM_CH_ON)) != OM_CH_HEADER)
            || (cheat->nvar && ((cheat->flags & (OM_CH_HEADER | OM_CH_USER)) || !file->npool
                            || !om_ch_nticked(file, i) != !(cheat->flags & OM_CH_ON))))
            return OM_E_FIELD;
        if (at + 3 + name_len > cap)
            return OM_E_FULL;
        out[at] = (uint8_t)(cheat->flags | (cheat->nvar ? OM_CH_VAR : 0u));
        out[at + 1] = (uint8_t)cheat->count;
        out[at + 2] = (uint8_t)name_len;
        memcpy(out + at + 3, cheat->name, name_len);
        at += 3 + name_len;
        if (cheat->nvar)
            has_variants = 1;
        sum += cheat->count;
    }
    if (sum != file->ncodes)
        return OM_E_FIELD;
    if (at + 8 * sum + 3 + (has_variants ? 2u + file->npool : 0u) > cap)
        return OM_E_FULL;
    for (j = 0; j < sum; j++, at += 8) {
        om_put32(out + at, file->code[j].addr);
        om_put16(out + at + 4, file->code[j].value);
        out[at + 6] = file->code[j].cmd;
        out[at + 7] = 0;
    }
    if (has_variants) { /* version 3: the pool as read (only the ticks change) */
        om_put16(out + at, file->npool);
        memcpy(out + at + 2, file->pool, file->npool);
        at += 2u + file->npool;
    }
    while (at & 3)
        out[at++] = 0;
    if (at > OM_CP_MAX_REC)
        return OM_E_FULL;
    om_put32(out + 4, file->master_addr);
    om_put16(out + 8, file->master_value);
    out[10] = (uint8_t)((file->flags & ~OM_CP_G_VAR) | (has_variants ? OM_CP_G_VAR : 0u));
    out[11] = (uint8_t)file->ncheats;
    om_put32(out + 12, file->location);
    om_put16(out + 16, file->ncodes);
    om_put16(out + 18, file->cache4);
    om_put32(out, om_crc32(0, out + 4, at - 4));
    *n = at;
    return OM_OK;
}

uint32_t om_ch_enabled_codes(const om_ch_file *file, uint8_t out8[][8], uint32_t cap)
{
    uint32_t n = 0, i, j, v;
    for (i = 0; i < file->ncheats; i++) {
        const om_ch_cheat *cheat = &file->cheat[i];
        for (v = 0; v < (cheat->nvar ? cheat->nvar : 1u); v++) {
            if (cheat->nvar ? !om_ch_ticked(file, i, v) : !(cheat->flags & OM_CH_ON))
                continue;
            for (j = 0; j < cheat->count; j++) {
                om_ch_code code = om_ch_code_of(file, i, v, j);
                if (n >= cap)
                    return n;
                om_put32(out8[n], code.addr);
                om_put16(out8[n] + 4, code.value);
                out8[n][6] = code.cmd;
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
