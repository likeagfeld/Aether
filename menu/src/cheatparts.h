/* menu/src/cheatparts.h -- what the readers of CHEATS.PAK (cheatpak.h) share: a record's check and the layout of a
 * variant cheat's block in its pool. BSD-3-Clause. */
#ifndef OM_CHEATPARTS_H
#define OM_CHEATPARTS_H
#include "cheatpak.h"

#define NO_LABEL 0xFFFFu

/* cheatrec.c. *on, *total: the cheats that are on, and all but labels and required ones */
int cheat_check_record(const uint8_t *rec, uint32_t len, uint32_t *on, uint32_t *total);

/* cheatvar.c. A block: the variants' count, OM_CK_*, a mask for each code (OM_CV_*), a bit a variant (ticked), with
 * OM_CK_AMOUNTS a nibble a variant, then the variants: each a label index and what its codes have of their own */
#define TICK_BYTES(n_variants)   (((uint32_t)(n_variants) + 7u) >> 3)
#define AMOUNT_BYTES(n_variants) (((uint32_t)(n_variants) + 1u) >> 1)
typedef struct {
    uint32_t n_variants, codes, index_size, variant_size;
    const uint8_t *masks, *ticks, *amounts, *variants;  /* amounts: NULL when it has none */
} cheat_block;
void cheat_open_block(cheat_block *out, const uint8_t *block, uint32_t codes, uint32_t n_labels);   /* reads its head */
const uint8_t *cheat_block_end(const cheat_block *block);
uint32_t cheat_label_index(const cheat_block *block, uint32_t v);   /* NO_LABEL: none */
uint32_t cheat_amount(const uint8_t *amounts, uint32_t v);
const uint8_t *cheat_variant_fields(const cheat_block *block, uint32_t v);   /* what v's codes have of their own */
/* the template's code with what its mask takes from the fields; *fields moves on to the next code's */
om_ch_code cheat_variant_code(om_ch_code template, uint8_t mask, const uint8_t **fields);
#endif
