/* menu/src/cheatrec.c -- a game's record in CHEATS.PAK: checked, read and written. BSD-3-Clause. */
#include <string.h>
#include "cheatparts.h"
#include "om_fmt.h"

static int name_ok(const uint8_t *name, uint32_t len)
{
    if (len < 1 || len > OM_CH_MAX_NAME) return 0;
    while (len--) if (name[len] < 0x20 || name[len] > 0x7E) return 0;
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

/* --- the check: each step 1, or 0 when the record is not as written by tools/omsat/cheatpak.py --- */

typedef struct {
    const uint8_t *rec;
    uint32_t len, n_cheats, n_codes, codes_at, end;     /* end: of what has been checked */
    int has_variants;
    uint8_t counts[OM_CH_MAX_CHEATS], flags[OM_CH_MAX_CHEATS];
} record_check;

static int flags_ok(uint8_t flags, uint8_t codes, uint8_t record_flags)
{   /* a label row has no codes and is never on */
    if (codes ? (flags & OM_CH_HEADER) != 0 : (flags & (OM_CH_HEADER | OM_CH_ON)) != OM_CH_HEADER) return 0;
    return !(flags & OM_CH_VAR) || ((record_flags & OM_CP_G_VAR) && !(flags & (OM_CH_HEADER | OM_CH_USER)));
}

static int check_cheats(record_check *check, uint32_t *on, uint32_t *total)
{
    const uint8_t *rec = check->rec;
    uint32_t i, at = check->end, name_len, len = check->len;
    for (i = 0; i < check->n_cheats; i++, at += 3 + name_len) {
        uint8_t flags, codes;
        if (at + 3 > len || at + 3 + (name_len = rec[at + 2]) > len || !name_ok(rec + at + 3, name_len)) return 0;
        flags = check->flags[i] = rec[at];
        codes = check->counts[i] = rec[at + 1];
        if (!flags_ok(flags, codes, rec[10])) return 0;
        if (flags & OM_CH_VAR) check->has_variants = 1;
        check->n_codes += codes;
        if (flags & (OM_CH_HEADER | OM_CH_REQ)) continue;
        ++*total;
        if (flags & OM_CH_ON) ++*on;
    }
    check->codes_at = at;
    check->end = at + 8u * check->n_codes;
    return check->n_codes == om_be16(rec + 16) && check->end <= len;
}

static int check_masks(const uint8_t *masks, uint32_t n)
{
    uint32_t i;
    for (i = 0; i < n; i++) if ((masks[i] & ~7u) || (masks[i] & 3u) == 3u) return 0;
    return 1;
}

static int check_ticks(const cheat_block *block, int is_on)
{   /* on is "a variant ticked"; no tick past the variants */
    uint32_t bytes = TICK_BYTES(block->n_variants), spare = block->n_variants & 7u, any = 0, i;
    for (i = 0; i < bytes; i++) any |= block->ticks[i];
    if (spare && (block->ticks[bytes - 1u] >> spare)) return 0;
    return !any == !is_on;
}

static int check_amounts(const cheat_block *block, const uint8_t *code)
{   /* one code of command 01 or 03; the spare nibble 0 */
    uint32_t v;
    if (block->codes != 1u || (code[6] != 0x01u && code[6] != 0x03u)) return 0;
    for (v = 0; v < block->n_variants; v++) if (cheat_amount(block->amounts, v) >= OM_CH_AMOUNTS) return 0;
    return !(block->n_variants & 1u) || cheat_amount(block->amounts, block->n_variants) == 0;
}

static int check_template(const cheat_block *block, const uint8_t *codes)
{   /* the code table has the first variant's codes */
    const uint8_t *fields = cheat_variant_fields(block, 0);
    uint32_t j;
    for (j = 0; j < block->codes; j++) {
        om_ch_code template = code_at(codes + 8u * j), first = cheat_variant_code(template, block->masks[j], &fields);
        if (first.addr != template.addr || first.value != template.value) return 0;
    }
    return 1;
}

/* a variant cheat's block, room bytes left in the pool; its size, 0 when it is not right */
static uint32_t check_block(const uint8_t *start, uint32_t room, uint32_t n_codes, uint32_t n_labels, int is_on,
                            const uint8_t *codes)
{
    cheat_block block;
    uint32_t v;
    if (2u + n_codes > room || start[0] < 2u || (start[1] & (uint8_t)~OM_CK_AMOUNTS)) return 0;
    if (!check_masks(start + 2, n_codes)) return 0;
    cheat_open_block(&block, start, n_codes, n_labels);
    if ((uint32_t)(block.ticks - start) + TICK_BYTES(block.n_variants) > room || !check_ticks(&block, is_on)) return 0;
    if ((uint32_t)(block.variants - start) > room || (block.amounts && !check_amounts(&block, codes))) return 0;
    if ((uint32_t)(cheat_block_end(&block) - start) > room) return 0;
    for (v = 0; v < block.n_variants; v++) {
        uint32_t label = cheat_label_index(&block, v);
        if (label != NO_LABEL && label >= n_labels) return 0;
    }
    return check_template(&block, codes) ? (uint32_t)(cheat_block_end(&block) - start) : 0;
}

/* the pool's labels; where its blocks start, 0 when they are not right */
static uint32_t check_labels(const uint8_t *pool, uint32_t len)
{
    uint32_t n = om_be16(pool), at = 2, name_len, i;
    if (n == NO_LABEL) return 0;
    for (i = 0; i < n; i++, at += 1u + name_len)
        if (at >= len || at + 1u + (name_len = pool[at]) > len || !name_ok(pool + at + 1, name_len)) return 0;
    return at;
}

static int check_pool(record_check *check)
{
    const uint8_t *pool = check->rec + check->end + 2, *codes = check->rec + check->codes_at;
    uint32_t len, at, i, size;
    if (!check->has_variants || check->end + 2u > check->len) return 0;
    len = om_be16(pool - 2);
    if (len < 2u || len > OM_CH_MAX_POOL || len > check->len - check->end - 2u) return 0;
    if (!(at = check_labels(pool, len))) return 0;
    for (i = 0; i < check->n_cheats; codes += 8u * check->counts[i], i++) {
        if (!(check->flags[i] & OM_CH_VAR)) continue;
        size = check_block(pool + at, len - at, check->counts[i], om_be16(pool), check->flags[i] & OM_CH_ON, codes);
        if (!size) return 0;
        at += size;
    }
    check->end += 2u + len;
    return at == len;
}

static int check_padding(const record_check *check)
{
    uint32_t at;
    if (check->len - check->end > 3) return 0;
    for (at = check->end; at < check->len; at++) if (check->rec[at]) return 0;
    return 1;
}

int cheat_check_record(const uint8_t *rec, uint32_t len, uint32_t *on, uint32_t *total)
{
    record_check check;
    *on = *total = 0;
    if (len < OM_CP_REC_HDR || (len & 3) || len > OM_CP_MAX_REC) return OM_E_FIELD;
    if (om_crc32(0, rec + 4, len - 4) != om_be32(rec)) return OM_E_CRC;
    check.rec = rec;
    check.len = len;
    check.n_cheats = rec[11];
    check.n_codes = 0;
    check.end = OM_CP_REC_HDR;
    check.has_variants = 0;
    if (check.n_cheats > OM_CH_MAX_CHEATS || om_be16(rec + 16) > OM_CH_MAX_CODES) return OM_E_FIELD;
    if (!check_cheats(&check, on, total)) return OM_E_FIELD;
    if ((rec[10] & OM_CP_G_VAR) ? !check_pool(&check) : check.has_variants) return OM_E_FIELD;
    return check_padding(&check) ? OM_OK : OM_E_FIELD;
}

int om_cp_count(const uint8_t *rec, uint32_t len, uint32_t *on, uint32_t *n)
{
    return cheat_check_record(rec, len, on, n);
}

/* --- reading --- */

static uint32_t read_cheats(om_ch_file *file, const uint8_t *rec)
{   /* where the codes start */
    uint32_t at = OM_CP_REC_HDR, first = 0, i;
    for (i = 0; i < file->ncheats; i++) {
        om_ch_cheat *cheat = &file->cheat[i];
        uint32_t name_len = rec[at + 2];
        cheat->flags = (uint8_t)(rec[at] & ~OM_CH_VAR);
        cheat->nvar = (rec[at] & OM_CH_VAR) ? 1u : 0u;  /* read_pool has the number */
        memcpy(cheat->name, rec + at + 3, name_len);
        cheat->first = (uint16_t)first;
        cheat->count = rec[at + 1];
        first += cheat->count;
        at += 3 + name_len;
    }
    return at;
}

static void read_pool(om_ch_file *file, const uint8_t *from)
{   /* the check has been over it: only each block's place */
    uint32_t at = 2, i;
    file->npool = om_be16(from);
    memcpy(file->pool, from + 2, file->npool);
    file->nlabels = om_be16(file->pool);
    for (i = 0; i < file->nlabels; i++) at += 1u + file->pool[at];
    for (i = 0; i < file->ncheats; i++) {
        om_ch_cheat *cheat = &file->cheat[i];
        cheat_block block;
        if (!cheat->nvar) continue;
        cheat_open_block(&block, file->pool + at, cheat->count, file->nlabels);
        cheat->voff = (uint16_t)at;
        cheat->nvar = (uint8_t)block.n_variants;
        at = (uint32_t)(cheat_block_end(&block) - file->pool);
    }
}

int om_cp_decode(const uint8_t *rec, uint32_t len, om_ch_file *file)
{
    uint32_t at, j, on, total;
    int rc;
    memset(file, 0, sizeof *file);
    if ((rc = cheat_check_record(rec, len, &on, &total)) < 0) return rc == OM_E_CRC ? OM_E_CRC : OM_E_FIELD;
    file->master_addr = om_be32(rec + 4);
    file->master_value = om_be16(rec + 8);
    file->flags = rec[10];
    file->ncheats = rec[11];
    file->location = om_be32(rec + 12);
    file->ncodes = om_be16(rec + 16);
    file->cache4 = om_be16(rec + 18);
    at = read_cheats(file, rec);
    for (j = 0; j < file->ncodes; j++, at += 8) file->code[j] = code_at(rec + at);
    if (file->flags & OM_CP_G_VAR) read_pool(file, rec + at);
    return OM_OK;
}

/* --- writing --- */

static int cheat_ok(const om_ch_file *file, uint32_t i, uint32_t first)
{
    const om_ch_cheat *cheat = &file->cheat[i];
    if (!name_ok((const uint8_t *)cheat->name, (uint32_t)strlen(cheat->name))) return 0;
    if (cheat->count > 255 || cheat->first != first || (cheat->flags & OM_CH_VAR)) return 0;
    if (!flags_ok(cheat->flags, (uint8_t)cheat->count, 0)) return 0;
    if (!cheat->nvar) return 1;
    return !(cheat->flags & (OM_CH_HEADER | OM_CH_USER)) && file->npool &&
           !om_ch_nticked(file, i) == !(cheat->flags & OM_CH_ON);
}

/* the cheats' rows, *at past them; *n_codes, *has_variants: what they have */
static int write_cheats(const om_ch_file *file, uint8_t *out, uint32_t cap, uint32_t *at, uint32_t *n_codes,
                        int *has_variants)
{
    uint32_t i;
    for (i = 0; i < file->ncheats; i++) {
        const om_ch_cheat *cheat = &file->cheat[i];
        uint32_t name_len = (uint32_t)strlen(cheat->name);
        uint8_t *row = out + *at;
        if (!cheat_ok(file, i, *n_codes)) return OM_E_FIELD;
        if (*at + 3 + name_len > cap) return OM_E_FULL;
        row[0] = (uint8_t)(cheat->flags | (cheat->nvar ? OM_CH_VAR : 0u));
        row[1] = (uint8_t)cheat->count;
        row[2] = (uint8_t)name_len;
        memcpy(row + 3, cheat->name, name_len);
        *at += 3 + name_len;
        *n_codes += cheat->count;
        if (cheat->nvar) *has_variants = 1;
    }
    return *n_codes == file->ncodes ? OM_OK : OM_E_FIELD;
}

static void write_header(const om_ch_file *file, int has_variants, uint8_t *out, uint32_t len)
{
    om_put32(out + 4, file->master_addr);
    om_put16(out + 8, file->master_value);
    out[10] = (uint8_t)((file->flags & ~OM_CP_G_VAR) | (has_variants ? OM_CP_G_VAR : 0u));
    out[11] = (uint8_t)file->ncheats;
    om_put32(out + 12, file->location);
    om_put16(out + 16, file->ncodes);
    om_put16(out + 18, file->cache4);
    om_put32(out, om_crc32(0, out + 4, len - 4));
}

int om_cp_encode(const om_ch_file *file, uint8_t *out, uint32_t cap, uint32_t *n)
{
    uint32_t at = OM_CP_REC_HDR, n_codes = 0, j;
    int has_variants = 0, rc;
    if (file->ncheats > OM_CH_MAX_CHEATS || file->ncodes > OM_CH_MAX_CODES) return OM_E_FIELD;
    if ((rc = write_cheats(file, out, cap, &at, &n_codes, &has_variants)) != OM_OK) return rc;
    if (at + 8 * n_codes + 3 + (has_variants ? 2u + file->npool : 0u) > cap) return OM_E_FULL;
    for (j = 0; j < n_codes; j++, at += 8) {
        om_put32(out + at, file->code[j].addr);
        om_put16(out + at + 4, file->code[j].value);
        out[at + 6] = file->code[j].cmd;
        out[at + 7] = 0;
    }
    if (has_variants) {                                 /* the pool as read: only its ticks and amounts change */
        om_put16(out + at, file->npool);
        memcpy(out + at + 2, file->pool, file->npool);
        at += 2u + file->npool;
    }
    while (at & 3) out[at++] = 0;
    if (at > OM_CP_MAX_REC) return OM_E_FULL;
    write_header(file, has_variants, out, at);
    *n = at;
    return OM_OK;
}
