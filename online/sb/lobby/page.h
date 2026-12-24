/* lobby/page.h - what the lobby disc's own pages show (SB_LOBBY_DISC): lobby/rows.h fills it from the panel's rows,
 * lobby/pages.h draws it. Included by panel.h. */
#ifndef LOBBY_PAGE_H
#define LOBBY_PAGE_H

/* PANEL: a title, its lines and rows; PEOPLE: players, two lines each; CARD: one player; DIALOG: a question. */
enum { LP_PANEL, LP_PEOPLE, LP_CARD, LP_DIALOG };
enum { LP_OFFLINE, LP_ONLINE, LP_ROOM };                       /* the status chip */
enum { LP_NO_MARK, LP_PLAYER, LP_GAME };                       /* a row's letter: none, a player's, a game's */
enum { LP_TAG_PLAIN, LP_TAG_FREE, LP_TAG_PLAYING };

#define LP_ROWS 7
#define LP_BOTTOM 190                                          /* the last line a row may use */
#define LP_PANEL_Y(lines) (75 + 12 * (lines))                  /* a PANEL's first row, under its title's lines */
#define LP_PEOPLE_Y 53
#define LP_CARD_Y 98
#define LP_TALL 22                                             /* a row with a second line */
#define LP_SHORT 16

typedef struct {
    char    a[PANEL_ROW_W + 1], b[48], val[16], tag[16];
    uint8_t mark, tone, grey, on;
} panel_lprow_t;

typedef struct {
    uint8_t       kind, chip, online, warn, n_line, n, top, total, n_opt, sel, n_hint;
    uint16_t      ping;
    const char*   crumb;
    const char*   game;                                        /* LP_ROOM's chip */
    char          title[PANEL_CAPTION_MAX], line[2][64], sub[24];
    panel_lprow_t row[LP_ROWS];
    const char*   opt[4];
    panel_hint_t  hint[3];
} panel_lpage_t;

/* the whole-screen lobby's own part here: each room's game, and the join choice's lines */
typedef struct {
    char game[8][28];                                          /* PANEL_LL_ROOMS */
    char host[40], who[64], note[PANEL_ROW_W + 1], sub[4][PANEL_ROW_W + 1];
} panel_lldisc_t;

enum { PANEL_LDL_START = 8 };                                  /* the room's dialog while the consoles load */
#define PANEL_NO_GAME "No game yet"

#endif
