/* menu/src/discset.h -- multi-disc sets at launch (contract/SPEC.md §5.4 flags bits 2 and 4-15, written by the PC card
 * builders: tools/omsat/discsets.py). The launch reads them in one pass over the loaded LIBRARY.IDX; the list (2026-11-27,
 * one row a game) marks them once a card load into the sort context's byte table (libsort.h). BSD-3-Clause. */
#ifndef OM_DISCSET_H
#define OM_DISCSET_H
#include <stdint.h>
#include "libidx.h"
#include "handoff.h"

#define OM_LIB_ALT        4u                               /* an alternate image of its disc number */
#define OM_LIB_SET(flags) ((uint16_t)((flags) >> 4))       /* the set id, 0 = none */

/* The set's lead image, whose IP.BIN names the game (its saves, PERGAME.INI section, cheats): the lowest disc number
 * of idx's set -- idx itself when idx has that number, else that disc's primary. idx when idx is in no set. */
uint32_t om_discset_lead(const om_libidx *l, uint32_t idx);

/* Puts idx's set into a filled, valid block h (om_handoff_fill2): for each disc number 1..9 present, idx when it has
 * that number, else the primary; dir becomes their common parent folder ("/" + the longest common folder prefix),
 * image idx's path from it, discs[] every disc's path from it, cur idx's place; the CRC is redone. Returns the disc
 * count (2..9), or 0 when idx is in no set of 2 or more, or the paths do not fit (h is then unchanged: one disc). */
uint32_t om_discset_fill(om_handoff *h, const om_libidx *l, uint32_t idx);

/* 2026-11-27 (one row a multi-disc game). A set of 2 or more disc numbers is listed as one row: its lowest disc
 * number's primary (the "row"). Its other images with a disc number 1..9 -- the other discs, the alternates, a second
 * image of a number -- are hidden from the lists; om_discset_fill takes any of them (each is in its own picks). An image
 * with a disc byte of 0 or over 9 is never hidden (the hand-off cannot take it). */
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
/* idx's set's images a launch can start, for the Launch Options Disc row: disc numbers 1..9 in order, each number's
 * primary first, then its other images in LIBRARY.IDX order; at most cap. Returns the count, 0 when idx is in no set of
 * 2 or more; *ndisc (may be NULL) the set's disc count (the numbers with a primary, as om_discset_fill counts). */
uint32_t om_discset_opts(const om_libidx *l, uint32_t idx, uint16_t *opt, uint32_t cap, uint32_t *ndisc);
/* the games on the card, a set counted once (the start-up screen's "N games"): the entries not hidden */
uint32_t om_discset_games(const om_libidx *l);
/* A set row's name (the lead disc's folder or file name, n bytes) with its disc suffix cut: the length up to its first
 * disc token (discsets.py's words "disc", "disk", "cd" with 1-2 digits or 1-4 of I V X; not its "_<n>.<ext>"), less
 * the spaces and ( [ - _ , before it. n when there is no token or nothing would be left. */
uint32_t om_discset_cut(const char *s, uint32_t n);
/* A set row's "N discs" pill in the list (folders.c): 3 px pads, the digit, 3 px, the word, digit_w / word_w their
 * widths in the small face; and the box a name of name_w px is cut and marqueed in, in a row title box of bw px with
 * the pill at its right (a 4 px gap), -1 when the pill is not drawn. 2026-11-29 (hardware: only Policenauts, 61 px,
 * had its pill; a set row's name may be 90 px beside it): the pill is always drawn; a longer name is fade-cut before
 * it and marquees there when selected, never abbreviated (addendum 3), and the info line starts "Disc n/N". */
#define OM_DS_PILL_W(digit_w, word_w) (3 + (digit_w) + 3 + (word_w) + 3)
static inline int om_ds_name_box(int bw, int name_w, int pill_w)
{
    return name_w + 4 + pill_w <= bw ? bw : bw - 4 - pill_w;
}
#endif
