/* menu/src/onui.h -- Aether Online: the screens as a portable state machine (canvas F1-F11 + Glossary): which screen
 * shows, what is highlighted, the open dialog, and what each press does, driven by onroom / onver / onsess / onterms
 * and the link's events. The view draws it (no drawing here). BSD-3-Clause. */
#ifndef OM_ONUI_H
#define OM_ONUI_H
#include <stdint.h>
#include "onroom.h"
#include "onsess.h"
#include "onlink.h"

enum { OM_SC_LIBRARY, OM_SC_CONNECT, OM_SC_NAME, OM_SC_LOBBY, OM_SC_PLAYERS, OM_SC_PLAYER, OM_SC_ROOMS,
       OM_SC_PICK_GAME, OM_SC_ROOM_SETTINGS, OM_SC_ROOM, OM_SC_SETTINGS,
       OM_SC_TERMS, OM_SC_CHANGE_GAME };   /* CHANGE_GAME: the host's, in the library as PICK_GAME (onnet.c) */
enum { OM_DL_NONE, OM_DL_GO_ONLINE, OM_DL_DISCONNECT, OM_DL_DISCONNECT_TO_PLAY, OM_DL_INVITE, OM_DL_JOIN,
       OM_DL_CANT_JOIN, OM_DL_LEAVE_ROOM, OM_DL_HELP, OM_DL_NAME_TAKEN, OM_DL_RECONNECT_FAILED,
       OM_DL_ROOM_ACT, OM_DL_CONNTEST, OM_DL_NAME_OK, OM_DL_COUNT, OM_DL_JOINQ, OM_DL_REJOIN };
/* JOINQ: A on a room: Play, Watch, Cancel (dl_sel); NAME_OK: "Use GARY?" (Yes / Edit), A in the name editor; COUNT: the
 * room's start counting down; REJOIN: a redial found us in a room */
enum { OM_PK_A = 1, OM_PK_B = 2, OM_PK_C = 4, OM_PK_X = 8, OM_PK_Y = 16, OM_PK_Z = 32, OM_PK_R = 64,
       OM_PK_ST = 128, OM_PK_UP = 256, OM_PK_DOWN = 512, OM_PK_LEFT = 1024, OM_PK_RIGHT = 2048 };
#define OM_ONUI_BLANK ' '                  /* the name editor's empty place: trailing ones are dropped, inner ones refused */
#define OM_ONUI_SET_ROWS 6                 /* Online settings: at start, name, invites, connection test, terms, Disconnect */

/* what the highlighted row is (the view, ondraw.c om_ondraw_hl, sets it before each press and draw): the Lobby's and
 * the Rooms list's Create row or a room, a player, the classic games row; id is the link's (a room's handle, a
 * player's peer idx), flags a room's OM_ODR_* or a player's OM_ODP_* place, name its host or the player */
enum { OM_HL_NONE, OM_HL_CREATE, OM_HL_ROOM, OM_HL_PEER, OM_HL_CLASSIC };
typedef struct { uint8_t kind, id, flags; char name[OM_NAME_MAX + 1]; } om_onhl;
enum { OM_HLF_PLAYING = 1, OM_HLF_PRIVATE = 2 };   /* a room's flags (ondraw.h OM_ODR_* agree) */
enum { OM_HLP_LOBBY, OM_HLP_ROOM, OM_HLP_PLAYING };  /* a player's place (ondraw.h OM_ODP_* agree) */
/* a player's card (F2.3, F2.b1, F2.b2): its rows */
enum { OM_PR_ASK, OM_PR_NEW, OM_PR_MINE };

