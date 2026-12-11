/* menu/src/discset.h -- multi-disc sets at launch. BSD-3-Clause. */
#ifndef OM_DISCSET_H
#define OM_DISCSET_H
#include <stdint.h>
#include "libidx.h"
#include "handoff.h"

#define OM_LIB_ALT        4u                               /* an alternate image of its disc number */
#define OM_LIB_SET(flags) ((uint16_t)((flags) >> 4))       /* the set id, 0 = none */

uint32_t om_discset_lead(const om_libidx *l, uint32_t idx);

/* Returns the disc count (2..9), or 0 when idx is in no set of 2 or more, or the paths do not fit (h is
 * then unchanged: one disc). */
uint32_t om_discset_fill(om_handoff *h, const om_libidx *l, uint32_t idx);

/* An image with a disc byte of 0 or over 9 is never hidden (the hand-off cannot take it). */
enum { OM_DS_NONE = 0, OM_DS_ROW = 1, OM_DS_HIDE = 2, OM_DS_FOLD = 3 };   /* FOLD: libsort.h's, never om_discset_mark's */
#define OM_DS_OPTS 16u                                     /* the Disc row's choices kept (9 discs and alternates) */
/* the marks, 2 bits an entry (4 a byte) */
uint32_t om_ds_get(const uint8_t *m, uint32_t i);
void om_ds_put(uint8_t *m, uint32_t i, uint32_t v);
uint16_t om_discset_id(const om_libidx *l, uint32_t idx); /* idx's set id (flags bits 4-15), 0 = none */
/* mark (om_ds_get / om_ds_put, (l->count + 3) / 4 bytes): OM_DS_NONE, ROW or HIDE for every entry. One pass a set:
 * entries x sets, once a card load. */
void om_discset_mark(const om_libidx *l, uint8_t *mark);
/* idx's set's row (idx itself when idx is not hidden) */
uint32_t om_discset_row(const om_libidx *l, uint32_t idx);
uint32_t om_discset_opts(const om_libidx *l, uint32_t idx, uint16_t *opt, uint32_t cap, uint32_t *ndisc);
/* the games on the card, a set counted once (the start-up screen's "N games"): the entries not hidden */
uint32_t om_discset_games(const om_libidx *l);
uint32_t om_discset_cut(const char *s, uint32_t n);
#define OM_DS_PILL_W(digit_w, word_w) (3 + (digit_w) + 3 + (word_w) + 3)
static inline int om_ds_name_box(int bw, int name_w, int pill_w)
{
    return name_w + 4 + pill_w <= bw ? bw : bw - 4 - pill_w;
}
#endif
