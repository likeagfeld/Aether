/* menu/src/onart.h -- Aether Online's room covers. BSD-3-Clause. */
#ifndef OM_ONART_H
#define OM_ONART_H
#include <stdint.h>
#include "onui.h"
#define OM_ONART_N     8                    /* the rooms a list holds (ondraw.h OM_OD_ROOMS, sbc.h SB_MAX_ROOMS) */
#define OM_ONART_UNK   0xFFFEu              /* not resolved yet */
#define OM_ONART_NOART 0xFFFFu              /* art.h om_art_want_lib past any library: art shows nothing */
typedef struct {
    uint32_t row[OM_ONART_N];               /* the listed rooms' games, in row order */
    uint32_t id[OM_ONART_N];                /* each game once, */
    uint16_t lib[OM_ONART_N];               /* its entry + 1 (0: not on this card), or OM_ONART_UNK */
    uint8_t nrow, n;
} om_onart;
void om_onart_init(om_onart *a);
/* the rooms listed now (ids 0: no game); games already resolved keep their entry, new ones wait for a step */
void om_onart_rows(om_onart *a, const uint32_t *ids, uint8_t n);
/* resolves the first game still unknown (resolve: its entry, 0xFFFF none); 1 when it called resolve */
int om_onart_step(om_onart *a, uint16_t (*resolve)(uint32_t id, void *ctx), void *ctx);
uint16_t om_onart_row(const om_onart *a, int r);   /* row r's entry + 1; 0 none, not yet or no row */
/* the covers asked for with room r selected (-1: the New room row above row 0; past the rows: none): *want its entry + 1
 * (OM_ONART_NOART: no cover), near[] the rows above and below it (0: none) */
void om_onart_pick(const om_onart *a, int r, uint16_t *want, uint16_t near[2]);
void om_onart_cover(const om_onart *a, const om_onui *u, uint16_t room, uint16_t *want, uint16_t near[2]);
#endif
