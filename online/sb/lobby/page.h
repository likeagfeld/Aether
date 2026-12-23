/* lobby/page.h - what the lobby disc's own pages show (SB_LOBBY_DISC): lobby/rows.h fills it from the panel's rows,
 * lobby/pages.h draws it. Included by panel.h. */
#ifndef LOBBY_PAGE_H
#define LOBBY_PAGE_H

/* the whole-screen lobby's own part here: each room's game, and the join choice's lines */
typedef struct {
    char game[8][28];                                          /* PANEL_LL_ROOMS */
    char host[40], who[64], note[PANEL_ROW_W + 1], sub[4][PANEL_ROW_W + 1];
} panel_lldisc_t;

enum { PANEL_LDL_START = 8 };                                  /* the room's dialog while the consoles load */
#define PANEL_NO_GAME "No game yet"

#endif
