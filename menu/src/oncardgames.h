/* menu/src/oncardgames.h -- the games on a player's card, as many as the list shows round the cursor. BSD-3-Clause. */
#ifndef OM_ONCARDGAMES_H
#define OM_ONCARDGAMES_H
#include "onui.h"

#define OM_CG_SHOWN  5                  /* rows the card shows at most */
#define OM_CG_BEHIND 32                 /* kept from this many before the cursor's row, */
#define OM_CG_KEPT   64                 /* this many in all: every online game there is today */
#define OM_CG_PAGE   4                  /* the fewest the helper's page holds (24-letter titles) */
enum { OM_CG_THEIRS, OM_CG_SHARED, OM_CG_OTHER_DISC };   /* OTHER_DISC: you have that game on another disc */
enum { OM_CG_UNTOLD, OM_CG_READING, OM_CG_READ };   /* UNTOLD: the helper tells no player's games */
typedef struct {
    uint8_t peer, state, gen, total;    /* peer: whose, 0 none */
    struct { uint8_t at, who; char title[25]; } row[OM_CG_KEPT];   /* at: the game's place in the list + 1, 0 none; who: OM_CG_* */
} om_cardgames;

int om_cardgames_cursor(const om_cardgames *games, const om_onui *ui);   /* the game under the cursor, 0 above them */
int om_cardgames_slot(const om_cardgames *games, int i);                 /* row[] of game i, -1: not read */
int om_cardgames_wanted(const om_cardgames *games, int cursor);          /* the game to read on from, -1: none */
void om_cardgames_keep(om_cardgames *games, int cursor, int i, const char *title, uint8_t who);
#endif
