/* menu/src/cheatvar.c -- a cheat's variants: which are ticked, their amounts, labels and codes. BSD-3-Clause. */
#include <string.h>
#include "cheatparts.h"
#include "om_fmt.h"

static const uint8_t k_amounts[OM_CH_AMOUNTS] = { 0, 1, 10, 50, 99 };   /* 0: the source's own value */

static uint32_t field_bytes(uint8_t mask)
{
    uint32_t address = (mask & OM_CV_A16) ? 2u : (mask & OM_CV_A32) ? 4u : 0u;
    return address + ((mask & OM_CV_VAL) ? 2u : 0u);
}

void cheat_open_block(cheat_block *out, const uint8_t *block, uint32_t codes, uint32_t n_labels)
{
    uint32_t j;
    out->n_variants = block[0];
    out->codes = codes;
    out->index_size = n_labels > 255u ? 2u : 1u;
    out->variant_size = out->index_size;
    out->masks = block + 2;
    for (j = 0; j < codes; j++) out->variant_size += field_bytes(out->masks[j]);
    out->ticks = out->masks + codes;
    out->variants = out->ticks + TICK_BYTES(out->n_variants);
    out->amounts = NULL;
    if (!(block[1] & OM_CK_AMOUNTS)) return;
    out->amounts = out->variants;
    out->variants += AMOUNT_BYTES(out->n_variants);
}

const uint8_t *cheat_block_end(const cheat_block *block)
{
    return block->variants + block->n_variants * block->variant_size;
}

uint32_t cheat_label_index(const cheat_block *block, uint32_t v)
{
    const uint8_t *variant = block->variants + v * block->variant_size;
    if (block->index_size == 2u) return om_be16(variant);
    return variant[0] == 0xFFu ? NO_LABEL : variant[0];
}

uint32_t cheat_amount(const uint8_t *amounts, uint32_t v) { return (amounts[v >> 1] >> (4u * (v & 1u))) & 15u; }

const uint8_t *cheat_variant_fields(const cheat_block *block, uint32_t v)
{
    return block->variants + v * block->variant_size + block->index_size;
}

om_ch_code cheat_variant_code(om_ch_code template, uint8_t mask, const uint8_t **fields)
{
    om_ch_code code = template;
    if (mask & OM_CV_A16) { code.addr = (code.addr & 0xFFFF0000u) | om_be16(*fields); *fields += 2; }
    else if (mask & OM_CV_A32) { code.addr = om_be32(*fields); *fields += 4; }
    if (mask & OM_CV_VAL) { code.value = om_be16(*fields); *fields += 2; }
    return code;
}

/* the variant cheat i when it has a variant v, else NULL */
static const om_ch_cheat *cheat_with(const om_ch_file *file, uint32_t i, uint32_t v)
{
    return i < file->ncheats && v < file->cheat[i].nvar ? &file->cheat[i] : NULL;
}

static void open_cheat(cheat_block *out, const om_ch_file *file, const om_ch_cheat *cheat)
{
    cheat_open_block(out, file->pool + cheat->voff, cheat->count, file->nlabels);
}

static uint32_t ticks_at(const om_ch_cheat *cheat) { return cheat->voff + 2u + cheat->count; }
static uint32_t amounts_at(const om_ch_cheat *cheat) { return ticks_at(cheat) + TICK_BYTES(cheat->nvar); }

int om_ch_ticked(const om_ch_file *file, uint32_t i, uint32_t v)
{
    const om_ch_cheat *cheat = cheat_with(file, i, v);
    return cheat ? (file->pool[ticks_at(cheat) + (v >> 3)] >> (v & 7u)) & 1u : 0;
}

uint32_t om_ch_nticked(const om_ch_file *file, uint32_t i)
{
    uint32_t v, n = 0;
    for (v = 0; i < file->ncheats && v < file->cheat[i].nvar; v++) n += (uint32_t)om_ch_ticked(file, i, v);
    return n;
}

int om_ch_tick(om_ch_file *file, uint32_t i, uint32_t v, int on)
{
    uint8_t *ticks, bit = (uint8_t)(1u << (v & 7u));
    if (!cheat_with(file, i, v)) return OM_E_FIELD;
    ticks = file->pool + ticks_at(&file->cheat[i]) + (v >> 3);
    if (on) *ticks |= bit; else *ticks &= (uint8_t)~bit;
    if (om_ch_nticked(file, i)) file->cheat[i].flags |= OM_CH_ON;
    else file->cheat[i].flags &= (uint8_t)~OM_CH_ON;
    return OM_OK;
}

int om_ch_has_amounts(const om_ch_file *file, uint32_t i)
{
    return i < file->ncheats && file->cheat[i].nvar && (file->pool[file->cheat[i].voff + 1u] & OM_CK_AMOUNTS) != 0;
}

