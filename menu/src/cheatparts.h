/* menu/src/cheatparts.h -- what the readers of CHEATS.PAK (cheatpak.h) share: a record's check and the layout of a
 * variant cheat's block in its pool. BSD-3-Clause. */
#ifndef OM_CHEATPARTS_H
#define OM_CHEATPARTS_H
#include "cheatpak.h"

/* cheatrec.c. *on, *total: the cheats that are on, and all but labels and required ones */
int cheat_check_record(const uint8_t *rec, uint32_t len, uint32_t *on, uint32_t *total);

/* cheatvar.c. A block: the variants' count, OM_CK_*, a mask for each code (OM_CV_*), a bit a variant (ticked), with
 * OM_CK_AMOUNTS a nibble a variant, then the variants: each a label index and what its codes have of their own */
#define TICK_BYTES(n_variants)   (((uint32_t)(n_variants) + 7u) >> 3)
#define AMOUNT_BYTES(n_variants) (((uint32_t)(n_variants) + 1u) >> 1)
uint32_t cheat_index_bytes(uint32_t n_labels);
uint32_t cheat_head_bytes(const uint8_t *block, uint32_t codes);            /* the block's bytes before its variants */
uint32_t cheat_variant_bytes(const uint8_t *block, uint32_t codes, uint32_t index_size);
uint32_t cheat_label_index(const uint8_t *variant, uint32_t index_size);    /* 0xFFFF: no label */
/* a variant's code: the template's with what the mask takes from *at, which moves on */
om_ch_code cheat_variant_code(om_ch_code code, uint8_t mask, const uint8_t **at);
#endif