typedef struct om_onui {
    uint8_t sc, dl, dl_sel, sel, badge;   /* badge: invites waiting (the library's Online row) */
    om_sess sess;
    om_room room;
    char me[OM_NAME_MAX + 1];
    uint8_t is_host;
    const char *dl_title, *dl_line;        /* the open dialog's words (constants) */
    uint8_t check_step;                    /* OM_STEP_* reached while connecting */
    uint8_t game;                          /* the card row picked for a new room */
    char inv[OM_NAME_MAX + 1];             /* the room (its host) of the invite waiting */
    om_lact act;                           /* the press's request for the link (OM_LA_NONE: none); the glue clears it */
    char edit[OM_NAME_MAX + 1];            /* the name editor (OM_SC_NAME): Up / Down change the letter at cur through
                                            * A-Z 0-9 _ and a blank, Left / Right move; Right past the end adds a blank,
                                            * Left off a trailing blank drops it; A asks "Use GARY?" (OM_DL_NAME_OK) when
                                            * om_name_valid, its Yes takes it, its Edit (or B) returns here */
    uint8_t cur;
    om_onhl hl;                            /* the highlighted row (the view's) */
    om_onhl card;                          /* the player whose card shows (OM_SC_PLAYER) */
    uint8_t back;                          /* the screen B returns to from a player's card */
    uint8_t at_start, pop_all;             /* Online settings: go online at start; invites pop up everywhere */
    uint8_t dmode;                         /* a new room's input delay (OM_DM_*), its settings' A on the row cycles it */
    uint8_t priv;                          /* a new room is private (by invite only): its settings' row 0, A toggles */
    uint8_t inv_after;                     /* the player card's "Invite to a new room": their peer idx + 1, invited once the
                                            * room is made (onglue.c OM_LA_CREATE); 0 none */
    char sent[OM_NAME_MAX + 1];            /* the last player invited (the "Invited <name>" notice) */
    char note[48];                         /* a notice's words, kept for the dialog */
    uint8_t acts[4], n_acts;               /* OM_DL_ROOM_ACT: the selected place's actions (OM_RA_*), dl_sel among them */
    uint8_t n_games;                       /* OM_SC_CHANGE_GAME: the link's list (OM_LE_GAMES); A picks row sel, 0 the
                                            * room's own game */
    int8_t act_m;                          /* their member (-1: an open seat) */
    uint8_t act_seat;                      /* their seat (0-based; 0xFF: not a seat) */
    uint8_t mv;                            /* the host's "Move to a seat": member + 1, the next A on an open seat */
    uint8_t count;                         /* OM_DL_COUNT: the start's seconds left (onglue.c from the helper's start) */
    uint8_t ret;                           /* back from a room's game, before the modem: B is "Stay offline" (onglue.c) */
    uint8_t xband;                         /* A on the Lobby's "Classic NetLink / XBAND games": the library's XBAND &
                                            * NetLink folder opens (onnet.c OM_ON_F_XBAND, then cleared) */
} om_onui;
/* a room's places (OM_SC_ROOM rows): its game's seats, then the members not in a seat: the wait line in its order
 * (NEXT UP), those watching, the invited */
enum { OM_RA_TAKE, OM_RA_READY, OM_RA_UNREADY, OM_RA_WATCH, OM_RA_WAIT, OM_RA_UNWAIT, OM_RA_MOVE, OM_RA_BENCH,
       OM_RA_KICK, OM_RA_CARD, OM_RA_PRIVATE, OM_RA_PUBLIC, OM_RA_GAME };   /* PRIVATE / PUBLIC, GAME (Change
                                                                              * game...): the host's, on its own place */
uint8_t om_onui_room_rows(const om_onui *u);
int om_onui_room_at(const om_onui *u, uint8_t row, uint8_t *seat);   /* the member at row (-1: none), *seat its seat */
int om_onui_room_nth(const om_room *r, uint8_t k);   /* the k-th member after the seats (-1: none) */
int om_onui_room_place(const om_room *r, int i);     /* member i's place after the seats (k), -1 a player; in the
                                                      * wait line its place + 1 is its number in the line */
const char *om_onui_ra_name(uint8_t ra);

/* the card's online games; ver: the versions' names (NULL: "Version n") */
typedef struct { const char *title; uint8_t versions; om_game_rules g; const char *ver[3]; } om_ongame;
void om_onui_set_card(const om_ongame *games, uint8_t n);
const om_ongame *om_onui_card(uint8_t *n);   /* what om_onui_set_card gave (NULL, 0: none) */
/* a player's card rows (OM_PR_*): how many */
uint8_t om_onui_card_rows(const om_onui *u, uint8_t out[3]);
/* an input delay mode's name (Adaptive, Fixed, At breaks) and its term (onterms.c) */
const char *om_onui_dmode_name(uint8_t dmode);
const char *om_onui_dmode_term(uint8_t dmode);
/* the term R explains on the highlighted item (onterms.c), NULL: none there */
const char *om_onui_term(const om_onui *u);

void om_onui_init(om_onui *u, const char *name);   /* "" = first time online (adds the name step) */
void om_onui_press(om_onui *u, uint16_t pk);
void om_onui_event(om_onui *u, const om_lev *e);
int om_onui_launch(om_onui *u, uint8_t kind);       /* OM_LK_*: 1 = may launch now, 0 = a dialog is shown */
/* the room's start: n seconds left (OM_DL_COUNT over the screen; its host's B cancels it), 0: over or cancelled.
 * OM_ON_COUNTDOWN 0 builds it out (onglue.c, ondraw.c, onhint.c): ONLINE.BIN until its 52 KB has the room */
#ifndef OM_ON_COUNTDOWN
#define OM_ON_COUNTDOWN 1
#endif
void om_onui_count(om_onui *u, uint8_t n);
/* the first room read of a call (onglue.c): back from a room's game (back) -- on the room if we are still in it, the
 * room's news (the helper's reason a start ended: "Cancelled by the host") as a notice; a plain redial that finds us
 * in a room the helper held -- "Rejoin <room>?" (Rejoin / Leave it), never dropped in silently */
void om_onui_returned(om_onui *u, int back, const char *news);
#endif
