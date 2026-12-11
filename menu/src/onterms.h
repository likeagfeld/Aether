/* menu/src/onterms.h -- Aether Online. BSD-3-Clause. */
#ifndef OM_ONTERMS_H
#define OM_ONTERMS_H
#include <stdint.h>
#define OM_TERMS_WIN  4                     /* the terms list shows four at a time */
#define OM_TERMS_LINE 64                    /* a line kept (the longest is 61) */
#define OM_TERMS_MISSING "Update your card for the terms (TERMS.TXT)."
typedef struct { const char *term, *line; } om_term;
uint8_t om_term_count(void);
/* its line if read ("" until then, which asks for it: om_terms_want); valid until the next call */
const om_term *om_term_at(uint8_t i);
const char *om_term_line(const char *term);
/* the first term the window should hold (-1: it holds what was asked) */
int om_terms_want(void);
/* the window from term first: rd(off, dst, len) as onglue.h's om_idx_read_fn; 0, or -1 (no file or a read failed:
 * every line then says OM_TERMS_MISSING) */
int om_terms_load(int (*rd)(uint32_t off, void *dst, uint32_t len), uint32_t size, uint8_t first);
#endif
