/* menu/src/cheatrec.c -- a game's record in CHEATS.PAK: checked, read and written. The checks' order is
 * tools/omsat/cheatpak.py's. BSD-3-Clause. */
#include <string.h>
#include "cheatparts.h"
#include "om_fmt.h"

static int name_ok(const uint8_t *name, uint32_t len)
{
    if (len < 1 || len > OM_CH_MAX_NAME)
        return 0;
    while (len--)
        if (name[len] < 0x20 || name[len] > 0x7E)
            return 0;
    return 1;
}

static om_ch_code code_at(const uint8_t *p)
{
    om_ch_code code;
    code.addr = om_be32(p);
    code.value = om_be16(p + 4);
    code.cmd = p[6];
    return code;
}

int cheat_check_record(const uint8_t *rec, uint32_t len, uint32_t *on, uint32_t *n)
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
        index_size = cheat_index_bytes(n_labels);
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
            size = cheat_variant_bytes(pool + pool_at, c, index_size);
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
            variants = pool + pool_at + cheat_head_bytes(pool + pool_at, c);
            if (n_variants * size > pool_len - (pool_at + cheat_head_bytes(pool + pool_at, c)))
                return OM_E_FIELD;
            for (k = 0; k < n_variants; k++) {
                uint32_t label = cheat_label_index(variants + k * size, index_size);
                if (label != 0xFFFFu && label >= n_labels)
                    return OM_E_FIELD;
            }
            {   /* the code table is the first variant's (the template) */
                const uint8_t *first = variants + index_size;
                for (j = 0; j < c; j++) {
                    om_ch_code code = code_at(rec + codes_at + 8u * (first_code + j)), varied = cheat_variant_code(code,
                                                                      pool[pool_at + 2u + j], &first);
                    if (varied.addr != code.addr || varied.value != code.value)
                        return OM_E_FIELD;
                }
            }
            pool_at += cheat_head_bytes(pool + pool_at, c) + n_variants * size;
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
    return cheat_check_record(rec, len, on, n);
}

int om_cp_decode(const uint8_t *rec, uint32_t len, om_ch_file *file)
{
    uint32_t at = OM_CP_REC_HDR, i, j, sum = 0, on, n;
    int rc;
    memset(file, 0, sizeof *file);
    if ((rc = cheat_check_record(rec, len, &on, &n)) < 0)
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
        index_size = cheat_index_bytes(file->nlabels);
        for (i = 0; i < file->ncheats; i++) {
            om_ch_cheat *cheat = &file->cheat[i];
            if (!cheat->nvar)
                continue;
            cheat->voff = (uint16_t)pool_at;
            cheat->nvar = file->pool[pool_at];
            pool_at += cheat_head_bytes(file->pool + pool_at,
                                  cheat->count) + cheat->nvar * cheat_variant_bytes(file->pool + pool_at, cheat->count,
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
