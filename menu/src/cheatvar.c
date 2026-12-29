/* menu/src/cheatvar.c -- a cheat's variants: which are ticked, their amounts, labels and codes. BSD-3-Clause. */
#include <string.h>
#include "cheatparts.h"
#include "om_fmt.h"

static const uint8_t k_amounts[OM_CH_AMOUNTS] = { 0, 1, 10, 50, 99 };   /* 0: the source's own value */

static uint32_t field_bytes(uint8_t m) { return ((m & OM_CV_A16) ? 2u : (m & OM_CV_A32) ? 4u : 0u) + ((m & OM_CV_VAL)
                                                                      ? 2u : 0u); }

uint32_t cheat_index_bytes(uint32_t nlabels) { return nlabels > 255u ? 2u : 1u; }

/* one variant's bytes, from the block's masks (blk at its nvar byte, n codes) */
uint32_t cheat_variant_bytes(const uint8_t *block, uint32_t codes, uint32_t index_size)
{
    uint32_t bytes = index_size, j;
    for (j = 0; j < codes; j++) bytes += field_bytes(block[2u + j]);
    return bytes;
}

/* the block's bytes before its variants: nvar, kind, the masks, the ticks, the amounts */
uint32_t cheat_head_bytes(const uint8_t *block, uint32_t codes)
{
    return 2u + codes + TICK_BYTES(block[0]) + ((block[1] & OM_CK_AMOUNTS) ? AMOUNT_BYTES(block[0]) : 0u);
}

uint32_t cheat_label_index(const uint8_t *variant, uint32_t index_size)
{
    return index_size == 2u ? om_be16(variant) : (variant[0] == 0xFFu ? 0xFFFFu : variant[0]);
}

/* code j of a variant (vb its bytes past the label index) over the template code t */
om_ch_code cheat_variant_code(om_ch_code code, uint8_t mask, const uint8_t **at)
{
    if (mask & OM_CV_A16) { code.addr = (code.addr & 0xFFFF0000u) | om_be16(*at); *at += 2; }
    else if (mask & OM_CV_A32) { code.addr = om_be32(*at); *at += 4; }
    if (mask & OM_CV_VAL) { code.value = om_be16(*at); *at += 2; }
    return code;
}

/* a decoded variant cheat's pieces (its block in f->pool) */
static const uint8_t *ticks_of(const om_ch_file *file,
                               const om_ch_cheat *cheat) { return file->pool + cheat->voff + 2u + cheat->count; }

static const uint8_t *variant_at(const om_ch_file *file, const om_ch_cheat *cheat, uint32_t variant)
{
    return file->pool + cheat->voff + cheat_head_bytes(file->pool + cheat->voff, cheat->count)
           + variant * cheat_variant_bytes(file->pool + cheat->voff, cheat->count, cheat_index_bytes(file->nlabels));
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
        const uint8_t *fields_at = variant_at(file, cheat, v) + cheat_index_bytes(file->nlabels);
        code = cheat_variant_code(file->code[cheat->first], file->pool[cheat->voff + 2u], &fields_at);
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
    fields_at = variant_at(file, cheat, v) + cheat_index_bytes(file->nlabels);
    for (k = 0; k <= j; k++) {
        om_ch_code varied = cheat_variant_code(file->code[cheat->first + k], file->pool[cheat->voff + 2u + k], &fields_at);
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
    if ((label = cheat_label_index(variant_at(file, cheat, v), cheat_index_bytes(file->nlabels))) == 0xFFFFu ||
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