uint32_t om_ch_amount(const om_ch_file *file, uint32_t i, uint32_t v)
{
    if (!om_ch_has_amounts(file, i) || v >= file->cheat[i].nvar) return 0;
    return cheat_amount(file->pool + amounts_at(&file->cheat[i]), v);
}

static void set_amount(om_ch_file *file, uint32_t i, uint32_t v, uint32_t amount)
{
    uint8_t *nibbles = file->pool + amounts_at(&file->cheat[i]) + (v >> 1);
    uint32_t shift = 4u * (v & 1u);
    *nibbles = (uint8_t)((*nibbles & ~(15u << shift)) | (amount << shift));
}

uint16_t om_ch_amount_value(const om_ch_file *file, uint32_t i, uint32_t v)
{
    const om_ch_cheat *cheat = cheat_with(file, i, v);
    uint32_t amount = om_ch_amount(file, i, v), most;
    cheat_block block;
    const uint8_t *fields;
    om_ch_code code;
    if (!cheat) return 0;
    open_cheat(&block, file, cheat);
    fields = cheat_variant_fields(&block, v);
    code = cheat_variant_code(file->code[cheat->first], block.masks[0], &fields);
    if (!amount) return code.value;
    most = code.cmd == 0x03u ? 0xFFu : 0xFFFFu;         /* command 03 writes one byte */
    return (uint16_t)(k_amounts[amount] > most ? most : k_amounts[amount]);
}

/* the choices in order of the value they write; one the same as the source's is left out. The amount is changed */
static uint32_t sort_choices(om_ch_file *file, uint32_t i, uint32_t v, uint8_t choice[OM_CH_AMOUNTS])
{
    uint16_t value[OM_CH_AMOUNTS], own_value = 0;
    uint32_t n = 0, amount, at;
    for (amount = 0; amount < OM_CH_AMOUNTS; amount++) {
        uint16_t written;
        set_amount(file, i, v, amount);
        written = om_ch_amount_value(file, i, v);
        if (!amount) own_value = written;
        else if (written == own_value) continue;
        for (at = n; at && value[at - 1] > written; at--) { value[at] = value[at - 1]; choice[at] = choice[at - 1]; }
        value[at] = written;
        choice[at] = (uint8_t)amount;
        n++;
    }
    return n;
}

int om_ch_amount_step(om_ch_file *file, uint32_t i, uint32_t v, int dir)
{
    uint8_t choice[OM_CH_AMOUNTS];
    uint32_t n, k, amount, own_at = 0, at = OM_CH_AMOUNTS;
    if (!om_ch_has_amounts(file, i) || v >= file->cheat[i].nvar) return OM_E_FIELD;
    amount = om_ch_amount(file, i, v);
    n = sort_choices(file, i, v, choice);
    for (k = 0; k < n; k++) {
        if (choice[k] == 0u) own_at = k;
        if (choice[k] == amount) at = k;
    }
    if (at == OM_CH_AMOUNTS) at = own_at;               /* left out: shown as the source's */
    at = dir > 0 ? (at + 1u) % n : (at + n - 1u) % n;
    set_amount(file, i, v, choice[at]);
    return OM_OK;
}

om_ch_code om_ch_code_of(const om_ch_file *file, uint32_t i, uint32_t v, uint32_t j)
{
    const om_ch_code none = { 0, 0, 0 };                /* om_chk_code_ok refuses an address of 0 */
    const om_ch_cheat *cheat;
    const uint8_t *fields;
    cheat_block block;
    om_ch_code code;
    uint32_t k;
    if (i >= file->ncheats || j >= file->cheat[i].count) return none;
    code = file->code[file->cheat[i].first + j];
    if (!(cheat = cheat_with(file, i, v))) return code;
    open_cheat(&block, file, cheat);
    fields = cheat_variant_fields(&block, v);
    for (k = 0; k <= j; k++) code = cheat_variant_code(file->code[cheat->first + k], block.masks[k], &fields);
    if (block.amounts) code.value = om_ch_amount_value(file, i, v);
    return code;
}

int om_ch_label(const om_ch_file *file, uint32_t i, uint32_t v, char out[OM_CH_MAX_NAME + 1])
{
    const om_ch_cheat *cheat = cheat_with(file, i, v);
    cheat_block block;
    uint32_t label, at = 2, k, len;
    out[0] = 0;
    if (!cheat) return 0;
    open_cheat(&block, file, cheat);
    label = cheat_label_index(&block, v);
    if (label == NO_LABEL || label >= file->nlabels) return 0;
    for (k = 0; k < label; k++) at += 1u + file->pool[at];
    if (at >= file->npool) return 0;
    len = file->pool[at];
    if (len > OM_CH_MAX_NAME || at + 1u + len > file->npool) return 0;
    memcpy(out, file->pool + at + 1, len);
    out[len] = 0;
    return 1;
}
